"""Zip the extension for the Chrome Web Store (unlisted listing).

    python scripts/package_extension.py        ->  dist/art-lister-extension-<version>.zip

Bump "version" in extension/manifest.json before each upload.
"""

import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXT = ROOT / "extension"
version = json.loads((EXT / "manifest.json").read_text())["version"]
out = ROOT / "dist" / f"art-lister-extension-{version}.zip"
out.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for p in sorted(EXT.rglob("*")):
        if p.is_file() and not p.name.startswith(".") and p.name not in ("README.md", "package.json"):
            z.write(p, p.relative_to(EXT).as_posix())
print(out)
