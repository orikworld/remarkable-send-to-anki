"""Read through the forced command on port 2226. Never use an admin key to poll."""

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

from .desktop import receipts
from .desktop.cards import identity
from .desktop.models import page_number, snapshot, validate

USB = "10.11.99.1"
MDNS = "imx8mm-ferrari.local"
ENTRY = re.compile(r"[0-9]+-[0-9]+\.json")
HOST = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:%-]*")


def state_dir():
    default = Path.home() / ".send-to-anki"
    previous = Path.home() / "Library/Application Support/CompanionAnki"
    if (previous / "reader").is_file() and not (default / "reader").exists():
        return previous
    return default


def read(base, host, request, output=None):
    if not HOST.fullmatch(host) or (
        request != "list" and not re.fullmatch(r"(entry|pdf|content):[0-9]+-[0-9]+\.json", request)
    ):
        raise ValueError("Invalid tablet request")
    cmd = [
        "ssh",
        "-T",
        "-F",
        os.devnull,
        "-p",
        "2226",
        "-i",
        str(base / "reader"),
        "-oIdentitiesOnly=yes",
        "-oBatchMode=yes",
        "-oConnectTimeout=2",
        "-oAddressFamily=inet" if host == MDNS else "-oAddressFamily=any",
        "-oStrictHostKeyChecking=yes",
        "-oHostKeyAlias=" + USB,
        "-oUpdateHostKeys=no",
        "-oClearAllForwardings=yes",
        "root@" + host,
        request,
    ]
    return subprocess.run(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=output or subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=True,
        timeout=180 if output else 15,
    ).stdout


def hosts(base):
    saved = (base / "hosts").read_text().splitlines() if (base / "hosts").is_file() else []
    return dict.fromkeys([MDNS, USB, *filter(HOST.fullmatch, saved)])


def pair(base):
    base.mkdir(mode=0o700, parents=True, exist_ok=True)
    key = base / "reader"
    if not key.exists():
        subprocess.run(
            ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "send-to-anki", "-f", str(key)],
            check=True,
            stdin=subprocess.DEVNULL,
            timeout=15,
        )
    try:
        read(base, USB, "list")
        return
    except subprocess.SubprocessError:
        pass
    # Only for first setup on a trusted USB connection with the tablet package installed.
    public = subprocess.check_output(["ssh-keygen", "-y", "-P", "", "-f", str(key)], timeout=10)
    public = b" ".join(public.split()[:2])
    if not re.fullmatch(rb"ssh-ed25519 [A-Za-z0-9+/]{68}", public):
        raise ValueError("Expected an Ed25519 reader key")
    setup = """set -eu
umask 077
cd /home/root/.local/lib/send-to-anki
test -x reader-service.sh && test -x read-queue.sh
test ! -e /usr/lib/systemd/system/companion-anki.socket
mkdir -p auth
read -r key
if test -e auth/authorized_keys; then
    grep -Fqx "no-port-forwarding,no-agent-forwarding,no-X11-forwarding,no-pty $key" auth/authorized_keys
else
    set -C
    echo "no-port-forwarding,no-agent-forwarding,no-X11-forwarding,no-pty $key" > auth/authorized_keys
fi
bash reader-service.sh
systemctl start send-to-anki-usb.socket
"""
    subprocess.run(
        [
            "ssh",
            "-T",
            "-oBatchMode=yes",
            "-oStrictHostKeyChecking=yes",
            "-oConnectTimeout=5",
            "-oClearAllForwardings=yes",
            "root@" + USB,
            setup,
        ],
        input=public + b"\n",
        check=True,
        timeout=30,
    )
    read(base, USB, "list")


def prepare(base, host, name, folder):
    item = json.loads(read(base, host, "entry:" + name))
    validate(item)
    if item.get("kind") in ("text", "image"):
        return item, snapshot(item)
    from .render import render

    page = page_number(json.loads(read(base, host, "content:" + name)), item)
    path = folder / (item["doc"] + ".pdf")
    if not path.exists():
        partial = path.with_suffix(".part")
        with partial.open("wb") as output:
            read(base, host, "pdf:" + name, output)
        partial.replace(path)
    return item, render(path, page, item)


def fetch(base):
    for host in hosts(base):
        try:
            names = read(base, host, "list").decode().splitlines()
            break
        except subprocess.SubprocessError:
            continue
    else:
        raise ConnectionError("Tablet unavailable")
    batch = []
    failures = []
    with receipts.open_receipts(base / "receipts.db") as db, tempfile.TemporaryDirectory() as tmp:
        for name in names:
            if not ENTRY.fullmatch(name) or receipts.has_file(db, name):
                continue
            try:
                item, data = prepare(base, host, name, Path(tmp))
                batch.append((name, identity(item), item, data))
                if len(batch) >= 5:
                    break
            except Exception as exc:
                failures.append(type(exc).__name__)
    return batch, failures
