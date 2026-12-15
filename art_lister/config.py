"""Per-machine settings.

Everything machine-specific lives in settings.json OUTSIDE the repo:
  - Windows: %APPDATA%\\ArtLister\\settings.json
  - macOS/Linux: ~/.art-lister/settings.json
  - or the folder in $ART_LISTER_HOME

The data folder (photos + local inventory) defaults to OneDrive when it is found,
so it is backed up automatically. Settings and secrets are never put in OneDrive.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

DEFAULT_PORT = 8765
APP_FOLDER_NAME = "ArtLister"


def settings_home() -> Path:
    env = os.environ.get("ART_LISTER_HOME")
    if env:
        return Path(env).expanduser()
    if sys.platform == "win32" and os.environ.get("APPDATA"):
        return Path(os.environ["APPDATA"]) / APP_FOLDER_NAME
    return Path.home() / ".art-lister"


def find_onedrive() -> Path | None:
    """Return the user's OneDrive folder if one exists on this machine."""
    for var in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        val = os.environ.get(var)
        if val and Path(val).is_dir():
            return Path(val)
    # macOS OneDrive app
    cloud = Path.home() / "Library" / "CloudStorage"
    if cloud.is_dir():
        for p in sorted(cloud.glob("OneDrive*")):
            if p.is_dir():
                return p
    # Older / manual installs
    p = Path.home() / "OneDrive"
    if p.is_dir():
        return p
    return None


def default_data_dir() -> Path:
    od = find_onedrive()
    base = od if od else Path.home()
    return base / APP_FOLDER_NAME / "data"


@dataclass
class ArtistProfile:
    name: str = ""
    bio: str = ""
    voice_notes: str = ""  # e.g. "warm, simple words, no hype"
    example_listings: str = ""  # pasted past listings she likes
    default_shipping_note: str = ""


@dataclass
class Settings:
    port: int = DEFAULT_PORT
    data_dir: str = ""
    # "local" = JSON file in the data folder; "sheets" = Google Sheet
    storage_backend: str = "local"
    sheet_id: str = ""
    sheet_worksheet: str = "Inventory"
    service_account_file: str = ""
    # "auto" uses the AI if a key is set, otherwise built-in templates
    ai_provider: str = "auto"
    ai_model: str = "claude-sonnet-5-5"
    send_photo_to_ai: bool = True
    units: str = "in"
    currency: str = "USD"
    artist: ArtistProfile = field(default_factory=ArtistProfile)

    @property
    def data_path(self) -> Path:
        return Path(self.data_dir).expanduser()

    @property
    def photos_path(self) -> Path:
        return self.data_path / "photos"


def settings_file() -> Path:
    return settings_home() / "settings.json"


def _from_dict(d: dict) -> Settings:
    known = {f.name for f in fields(Settings)}
    artist_known = {f.name for f in fields(ArtistProfile)}
    artist = ArtistProfile(**{k: v for k, v in (d.get("artist") or {}).items() if k in artist_known})
    kwargs = {k: v for k, v in d.items() if k in known and k != "artist"}
    return Settings(artist=artist, **kwargs)


def load_settings() -> Settings:
    path = settings_file()
    if path.exists():
        s = _from_dict(json.loads(path.read_text(encoding="utf-8")))
    else:
        s = Settings()
    if not s.data_dir:
        s.data_dir = str(default_data_dir())
    env_port = os.environ.get("ART_LISTER_PORT")
    if env_port:
        s.port = int(env_port)
    if not path.exists():
        save_settings(s)
    s.photos_path.mkdir(parents=True, exist_ok=True)
    return s


def save_settings(s: Settings) -> None:
    path = settings_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(asdict(s), indent=2), encoding="utf-8")
    os.replace(tmp, path)
