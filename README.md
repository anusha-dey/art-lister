# Art Lister

A small app that runs on your own computer. Add an artwork once (photos, details, one description, one set of tags) and save it. Each site's version is built from that: the Etsy title (≤140), eBay title (≤80) and eBay item details are generated, with an optional custom title per site. Then click **Upload to Etsy** or **Upload to eBay** (drafts; publishing happens on the site). Saatchi Art has no app access, so its card copies ready-made instructions for **ChatGPT in Chrome**. The app tracks the status and link of every piece on every site.

It runs only on this computer (`http://localhost:8765`) and never publishes anything without you.

## For the artist: everyday use

1. Double-click **Art Lister** on the desktop. Your browser opens to the app.
2. Click **+ Add new art**. Add photos, the details, a description and tags (or click **Suggest a description and tags**), then click **Save**.
3. Check **How it will look on each site**. Change a title only if you want to.
4. Now or any time later (open the piece from **My art**): click **Upload to Etsy** or **Upload to eBay**. For Saatchi, click **Copy instructions for ChatGPT**, paste them into ChatGPT in Chrome, and add the photos when it asks.
5. Under **Where it's listed**, record Saatchi (or anything you listed yourself) with its link.

Keep the small black window open while you use the app. Close it when you're done.

## For the maintainer

### Status

| Phase | What | State |
|---|---|---|
| 1 | Skeleton, settings, start scripts | ✅ |
| 2 | Inventory (local file or Google Sheet) + photo upload | ✅ |
| 3 | One form (single title/description/tags → generated per-site versions), checks, upload buttons, per-site status tracking, ChatGPT-in-Chrome instructions for Saatchi | ✅ |
| 4 | Connect Etsy / eBay (one-time OAuth) | next |
| 5 | Create Etsy / eBay drafts | |
| 6 | Mark sold → end other listings | |
| 7 | Packaging, update button, her guide | |

### Run it while developing

```bash
uv run --python 3.12 -m art_lister        # opens http://localhost:8765
uv run --extra dev pytest                 # tests
```

To keep dev data separate from hers, set `ART_LISTER_HOME` to a scratch folder. That folder holds `settings.json`, and you can point `data_dir` anywhere.

### Setting up her Windows PC

1. Install Git, then clone this repo into a normal (non-OneDrive) folder such as `C:\Users\<her>\Apps\art-lister`.
2. Double-click `Start Art Lister.bat`. The first run installs `uv` and Python automatically.
3. Right-click `scripts\make-desktop-shortcut.ps1` and choose **Run with PowerShell** to put an **Art Lister** icon on the desktop.
4. In **Settings**, add her artist name.

### Where things live

| What | Where | Synced? |
|---|---|---|
| Code | this repo | GitHub |
| Settings | `%APPDATA%\ArtLister\settings.json` (Windows), `~/.art-lister/` (Mac/Linux) | no |
| Etsy/eBay keys and sign-in tokens | OS keychain (Windows Credential Manager), service `art-lister` | no |
| Photos + `inventory.json` | `<OneDrive>\ArtLister\data\` (auto-detected; falls back to `~/ArtLister/data`) | **yes, OneDrive** |

Sheet columns: one `Title`, `Description`, `Tags`; optional `Etsy title (custom)` / `eBay title (custom)` (blank = automatic). Per-site tracking: `Etsy status`, `Etsy uploaded`, `Etsy link` (same for eBay and Saatchi). Status values: blank (not uploaded), `draft`, `listed`, `ended`, `sold`. The overall `Status` column is worked out from these.

Photos are stored as `photos/<ID>/original/NN.ext` (untouched upload) and `photos/<ID>/web/NN.jpg` (rotated upright, max 3000px, metadata and GPS location removed). The web copies are what get sent to marketplaces.

### Inventory: local file or Google Sheet

The default is `inventory.json` in the data folder, which needs no setup. To use a Google Sheet instead:

1. In Google Cloud, create a project, enable the **Google Sheets API**, create a **service account**, and download its JSON key. Keep the key **outside** OneDrive, e.g. `%APPDATA%\ArtLister\`.
2. Create a sheet and share it with the service account's email as **Editor**.
3. In **Settings → Google Sheet setup**, paste the sheet ID and the key file path, then switch "Inventory is kept in" to Google Sheet.

The app creates the header row itself and adds any missing columns.

### Safety

- The server listens on `127.0.0.1` only, rejects other `Host` headers (DNS-rebinding protection), and rejects form posts coming from other websites.
- Nothing is published or ended automatically. Etsy and eBay will be **drafts only**, and publishing needs an explicit click.
- No AI and no AI keys: suggested text is built from her own details with simple templates.
- No secrets in the repo (see `.gitignore`).

### Layout

```
art_lister/
  app.py        web routes
  config.py     per-machine settings, OneDrive detection
  secrets.py    keychain access
  models.py     Artwork record + sheet columns
  storage.py    LocalStore / SheetsStore
  photos.py     upload, resize, strip metadata, reorder
  listings.py   per-site rules, checks, fill-from-details suggestions
  templates/, static/
tests/
Start Art Lister.bat / .command
scripts/make-desktop-shortcut.ps1
```
