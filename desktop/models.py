"""Validation for version 1 queue entries."""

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
    elif kind == "capture":
        left, top, right, bottom = item["rect"]
        if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1 and 0 < item["aspect"] < 100):
            raise ValueError("Invalid bounds")
    else:
        raise ValueError("Unknown queue item kind")
    datetime.datetime.fromisoformat(item["created"].replace("Z", "+00:00"))
