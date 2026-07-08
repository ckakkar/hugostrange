"""Document ingestion: PDF/raster in, RGB page arrays out.

PDF rasterization uses pypdfium2 (optional ``pdf`` extra); PNG/JPEG load via
Pillow, which trimesh already depends on.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

RASTER_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}
DEFAULT_PDF_DPI = 300


def load_pages(path: str | Path, *, dpi: int = DEFAULT_PDF_DPI) -> list[np.ndarray]:
    """Load a drawing file into one RGB uint8 array per page."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(path)
    if path.suffix.lower() == ".pdf":
        return _load_pdf(path, dpi=dpi)
    if path.suffix.lower() in RASTER_SUFFIXES:
        return [_load_raster(path)]
    raise ValueError(
        f"Unsupported input {path.suffix!r}; expected .pdf or one of {sorted(RASTER_SUFFIXES)}"
    )


def _load_raster(path: Path) -> np.ndarray:
    from PIL import Image

    with Image.open(path) as img:
        return np.asarray(img.convert("RGB"))


def _load_pdf(path: Path, *, dpi: int) -> list[np.ndarray]:
    try:
        import pypdfium2 as pdfium
    except ImportError as exc:
        raise ImportError(
            "PDF ingestion requires pypdfium2. Install the extra: `uv sync --extra pdf`."
        ) from exc
    pages: list[np.ndarray] = []
    doc = pdfium.PdfDocument(path)
    try:
        for page in doc:
            bitmap = page.render(scale=dpi / 72.0)
            pil = bitmap.to_pil().convert("RGB")
            pages.append(np.asarray(pil))
    finally:
        doc.close()
    return pages
