"""Resolve stable page identifiers and crop the original PDF."""

import math
from pathlib import Path

import pymupdf as pdf

from .models import Selection


def page_number(content: dict, item: Selection) -> int:
    # reMarkable's page UUID survives inserting or moving notebook pages.
    if "cPages" in content:
        pages = [p for p in content["cPages"]["pages"] if p["id"] == item["pageId"]]
        if len(pages) != 1 or pages[0].get("deleted", {}).get("value"):
            raise ValueError("Page missing or deleted")
        number = pages[0].get("redir", {}).get("value")
    else:
        idx = content["pages"].index(item["pageId"])
        mapping = content.get("redirectionPageMap")
        number = mapping[idx] if mapping else idx
    if type(number) is not int or number < 0:
        raise ValueError("Cannot map captured page to original PDF")
    return number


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
