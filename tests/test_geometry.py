import pytest

from hugostrange.errors import UnresolvedParamsError
from hugostrange.geometry.build import build_scene_geometry, export_model, node_name
from hugostrange.geometry.floors import floor_slab
from hugostrange.geometry.roof import level_footprint, roof_solid
from hugostrange.geometry.walls import wall_solid
from hugostrange.schema.scene import (
    Level,
    Opening,
    OpeningType,
    Roof,
    RoofType,
    Room,
    Wall,
)


def _plain_wall(**kwargs) -> Wall:
    defaults = {
        "wall_id": "W1", "polyline": [(0.0, 0.0), (4000.0, 0.0)], "thickness": 200.0, "openings": []
    }
    defaults.update(kwargs)
    return Wall(**defaults)


def test_wall_solid_volume():
    mesh = wall_solid(_plain_wall(), height=3000.0)
    assert mesh.is_watertight
    assert mesh.volume == pytest.approx(4000.0 * 200.0 * 3000.0, rel=1e-6)


def test_openings_remove_material():
    door = Opening(
        opening_id="D1", type=OpeningType.DOOR, position=1000.0, width=900.0, height=2100.0
    )
    window = Opening(
        opening_id="WIN1",
        type=OpeningType.WINDOW,
        position=3000.0,
        width=1200.0,
        height=1200.0,
        sill_height=900.0,
    )
    solid = wall_solid(_plain_wall(), height=3000.0)
    cut = wall_solid(_plain_wall(openings=[door, window]), height=3000.0)
    assert cut.is_watertight
    removed = solid.volume - cut.volume
    expected = (900.0 * 2100.0 + 1200.0 * 1200.0) * 200.0
    assert removed == pytest.approx(expected, rel=1e-3)


def test_unresolved_opening_height_raises():
    door = Opening(opening_id="D1", type=OpeningType.DOOR, position=1000.0, width=900.0)
    with pytest.raises(ValueError, match="resolution must run first"):
        wall_solid(_plain_wall(openings=[door]), height=3000.0)


def test_window_without_sill_raises():
    window = Opening(
        opening_id="WIN1", type=OpeningType.WINDOW, position=1000.0, width=900.0, height=1200.0
    )
    with pytest.raises(ValueError, match="sill"):
        wall_solid(_plain_wall(openings=[window]), height=3000.0)


def test_floor_slab_sits_below_finished_floor():
    room = Room(
        room_id="R1", polygon=[(0.0, 0.0), (4000.0, 0.0), (4000.0, 3000.0), (0.0, 3000.0)]
    )
    mesh = floor_slab(room, slab_thickness=150.0)
    lo, hi = mesh.bounds
    assert lo[2] == pytest.approx(-150.0)
    assert hi[2] == pytest.approx(0.0)


def _level(roof: Roof | None) -> Level:
    return Level(
        level_id="L1",
        height=3000.0,
        slab_thickness=150.0,
        rooms=[
            Room(
                room_id="R1",
                polygon=[(0.0, 0.0), (8000.0, 0.0), (8000.0, 5000.0), (0.0, 5000.0)],
            )
        ],
        walls=[_plain_wall(polyline=[(0.0, 0.0), (8000.0, 0.0)])],
        roof=roof,
    )


def test_flat_roof_caps_the_level():
    mesh = roof_solid(_level(Roof(type=RoofType.FLAT)))
    lo, hi = mesh.bounds
    assert lo[2] == pytest.approx(3000.0)
    assert hi[2] == pytest.approx(3150.0)


def test_gable_roof_rises_from_ceiling():
    import math

    mesh = roof_solid(_level(Roof(type=RoofType.GABLE, params={"pitch_deg": 30.0})))
    lo, hi = mesh.bounds
    assert lo[2] == pytest.approx(3000.0)
    footprint = level_footprint(_level(None))
    half_span = 0.0
    rect = footprint.minimum_rotated_rectangle
    coords = list(rect.exterior.coords)
    import numpy as np

    sides = [np.linalg.norm(np.array(coords[i + 1]) - np.array(coords[i])) for i in range(2)]
    half_span = min(sides) / 2.0
    assert hi[2] == pytest.approx(3000.0 + half_span * math.tan(math.radians(30.0)), rel=1e-6)


def test_hip_roof_is_deferred():
    with pytest.raises(NotImplementedError):
        roof_solid(_level(Roof(type=RoofType.HIP)))


def test_geometry_gate_enforced(demo_scene):
    with pytest.raises(UnresolvedParamsError):
        build_scene_geometry(demo_scene)


def test_full_build_from_resolved_scene(resolved_scene, tmp_path):
    model = build_scene_geometry(resolved_scene)
    # 4 walls + 5 floor slabs + 1 roof
    assert len(model.geometry) == 10
    assert node_name("wall", "L1", "W1") in model.geometry
    assert node_name("floor", "L1", "R3") in model.geometry
    assert node_name("roof", "L1") in model.geometry
    for mesh in model.geometry.values():
        assert mesh.is_watertight

    out = export_model(model, tmp_path / "model.glb")
    assert out.exists() and out.stat().st_size > 0
