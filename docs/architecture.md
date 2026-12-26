# How a selection becomes a card

The tablet saves a version 1 JSON file for each tap. A checkmark or **Queued**
confirms a local write. The desktop reads the queue later, so the PDF and
page index must remain available until import.

| Change | Where to start |
| --- | --- |
| Capture and PDF selection menus | Edit `remarkable/capture.qmd`, then rebuild `remarkable/send-to-anki.qmd` for the target firmware. |
| Installation and startup | `install.sh` sends the public key and files. `remarkable/install-tablet.sh` checks the device and pairing before installing XOVI hooks. `remarkable/reader-service.sh` recreates temporary systemd units. |
| Allowed SSH requests | `remarkable/read-queue.sh` validates filenames and reads the document UUID from the entry. Keep the JSON field order compatible with its prefix check. |
| Queue transport | `desktop/tablet.py` handles restricted SSH requests and direct USB export. |
| Entry validation and PDF geometry | `desktop/models.py` validates records. `desktop/pdf.py` maps the page UUID to the original PDF and renders crops. |
| Deck names, HTML and media names | `desktop/cards.py` builds the same card for both delivery methods. |
| Anki Desktop | `sync.py` coordinates each pass. `desktop/anki_connect.py` checks the profile and model, uploads media and adds notes. |
| Package export | `export.py` builds a local package with genanki. |

## Retry boundaries

The watcher stages PDF downloads as partial files and reuses complete files
only within a single pass. It checks the filename and selection identity in
`desktop/receipts.py`. If Anki accepted a note before the connection failed,
the next attempt finds its CaptureID before creating another note. Only a
successful delivery or a recognized duplicate gets a receipt.

Keep JSON encoding stable for existing CaptureIDs. Package export uses the
original genanki GUID algorithm and a different note model. Choose one
delivery method per collection.

## Development

Install `requirements-dev.txt` and run `python -m unittest discover -v`,
`ruff check .` and `ruff format --check .`. Tests use synthetic PDFs, a
simulated Anki endpoint and a temporary service directory with a fake
systemctl. They cannot validate a real firmware update or tablet rendering.
