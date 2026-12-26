"""Exercise tablet scripts in a disposable filesystem with a fake systemctl."""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_cards import DOC, TEXT

ROOT = Path(__file__).resolve().parents[1]


class Reader(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.queue = self.root / "queue"
        self.queue.mkdir()
        self.library = self.root / "library"
        self.library.mkdir()
        self.script = (
            (ROOT / "remarkable" / "read-queue.sh")
            .read_text()
            .replace("/home/root/.local/share/send-to-anki/queue", str(self.queue))
            .replace("/home/root/.local/share/remarkable/xochitl", str(self.library))
        )

    def test_text_access_is_bound_to_the_queued_document(self):
        name = "123-1.json"
        (self.queue / name).write_text(json.dumps(TEXT, separators=(",", ":")))
        (self.library / f"{DOC}.content").write_text("index")
        command = ["bash", "-c", self.script, "reader", "content:" + name]
        self.assertEqual(subprocess.check_output(command, env={}), b"index")
        (self.queue / name).write_text(
            json.dumps(dict(TEXT, doc="../other"), separators=(",", ":"))
        )
        self.assertEqual(subprocess.run(command, env={}).returncode, 65)

    def test_runtime_units_recreated_after_reboot(self):
        # Map all absolute tablet paths to the fixture before executing the script.
        script = (ROOT / "remarkable" / "reader-service.sh").read_text()
        for prefix in ("/home/root/", "/usr/", "/etc/", "/run/"):
            script = script.replace(prefix, str(self.root) + prefix)
        for name in (
            "home/root/.local/lib/send-to-anki/auth/authorized_keys",
            "home/root/.local/lib/send-to-anki/read-queue.sh",
            "home/root/xovi/exthome/qt-resource-rebuilder/send-to-anki.qmd",
            "usr/sbin/dropbear",
            "etc/dropbear/dropbear_ed25519_host_key",
        ):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("fixture")
            path.chmod(0o700)
        control = self.root / "systemctl"
        control.write_text('#!/bin/sh\necho "$@" >> calls\n')
        control.chmod(0o700)

        def run(action):
            subprocess.run(
                ["bash", "-c", script, "reader", action],
                check=True,
                cwd=self.root,
                env={"PATH": str(self.root) + os.pathsep + "/usr/bin:/bin"},
            )

        units = self.root / "run/systemd/system"
        run("start")
        original = {f.name: f.read_text() for f in units.iterdir()}
        self.assertEqual(len(original), 4)
        self.assertIn("BindToDevice=wlan0", original["send-to-anki-wifi.socket"])
        for mode in ("usb", "wifi"):
            self.assertIn(
                "-c " + str(self.root) + "/home/root/.local/lib/send-to-anki/read-queue.sh",
                original[f"send-to-anki-{mode}@.service"],
            )
        run("stop")
        self.assertFalse(list(units.iterdir()))
        run("start")
        self.assertEqual(original, {f.name: f.read_text() for f in units.iterdir()})
        self.assertEqual((self.root / "calls").read_text().count("start --no-block"), 2)

    def test_pairing_preserves_the_original_key(self):
        script = (
            (ROOT / "remarkable" / "install-tablet.sh").read_text().split("\ncheck_device\n")[0]
        )
        script = script.replace("/home/root/", str(self.root) + "/").replace(
            "/usr/libexec/", str(self.root) + "/"
        )
        command = ["bash", "-c", script + "\ncheck_pairing"]
        key = self.root / "reader.pub"
        key.write_text("ssh-ed25519 " + "A" * 68 + "\n")
        existing = self.root / ".local/lib/send-to-anki/auth/authorized_keys"
        existing.parent.mkdir(parents=True)
        existing.write_text("no-pty " + key.read_text())
        subprocess.run(command, cwd=self.root, check=True)
        key.write_text("ssh-ed25519 " + "B" * 68 + "\n")
        result = subprocess.run(command, cwd=self.root, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"Different reader", result.stderr)
        self.assertIn("A" * 68, existing.read_text())
