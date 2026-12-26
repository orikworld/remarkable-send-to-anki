"""Anki Tools menu and per-profile background polling."""

import os
import subprocess
import sys

from aqt import gui_hooks, mw
from aqt.operations import CollectionOp
from aqt.qt import QTimer
from aqt.utils import showInfo, tooltip

from .importer import import_batch
from .transport import fetch, pair, state_dir


def legacy_running():
    if sys.platform != "darwin":
        return False
    return (
        subprocess.run(
            ["launchctl", "print", f"gui/{os.getuid()}/local.companion.anki-capture"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
        ).returncode
        == 0
    )


class Controller:
    def __init__(self):
        self.base = state_dir()
        self.enabled = self.base / "addon-profile"
        self.busy = False
        self.session = 0
        self.timer = QTimer(mw)
        self.timer.setInterval(120000)
        self.timer.timeout.connect(self.poll)
        self.menu = mw.form.menuTools.addMenu("Send to Anki — reMarkable")
        self.menu.addAction("Import now").triggered.connect(self.manual)
        self.toggle = self.menu.addAction("Enable automatic import")
        self.toggle.triggered.connect(self.toggle_auto)
        self.pending_sync = None
        self.deadline = QTimer(mw)
        self.deadline.setSingleShot(True)
        self.deadline.timeout.connect(self.resume_sync)
        gui_hooks.profile_did_open.append(self.open)
        gui_hooks.profile_will_close.append(self.close)
        gui_hooks.top_toolbar_did_init_links.append(self.bind_sync)

    def bind_sync(self, links, toolbar):
        original = toolbar.link_handlers.get("sync")
        if original and not getattr(original, "_remarkable", False):

            def clicked():
                if not self.paired() or mw.media_syncer.is_syncing():
                    return original()
                if self.pending_sync is None:
                    self.pending_sync = original
                    self.deadline.start(10000)
                    self.poll()

            clicked._remarkable = True
            toolbar.link_handlers["sync"] = clicked

    def resume_sync(self):
        self.deadline.stop()
        callback, self.pending_sync = self.pending_sync, None
        if callback and mw.col:
            callback()

    def permitted(self):
        return bool(mw.col and mw.pm.name) and all(
            not path.exists() or path.read_text() == mw.pm.name
            for path in [self.base / "profile", self.enabled]
        )

    def paired(self):
        return (
            self.permitted()
            and (self.base / "reader").is_file()
            and (self.base / "profile").is_file()
        )

    def update_label(self):
        self.toggle.setText(
            "Disable automatic import" if self.timer.isActive() else "Enable automatic import"
        )

    def open(self):
        self.session += 1
        if self.enabled.exists() and self.paired():
            self.timer.start()
            self.poll()
        self.update_label()

    def close(self):
        self.timer.stop()
        self.deadline.stop()
        self.pending_sync = None
        self.session += 1

    def toggle_auto(self):
        if self.timer.isActive():
            self.timer.stop()
            self.enabled.unlink(missing_ok=True)
        elif self.paired():
            self.enabled.write_text(mw.pm.name)
            self.timer.start()
            self.poll()
        else:
            return showInfo("Connect via USB and use Import now first.")
        self.update_label()

    def manual(self):
        if not self.permitted():
            return showInfo("Open the paired Anki profile first.")
        self.poll(True)

    def poll(self, manual=False):
        if self.busy:
            if manual:
                tooltip("Import already in progress.")
            return
        if not self.permitted() or legacy_running():
            self.resume_sync()
            if manual:
                showInfo("Check the paired profile and pause the previous importer.")
            return
        paired = self.paired()
        if not paired and not manual:
            return self.resume_sync()
        self.busy = True
        session = self.session
        collection = mw.col
        added = []

        def finish(message):
            self.busy = False
            if session != self.session:
                return
            if manual or added:
                tooltip(message)
            # CollectionOp notifies Anki of changes after its success callback.
            QTimer.singleShot(0, self.resume_sync)

        def download():
            if not paired:
                pair(self.base)
            return fetch(self.base)

        def received(future):
            if session != self.session or mw.col is not collection or not self.permitted():
                return finish("Profile changed.")
            try:
                batch, errors = future.result()
                if not paired:
                    (self.base / "profile").write_text(mw.pm.name)
            except Exception as exc:
                return finish(
                    f"Tablet unavailable ({type(exc).__name__}). Check USB or Wi-Fi on port 2226."
                )

            def complete(_):
                message = f"Imported {len(added)} reMarkable cards."
                if errors:
                    message += f" {len(errors)} pending ({errors[0]})."
                finish(message)

            if not batch:
                return complete(None)

            def apply(col):
                if col is not collection or session != self.session:
                    raise RuntimeError("Profile changed")
                return import_batch(col, self.base, batch, added)

            def failed(exc):
                finish(f"Import failed ({type(exc).__name__}). Pending items will be retried.")

            CollectionOp(parent=mw, op=apply).success(complete).failure(failed).run_in_background()

        mw.taskman.run_in_background(download, received, uses_collection=False)


def register():
    Controller()
