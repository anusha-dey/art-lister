# Art Lister

Add each artwork once, then fill in Etsy, eBay and Saatchi Art listings with one click.

Two parts, both on the same computer:

- **The app** (`http://localhost:8765`): where she adds art (photos, details, one title, one description, one set of tags) and sees where each piece is listed.
- **The browser extension**: when she opens a new listing on Etsy, eBay or Saatchi Art, a small card appears in the corner. She picks the artwork and clicks **Fill this listing**; it fills in the form and attaches the photos. She checks it and clicks Publish herself, then **Mark as listed** saves the link back to the app. See [`extension/README.md`](extension/README.md).

Nothing goes to the cloud except through OneDrive syncing her art folder. No marketplace APIs, no AI keys.

## For the artist: everyday use

1. Double-click **Art Lister** on the desktop. Your browser opens to the app.
2. Click **+ Add new art**. Add photos, the details, a description and tags (or click **Suggest a description and tags**), then click **Save**.
3. On Etsy, eBay or Saatchi Art, start a new listing. In the **Art Lister** card (bottom-right), pick the artwork and click **Fill this listing**.
4. Do the few things the card lists (like category and shipping), check everything, and publish.
5. Click **Mark as listed** in the card. Art Lister shows it as listed on that site.

Keep the small Art Lister window open while you list. Close it when you're done.

## First run

The app asks where to keep her art and suggests **OneDrive → Art Lister**. That folder holds:

```
Art Lister/
  art-data.json        all artwork details and where each piece is listed
  art-data.json.bak    the previous version, just in case
  Photos/
    A0001/01.jpg       upload-ready copy (upright, max 3000px, camera data and GPS removed)
    A0001/thumbs/01.jpg small preview
```

Her original photo files are never touched or copied in full; the app keeps one upload-ready copy of each. The folder can be moved later in **Settings**. Choosing a folder that already has `art-data.json` picks up where she left off (e.g. on a new computer).

## For the maintainer

### Run it while developing

```bash
uv run --python 3.12 -m art_lister                 # opens http://localhost:8765
uv run --extra dev pytest                          # app tests
python scripts/test_extension.py --shots /tmp/s    # extension end-to-end (needs playwright + chromium)
```

Set `ART_LISTER_HOME` to a scratch folder to keep dev settings separate.

### Setting up her Windows PC

1. Install Git, then clone this repo into a normal (non-OneDrive) folder such as `C:\Users\<her>\Apps\art-lister`.
2. Double-click `Start Art Lister.bat`. The first run installs `uv` and Python automatically, then asks for her art folder.
3. Right-click `scripts\make-desktop-shortcut.ps1` → **Run with PowerShell** for an **Art Lister** desktop icon.
4. Install the extension: developer mode + Load unpacked while testing, then the unlisted Chrome Web Store link (see `extension/README.md`).

### Where things live

| What | Where | Synced? |
|---|---|---|
| Code | this repo | GitHub |
| Settings (art folder location, her name, units) | `%APPDATA%\ArtLister\settings.json` (Windows), `~/.art-lister/` (Mac/Linux) | no |
| Artwork data + photos | her chosen art folder (OneDrive suggested) | yes, if in OneDrive |

### The data feed for the extension

The app serves a small JSON API at `/api/*`, used only by the extension:

| Endpoint | Returns |
|---|---|
| `GET /api/status` | app is running / set up |
| `GET /api/artworks` | list for the card's picker (title, size, price, thumbnail, per-site status) |
| `GET /api/artworks/{id}/listing/{etsy\|ebay\|saatchi}` | everything to type into that site's form, plus photo URLs and anything missing |
| `POST /api/artworks/{id}/sites/{site}` | `{"status": "listed", "link": "…"}` from **Mark as listed** |

Requests from other websites are refused; only our own pages and Chrome extensions can use it.

### Safety

- The server listens on `127.0.0.1` only and rejects other `Host` headers (DNS-rebinding protection).
- Form posts from other websites are rejected; the API refuses website origins.
- The extension only has permission to reach `localhost:8765`, runs only on Etsy/eBay/Saatchi listing pages, and never clicks Publish.

### Layout

```
art_lister/          the app
  app.py             pages + /api feed
  config.py          per-machine settings, first-run folder, OneDrive detection
  storage.py         art-data.json
  photos.py          upload-ready copies + thumbnails
  listings.py        per-site titles, descriptions, item details, checks
  models.py          the artwork record
extension/           the Chrome extension (see its README)
scripts/             desktop shortcut, extension packaging + end-to-end test
tests/               app tests; extension mock form
```
