"""Generate PDFs with Pillow, the way an agent converts a scan or a picture.

Pillow writes the free-list head of the cross-reference table as
``0000000000 65536 f`` (ADR 0009); the documents are produced live so the
tests follow the Pillow installed on the machine.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

# mode -> (page size in pt, image factory): the page is one point per pixel of the source picture.
_MAKERS = {
    "rgb": ((1240.0, 1754.0), lambda: Image.new("RGB", (1240, 1754), "white")),
    "1-bit": ((1240.0, 1754.0), lambda: Image.new("1", (1240, 1754), 1)),
    "alpha-source": ((600.0, 800.0), lambda: Image.new("RGBA", (600, 800), (255, 255, 255, 255))),
}


def pillow_page_size(mode: str) -> tuple[float, float]:
    return _MAKERS[mode][0]


def make_pillow_pdf(path: Path, mode: str) -> Path:
    """Write one of the Pillow-generated PDFs to ``path`` and return it."""
    _MAKERS[mode][1]().save(path)
    return path
