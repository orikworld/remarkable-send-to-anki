"""Presentation shared by AnkiConnect and package export."""

import hashlib
import html
import json
import re
from dataclasses import dataclass

from .models import Selection

MODEL = "Paper Pro Capture"
FIELDS = ["CaptureID", "Excerpt", "Source"]


CSS = ".card{text-align:center;font:20px sans-serif} img{max-width:100%;height:auto} .text{white-space:pre-wrap;text-align:left}"
FRONT = "{{Excerpt}}"
BACK = '{{FrontSide}}<hr id="answer">{{Source}}'


def selection_key(item: Selection) -> list:
    if item.get("kind") == "text":
        return ["text", item["text"]]
    if item.get("kind") == "image":
        return ["image", hashlib.sha256(item["png"].encode()).hexdigest()]
    return item["rect"]


def identity(item: Selection) -> str:
    # JSON spacing and Unicode encoding are part of existing receipt IDs.
    parts = [item["doc"], item["pageId"], selection_key(item)]
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()


@dataclass(frozen=True)
class Card:
    deck: str
    excerpt: str
    source: str
    filename: str | None


def build_card(item: Selection, page: int, image: bytes | None, author: str) -> Card:
    title = item["title"].strip()
    deck = "Remarkable::" + re.sub(r"[:<>\x00-\x1f]", " ", title).strip()
    filename = None
    if image is None:
        text = html.escape(item["text"]).replace("\r\n", "\n").replace("\r", "\n")
        excerpt = '<div class="text">' + text.replace("\n", "<br>") + "</div>"
    else:
        filename = "rm_" + hashlib.sha256(image).hexdigest() + ".png"
        excerpt = f'<img src="{filename}">'
    prefix = "PDF · " if item.get("kind", "capture") == "capture" else ""
    lines = (title, author, f"{prefix}p. {page + 1}", item["created"][:10])
    source = "<br>".join(html.escape(line) for line in lines if line)
    return Card(deck, excerpt, source, filename)
