"""Validation for version 1 queue entries."""

import base64
import datetime
import re
from typing import Any

Selection = dict[str, Any]
UUID = re.compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}")


def validate(item: Selection) -> None:
    if (
        item["version"] != 1
        or not UUID.fullmatch(item["doc"])
        or not UUID.fullmatch(item["pageId"])
    ):
        raise ValueError("Unknown document or page identity")
    if type(item["index"]) is not int or item["index"] < 0 or not item["title"].strip():
        raise ValueError("Missing page or title")
    kind = item.get("kind", "capture")
    if kind == "text":
        text = item.get("text")
        if not isinstance(text, str) or not text.strip() or len(text) > 20000:
            raise ValueError("Invalid selected text")
    elif kind == "image":
        decode_png(item)
    elif kind == "capture":
        left, top, right, bottom = item["rect"]
        if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1 and 0 < item["aspect"] < 100):
            raise ValueError("Invalid bounds")
    else:
        raise ValueError("Unknown queue item kind")
    datetime.datetime.fromisoformat(item["created"].replace("Z", "+00:00"))


def decode_png(item: Selection) -> bytes:
    encoded = item.get("png")
    if not isinstance(encoded, str) or len(encoded) > 24_000_000:
        raise ValueError("Invalid image size")
    data = base64.b64decode(encoded, validate=True)
    if not data.startswith(b"\x89PNG\r\n\x1a\n") or not data.endswith(b"IEND\xaeB`\x82"):
        raise ValueError("Invalid PNG")
    return data


def snapshot(item: Selection) -> tuple[int, bytes | None, str]:
    image = decode_png(item) if item["kind"] == "image" else None
    return item["index"], image, ""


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
