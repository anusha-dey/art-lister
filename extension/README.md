# Art Lister browser extension

Shows a small **Art Lister** card on Etsy, eBay and Saatchi Art new-listing pages. Pick an artwork, click **Fill this listing**, and it fills in the form and attaches the photos from the Art Lister app running on the same computer. Saatchi's uploader has several steps (category, images, About, Specifications, Purchasing Details): the card says **Fill this step**, fills what's on screen, and she clicks Save & Continue herself. It never clicks Publish. After publishing, **Mark as listed** saves the status and link back to Art Lister.

## Install for testing (developer mode)

1. Start Art Lister on the computer (`Start Art Lister.command` / `.bat`).
2. In Chrome, go to `chrome://extensions` and turn on **Developer mode** (top right).
3. Click **Load unpacked** and choose this `extension` folder.
4. Pin the 🎨 Art Lister icon (puzzle-piece menu → pin).
5. Open Etsy's **Add a listing** page. The card appears in the bottom-right corner.

Developer mode must stay **on**. Chrome disables unpacked extensions when it's off. After changing files here, click the ↻ reload button on the extension's card in `chrome://extensions`, then reload the Etsy/eBay tab.

## Publish unlisted (for her)

1. `python scripts/package_extension.py` → `dist/art-lister-extension-<version>.zip`
2. In the Chrome Web Store developer dashboard (one-time $5 registration), add a new item, upload the zip, and set **Visibility: Unlisted**.
3. After review, send her the store link; she clicks **Add to Chrome**. Updates install automatically when you upload a new version (bump `version` in `manifest.json` first).

## How it works

| File | What it does |
|---|---|
| `manifest.json` | Which sites the card runs on; permission to reach the app at `localhost:8765` only |
| `background.js` | Talks to the app (websites can't reach localhost; the extension can) |
| `content.js` | The card: pick artwork, Fill, Mark as listed, minimize |
| `filler.js` | Finds fields by their labels and sets values the way React forms notice; attaches photos |
| `sites.js` | One recipe per site: how to recognize the page and which field gets what |

**Fixing a site when it changes:** edit that site's recipe in `sites.js`. Each field has `labels` (words next to the box) and optional `selectors` (exact CSS selectors, tried first). Add a selector for anything the label matching misses.

**Testing:** `python scripts/test_extension.py --shots /tmp/shots` runs the app and the extension in Chromium against mocks of the real forms (`tests/extension/mock_etsy.html`, `mock_ebay.html`, `mock_saatchi.html`, built from saved copies of the live pages) served at each site's address.

**What each site gets:**

| Site | Filled | Left for her |
|---|---|---|
| Etsy | photos, title, description, price, quantity, 13 tags, who made it, what is it, when made | category and the attributes after it, delivery, returns |
| eBay | photos, title, description (editor inside a frame), price, quantity, item specifics from eBay's own options, matching suggested specifics | category (chosen before this page), condition, shipping |
| Saatchi | category tile, photos, title, year, medium, materials, subject, style, keywords, description, framed, stretched, panels, size, for sale, price | ready to hang, units if not inches, packaging and shipping, the Prints step |
