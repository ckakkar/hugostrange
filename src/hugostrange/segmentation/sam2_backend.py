"""SAM2 fine-tune segmentation backend — the production Phase 1 model. NOT YET TRAINED.

Plan of record (spec §2 Phase 1, §6.1):

1. Base dataset: CubiCasa5k (room polygons, wall segments, door/window boxes).
2. Fine-tune SAM2 (or a U-Net if prompt-free inference proves simpler) on
   CubiCasa5k, then continue on a labeled batch of real Inscribe drawings —
   zero-shot SAM2 on scanned hand-drafted plans is not production quality,
   and messy input is the single biggest failure surface of this project.
3. Post-process masks into the :class:`SegmentationResult` contract:
   room mask components -> polygons; wall skeleton + distance transform ->
   centreline + thickness; door/window detections -> per-wall offsets.
4. Labeled Inscribe drawings are stored in the FixtureBackend JSON format so
   they double as training data and as pipeline fixtures.

Requires the ``ml`` extra plus SAM2 from github.com/facebookresearch/sam2.
"""

from __future__ import annotations

import numpy as np

from hugostrange.errors import SegmentationUnavailableError
from hugostrange.segmentation.types import SegmentationResult


class SAM2Backend:
    def __init__(self, weights_path: str | None = None) -> None:
        self.weights_path = weights_path

    def segment(self, image: np.ndarray) -> SegmentationResult:
        raise SegmentationUnavailableError(
            "The SAM2 segmentation backend is not trained yet. Use FixtureBackend with a "
            "labeled JSON (`hugostrange ingest --fixture ...`) until the fine-tune lands."
        )
