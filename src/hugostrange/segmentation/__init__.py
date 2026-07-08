"""Segmentation backends and scene-graph construction."""

from hugostrange.segmentation.build import build_scene
from hugostrange.segmentation.fixture_backend import FixtureBackend
from hugostrange.segmentation.sam2_backend import SAM2Backend
from hugostrange.segmentation.types import (
    SegmentationBackend,
    SegmentationResult,
    SegOpening,
    SegRoom,
    SegText,
    SegWall,
)

__all__ = [
    "FixtureBackend",
    "SAM2Backend",
    "SegOpening",
    "SegRoom",
    "SegText",
    "SegWall",
    "SegmentationBackend",
    "SegmentationResult",
    "build_scene",
]
