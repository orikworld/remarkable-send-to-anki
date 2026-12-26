"""Render the selected part of a PDF with the PDF engine shipped with Anki."""

import math

from PyQt6.QtCore import QBuffer, QIODevice, QRect, QSize
from PyQt6.QtPdf import QPdfDocument, QPdfDocumentRenderOptions


def render(path, page, item):
    doc = QPdfDocument(None)
    if doc.load(str(path)) != QPdfDocument.Error.None_:
        raise ValueError("Cannot open PDF")
    try:
        if not 0 <= page < doc.pageCount():
            raise ValueError("Missing PDF page")
        size = doc.pagePointSize(page)
        width, height = size.width(), size.height()
        if not math.isclose(width / height, item["aspect"], rel_tol=0.02):
            raise ValueError("PDF geometry changed")
        x, y, r, b = item["rect"]
        scale = min(3, 1800 / max((r - x) * width, (b - y) * height), 12000 / max(width, height))
        full = QSize(round(width * scale), round(height * scale))
        left, top = round(x * full.width()), round(y * full.height())
        crop = QRect(left, top, round(r * full.width()) - left, round(b * full.height()) - top)
        if min(crop.width(), crop.height()) < 4:
            raise ValueError("Crop too small")
        options = QPdfDocumentRenderOptions()
        options.setScaledSize(full)
        options.setScaledClipRect(crop)
        image = doc.render(page, crop.size(), options)
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        if image.isNull() or not image.save(buf, "PNG"):
            raise ValueError("Cannot render crop")
        return page, bytes(buf.data()), doc.metaData(QPdfDocument.MetaDataField.Author) or ""
    finally:
        doc.close()
