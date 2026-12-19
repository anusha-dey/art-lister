// Routes requests from the card (on Etsy/eBay/Saatchi) to a hidden extension page that can read
// her art folder, and opens the Art Lister page when asked.

const APP_URL = chrome.runtime.getURL("app.html");
let creating = null;

async function ensureOffscreen() {
  const contexts = await chrome.runtime.getContexts({ contextTypes: ["OFFSCREEN_DOCUMENT"] });
  if (contexts.length) return;
  if (!creating) {
    creating = chrome.offscreen.createDocument({
      url: "offscreen.html",
      reasons: ["BLOBS"],
      justification: "Read artwork details and photos from the art folder she chose, to fill in listing forms.",
    }).finally(() => { creating = null; });
  }
  await creating;
}

async function call(req) {
  await ensureOffscreen();
  const values = await chrome.storage.local.get(["settings", "useOPFS"]);
  const res = await chrome.runtime.sendMessage({ target: "offscreen", req, values });
  return res || { ok: false, error: "No answer from Art Lister." };
}

async function openApp(hash = "") {
  // Find an Art Lister tab that's already open (works for our own pages without extra permissions).
  const open = (await chrome.runtime.getContexts({ contextTypes: ["TAB"] })).filter((c) => (c.documentUrl || "").startsWith(APP_URL));
  if (open.length) {
    await chrome.tabs.update(open[0].tabId, { active: true, url: APP_URL + hash });
    await chrome.windows.update(open[0].windowId, { focused: true });
  } else {
    await chrome.tabs.create({ url: APP_URL + hash });
  }
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (!msg || msg.target === "offscreen") return false;
  if (msg.type === "call") {
    call(msg.req).then(sendResponse, (e) => sendResponse({ ok: false, error: String(e && e.message || e) }));
    return true;
  }
  if (msg.type === "openApp") {
    openApp(msg.hash || "").then(() => sendResponse({ ok: true }));
    return true;
  }
  if (msg.type === "showCard") {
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

// First install: open Art Lister so she can choose her art folder.
chrome.runtime.onInstalled.addListener((d) => { if (d.reason === "install") openApp("#setup"); });
