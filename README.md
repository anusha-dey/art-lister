# Art Lister

A Chrome extension for listing original artwork. Add each piece once, then fill in new **Etsy**, **eBay** and **Saatchi Art** listings with one click.

- **Art Lister page** (click the 🎨 toolbar icon → **Open Art Lister**): add photos, details, one description and one set of tags; see where each piece is listed.
- **The card**: on a new Etsy, eBay or Saatchi listing, a small card appears in the corner. Pick the artwork, click **Fill this listing** (on Saatchi: **Fill this step**), check it, and publish yourself. **Mark as listed** saves the link back to Art Lister.

Nothing to install besides the extension. No accounts, no servers, no AI keys.

## Where her art is kept

On first use she chooses a folder (her **OneDrive** folder is ideal; Art Lister makes an `Art Lister` folder inside it). Everything lives there, so OneDrive backs it up:

```
Art Lister/
  art-data.json          all artwork details + where each piece is listed
  art-data.json.bak      the previous version, just in case
  Photos/A0001/01.jpg    upload-ready copy (upright, max 3000px, camera data and GPS removed)
  Photos/A0001/thumbs/01.jpg
```

Chrome only remembers *which* folder it is. Her original photo files are never changed. After Chrome restarts it may ask once to **Allow** access to the folder again; the card shows an **Allow access** button when that's needed.

Photos must be JPG, PNG or WEBP. iPhone HEIC photos need saving as JPEG first (Chrome can't open HEIC).

## Install

### For testing (developer mode)

1. Download this repo (Code → Download ZIP) and unzip it somewhere permanent, e.g. `C:\Users\<her>\Apps\art-lister` (not inside OneDrive).
2. In Chrome go to `chrome://extensions`, turn on **Developer mode**, click **Load unpacked**, choose the `extension` folder.
3. Art Lister opens by itself: click **Choose folder…**, pick OneDrive, click **Edit files**/Allow, add her name, **Use this folder**.
4. Pin the 🎨 icon (puzzle-piece menu → pin).

Developer mode must stay on. To update: replace the folder's contents with a new download, then click ↻ on the extension in `chrome://extensions`. Her art is in her own folder, so it's untouched.

### For her (unlisted Chrome Web Store)

`python3 scripts/package_extension.py` → upload `dist/art-lister-extension-<version>.zip` in the Chrome Web Store developer dashboard ($5 one-time registration), visibility **Unlisted**. She installs from the link; updates install automatically (bump `version` in `extension/manifest.json` each upload). GitHub Actions also builds this zip on every push (Actions → latest run → *art-lister-extension*).

## What each site gets

| Site | Filled | Left for her |
|---|---|---|
| Etsy | photos, title, description, price, quantity, 13 tags, who made it, what is it, when made | category and the attributes after it, delivery, returns |
| eBay | photos, title, description, price, quantity, item specifics from eBay's own options, matching suggested specifics | category, condition, shipping |
| Saatchi | category tile, photos, title, year, medium, materials, subject, style, keywords, description, framed, stretched, panels, size, for sale, price | ready to hang, units if not inches, packaging and shipping, the Prints step |

When a box on screen can't be filled (no close match in the site's list, or it's empty in Art Lister), the card says **Please choose yourself: …**.

## For the maintainer

```
extension/
  manifest.json      sites the card runs on; permissions (no website access beyond those pages)
  app.html/js/css    the Art Lister page: setup, My art, artwork form, settings
  lib/store.js       her folder (File System Access API): art-data.json + Photos/
  lib/listings.js    per-site titles, descriptions, item specifics, checks, suggestions
  lib/model.js       the artwork record
  lib/api.js         answers the card's requests
  offscreen.*        hidden page that reads her folder when the card asks
  background.js      routes the card's requests; opens Art Lister
  content.js         the card
  filler.js          fills fields by label/selector the way React forms notice; attaches photos
  sites.js           one recipe per site (Etsy, eBay, Saatchi)
tests/js/            unit tests for the listing logic      node --test tests/js/*.test.mjs
tests/extension/     mocks of the real Etsy/eBay/Saatchi forms (built from saved copies of the live pages)
scripts/             test_extension.py (end-to-end in Chromium), package_extension.py
```

**Fixing a site when it changes:** edit its recipe in `extension/sites.js`. Fields are found by `selectors` (exact, tried first) then `labels` (words next to the box).

**Tests:** GitHub Actions runs the unit tests, the end-to-end test on Windows and Linux (adds art through the Art Lister page, then fills the three mock forms), and builds the Web Store zip. The end-to-end test uses Chrome's private test storage instead of a real folder, since a robot can't click the folder picker.
