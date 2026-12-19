// The Art Lister card that appears on Etsy / eBay / Saatchi new-listing pages.
(() => {
  if (window.__artListerCard) return;
  window.__artListerCard = true;

  const Sites = window.ArtListerSites;
  const Filler = window.ArtListerFiller;
  const send = (msg) => new Promise((resolve) => {
    try { chrome.runtime.sendMessage(msg, (r) => resolve(r || { ok: false, error: "No answer from the extension." })); }
    catch (e) { resolve({ ok: false, error: "The extension was updated. Reload this page." }); }
  });
  const store = {
    get: (k) => new Promise((r) => chrome.storage.local.get(k, (v) => r(v[k]))),
    set: (k, v) => new Promise((r) => chrome.storage.local.set({ [k]: v }, r)),
  };
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  let host, root, site, forced = false;
  const state = { artworks: [], selected: "", busy: false, report: null, lastFilled: null, minimized: false, error: "", offline: false };

  const CSS = `
    :host { all: initial; }
    * { box-sizing: border-box; font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
    .card { position: fixed; right: 16px; bottom: 16px; z-index: 2147483646; width: 290px; background: #fff; color: #222;
      border: 2px solid #7a4fd8; border-radius: 14px; padding: 12px 14px; box-shadow: 0 8px 28px rgba(0,0,0,.18); font-size: 14px; line-height: 1.4; }
    .head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }
    .brand { font-weight: 700; font-size: 14px; }
    .icon { border: 0; background: none; cursor: pointer; font-size: 18px; line-height: 1; color: #666; padding: 2px 6px; border-radius: 6px; }
    .icon:hover { background: #f1eefb; }
    .muted { color: #6b6560; font-size: 12.5px; }
    select, input { width: 100%; font: inherit; font-size: 13.5px; padding: 7px 8px; border: 1px solid #ddd6ce; border-radius: 9px; background: #fff; color: #222; }
    .pick { display: flex; gap: 8px; align-items: center; margin: 8px 0; }
    .thumb { width: 44px; height: 44px; border-radius: 8px; object-fit: cover; background: #eee; flex: none; }
    .btn { display: block; width: 100%; border: 1px solid #7a4fd8; background: #7a4fd8; color: #fff; font: inherit; font-weight: 600;
      padding: 9px; border-radius: 10px; cursor: pointer; margin-top: 6px; }
    .btn.secondary { background: #fff; color: #5b37b8; }
    .btn[disabled] { opacity: .55; cursor: default; }
    .note { border-radius: 9px; padding: 7px 9px; margin: 8px 0 2px; font-size: 12.5px; }
    .ok { background: #e7f5ed; color: #1f7a4a; } .warn { background: #fff4e0; color: #8a5a00; } .bad { background: #fbe9e7; color: #b3261e; }
    ul { margin: 4px 0 0 16px; padding: 0; } li { margin: 1px 0; }
    .divider { border-top: 1px solid #eee; margin: 10px 0 6px; }
    .tab { position: fixed; right: 16px; bottom: 16px; z-index: 2147483646; border: 2px solid #7a4fd8; background: #fff; color: #5b37b8;
      font: 600 13px system-ui, sans-serif; padding: 8px 12px; border-radius: 999px; cursor: pointer; box-shadow: 0 4px 14px rgba(0,0,0,.15); }
  `;

  function mount() {
    if (host) return;
    host = document.createElement("div");
    host.id = "art-lister-card-host";
    root = host.attachShadow({ mode: "open" });
    document.documentElement.appendChild(host);
    root.addEventListener("click", onClick);
    root.addEventListener("change", onChange);
  }

  function unmount() {
    if (host) { host.remove(); host = null; root = null; }
  }

  function art() { return state.artworks.find((a) => a.id === state.selected); }

  function render() {
    if (!root) return;
    if (state.minimized) {
      root.innerHTML = `<style>${CSS}</style><button class="tab" data-act="expand">Art Lister</button>`;
      return;
    }
    const a = art();
    const siteStatus = a && a.sites[site.key] && a.sites[site.key].status;
    let body = "";
    if (state.offline) {
      const fixBtn = state.fix === "allow"
        ? `<button class="btn" data-act="allow">Allow access to my art folder</button>`
        : `<button class="btn" data-act="setup">Open Art Lister</button>`;
      body = `<div class="note warn">${esc(state.error)}</div>${fixBtn}<button class="btn secondary" data-act="retry">Try again</button>`;
    } else if (state.error && !state.artworks.length) {
      body = `<div class="note bad">${esc(state.error)}</div><button class="btn secondary" data-act="retry">Try again</button>`;
    } else if (!state.artworks.length) {
      body = `<div class="muted">No art in Art Lister yet. Add a piece there, then come back.</div><button class="btn secondary" data-act="retry">Refresh</button>`;
    } else {
      const options = state.artworks.map((x) => {
        const st = x.sites[site.key] && x.sites[site.key].status;
        const tag = st ? ` (${st === "listed" ? "already listed" : st})` : "";
        return `<option value="${esc(x.id)}" ${x.id === state.selected ? "selected" : ""}>${esc(x.title || "Untitled")}${esc(tag)}</option>`;
      }).join("");
      body = `
        <div class="muted">${esc(site.name)} listing found. Fill it with:</div>
        <div class="pick">
          <img class="thumb" alt="" data-thumb ${a && a.thumb ? "" : "hidden"}>
          <div style="flex:1;min-width:0">
            <select data-act="pick" aria-label="Artwork">${options}</select>
            <div class="muted" style="margin-top:3px">${esc([a && a.size, a && a.price ? "$" + a.price : ""].filter(Boolean).join(" · "))}</div>
          </div>
        </div>
        ${siteStatus === "listed" ? `<div class="note warn">This one is already marked as listed on ${esc(site.name)}.</div>` : ""}
        <button class="btn" data-act="fill" ${state.busy ? "disabled" : ""}>${state.busy ? "Filling…" : site.multiStep ? "Fill this step" : "Fill this listing"}</button>
        ${site.multiStep && !state.report ? `<div class="muted" style="margin-top:4px">${esc(site.name)} has several steps. Press Fill on each one.</div>` : ""}
        ${reportHtml()}
        ${markHtml()}
      `;
    }
    root.innerHTML = `<style>${CSS}</style>
      <div class="card" role="dialog" aria-label="Art Lister">
        <div class="head"><span class="brand">🎨 Art Lister</span>
          <span><button class="icon" data-act="minimize" title="Make smaller" aria-label="Make smaller">–</button>
          <button class="icon" data-act="close" title="Hide on this page" aria-label="Hide">×</button></span></div>
        ${body}
      </div>`;
    loadThumb();
  }

  function reportHtml() {
    const r = state.report;
    if (!r) return "";
    let h = "";
    if (r.error) return `<div class="note bad">${esc(r.error)}</div>`;
    if (r.missing && r.missing.length) h += `<div class="note warn">Art Lister is missing: ${esc(r.missing.join(" "))}</div>`;
    const photoText = r.photos ? `${r.filled.length ? " and " : ""}${r.photos} photo${r.photos > 1 ? "s" : ""}` : "";
    if (!r.filled.length && !r.photos) h += `<div class="note warn">Nothing to fill on this ${site.multiStep ? "step" : "page"}.</div>`;
    else h += `<div class="note ok">Filled: ${esc(r.filled.join(", "))}${esc(photoText)}.</div>`;
    if (site.multiStep && site.stepHint) h += `<div class="muted" style="margin-top:6px">${esc(site.stepHint)}</div>`;
    if (r.skipped && r.skipped.length) h += `<div class="note warn"><b>Please choose yourself on this ${site.multiStep ? "step" : "page"}:</b> ${esc(r.skipped.join(", "))}<br><span class="muted">No close match in ${esc(site.name)}'s list, or it's empty in Art Lister.</span></div>`;
    const todo = [...r.missed.map((m) => `${m} (couldn't find the box)`), ...(r.photosFailed ? ["Photos: add them from your art folder"] : []), ...site.leftForHer];
    if (todo.length) h += `<div class="note warn">Please do yourself:<ul>${todo.map((t) => `<li>${esc(t)}</li>`).join("")}</ul></div>`;
    h += `<div class="muted" style="margin-top:6px">Check everything, then publish on ${esc(site.name)}. Art Lister never clicks Publish.</div>`;
    return h;
  }

  function markHtml() {
    const lf = state.lastFilled;
    const show = state.report && !state.report.error || (lf && lf.site === site.key);
    if (!show) return "";
    const which = lf && lf.site === site.key ? state.artworks.find((x) => x.id === lf.id) : art();
    if (!which) return "";
    const link = site.isListingUrl(location.href) ? location.href : "";
    return `<div class="divider"></div>
      <div class="muted">Published “${esc(which.title)}”? Paste its link (optional):</div>
      <input data-link placeholder="https://…" value="${esc(link)}" style="margin-top:4px">
      <button class="btn secondary" data-act="mark" data-id="${esc(which.id)}">Mark as listed</button>`;
  }

  async function loadThumb() {
    const a = art();
    const img = root && root.querySelector("[data-thumb]");
    if (!img || !a || !a.thumb) return;
    const r = await send({ type: "call", req: { op: "photo", ref: a.thumb } });
    if (r.ok && img.isConnected) { img.src = r.dataUrl; img.onerror = () => { img.hidden = true; }; }
  }

  async function load() {
    state.error = ""; state.offline = false;
    const r = await send({ type: "call", req: { op: "artworks" } });
    if (!r.ok) {
      state.error = r.error; state.artworks = [];
      state.offline = !!(r.needsPermission || r.needsSetup);
      state.fix = r.needsPermission ? "allow" : r.needsSetup ? "setup" : "";
      render(); return;
    }
    state.artworks = r.data.artworks;
    if (!state.artworks.some((a) => a.id === state.selected)) {
      // Default: newest piece not yet listed on this site.
      const fresh = state.artworks.find((a) => !(a.sites[site.key] && a.sites[site.key].status));
      state.selected = (fresh || state.artworks[0] || {}).id || "";
    }
    render();
  }

  async function fill() {
    const a = art();
    if (!a || state.busy) return;
    state.busy = true; state.report = null; render();
    const r = await send({ type: "call", req: { op: "listing", id: a.id, site: site.key } });
    if (!r.ok) { state.busy = false; state.report = { error: r.error }; render(); return; }
    const data = r.data;
    const result = await Filler.fillAll(site, data);
    // Photos: fetch from the app and drop them into the site's upload box.
    let photos = 0, photosFailed = false;
    const hasUpload = !!document.querySelector("input[type=file]");
    if (data.photos && data.photos.length && hasUpload) {
      const files = [];
      for (const p of data.photos) {
        const pr = await send({ type: "call", req: { op: "photo", ref: p.ref } });
        if (pr.ok) files.push(Filler.dataUrlToFile(pr.dataUrl, `${data.id}-${p.name}`));
      }
      const res = files.length ? Filler.attachFiles(files, site.photos || {}) : false;
      if (res === true) photos = files.length;
      // On multi-step sites the upload box is only on one step, so a missing box isn't a problem.
      else if (res !== "skipped" && !site.multiStep) photosFailed = true;
    }
    if (data.photos && data.photos.length && !hasUpload && !site.multiStep) photosFailed = true;
    state.report = { ...result, photos, photosFailed, missing: data.missing };
    state.lastFilled = { site: site.key, id: a.id, at: Date.now() };
    await store.set("lastFilled", state.lastFilled);
    state.busy = false;
    render();
  }

  async function mark(id) {
    const linkEl = root.querySelector("[data-link]");
    const link = linkEl ? linkEl.value.trim() : "";
    const r = await send({ type: "call", req: { op: "setSite", id, site: site.key, status: "listed", link } });
    if (!r.ok) { state.report = { error: r.error }; render(); return; }
    const a = state.artworks.find((x) => x.id === id);
    if (a) a.sites = r.data.sites;
    state.lastFilled = null;
    await store.set("lastFilled", null);
    state.report = null;
    render();
    const card = root.querySelector(".card");
    if (card) card.insertAdjacentHTML("beforeend", `<div class="note ok">Saved in Art Lister: listed on ${esc(site.name)}.</div>`);
  }

  async function onClick(e) {
    const t = e.target.closest("[data-act]");
    if (!t) return;
    const act = t.dataset.act;
    if (act === "fill") fill();
    else if (act === "retry") load();
    else if (act === "allow") send({ type: "openApp", hash: "#allow" });
    else if (act === "setup") send({ type: "openApp", hash: "#setup" });
    else if (act === "mark") mark(t.dataset.id);
    else if (act === "minimize") { state.minimized = true; await store.set("minimized", true); render(); }
    else if (act === "expand") { state.minimized = false; await store.set("minimized", false); render(); }
    else if (act === "close") unmount();
  }

  function onChange(e) {
    const t = e.target.closest("[data-act='pick']");
    if (t) { state.selected = t.value; state.report = null; render(); }
  }

  async function show(s) {
    site = s;
    mount();
    state.minimized = !!(await store.get("minimized"));
    state.lastFilled = (await store.get("lastFilled")) || null;
    render();
    load();
  }

  async function check() {
    const s = Sites.detect() || (forced ? Sites.fromHost() : null);
    if (s && (!site || s.key !== site.key || !host)) show(s);
    else if (!s && host && !forced) unmount();
  }

  chrome.runtime.onMessage.addListener((msg) => {
    if (msg && msg.type === "openCard") {
      forced = true;
      const s = Sites.detect() || Sites.fromHost();
      if (s) { state.minimized = false; store.set("minimized", false).then(() => show(s)); }
    }
  });

  // Coming back to this tab after allowing access in Art Lister: try again by itself.
  document.addEventListener("visibilitychange", () => { if (!document.hidden && host && state.offline) load(); });

  // Etsy and eBay change pages without reloading, so keep an eye on the address.
  let lastUrl = "";
  setInterval(() => { if (location.href !== lastUrl) { lastUrl = location.href; check(); } }, 800);
  check();
})();
