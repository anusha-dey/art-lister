// Form-filling engine. Finds fields by their visible labels (like Simplify does) or by
// exact selectors from a site recipe, and sets values in a way React/Vue forms notice.
(() => {
  if (window.ArtListerFiller) return;

  const norm = (s) => (s || "").replace(/\s+/g, " ").trim();
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  function visible(el) {
    if (!el || !el.isConnected) return false;
    const r = el.getBoundingClientRect();
    const st = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && st.visibility !== "hidden" && st.display !== "none";
  }

  // Everything a person would read as this field's name.
  function labelText(el) {
    const bits = [];
    if (el.labels) for (const l of el.labels) bits.push(l.textContent);
    const lb = el.getAttribute("aria-labelledby");
    if (lb) for (const id of lb.split(/\s+/)) { const n = document.getElementById(id); if (n) bits.push(n.textContent); }
    bits.push(el.getAttribute("aria-label"), el.getAttribute("placeholder"), el.getAttribute("title"),
      el.getAttribute("name"), el.id, el.dataset && el.dataset.testid);
    // Nearby label-ish text: walk up a few levels looking for a label/legend/heading before the field.
    let node = el;
    for (let depth = 0; depth < 4 && node && node.parentElement; depth++) {
      node = node.parentElement;
      const cand = node.querySelector(":scope > label, :scope > legend, :scope > h2, :scope > h3, :scope > h4, :scope > [class*='label' i]");
      if (cand && !cand.contains(el)) { bits.push(cand.textContent); break; }
      if (node.tagName === "FIELDSET") { const lg = node.querySelector("legend"); if (lg) bits.push(lg.textContent); }
    }
    return norm(bits.filter(Boolean).join(" | "));
  }

  const FIELD_SEL = "input:not([type=hidden]):not([type=file]):not([type=checkbox]):not([type=radio]):not([type=submit]):not([type=button]), textarea, select, [contenteditable='true'], [role='textbox']";

  // Bot traps (e.g. Saatchi's hidden "fax" box) must never be filled.
  const isTrap = (el) => /^(fax|honeypot|hp)$/i.test(el.name || "") || /^(fax|honeypot)$/i.test(el.id || "");

  function findField(spec, used) {
    for (const sel of spec.selectors || []) {
      for (const el of document.querySelectorAll(sel)) if (visible(el) && !used.has(el) && !isTrap(el)) return el;
    }
    if (!spec.labels) return null;
    const fields = [...document.querySelectorAll(FIELD_SEL)].filter((el) => visible(el) && !used.has(el) && !isTrap(el) && !el.closest("#art-lister-card-host"));
    for (const re of spec.labels) {
      for (const el of fields) {
        const t = labelText(el);
        if (re.test(t) && !(spec.notLabels || []).some((nre) => nre.test(t))) return el;
      }
    }
    return null;
  }

  function nativeSet(el, value) {
    const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    const setter = Object.getOwnPropertyDescriptor(proto, "value").set;
    setter.call(el, value);
  }

  function fire(el, ...types) {
    for (const t of types) el.dispatchEvent(new Event(t, { bubbles: true }));
  }

  // `want` can be a RegExp, a predicate (text) => bool, or plain text.
  function tester(want) {
    if (typeof want === "function") return (txt) => want(norm(txt));
    if (want instanceof RegExp) return (txt) => want.test(norm(txt));
    return (txt) => norm(txt).toLowerCase() === String(want).toLowerCase();
  }

  function matchOption(options, want) {
    const test = tester(want);
    return [...options].find((o) => test(norm(o.textContent)) || test(o.value || ""));
  }

  async function setValue(el, value) {
    if (value === undefined || value === null || value === "") return false;
    el.focus && el.focus();
    if (el.tagName === "SELECT") {
      const opt = (typeof value === "function" || value instanceof RegExp) ? matchOption(el.options, value) : bestOption([...el.options], value);
      if (!opt) return false;
      el.value = opt.value;
      fire(el, "input", "change");
      return true;
    }
    if (el.isContentEditable || el.getAttribute("role") === "textbox" && !("value" in el)) {
      el.focus();
      document.execCommand("selectAll", false, null);
      const ok = document.execCommand("insertText", false, String(value));
      if (!ok) el.innerText = String(value);
      fire(el, "input", "change");
      return true;
    }
    nativeSet(el, String(value));
    fire(el, "input", "change");
    el.dispatchEvent(new Event("blur", { bubbles: true }));
    return true;
  }

  function key(el, k, code) {
    for (const t of ["keydown", "keypress", "keyup"]) {
      el.dispatchEvent(new KeyboardEvent(t, { key: k, code: k, keyCode: code, which: code, bubbles: true, cancelable: true }));
    }
  }

  // Tag boxes: type each tag and press Enter (or click a nearby "Add").
  async function typeTags(el, tags) {
    let n = 0;
    for (const tag of tags) {
      nativeSet(el, tag);
      fire(el, "input");
      key(el, "Enter", 13);
      await sleep(60);
      if (el.value === tag) {
        // Look a few levels up for this box's own "Add" button.
        let box = el.parentElement, add = null;
        for (let i = 0; i < 4 && box && !add; i++, box = box.parentElement) {
          add = [...box.querySelectorAll("button")].find((b) => /^\s*add\s*$/i.test(b.textContent));
        }
        if (add) { add.click(); await sleep(80); }
      }
      if (el.value === tag) { nativeSet(el, ""); fire(el, "input"); } else n++;
    }
    return n;
  }

  // Radio/choice groups and button-style pickers: find the group by its label, click the matching option.
  async function chooseOption(spec, want) {
    const test = tester(want);
    const select = findField({ labels: spec.labels, selectors: spec.selectors }, new Set());
    if (select && select.tagName === "SELECT") return setValue(select, want);
    const radios = [...document.querySelectorAll("input[type=radio]")].filter((r) => {
      const group = r.closest("fieldset, [role=radiogroup], div");
      return group && spec.labels.some((re) => re.test(labelText(group.querySelector("legend, label") || group)));
    });
    for (const r of radios) {
      if (test(labelText(r)) || test(r.closest("label") ? r.closest("label").textContent : "")) {
        r.click();
        fire(r, "change");
        return true;
      }
    }
    return false;
  }

  function dataUrlToFile(dataUrl, name) {
    const [head, b64] = dataUrl.split(",");
    const type = (head.match(/data:(.*?);/) || [])[1] || "image/jpeg";
    const bin = atob(b64);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return new File([bytes], name, { type, lastModified: Date.now() });
  }

  function attachFiles(files, spec = {}) {
    if (spec.skipIf && document.querySelector(spec.skipIf)) return "skipped";
    const inputs = [...document.querySelectorAll((spec.selectors || []).concat(["input[type=file]"]).join(", "))]
      .filter((i) => i.type === "file" && (!i.accept || /image|jpe?g|png/i.test(i.accept)));
    const input = inputs[0];
    if (!input) return false;
    const dt = new DataTransfer();
    for (const f of input.multiple ? files : files.slice(0, 1)) dt.items.add(f);
    input.files = dt.files;
    fire(input, "input", "change");
    return true;
  }

  // Rich-text editors inside a same-origin frame (eBay's description box).
  async function setRichText(frameOrEl, text) {
    let doc = document, ed = frameOrEl;
    if (frameOrEl.tagName === "IFRAME") {
      doc = frameOrEl.contentDocument;
      if (!doc) return false;
      ed = doc.querySelector("[contenteditable='true']") || (doc.body && doc.body.isContentEditable ? doc.body : null);
      frameOrEl.focus();
    }
    if (!ed) return false;
    if (ed.tagName === "TEXTAREA") return setValue(ed, text);
    ed.focus();
    // Select just the editor's contents (not the whole page) before replacing them.
    const sel = doc.getSelection();
    const range = doc.createRange();
    range.selectNodeContents(ed);
    sel.removeAllRanges();
    sel.addRange(range);
    const escHtml = (l) => l.replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
    // Blank lines separate paragraphs; single line breaks stay line breaks.
    const html = String(text).trim().split(/\n\s*\n/).map((par) => `<p>${par.split("\n").map(escHtml).join("<br>")}</p>`).join("");
    if (!doc.execCommand("insertHTML", false, html)) ed.innerHTML = html;
    ed.dispatchEvent(new Event("input", { bubbles: true }));
    ed.dispatchEvent(new Event("change", { bubbles: true }));
    ed.dispatchEvent(new Event("blur", { bubbles: true }));
    return true;
  }

  // Pick the best option for `value`: exact text, then "2020-Now 2020 to Now"-style labels,
  // then an option contained in her value ("Stretched canvas" -> "Canvas", longest first),
  // then same first 7 letters ("Impressionist" -> "Impressionism").
  // Pick the site's option that best matches her wording. `value` may be one string or a list of
  // candidates in order of preference (e.g. ["gardens", "Garden", "Botanic", "Nature"]).
  // Tries: exact, singular/plural, "2020-Now 2020 to Now"-style labels, an option contained in
  // her words ("Stretched canvas" -> "Canvas"), then the same first 6 letters ("Realistic" -> "Realism").
  const singular = (t) => t.split(" ").map((w) => w.replace(/ies$/, "y").replace(/([^s])s$/, "$1")).join(" ");
  function bestOption(elements, value) {
    const candidates = [].concat(value).filter(Boolean).map((v) => norm(String(v)).toLowerCase());
    const opts = elements.map((o) => [o, norm(o.textContent).toLowerCase()])
      .filter(([o, t]) => t && !/^(select|choose|search)\b/.test(t) && !(o.tagName === "OPTION" && o.value === "" && /select|choose/i.test(t)));
    const esc = (t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    for (const want of candidates) {
      const hit = opts.find(([, t]) => t === want) ||
        opts.find(([, t]) => singular(t) === singular(want)) ||
        opts.find(([, t]) => t.startsWith(want + " ")) ||
        opts.filter(([, t]) => t.length > 2 && t !== "other" && new RegExp("\\b" + esc(t) + "s?\\b").test(want)).sort((x, y) => y[1].length - x[1].length)[0] ||
        (want.length >= 6 ? opts.find(([, t]) => t.length >= 6 && t.slice(0, 6) === want.slice(0, 6)) : null);
      if (hit) return hit[0];
    }
    return null;
  }

  function press(el) {
    for (const t of ["pointerdown", "mousedown", "pointerup", "mouseup"]) el.dispatchEvent(new MouseEvent(t, { bubbles: true, cancelable: true }));
    el.click();
  }

  // Search-and-pick lists (Saatchi's Medium / Materials / Style). Opens the list, picks the best of the
  // site's own options, and types only that option's exact name if the list needs filtering.
  // Never leaves made-up text behind. `values` = list of picks; each pick = string or list of candidates.
  async function pickCombo(input, values) {
    const listOf = () => document.getElementById(input.getAttribute("aria-controls") || "") ||
      document.getElementById(input.id + "-listbox") || input.closest("div").parentElement;
    const options = () => [...listOf().querySelectorAll("[role='option']")];
    const type = async (text) => { nativeSet(input, text); fire(input, "input"); await sleep(350); };
    let n = 0;
    for (const pick of [].concat(values).map((v) => (Array.isArray(v) ? v : [v]))) {
      if (!pick.filter(Boolean).length) continue;
      input.focus(); press(input); await sleep(250);
      let opt = bestOption(options(), pick);
      if (!opt && !options().length) { await type(String(pick[0])); opt = bestOption(options(), pick); }
      if (opt && !visible(opt)) {
        const name = norm(opt.textContent);
        await type(name);
        opt = options().find((o) => norm(o.textContent).toLowerCase() === name.toLowerCase()) || opt;
      }
      if (opt) { press(opt); n++; await sleep(250); }
      else if (input.value) { await type(""); }
    }
    key(input, "Escape", 27);
    return n;
  }

  // Dropdown-button pickers (eBay item specifics): open the menu, pick the matching option,
  // or type into its "enter your own" box and press Enter.
  async function pickFromMenu(button, value) {
    const want = norm(String(value)).toLowerCase();
    const menuOf = () => document.getElementById(button.getAttribute("aria-controls")) || button.parentElement;
    if (button.getAttribute("aria-expanded") !== "true") { button.click(); await sleep(250); }
    const menu = menuOf();
    const findOpt = () => bestOption([...menu.querySelectorAll("[role^='menuitem']")], value);
    let opt = findOpt();
    const search = menu.querySelector("input[type='text'], input:not([type])");
    if (!opt && search) {
      search.focus();
      nativeSet(search, String(value));
      fire(search, "input");
      await sleep(400);
      opt = findOpt();
      if (!opt) { key(search, "Enter", 13); await sleep(250); }
    }
    if (opt) {
      if (opt.getAttribute("aria-checked") !== "true") opt.click();
      await sleep(150);
    }
    if (button.getAttribute("aria-expanded") === "true") { key(document.activeElement || button, "Escape", 27); button.click(); await sleep(100); }
    const shown = norm(button.textContent).toLowerCase();
    return !!opt || shown.includes(want);
  }

  // Tick checkboxes whose label reads exactly like one of `labels` (e.g. "Signed: Yes").
  function tickByLabel(labels, scopeSel) {
    const wanted = labels.map((l) => norm(l).toLowerCase());
    let n = 0;
    for (const cb of document.querySelectorAll((scopeSel ? scopeSel + " " : "") + "input[type=checkbox]")) {
      const t = norm(cb.labels && cb.labels[0] ? cb.labels[0].textContent : (cb.closest("label") || {}).textContent).toLowerCase();
      if (wanted.includes(t) && !cb.checked) { cb.click(); n++; }
    }
    return n;
  }

  function highlight(el) {
    const prev = el.style.outline;
    el.style.outline = "2px solid #7a4fd8";
    el.style.outlineOffset = "2px";
    setTimeout(() => { el.style.outline = prev; }, 2500);
  }

  // Run a site recipe against the page. Returns { filled: [names], missed: [names] }.
  async function fillAll(recipe, data) {
    const used = new Set();
    const filled = [], missed = [], skipped = [];
    // A box for this field is on screen (so she should pick it herself if we couldn't).
    const onPage = (spec) => {
      if (spec.type === "radio") return [...document.querySelectorAll(`input[type=radio][name="${spec.radioName}"]`)]
        .some((x) => visible(x) || [...(x.labels || [])].some(visible) || visible(x.closest("label")));
      if (spec.type === "button" || spec.type === "menus" || spec.type === "ticks") return false;
      return !!findField(spec, used);
    };
    const couldnt = (spec) => { if (!spec.optional) missed.push(spec.name); else if (spec.askIfEmpty && onPage(spec)) skipped.push(spec.name); };
    for (const spec of recipe.fields) {
      const value = spec.type === "choice" ? spec.option(data) : (typeof spec.value === "function" ? spec.value(data) : spec.value);
      if (value === undefined || value === null || value === "" || (Array.isArray(value) && !value.flat().filter(Boolean).length)) { couldnt(spec); continue; }
      try {
        if (spec.type === "choice") {
          if (await chooseOption(spec, value)) filled.push(spec.name);
          else couldnt(spec);
          continue;
        }
        if (spec.type === "menus") {
          // value: { "Style": "Impressionist", ... } -> one dropdown button per key
          for (const [name, v] of Object.entries(value)) {
            if (!v) continue;
            const btn = document.querySelector(`button[name="${(spec.buttonPrefix || "") + name}"]`);
            if (!btn) continue;
            if (await pickFromMenu(btn, v)) { highlight(btn); filled.push(name); }
          }
          continue;
        }
        if (spec.type === "radio") {
          // Radio group by its name, option by its label text.
          // Only radios on the current screen (styled radios hide the input itself, so check its label too).
          const onScreen = (x) => visible(x) || [...(x.labels || [])].some(visible) || visible(x.closest("label"));
          const radios = [...document.querySelectorAll(`input[type=radio][name="${spec.radioName}"]`)].filter(onScreen);
          const test = tester(value);
          const r = radios.find((x) => test(labelText(x)) || test(x.value) || test((x.closest("label") || {}).textContent || ""));
          if (r) { if (!r.checked) press(r); fire(r, "change"); filled.push(spec.name); if (spec.waitAfter) await sleep(spec.waitAfter); }
          else if (radios.length) couldnt(spec);
          continue;
        }
        if (spec.type === "button") {
          // Click a button whose text is exactly the value (Saatchi's category tiles).
          const b = [...document.querySelectorAll("button")].find((x) => !x.closest("#art-lister-card-host") &&
            norm(x.textContent).toLowerCase() === norm(String(value)).toLowerCase() && visible(x));
          if (b) { press(b); filled.push(spec.name); await sleep(spec.waitAfter || 300); }
          continue;
        }
        if (spec.type === "combo") {
          const el = findField(spec, used);
          if (!el) { if (!spec.optional) missed.push(spec.name); continue; }
          used.add(el);
          if (await pickCombo(el, value)) { highlight(el); filled.push(spec.name); } else { used.delete(el); couldnt(spec); }
          continue;
        }
        if (spec.type === "ticks") {
          const n = tickByLabel(value, spec.scope);
          if (n) filled.push(`${spec.name} (${n})`);
          continue;
        }
        const el = findField(spec, used);
        if (!el) { if (!spec.optional) missed.push(spec.name); continue; }
        used.add(el);
        let ok;
        if (spec.type === "tags") ok = (await typeTags(el, value)) > 0;
        else if (spec.type === "richtext" || el.tagName === "IFRAME" || el.isContentEditable) ok = await setRichText(el, value);
        // Dropdowns get the candidate list as a list; text boxes get it joined.
        else ok = await setValue(el, Array.isArray(value) && el.tagName !== "SELECT" ? value.join(", ") : value);
        if (ok) { highlight(el); filled.push(spec.name); } else { used.delete(el); couldnt(spec); }
      } catch (e) {
        if (!spec.optional) missed.push(spec.name);
      }
      await sleep(40);
    }
    return { filled, missed, skipped };
  }

  window.ArtListerFiller = { fillAll, attachFiles, dataUrlToFile, findField, labelText, setValue, setRichText, pickFromMenu, pickCombo, bestOption };
})();
