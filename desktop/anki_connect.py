"""Local AnkiConnect API and note delivery."""

import base64
import http.client
import json
from pathlib import Path
from typing import Any, Callable

from .cards import BACK, CSS, FRONT, build_card, identity
from .models import Selection

MODEL = "Paper Pro Capture"
FIELDS = ["CaptureID", "Excerpt", "Source"]


def request(base: Path, action: str, **params) -> Any:
    client = http.client.HTTPConnection("127.0.0.1", 8765, timeout=15)
    try:
        data = dict(
            version=6,
            action=action,
            params=params,
            key=(base / "api-key").read_text().strip() if (base / "api-key").exists() else None,
        )
        client.request("POST", "/", json.dumps(data), {"Content-Type": "application/json"})
        response = json.loads(client.getresponse().read())
        if response["error"]:
            raise RuntimeError(action)
        return response["result"]
    finally:
        client.close()


def deliver(
    api: Callable, item: Selection, page: int, image: bytes | None, author: str, profile: str
) -> None:
    key = identity(item)
    if api("getActiveProfile") != profile:
        raise RuntimeError("profile")
    if MODEL not in api("modelNames"):
        api(
            "createModel",
            modelName=MODEL,
            inOrderFields=FIELDS,
            css=CSS,
            cardTemplates=[dict(Name="Read", Front=FRONT, Back=BACK)],
        )
    if api("modelFieldNames", modelName=MODEL) != FIELDS:
        raise RuntimeError("model")
    if api("findNotes", query=f'"note:{MODEL}" CaptureID:{key}'):
        return

    card = build_card(item, page, image, author)
    api("createDeck", deck=card.deck)
    if image is not None:
        encoded = base64.b64encode(image).decode()
        if api("storeMediaFile", filename=card.filename, data=encoded) != card.filename:
            raise RuntimeError("media")
    fields = dict(CaptureID=key, Excerpt=card.excerpt, Source=card.source)
    if api("getActiveProfile") != profile or not api(
        "addNote",
        note=dict(
            deckName=card.deck,
            modelName=MODEL,
            fields=fields,
            tags=["rm_capture"],
            options=dict(allowDuplicate=False),
        ),
    ):
        raise RuntimeError("addNote")
