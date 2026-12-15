# Art Lister

A small app that runs on your own computer. Add an artwork once (photos, details, and the listing text for each site), save it, then click **Upload to Etsy / Upload to eBay / Upload to Saatchi Art**. It keeps track of where every piece is uploaded. Etsy and eBay will upload directly as drafts once connected; Saatchi has no app access, so its button opens a copy-and-paste helper.

It runs only on this computer (`http://localhost:8765`) and never publishes anything without you.

## For the artist: everyday use

1. Double-click **Art Lister** on the desktop. Your browser opens to the app.
2. Click **+ Add new art**. Add photos, fill in the details and the text for each site (or click **Fill empty fields from the details**), then click **Save**.
3. In the **Upload** section, click **Upload to Etsy**, **Upload to eBay** or **Upload to Saatchi Art**. Each one saves first.
4. Each site shows its status (Not uploaded / Draft on site / Live / Sold here), and the home page shows it for every artwork.

Keep the small black window open while you use the app. Close it when you're done.

## For the maintainer

### Status

| Phase | What | State |
|---|---|---|
| 1 | Skeleton, settings, start scripts | ✅ |
| 2 | Inventory (local file or Google Sheet) + photo upload | ✅ |
| 3 | One form with per-site fields, checks, per-site upload buttons + status tracking, Saatchi copy helper | ✅ |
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

Per-site tracking columns in the sheet: `Etsy status`, `Etsy uploaded`, `Etsy link` (same for eBay and Saatchi). Status values: blank (not uploaded), `draft`, `listed`, `ended`, `sold`. The overall `Status` column is worked out from these.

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
