// One recipe per site: how to recognize its new-listing page, and which field gets what.
// Fields are found by `selectors` first (exact, from the real page) and then by `labels`
// (the words next to the box), so small site changes don't break everything.
//
// FIRST DRAFT: label-based. Exact selectors get added once each real form has been checked.
(() => {
  if (window.ArtListerSites) return;

  const yes = (b) => (b ? /^yes\b/i : /^no\b/i);

  // Etsy's "When was it made?" uses ranges like "2020 - 2026" or "Before 2007".
  const yearRange = (year) => (text) => {
    const y = parseInt(year, 10);
    if (!y) return false;
    const m = text.match(/(\d{4})\s*[-–]\s*(\d{4})/);
    if (m) return y >= +m[1] && y <= +m[2];
    const b = text.match(/before\s*(\d{4})/i);
    return b ? y < +b[1] : false;
  };

  const SITES = [
    {
      key: "etsy",
      name: "Etsy",
      detect: (loc) => /etsy\.com$/.test(loc.hostname) && /listing-editor|tools\/listings\/(create|edit)/.test(loc.pathname),
      isListingUrl: (url) => /etsy\.com\/(listing\/\d+|your\/shops\/.+\/listing-editor\/edit\/\d+)/.test(url),
      fields: [
        { name: "Title", value: (d) => d.title, labels: [/^title\b/i, /\btitle\b/i], notLabels: [/sub ?title/i] },
        { name: "Who made it", type: "choice", option: () => /^i did/i, labels: [/who made it/i], optional: true },
        { name: "What is it", type: "choice", option: () => /finished product/i, labels: [/what is it/i], optional: true },
        { name: "When was it made", type: "choice", option: (d) => yearRange(d.year), labels: [/when (was it|did you make it)/i], optional: true },
        { name: "Description", value: (d) => d.description, labels: [/^description\b/i, /\bdescription\b/i] },
        { name: "Price", value: (d) => d.price, labels: [/^price\b/i, /\bprice\b/i], notLabels: [/sale|shipping/i] },
        { name: "Quantity", value: (d) => d.quantity, labels: [/^quantity\b/i, /\bquantity\b/i] },
        { name: "Tags", type: "tags", value: (d) => d.tags, labels: [/^tags?\b/i, /\btags?\b/i] },
        { name: "Materials", type: "tags", value: (d) => [d.medium, d.surface].filter(Boolean), labels: [/materials?/i], optional: true },
      ],
      leftForHer: ["Category", "Shipping", "Item dimensions (if asked)"],
    },
    {
      key: "ebay",
      name: "eBay",
      detect: (loc) => /ebay\.com$/.test(loc.hostname) && /^\/(sl\/|lstng)/.test(loc.pathname),
      isListingUrl: (url) => /ebay\.com\/itm\/\d+/.test(url),
      fields: [
        { name: "Title", value: (d) => d.title, labels: [/item title/i, /^title\b/i, /\btitle\b/i], notLabels: [/sub ?title/i] },
        { name: "Description", value: (d) => d.description, labels: [/\bdescription\b/i] },
        { name: "Price", value: (d) => d.price, labels: [/buy it now/i, /^price\b/i, /\bprice\b/i], notLabels: [/minimum|shipping|best offer/i] },
        { name: "Quantity", value: (d) => d.quantity, labels: [/\bquantity\b/i], optional: true },
        // Item specifics: one field per label eBay shows (Type, Medium, Style, ...).
        ...["Type", "Original/Licensed Reproduction", "Medium", "Material", "Subject", "Style", "Year of Production",
            "Height", "Width", "Framing", "Signed", "Artist", "Color"].map((k) => ({
          name: k, value: (d) => (d.specifics || {})[k], labels: [new RegExp("^" + k.replace(/[/]/g, "\\/") + "\\b", "i")], optional: true,
        })),
      ],
      leftForHer: ["Category", "Condition", "Shipping", "Any item specifics not filled"],
    },
    {
      key: "saatchi",
      name: "Saatchi Art",
      detect: (loc, doc) => /saatchiart\.com$/.test(loc.hostname) && /studio/i.test(loc.pathname) &&
        !!doc.querySelector("input, textarea"),
      isListingUrl: (url) => /saatchiart\.com\/art\//.test(url),
      fields: [
        { name: "Title", value: (d) => d.title, labels: [/^(artwork )?title\b/i, /\btitle\b/i], notLabels: [/sub ?title/i] },
        { name: "Category", type: "choice", option: (d) => new RegExp("^" + d.category + "$", "i"), labels: [/category/i], optional: true },
        { name: "Year", value: (d) => d.year, labels: [/\byear\b/i], optional: true },
        { name: "Medium", value: (d) => d.medium, labels: [/^mediums?\b/i, /\bmediums?\b/i], optional: true },
        { name: "Materials", value: (d) => d.surface, labels: [/materials?/i, /surface/i], optional: true },
        { name: "Width", value: (d) => d.width, labels: [/\bwidth\b/i], optional: true },
        { name: "Height", value: (d) => d.height, labels: [/\bheight\b/i], optional: true },
        { name: "Depth", value: (d) => d.depth, labels: [/\bdepth\b/i], optional: true },
        { name: "Description", value: (d) => d.description, labels: [/description/i, /about (this|the) (art|work)/i] },
        { name: "Keywords", type: "tags", value: (d) => d.tags, labels: [/keywords?/i], optional: true },
        { name: "Price", value: (d) => d.price, labels: [/\bprice\b/i], notLabels: [/shipping/i], optional: true },
        { name: "Framed", type: "choice", option: (d) => yes(d.framed), labels: [/framed|frame/i], optional: true },
      ],
      leftForHer: ["Styles and subjects", "Packaging and shipping", "Anything Saatchi asks that isn't in Art Lister"],
    },
  ];

  window.ArtListerSites = {
    all: SITES,
    detect: () => SITES.find((s) => s.detect(location, document)) || null,
    byKey: (k) => SITES.find((s) => s.key === k) || null,
    fromHost: () => SITES.find((s) => location.hostname.endsWith(s.key === "saatchi" ? "saatchiart.com" : s.key + ".com")) || null,
  };
})();
