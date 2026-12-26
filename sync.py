"""Import queued Paper Pro captures and text selections into Anki."""

import argparse
import json
import logging
import os
import sqlite3
import subprocess
import tempfile
import time
from pathlib import Path

from desktop import anki_connect, receipts
from desktop.anki_connect import FIELDS as FIELDS
from desktop.anki_connect import MODEL as MODEL
from desktop.cards import identity
from desktop.models import Selection, snapshot, validate
from desktop.pdf import page_number, read_page
from desktop.pdf import pdf as pdf
from desktop.tablet import ENTRY, remote

BASE = Path.home() / ".send-to-anki"
log = logging.getLogger(__name__)


def api(action: str, **params):
    return anki_connect.request(BASE, action, **params)


def deliver(item: Selection, page: int, image: bytes | None, author: str, profile: str) -> None:
    anki_connect.deliver(api, item, page, image, author, profile)


def fetch_pdf(host: str, name: str, folder: Path, document: str) -> Path:
    source = folder / (document + ".pdf")
    if not source.exists():
        # A failed transfer must never become a cached PDF.
        partial = source.with_suffix(".part")
        with partial.open("wb") as output:
            remote(host, "pdf:" + name, output)
        partial.rename(source)
    return source


def import_entry(db: sqlite3.Connection, host: str, name: str, folder: Path, profile: str) -> None:
    item = json.loads(remote(host, "entry:" + name))
    validate(item)
    key = identity(item)
    if not receipts.has_capture(db, key):
        if item.get("kind") in ("image", "text"):
            page, image, author = snapshot(item)
        else:
            content = json.loads(remote(host, "content:" + name))
            page = page_number(content, item)
            source = fetch_pdf(host, name, folder, item["doc"])
            image, author = read_page(source, page, item)
        deliver(item, page, image, author, profile)
    receipts.record(db, name, key)


def run() -> str:
    profile = (BASE / "profile").read_text()
    if api("getActiveProfile") != profile:
        return "waiting for profile"
    for host in (BASE / "hosts").read_text().splitlines():
        try:
            names = remote(host, "list").decode().splitlines()
            break
        except subprocess.SubprocessError:
            continue
    else:
        log.warning("Queue unavailable. Check SSH connectivity and the tablet reader service.")
        return "waiting for tablet"

    success = failures = 0
    reason = ""
    with (
        receipts.open_receipts(BASE / "receipts.db") as db,
        tempfile.TemporaryDirectory(dir=BASE) as folder,
    ):
        for name in names:
            if not ENTRY.fullmatch(name) or receipts.has_file(db, name):
                continue
            try:
                import_entry(db, host, name, Path(folder), profile)
                success += 1
            except Exception as exc:
                # A single broken entry must not block the rest of the queue.
                failures += 1
                reason = type(exc).__name__
                log.warning("Queue item %s pending (%s)", name, reason)
    return f"ready: {success} processed, {failures} pending {reason}"


def main() -> None:
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--setup",
        metavar="SSH_HOST",
        help="Test an existing SSH connection and select the current Anki profile",
    )
    parser.add_argument(
        "--watch", action="store_true", help="Repeat every two minutes until interrupted"
    )
    args = parser.parse_args()
    BASE.mkdir(mode=0o700, exist_ok=True)
    if args.setup:
        remote(args.setup, "list")
        profile = api("getActiveProfile")
        if not profile:
            raise RuntimeError("Open your Anki profile first")
        if (BASE / "profile").exists() and (BASE / "profile").read_text() != profile:
            raise RuntimeError("This installation is already paired with another profile")
        (BASE / "profile").write_text(profile)
        (BASE / "hosts").write_text(args.setup + "\n")
        print("Connected. Run sync.py to import queued captures.")
        return
    if not (BASE / "hosts").exists():
        parser.error("Run --setup with a trusted SSH host first")
    while True:
        try:
            result = run()
        except ConnectionError:
            result = "waiting for Anki"
        except (RuntimeError, OSError, ValueError) as exc:
            result = "retry: " + type(exc).__name__
        print(result, flush=True)
        if not args.watch:
            return
        time.sleep(120)


if __name__ == "__main__":
    main()
