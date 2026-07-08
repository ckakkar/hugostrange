"""Room-type classification: OCR labels first, layout heuristics as fallback.

Label matching is the reliable signal on architectural drawings; the area /
aspect-ratio heuristics are deliberately conservative (spec §6.3: heuristics
get you ~70% there — don't chase full automation).
"""

from __future__ import annotations

import re

from pydantic import BaseModel
from shapely.geometry import Point, Polygon

from hugostrange.schema.scene import Point2, Room, RoomType

# Distance (mm) a label may sit outside a room polygon (leader lines, cramped
# plans) and still be assigned to it.
LABEL_ATTACH_TOL_MM = 500.0

# Checked in order; first hit wins, so more specific keywords come first.
# Vocabulary skews Indian residential (Inscribe's core work).
_KEYWORDS: list[tuple[str, RoomType]] = [
    ("POOJA", RoomType.POOJA),
    ("PRAYER", RoomType.POOJA),
    ("UTILITY", RoomType.UTILITY),
    ("WASH", RoomType.UTILITY),
    ("TOILET", RoomType.BATHROOM),
    ("BATH", RoomType.BATHROOM),
    ("WC", RoomType.BATHROOM),
    ("KITCHEN", RoomType.KITCHEN),
    ("KIT", RoomType.KITCHEN),
    ("DINING", RoomType.DINING),
    ("DIN", RoomType.DINING),
    ("DRAWING", RoomType.LIVING),
    ("LIVING", RoomType.LIVING),
    ("LOUNGE", RoomType.LIVING),
    ("HALL", RoomType.LIVING),
    ("BED", RoomType.BEDROOM),
    ("STUDY", RoomType.STUDY),
    ("OFFICE", RoomType.STUDY),
    ("BALCONY", RoomType.BALCONY),
    ("TERRACE", RoomType.TERRACE),
    ("SIT OUT", RoomType.BALCONY),
    ("STORE", RoomType.STORE),
    ("GARAGE", RoomType.GARAGE),
    ("CAR", RoomType.GARAGE),
    ("PORCH", RoomType.FOYER),
    ("FOYER", RoomType.FOYER),
    ("LOBBY", RoomType.FOYER),
    ("PASSAGE", RoomType.CORRIDOR),
    ("CORRIDOR", RoomType.CORRIDOR),
    ("STAIR", RoomType.STAIRWELL),
]


class TextLabel(BaseModel):
    """An OCR'd text fragment positioned in plan space (mm)."""

    text: str
    position: Point2


def room_type_from_text(text: str) -> RoomType:
    normalized = re.sub(r"[^A-Z ]", " ", text.upper())
    for keyword, room_type in _KEYWORDS:
        if keyword in normalized:
            return room_type
    return RoomType.UNKNOWN


def heuristic_room_type(area_mm2: float, aspect_ratio: float) -> RoomType:
    """Conservative geometry-only fallback for unlabeled rooms.

    Only claims the two shapes that are rarely anything else on residential
    plans (tiny room => bath, long thin room => passage); everything else
    stays UNKNOWN for manual assignment.
    """
    if area_mm2 < 5.5e6:  # < 5.5 m²
        return RoomType.BATHROOM
    if aspect_ratio > 3.0 and area_mm2 < 12e6:
        return RoomType.CORRIDOR
    return RoomType.UNKNOWN


def _polygon_aspect_ratio(poly: Polygon) -> float:
    rect = poly.minimum_rotated_rectangle
    coords = list(rect.exterior.coords)
    side_a = Point(coords[0]).distance(Point(coords[1]))
    side_b = Point(coords[1]).distance(Point(coords[2]))
    if min(side_a, side_b) == 0:
        return float("inf")
    return max(side_a, side_b) / min(side_a, side_b)


def classify_rooms(rooms: list[Room], labels: list[TextLabel]) -> list[Room]:
    """Assign room types in place: labels first, heuristics for the rest."""
    polygons = {room.room_id: Polygon(room.polygon) for room in rooms}
    for label in labels:
        inferred = room_type_from_text(label.text)
        if inferred is RoomType.UNKNOWN:
            continue
        point = Point(label.position)
        best: tuple[float, Room] | None = None
        for room in rooms:
            distance = polygons[room.room_id].distance(point)
            if distance <= LABEL_ATTACH_TOL_MM and (best is None or distance < best[0]):
                best = (distance, room)
        if best is not None:
            best[1].room_type = inferred
    for room in rooms:
        if room.room_type is RoomType.UNKNOWN:
            poly = polygons[room.room_id]
            room.room_type = heuristic_room_type(poly.area, _polygon_aspect_ratio(poly))
    return rooms
