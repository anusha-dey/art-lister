// What the on-page card can ask for. Runs in the extension's own pages (offscreen page or the
// Art Lister tab), never on Etsy/eBay/Saatchi. Same answers the old localhost app gave.
import * as store from "./store.js";
import { issuesFor, listingFor } from "./listings.js";
import { PLATFORM_BY_KEY, PLATFORM_STATUS_LABELS, PLATFORMS, nowIso, photosOf, platformStatus, refreshOverallStatus, sizeText } from "./model.js";

const siteSummary = (a) => Object.fromEntries(PLATFORMS.map((p) => [p.key, { status: platformStatus(a, p.key), link: a[p.linkField] }]));

export async function blobToDataUrl(blob) {
  const buf = new Uint8Array(await blob.arrayBuffer());
  let bin = "";
  for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode.apply(null, buf.subarray(i, i + 0x8000));
  return `data:${blob.type || "image/jpeg"};base64,${btoa(bin)}`;
}

/** Set one site's status/link. Returns an error message or null. */
export function setSite(art, key, status, link) {
  const p = PLATFORM_BY_KEY[key];
  if (!p) return "Unknown site.";
  if (!(status in PLATFORM_STATUS_LABELS)) return "That status isn't allowed.";
  link = String(link || "").trim();
  if (link && !/^https?:\/\//.test(link)) return "The link should start with https://";
  if (platformStatus(art, key) !== status) art[`${key}_uploaded_at`] = status ? nowIso() : "";
  art[`${key}_status`] = status;
  if (link || !status) art[p.linkField] = link;
  if (status === "sold" && !art.date_sold) { art.date_sold = nowIso().slice(0, 10); art.sold_on = p.name; }
  refreshOverallStatus(art);
  return null;
}

export async function handle(req) {
  try {
    const root = await store.getRoot();
    const { artistName } = await store.getSettings();
    switch (req.op) {
      case "artworks": {
        const arts = (await store.list(root)).sort((a, b) => (b.updated_at || b.created_at).localeCompare(a.updated_at || a.created_at));
        return { ok: true, data: { artworks: arts.map((a) => ({
          id: a.id, title: a.title, size: sizeText(a), price: a.price, status: a.status,
          thumb: photosOf(a).length ? { id: a.id, name: photosOf(a)[0], thumb: true } : null, sites: siteSummary(a),
        })) } };
      }
      case "listing": {
        const art = await store.get(root, req.id);
        if (!art) return { ok: false, error: "Artwork not found." };
        if (!PLATFORM_BY_KEY[req.site]) return { ok: false, error: "Unknown site." };
        const data = listingFor(art, req.site, artistName);
        data.photos = photosOf(art).map((name) => ({ name, ref: { id: art.id, name } }));
        data.missing = issuesFor(art, req.site).filter((i) => i.level === "error").map((i) => i.message);
        data.site_status = siteSummary(art)[req.site];
        return { ok: true, data };
      }
      case "photo": {
        const blob = await store.readPhoto(root, req.ref.id, req.ref.name, { thumb: !!req.ref.thumb });
        return { ok: true, dataUrl: await blobToDataUrl(blob) };
      }
      case "setSite": {
        const art = await store.get(root, req.id);
        if (!art) return { ok: false, error: "Artwork not found." };
        const err = setSite(art, req.site, req.status, req.link);
        if (err) return { ok: false, error: err };
        await store.update(root, art);
        return { ok: true, data: { ok: true, sites: siteSummary(art) } };
      }
      case "status":
        return { ok: true, data: { status: await store.folderStatus() } };
      default:
        return { ok: false, error: "Unknown request." };
    }
  } catch (e) {
    if (e.code === "setup") return { ok: false, needsSetup: true, error: "Open Art Lister and choose your art folder first." };
    if (e.code === "permission") return { ok: false, needsPermission: true, error: "Chrome needs your OK to read your art folder." };
    return { ok: false, error: e.message || String(e) };
  }
}
