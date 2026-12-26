"""Resolve stable page identifiers and crop the original PDF."""

import math
from pathlib import Path

import pymupdf as pdf

from .models import Selection
from .models import page_number as page_number


def render(page: pdf.Page, item: Selection) -> bytes:
    bounds = page.rect
    if not math.isclose(bounds.width / bounds.height, item["aspect"], rel_tol=0.02):
        raise ValueError("PDF and device geometry differ")
    x, y, r, b = item["rect"]
    clip = pdf.Rect(x * bounds.width, y * bounds.height, r * bounds.width, b * bounds.height)
    scale = min(3, 1800 / max(clip.width, clip.height))
    pix = page.get_pixmap(matrix=pdf.Matrix(scale, scale), clip=clip, alpha=False)
    if min(pix.width, pix.height) < 4:
        raise ValueError("Selection too small")
    return pix.tobytes("png")


def read_page(path: Path, page: int, item: Selection) -> tuple[bytes | None, str]:
    with pdf.open(path) as book:
        image = None if item.get("kind") == "text" else render(book[page], item)
        return image, book.metadata.get("author") or ""
