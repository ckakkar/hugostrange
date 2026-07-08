import pytest
from pydantic import ValidationError

from hugostrange.schema.scene import (
    Actor,
    Level,
    Opening,
    OpeningType,
    Room,
    Scene,
    SceneMetadata,
    Wall,
)


def _tiny_scene() -> Scene:
    return Scene(
        metadata=SceneMetadata(project_id="t"),
        levels=[
            Level(
                level_id="L1",
                rooms=[
                    Room(room_id="R1", polygon=[(0.0, 0.0), (4000.0, 0.0), (4000.0, 3000.0)])
                ],
                walls=[
                    Wall(
                        wall_id="W1",
                        polyline=[(0.0, 0.0), (4000.0, 0.0)],
                        thickness=200.0,
                        openings=[
                            Opening(
                                opening_id="D1",
                                type=OpeningType.DOOR,
                                position=1000.0,
                                width=900.0,
                            )
                        ],
                    )
                ],
            )
        ],
    )


def test_round_trip_preserves_scene(tmp_path):
    scene = _tiny_scene()
    scene.log_edit(Actor.PIPELINE, "ingest", {"rooms": 1})
    path = tmp_path / "scene.json"
    scene.save(path)
    loaded = Scene.load(path)
    assert loaded == scene


def test_unknown_keys_are_rejected():
    with pytest.raises(ValidationError):
        SceneMetadata(project_id="t", ceiling="oops")


def test_lookups():
    scene = _tiny_scene()
    assert scene.find_level("L1") is not None
    assert scene.find_level("L9") is None

    found_wall = scene.find_wall("W1")
    assert found_wall is not None and found_wall[1].thickness == 200.0

    found_room = scene.find_room("R1")
    assert found_room is not None and found_room[0].level_id == "L1"

    found_opening = scene.find_opening("D1")
    assert found_opening is not None
    level, wall, opening = found_opening
    assert (level.level_id, wall.wall_id, opening.width) == ("L1", "W1", 900.0)
    assert scene.find_opening("D9") is None


def test_log_edit_appends_timestamped_entries():
    scene = _tiny_scene()
    scene.log_edit(Actor.CLAUDE, "set_room_height", {"level_id": "L1", "height": 3200})
    assert len(scene.edit_log) == 1
    entry = scene.edit_log[0]
    assert entry.actor is Actor.CLAUDE
    assert entry.mutation == "set_room_height"
    assert entry.timestamp.tzinfo is not None


def test_opening_validation():
    with pytest.raises(ValidationError):
        Opening(opening_id="D1", type=OpeningType.DOOR, position=-1.0, width=900.0)
    with pytest.raises(ValidationError):
        Opening(opening_id="D1", type=OpeningType.DOOR, position=0.0, width=0.0)
