"""Anki Tools menu and per-profile background polling."""

import os
import subprocess
import sys

from aqt import gui_hooks, mw
from aqt.operations import CollectionOp
from aqt.qt import QInputDialog, QTimer
from aqt.utils import showInfo, tooltip

from .importer import import_batch
from .transport import HOST, fetch, hosts, pair, read, state_dir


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
        for label, func in [
            ("Pair via USB…", self.setup),
            ("Test connection", self.test),
            ("Set Wi-Fi address…", self.address),
            ("Import now", lambda: self.poll(True)),
            ("Enable automatic import", self.enable),
            ("Pause automatic import", self.pause),
        ]:
            self.menu.addAction(label).triggered.connect(lambda checked=False, fn=func: fn())
        gui_hooks.profile_did_open.append(self.open)
        gui_hooks.profile_will_close.append(self.close)

    def permitted(self):
        return bool(mw.col and mw.pm.name) and all(
            not path.exists() or path.read_text() == mw.pm.name
            for path in [self.base / "profile", self.enabled]
        )

    def open(self):
        self.session += 1
        if self.enabled.exists() and self.permitted():
            self.timer.start()
            self.poll()

    def close(self):
        self.timer.stop()
        self.session += 1

    def pause(self):
        if self.permitted():
            self.close()
            self.enabled.unlink(missing_ok=True)
            tooltip("Automatic import paused")

    def paired(self):
        return (
            self.permitted()
            and (self.base / "reader").is_file()
            and (self.base / "profile").is_file()
        )

    def enable(self):
        if not self.paired():
            return showInfo("Pair first and open the paired profile.")
        if legacy_running():
            return showInfo("Pause the existing Mac watcher before enabling automatic import.")
        self.enabled.write_text(mw.pm.name)
        self.timer.start()
        self.poll(True)

    def address(self):
        if not self.permitted():
            return showInfo("Open the paired profile first.")
        host, ok = QInputDialog.getText(mw, "reMarkable", "Wi-Fi hostname or IP address")
        if ok and HOST.fullmatch(host.strip()):
            self.base.mkdir(mode=0o700, parents=True, exist_ok=True)
            path = self.base / "hosts"
            path.write_text("\n".join(dict.fromkeys([host.strip(), *hosts(self.base)])) + "\n")
            self.test()

    def work(self, task, success, manual):
        if not self.permitted():
            if manual:
                showInfo("Open the paired profile first.")
            return
        if self.busy:
            if manual:
                tooltip("A tablet operation is already running.")
            return
        self.busy = True
        session = self.session

        def done(future):
            self.busy = False
            if self.session != session or not self.permitted():
                return
            try:
                result = future.result()
            except Exception as exc:
                if manual:
                    showInfo(
                        f"Tablet unavailable ({type(exc).__name__}). Check USB, Wi-Fi and trusted SSH pairing."
                    )
                return
            success(result)

        mw.taskman.run_in_background(task, done, uses_collection=False)

    def setup(self):
        def paired(_):
            (self.base / "profile").write_text(mw.pm.name)
            showInfo("USB pairing verified. Use Import now or enable automatic import.")

        self.work(lambda: pair(self.base), paired, True)

    def test(self):
        def probe():
            for host in hosts(self.base):
                try:
                    return len(read(self.base, host, "list").splitlines())
                except subprocess.SubprocessError:
                    continue
            raise ConnectionError()

        self.work(
            probe,
            lambda n: showInfo(f"Connected. {n} queue files including previously imported items."),
            True,
        )

    def poll(self, manual=False):
        if not self.paired():
            if manual:
                showInfo("Pair via USB first and open the paired profile.")
            return
        if not manual and not self.timer.isActive():
            return
        if legacy_running():
            if manual:
                showInfo(
                    "Pause the existing Mac watcher before importing. Test connection is available."
                )
            return

        def received(result):
            batch, errors = result
            added = []

            def complete(_):
                self.busy = False
                if manual or added:
                    status = f"Imported {len(added)} reMarkable cards."
                    if errors:
                        status += f" {len(errors)} pending ({errors[0]})."
                    tooltip(status)

            if not batch:
                return complete(None)
            self.busy = True
            collection = mw.col
            session = self.session

            def apply(col):
                if col is not collection or self.session != session:
                    raise RuntimeError("Profile changed")
                return import_batch(col, self.base, batch, added)

            def failed(exc):
                self.busy = False
                if manual:
                    showInfo(
                        f"Import failed ({type(exc).__name__}). Unprocessed items will be retried."
                    )

            CollectionOp(parent=mw, op=apply).success(complete).failure(failed).run_in_background()

        self.work(lambda: fetch(self.base), received, manual)


def register():
    Controller()
