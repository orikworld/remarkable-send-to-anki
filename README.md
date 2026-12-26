# Send to Anki for reMarkable Paper Pro

[Try the experimental Anki Desktop add-on](addon/README.md) for direct import without AnkiConnect.

Create Anki cards from PDFs, EPUBs and notebooks on your reMarkable Paper Pro.

**Experimental · Paper Pro · reMarkable OS 3.29.1.0 only**

| To save | On the tablet | Card front |
| --- | --- | --- |
| A diagram, formula or passage | Circle it with **Capture**, then tap **Anki** beside **Clear clipboard**. | A rectangular crop of the visible document viewport, including visible ink. |
| Selectable text | Press and hold a word, extend the selection, then tap the Anki icon near **Copy**. | The selected text. |

The back shows the document title, page number at capture time
and capture date in UTC. Cards appear under **Remarkable → Document title** in Anki.

**Queued** or a checkmark means the tablet saved your selection locally.
You can keep reading offline. New entries include the image or text. Keep the original PDF available for older coordinate-based captures.
Capture requires the native Capture tool. The text action appears only when the device offers its text selection menu.

- **Capture** · Tap **Queued** to dismiss the bar. It stays open until you
  dismiss it or change the clipboard or page. Tap **Retry** if saving fails.
- **Text selection** · The menu closes 1.5 seconds after the checkmark appears.
  Tap the warning icon to retry a failed save.

## Install the tablet extension

Back up your documents first. This project assumes a working reManager/XOVI
setup. Enabling developer mode on a stock tablet can erase local data.

### Install the mod and USB/Wi-Fi reader together

Use a Paper Pro running **3.29.1.0** with XOVI, `qt-resource-rebuilder`
and a current hashtable in reManager. Connect by USB. Verify the tablet's
SSH host key and confirm you can log in with `ssh root@10.11.99.1`.
Run this from the repository on macOS or Linux.

```sh
bash install.sh
```

Close open documents and restart mods in reManager. Keep `install.sh` at the repository root alongside the `remarkable/` directory.
The installer copies
the QMD, icon, queue reader and XOVI hooks. It creates a dedicated Ed25519
key at `~/.send-to-anki/reader`. Only the public key goes to the tablet.
To reuse an existing dedicated key, run `bash install.sh /path/to/reader`
and use that private key path in the SSH configuration below. The installer
refuses a different key if the tablet is already paired.

The reader listens on TCP 2226 over USB and Wi-Fi. It allows the paired
key to list queue entries and read them and their associated PDF and index
files. It does not provide an interactive shell. For an offline-only
installation without a listener, use the manual steps below.

Add these entries to `~/.ssh/config` on your computer. Replace the Wi-Fi
hostname if your tablet uses a different name.

```sshconfig
Host anki-usb
    HostName 10.11.99.1
Host anki-wifi
    HostName imx8mm-ferrari.local
Host anki-usb anki-wifi
    User root
    Port 2226
    IdentityFile ~/.send-to-anki/reader
    IdentitiesOnly yes
    HostKeyAlias 10.11.99.1
    StrictHostKeyChecking yes
    ClearAllForwardings yes
```

Run `ssh anki-usb list` or `ssh anki-wifi list`. An empty queue prints
nothing. Both connections use the tablet host key verified over USB.

### After firmware updates

The reader and pairing live under `/home/root/.local/lib/send-to-anki/`.
On each mod start, XOVI runs `scripts/pre-start/send-to-anki.sh` to
recreate the socket units in `/run/systemd/system`. Switching to stock
mode stops those runtime listeners. No writable system partition is needed.
An older system-installed reader keeps its port until a firmware upgrade
removes it. The hook then starts the runtime reader on the next mod start.

Recovery depends on the home partition surviving and XOVI starting.
If an update disables mods, re-enable them in reManager and refresh the
hashtable. Check QMD support for the new OS before restarting mods.
Restoring the reader does not port the UI patch to a new firmware version.
To diagnose the reader over USB, run
`ssh root@10.11.99.1 'systemctl status send-to-anki-usb.socket send-to-anki-wifi.socket'`.

### Manual installation without the network service

```sh
ssh root@10.11.99.1 'mkdir -p /home/root/.local/lib/send-to-anki /home/root/.local/share/send-to-anki/queue && chmod 700 /home/root/.local/share/send-to-anki/queue'
scp -O remarkable/read-queue.sh root@10.11.99.1:/home/root/.local/lib/send-to-anki/
scp -O remarkable/send-to-anki.qmd root@10.11.99.1:/home/root/xovi/exthome/qt-resource-rebuilder/
scp -O remarkable/anki.png root@10.11.99.1:/home/root/.local/share/send-to-anki/
```

Close open documents and restart mods in reManager. Load only one QMD, `send-to-anki.qmd`.
The icon is loaded from `/home/root/.local/share/send-to-anki/anki.png`.
The readable `remarkable/capture.qmd` is the source for the same patch.

## Set up your computer

Use Python 3.11 or newer and OpenSSH on macOS or Linux. Download this
repository, open a terminal in the extracted folder and run the following commands.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
```

Choose **one** delivery method per collection to avoid duplicate notes.

### Automatic delivery with AnkiConnect

1. Install [AnkiConnect](https://ankiweb.net/shared/info/2055492159) in Anki
   Desktop, restart Anki and open the intended profile. Keep the API on
   `127.0.0.1:8765`. If using an API key, put it in a private file named
   `~/.send-to-anki/api-key` readable only by your account.
2. Use an existing trusted, noninteractive SSH connection. Verify the
   tablet's host key before pairing. Use `anki-usb` or `anki-wifi` with the bundled reader.
   For a manual installation, use your existing SSH destination instead.
   Password-only reManager sessions do not provide unattended SSH.
3. With Anki open, run both commands.

```sh
python sync.py --setup anki-usb
python sync.py --watch
```

To switch to Wi-Fi, stop the watcher and run `python sync.py --setup anki-wifi` before restarting it.
Keep the watcher running to check every two minutes. Stop with Ctrl+C.
Use `python sync.py` for one pass. The first successful import creates a
Paper Pro Capture note type. It will wait if a different profile is open.
The watcher retries after a disconnect. Local receipts prevent duplicate imports.

### Find your cards and sync to a phone

1. Keep Anki Desktop open with the watcher running and the tablet reachable.
2. In Anki Desktop, open **Browse** and search for `note:"Paper Pro Capture"`.
3. Sync Anki Desktop with AnkiWeb, then sync your phone. A phone sync alone
   cannot fetch selections still on the tablet.

If cards are missing, run `python sync.py` once with the watcher stopped.

| Status | What to check |
| --- | --- |
| `waiting for tablet` | Check USB or Wi-Fi and the SSH host used during setup. After a firmware update, verify the reader and any custom SSH service are still installed. |
| `waiting for Anki` or `waiting for profile` | Open the paired profile in Anki Desktop and check AnkiConnect. |
| `pending` above zero | For legacy crops, check that the original PDF and its index are available. Update `read-queue.sh` on the tablet along with `sync.py` and `export.py` on the computer for text support. |
| `0 processed, 0 pending` | No new entries needed importing on this pass. Previously imported files stay in the queue. |

### Manual import without AnkiConnect

```sh
python export.py --usb Reading.apkg
```

Import the package in Anki. This option also needs trusted noninteractive
USB SSH. Without SSH keys, use the reManager file browser to copy the queue
files into `input/queue/`. Only for legacy coordinate entries, copy its matching
`<doc>.pdf` and `<doc>.content` into `input/`, then run
`python export.py --local input Reading.apkg`. The `doc` field in each
JSON file identifies the document. Use a fresh output filename each time.

## Privacy and removal

- The queue is stored in `/home/root/.local/share/send-to-anki/queue/`. Entries
  contain title, identifiers, time and a PNG crop, selected text or legacy crop coordinates. They stay on the tablet
  after import. Back them up before uninstalling or changing firmware.
- Original files live in `/home/root/.local/share/remarkable/xochitl/`.
  For legacy crops the desktop tool temporarily copies the full selected PDF and its index
  to your computer. It does not modify tablet documents. It skips or rejects
  unmatched pages and aspect ratios. Only process PDFs you trust.
- The watcher stores connection settings and receipts in `~/.send-to-anki/`.
  Stop it before removal. For a bundled install, run the following over
  USB to disable the runtime reader and remove its hooks. This keeps the
  queue and pairing intact. A separately installed system reader has its
  own lifecycle.

  ```sh
  ssh root@10.11.99.1 'bash /home/root/.local/lib/send-to-anki/reader-service.sh stop && rm -f /home/root/xovi/scripts/pre-start/send-to-anki.sh /home/root/xovi/scripts/pre-stock/send-to-anki.sh'
  ```

- Remove `send-to-anki.qmd`, `anki.png` and
  `read-queue.sh` from their installation paths and restart mods. Existing Anki notes remain.
- If the button is missing, confirm the exact OS, a supported Capture or text selection, active XOVI
  and the correct QMD. If the queue fails, check write access and the
  qt-resource-rebuilder local file settings. For a pending item, check the
  original PDF is still on the device and the correct Anki profile is open.

## Development

[Architecture and development guide](docs/architecture.md)

Keep the `desktop/` directory next to `sync.py` and `export.py` when upgrading.
Install `requirements-dev.txt` and run `python -m unittest discover -v`. The tests use synthetic documents and a
simulated Anki endpoint. To rebuild the bound QMD, run `cd remarkable`, then copy `capture.qmd` to
`send-to-anki.qmd`, then run `qmldiff hash-diffs /path/to/hashtab send-to-anki.qmd`
and `qmldiff check-compatibility /path/to/hashtab send-to-anki.qmd` using
the matching private firmware table. Never commit firmware or personal data.

This project is unaffiliated with reMarkable and Anki.

## License

Original project files are MIT licensed. Third-party packages retain their
own licenses, including PyMuPDF (AGPL or commercial). The tablet package
does not bundle the desktop dependencies.
