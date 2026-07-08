from pathlib import Path

import pytest
from typer.testing import CliRunner

from hugostrange.cli import app
from hugostrange.schema.scene import Scene

DEMO_FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "demo_residence.json"

runner = CliRunner()


@pytest.fixture
def scene_path(tmp_path: Path) -> Path:
    out = tmp_path / "scene.json"
    result = runner.invoke(
        app,
        ["ingest", "--fixture", str(DEMO_FIXTURE), "--project", "demo", "--out", str(out)],
    )
    assert result.exit_code == 0, result.output
    return out


def test_ingest_writes_scene_and_reports_params(scene_path: Path):
    scene = Scene.load(scene_path)
    assert scene.metadata.project_id == "demo"
    assert len(scene.levels[0].rooms) == 5
    assert len(scene.unresolved_params) > 0


def test_ingest_requires_some_input():
    result = runner.invoke(app, ["ingest"])
    assert result.exit_code == 2


def test_params_list_shows_question_set(scene_path: Path):
    result = runner.invoke(app, ["params", "list", str(scene_path)])
    assert result.exit_code == 0
    assert "level.L1.height" in result.output


def test_params_resolve_roundtrip(scene_path: Path):
    result = runner.invoke(
        app, ["params", "resolve", str(scene_path), "level.L1.height", "3200"]
    )
    assert result.exit_code == 0, result.output
    scene = Scene.load(scene_path)
    level = scene.find_level("L1")
    assert level is not None and level.height == 3200.0


def test_params_resolve_rejects_unknown(scene_path: Path):
    result = runner.invoke(app, ["params", "resolve", str(scene_path), "level.L9.height", "1"])
    assert result.exit_code == 1


def test_build_refuses_unresolved_scene(scene_path: Path, tmp_path: Path):
    result = runner.invoke(
        app, ["build", str(scene_path), "--out", str(tmp_path / "model.glb")]
    )
    assert result.exit_code == 1
    assert not (tmp_path / "model.glb").exists()


def test_accept_defaults_then_build(scene_path: Path, tmp_path: Path):
    result = runner.invoke(app, ["params", "accept-defaults", str(scene_path), "--yes"])
    assert result.exit_code == 0, result.output
    scene = Scene.load(scene_path)
    assert scene.unresolved_params == []
    # Every acceptance is individually recorded in the edit log.
    resolutions = [e for e in scene.edit_log if e.mutation == "resolve_param"]
    assert len(resolutions) == len(scene.metadata.required_params)

    glb = tmp_path / "model.glb"
    result = runner.invoke(app, ["build", str(scene_path), "--out", str(glb)])
    assert result.exit_code == 0, result.output
    assert glb.exists() and glb.stat().st_size > 0


def test_accept_defaults_prompts_without_yes(scene_path: Path):
    result = runner.invoke(app, ["params", "accept-defaults", str(scene_path)], input="n\n")
    assert result.exit_code == 1
    scene = Scene.load(scene_path)
    assert len(scene.unresolved_params) > 0  # nothing was applied
