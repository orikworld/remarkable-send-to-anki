"""Run with Anki's Python. Exercise the packaged add-on in a disposable collection."""

import importlib
import json
import os
import sys
import tempfile
from concurrent.futures import Future
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

import aqt
from anki.collection import Collection
from aqt.addons import AddonManager, package_name_valid
from build import build
from PyQt6.QtGui import QColor, QImage, QPainter, QPdfWriter
from PyQt6.QtWidgets import QApplication, QMenu, QWidget

app = QApplication.instance() or QApplication([])
with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp)
    package = base / "test.ankiaddon"
    build(package)
    with ZipFile(package) as archive:
        name = AddonManager.readManifestFile(AddonManager, archive)["package"]
        assert package_name_valid(name)
        archive.extractall(base / name)
    sys.path.insert(0, tmp)
    parent = QWidget()
    menu = QMenu(parent)
    parent.form = SimpleNamespace(menuTools=menu)
    with patch.object(aqt, "mw", parent):
        addon = importlib.import_module(name)
    assert len(menu.actions()[0].menu().actions()) == 2
    ui = addon.ui
    parent.pm = SimpleNamespace(name="test")
    parent.col = object()
    parent.media_syncer = SimpleNamespace(is_syncing=lambda: False)
    callbacks = []
    parent.taskman = SimpleNamespace(
        run_in_background=lambda task, done, **kw: callbacks.append(done)
    )
    (base / "reader").touch()
    (base / "profile").write_text("test")
    with (
        patch.object(ui, "state_dir", return_value=base),
        patch.object(ui, "legacy_running", return_value=False),
    ):
        control = ui.Controller()
        control.open()
        control.toggle.trigger()
        assert control.timer.interval() == 120000 and control.timer.isActive()
        assert control.toggle.text() == "Disable automatic import"
        control.toggle.trigger()
        assert not control.timer.isActive() and control.toggle.text() == "Enable automatic import"
        events = []
        toolbar = SimpleNamespace(link_handlers={"sync": lambda: events.append("sync")})
        control.bind_sync([], toolbar)
        control.bind_sync([], toolbar)
        for offline in [False, True]:
            toolbar.link_handlers["sync"]()
            assert len(callbacks) == 1 and not events
            future = Future()
            if offline:
                future.set_exception(ConnectionError())
            else:
                future.set_result(([], []))
            callbacks.pop()(future)
            app.processEvents()
            assert events.pop() == "sync" and not events
        control.close()
    print("PASS: auto toggle, active import coalescing, manual sync offline and online")
    transport = importlib.import_module(name + ".transport")
    importer = importlib.import_module(name + ".importer")
    pdf = base / "test.pdf"
    writer = QPdfWriter(str(pdf))
    writer.setResolution(72)
    painter = QPainter(writer)
    painter.fillRect(0, 0, writer.width(), writer.height(), QColor("white"))
    painter.fillRect(
        writer.width() // 4,
        writer.height() // 4,
        writer.width() // 4,
        writer.height() // 4,
        QColor("red"),
    )
    painter.end()
    del writer
    uid = "12345678-1234-1234-1234-123456789abc"
    item = dict(
        version=1, doc=uid, pageId=uid, title="Test", index=0, created="2026-01-01T00:00:00Z"
    )

    def remote(_, host, request, output=None):
        if request == "list":
            return b"1-1.json\n1-2.json\n1-3.json\n1-4.json\n"
        if request == "entry:1-4.json":
            return b"bad"
        if request == "entry:1-1.json":
            return json.dumps(dict(item, rect=[0.25, 0.25, 0.5, 0.5], aspect=595 / 842))
        if request.startswith("entry:"):
            return json.dumps(dict(item, kind="text", text="<hello>"))
        if request.startswith("content:"):
            return json.dumps(dict(pages=[uid]))
        assert request == "pdf:1-1.json"
        output.write(pdf.read_bytes())

    with patch.object(transport, "read", remote):
        batch, errors = transport.fetch(base)
    assert errors == ["JSONDecodeError"], errors
    crop = QImage.fromData(batch[0][-1][1])
    assert crop.pixelColor(crop.width() // 2, crop.height() // 2).name() == "#ff0000"
    assert 440 < crop.width() < 450 and 625 < crop.height() < 640
    cwd = os.getcwd()
    col = Collection(str(base / "test.anki2"))
    try:
        added = []
        importer.import_batch(col, base, batch, added)
        importer.import_batch(col, base, batch, added)
        assert len(added) == 2 and len(col.find_cards("deck:Remarkable::Test")) == 2
        assert len(list((base / "test.media").glob("*.png"))) == 1
        assert any("&lt;hello&gt;" in col.get_note(n)["Excerpt"] for n in col.find_notes(""))
        with patch.object(transport, "read", remote):
            assert transport.fetch(base) == ([], ["JSONDecodeError"])
        print("PASS: menu, Qt PDF crop, media, text, duplicates, malformed entry, receipts")
    finally:
        col.close()
        os.chdir(cwd)
