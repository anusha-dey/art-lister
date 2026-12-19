// Builds each site's listing from ONE set of fields (title, description, tags + details).
//   - Etsy title (<=140) and eBay title (<=80) come from the title + details, unless she types her own.
//   - Etsy/eBay descriptions = her description + an automatic "Details" list.
//   - eBay item specifics come from the details.
//   - Saatchi uses the plain title, her description, and the first 10 tags as keywords.
import { photosOf, sizeText } from "./model.js";

export const ETSY_TITLE_MAX = 140;
export const ETSY_TAG_COUNT = 13;
export const ETSY_TAG_MAX = 20;
export const EBAY_TITLE_MAX = 80;
export const SAATCHI_KEYWORDS_MAX = 10;
const TAG_DISALLOWED = /[^A-Za-z0-9 \-'™©®]/g;

export const splitList = (s) => String(s || "").split(/[,\n]/).map((x) => x.trim()).filter(Boolean);
const titleCase = (s) => String(s || "").replace(/\b\w/g, (c) => c.toUpperCase());
const join = (bits, sep) => bits.filter((b) => b && String(b).trim()).join(sep);

export function cleanTags(tags) {
  const out = [], seen = new Set();
  for (let t of tags) {
    t = String(t).replace(TAG_DISALLOWED, "").replace(/\s+/g, " ").trim();
    if (t.length > ETSY_TAG_MAX) {
      const cut = t.slice(0, ETSY_TAG_MAX);
      t = cut.includes(" ") ? cut.slice(0, cut.lastIndexOf(" ")) : cut;
    }
    if (t && !seen.has(t.toLowerCase())) { seen.add(t.toLowerCase()); out.push(t); }
    if (out.length === ETSY_TAG_COUNT) break;
  }
  return out;
}

export function truncateWords(s, limit) {
  s = String(s || "").replace(/\s+/g, " ").trim();
  if (s.length <= limit) return s;
  const cut = s.slice(0, limit);
  return cut.includes(" ") ? cut.slice(0, cut.lastIndexOf(" ")).replace(/[ ,\-|]+$/, "") : cut;
}

export const isOriginal = (art) => !String(art.kind || "").toLowerCase().startsWith("print");

export function kindWord(art) {
  const m = String(art.medium || "").toLowerCase();
  if (m.includes("photo")) return "Photograph";
  if (["drawing", "pencil", "charcoal", "graphite", "ink", "pastel"].some((w) => m.includes(w))) return "Drawing";
  if (["collage", "mixed"].some((w) => m.includes(w))) return "Mixed Media Art";
  if (!isOriginal(art)) return "Art Print";
  return "Painting";
}

export function autoEtsyTitle(art) {
  const what = join([isOriginal(art) ? "Original" : "", art.medium, kindWord(art)], " ");
  const subject = titleCase(splitList(art.subject).slice(0, 2).join(" "));
  const bits = [art.title, what, sizeText(art), art.style ? `${art.style} Wall Art` : "Wall Art", subject ? `${subject} Art` : ""];
  return truncateWords(join(bits, " | "), ETSY_TITLE_MAX);
}

export function autoEbayTitle(art) {
  const bits = [isOriginal(art) ? "Original" : "Print", art.title, art.medium, kindWord(art), sizeText(art), art.style];
  return truncateWords(join(bits, " "), EBAY_TITLE_MAX);
}

export const etsyTitle = (art) => art.etsy_title_custom || autoEtsyTitle(art);
export const ebayTitle = (art) => art.ebay_title_custom || autoEbayTitle(art);

export function detailsLines(art) {
  const lines = [];
  if (art.medium) lines.push(`Medium: ${art.medium}` + (art.surface ? ` on ${art.surface.toLowerCase()}` : ""));
  if (sizeText(art)) lines.push(`Size: ${sizeText(art)}`);
  if (art.year) lines.push(`Year: ${art.year}`);
  lines.push(art.framed === "Y" ? "Framed: Yes" : "Framed: No, ready to frame or hang as is");
  lines.push((isOriginal(art) ? "Original artwork" : "Art print") + (art.signed === "Y" ? ", signed by the artist" : ""));
  return lines;
}

export function fullDescription(art) {
  const details = detailsLines(art).map((d) => `• ${d}`).join("\n");
  return join([String(art.description || "").trim(), `Details\n${details}`], "\n\n");
}

export function ebaySpecifics(art, artistName = "") {
  const signed = { Y: "Yes", N: "No" }[art.signed] || "";
  const pairs = [
    ["Type", kindWord(art)],
    ["Original/Licensed Reproduction", isOriginal(art) ? "Original" : "Licensed Reproduction"],
    ["Medium", art.medium], ["Material", art.surface], ["Subject", splitList(art.subject).join(", ")],
    ["Style", art.style], ["Year of Production", art.year],
    ["Height", art.height ? `${art.height} ${art.units}` : ""], ["Width", art.width ? `${art.width} ${art.units}` : ""],
    ["Framing", art.framed === "Y" ? "Framed" : "Unframed"],
    ["Signed", signed], ["Artist", artistName], ["Color", splitList(art.colors).join(", ")],
  ];
  return pairs.filter(([, v]) => v);
}

export function saatchiCategory(art) {
  return { Photograph: "Photography", Drawing: "Drawing", "Mixed Media Art": "Mixed Media", "Art Print": "Printmaking" }[kindWord(art)] || "Painting";
}

export const saatchiKeywords = (art) => splitList(art.tags).slice(0, SAATCHI_KEYWORDS_MAX);

// ---------- Suggestions (only fill what's empty) ----------

export function suggestTags(art) {
  const k = kindWord(art).toLowerCase();
  const subjects = splitList(art.subject);
  const c = [isOriginal(art) ? `original ${k}` : "art print"];
  if (art.medium) c.push(`${art.medium.toLowerCase()} ${k}`, `${art.medium.toLowerCase()} art`);
  c.push(...subjects.map((s) => `${s.toLowerCase()} art`), ...subjects.map((s) => `${s.toLowerCase()} ${k}`));
  if (art.style) c.push(`${art.style.toLowerCase()} art`, `${art.style.toLowerCase()} ${k}`);
  c.push(...splitList(art.colors).slice(0, 2).map((x) => `${x.toLowerCase()} wall art`));
  if (art.width && art.height) c.push(`${art.width}x${art.height} ${k}`);
  c.push("wall art", "wall decor", "living room art", "gift for art lover", "one of a kind art", "handmade art");
  return cleanTags(c);
}

export function suggestDescription(art, artistName = "") {
  const what = join([isOriginal(art) ? "an original" : "a print of a", String(art.medium || "").toLowerCase(), kindWord(art).toLowerCase()], " ");
  const by = artistName ? ` by ${artistName}` : "";
  const subj = splitList(art.subject);
  const about = subj.length ? ` It shows ${subj.length > 1 ? subj.slice(0, -1).join(", ") + " and " + subj[subj.length - 1] : subj[0]}.` : "";
  return `${art.title} is ${what}${by}.${about}`.replace(" a print of a art print", " an art print");
}

/** Fill an empty description and top up tags to 13. Never changes what she wrote. Returns what changed. */
export function fillSuggestions(art, artistName = "") {
  const changed = [];
  if (!String(art.description || "").trim() && art.title) { art.description = suggestDescription(art, artistName); changed.push("description"); }
  const have = splitList(art.tags);
  if (have.length < ETSY_TAG_COUNT) {
    const merged = cleanTags([...have, ...suggestTags(art)]);
    if (merged.length > have.length) { art.tags = merged.join(", "); changed.push("tags"); }
  }
  return changed;
}

// ---------- Checks ----------

export function validate(art) {
  const issues = [];
  const add = (platform, level, message) => issues.push({ platform, level, message });
  if (!art.title) add("all", "error", "Add a title.");
  if (!photosOf(art).length) add("all", "error", "Add at least one photo.");
  if (!art.price) add("all", "error", "Add a price.");
  if (!String(art.description || "").trim()) add("all", "error", "Add a description.");
  if (!(art.width && art.height)) add("all", "error", "Add the width and height.");
  if (!art.medium) add("all", "error", "Add the medium.");
  const tags = splitList(art.tags);
  if (tags.length > ETSY_TAG_COUNT) add("etsy", "error", `${tags.length} tags; Etsy allows ${ETSY_TAG_COUNT}.`);
  else if (tags.length < ETSY_TAG_COUNT) add("etsy", "warn", `${tags.length} of ${ETSY_TAG_COUNT} tags used. More tags help people find it.`);
  for (const t of tags) {
    if (t.length > ETSY_TAG_MAX) add("etsy", "error", `Tag “${t}” is over ${ETSY_TAG_MAX} letters.`);
    else if (/[^A-Za-z0-9 \-'™©®]/.test(t)) add("etsy", "error", `Tag “${t}” has symbols Etsy doesn't allow.`);
  }
  const et = etsyTitle(art);
  if (et.length > ETSY_TITLE_MAX) add("etsy", "error", `Etsy title is ${et.length} letters; the limit is ${ETSY_TITLE_MAX}.`);
  for (const ch of "%:&") if (et.split(ch).length - 1 > 1) add("etsy", "error", `Etsy allows “${ch}” only once in a title.`);
  const eb = ebayTitle(art);
  if (eb.length > EBAY_TITLE_MAX) add("ebay", "error", `eBay title is ${eb.length} letters; the limit is ${EBAY_TITLE_MAX}.`);
  return issues;
}

export const issuesFor = (art, key) => validate(art).filter((i) => i.platform === key || i.platform === "all");

// ---------- Everything the card types into a site's form ----------

export function listingFor(art, key, artistName = "") {
  const base = {
    id: art.id, price: art.price, quantity: 1, medium: art.medium, surface: art.surface,
    width: art.width, height: art.height, depth: art.depth, units: art.units, size: sizeText(art), year: art.year,
    framed: art.framed === "Y", signed: { Y: true, N: false }[art.signed] ?? null, original: isOriginal(art),
    kind: kindWord(art), subject: splitList(art.subject), style: art.style, colors: splitList(art.colors), artist: artistName,
  };
  if (key === "etsy") return { ...base, site: key, title: etsyTitle(art), description: fullDescription(art),
    tags: splitList(art.tags).slice(0, ETSY_TAG_COUNT), who_made: "i_did", what_is_it: "finished_product" };
  if (key === "ebay") return { ...base, site: key, title: ebayTitle(art), description: fullDescription(art), tags: [],
    specifics: Object.fromEntries(ebaySpecifics(art, artistName)), format: "fixed_price" };
  if (key === "saatchi") return { ...base, site: key, title: art.title, description: art.description,
    tags: saatchiKeywords(art), category: saatchiCategory(art) };
  throw new Error(`Unknown site: ${key}`);
}
