"""Per-machine settings.

settings.json lives OUTSIDE the repo and outside OneDrive:
  - Windows: %APPDATA%\\ArtLister\\settings.json
  - macOS/Linux: ~/.art-lister/settings.json
  - or the folder in $ART_LISTER_HOME

The art folder (art-data.json + Photos/) is chosen on first run. OneDrive is suggested
so everything is backed up automatically.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import asdict, dataclass, fields
from pathlib import Path

DEFAULT_PORT = 8765
APP_FOLDER_NAME = "ArtLister"
ART_FOLDER_NAME = "Art Lister"
DATA_FILE = "art-data.json"
PHOTOS_DIR = "Photos"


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
    cloud = Path.home() / "Library" / "CloudStorage"  # macOS OneDrive app
    if cloud.is_dir():
        for p in sorted(cloud.glob("OneDrive*")):
            if p.is_dir():
                return p
    p = Path.home() / "OneDrive"
    if p.is_dir():
        return p
    return None


def suggested_art_folder() -> Path:
    od = find_onedrive()
    return (od if od else Path.home() / "Documents") / ART_FOLDER_NAME


def pick_folder_dialog(start: str = "") -> str | None:
    """Open the computer's own 'choose a folder' window. Returns a path, or None if cancelled/unavailable.

    Runs in a separate process because Tk must own its main thread.
    """
    code = (
        "import sys, tkinter as tk\n"
        "from tkinter import filedialog\n"
        "r = tk.Tk(); r.withdraw(); r.attributes('-topmost', True)\n"
        "p = filedialog.askdirectory(title='Choose where to keep your art', initialdir=sys.argv[1] or None, mustexist=False)\n"
        "print(p or '')\n"
    )
    try:
        out = subprocess.run([sys.executable, "-c", code, start], capture_output=True, text=True, timeout=600)
    except Exception:
        return None
    path = out.stdout.strip()
    return path or None


@dataclass
class Settings:
    port: int = DEFAULT_PORT
    art_folder: str = ""  # empty until first-run setup is done
    artist_name: str = ""
    units: str = "in"
    currency: str = "USD"

    @property
    def is_set_up(self) -> bool:
        return bool(self.art_folder)

    @property
    def data_path(self) -> Path:
        return Path(self.art_folder).expanduser()

    @property
    def data_file(self) -> Path:
        return self.data_path / DATA_FILE

    @property
    def photos_path(self) -> Path:
        return self.data_path / PHOTOS_DIR


def settings_file() -> Path:
    return settings_home() / "settings.json"


def load_settings() -> Settings:
    path = settings_file()
    known = {f.name for f in fields(Settings)}
    s = Settings()
    if path.exists():
        s = Settings(**{k: v for k, v in json.loads(path.read_text(encoding="utf-8")).items() if k in known})
    env_port = os.environ.get("ART_LISTER_PORT")
    if env_port:
        s.port = int(env_port)
    return s


def save_settings(s: Settings) -> None:
    path = settings_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(asdict(s), indent=2), encoding="utf-8")
    os.replace(tmp, path)


def prepare_art_folder(folder: str | Path) -> Path:
    """Create the art folder and its Photos folder. Returns the path."""
    folder = Path(str(folder).strip().strip('"')).expanduser()
    if not folder.is_absolute():
        raise ValueError("Please choose a full folder location, like C:\\Users\\you\\OneDrive\\Art Lister.")
    (folder / PHOTOS_DIR).mkdir(parents=True, exist_ok=True)
    return folder
