"""Polling worker for the `render_jobs` Supabase table.

Runs on the GPU box: claims the oldest queued job, rebuilds geometry from the
embedded scene graph, renders with headless Blender/Cycles, uploads the still
to Supabase storage (or keeps it local if no bucket is configured), and writes
the outcome back onto the row.

Configuration (env):
    SUPABASE_URL                project URL
    SUPABASE_SERVICE_ROLE_KEY   service-role key (workers bypass RLS)
    HUGOSTRANGE_RENDER_BUCKET   storage bucket for outputs (optional)
    HUGOSTRANGE_WORK_DIR        scratch dir, default ~/.cache/hugostrange/jobs
"""

from __future__ import annotations

import os
import socket
import time
import traceback
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

try:
    from supabase import Client, create_client
except ImportError as exc:  # pragma: no cover - optional dependency
    raise ImportError(
        "The job worker requires the supabase client. Install the extra: `uv sync --extra jobs`."
    ) from exc

from hugostrange.geometry.build import build_scene_geometry, export_model
from hugostrange.render.dispatch import render as dispatch_render
from hugostrange.render.settings import RenderQuality
from hugostrange.schema.scene import Scene

TABLE = "render_jobs"


def _now() -> str:
    return datetime.now(UTC).isoformat()


def worker_id() -> str:
    return f"{socket.gethostname()}:{os.getpid()}"


def connect() -> Client:
    url = os.environ.get("SUPABASE_URL")
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
    if not url or not key:
        raise RuntimeError(
            "SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set for the job worker."
        )
    return create_client(url, key)


def claim_next(client: Client) -> dict[str, Any] | None:
    """Claim the oldest queued job, or return None if the queue is empty.

    The claim is a conditional UPDATE (`status = 'queued'` in the WHERE), so two
    workers racing for the same row can't both win: the loser's update matches
    zero rows and it moves on to the next candidate.
    """
    candidates = (
        client.table(TABLE)
        .select("id")
        .eq("status", "queued")
        .order("created_at")
        .limit(5)
        .execute()
    )
    for row in candidates.data or []:
        claimed = (
            client.table(TABLE)
            .update({"status": "running", "claimed_by": worker_id(), "claimed_at": _now()})
            .eq("id", row["id"])
            .eq("status", "queued")
            .execute()
        )
        if claimed.data:
            return claimed.data[0]
    return None


def _upload(client: Client, bucket: str, job_id: str, image: Path) -> str:
    key = f"{job_id}/render.png"
    client.storage.from_(bucket).upload(
        key, image.read_bytes(), {"content-type": "image/png", "upsert": "true"}
    )
    return f"{bucket}/{key}"


def process_job(client: Client, job: dict[str, Any], work_dir: Path) -> str:
    """Run one claimed job end to end; returns the recorded output path."""
    job_dir = work_dir / str(job["id"])
    job_dir.mkdir(parents=True, exist_ok=True)

    scene = Scene.model_validate(job["scene"])
    scene_path = job_dir / "scene.json"
    scene.save(scene_path)

    model = build_scene_geometry(scene)  # raises if required params are unresolved
    glb_path = export_model(model, job_dir / "model.glb")
    image = dispatch_render(
        scene_path,
        glb_path,
        job_dir / "render.png",
        quality=RenderQuality(job.get("quality") or "draft"),
        camera_id=job.get("camera_id"),
    )

    bucket = os.environ.get("HUGOSTRANGE_RENDER_BUCKET")
    return _upload(client, bucket, str(job["id"]), image) if bucket else str(image)


def run_worker(*, poll_interval: float = 5.0, once: bool = False) -> None:
    client = connect()
    work_dir = Path(
        os.environ.get("HUGOSTRANGE_WORK_DIR", Path.home() / ".cache" / "hugostrange" / "jobs")
    )
    print(f"hugostrange worker {worker_id()} polling {TABLE} every {poll_interval:g}s")
    while True:
        job = claim_next(client)
        if job is not None:
            print(f"claimed job {job['id']}")
            try:
                output_path = process_job(client, job, work_dir)
                update = {"status": "done", "output_path": output_path, "finished_at": _now()}
                print(f"job {job['id']} done: {output_path}")
            except Exception:
                error = traceback.format_exc()
                update = {"status": "failed", "error": error, "finished_at": _now()}
                print(f"job {job['id']} failed:\n{error}")
            client.table(TABLE).update(update).eq("id", job["id"]).execute()
        if once:
            return
        if job is None:
            time.sleep(poll_interval)
