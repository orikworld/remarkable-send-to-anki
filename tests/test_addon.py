"""Verify the installable archive without importing Anki or touching a real profile."""

import importlib
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from addon.build import build


class Package(unittest.TestCase):
    def test_package(self):
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder) / "test.ankiaddon"
            build(dest)
            with ZipFile(dest) as archive:
                self.assertEqual(
                    json.loads(archive.read("manifest.json"))["package"], "remarkable_anki"
                )
                self.assertEqual(
                    set(archive.namelist()),
                    {
                        "__init__.py",
                        "manifest.json",
                        "LICENSE",
                        "ui.py",
                        "importer.py",
                        "render.py",
                        "transport.py",
                        "desktop/__init__.py",
                        "desktop/cards.py",
                        "desktop/models.py",
                        "desktop/receipts.py",
                    },
                )
                archive.extractall(folder)
            package = types.ModuleType("test_package")
            package.__path__ = [folder]
            with patch.dict(sys.modules, {"test_package": package}):
                transport = importlib.import_module("test_package.transport")
                with patch.object(transport.subprocess, "run") as run:
                    for host, command in [
                        ("-V", "list"),
                        ("tablet", "entry:../x"),
                        ("tablet", "sh"),
                    ]:
                        with self.assertRaises(ValueError):
                            transport.read(Path(folder), host, command)
                    run.assert_not_called()
                    transport.read(Path(folder), "tablet.local", "list")
                    args = run.call_args.args[0]
                    self.assertIn("-oStrictHostKeyChecking=yes", args)
                    self.assertIn("-oIdentitiesOnly=yes", args)
                    self.assertIn("2226", args)
                    self.assertEqual(args[-1], "list")
