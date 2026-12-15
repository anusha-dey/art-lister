"""Photo handling.

Uploads are saved inside the app's data folder:
  photos/<ID>/original/01.jpg   untouched copy of what she uploaded
  photos/<ID>/web/01.jpg        upright, resized, metadata (incl. GPS location) removed

The web copies are what get sent to the marketplaces.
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
WEB_MAX_EDGE = 3000  # Etsy recommends 2000px+; eBay accepts up to large sizes
WEB_QUALITY = 90
ID_RE = re.compile(r"^A\d{4,}$")
NAME_RE = re.compile(r"^\d{2,}\.(jpg|jpeg|png|heic|heif|webp|tif|tiff)$", re.I)


class PhotoError(ValueError):
    pass


def art_dir(photos_root: Path, art_id: str) -> Path:
    if not ID_RE.match(art_id):
        raise PhotoError("Bad artwork ID")
    return Path(photos_root) / art_id


def _next_index(folder: Path) -> int:
    nums = [int(p.stem) for p in folder.glob("*") if p.stem.isdigit()]
    return max(nums) + 1 if nums else 1


def save_upload(photos_root: Path, art_id: str, filename: str, data: bytes) -> Path:
    """Save one uploaded photo. Returns the path of the web-size copy."""
    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_EXT:
        raise PhotoError(f"'{filename}' isn't a photo type I can use (JPG, PNG, HEIC, WEBP, TIFF).")
    base = art_dir(photos_root, art_id)
    orig_dir, web_dir = base / "original", base / "web"
    orig_dir.mkdir(parents=True, exist_ok=True)
    web_dir.mkdir(parents=True, exist_ok=True)

    idx = max(_next_index(orig_dir), _next_index(web_dir))
    orig_path = orig_dir / f"{idx:02d}{ext}"
    orig_path.write_bytes(data)

    try:
        with Image.open(orig_path) as im:
            im = ImageOps.exif_transpose(im)
            if im.mode not in ("RGB", "L"):
                im = im.convert("RGB")
            im.thumbnail((WEB_MAX_EDGE, WEB_MAX_EDGE), Image.LANCZOS)
            web_path = web_dir / f"{idx:02d}.jpg"
            # Saved without exif: strips camera data and GPS location.
            im.save(web_path, "JPEG", quality=WEB_QUALITY)
    except Exception as e:
        orig_path.unlink(missing_ok=True)
        raise PhotoError(f"Couldn't read '{filename}' as a photo.") from e
    return web_path


def list_web_photos(photos_root: Path, art_id: str) -> list[Path]:
    d = art_dir(photos_root, art_id) / "web"
    if not d.is_dir():
        return []
    return sorted(p for p in d.glob("*.jpg") if p.stem.isdigit())


def resolve_web_photo(photos_root: Path, art_id: str, name: str) -> Path:
    """Safely map a URL path to a file inside the data folder."""
    if not NAME_RE.match(name):
        raise PhotoError("Bad photo name")
    p = art_dir(photos_root, art_id) / "web" / name
    if not p.is_file():
        raise PhotoError("Photo not found")
    return p


def make_primary(photos_root: Path, art_id: str, name: str) -> None:
    """Move a photo to the front by renumbering the web copies."""
    photos = list_web_photos(photos_root, art_id)
    target = resolve_web_photo(photos_root, art_id, name)
    ordered = [target] + [p for p in photos if p != target]
    tmp_names = []
    for i, p in enumerate(ordered, 1):
        t = p.with_name(f"tmp-{i:02d}.jpg")
        p.rename(t)
        tmp_names.append(t)
    for i, t in enumerate(tmp_names, 1):
        t.rename(t.with_name(f"{i:02d}.jpg"))


def delete_photo(photos_root: Path, art_id: str, name: str) -> None:
    p = resolve_web_photo(photos_root, art_id, name)
    p.unlink()
    remaining = list_web_photos(photos_root, art_id)
    for i, q in enumerate(remaining, 1):
        if q.name != f"{i:02d}.jpg":
            q.rename(q.with_name(f"{i:02d}.jpg"))
