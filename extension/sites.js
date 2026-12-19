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

  const title = (s) => String(s || "").replace(/\b\w/g, (c) => c.toUpperCase());
  const toInches = (v, units) => (parseFloat(v) || 0) / (units === "cm" ? 2.54 : 1);

  // eBay's Size choices are Small / Medium / Large.
  function ebaySize(d) {
    const longest = Math.max(toInches(d.width, d.units), toInches(d.height, d.units));
    if (!longest) return "";
    return longest <= 12 ? "Small" : longest <= 36 ? "Medium" : "Large";
  }

  // eBay's "Time Period Produced" options read like "2020-Now" or "2010-2019".
  function ebayPeriod(year) {
    const y = parseInt(year, 10);
    if (!y) return "";
    if (y >= 2020) return "2020-Now";
    if (y >= 1950) { const d = Math.floor(y / 10) * 10; return `${d}-${d + 9}`; }
    return "";
  }

  function ebayTechnique(d) {
    if (!d.medium) return "";
    return d.kind === "Painting" ? `${title(d.medium)} Painting` : title(d.medium);
  }

  function ebaySpecifics(d) {
    return {
      "Type": d.kind === "Mixed Media Art" ? "Mixed Media" : d.kind,
      "Production Technique": ebayTechnique(d),
      "Features": d.original ? "One of a Kind (OOAK)" : "",
      "Material": d.surface,
      "Subject": (d.subject || []).length ? title(d.subject[0]) : "",
      "Style": d.style,
      "Size": ebaySize(d),
      "Artist": d.artist,
      "Year of Production": d.year,
      "Time Period Produced": ebayPeriod(d.year),
    };
  }

  function ebaySuggestions(d) {
    const t = [
      d.original ? "Original/Licensed Reproduction: Original" : "Original/Licensed Reproduction: Licensed Reproduction",
      "Unit of Sale: Single Piece",
      "Personalize: No",
    ];
    if (d.original) t.push("Handmade: Yes", "Features: One of a Kind (OOAK)");
    if (d.signed === true) t.push("Signed: Yes");
    if (d.signed === false) t.push("Signed: No");
    if (ebayTechnique(d)) t.push(`Production Technique: ${ebayTechnique(d)}`);
    if (d.style) t.push(`Style: ${d.style}`);
    return t;
  }

  // ---- Saatchi: turn her words into candidates for Saatchi's own lists ----
  const words = (txt) => String(txt || "").toLowerCase().split(/\s*(?:,|;|\/|&|\band\b)\s*/).map((w) => w.trim()).filter(Boolean);
  const expand = (list, table) => list.flatMap((w) => [w, ...(table[w] || table[w.replace(/s$/, "")] || [])]);

  const SUBJECTS = {
    ocean: ["Ocean", "Seascape", "Water"], sea: ["Seascape", "Ocean"], wave: ["Ocean", "Seascape"], waves: ["Ocean", "Seascape"],
    coast: ["Beach", "Seascape"], shore: ["Beach"], lake: ["Water", "Landscape"], river: ["Water", "Landscape"],
    flower: ["Floral", "Botanic"], rose: ["Floral"], plant: ["Botanic", "Garden"], tree: ["Nature", "Landscape"],
    forest: ["Nature", "Landscape"], garden: ["Garden", "Botanic"], leaf: ["Botanic"],
    city: ["Cities"], skyline: ["Cities", "Architecture"], street: ["Cities"], urban: ["Cities"], building: ["Architecture"],
    hill: ["Landscape", "Mountain"], field: ["Landscape", "Rural Life"], farm: ["Rural Life"], sky: ["Landscape", "Nature"],
    sun: ["Sunset", "Sunrise"], dawn: ["Sunrise"], dusk: ["Sunset"], night: ["Light", "Landscape"],
    portrait: ["People"], face: ["People"], person: ["People"], woman: ["Women"], man: ["Men"], child: ["Children"], kid: ["Children"],
    dog: ["Dogs"], cat: ["Cats"], bird: ["Wildlife", "Animal"], horse: ["Horse"], fish: ["Animal", "Water"],
    fruit: ["Still Life", "Food & Drink"], vase: ["Still Life"], food: ["Food & Drink"], boat: ["Boat", "Seascape"],
    space: ["Outer Space"], star: ["Outer Space"], pattern: ["Patterns"], shape: ["Geometric"], travel: ["Travel"],
  };
  const MATERIALS = {
    "stretched canvas": ["Canvas"], "canvas board": ["Canvas"], "canvas panel": ["Canvas"], board: ["Hardboard"],
    panel: ["Wood", "Hardboard"], "wood panel": ["Wood"], masonite: ["Hardboard"], "watercolor paper": ["Paper"],
    cardboard: ["Pressed Cardboard"], "yupo": ["Plastic"], acrylic: ["Plexiglass"], "cotton paper": ["Paper"],
  };
  const STYLES = {
    realistic: ["Realism", "Photorealism"], "hyper-realistic": ["Photorealism"], modern: ["Modernism", "Contemporary"],
    abstract: ["Abstract"], "semi-abstract": ["Abstract"], impressionist: ["Impressionism"], expressionist: ["Expressionism"],
    minimalist: ["Minimalism"], minimal: ["Minimalism"], pop: ["Pop Art"], folk: ["Folk"], illustrative: ["Illustration"],
    surreal: ["Surrealism"], surrealist: ["Surrealism"], loose: ["Painterly Abstraction", "Impressionism"], geometric: ["Geometric"],
  };
  // Saatchi: one or more of its mediums, e.g. "Acrylic" (its list also has Oil, Watercolor, Ink...).
  const saatchiMediums = (d) => words(d.medium).slice(0, 5);
  const saatchiSubject = (d) => expand((d.subject || []).map((x) => String(x).toLowerCase().trim()), SUBJECTS);
  const saatchiMaterials = (d) => (d.surface ? [expand([String(d.surface).toLowerCase().trim()], MATERIALS)] : []);
  const saatchiStyles = (d) => words(d.style).slice(0, 5).map((w) => expand([w], STYLES));
  const stretched = (d) => (/stretched/i.test(d.surface || "") ? "yes" : /paper|panel|board|wood/i.test(d.surface || "") ? "no" : "");

  const SITES = [
    {
      key: "etsy",
      name: "Etsy",
      detect: (loc) => /etsy\.com$/.test(loc.hostname) && /listing-editor|tools\/listings\/(create|edit)/.test(loc.pathname),
      isListingUrl: (url) => /etsy\.com\/(listing\/\d+|your\/shops\/.+\/listing-editor\/edit\/\d+)/.test(url),
      fields: [
        { name: "Title", value: (d) => d.title, selectors: ["#listing-title-input", "textarea[name='title']"], labels: [/^title\b/i] },
        { name: "Who made it", type: "radio", radioName: "whoMade", value: () => /^i did/i, optional: true },
        { name: "What is it", type: "radio", radioName: "isSupply", value: () => /finished product/i, optional: true },
        { name: "When was it made", type: "choice", option: (d) => yearRange(d.year), selectors: ["#when-made-select"], labels: [/when was it made/i], optional: true },
        { name: "Description", value: (d) => d.description, selectors: ["#listing-description-textarea", "textarea[name='description']"], labels: [/^description\b/i] },
        { name: "Price", value: (d) => d.price, selectors: ["#listing-price-input"], labels: [/^price\b/i], notLabels: [/sale|postage|shipping/i] },
        { name: "Quantity", value: (d) => d.quantity, selectors: ["#listing-quantity-input", "input[name='quantity']"], labels: [/^quantity\b/i] },
        { name: "Tags", type: "tags", value: (d) => d.tags, selectors: ["#listing-tags-input"], labels: [/add tag/i, /^tags?\b/i] },
        // Materials only shows up after a category is chosen (in Attributes).
        { name: "Materials", type: "tags", value: (d) => [d.medium, d.surface].filter(Boolean), labels: [/^materials?\b/i], optional: true },
      ],
      photos: { selectors: ["input[type=file][multiple]"] },
      leftForHer: ["Category, then the details Etsy asks for after it (colour, etc.)", "Delivery and processing", "Returns"],
    },
    {
      key: "ebay",
      name: "eBay",
      detect: (loc) => /ebay\.com$/.test(loc.hostname) && /^\/(sl\/|lstng)/.test(loc.pathname),
      isListingUrl: (url) => /ebay\.com\/itm\/\d+/.test(url),
      fields: [
        { name: "Title", value: (d) => d.title, selectors: ["input[name='title']"], labels: [/item title/i, /^title\b/i] },
        // Description lives in a rich-text editor inside a frame; the hidden textarea is a backup.
        { name: "Description", type: "richtext", value: (d) => d.description,
          selectors: ["iframe#se-rte-frame__summary", "iframe[title='Description']", "textarea[name='description']"] },
        { name: "Price", value: (d) => d.price, selectors: ["input[name='price']"], labels: [/item price/i, /buy it now/i] },
        { name: "Quantity", value: (d) => d.quantity, selectors: ["input[name='quantity']"], optional: true },
        // eBay's own "Suggested item specifics": tick only the ones that match her artwork.
        { name: "Suggested item specifics", type: "ticks", value: ebaySuggestions, optional: true },
        // The item-specific dropdowns (button name="attributes.<Name>").
        { name: "Item specifics", type: "menus", buttonPrefix: "attributes.", value: ebaySpecifics, optional: true },
      ],
      leftForHer: ["Condition", "Shipping", "Any item specifics still empty"],
    },
    {
      key: "saatchi",
      name: "Saatchi Art",
      multiStep: true,  // five steps; the card fills whatever the current step shows
      detect: (loc) => /saatchiart\.com$/.test(loc.hostname) && /studio/i.test(loc.pathname),
      isListingUrl: (url) => /saatchiart\.com\/art\//.test(url),
      fields: [
        // Before step 1: category tiles (Painting, Drawing, ...)
        { name: "Category", type: "button", value: (d) => d.category, optional: true, waitAfter: 600 },
        // Step 2: About
        { name: "Title", value: (d) => d.title, selectors: ["#uploader-about-title-input"], optional: true, askIfEmpty: true },
        { name: "Year", value: (d) => d.year, selectors: ["#uploader-about-year"], optional: true, askIfEmpty: true },
        { name: "Medium", type: "combo", value: (d) => saatchiMediums(d), selectors: ["#uploader-about-mediums"], optional: true, askIfEmpty: true },
        { name: "Materials", type: "combo", value: (d) => saatchiMaterials(d), selectors: ["#uploader-about-materials"], optional: true, askIfEmpty: true },
        { name: "Subject", value: (d) => saatchiSubject(d), selectors: ["#uploader-about-subject"], optional: true, askIfEmpty: true },
        { name: "Style", type: "combo", value: (d) => saatchiStyles(d), selectors: ["#uploader-about-styles"], optional: true, askIfEmpty: true },
        { name: "Keywords", type: "tags", value: (d) => d.tags, selectors: ["#uploader-about-keywords"], optional: true },
        { name: "Description", value: (d) => d.description, selectors: ["#uploader-about-description"], optional: true },
        // Step 3: Specifications
        { name: "Framed", type: "radio", radioName: "uploader-specifications-framed", value: (d) => (d.framed ? "yes" : "no"), optional: true },
        { name: "Stretched canvas", type: "radio", radioName: "uploader-specifications-canvas-stretched", value: (d) => stretched(d), optional: true, askIfEmpty: true },
        { name: "Multi-paneled", type: "radio", radioName: "uploader-specifications-multi-paneled", value: () => "no", optional: true },
        { name: "Width", value: (d) => d.width, selectors: ["#uploader-specifications-size-width"], optional: true, askIfEmpty: true },
        { name: "Height", value: (d) => d.height, selectors: ["#uploader-specifications-size-height"], optional: true, askIfEmpty: true },
        { name: "Depth", value: (d) => d.depth || (/paper/i.test(d.surface || "") ? "0.1" : ""), selectors: ["#uploader-specifications-size-depth"], optional: true, askIfEmpty: true },
        // Step 4: Purchasing Details (price appears after choosing "For sale")
        { name: "For sale", type: "radio", radioName: "uploader-price-details-availability", value: () => "for-sale", optional: true, waitAfter: 700 },
        { name: "Price", value: (d) => d.price, selectors: ["input[name*='price' i]:not([type=radio])", "#uploader-price-details-price"],
          labels: [/^(artwork )?price\b/i, /\bprice\b/i], notLabels: [/shipping|print/i], optional: true, askIfEmpty: true },
      ],
      photos: { selectors: ["input[type=file][multiple]"], skipIf: "button[aria-label^='Replace image']" },
      stepHint: "Then click Save & Continue on Saatchi, and Fill again on the next step.",
      leftForHer: ["Ready to hang? (Specifications)", "Units, if not inches", "Packaging and shipping details", "Skip the Prints step"],
    },
  ];

  window.ArtListerSites = {
    all: SITES,
    detect: () => SITES.find((s) => s.detect(location, document)) || null,
    byKey: (k) => SITES.find((s) => s.key === k) || null,
    fromHost: () => SITES.find((s) => location.hostname.endsWith(s.key === "saatchi" ? "saatchiart.com" : s.key + ".com")) || null,
  };
})();
