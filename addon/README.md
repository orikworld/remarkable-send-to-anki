# Send to Anki — reMarkable

Experimental Anki Desktop add-on. Tested in a disposable collection with Anki 25.9.4 on macOS. It uses Anki's collection API and Qt PDF directly. AnkiConnect, a separate Python installation and a background importer are unnecessary.

## First test

1. Keep the paired tablet reader on port 2226. For Paper Pro OS 3.29.1.0 use the [PDF and selected text mod](https://github.com/orikworld/remarkable-send-to-anki/tree/0f14681/remarkable). Avoid experimental viewport capture builds. Notebook and EPUB image capture are unverified.
2. Open **Tools → Add-ons → Install from file**, choose **remarkable_anki.ankiaddon**, then restart Anki.
3. Stop any existing importer. On first use connect via USB, open the intended profile and select **Tools → Send to Anki — reMarkable → Import now**. This pairs if needed and imports immediately. The known macOS launch agent blocks imports while loaded.
4. The toolbar **Sync** button requests an import even when automatic import is disabled. Normal Anki sync continues if the tablet is offline or the import takes over ten seconds. Late cards need another sync. Use **Enable automatic import** to check every two minutes while Anki is open. The same action changes to **Disable automatic import**.
5. Send a new selection and look under **Remarkable → Document title** in Browse. Use normal Anki sync to transfer cards to other devices.

## Pairing and privacy

The add-on reuses an existing reader key, profile and receipts. On a new installation **Import now** requires system OpenSSH, a trusted device host key, noninteractive USB SSH access and preinstalled tablet reader scripts. It can create a local Ed25519 reader key and register its public half over USB. It refuses to replace a different pairing. A fresh install with only reManager credentials does not yet provide passwordless USB setup.

The reader tries the Paper Pro mDNS hostname over IPv4, USB and saved addresses. All addresses must match the trusted USB host key. Pairing state stays outside the archive in the local reader directory. PDF crops temporarily download the source PDF and index. Only import trusted documents. Text and embedded PNG entries need no source files.

The importer processes up to five prepared entries per pass. Previously imported captures remain skipped even if their cards were deleted. To remove the add-on, pause polling and use Anki's add-on manager. Existing cards and pairing data remain.

## Development

Run `python addon/build.py` from the repository root. Run `QT_QPA_PLATFORM=offscreen python addon/smoke.py` with Anki's Python environment to exercise the zip in an isolated collection using synthetic inputs. The test never opens the user's collection.
