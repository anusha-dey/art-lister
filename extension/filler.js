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

  function findField(spec, used) {
    for (const sel of spec.selectors || []) {
      for (const el of document.querySelectorAll(sel)) if (visible(el) && !used.has(el)) return el;
    }
    if (!spec.labels) return null;
    const fields = [...document.querySelectorAll(FIELD_SEL)].filter((el) => visible(el) && !used.has(el));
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
      const opt = matchOption(el.options, value);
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
        const box = el.closest("div, fieldset, section") || document;
        const add = [...box.querySelectorAll("button")].find((b) => /^\s*add\s*$/i.test(b.textContent));
        if (add) { add.click(); await sleep(60); }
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

  function highlight(el) {
    const prev = el.style.outline;
    el.style.outline = "2px solid #7a4fd8";
    el.style.outlineOffset = "2px";
    setTimeout(() => { el.style.outline = prev; }, 2500);
  }

  // Run a site recipe against the page. Returns { filled: [names], missed: [names] }.
  async function fillAll(recipe, data) {
    const used = new Set();
    const filled = [], missed = [];
    for (const spec of recipe.fields) {
      const value = spec.type === "choice" ? spec.option(data) : (typeof spec.value === "function" ? spec.value(data) : spec.value);
      if (value === undefined || value === null || value === "" || (Array.isArray(value) && !value.length)) continue;
      try {
        if (spec.type === "choice") {
          if (await chooseOption(spec, value)) filled.push(spec.name);
          else if (!spec.optional) missed.push(spec.name);
          continue;
        }
        const el = findField(spec, used);
        if (!el) { if (!spec.optional) missed.push(spec.name); continue; }
        used.add(el);
        let ok;
        if (spec.type === "tags") ok = (await typeTags(el, value)) > 0;
        else ok = await setValue(el, Array.isArray(value) ? value.join(", ") : value);
        if (ok) { highlight(el); filled.push(spec.name); } else if (!spec.optional) missed.push(spec.name);
      } catch (e) {
        if (!spec.optional) missed.push(spec.name);
      }
      await sleep(40);
    }
    return { filled, missed };
  }

  window.ArtListerFiller = { fillAll, attachFiles, dataUrlToFile, findField, labelText, setValue };
})();
