// Small helpers: photo drop zones, character counters, tabs, confirmations.
(function () {
  // Drop zones with previews
  document.querySelectorAll("[data-dropzone]").forEach(function (zone) {
    var input = zone.querySelector("input[type=file]");
    var previews = zone.parentElement.querySelector("[data-previews]");
    function show() {
      if (input.dataset.autosubmit !== undefined && input.files.length) {
        zone.querySelector("span").textContent = "Uploading…";
        input.form.submit();
        return;
      }
      if (!previews) return;
      previews.innerHTML = "";
      Array.from(input.files).forEach(function (f) {
        if (f.type.startsWith("image/") && !/heic|heif/i.test(f.type)) {
          var img = document.createElement("img");
          img.src = URL.createObjectURL(f);
          img.alt = f.name;
          previews.appendChild(img);
        } else {
          var s = document.createElement("span");
          s.className = "muted";
          s.textContent = f.name;
          previews.appendChild(s);
        }
      });
    }
    input.addEventListener("change", show);
    ["dragenter", "dragover"].forEach(function (ev) {
      zone.addEventListener(ev, function (e) { e.preventDefault(); zone.classList.add("over"); });
    });
    ["dragleave", "drop"].forEach(function (ev) {
      zone.addEventListener(ev, function (e) { e.preventDefault(); zone.classList.remove("over"); });
    });
    zone.addEventListener("drop", function (e) {
      if (e.dataTransfer && e.dataTransfer.files.length) {
        input.files = e.dataTransfer.files;
        show();
      }
    });
  });

  // Character counters
  document.querySelectorAll("[data-count]").forEach(function (el) {
    var counter = el.parentElement.querySelector(".counter");
    var max = parseInt(counter.dataset.max, 10);
    function upd() {
      counter.textContent = el.value.length + " / " + max;
      counter.classList.toggle("over", el.value.length > max);
    }
    el.addEventListener("input", upd); upd();
  });
  document.querySelectorAll("[data-tagcount]").forEach(function (el) {
    var counter = el.parentElement.querySelector(".counter");
    var max = parseInt(counter.dataset.tags, 10);
    function upd() {
      var tags = el.value.split(/[,\n]/).map(function (t) { return t.trim(); }).filter(Boolean);
      var tooLong = tags.filter(function (t) { return t.length > 20; }).length;
      counter.textContent = tags.length + " / " + max + " tags" + (tooLong ? " · " + tooLong + " too long" : "");
      counter.classList.toggle("over", tags.length > max || tooLong > 0);
    }
    el.addEventListener("input", upd); upd();
  });

  // Tabs
  document.querySelectorAll("[data-tabs]").forEach(function (tabs) {
    var form = tabs.closest("form");
    tabs.querySelectorAll("[data-tab]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        tabs.querySelectorAll(".tab").forEach(function (b) { b.classList.toggle("active", b === btn); });
        form.querySelectorAll("[data-pane]").forEach(function (p) { p.hidden = p.dataset.pane !== btn.dataset.tab; });
      });
    });
  });

  // Confirmations and busy buttons
  document.querySelectorAll("form[data-confirm]").forEach(function (f) {
    f.addEventListener("submit", function (e) { if (!window.confirm(f.dataset.confirm)) e.preventDefault(); });
  });
  document.querySelectorAll("button[data-busy]").forEach(function (b) {
    b.closest("form").addEventListener("submit", function (e) {
      if (e.defaultPrevented) return;
      setTimeout(function () { b.disabled = true; b.textContent = b.dataset.busy; }, 0);
    });
  });

  // Copy buttons
  document.querySelectorAll("[data-copy]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var src = btn.parentElement.querySelector("[data-copy-src]");
      var text = src.value !== undefined ? src.value : src.textContent;
      var done = function () {
        btn.dataset.label = btn.dataset.label || btn.textContent;
        btn.textContent = "Copied ✓ Now paste into ChatGPT"; btn.classList.add("copied");
        var label = btn.dataset.label || (btn.dataset.label = btn.textContent);
        setTimeout(function () { btn.textContent = label; btn.classList.remove("copied"); }, 2500);
      };
      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(text).then(done);
      } else { // fallback
        src.select && src.select(); document.execCommand("copy"); done();
      }
    });
  });

  // Unsaved-changes note and leave warning
  document.querySelectorAll("form[data-dirty-guard]").forEach(function (f) {
    var dirty = false, note = f.querySelector("[data-dirty-note]");
    f.addEventListener("input", function () { dirty = true; if (note) note.hidden = false; });
    f.addEventListener("submit", function () { dirty = false; });
    window.addEventListener("beforeunload", function (e) { if (dirty) { e.preventDefault(); e.returnValue = ""; } });
  });
})();
