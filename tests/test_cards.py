import base64
import json
import sqlite3
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import export
import sync

DOC = "12345678-1234-1234-1234-123456789abc"
TEXT = dict(
    version=1,
    kind="text",
    doc=DOC,
    pageId=DOC,
    index=0,
    title="Read: Книга",
    text="A & <B>\r\nПривіт",
    created="2026-12-25T10:00:00Z",
)


class Cards(unittest.TestCase):
    def test_sync_without_source_files(self):
        with export.pdf.open() as book:
            png = book.new_page(width=32, height=32).get_pixmap().tobytes("png")
        image = dict(TEXT, kind="image", png=base64.b64encode(png).decode(), index=4)
        del image["text"]
        for item, expected in [(TEXT, None), (image, png)]:
            with (
                self.subTest(kind=item["kind"]),
                sync.receipts.open_receipts(":memory:") as db,
                patch.object(sync, "remote", return_value=json.dumps(item)) as remote,
                patch.object(sync, "deliver") as deliver,
            ):
                sync.import_entry(db, "host", "1-2.json", Path("."), "profile")
                remote.assert_called_once_with("host", "entry:1-2.json")
                deliver.assert_called_once_with(item, item["index"], expected, "", "profile")

    def test_reject_invalid_image(self):
        for value in ("", "broken", "YWJj", None):
            with self.assertRaises(ValueError):
                export.validate(dict(TEXT, kind="image", png=value))

    def test_existing_receipts(self):
        self.assertEqual(
            sync.identity(dict(doc="d", pageId="p", kind="text", text="Привіт")),
            "a8d98cf8bf63cf44777b689d5eaa84e6690a9d529b971baa76572342d4843170",
        )
        self.assertEqual(
            sync.identity(dict(doc="d", pageId="p", rect=[0, 0, 1, 1])),
            "7fde58ff8eccbbb4b01720609911dbff5e324bc16e5d536d7894e5636392f375",
        )

    def test_text_validation(self):
        for value in (" ", None, "x" * 20001):
            with self.subTest(value_type=type(value)), self.assertRaises(ValueError):
                export.validate(dict(TEXT, text=value))

    def test_text_package_matches_ankiconnect(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            output = folder / "reading.apkg"
            self.assertEqual(export.export([TEXT, TEXT], folder, output), 1)
            with zipfile.ZipFile(output) as package:
                db = sqlite3.connect(":memory:")
                db.deserialize(package.read("collection.anki2"))
                fields = db.execute("select flds from notes").fetchone()[0].split("\x1f")
                db.close()
                self.assertEqual(json.loads(package.read("media")), {})
        self.assertEqual(
            fields,
            [
                '<div class="text">A &amp; &lt;B&gt;<br>Привіт</div>',
                "Read: Книга<br>p. 1<br>2026-12-25",
            ],
        )
        with patch.object(sync, "api") as api:
            api.side_effect = ["test", [sync.MODEL], sync.FIELDS, [], 1, "test", 1]
            sync.deliver(TEXT, 0, None, "", "test")
            note = api.call_args.kwargs["note"]
            self.assertEqual(note["deckName"], "Remarkable::Read  Книга")
            self.assertEqual([note["fields"][k] for k in ("Excerpt", "Source")], fields)

    def test_disconnected_tablet(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "profile").write_text("test")
            (base / "hosts").write_text("wifi\nusb")
            with (
                patch.object(sync, "BASE", base),
                patch.object(
                    sync, "remote", side_effect=subprocess.TimeoutExpired("ssh", 5)
                ) as remote,
                patch.object(sync, "api", return_value="test"),
            ):
                self.assertEqual(sync.run(), "waiting for tablet")
                self.assertEqual(remote.call_count, 2)

    def test_profile_switch_blocks_write(self):
        with (
            patch.object(sync, "api", return_value="other") as api,
            self.assertRaises(RuntimeError),
        ):
            sync.deliver(TEXT, 0, None, "", "test")
        api.assert_called_once_with("getActiveProfile")

    def test_anki_unavailable(self):
        with (
            patch("http.client.HTTPConnection.request", side_effect=ConnectionRefusedError),
            patch.object(sync, "BASE", Path("tests")),
            self.assertRaises(ConnectionRefusedError),
        ):
            sync.api("getActiveProfile")
