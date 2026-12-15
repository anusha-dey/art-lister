import json

from art_lister.listings import (EBAY_TITLE_MAX, ETSY_TAG_COUNT, ETSY_TITLE_MAX, chatgpt_saatchi_instructions,
                                 clean_tags, ebay_title, etsy_title, fill_suggestions, full_description,
                                 issues_for, listing_for, split_list, validate)
from art_lister.models import Artwork
from art_lister.storage import LocalStore, next_id

from .conftest import jpeg_bytes

SAMPLE = dict(title="Morning Tide", medium="Acrylic", surface="Stretched canvas", year="2026",
              width="16", height="20", units="in", price="450", kind="Original", framed="N", signed="Y",
              subject="ocean, waves, sunrise", style="Impressionist", colors="blue, gold",
              description="Painted after a dawn walk on the beach, when the water turned gold.")


def test_next_id():
    assert next_id([]) == "A0001"
    assert next_id(["A0001", "A0009", "junk"]) == "A0010"


def test_local_store_roundtrip(tmp_path):
    st = LocalStore(tmp_path)
    a = st.create(Artwork(title="One"))
    b = st.create(Artwork(title="Two"))
    assert (a.id, b.id) == ("A0001", "A0002")
    b.price = "100"
    st.update(b)
    assert st.get("A0002").price == "100"
    assert json.loads((tmp_path / "inventory.json").read_text())[1]["price"] == "100"


def test_tag_cleaning():
    tags = clean_tags(["Ocean art!!", "ocean art", "a very long tag that goes on and on", "x" * 30] + [f"t{i}" for i in range(20)])
    assert len(tags) == ETSY_TAG_COUNT
    assert all(len(t) <= 20 for t in tags)
    assert tags[0] == "Ocean art"
    assert "ocean art" not in tags[1:]


def test_one_title_builds_every_site():
    art = Artwork(**SAMPLE)
    assert art.title in etsy_title(art) and len(etsy_title(art)) <= ETSY_TITLE_MAX
    assert art.title in ebay_title(art) and len(ebay_title(art)) <= EBAY_TITLE_MAX
    art.ebay_title_custom = "My own eBay title"
    assert ebay_title(art) == "My own eBay title"
    desc = full_description(art)
    assert desc.startswith(SAMPLE["description"]) and "Size: 16 x 20 in" in desc and "signed by the artist" in desc
    sa = listing_for(art, "saatchi")
    assert sa["title"] == "Morning Tide" and sa["category"] == "Painting"
    eb = dict(listing_for(art, "ebay")["specifics"])
    assert eb["Medium"] == "Acrylic" and eb["Signed"] == "Yes"


def test_fill_suggestions_never_overwrites():
    art = Artwork(**{**SAMPLE, "tags": "my tag"})
    changed = fill_suggestions(art)
    assert art.description == SAMPLE["description"] and "description" not in changed
    tags = split_list(art.tags)
    assert tags[0] == "my tag" and len(tags) == ETSY_TAG_COUNT
    blank = Artwork(title="Blue", medium="Oil", subject="sea")
    fill_suggestions(blank, "Jane")
    assert blank.description.startswith("Blue is an original oil painting by Jane.")


def test_chatgpt_instructions():
    art = Artwork(**SAMPLE, tags="ocean art, waves")
    text = chatgpt_saatchi_instructions(art, "C:/Users/mom/OneDrive/ArtLister/data/photos/A0001/web", 2)
    assert "Do NOT click the final Submit" in text and "Title: Morning Tide" in text
    assert "Keywords: ocean art, waves" in text and SAMPLE["description"] in text
    assert "None" not in text


def test_full_flow(client, settings):
    r = client.get("/")
    assert r.status_code == 200 and "Add your first artwork" in r.text
    assert "Add new art" in client.get("/new").text

    files = [("photos", ("a.jpg", jpeg_bytes(4000, 3000), "image/jpeg")),
             ("photos", ("b.jpg", jpeg_bytes(), "image/jpeg"))]
    r = client.post("/new", data={**SAMPLE, "tags": "typed by her", "action": "suggest"}, files=files,
                    follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/art/A0001?msg=")

    web = settings.photos_path / "A0001" / "web"
    assert sorted(p.name for p in web.iterdir()) == ["01.jpg", "02.jpg"]
    from PIL import Image
    with Image.open(web / "01.jpg") as im:
        assert max(im.size) == 3000
    assert (settings.photos_path / "A0001" / "original" / "01.jpg").exists()

    st = LocalStore(settings.data_path)
    art = st.get("A0001")
    tags = split_list(art.tags)
    assert tags[0] == "typed by her" and len(tags) == ETSY_TAG_COUNT  # suggestions never overwrite
    assert art.description == SAMPLE["description"]

    page = client.get("/art/A0001").text
    assert "Upload to Etsy" in page and "Upload to eBay" in page and "Copy instructions for ChatGPT" in page
    assert "Morning Tide | Original Acrylic Painting" in page  # Etsy title preview
    assert client.get("/photos/A0001/01.jpg").status_code == 200
    assert client.get("/photos/A0001/01.jpg?download=1").headers["content-disposition"].startswith("attachment")
    assert client.get("/photos/A0001/..%2F..%2Fsecret").status_code == 404

    # Save edits
    r = client.post("/art/A0001", data={"ebay_title_custom": "Edited eBay title", "action": "save"}, follow_redirects=False)
    assert "msg=Saved" in r.headers["location"]
    assert st.get("A0001").ebay_title_custom == "Edited eBay title"
    assert "Edited eBay title" in client.get("/art/A0001").text

    # Etsy isn't connected yet: saves, then explains
    r = client.post("/art/A0001", data={"title": "Morning Tide II", "action": "upload:etsy"}, follow_redirects=False)
    assert "error=" in r.headers["location"] and "connected" in r.headers["location"]
    assert st.get("A0001").title == "Morning Tide II"

    # Saatchi: done in ChatGPT in Chrome, then recorded
    r = client.post("/art/A0001/platform/saatchi", data={"status": "listed", "link": "https://www.saatchiart.com/art/x"},
                    follow_redirects=False)
    art = st.get("A0001")
    assert art.saatchi_status == "listed" and art.saatchi_link.endswith("/x") and art.saatchi_uploaded_at
    assert art.status == "listed"
    assert client.post("/art/A0001/platform/saatchi", data={"status": "listed", "link": "javascript:alert(1)"},
                       follow_redirects=False).headers["location"].count("error=") == 1

    # Photos
    client.post("/art/A0001/photos/02.jpg/primary")
    client.post("/art/A0001/photos/01.jpg/delete")
    assert len(st.get("A0001").photos) == 1


def test_upload_blocked_until_required_fields(client, settings):
    client.post("/new", data={"title": "Bare"})
    r = client.post("/art/A0001", data={"action": "upload:etsy"}, follow_redirects=False)
    assert "needs a few things first" in r.headers["location"].replace("%20", " ")
    art = LocalStore(settings.data_path).get("A0001")
    assert any(i.level == "error" for i in issues_for(art, "etsy"))


def test_new_requires_title(client):
    r = client.post("/new", data={"title": ""})
    assert "Please give the artwork a title" in r.text


def test_bad_upload_type(client):
    r = client.post("/new", data={"title": "X"}, files=[("photos", ("notes.txt", b"hello", "text/plain"))], follow_redirects=False)
    assert "error=" in r.headers["location"]


def test_blocks_other_hosts_and_origins(client):
    assert client.get("/", headers={"host": "evil.example"}).status_code == 403
    r = client.post("/new", data={"title": "X"}, headers={"origin": "https://evil.example"})
    assert r.status_code == 403


def test_settings_save(client, settings):
    r = client.post("/settings", data={"name": "Jane", "storage_backend": "local", "units": "cm",
                                        "data_dir": settings.data_dir}, follow_redirects=False)
    assert r.status_code == 303
    assert settings.artist.name == "Jane" and settings.units == "cm"
    assert "Not connected" in client.get("/settings").text
