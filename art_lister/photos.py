"""Photo handling.

For each photo she adds, the app keeps:
  Photos/<ID>/01.jpg          upload-ready copy: upright, max 3000px, camera data and GPS location removed
  Photos/<ID>/thumbs/01.jpg   small preview for the app and the browser extension

Her original files are never touched or copied. 01 is the main photo.
"""

from __future__ import annotations

import re
from pathlib import Path

from PIL import Image, ImageOps

try:  # iPhone photos (.heic)
    from pillow_heif import register_heif_opener

    register_heif_opener()
except Exception:  # pragma: no cover
    pass

ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp", ".tif", ".tiff"}
MAX_EDGE = 3000  # Etsy recommends 2000px+; well within eBay/Saatchi limits
THUMB_EDGE = 400
QUALITY = 90
ID_RE = re.compile(r"^A\d{4,}$")
NAME_RE = re.compile(r"^\d{2,}\.jpg$")


class PhotoError(ValueError):
    pass


def art_dir(photos_root: Path, art_id: str) -> Path:
    if not ID_RE.match(art_id):
        raise PhotoError("Bad artwork ID")
    return Path(photos_root) / art_id


def list_photos(photos_root: Path, art_id: str) -> list[str]:
    d = art_dir(photos_root, art_id)
    if not d.is_dir():
        return []
    return sorted(p.name for p in d.glob("*.jpg") if NAME_RE.match(p.name))


def _next_index(folder: Path) -> int:
    nums = [int(p.stem) for p in folder.glob("*.jpg") if p.stem.isdigit()]
    return max(nums) + 1 if nums else 1


def save_upload(photos_root: Path, art_id: str, filename: str, data: bytes) -> str:
    """Save one uploaded photo as an upload-ready JPEG plus thumbnail. Returns its name (e.g. '02.jpg')."""
    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_EXT:
        raise PhotoError(f"\u201c{filename}\u201d isn't a photo type I can use (JPG, PNG, HEIC, WEBP, TIFF).")
    base = art_dir(photos_root, art_id)
    (base / "thumbs").mkdir(parents=True, exist_ok=True)
    name = f"{_next_index(base):02d}.jpg"
    try:
        from io import BytesIO

        with Image.open(BytesIO(data)) as im:
            im = ImageOps.exif_transpose(im)
            if im.mode not in ("RGB", "L"):
                im = im.convert("RGB")
            big = im.copy()
            big.thumbnail((MAX_EDGE, MAX_EDGE), Image.LANCZOS)
            big.save(base / name, "JPEG", quality=QUALITY)  # no exif: strips camera data + GPS
            small = im.copy()
            small.thumbnail((THUMB_EDGE, THUMB_EDGE), Image.LANCZOS)
            small.save(base / "thumbs" / name, "JPEG", quality=82)
    except Exception as e:
        (base / name).unlink(missing_ok=True)
        raise PhotoError(f"Couldn't read \u201c{filename}\u201d as a photo.") from e
    return name


def resolve_photo(photos_root: Path, art_id: str, name: str, thumb: bool = False) -> Path:
    """Safely map a URL path to a file inside the photos folder."""
    if not NAME_RE.match(name):
        raise PhotoError("Bad photo name")
    d = art_dir(photos_root, art_id)
    p = (d / "thumbs" / name) if thumb else (d / name)
    if not p.is_file():
        if thumb and (d / name).is_file():
            return d / name  # thumbnail missing: fall back to the full photo
        raise PhotoError("Photo not found")
    return p


def _renumber(photos_root: Path, art_id: str, ordered: list[str]) -> None:
    d = art_dir(photos_root, art_id)
    for folder in (d, d / "thumbs"):
        if not folder.is_dir():
            continue
        temps = []
        for i, name in enumerate(ordered, 1):
            src = folder / name
            if src.exists():
                t = folder / f"tmp-{i:02d}.jpg"
                src.rename(t)
                temps.append((t, folder / f"{i:02d}.jpg"))
        for t, final in temps:
            t.rename(final)


def make_primary(photos_root: Path, art_id: str, name: str) -> None:
    names = list_photos(photos_root, art_id)
    resolve_photo(photos_root, art_id, name)
    _renumber(photos_root, art_id, [name] + [n for n in names if n != name])


def delete_photo(photos_root: Path, art_id: str, name: str) -> None:
    p = resolve_photo(photos_root, art_id, name)
    d = art_dir(photos_root, art_id)
    p.unlink()
    (d / "thumbs" / name).unlink(missing_ok=True)
    _renumber(photos_root, art_id, list_photos(photos_root, art_id))
