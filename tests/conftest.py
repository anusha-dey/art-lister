import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from art_lister.app import create_app
from art_lister.config import Settings


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.setenv("ART_LISTER_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    # Never touch a real keychain in tests
    store = {}
    monkeypatch.setattr("art_lister.secrets.get_secret", lambda n: store.get(n))
    monkeypatch.setattr("art_lister.app.get_secret", lambda n: store.get(n))
    monkeypatch.setattr("art_lister.app.has_secret", lambda n: bool(store.get(n)))
    monkeypatch.setattr("art_lister.app.set_secret", lambda n, v: store.__setitem__(n, v) or True)
    return store


@pytest.fixture
def settings(tmp_path):
    s = Settings(data_dir=str(tmp_path / "data"), ai_provider="none")
    s.photos_path.mkdir(parents=True, exist_ok=True)
    return s


@pytest.fixture
def client(settings):
    return TestClient(create_app(settings))


def jpeg_bytes(w=1200, h=900, color=(30, 90, 160)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), color).save(buf, "JPEG")
    return buf.getvalue()
