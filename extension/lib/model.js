// The artwork record and the sites it's listed on.
// Same fields and file format as the old Python app, so an existing art folder just works.

export const DEFAULTS = {
  id: "",
  // Shared details
  title: "", year: "", medium: "", surface: "", width: "", height: "", depth: "", units: "in",
  framed: "N",      // Y / N
  signed: "",       // Y / N / "" (unknown)
  kind: "Original", // Original / Print
  price: "", subject: "", style: "", colors: "",
  description: "",  // her words; used on every site
  tags: "",         // comma-separated, up to 13 (Etsy tags; first 10 are Saatchi keywords)
  status: "draft",  // overall: draft / listed / sold
  photo_names: "",  // "|"-separated names in Photos/<ID>/, in order (01.jpg = main)
  // Etsy
  etsy_title_custom: "", etsy_status: "", etsy_uploaded_at: "", etsy_link: "",
  // eBay
  ebay_title_custom: "", ebay_status: "", ebay_uploaded_at: "", ebay_link: "",
  // Saatchi Art
  saatchi_status: "", saatchi_uploaded_at: "", saatchi_link: "",
  // Selling / bookkeeping
  date_sold: "", sold_on: "", notes: "", created_at: "", updated_at: "",
};

export const EDITABLE_FIELDS = [
  "title", "year", "medium", "surface", "width", "height", "depth", "units",
  "framed", "signed", "kind", "price", "subject", "style", "colors", "description", "tags", "notes",
  "etsy_title_custom", "ebay_title_custom",
];

export const PLATFORMS = [
  { key: "etsy", name: "Etsy", linkField: "etsy_link" },
  { key: "ebay", name: "eBay", linkField: "ebay_link" },
  { key: "saatchi", name: "Saatchi Art", linkField: "saatchi_link" },
];
export const PLATFORM_BY_KEY = Object.fromEntries(PLATFORMS.map((p) => [p.key, p]));

export const PLATFORM_STATUS_LABELS = { "": "Not listed", draft: "Draft on site", listed: "Live", ended: "Ended", sold: "Sold here" };
export const STATUS_LABELS = { draft: "Not listed yet", listed: "Listed", sold: "Sold" };

export function normalize(d = {}) {
  const art = {};
  for (const [k, v] of Object.entries(DEFAULTS)) art[k] = d[k] === undefined || d[k] === null ? v : String(d[k]);
  return art;
}

export const photosOf = (art) => (art.photo_names || "").split("|").filter(Boolean);

export function sizeText(art) {
  const dims = [art.width, art.height].filter(Boolean);
  if (!dims.length) return "";
  let s = dims.join(" x ");
  if (art.depth) s += ` x ${art.depth}`;
  return `${s} ${art.units || ""}`.trim();
}

export const platformStatus = (art, key) => art[`${key}_status`] || "";

export function refreshOverallStatus(art) {
  if (art.date_sold || PLATFORMS.some((p) => platformStatus(art, p.key) === "sold")) art.status = "sold";
  else if (PLATFORMS.some((p) => ["draft", "listed"].includes(platformStatus(art, p.key)))) art.status = "listed";
  else art.status = "draft";
  return art;
}

export function nextId(existing) {
  const nums = existing.filter((i) => /^A\d+$/.test(i)).map((i) => parseInt(i.slice(1), 10));
  return "A" + String((nums.length ? Math.max(...nums) : 0) + 1).padStart(4, "0");
}

export const nowIso = () => new Date().toISOString().replace(/\.\d{3}Z$/, "+00:00");
