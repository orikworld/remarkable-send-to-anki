"""Restricted queue requests and direct USB export."""

import json
import re
import subprocess
from pathlib import Path
from typing import BinaryIO

from .models import validate

QUEUE = "/home/root/.local/share/send-to-anki/queue"
LIBRARY = "/home/root/.local/share/remarkable/xochitl"
ENTRY = re.compile(r"[0-9]+-[0-9]+\.json")


def remote(host: str, command: str, output: BinaryIO | None = None) -> bytes | None:
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._@-]*", host):
        raise ValueError("Invalid SSH destination, use a host alias for IPv6")
    if command != "list" and not re.fullmatch(r"(entry|pdf|content):[0-9]+-[0-9]+[.]json", command):
        raise ValueError("Invalid request")
    argv = [
        "ssh",
        "-T",
        "-oBatchMode=yes",
        "-oConnectTimeout=5",
        "-oStrictHostKeyChecking=yes",
        "-oClearAllForwardings=yes",
        host,
        "/bin/bash",
        "/home/root/.local/lib/send-to-anki/read-queue.sh",
        command,
    ]
    return subprocess.run(
        argv,
        check=True,
        stdin=subprocess.DEVNULL,
        stdout=output or subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=180 if output else 15,
    ).stdout


def fetch(folder: Path) -> list[dict]:
    # Only the user's USB tablet via an already trusted SSH connection.
    def read(command, target=None):
        return subprocess.run(
            [
                "ssh",
                "-oBatchMode=yes",
                "-oStrictHostKeyChecking=yes",
                "-oConnectTimeout=6",
                "root@10.11.99.1",
                command,
            ],
            check=True,
            stdout=target or subprocess.PIPE,
        ).stdout

    files = read(f"ls -1 {QUEUE}").decode().splitlines()
    items = []
    for name in files:
        if ENTRY.fullmatch(name):
            item = json.loads(read(f"cat {QUEUE}/{name}"))
            validate(item)
            items.append(item)
    for key in {i["doc"] for i in items if i.get("kind", "capture") == "capture"}:
        for ext in (".content", ".pdf"):
            with (folder / (key + ext)).open("wb") as file:
                read(f"cat {LIBRARY}/{key}{ext}", file)
    return items
