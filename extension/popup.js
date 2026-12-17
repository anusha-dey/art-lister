const statusEl = document.getElementById("status");
const showBtn = document.getElementById("show");

chrome.runtime.sendMessage({ type: "api", path: "/api/status" }, (r) => {
  if (r && r.ok && r.data && r.data.set_up) {
    statusEl.textContent = "Art Lister is running ✓";
    statusEl.className = "status ok";
  } else if (r && r.ok) {
    statusEl.textContent = "Art Lister is running, but needs setting up. Open it to finish.";
    statusEl.className = "status bad";
  } else {
    statusEl.textContent = "Art Lister isn't running. Start it on this computer.";
    statusEl.className = "status bad";
  }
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
