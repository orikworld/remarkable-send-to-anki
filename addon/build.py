"""Build only from reviewed source files. Never archive a user's pairing data."""

import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]


def build(output: Path):
    manifest = {"package": "remarkable_anki", "name": "Send to Anki — reMarkable"}
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest))
        archive.writestr("__init__.py", "from .ui import register\nregister()\n")
        for name in ("ui", "transport", "importer", "render"):
            archive.write(ROOT / "addon" / f"{name}.py", f"{name}.py")
        for name in ("__init__", "cards", "models", "receipts"):
            archive.write(ROOT / "desktop" / f"{name}.py", f"desktop/{name}.py")
        archive.write(ROOT / "LICENSE", "LICENSE")


if __name__ == "__main__":
    build(ROOT / "remarkable_anki.ankiaddon")
