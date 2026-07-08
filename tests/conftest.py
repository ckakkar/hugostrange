from pathlib import Path

import pytest

from hugostrange.resolution import accept_all_defaults
from hugostrange.schema.scene import Scene
from hugostrange.segmentation import FixtureBackend, SegmentationResult, build_scene

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"
DEMO_FIXTURE = FIXTURES_DIR / "demo_residence.json"


@pytest.fixture
def demo_seg() -> SegmentationResult:
    return FixtureBackend(DEMO_FIXTURE).segment()


@pytest.fixture
def demo_scene(demo_seg: SegmentationResult) -> Scene:
    return build_scene(demo_seg, project_id="demo", source_file=str(DEMO_FIXTURE))


@pytest.fixture
def resolved_scene(demo_scene: Scene) -> Scene:
    accept_all_defaults(demo_scene)
    return demo_scene
