"""Verify the archive sent by install.sh without connecting to a tablet."""

import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Installer(unittest.TestCase):
    def test_flat_archive_from_another_working_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            ssh = folder / "ssh"
            ssh.write_text('#!/bin/sh\ncat > "$HOME/payload.tar"\n')
            ssh.chmod(0o700)
            env = {"HOME": tmp, "PATH": f"{tmp}:/usr/bin:/bin"}
            subprocess.run(
                ["bash", ROOT / "install.sh"], cwd=tmp, env=env, check=True, capture_output=True
            )
            assets = {
                "send-to-anki.qmd",
                "anki.png",
                "read-queue.sh",
                "reader-service.sh",
                "install-tablet.sh",
            }
            with tarfile.open(folder / "payload.tar") as archive:
                self.assertCountEqual(archive.getnames(), assets | {"reader.pub"})
                for name in assets:
                    self.assertEqual(
                        archive.extractfile(name).read(), (ROOT / "remarkable" / name).read_bytes()
                    )
                self.assertTrue(
                    archive.extractfile("reader.pub").read().startswith(b"ssh-ed25519 ")
                )
