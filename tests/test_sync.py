import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sync


class SyncTest(unittest.TestCase):
    def test_retry(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            queue = base / "queue"
            queue.mkdir()
            library = base / "library"
            library.mkdir()
            script = (
                Path(__file__).resolve().parents[1] / "remarkable" / "read-queue.sh"
            ).read_text()
            script = script.replace(
                "/home/root/.local/share/send-to-anki/queue", str(queue.resolve())
            )
            script = script.replace(
                "/home/root/.local/share/remarkable/xochitl", str(library.resolve())
            )
            (base / "profile").write_text("test")
            (base / "hosts").write_text("mock")
            doc = "12345678-1234-1234-1234-123456789abc"
            item = dict(
                version=1,
                serial=1,
                doc=doc,
                title="Read",
                pageId=doc,
                index=0,
                rect=[0.25, 0.25, 0.75, 0.75],
                aspect=0.5,
                created="2026-12-25T10:00:00Z",
            )
            for i in range(2):
                (queue / f"123-{i}.json").write_text(json.dumps(item, separators=(",", ":")))
            with sync.pdf.open() as book:
                book.new_page(width=200, height=400)
                book.save(library / (doc + ".pdf"))
            (library / (doc + ".content")).write_text(json.dumps(dict(pages=[doc])))

            def remote(host, cmd, output=None):
                return subprocess.run(
                    ["/bin/bash", "-c", script],
                    env={"SSH_ORIGINAL_COMMAND": cmd},
                    check=True,
                    stdout=output or subprocess.PIPE,
                ).stdout

            for cmd in ("pdf:../123-0.json", "sh", "pdf:" + doc, "list;cat", "entry:bad"):
                with self.assertRaises(subprocess.CalledProcessError):
                    remote("mock", cmd)
            self.assertEqual(
                remote("mock", "/bin/bash /home/root/.local/lib/send-to-anki/read-queue.sh list"),
                remote("mock", "list"),
            )
            self.assertEqual(
                subprocess.check_output(["/bin/bash", "-c", script, "reader", "list"], env={}),
                remote("mock", "list"),
            )
            notes = []

            def api(action, **kw):
                if action == "addNote":
                    notes.append(kw["note"])
                    raise ConnectionResetError()
                if action == "storeMediaFile":
                    return kw["filename"]
                if action == "findNotes":
                    return [1] if notes else []
                return dict(
                    getActiveProfile="test",
                    modelNames=[],
                    createModel=1,
                    modelFieldNames=sync.FIELDS,
                    createDeck=1,
                )[action]

            with patch.multiple(sync, BASE=base, api=api, remote=remote):
                self.assertIn("1 pending", sync.run())
                self.assertIn("0 pending", sync.run())
                self.assertIn("0 processed", sync.run())
                self.assertEqual(len(notes), 1)
                self.assertEqual(notes[0]["deckName"], "Remarkable::Read")
                self.assertFalse(list(base.rglob("*.part")))


if __name__ == "__main__":
    unittest.main()
