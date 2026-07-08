"""Room-type classification (OCR + layout heuristics)."""

from hugostrange.classify.ocr import NullOCR, OCRBackend, OCRWord, PaddleOCRBackend
from hugostrange.classify.rooms import (
    TextLabel,
    classify_rooms,
    heuristic_room_type,
    room_type_from_text,
)

__all__ = [
    "NullOCR",
    "OCRBackend",
    "OCRWord",
    "PaddleOCRBackend",
    "TextLabel",
    "classify_rooms",
    "heuristic_room_type",
    "room_type_from_text",
]
