// Talks to the Art Lister app on this computer. Pages like etsy.com can't reach
// localhost themselves, so the card asks this service worker to do it.

const APP = "http://localhost:8765";

async function api(path, { method = "GET", body } = {}) {
  let res;
  try {
    res = await fetch(APP + path, {
      method,
      headers: body ? { "Content-Type": "application/json" } : {},
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch (e) {
    return { ok: false, offline: true, error: "Art Lister isn't running. Open it on this computer, then try again." };
  }
  let data = null;
  try { data = await res.json(); } catch (e) { /* not JSON */ }
  if (!res.ok) {
    if (data && data.error === "setup") return { ok: false, error: data.message };
    return { ok: false, error: (data && data.error) || `Art Lister said ${res.status}.` };
  }
  return { ok: true, data };
}

async function photo(path) {
  // Returns the photo as a data URL so the page can turn it into a File for the upload box.
  try {
    const res = await fetch(APP + path);
    if (!res.ok) return { ok: false, error: `Couldn't load photo (${res.status}).` };
    const blob = await res.blob();
    const buf = new Uint8Array(await blob.arrayBuffer());
    let bin = "";
    for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode.apply(null, buf.subarray(i, i + 0x8000));
    return { ok: true, dataUrl: `data:${blob.type || "image/jpeg"};base64,${btoa(bin)}` };
  } catch (e) {
    return { ok: false, offline: true, error: "Art Lister isn't running." };
  }
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg && msg.type === "api") {
    api(msg.path, msg).then(sendResponse);
    return true;
  }
  if (msg && msg.type === "photo") {
    photo(msg.path).then(sendResponse);
    return true;
  }
  if (msg && msg.type === "showCard") {
    // From the popup: put the card on the current tab, even if it's not a page we recognize.
    chrome.tabs.query({ active: true, currentWindow: true }).then(async ([tab]) => {
      if (!tab) return sendResponse({ ok: false });
      try {
        await chrome.scripting.executeScript({ target: { tabId: tab.id }, files: ["sites.js", "filler.js", "content.js"] });
        await chrome.tabs.sendMessage(tab.id, { type: "openCard" });
        sendResponse({ ok: true });
      } catch (e) {
        sendResponse({ ok: false, error: "Chrome doesn't allow the card on this page." });
      }
    });
    return true;
  }
  return false;
});
