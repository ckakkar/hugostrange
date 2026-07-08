import pytest
from shapely.geometry import Point, Polygon

from hugostrange.schema.scene import OpeningType, RoomType
from hugostrange.segmentation import SegmentationResult, build_scene


def test_demo_scene_shape(demo_scene):
    level = demo_scene.levels[0]
    assert level.level_id == "L1"
    assert len(level.rooms) == 5
    assert len(level.walls) == 4
    assert sum(len(w.openings) for w in level.walls) == 11


def test_pixel_space_is_scaled_and_y_flipped(demo_scene):
    # Living room in the fixture: px (60,60)-(540,392) in a 1000x800 image at
    # 10 mm/px. Its label sits at px (300,225) => mm (3000, (800-225)*10).
    living = next(r for r in demo_scene.levels[0].rooms if r.room_type is RoomType.LIVING)
    poly = Polygon(living.polygon)
    assert poly.contains(Point(3000.0, 5750.0))
    assert poly.area == pytest.approx(4800.0 * 3320.0, rel=1e-6)


def test_room_labels_classified(demo_scene):
    types = sorted(r.room_type.value for r in demo_scene.levels[0].rooms)
    assert types == ["bathroom", "bedroom", "kitchen", "living", "study"]


def test_openings_scaled_and_attached(demo_scene):
    walls = demo_scene.levels[0].walls
    perimeter = walls[0]
    assert perimeter.thickness == pytest.approx(200.0)
    main_door = next(o for o in perimeter.openings if o.type is OpeningType.DOOR)
    assert main_door.opening_id == "D1"
    assert main_door.position == pytest.approx(30500.0)
    assert main_door.width == pytest.approx(1000.0)
    windows = [o for o in perimeter.openings if o.type is OpeningType.WINDOW]
    assert [w.opening_id for w in windows] == [f"WIN{i}" for i in range(1, 7)]


def test_scale_reference_recorded(demo_scene):
    ref = demo_scene.metadata.scale_reference
    assert ref is not None and ref.mm_per_px == 10.0
    assert demo_scene.edit_log[0].mutation == "ingest"


def test_required_params_collected_at_ingest(demo_scene):
    assert len(demo_scene.unresolved_params) > 0


def test_missing_scale_raises():
    seg = SegmentationResult(image_size_px=(100, 100))
    with pytest.raises(ValueError, match="No scale"):
        build_scene(seg, project_id="t", source_file="x.png")


def test_mm_per_px_override_beats_backend_scale(demo_seg):
    scene = build_scene(demo_seg, project_id="t", source_file="x.png", mm_per_px=20.0)
    assert scene.metadata.scale_reference is not None
    assert scene.metadata.scale_reference.mm_per_px == 20.0


def test_opening_with_bad_wall_index_raises(demo_seg):
    demo_seg.openings[0].wall_index = 99
    with pytest.raises(ValueError, match="wall index"):
        build_scene(demo_seg, project_id="t", source_file="x.png")
