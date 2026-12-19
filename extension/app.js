// The Art Lister page (opened from the extension's toolbar button).
import * as store from "./lib/store.js";
import {
  EBAY_TITLE_MAX, ETSY_TAG_COUNT, ETSY_TAG_MAX, ETSY_TITLE_MAX, autoEbayTitle, autoEtsyTitle, ebaySpecifics,
  fillSuggestions, issuesFor, splitList,
} from "./lib/listings.js";
import { EDITABLE_FIELDS, PLATFORMS, PLATFORM_STATUS_LABELS, STATUS_LABELS, normalize, photosOf, platformStatus, sizeText } from "./lib/model.js";
import { setSite } from "./lib/api.js";

const main = document.getElementById("main");
const nav = document.getElementById("nav");
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const sel = (cond) => (cond ? "selected" : "");
let flash = { msg: "", error: "" };
let urls = [];  // object URLs for photos on the current page

function say(msg, error = "") { flash = { msg, error }; }
function flashHtml() {
  const h = (flash.msg ? `<div class="flash ok" role="status">${esc(flash.msg)}</div>` : "") +
    (flash.error ? `<div class="flash bad" role="alert">${esc(flash.error)}</div>` : "");
  flash = { msg: "", error: "" };
  return h;
}
function go(hash) { if (location.hash === hash) route(); else location.hash = hash; }

async function photoUrl(root, id, name, thumb = true) {
  try { const u = URL.createObjectURL(await store.readPhoto(root, id, name, { thumb })); urls.push(u); return u; } catch { return ""; }
}

// ---------------------------------------------------------------- setup + permission
async function viewSetup() {
  nav.hidden = true;
  const s = await store.getSettings();
  main.innerHTML = `${flashHtml()}
    <div class="setup">
      <h1>Welcome to Art Lister</h1>
      <p>First, choose where to keep your art. Art Lister saves your artwork details and photos in that folder.
         Choose your <strong>OneDrive</strong> folder and everything is backed up automatically. (Art Lister makes an “Art Lister” folder inside it.)</p>
      <div class="panel form">
        <div class="actions"><button class="btn btn-primary btn-big" id="choose">Choose folder…</button></div>
        <p id="chosen" class="muted"></p>
        <label class="full">Your name as an artist <span class="muted">(optional; used in listing details)</span>
          <input id="artist" value="${esc(s.artistName)}"></label>
        <div class="actions"><button class="btn btn-primary btn-big" id="use" disabled>Use this folder</button></div>
      </div>
      <p class="muted small">Chrome will ask “Let Art Lister edit files?” Click <strong>Edit files</strong> (or Allow). You can change the folder later in Settings.</p>
    </div>`;
  let picked = null;
  document.getElementById("choose").onclick = async () => {
    try {
      picked = await store.chooseFolder();
      document.getElementById("chosen").innerHTML = `Folder: <strong>${esc(picked.label)}</strong>` +
        (picked.existing ? ` — this folder already has Art Lister art in it. I'll use it.` : "");
      document.getElementById("use").disabled = false;
    } catch (e) { if (e.name !== "AbortError") { say("", e.message); viewSetup(); } }
  };
  document.getElementById("use").onclick = async () => {
    await store.useFolder(picked);
    await store.saveSettings({ artistName: document.getElementById("artist").value.trim() });
    say(picked.existing ? "Welcome back! I found your art in that folder." : "All set. Add your first artwork whenever you're ready.");
    nav.hidden = false;
    go("#");
  };
}

async function viewAllow(fromCard = false) {
  nav.hidden = true;
  main.innerHTML = `${flashHtml()}
    <div class="setup center">
      <h1>Allow access to your art folder</h1>
      <p class="big-note">Chrome asks again after it restarts. Click the button, then choose <strong>Allow</strong> (or “Allow on every visit”).</p>
      <p class="muted">Folder: ${esc(await store.folderLabel())}</p>
      <div class="actions" style="justify-content:center"><button class="btn btn-primary btn-big" id="allow">Allow access</button></div>
    </div>`;
  document.getElementById("allow").onclick = async () => {
    try {
      await store.getRoot({ interactive: true });
      nav.hidden = false;
      if (fromCard) {
        main.innerHTML = `<div class="setup center"><h1>Done ✓</h1><p class="big-note">Go back to your listing tab. The Art Lister card is ready.</p>
          <p><a class="btn" href="#">Go to My art</a></p></div>`;
      } else route();
    } catch (e) { say("", "Chrome didn't allow it. Please try again and choose Allow."); viewAllow(fromCard); }
  };
}

// ---------------------------------------------------------------- my art
async function viewList(root, filter = "") {
  const arts = (await store.list(root)).sort((a, b) => b.created_at.localeCompare(a.created_at));
  const counts = Object.fromEntries(Object.keys(STATUS_LABELS).map((k) => [k, arts.filter((a) => a.status === k).length]));
  const shown = filter ? arts.filter((a) => a.status === filter) : arts;
  const cards = [];
  for (const a of shown) {
    const ph = photosOf(a);
    const img = ph.length ? `<img src="${await photoUrl(root, a.id, ph[0])}" alt="${esc(a.title)}" loading="lazy">` : `<div class="noimg">No photo yet</div>`;
    const pills = PLATFORMS.map((p) => {
      const st = platformStatus(a, p.key);
      return `<span class="pill pill-${st || "none"}" title="${esc(p.name)}: ${esc(PLATFORM_STATUS_LABELS[st])}">${esc(p.name)} ${st === "draft" || st === "listed" ? "✓" : st === "sold" ? "$" : "–"}</span>`;
    }).join("");
    cards.push(`<a class="card" href="#art/${a.id}">${img}<div class="card-body"><div class="card-title">${esc(a.title || "Untitled")}</div>
      <div class="muted">${esc(sizeText(a))}${a.price ? ` · $${esc(a.price)}` : ""}</div><div class="pills">${pills}</div></div></a>`);
  }
  main.innerHTML = `${flashHtml()}
    <div class="row-between"><h1>My art</h1><a class="btn btn-primary btn-big" href="#new">+ Add new art</a></div>
    <div class="filters"><a href="#" class="${filter ? "" : "active"}">All</a>
      ${Object.entries(STATUS_LABELS).map(([k, l]) => `<a href="#list/${k}" class="${filter === k ? "active" : ""}">${l} (${counts[k]})</a>`).join("")}</div>
    ${arts.length ? `<div class="grid">${cards.join("")}</div>`
      : `<div class="empty"><p>Nothing here yet.</p><p><a class="btn btn-primary btn-big" href="#new">Add your first artwork</a></p></div>`}`;
}

// ---------------------------------------------------------------- the artwork form
function fieldsHtml(a) {
  const opt = (v, cur, label = v) => `<option value="${esc(v)}" ${sel(cur === v)}>${esc(label)}</option>`;
  return `
  <label class="full">Title <span class="req">*</span><input name="title" value="${esc(a.title)}" required placeholder="e.g. Morning Tide"></label>
  <div class="cols">
    <label>Medium<input name="medium" value="${esc(a.medium)}" list="mediums" placeholder="e.g. Acrylic"></label>
    <label>Painted on<input name="surface" value="${esc(a.surface)}" list="surfaces" placeholder="e.g. Stretched canvas"></label>
    <label>Year made<input name="year" value="${esc(a.year)}" inputmode="numeric" placeholder="2026"></label>
  </div>
  <div class="cols">
    <label>Width<input name="width" value="${esc(a.width)}" inputmode="decimal"></label>
    <label>Height<input name="height" value="${esc(a.height)}" inputmode="decimal"></label>
    <label>Depth <span class="muted">(optional)</span><input name="depth" value="${esc(a.depth)}" inputmode="decimal"></label>
    <label>Units<select name="units">${opt("in", a.units, "inches")}${opt("cm", a.units, "cm")}</select></label>
  </div>
  <div class="cols">
    <label>Price ($)<input name="price" value="${esc(a.price)}" inputmode="decimal" placeholder="450"></label>
    <label>Original or print?<select name="kind">${opt("Original", a.kind)}${opt("Print", a.kind)}</select></label>
    <label>Framed?<select name="framed">${opt("N", a.framed, "No")}${opt("Y", a.framed, "Yes")}</select></label>
    <label>Signed?<select name="signed">${opt("", a.signed, "Not sure")}${opt("Y", a.signed, "Yes")}${opt("N", a.signed, "No")}</select></label>
  </div>
  <div class="cols">
    <label>What's in it?<input name="subject" value="${esc(a.subject)}" placeholder="e.g. ocean, waves, sunrise"></label>
    <label>Style<input name="style" value="${esc(a.style)}" list="styles" placeholder="e.g. Impressionism"></label>
    <label>Main colors<input name="colors" value="${esc(a.colors)}" placeholder="e.g. blue, gold"></label>
  </div>
  <details class="full"><summary>Private notes (optional)</summary>
    <label class="full">Notes <span class="muted">(only for you; never shown on listings)</span><textarea name="notes" rows="2">${esc(a.notes)}</textarea></label></details>
  <datalist id="mediums">${["Acrylic", "Oil", "Watercolor", "Gouache", "Mixed media", "Pastel", "Charcoal", "Ink", "Collage", "Photograph"].map((x) => `<option>${x}</option>`).join("")}</datalist>
  <datalist id="surfaces">${["Stretched canvas", "Canvas panel", "Wood panel", "Watercolor paper", "Paper", "Linen"].map((x) => `<option>${x}</option>`).join("")}</datalist>
  <datalist id="styles">${["Abstract", "Impressionism", "Realism", "Expressionism", "Minimalism", "Contemporary", "Folk", "Pop Art", "Surrealism"].map((x) => `<option>${x}</option>`).join("")}</datalist>`;
}

async function viewEdit(root, id) {
  const isNew = !id;
  const art = isNew ? normalize({ units: (await store.getSettings()).units }) : await store.get(root, id);
  if (!art) { say("", "I couldn't find that artwork."); return go("#"); }
  const { artistName } = await store.getSettings();
  const photos = photosOf(art);
  const photoFigs = [];
  for (const [i, ph] of photos.entries()) {
    photoFigs.push(`<figure><img src="${await photoUrl(root, art.id, ph)}" alt="Photo ${i + 1}"><figcaption>
      ${i === 0 ? "<strong>Main photo</strong>" : `<button class="link" data-primary="${ph}">Make main</button>`}
      <button class="link danger" data-remove="${ph}">Remove</button></figcaption></figure>`);
  }
  const cards = PLATFORMS.map((p) => {
    const st = platformStatus(art, p.key), link = art[p.linkField], since = art[`${p.key}_uploaded_at`];
    const errs = isNew ? [] : issuesFor(art, p.key).filter((i) => i.level === "error");
    return `<div class="upload-card status-${st || "none"}" id="site-${p.key}">
      <div class="upload-head"><strong>${esc(p.name)}</strong><span class="pill pill-${st || "none"}">${esc(PLATFORM_STATUS_LABELS[st])}</span></div>
      ${since ? `<div class="muted small">Since ${esc(since.slice(0, 10))}</div>` : ""}
      ${link ? `<div><a href="${esc(link)}" target="_blank" rel="noopener">View on ${esc(p.name)} ↗</a></div>` : ""}
      ${errs.length && !st ? `<div class="muted small">Before listing, add:</div><ul class="issues small">${errs.map((i) => `<li class="error">${esc(i.message)}</li>`).join("")}</ul>` : ""}
      <details class="small"><summary>Change</summary>
        <select data-site-status="${p.key}" aria-label="${esc(p.name)} status">${Object.entries(PLATFORM_STATUS_LABELS).map(([k, l]) => `<option value="${k}" ${sel(st === k)}>${esc(l)}</option>`).join("")}</select>
        <input data-site-link="${p.key}" value="${esc(link)}" placeholder="Link to the listing" aria-label="${esc(p.name)} link">
        <button class="btn" type="button" data-site-save="${p.key}">Update</button></details></div>`;
  }).join("");

  main.innerHTML = `${flashHtml()}
    <a href="#" class="muted">← My art</a>
    <div class="row-between"><h1>${isNew ? "Add new art" : `${esc(art.title || "Untitled")} <span class="badge badge-${art.status}">${esc(STATUS_LABELS[art.status] || art.status)}</span>`}</h1>
      ${isNew ? "" : `<span class="muted">#${art.id}</span>`}</div>
    <form id="artform" class="form" autocomplete="off">
      <section class="panel"><h2>Photos</h2>
        ${photos.length ? `<div class="photo-row">${photoFigs.join("")}</div>` : `<p class="muted">Put the best one first. A photo of it hanging on a wall is great too. JPG or PNG.</p>`}
        <label class="dropzone ${isNew ? "" : "small"}" data-dropzone><input type="file" id="photos" accept="image/jpeg,image/png,image/webp" multiple>
          <span>${isNew ? "Drop photos here or <u>choose photos</u>" : "+ Add more photos"}</span></label>
        <div class="thumbs-new" id="previews"></div></section>
      <section class="panel"><h2>The artwork</h2>${fieldsHtml(art)}</section>
      <section class="panel" id="listing"><div class="row-between"><h2>Description and tags</h2>
          <button class="btn" type="button" id="suggest">Suggest a description and tags</button></div>
        <p class="muted">Written once, used on every site. The suggest button only fills what's empty; it never changes your words.</p>
        <label class="full">Description <span class="muted">(in your own words: what it shows, what inspired it, how it feels)</span>
          <textarea name="description" rows="6">${esc(art.description)}</textarea></label>
        <p class="muted small">Etsy and eBay automatically add a “Details” list after your description (medium, size, year, framed, signed).</p>
        <label class="full">Tags <span class="muted">(separate with commas; up to ${ETSY_TAG_COUNT}, each ${ETSY_TAG_MAX} letters or less)</span>
          <span class="counter" data-tags="${ETSY_TAG_COUNT}"></span><textarea name="tags" rows="2" data-tagcount>${esc(art.tags)}</textarea></label></section>
      ${isNew ? "" : `<section class="panel" id="sites"><h2>How it will look on each site</h2>
        <p class="muted">Made for you from the details above (updates when you save). Change a title only if you want to.</p>
        <div class="preview-row"><div class="preview-label">Etsy title</div><div><div class="preview-value">${esc(art.etsy_title_custom || autoEtsyTitle(art))}</div>
          <details ${art.etsy_title_custom ? "open" : ""}><summary class="small">Use my own Etsy title</summary>
          <label class="full">Leave empty to use the automatic one <span class="counter" data-max="${ETSY_TITLE_MAX}"></span>
          <input name="etsy_title_custom" value="${esc(art.etsy_title_custom)}" placeholder="${esc(autoEtsyTitle(art))}" data-count></label></details></div></div>
        <div class="preview-row"><div class="preview-label">eBay title</div><div><div class="preview-value">${esc(art.ebay_title_custom || autoEbayTitle(art))}</div>
          <details ${art.ebay_title_custom ? "open" : ""}><summary class="small">Use my own eBay title</summary>
          <label class="full">Leave empty to use the automatic one <span class="counter" data-max="${EBAY_TITLE_MAX}"></span>
          <input name="ebay_title_custom" value="${esc(art.ebay_title_custom)}" placeholder="${esc(autoEbayTitle(art))}" data-count></label></details></div></div>
        <div class="preview-row"><div class="preview-label">eBay item details</div><div class="preview-value small">
          ${ebaySpecifics(art, artistName).map(([k, v]) => `<div><strong>${esc(k)}:</strong> ${esc(v)}</div>`).join("")}</div></div>
        <div class="preview-row"><div class="preview-label">Saatchi Art</div><div class="preview-value small">Your title, your description, and your first 10 tags as keywords.</div></div>
      </section>`}
      <div class="savebar"><button class="btn btn-primary btn-big" type="submit" id="save">Save</button>
        ${isNew ? `<a class="btn" href="#">Cancel</a>` : `<span class="muted" data-dirty-note hidden>You have unsaved changes</span>`}</div>
    </form>
    ${isNew ? "" : `<section class="panel" id="where"><h2>Where it's listed</h2>
      <p class="muted">Open a new listing on Etsy, eBay or Saatchi Art and use the <strong>Art Lister</strong> card there to fill it in.
        The card's <em>Mark as listed</em> button updates this for you, or you can change it here.</p>
      <div class="upload-grid">${cards}</div></section>`}`;

  wireForm();
  const form = document.getElementById("artform");
  const fileInput = document.getElementById("photos");
  const readForm = () => { const fd = new FormData(form); for (const f of EDITABLE_FIELDS) if (fd.has(f)) art[f] = String(fd.get(f)).trim(); };

  async function addPhotos(target, files) {
    const problems = [];
    for (const f of files) { try { await store.savePhoto(root, target.id, f); } catch (e) { problems.push(e.message); } }
    target.photo_names = (await store.listPhotos(root, target.id)).join("|");
    return problems;
  }

  async function save(suggest = false) {
    readForm();
    if (!art.title) { say("", "Please give the artwork a title."); flashInline(); return; }
    form.classList.add("saving");
    let saved = isNew ? await store.create(root, art) : art;
    const problems = await addPhotos(saved, [...fileInput.files]);
    let note = "";
    if (suggest) {
      const changed = fillSuggestions(saved, artistName);
      note = changed.length ? `Added ${changed.map((c) => ({ description: "a starting description", tags: "tags" }[c])).join(" and ")}. Change anything you like, then Save.`
        : "Nothing to add: you already have a description and 13 tags.";
    }
    saved = await store.update(root, saved);
    dirty = false;
    say(note || (isNew ? "Saved. It's ready for the Art Lister card on Etsy, eBay and Saatchi." : "Saved."), problems.join(" "));
    if (isNew) go(`#art/${saved.id}`); else route();
  }

  let dirty = false;
  form.addEventListener("input", () => { dirty = true; const n = form.querySelector("[data-dirty-note]"); if (n) n.hidden = false; });
  window.onbeforeunload = (e) => { if (dirty) { e.preventDefault(); e.returnValue = ""; } };
  form.addEventListener("submit", (e) => { e.preventDefault(); save(false); });
  document.getElementById("suggest").onclick = () => save(true);
  if (!isNew) fileInput.addEventListener("change", () => save(false));  // existing art: add photos right away
  main.querySelectorAll("[data-primary]").forEach((b) => b.onclick = async (e) => {
    e.preventDefault(); await store.makePrimary(root, art.id, b.dataset.primary);
    art.photo_names = (await store.listPhotos(root, art.id)).join("|"); await store.update(root, art); say("That photo is now the main one."); route();
  });
  main.querySelectorAll("[data-remove]").forEach((b) => b.onclick = async (e) => {
    e.preventDefault(); if (!confirm("Remove this photo?")) return;
    await store.deletePhoto(root, art.id, b.dataset.remove);
    art.photo_names = (await store.listPhotos(root, art.id)).join("|"); await store.update(root, art); say("Photo removed. Your original file wasn't touched."); route();
  });
  main.querySelectorAll("[data-site-save]").forEach((b) => b.onclick = async () => {
    const k = b.dataset.siteSave;
    const fresh = await store.get(root, art.id);
    const err = setSite(fresh, k, main.querySelector(`[data-site-status="${k}"]`).value, main.querySelector(`[data-site-link="${k}"]`).value);
    if (err) say("", err); else { await store.update(root, fresh); say(`${PLATFORMS.find((p) => p.key === k).name}: marked as ${PLATFORM_STATUS_LABELS[fresh[`${k}_status`]].toLowerCase()}.`); }
    route();
  });
}

function flashInline() {
  const box = document.createElement("div");
  box.innerHTML = flashHtml();
  main.prepend(...box.childNodes);
  window.scrollTo(0, 0);
}

function wireForm() {
  // photo previews for not-yet-saved photos
  const input = document.getElementById("photos"), previews = document.getElementById("previews");
  const zone = input.closest("[data-dropzone]");
  input.addEventListener("change", () => {
    previews.innerHTML = "";
    for (const f of input.files) {
      if (/^image\/(jpeg|png|webp)/.test(f.type)) { const img = document.createElement("img"); img.src = URL.createObjectURL(f); img.alt = f.name; previews.appendChild(img); }
      else { const s = document.createElement("span"); s.className = "muted"; s.textContent = f.name; previews.appendChild(s); }
    }
  });
  ["dragenter", "dragover"].forEach((ev) => zone.addEventListener(ev, (e) => { e.preventDefault(); zone.classList.add("over"); }));
  ["dragleave", "drop"].forEach((ev) => zone.addEventListener(ev, (e) => { e.preventDefault(); zone.classList.remove("over"); }));
  zone.addEventListener("drop", (e) => { if (e.dataTransfer.files.length) { input.files = e.dataTransfer.files; input.dispatchEvent(new Event("change")); } });
  // counters
  main.querySelectorAll("[data-count]").forEach((el) => {
    const c = el.parentElement.querySelector(".counter"), max = +c.dataset.max;
    const upd = () => { c.textContent = `${el.value.length} / ${max}`; c.classList.toggle("over", el.value.length > max); };
    el.addEventListener("input", upd); upd();
  });
  main.querySelectorAll("[data-tagcount]").forEach((el) => {
    const c = el.parentElement.querySelector(".counter"), max = +c.dataset.tags;
    const upd = () => {
      const tags = splitList(el.value), long = tags.filter((t) => t.length > ETSY_TAG_MAX).length;
      c.textContent = `${tags.length} / ${max} tags${long ? ` · ${long} too long` : ""}`; c.classList.toggle("over", tags.length > max || long > 0);
    };
    el.addEventListener("input", upd); upd();
  });
}

// ---------------------------------------------------------------- settings
async function viewSettings(root) {
  const s = await store.getSettings();
  main.innerHTML = `${flashHtml()}<h1>Settings</h1>
    <div class="form panel"><h2>About you</h2>
      <label class="full">Your name as an artist <span class="muted">(used in listing details)</span><input id="artist" value="${esc(s.artistName)}"></label>
      <label>Measure in<select id="units"><option value="in" ${sel(s.units === "in")}>inches</option><option value="cm" ${sel(s.units === "cm")}>cm</option></select></label>
      <div class="actions"><button class="btn btn-primary" id="saveS">Save</button></div></div>
    <section class="panel"><h2>Your art folder</h2><p>Your artwork details and photos are kept in:</p>
      <div class="preview-value">${esc(await store.folderLabel())}</div>
      <details><summary><strong>Move to a different folder</strong></summary>
        <p class="muted">Art Lister copies everything into the new folder and switches to it. Your old folder is left as it is until you delete it.</p>
        <div class="actions"><button class="btn" id="move">Choose new folder…</button></div></details></section>
    <section class="panel"><h2>On Etsy, eBay and Saatchi Art</h2>
      <p>When you start a new listing, the <strong>Art Lister</strong> card appears in the corner. Pick the artwork and click <strong>Fill this listing</strong>.</p></section>`;
  document.getElementById("saveS").onclick = async () => {
    await store.saveSettings({ artistName: document.getElementById("artist").value.trim(), units: document.getElementById("units").value });
    say("Settings saved."); route();
  };
  document.getElementById("move").onclick = async () => {
    try {
      const picked = await store.chooseFolder();
      await store.copyEverything(root, picked.root);
      await store.useFolder(picked);
      say(`Moved to ${picked.label}. Your old folder is still there; delete it once you've checked everything looks right.`);
    } catch (e) { if (e.name !== "AbortError") say("", e.message); }
    route();
  };
}

// ---------------------------------------------------------------- router
async function route() {
  urls.forEach((u) => URL.revokeObjectURL(u)); urls = [];
  window.onbeforeunload = null;
  const hash = location.hash.replace(/^#/, "");
  try {
    const status = await store.folderStatus();
    if (status === "setup" || hash === "setup" && status !== "ready") return viewSetup();
    if (status === "permission") return viewAllow(hash === "allow");
    nav.hidden = false;
    if (hash === "allow" || hash === "setup") {
      if (hash === "allow") { main.innerHTML = `<div class="setup center"><h1>All set ✓</h1><p class="big-note">Your art folder is connected. Go back to your listing tab and use the Art Lister card.</p><p><a class="btn" href="#">Go to My art</a></p></div>`; return; }
      return go("#");
    }
    const root = await store.getRoot();
    if (hash === "new") return viewEdit(root, null);
    if (hash.startsWith("art/")) return viewEdit(root, hash.slice(4));
    if (hash === "settings") return viewSettings(root);
    return viewList(root, hash.startsWith("list/") ? hash.slice(5) : "");
  } catch (e) {
    main.innerHTML = `<h1>Something went wrong</h1><p>Nothing was lost. Here's what happened:</p><pre class="panel">${esc(e.message || e)}</pre><p><a class="btn btn-primary" href="#">Back to my art</a></p>`;
  }
}

window.addEventListener("hashchange", route);
route();
