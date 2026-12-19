import json

from fastapi.testclient import TestClient
from PIL import Image

from art_lister.app import create_app
from art_lister.config import Settings
from art_lister.listings import (EBAY_TITLE_MAX, ETSY_TAG_COUNT, ETSY_TITLE_MAX, clean_tags, ebay_title, etsy_title,
                                 fill_suggestions, full_description, issues_for, listing_for, split_list)
from art_lister.models import Artwork
from art_lister.storage import Store, next_id

from .conftest import jpeg_bytes

SAMPLE = dict(title="Morning Tide", medium="Acrylic", surface="Stretched canvas", year="2026",
              width="16", height="20", units="in", price="450", kind="Original", framed="N", signed="Y",
              subject="ocean, waves, sunrise", style="Impressionist", colors="blue, gold",
              description="Painted after a dawn walk on the beach, when the water turned gold.")
EXT = {"origin": "chrome-extension://abcdefghijklmnopabcdefghijklmnop"}


# ---------- storage + listing logic ----------

def test_next_id():
    assert next_id([]) == "A0001"
    assert next_id(["A0001", "A0009", "junk"]) == "A0010"


def test_store_roundtrip(tmp_path):
    st = Store(tmp_path / "art-data.json")
    a = st.create(Artwork(title="One"))
    b = st.create(Artwork(title="Two"))
    assert (a.id, b.id) == ("A0001", "A0002")
    b.price = "100"
    st.update(b)
    assert st.get("A0002").price == "100"
    data = json.loads((tmp_path / "art-data.json").read_text())
    assert data["version"] == 1 and data["artworks"][1]["price"] == "100"


def test_tag_cleaning():
    tags = clean_tags(["Ocean art!!", "ocean art", "a very long tag that goes on and on", "x" * 30] + [f"t{i}" for i in range(20)])
    assert len(tags) == ETSY_TAG_COUNT
    assert all(len(t) <= 20 for t in tags)
    assert tags[0] == "Ocean art" and "ocean art" not in tags[1:]


def test_one_title_builds_every_site():
    art = Artwork(**SAMPLE)
    assert art.title in etsy_title(art) and len(etsy_title(art)) <= ETSY_TITLE_MAX
    assert art.title in ebay_title(art) and len(ebay_title(art)) <= EBAY_TITLE_MAX
    art.ebay_title_custom = "My own eBay title"
    assert ebay_title(art) == "My own eBay title"
    desc = full_description(art)
    assert desc.startswith(SAMPLE["description"]) and "Size: 16 x 20 in" in desc and "signed by the artist" in desc
    sa = listing_for(art, "saatchi")
    assert sa["title"] == "Morning Tide" and sa["category"] == "Painting" and sa["description"] == SAMPLE["description"]
    eb = listing_for(art, "ebay", "Jane")
    assert eb["specifics"]["Medium"] == "Acrylic" and eb["specifics"]["Signed"] == "Yes" and eb["specifics"]["Artist"] == "Jane"
    et = listing_for(art, "etsy")
    assert et["width"] == "16" and et["signed"] is True and et["original"] is True and et["quantity"] == 1


def test_fill_suggestions_never_overwrites():
    art = Artwork(**{**SAMPLE, "tags": "my tag"})
    changed = fill_suggestions(art)
    assert art.description == SAMPLE["description"] and "description" not in changed
    tags = split_list(art.tags)
    assert tags[0] == "my tag" and len(tags) == ETSY_TAG_COUNT
    blank = Artwork(title="Blue", medium="Oil", subject="sea")
    fill_suggestions(blank, "Jane")
    assert blank.description.startswith("Blue is an original oil painting by Jane.")


# ---------- first-run setup ----------

def test_first_run_setup(tmp_path):
    picked = str(tmp_path / "OneDrive" / "Art Lister")
    s = Settings()
    c = TestClient(create_app(s, folder_picker=lambda start: picked))
    r = c.get("/", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/setup"
    assert "Welcome to Art Lister" in c.get("/setup").text
    assert c.get("/api/artworks").status_code == 503

    r = c.post("/setup/browse", data={"folder": ""}, follow_redirects=False)
    from urllib.parse import unquote
    assert unquote(r.headers["location"]) == f"/setup?folder={picked}"
    r = c.post("/setup", data={"folder": picked, "artist_name": "Jane"}, follow_redirects=False)
    assert r.headers["location"].startswith("/?msg=All%20set")
    assert s.art_folder == picked and s.artist_name == "Jane"
    assert (tmp_path / "OneDrive" / "Art Lister" / "Photos").is_dir()
    assert json.loads((tmp_path / "home" / "settings.json").read_text())["art_folder"] == picked
    assert c.get("/").status_code == 200


def test_setup_rejects_relative_and_finds_existing(tmp_path):
    s = Settings()
    c = TestClient(create_app(s))
    r = c.post("/setup", data={"folder": "just-a-name"}, follow_redirects=False)
    assert "error=" in r.headers["location"]
    existing = tmp_path / "old"
    Store(existing / "art-data.json").create(Artwork(title="Old one"))
    from urllib.parse import quote
    assert "already has Art Lister art" in c.get(f"/setup?folder={quote(str(existing))}").text
    r = c.post("/setup", data={"folder": str(existing)}, follow_redirects=False)
    assert "Welcome%20back" in r.headers["location"]
    assert "Old one" in c.get("/").text


# ---------- pages ----------

def test_full_flow(client, settings):
    assert "Add new art" in client.get("/new").text
    files = [("photos", ("a.jpg", jpeg_bytes(4000, 3000), "image/jpeg")),
             ("photos", ("b.jpg", jpeg_bytes(), "image/jpeg"))]
    r = client.post("/new", data={**SAMPLE, "tags": "typed by her", "action": "suggest"}, files=files,
                    follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/art/A0001?msg=")

    folder = settings.photos_path / "A0001"
    assert sorted(p.name for p in folder.glob("*.jpg")) == ["01.jpg", "02.jpg"]
    with Image.open(folder / "01.jpg") as im:
        assert max(im.size) == 3000 and not im.getexif()
    with Image.open(folder / "thumbs" / "01.jpg") as im:
        assert max(im.size) == 400
    assert not (folder / "original").exists()

    st = Store(settings.data_file)
    art = st.get("A0001")
    assert art.photo_names == "01.jpg|02.jpg"
    tags = split_list(art.tags)
    assert tags[0] == "typed by her" and len(tags) == ETSY_TAG_COUNT

    page = client.get("/art/A0001").text
    assert "Where it's listed" in page and "Upload to Etsy" not in page and "ChatGPT" not in page
    assert "Morning Tide | Original Acrylic Painting" in page
    assert client.get("/photos/A0001/01.jpg").status_code == 200
    assert client.get("/photos/A0001/thumbs/02.jpg").status_code == 200
    assert client.get("/photos/A0001/..%2F..%2Fart-data.json").status_code == 404

    r = client.post("/art/A0001", data={"ebay_title_custom": "Edited eBay title", "action": "save"}, follow_redirects=False)
    assert "msg=Saved" in r.headers["location"] and st.get("A0001").ebay_title_custom == "Edited eBay title"

    client.post("/art/A0001/platform/saatchi", data={"status": "listed", "link": "https://www.saatchiart.com/art/x"})
    art = st.get("A0001")
    assert art.saatchi_status == "listed" and art.saatchi_uploaded_at and art.status == "listed"
    r = client.post("/art/A0001/platform/saatchi", data={"status": "listed", "link": "javascript:alert(1)"}, follow_redirects=False)
    assert "error=" in r.headers["location"]

    client.post("/art/A0001/photos/02.jpg/primary")
    client.post("/art/A0001/photos/01.jpg/delete")
    assert st.get("A0001").photos == ["01.jpg"] and (folder / "thumbs" / "01.jpg").exists()
    assert not (folder / "02.jpg").exists()


def test_new_requires_title(client):
    assert "Please give the artwork a title" in client.post("/new", data={"title": ""}).text


def test_bad_upload_type(client):
    r = client.post("/new", data={"title": "X"}, files=[("photos", ("notes.txt", b"hello", "text/plain"))], follow_redirects=False)
    assert "error=" in r.headers["location"]


def test_blocks_other_hosts_and_origins(client):
    assert client.get("/", headers={"host": "evil.example"}).status_code == 403
    assert client.post("/new", data={"title": "X"}, headers={"origin": "https://evil.example"}).status_code == 403


def test_settings_and_move_folder(client, settings, tmp_path):
    client.post("/new", data=SAMPLE, files=[("photos", ("a.jpg", jpeg_bytes(), "image/jpeg"))])
    r = client.post("/settings", data={"artist_name": "Jane", "units": "cm"}, follow_redirects=False)
    assert r.status_code == 303 and settings.artist_name == "Jane" and settings.units == "cm"
    old = settings.data_path
    new = tmp_path / "Moved Art"
    r = client.post("/settings/move", data={"folder": str(new)}, follow_redirects=False)
    assert "msg=Moved" in r.headers["location"]
    assert settings.art_folder == str(new) and (new / "Photos" / "A0001" / "01.jpg").exists()
    assert (old / "art-data.json").exists()  # old folder left for her to delete
    assert "Morning Tide" in client.get("/").text
    r = client.post("/settings/move", data={"folder": str(new)}, follow_redirects=False)
    assert "error=" in r.headers["location"]


# ---------- data feed for the extension ----------

def test_api_for_extension(client, settings):
    client.post("/new", data={**SAMPLE, "action": "suggest"}, files=[("photos", ("a.jpg", jpeg_bytes(), "image/jpeg"))])
    client.post("/new", data={"title": "Unfinished"})

    r = client.get("/api/artworks", headers=EXT)
    assert r.status_code == 200 and r.headers["access-control-allow-origin"] == EXT["origin"]
    arts = r.json()["artworks"]
    assert {a["title"] for a in arts} == {"Morning Tide", "Unfinished"}
    mt = next(a for a in arts if a["id"] == "A0001")
    assert mt["thumb"] == "/photos/A0001/thumbs/01.jpg" and mt["sites"]["etsy"]["status"] == ""

    d = client.get("/api/artworks/A0001/listing/etsy", headers=EXT).json()
    assert d["title"].startswith("Morning Tide |") and len(d["tags"]) == ETSY_TAG_COUNT
    assert d["photos"] == [{"name": "01.jpg", "url": "/photos/A0001/01.jpg"}] and d["missing"] == []
    assert "Add a price." in client.get("/api/artworks/A0002/listing/ebay", headers=EXT).json()["missing"]
    assert client.get("/api/artworks/A0001/listing/amazon", headers=EXT).status_code == 404

    r = client.post("/api/artworks/A0001/sites/etsy", headers=EXT,
                    json={"status": "listed", "link": "https://www.etsy.com/listing/123"})
    assert r.json()["sites"]["etsy"] == {"status": "listed", "link": "https://www.etsy.com/listing/123"}
    assert Store(settings.data_file).get("A0001").status == "listed"
    assert client.post("/api/artworks/A0001/sites/etsy", headers=EXT, json={"status": "bogus"}).status_code == 400

    # Preflight from the extension; websites can't use the feed
    assert client.options("/api/artworks", headers=EXT).status_code == 204
    assert client.get("/api/artworks", headers={"origin": "https://www.etsy.com"}).status_code == 403
    assert client.post("/api/artworks/A0001/sites/etsy", headers={"origin": "https://evil.example"},
                       json={"status": ""}).status_code == 403
    assert client.get("/api/status").json()["set_up"] is True
