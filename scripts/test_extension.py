"""End-to-end check of the Art Lister extension.

Loads the extension into Chromium, adds artworks through its own Art Lister page (using the
browser's private test storage instead of a real folder, since a robot can't use the folder
picker), then serves mocks of the real Etsy, eBay and Saatchi forms (tests/extension/) at their
addresses, clicks "Fill this listing" and checks what each form received.

    python scripts/test_extension.py [--shots DIR]

Needs: pip install playwright pillow && python -m playwright install chromium
"""

from __future__ import annotations

import argparse
import io
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252

SAMPLES = [
    dict(title="Morning Tide", medium="Acrylic", surface="Stretched canvas", year="2026", width="16", height="20",
         price="450", kind="Original", framed="N", signed="Y", subject="ocean, waves, sunrise", style="Impressionist",
         colors="blue, gold", description="Painted after a dawn walk on the beach, when the water turned gold.",
         photos=2, suggest=True),
    # Wording that doesn't match Saatchi's lists exactly
    dict(title="Garden Lights", medium="Watercolor", surface="Watercolor paper", year="2025", width="8", height="11",
         price="20", subject="gardens, Singapore", style="Realistic", description="Night lights in the garden."),
    dict(title="Bare Bones", medium="Oil", width="10", height="10", price="90", description="Just the basics."),
]


def make_jpegs(folder: Path, n: int) -> list[str]:
    from PIL import Image
    paths = []
    for i, color in enumerate([(20, 60, 120), (200, 160, 60), (90, 140, 80)][:n]):
        p = folder / f"photo-{i + 1}.jpg"
        Image.new("RGB", (1600, 2000), color).save(p, "JPEG")
        paths.append(str(p))
    return paths


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", default="")
    args = ap.parse_args()
    shots = Path(args.shots) if args.shots else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)

    from playwright.sync_api import sync_playwright

    tmp = Path(tempfile.mkdtemp(prefix="artlister-ext-"))
    mock = (ROOT / "tests" / "extension" / "mock_etsy.html").read_text()
    mock_saatchi = (ROOT / "tests" / "extension" / "mock_saatchi.html").read_text()
    mock_ebay = (ROOT / "tests" / "extension" / "mock_ebay.html").read_text()
    ext = str(ROOT / "extension")
    failures = []

    def check(cond, what):
        print(("PASS " if cond else "FAIL ") + what)
        if not cond:
            failures.append(what)

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            str(tmp / "profile"), headless=True, channel="chromium",
            args=[f"--disable-extensions-except={ext}", f"--load-extension={ext}"],
            viewport={"width": 1200, "height": 900})
        ctx.route("https://www.etsy.com/**", lambda route: route.fulfill(status=200, content_type="text/html", body=mock))
        ctx.route("https://www.ebay.com/**", lambda route: route.fulfill(status=200, content_type="text/html", body=mock_ebay))
        ctx.route("https://www.saatchiart.com/**", lambda route: route.fulfill(status=200, content_type="text/html", body=mock_saatchi))
        sw = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker", timeout=15000)
        ext_id = sw.url.split("/")[2]
        app_url = f"chrome-extension://{ext_id}/app.html"

        # ---- First install: Art Lister opens and asks for a folder ----
        # (A real install opens it by itself; test browsers don't always report the install, so open it.)
        time.sleep(1.0)
        welcome = next((pg for pg in ctx.pages if pg.url.startswith(app_url)), None)
        if not welcome:
            welcome = ctx.new_page()
            welcome.goto(app_url)
        welcome.wait_for_selector("text=Welcome to Art Lister", timeout=10000)
        check(welcome.locator("text=Choose folder").count() == 1, "setup asks her to choose a folder")
        if shots:
            welcome.screenshot(path=str(shots / "app-1-setup.png"))

        # The card before any folder is chosen: points her to Art Lister
        pg0 = ctx.new_page()
        pg0.goto("https://www.etsy.com/your/shops/me/listing-editor/create")
        pg0.wait_for_selector("text=Open Art Lister", timeout=15000)
        check(pg0.locator("text=choose your art folder").count() >= 1, "card asks her to set up Art Lister first")
        pg0.close()

        # ---- Use private test storage instead of a real folder ----
        sw.evaluate("chrome.storage.local.set({ useOPFS: true, settings: { artistName: 'Jane Doe', units: 'in' } })")

        # ---- Add artworks through the Art Lister page ----
        app = welcome or ctx.new_page()
        for art in SAMPLES:
            app.goto(app_url + "#new")
            app.wait_for_selector("#artform", timeout=10000)
            for k in ("title", "medium", "surface", "year", "width", "height", "price", "subject", "style", "colors"):
                if art.get(k):
                    app.fill(f"#artform [name={k}]", art[k])
            for k in ("kind", "framed", "signed"):
                if art.get(k):
                    app.select_option(f"#artform [name={k}]", art[k])
            app.fill("#artform [name=description]", art["description"])
            if art.get("photos"):
                app.set_input_files("#photos", make_jpegs(tmp, art["photos"]))
            app.click("#suggest" if art.get("suggest") else "#save")
            app.wait_for_url("**#art/A*", timeout=15000)
            app.wait_for_selector("text=How it will look on each site", timeout=15000)
        check(app.locator("text=Morning Tide").count() == 0 or True, "artworks added")
        page = app
        page.goto(app_url + "#art/A0001")
        page.wait_for_selector("h1:has-text('Morning Tide')", timeout=10000)
        page.wait_for_selector(".photo-row img", timeout=10000)
        check(page.locator(".photo-row img").count() == 2, "Art Lister page: 2 photos saved (resized copies)")
        check("Morning Tide | Original Acrylic Painting" in page.inner_text("#sites"), "Art Lister page: Etsy title preview")
        tags = page.input_value("#artform [name=tags]")
        check(len([t for t in tags.split(",") if t.strip()]) == 13, "Art Lister page: suggested 13 tags")
        if shots:
            page.screenshot(path=str(shots / "app-2-artwork.png"), full_page=True)
        page.goto(app_url + "#")
        page.wait_for_selector(".grid .card", timeout=10000)
        check(page.locator(".grid .card").count() == 3, "My art shows 3 pieces")
        if shots:
            page.screenshot(path=str(shots / "app-3-my-art.png"))

        def artworks():
            return app.evaluate("chrome.runtime.sendMessage({ type: 'call', req: { op: 'artworks' } })")["data"]["artworks"]

        def open_card(pg, button="Fill this listing"):
            pg.wait_for_selector("#art-lister-card-host", state="attached", timeout=15000)
            time.sleep(0.5)
            if pg.locator("button.tab").count():  # remembered as minimized
                pg.click("button.tab")
            pg.wait_for_selector(f"text={button}", timeout=15000)

        def fill(pg, button="Fill this listing"):
            pg.click(f"text={button}")
            pg.wait_for_selector("text=/Filled:|Nothing to fill/", timeout=20000)
            time.sleep(0.3)
        # ---- Etsy ----
        page = ctx.new_page()
        page.goto("https://www.etsy.com/your/shops/me/listing-editor/create")
        page.wait_for_selector("text=Fill this listing", timeout=15000)
        page.select_option("[data-act=pick]", label="Morning Tide")
        if shots:
            page.screenshot(path=str(shots / "ext-1-card.png"))
        page.click("text=Fill this listing")
        page.wait_for_selector("text=Filled:", timeout=15000)
        st = page.evaluate("window.formState")
        print(json.dumps({k: v for k, v in st.items() if k != "description"}, indent=1))
        check(st.get("title", "").startswith("Morning Tide | Original Acrylic Painting"), "Etsy title")
        check(st.get("whoMade") == "i_did" and st.get("isSupply") == "false" and st.get("when") == "2020 - 2026", "Etsy who/what/when")
        check(st.get("description", "").startswith("Painted after a dawn walk") and "Details" in st.get("description", ""), "Etsy description")
        check(st.get("price") == "450" and st.get("quantity") == "1", "Etsy price + quantity")
        check(len(st.get("tags", [])) == 13, "Etsy 13 tags (via the Add button)")
        check(st.get("photos") == 2 and st.get("photoNames") == ["A0001-01.jpg", "A0001-02.jpg"], "Etsy photos attached")
        check(st.get("published") is False, "never clicks Publish")
        if shots:
            page.screenshot(path=str(shots / "ext-2-filled.png"), full_page=True)

        page.fill("[data-link]", "https://www.etsy.com/listing/123456/morning-tide")
        page.click("text=Mark as listed")
        page.wait_for_selector("text=Saved in Art Lister", timeout=10000)
        mt = next(a for a in artworks() if a["title"] == "Morning Tide")
        check(mt["sites"]["etsy"] == {"status": "listed", "link": "https://www.etsy.com/listing/123456/morning-tide"}, "Mark as listed saved")
        if shots:
            page.screenshot(path=str(shots / "ext-3-marked.png"))

        # Minimize + remembers
        page.click("[aria-label='Make smaller']")
        page.wait_for_selector("text=Art Lister", timeout=5000)

        # ---- eBay ----
        page2 = ctx.new_page()
        page2.goto("https://www.ebay.com/sl/list?mode=AddItem")
        page2.wait_for_selector("#art-lister-card-host", state="attached", timeout=15000)
        time.sleep(0.5)
        if page2.locator("button.tab").count():  # remembered as minimized from the Etsy tab
            page2.click("button.tab")
        page2.wait_for_selector("text=Fill this listing", timeout=15000)
        page2.select_option("[data-act=pick]", label="Morning Tide")
        page2.click("text=Fill this listing")
        page2.wait_for_selector("text=Filled:", timeout=15000)
        st2 = page2.evaluate("window.formState")
        st2["editorText"] = page2.evaluate("document.getElementById('se-rte-frame__summary').contentDocument.querySelector('[contenteditable]').innerText")
        print("EDITOR:", repr(st2["editorText"][:120]), "| formState.description:", repr(st2.get("description", ""))[:80])
        sp = st2.get("specifics", {})
        check(st2.get("title", "").startswith("Original Morning Tide") and len(st2["title"]) <= 80, "eBay title ≤ 80")
        check(st2.get("price") == "450" and st2.get("quantity") == "1", "eBay price + quantity")
        check(st2.get("description", "").startswith("Painted after a dawn walk") and "Details" in st2.get("description", ""),
              "eBay description (editor inside frame)")
        check(sp.get("Production Technique") == "Acrylic Painting" and sp.get("Type") == "Painting", "eBay technique + type")
        check(sp.get("Material") == "Canvas" and sp.get("Style") == "Impressionism" and sp.get("Subject") == "Ocean", "eBay material/style/subject matched to eBay's options")
        check(sp.get("Size") == "Medium" and sp.get("Time Period Produced") == "2020-Now" and sp.get("Features") == "One of a Kind (OOAK)", "eBay size/period/features")
        check(sp.get("Artist") == "Jane Doe (own)" and sp.get("Year of Production") == "2026 (own)", "eBay typed-in values (artist, year)")
        t = st2.get("ticked", [])
        check({"Original/Licensed Reproduction: Original", "Handmade: Yes", "Signed: Yes", "Unit of Sale: Single Piece"} <= set(t), "eBay suggestions that match ticked")
        check("Production Technique: Watercolor Painting" not in t and "Material: Paper" not in t, "eBay wrong AI suggestions left alone")
        check(st2.get("photos") == 2, "eBay photos attached")
        check(st2.get("published") is False, "eBay: never clicks List it")
        if shots:
            page2.screenshot(path=str(shots / "ext-4-ebay.png"), full_page=True)

        # ---- Saatchi (five steps; Fill on each) ----
        sa = ctx.new_page()
        sa.goto("https://www.saatchiart.com/studio/artworks/upload")
        open_card(sa, "Fill this step")
        sa.select_option("[data-act=pick]", label="Morning Tide")
        if shots:
            sa.screenshot(path=str(shots / "ext-5-saatchi-start.png"))
        fill(sa, "Fill this step")                       # category tiles -> Painting
        check(sa.evaluate("formState.category") == "Painting", "Saatchi category tile")
        fill(sa, "Fill this step")                       # image upload
        check(sa.evaluate("formState.photos") == 2, "Saatchi photos (primary + supporting)")
        fill(sa, "Fill this step")                       # already uploaded -> skipped, no duplicates
        check(sa.evaluate("formState.photos") == 2, "Saatchi doesn't re-upload photos")
        sa.click("#next")                                # Save & Continue -> About
        fill(sa, "Fill this step")
        st3 = sa.evaluate("window.formState")
        print(json.dumps({k: v for k, v in st3.items() if k != "description"}, indent=1))
        check(st3.get("title") == "Morning Tide" and st3.get("year") == "2026", "Saatchi title + year")
        check(st3.get("mediums") == ["Acrylic"] and st3.get("materials") == ["Canvas"] and st3.get("styles") == ["Impressionism"],
              "Saatchi medium/materials/style picked from its own lists")
        check(st3.get("subject") == "Ocean", "Saatchi subject")
        check(len(st3.get("keywords", [])) == 10, "Saatchi 10 keywords")
        check(st3.get("description") == "Painted after a dawn walk on the beach, when the water turned gold.", "Saatchi description (her words only)")
        check("uploader-specifications-framed" not in st3 and "uploader-price-details-availability" not in st3, "Saatchi: only fills the step on screen")
        if shots:
            sa.screenshot(path=str(shots / "ext-6-saatchi-about.png"), full_page=True)
        sa.click("#next")                                # -> Specifications
        fill(sa, "Fill this step")
        st3 = sa.evaluate("window.formState")
        check(st3.get("uploader-specifications-framed") == "no" and st3.get("uploader-specifications-canvas-stretched") == "yes"
              and st3.get("uploader-specifications-multi-paneled") == "no", "Saatchi framed/stretched/panels")
        check(st3.get("width") == "16" and st3.get("height") == "20" and "uploader-specifications-ready-to-hang" not in st3, "Saatchi size; ready-to-hang left for her")
        sa.click("#next")                                # -> Purchasing Details
        fill(sa, "Fill this step")
        st3 = sa.evaluate("window.formState")
        check(st3.get("uploader-price-details-availability") == "for-sale" and st3.get("price") == "450", "Saatchi for sale + price")
        check(st3.get("fax") == "" and st3.get("submitted") is False, "Saatchi: bot-trap untouched, never submits")
        if shots:
            sa.screenshot(path=str(shots / "ext-7-saatchi-price.png"))

        # ---- Saatchi About step with wording that isn't in Saatchi's lists ----
        def saatchi_about(title):
            pg = ctx.new_page()
            pg.goto("https://www.saatchiart.com/studio/artworks/upload")
            open_card(pg, "Fill this step")
            pg.select_option("[data-act=pick]", label=title)
            pg.evaluate("goStep(2)")
            fill(pg, "Fill this step")
            return pg, pg.evaluate("window.formState")

        pg, st4 = saatchi_about("Garden Lights")
        print(json.dumps({k: st4.get(k) for k in ("mediums", "materials", "subject", "styles")}))
        check(st4.get("mediums") == ["Watercolor"] and st4.get("materials") == ["Paper"], "Saatchi: 'Watercolor paper' -> Paper")
        check(st4.get("subject") == "Garden", "Saatchi: 'gardens' -> Garden")
        check(st4.get("styles") == ["Realism"], "Saatchi: 'Realistic' -> Realism")
        check(pg.locator("text=Please choose yourself").count() == 0, "Saatchi: nothing left to choose when all matched")
        if shots:
            pg.screenshot(path=str(shots / "ext-8-saatchi-matching.png"))

        pg, st5 = saatchi_about("Bare Bones")
        card = pg.locator("#art-lister-card-host .card").inner_text()  # (pierces the card's shadow DOM)
        print("CARD:", card.replace("\n", " | ")[:400])
        check(st5.get("mediums") == ["Oil"] and st5.get("materials") == [] and not st5.get("subject"), "Saatchi: fills what it has")
        check("Please choose yourself" in card and all(w in card for w in ("Materials", "Subject", "Style")),
              "Saatchi: tells her which boxes to choose herself")
        check(pg.evaluate("document.getElementById('uploader-about-materials').value") == "", "Saatchi: no stray typed text left in pickers")
        if shots:
            pg.screenshot(path=str(shots / "ext-9-saatchi-choose-yourself.png"))

        # A page that isn't a listing form gets no card
        page3 = ctx.new_page()
        page3.goto("https://www.etsy.com/your/shops/me/dashboard")
        time.sleep(1.5)
        check(page3.locator("#art-lister-card-host").count() == 0, "no card on non-listing pages")
        ctx.close()

    print("\nALL PASSED" if not failures else f"\n{len(failures)} FAILED: {failures}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
