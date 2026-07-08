"""OCR backend protocol + implementations.

PaddleOCR is the production choice (materially better than Tesseract on
small/rotated CAD label text — spec §5); it is an optional extra so the core
package stays light. ``NullOCR`` keeps the pipeline runnable without it.
"""

from __future__ import annotations

from typing import Protocol

import numpy as np
from pydantic import BaseModel


class OCRWord(BaseModel):
    """A recognized text fragment in *pixel* space (pre scale/flip)."""

    text: str
    position_px: tuple[float, float]  # centre of the text bbox
    confidence: float = 1.0


class OCRBackend(Protocol):
    def read(self, image: np.ndarray) -> list[OCRWord]:
        """Recognize text in an RGB image array."""
        ...


class NullOCR:
    """No-op backend: pipeline runs, rooms fall back to layout heuristics."""

    def read(self, image: np.ndarray) -> list[OCRWord]:
        return []


class PaddleOCRBackend:
    """PaddleOCR-based recognition. Requires the ``ocr`` extra.

    Install: ``uv sync --extra ocr`` (pulls paddleocr + paddlepaddle).
    """

    def __init__(self, lang: str = "en") -> None:
        try:
            from paddleocr import PaddleOCR
        except ImportError as exc:  # pragma: no cover - optional dependency
            raise ImportError(
                "PaddleOCR is not installed. Install the OCR extra: `uv sync --extra ocr`."
            ) from exc
        self._ocr = PaddleOCR(use_angle_cls=True, lang=lang, show_log=False)

    def read(self, image: np.ndarray) -> list[OCRWord]:  # pragma: no cover - needs models
        results = self._ocr.ocr(image, cls=True)
        words: list[OCRWord] = []
        for page in results or []:
            for box, (text, confidence) in page or []:
                xs = [p[0] for p in box]
                ys = [p[1] for p in box]
                words.append(
                    OCRWord(
                        text=text,
                        position_px=(sum(xs) / len(xs), sum(ys) / len(ys)),
                        confidence=float(confidence),
                    )
                )
        return words
