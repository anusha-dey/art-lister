const statusEl = document.getElementById("status");
const showBtn = document.getElementById("show");

chrome.runtime.sendMessage({ type: "call", req: { op: "status" } }, (r) => {
  const st = r && r.ok && r.data.status;
  if (st === "ready") { statusEl.textContent = "Your art folder is connected ✓"; statusEl.className = "status ok"; }
  else if (st === "permission") { statusEl.textContent = "Chrome needs your OK to use your art folder. Open Art Lister and click Allow."; statusEl.className = "status bad"; }
  else { statusEl.textContent = "Open Art Lister to choose your art folder."; statusEl.className = "status bad"; }
});

document.getElementById("open").addEventListener("click", () => {
  chrome.runtime.sendMessage({ type: "openApp", hash: "" }, () => window.close());
});

showBtn.addEventListener("click", () => {
  showBtn.disabled = true;
  chrome.runtime.sendMessage({ type: "showCard" }, (r) => {
    if (r && r.ok) window.close();
    else {
      showBtn.disabled = false;
      statusEl.textContent = (r && r.error) || "Couldn't show the card here. It works on Etsy, eBay and Saatchi Art.";
      statusEl.className = "status bad";
    }
  });
});
