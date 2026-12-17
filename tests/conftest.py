import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from art_lister.app import create_app
from art_lister.config import Settings


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.setenv("ART_LISTER_HOME", str(tmp_path / "home"))


@pytest.fixture
def settings(tmp_path):
    s = Settings(art_folder=str(tmp_path / "art"), artist_name="Jane Doe")
    s.photos_path.mkdir(parents=True, exist_ok=True)
    return s


@pytest.fixture
def client(settings):
    return TestClient(create_app(settings))


def jpeg_bytes(w=1200, h=900, color=(30, 90, 160)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), color).save(buf, "JPEG")
    return buf.getvalue()
