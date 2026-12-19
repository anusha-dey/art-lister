import { handle } from "./lib/api.js";
import { useValues } from "./lib/store.js";

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (!msg || msg.target !== "offscreen") return false;
  useValues(msg.values || {});  // settings from the background (this page can't read chrome.storage)
  handle(msg.req).then(sendResponse);
  return true;
});
