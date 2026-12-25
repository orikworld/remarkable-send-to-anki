# Send to Anki for reMarkable Paper Pro

Create Anki cards while reading a PDF on your reMarkable Paper Pro.

**Experimental · Paper Pro · reMarkable OS 3.29.1.0 only**

| To save | On the tablet | Card front |
| --- | --- | --- |
| A diagram, formula or passage | Circle it with **Capture**, then tap **Anki** beside **Clear clipboard**. | A rectangular crop of the original PDF, without handwritten annotations or highlights. |
| Selectable text | Press and hold a word, extend the selection, then tap the Anki icon near **Copy**. | The selected text. |

The back shows the book title, author when available, original PDF page number
and capture date in UTC. Cards appear under **Books → Book title** in Anki.

**Queued** or a checkmark means the tablet saved your selection locally.
You can keep reading offline. Keep the PDF downloaded and unchanged until
your computer imports the selection.

- **Capture** · Tap **Queued** to dismiss the bar. It stays open until you
  dismiss it or change the clipboard or page. Tap **Retry** if saving fails.
- **Text selection** · The menu closes 1.5 seconds after the checkmark appears.
  Tap the warning icon to retry a failed save.

## Install the tablet extension

Back up your documents first. This project assumes a working reManager/XOVI
setup. Enabling developer mode on a stock tablet can erase local data.

Install XOVI and `qt-resource-rebuilder` through reManager. Check the exact
OS version and make sure the hashtable is current. From the repository
folder, use a trusted USB SSH connection to install the following files.
These steps use your existing SSH access and do not open a network port.

```sh
ssh root@10.11.99.1 'mkdir -p /home/root/.local/lib/send-to-anki /home/root/.local/share/send-to-anki/queue && chmod 700 /home/root/.local/share/send-to-anki/queue'
scp -O read-queue.sh root@10.11.99.1:/home/root/.local/lib/send-to-anki/
scp -O send-to-anki.qmd root@10.11.99.1:/home/root/xovi/exthome/qt-resource-rebuilder/
scp -O anki.png root@10.11.99.1:/home/root/.local/share/send-to-anki/
```

Close open documents and restart mods in reManager. Load only one QMD, `send-to-anki.qmd`.
The icon is loaded from `/home/root/.local/share/send-to-anki/anki.png`.
The readable `capture.qmd` is the source for the same patch.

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
   tablet's host key before pairing. For USB use `root@10.11.99.1`. For
   Wi-Fi use a configured SSH alias if you already have wireless SSH access.
   Password-only reManager sessions do not provide unattended SSH.
3. With Anki open, run both commands.

```sh
python sync.py --setup root@10.11.99.1
python sync.py --watch
```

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
| `pending` above zero | Check that the original PDF and its index are available. Update `read-queue.sh` on the tablet along with `sync.py` and `export.py` on the computer for text support. |
| `0 processed, 0 pending` | No new entries needed importing on this pass. Previously imported files stay in the queue. |

### Manual import without AnkiConnect

```sh
python export.py --usb Reading.apkg
```

Import the package in Anki. This option also needs trusted noninteractive
USB SSH. Without SSH keys, use the reManager file browser to copy the queue
files into `input/queue/`. For each queued document, copy its matching
`<doc>.pdf` and `<doc>.content` into `input/`, then run
`python export.py --local input Reading.apkg`. The `doc` field in each
JSON file identifies the document. Use a fresh output filename each time.

## Privacy and removal

- The queue is stored in `/home/root/.local/share/send-to-anki/queue/`. Entries
  contain title, identifiers, time and either crop coordinates or selected text. They stay on the tablet
  after import. Back them up before uninstalling or changing firmware.
- Original files live in `/home/root/.local/share/remarkable/xochitl/`.
  The desktop tool temporarily copies the full selected PDF and its index
  to your computer. It does not modify tablet documents. It skips or rejects
  unmatched pages and aspect ratios. Only process PDFs you trust.
- The watcher stores connection settings and receipts in `~/.send-to-anki/`.
  Stop it before removal. Remove `send-to-anki.qmd`, `anki.png` and
  `read-queue.sh` from their installation paths and restart mods. Existing Anki notes remain.
- If the button is missing, confirm the exact OS, a PDF page, active XOVI
  and the correct QMD. If the queue fails, check write access and the
  qt-resource-rebuilder local file settings. For a pending item, check the
  original PDF is still on the device and the correct Anki profile is open.

## Development

Run `python -m unittest discover` after installing the dependencies and
`PySide6-Essentials==6.10.3`. The tests use synthetic documents and a
simulated Anki endpoint. To rebuild the bound QMD, copy `capture.qmd` to
`send-to-anki.qmd`, then run `qmldiff hash-diffs /path/to/hashtab send-to-anki.qmd`
and `qmldiff check-compatibility /path/to/hashtab send-to-anki.qmd` using
the matching private firmware table. Never commit firmware or personal data.

This project is unaffiliated with reMarkable and Anki.

## License

Original project files are MIT licensed. Third-party packages retain their
own licenses, including PyMuPDF (AGPL or commercial). The tablet package
does not bundle the desktop dependencies.
