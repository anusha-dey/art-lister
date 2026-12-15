import json

from art_lister.listings import (EBAY_TITLE_MAX, ETSY_TAG_COUNT, ETSY_TITLE_MAX, clean_etsy_tags,
                                 normalize_ai_output, split_list, template_drafts, validate)
from art_lister.models import Artwork
from art_lister.storage import LocalStore, next_id

from .conftest import jpeg_bytes

SAMPLE = dict(title="Morning Tide", medium="Acrylic", surface="Stretched canvas", year="2026",
              width="16", height="20", units="in", price="450", kind="Original", framed="N", signed="Y",
              subject="ocean, waves, sunrise", style="Impressionist", colors="blue, gold",
              story="Painted after a dawn walk on the beach, when the water turned gold.")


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
    tags = clean_etsy_tags(["Ocean art!!", "ocean art", "a very long tag that goes on and on", "x" * 30] + [f"t{i}" for i in range(20)])
    assert len(tags) == ETSY_TAG_COUNT
    assert all(len(t) <= 20 for t in tags)
    assert tags[0] == "Ocean art"
    assert "ocean art" not in tags[1:]


def test_template_drafts_respect_limits():
    art = Artwork(**SAMPLE)
    d = template_drafts(art, "Jane Doe")
    assert len(d["etsy_title"]) <= ETSY_TITLE_MAX
    assert len(d["ebay_title"]) <= EBAY_TITLE_MAX
    assert len(split_list(d["etsy_tags"])) == ETSY_TAG_COUNT
    assert "Morning Tide" in d["etsy_description"]
    assert "Medium: Acrylic" in d["ebay_specifics"]
    for k, v in d.items():
        setattr(art, k, v)
    art.photo_files = "/x/01.jpg"
    assert not [i for i in validate(art) if i.level == "error"]


def test_normalize_ai_output_enforces_limits():
    art = Artwork(**SAMPLE)
    raw = {"etsy_title": "T " * 200, "etsy_tags": ["ocean"] * 3 + ["way too long tag for etsy rules"],
           "ebay_title": "E " * 100, "ebay_specifics": {"Medium": "Acrylic", "Style": ""},
           "saatchi_keywords": [f"k{i}" for i in range(20)]}
    out = normalize_ai_output(raw, art)
    assert len(out["etsy_title"]) <= ETSY_TITLE_MAX
    assert len(out["ebay_title"]) <= EBAY_TITLE_MAX
    assert len(split_list(out["etsy_tags"])) == ETSY_TAG_COUNT
    assert out["ebay_specifics"] == "Medium: Acrylic"
    assert len(split_list(out["saatchi_keywords"])) == 10
    assert out["etsy_description"]  # filled from template


def test_full_flow(client, settings):
    r = client.get("/")
    assert r.status_code == 200 and "Add your first artwork" in r.text

    files = [("photos", ("a.jpg", jpeg_bytes(4000, 3000), "image/jpeg")),
             ("photos", ("b.jpg", jpeg_bytes(), "image/jpeg"))]
    r = client.post("/new", data=SAMPLE, files=files, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/art/A0001")

    web = settings.photos_path / "A0001" / "web"
    assert sorted(p.name for p in web.iterdir()) == ["01.jpg", "02.jpg"]
    from PIL import Image
    with Image.open(web / "01.jpg") as im:
        assert max(im.size) == 3000
    assert (settings.photos_path / "A0001" / "original" / "01.jpg").exists()

    assert client.get("/art/A0001").status_code == 200
    assert client.get("/photos/A0001/01.jpg").status_code == 200
    assert client.get("/photos/A0001/..%2F..%2Fsecret").status_code == 404

    r = client.post("/art/A0001/write", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/art/A0001?msg=")
    assert r.headers["location"].endswith("#drafts")
    page = client.get("/art/A0001").text
    assert "Everything looks good" in page

    r = client.post("/art/A0001/drafts", data={"etsy_title": "New title", "mark_ready": "1"}, follow_redirects=False)
    assert r.status_code == 303
    st = LocalStore(settings.data_path)
    art = st.get("A0001")
    assert art.etsy_title == "New title" and art.status == "ready"
    assert len(art.photos) == 2

    client.post("/art/A0001/photos/02.jpg/primary")
    client.post("/art/A0001/photos/01.jpg/delete")
    assert len(st.get("A0001").photos) == 1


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


def test_settings_save(client, settings, isolate):
    r = client.post("/settings", data={"name": "Jane", "anthropic_api_key": "sk-test", "storage_backend": "local",
                                        "units": "cm", "ai_provider": "auto", "ai_model": "m",
                                        "data_dir": settings.data_dir}, follow_redirects=False)
    assert r.status_code == 303
    assert isolate["anthropic_api_key"] == "sk-test"
    assert settings.artist.name == "Jane" and settings.units == "cm"
