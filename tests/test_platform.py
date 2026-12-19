"""Checks for the parts that differ between Windows, Mac and Linux."""

import os
import sys
from pathlib import Path

import pytest

from art_lister import config, storage


def test_settings_home_uses_appdata_on_windows(monkeypatch, tmp_path):
    monkeypatch.delenv("ART_LISTER_HOME", raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    assert config.settings_home() == tmp_path / "Roaming" / "ArtLister"


def test_onedrive_found_from_windows_env(monkeypatch, tmp_path):
    od = tmp_path / "OneDrive - Personal"
    od.mkdir()
    monkeypatch.setenv("OneDrive", str(od))
    assert config.find_onedrive() == od
    assert config.suggested_art_folder() == od / "Art Lister"


def test_no_onedrive_falls_back_to_documents(monkeypatch, tmp_path):
    for v in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert config.suggested_art_folder() == tmp_path / "Documents" / "Art Lister"


def test_prepare_art_folder_accepts_pasted_quoted_path(tmp_path):
    # Windows "Copy as path" wraps the path in quotes
    p = config.prepare_art_folder(f'"{tmp_path / "Art Lister"}"')
    assert (p / "Photos").is_dir()


def test_save_retries_when_onedrive_holds_the_file(monkeypatch, tmp_path):
    st = storage.Store(tmp_path / "art-data.json")
    real = os.replace
    calls = {"n": 0}

    def flaky(a, b):
        calls["n"] += 1
        if calls["n"] < 3:
            raise PermissionError("file in use")
        return real(a, b)

    monkeypatch.setattr(storage.os, "replace", flaky)
    monkeypatch.setattr(storage.time, "sleep", lambda s: None)
    st.create(storage.Artwork(title="Synced"))
    assert calls["n"] == 3 and st.get("A0001").title == "Synced"


@pytest.mark.skipif(sys.platform.startswith("linux"), reason="folder picker is for her Windows/Mac computer")
def test_folder_picker_toolkit_available():
    import tkinter  # noqa: F401  (needed by "Choose a different folder")


def test_iphone_photos_supported():
    from PIL import Image

    import art_lister.photos  # noqa: F401  (registers HEIC support)
    assert ".heic" in Image.registered_extensions()
