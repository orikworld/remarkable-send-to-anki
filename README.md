# Send to Anki for reMarkable Paper Pro

Turn a PDF passage into a reading card without leaving the page. Circle it
with the built-in **Capture** tool. The text-only **Anki** button
appears beside **Clear clipboard** on the clipboard bar. There is no countdown. Send it
while the captured page is open and the selection is still on the clipboard.

You can also select text in a PDF and tap the Anki icon in the selection menu.
The menu closes 1.5 seconds after the checkmark appears.
That queues the selected text as the card front; the book title, author, PDF
page and date appear on the back. The button has no text label. A checkmark
shows a saved queue item, and a warning icon lets you retry a failed save.

Tap **Queued** to dismiss the bar after saving. **Retry**
lets you retry a failed save. Clearing or replacing the clipboard removes
the action and leaves already queued cards intact.

Capture cards show a rectangular crop of the original PDF on the front. Text
selection cards show the selected text. Both include the book title, author
when available, original PDF page and UTC capture date on the back. Cards go
into **Books → Book title**. Handwriting and highlights added on the tablet
are outside the original PDF and will not appear in Capture crops.

**Experimental v0.1.0 · Paper Pro · OS 3.29.1.0 only.** The tablet extension
works independently of Companion Notebook. A computer handles PDF rendering
and delivery. You can capture offline and transfer later. Keep the book
downloaded and unchanged until the transfer finishes.

## Install the tablet extension

Back up your documents first. This project assumes a working reManager/XOVI
setup. Enabling developer mode on a stock tablet can erase local data.

When available in the Vellum catalog, install **Send to Anki** with reManager
and restart the UI after closing documents. The package depends on
`qt-resource-rebuilder`. It does not install a network listener, change SSH
settings or require a cloud account.

For manual testing before catalog availability, verify the exact OS and
model, then run these commands from the repository using trusted USB SSH
with XOVI and qt-resource-rebuilder already installed. Avoid installing a
second copy if you use the catalog package.

```sh
ssh root@10.11.99.1 'mkdir -p /home/root/.local/lib/send-to-anki /home/root/.local/share/send-to-anki/queue && chmod 700 /home/root/.local/share/send-to-anki/queue'
scp -O read-queue.sh root@10.11.99.1:/home/root/.local/lib/send-to-anki/
scp -O send-to-anki.qmd root@10.11.99.1:/home/root/xovi/exthome/qt-resource-rebuilder/
scp -O anki.png root@10.11.99.1:/home/root/.local/share/send-to-anki/
```

Restart mods in reManager. Install only `send-to-anki.qmd` on the tablet.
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
After a disconnect, rerun the watcher. Capture identifiers and local receipts
prevent duplicates on retry. Anki Desktop handles any AnkiWeb sync you enable.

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
  contain title, identifiers, time and coordinates. They stay on the tablet
  after import. Back them up before uninstalling or changing firmware.
- Original files live in `/home/root/.local/share/remarkable/xochitl/`.
  The desktop tool temporarily copies the full selected PDF and its index
  to your computer. It does not modify tablet documents. It skips or rejects
  unmatched pages and aspect ratios. Only process PDFs you trust.
- The watcher stores connection settings and receipts in `~/.send-to-anki/`.
  Stop it before removal. Uninstall via reManager or remove only the two
  manually installed files above and restart mods. Existing Anki notes remain.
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

The original integration ran on a Paper Pro with 3.29.0.153. The standalone
release has offline composition and fixture coverage. It still needs
independent hardware feedback. This project is unaffiliated with reMarkable
and Anki.

## License

Original project files are MIT licensed. Third-party packages retain their
own licenses, including PyMuPDF (AGPL or commercial). The tablet package
does not bundle the desktop dependencies.
