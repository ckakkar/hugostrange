"""Fixture segmentation backend: loads hand-labeled JSON instead of running a model.

This is the Phase 1 development harness — it lets the ingestion → geometry →
render pipeline be built, tested, and demoed end to end while the SAM2/U-Net
fine-tune (the real backend) is trained. It is also the target format for
labeling Inscribe's own drawings.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from hugostrange.segmentation.types import SegmentationResult


class FixtureBackend:
    """Returns a pre-labeled :class:`SegmentationResult` from a JSON file."""

    def __init__(self, fixture_path: str | Path) -> None:
        self.fixture_path = Path(fixture_path)

    def segment(self, image: np.ndarray | None = None) -> SegmentationResult:
        return SegmentationResult.model_validate_json(
            self.fixture_path.read_text(encoding="utf-8")
        )
