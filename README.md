# Collector Catalog

A desktop cataloguing app for physical collections — books, vinyl, comics,
coins, stamps, cameras, and music media. Zotero-inspired three-panel layout
(collections tree, sortable item list, detail form), BibTeX (`.bib`)
import/export so your catalog round-trips with Zotero/JabRef, and online
lookups to auto-fill item details from an ISBN, DOI, barcode, or catalog number.

## Install (just want to use it)

Download from the latest
[release](https://github.com/ldpelletier-afk/collector-catalog/releases/latest).

**Mac** — get the `.dmg` for your chip (Apple menu → About This Mac: "Apple
M…" is *apple-silicon*, otherwise *intel*), open it, and drag Collector Catalog
to Applications. It isn't signed with an Apple Developer ID, so macOS blocks
the first launch: open **System Settings → Privacy & Security** and click
**Open Anyway**, or run
`xattr -cr "/Applications/Collector Catalog.app"` in Terminal.

**Windows 10/11** — run the `_windows_setup.exe`. If "Windows protected your
PC" appears, click **More info → Run anyway**. To use phone access, allow it
through the firewall when Windows asks.

Your catalog is kept in `.collector_catalog` in your home folder, separate from
the app, so installing a new version over an old one keeps everything.

## Lookup sources

- **Books by ISBN** — Open Library (free, no key), Penguin Random House API (fallback)
- **Books by DOI** — doi.org (free, no key). DOIs for single chapters and
  journal articles are refused rather than filed as books
- **Vinyl** — MusicBrainz (free, no key)
- **Games** — PriceCharting (needs a free API token)
- Discogs and PriceCharting are also used for pricing/metadata elsewhere in
  the app — see `discogs.py` / `pricecharting.py` for the (optional) tokens
  they read from the environment.

## Prerequisites

- Python 3.9+ with Tk support (`python3 -m tkinter` should open a blank
  window — on Linux this usually means installing a `python3-tk` package
  separately)

## Setup

```sh
git clone https://github.com/ldpelletier-afk/collector-catalog.git
cd collector-catalog

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run

```sh
python3 main.py
```

Your catalog database lives in `~/.collector_catalog/` (created on first
run) and never touches this repo.

## Using it from your phone

The desktop app can serve the catalog to your phone over your home Wi-Fi.
Both read and write the same database file, so there is one collection and
nothing to keep in sync.

1. On the Mac: **File → Phone Access… → Turn On**.
2. On the phone, open the address it shows (e.g. `http://192.168.1.24:8765`)
   and enter the 6-digit PIN once.
3. In Safari, **Share → Add to Home Screen** makes it open like an app.

Tap **Scan barcode** and point the camera at the back of a book. On an
iPhone this takes a photo and reads it — Safari only grants a page the
live camera over HTTPS, and this is served over plain HTTP on your own
network, so the photo is the way in. Where the browser does allow the
camera (Android, or if you ever serve this over HTTPS) it scans
continuously instead. Either way the barcode is decoded on the phone and
goes straight into the same add-by-ISBN flow.

From the phone you can search and browse the collection, add books by ISBN
with the same rapid loop as the desktop (the box clears itself for the next
one, duplicates are flagged, and a book that isn't found online can still be
filed with just its ISBN), add them by DOI, add entries by hand, and edit anything.

The server is off until you switch it on, listens only on your home network,
and is never reachable from the internet. The PIN keeps other devices on the
same Wi-Fi out; **New PIN** revokes every phone that was paired before.

## Building a standalone app

```sh
./build_app.sh
```

Produces `dist/Collector Catalog.app` on macOS (or `dist/CollectorCatalog/`
elsewhere) via PyInstaller. On first launch on macOS, right-click → Open to
get past Gatekeeper (the build isn't signed/notarized).

### Releasing

Update `VERSION` and `RELEASE_NOTES.md`, push, then run **Build** from the
repository's Actions tab (or push a matching tag, e.g. `v0.2.0`). GitHub builds
the installers, runs `--self-test` inside each installed app, and puts them on a
draft release to publish.

## Notes

- Drag-and-drop image attachments require the optional `tkinterdnd2`
  package (in `requirements.txt`); without it the app runs fine, just
  without that one feature.
- `.bib` export follows Zotero/JabRef conventions (`keywords`, `groups`,
  custom entry types like `@vinyl`) so files stay usable outside this app.
