"""Anki collection operations. Never access the collection in the SSH worker."""

from .desktop import receipts
from .desktop.cards import BACK, CSS, FIELDS, FRONT, MODEL, build_card


def note_type(col):
    models = col.models
    model = models.by_name(MODEL)
    if model is None:
        model = models.new(MODEL)
        for field in FIELDS:
            models.add_field(model, models.new_field(field))
        template = models.new_template("Read")
        template.update(qfmt=FRONT, afmt=BACK)
        models.add_template(model, template)
        model["css"] = CSS
        models.add(model)
    if [field["name"] for field in model["flds"]] != FIELDS:
        raise ValueError("Incompatible Paper Pro Capture fields")
    return model


def insert(col, model, key, item, data):
    page, image, author = data
    card = build_card(item, page, image, author)
    if image is not None and col.media.write_data(card.filename, image) != card.filename:
        raise ValueError("Media filename conflict")
    note = col.new_note(model)
    note["CaptureID"] = key
    note["Excerpt"] = card.excerpt
    note["Source"] = card.source
    note.tags = ["rm_capture"]
    col.add_note(note, col.decks.id(card.deck))


def import_batch(col, base, batch, added):
    undo = col.add_custom_undo_entry("Import reMarkable captures")
    model = note_type(col)
    with receipts.open_receipts(base / "receipts.db") as db:
        for name, key, item, data in batch:
            if receipts.has_file(db, name):
                continue
            if not receipts.has_capture(db, key) and not col.find_notes(
                f'"note:{MODEL}" CaptureID:{key}'
            ):
                insert(col, model, key, item, data)
                added.append(key)
            receipts.record(db, name, key)
    return col.merge_undo_entries(undo)
