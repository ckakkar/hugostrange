from hugostrange.classify import TextLabel, classify_rooms, heuristic_room_type, room_type_from_text
from hugostrange.schema.scene import Room, RoomType


def test_room_type_from_text_keywords():
    assert room_type_from_text("MASTER BED ROOM") is RoomType.BEDROOM
    assert room_type_from_text("Kitchen 3.0x2.4") is RoomType.KITCHEN
    assert room_type_from_text("POOJA") is RoomType.POOJA
    assert room_type_from_text("Toilet-2") is RoomType.BATHROOM
    assert room_type_from_text("DRAWING ROOM") is RoomType.LIVING
    assert room_type_from_text("XYZZY") is RoomType.UNKNOWN


def test_specific_keywords_win_over_generic():
    # "POOJA ROOM" must not fall through to something generic.
    assert room_type_from_text("POOJA ROOM") is RoomType.POOJA


def test_heuristics_are_conservative():
    assert heuristic_room_type(area_mm2=4.0e6, aspect_ratio=1.2) is RoomType.BATHROOM
    assert heuristic_room_type(area_mm2=10.0e6, aspect_ratio=4.0) is RoomType.CORRIDOR
    assert heuristic_room_type(area_mm2=15.0e6, aspect_ratio=1.4) is RoomType.UNKNOWN


def _rect(x0: float, y0: float, x1: float, y1: float) -> list[tuple[float, float]]:
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def test_classify_rooms_prefers_labels_then_falls_back():
    labeled = Room(room_id="R1", polygon=_rect(0, 0, 4000, 3000))
    tiny_unlabeled = Room(room_id="R2", polygon=_rect(5000, 0, 6800, 2000))  # 3.6 m²
    big_unlabeled = Room(room_id="R3", polygon=_rect(0, 4000, 5000, 8000))
    labels = [TextLabel(text="KITCHEN", position=(2000.0, 1500.0))]

    classify_rooms([labeled, tiny_unlabeled, big_unlabeled], labels)

    assert labeled.room_type is RoomType.KITCHEN
    assert tiny_unlabeled.room_type is RoomType.BATHROOM
    assert big_unlabeled.room_type is RoomType.UNKNOWN


def test_label_slightly_outside_room_still_attaches():
    room = Room(room_id="R1", polygon=_rect(0, 0, 4000, 3000))
    labels = [TextLabel(text="STUDY", position=(4300.0, 1500.0))]  # 300mm outside
    classify_rooms([room], labels)
    assert room.room_type is RoomType.STUDY


def test_far_label_does_not_attach():
    room = Room(room_id="R1", polygon=_rect(0, 0, 4000, 3000))
    labels = [TextLabel(text="GARAGE", position=(9000.0, 1500.0))]
    classify_rooms([room], labels)
    assert room.room_type is RoomType.UNKNOWN  # 12 m² and square: heuristic stays out
