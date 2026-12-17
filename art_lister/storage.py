"""Inventory storage: one JSON file (art-data.json) in her art folder.

Plain JSON with atomic writes is safe inside OneDrive (unlike a database file),
and a .bak copy of the previous version is kept next to it.
"""

from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from .models import Artwork

FILE_VERSION = 1


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def next_id(existing: list[str]) -> str:
    nums = [int(i[1:]) for i in existing if len(i) > 1 and i[0] == "A" and i[1:].isdigit()]
    return f"A{(max(nums) + 1 if nums else 1):04d}"


def _replace_with_retry(tmp: Path, dest: Path, attempts: int = 10) -> None:
    # OneDrive (and antivirus) can hold a file open for a moment on Windows.
    for i in range(attempts):
        try:
            os.replace(tmp, dest)
            return
        except PermissionError:
            if i == attempts - 1:
                raise
            time.sleep(0.2 * (i + 1))


class Store:
    def __init__(self, data_file: Path):
        self.path = Path(data_file)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def _read(self) -> list[dict]:
        if not self.path.exists():
            return []
        data = json.loads(self.path.read_text(encoding="utf-8"))
        return data.get("artworks", []) if isinstance(data, dict) else data

    def _write(self, rows: list[dict]) -> None:
        if self.path.exists():
            self.path.with_suffix(".json.bak").write_bytes(self.path.read_bytes())
        tmp = self.path.with_suffix(".json.tmp")
        payload = {"version": FILE_VERSION, "artworks": rows}
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        _replace_with_retry(tmp, self.path)

    def list(self) -> list[Artwork]:
        with self._lock:
            return [Artwork.from_dict(r) for r in self._read()]

    def get(self, art_id: str) -> Artwork | None:
        return next((a for a in self.list() if a.id == art_id), None)

    def create(self, art: Artwork) -> Artwork:
        with self._lock:
            rows = self._read()
            art.id = next_id([r.get("id", "") for r in rows])
            art.created_at = art.updated_at = now_iso()
            rows.append(art.to_dict())
            self._write(rows)
            return art

    def update(self, art: Artwork) -> Artwork:
        with self._lock:
            rows = self._read()
            for i, r in enumerate(rows):
                if r.get("id") == art.id:
                    art.updated_at = now_iso()
                    rows[i] = art.to_dict()
                    self._write(rows)
                    return art
            raise KeyError(art.id)
