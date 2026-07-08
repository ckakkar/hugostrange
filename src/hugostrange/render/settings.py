"""Render quality presets shared by the dispatcher and the Blender script."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel


class RenderQuality(StrEnum):
    DRAFT = "draft"
    FINAL = "final"


class RenderSettings(BaseModel):
    samples: int
    resolution: tuple[int, int]
    denoise: bool = True


QUALITY_PRESETS: dict[RenderQuality, RenderSettings] = {
    RenderQuality.DRAFT: RenderSettings(samples=64, resolution=(1280, 720)),
    RenderQuality.FINAL: RenderSettings(samples=512, resolution=(1920, 1080)),
}
