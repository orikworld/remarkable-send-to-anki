"""Build an Anki package from local files or a USB tablet."""

import argparse
import hashlib
import json
import tempfile
from pathlib import Path

import genanki

from desktop.cards import BACK, CSS, FRONT, build_card, selection_key
from desktop.models import Selection, snapshot, validate
from desktop.pdf import page_number, read_page
from desktop.pdf import pdf as pdf
from desktop.tablet import fetch

MODEL = genanki.Model(
    1773029153,
    "Paper Pro Reading",
    fields=[{"name": name} for name in ("Excerpt", "Source")],
    templates=[dict(name="Read", qfmt=FRONT, afmt=BACK)],
    css=CSS,
)


def export(items: list[Selection], library: Path, output: Path) -> int:
    decks, seen, media = {}, set(), {}
    with tempfile.TemporaryDirectory() as tmp:
        for item in items:
            validate(item)
            key = item["doc"]
            if item.get("kind") in ("image", "text"):
                page, image, author = snapshot(item)
            else:
                content = json.loads((library / (key + ".content")).read_text())
                page = page_number(content, item)
                image, author = read_page(library / (key + ".pdf"), page, item)
            identity_part = selection_key(item)
            guid = genanki.guid_for(
                key, item["pageId"], json.dumps(identity_part, ensure_ascii=False)
            )
            if guid in seen:
                continue
            seen.add(guid)
            card = build_card(item, page, image, author)
            if image is not None and card.filename:
                media[card.filename] = Path(tmp) / card.filename
                media[card.filename].write_bytes(image)
            deckname = card.deck
            deckid = (
                1000000000
                + int(hashlib.sha256(deckname.encode()).hexdigest()[:12], 16) % 1000000000
            )
            deck = decks.setdefault(deckname, genanki.Deck(deckid, deckname))
            deck.add_note(genanki.Note(model=MODEL, fields=[card.excerpt, card.source], guid=guid))
        if not seen:
            raise ValueError("No queued captures")
        package = genanki.Package(list(decks.values()))
        package.media_files = [str(p) for p in media.values()]
        package.write_to_file(str(output))
        return len(seen)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--usb", action="store_true")
    mode.add_argument(
        "--local",
        type=Path,
        help="Folder with queue/*.json and corresponding UUID.pdf + UUID.content",
    )
    args = parser.parse_args()
    if args.output.suffix != ".apkg" or args.output.exists():
        parser.error("Choose a new .apkg file")
    with tempfile.TemporaryDirectory() as tmp:
        folder = args.local or Path(tmp)
        items = (
            fetch(folder)
            if args.usb
            else [json.loads(p.read_text()) for p in sorted((folder / "queue").glob("*.json"))]
        )
        print(export(items, folder, args.output), "cards")
