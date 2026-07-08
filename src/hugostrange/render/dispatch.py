"""Dispatch Cycles renders to a headless Blender subprocess.

The package never imports ``bpy`` directly — Blender's bundled Python runs
``scripts/blender_render.py`` instead, so the core library stays installable
in any interpreter. Discovery order for the executable: ``$BLENDER`` env var,
``blender`` on PATH, the standard macOS app bundle location.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from hugostrange.errors import BlenderNotFoundError
from hugostrange.render.settings import QUALITY_PRESETS, RenderQuality

_MACOS_APP_BINARY = Path("/Applications/Blender.app/Contents/MacOS/Blender")

BLENDER_SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "blender_render.py"


def find_blender() -> Path:
    env = os.environ.get("BLENDER")
    if env and Path(env).exists():
        return Path(env)
    on_path = shutil.which("blender")
    if on_path:
        return Path(on_path)
    if _MACOS_APP_BINARY.exists():
        return _MACOS_APP_BINARY
    raise BlenderNotFoundError(
        "No Blender executable found. Install Blender 4.x and either add `blender` to PATH "
        "or set the BLENDER environment variable to the binary."
    )


def render(
    scene_json: str | Path,
    glb: str | Path,
    output: str | Path,
    *,
    quality: RenderQuality = RenderQuality.DRAFT,
    camera_id: str | None = None,
    timeout_s: int = 1800,
) -> Path:
    """Render one still. Blocks until Blender exits; raises on failure."""
    settings = QUALITY_PRESETS[quality]
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(find_blender()),
        "--background",
        "--factory-startup",
        "--python",
        str(BLENDER_SCRIPT),
        "--",
        "--scene", str(scene_json),
        "--glb", str(glb),
        "--out", str(output),
        "--samples", str(settings.samples),
        "--resolution", f"{settings.resolution[0]}x{settings.resolution[1]}",
    ]
    if settings.denoise:
        cmd.append("--denoise")
    if camera_id:
        cmd.extend(["--camera-id", camera_id])
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s)
    if result.returncode != 0 or not output.exists():
        raise RuntimeError(
            f"Blender render failed (exit {result.returncode}).\n"
            f"stdout tail:\n{result.stdout[-2000:]}\nstderr tail:\n{result.stderr[-2000:]}"
        )
    return output
