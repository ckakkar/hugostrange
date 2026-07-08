"""Segmentation output contract — everything a backend must produce.

All geometry here is in *pixel* space with the raster's y-down convention;
``hugostrange.segmentation.build`` converts to mm, flips to plan y-up space,
runs vectorization cleanup, and populates the scene graph.
"""

from __future__ import annotations

from typing import Protocol

import numpy as np
from pydantic import BaseModel, Field

from hugostrange.schema.scene import OpeningType, SwingDirection

PointPx = tuple[float, float]


class SegRoom(BaseModel):
    polygon_px: list[PointPx] = Field(min_length=3)


class SegWall(BaseModel):
    centerline_px: list[PointPx] = Field(min_length=2)
    thickness_px: float = Field(gt=0)


class SegOpening(BaseModel):
    kind: OpeningType
    wall_index: int = Field(ge=0)  # index into SegmentationResult.walls
    offset_px: float = Field(ge=0)  # arc length along the centreline to opening centre
    width_px: float = Field(gt=0)
    swing: SwingDirection | None = None


class SegText(BaseModel):
    text: str
    position_px: PointPx


class SegmentationResult(BaseModel):
    """One page of a drawing, segmented."""

    image_size_px: tuple[int, int]  # (width, height)
    mm_per_px: float | None = Field(default=None, gt=0)  # scale if the backend derived one
    rooms: list[SegRoom] = Field(default_factory=list)
    walls: list[SegWall] = Field(default_factory=list)
    openings: list[SegOpening] = Field(default_factory=list)
    texts: list[SegText] = Field(default_factory=list)


class SegmentationBackend(Protocol):
    def segment(self, image: np.ndarray) -> SegmentationResult:
        """Segment an RGB page raster into rooms/walls/openings/text."""
        ...
