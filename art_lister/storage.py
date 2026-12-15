"""Inventory storage.

Two interchangeable backends:
  - LocalStore: inventory.json in the data folder (works with no setup; synced by OneDrive).
  - SheetsStore: a Google Sheet, one row per artwork, via a service account.
"""

from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

from .models import FIELD_NAMES, HEADER_TO_FIELD, HEADERS, Artwork


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def next_id(existing: list[str]) -> str:
    nums = [int(i[1:]) for i in existing if len(i) > 1 and i[0] == "A" and i[1:].isdigit()]
    return f"A{(max(nums) + 1 if nums else 1):04d}"


class Store(Protocol):
    def list(self) -> list[Artwork]: ...
    def get(self, art_id: str) -> Artwork | None: ...
    def create(self, art: Artwork) -> Artwork: ...
    def update(self, art: Artwork) -> Artwork: ...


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


class LocalStore:
    def __init__(self, data_dir: Path):
        self.path = Path(data_dir) / "inventory.json"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def _read(self) -> list[dict]:
        if not self.path.exists():
            return []
        return json.loads(self.path.read_text(encoding="utf-8"))

    def _write(self, rows: list[dict]) -> None:
        if self.path.exists():
            bak = self.path.with_suffix(".json.bak")
            bak.write_bytes(self.path.read_bytes())
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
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


class SheetsStore:
    """Google Sheet backend. Share the sheet with the service account's email (Editor)."""

    def __init__(self, sheet_id: str, service_account_file: str, worksheet: str = "Inventory"):
        import gspread

        gc = gspread.service_account(filename=service_account_file)
        sh = gc.open_by_key(sheet_id)
        try:
            self.ws = sh.worksheet(worksheet)
        except gspread.WorksheetNotFound:
            self.ws = sh.add_worksheet(worksheet, rows=200, cols=len(HEADERS))
        self._lock = threading.Lock()
        self._ensure_headers()

    def _ensure_headers(self) -> None:
        current = self.ws.row_values(1)
        wanted = list(HEADERS.values())
        if not current:
            self.ws.update([wanted], "A1")
            return
        missing = [h for h in wanted if h not in current]
        if missing:
            self.ws.update([current + missing], "A1")

    def _headers(self) -> list[str]:
        return self.ws.row_values(1)

    def _rows(self) -> tuple[list[str], list[list[str]]]:
        values = self.ws.get_all_values()
        if not values:
            return [], []
        return values[0], values[1:]

    @staticmethod
    def _to_art(headers: list[str], row: list[str]) -> Artwork:
        d = {}
        for h, v in zip(headers, row):
            f = HEADER_TO_FIELD.get(h)
            if f:
                d[f] = v
        return Artwork.from_dict(d)

    @staticmethod
    def _to_row(headers: list[str], art: Artwork) -> list[str]:
        d = art.to_dict()
        return [d.get(HEADER_TO_FIELD.get(h, ""), "") if HEADER_TO_FIELD.get(h) else "" for h in headers]

    def list(self) -> list[Artwork]:
        headers, rows = self._rows()
        return [self._to_art(headers, r) for r in rows if any(r)]

    def get(self, art_id: str) -> Artwork | None:
        return next((a for a in self.list() if a.id == art_id), None)

    def create(self, art: Artwork) -> Artwork:
        with self._lock:
            headers, rows = self._rows()
            id_col = headers.index(HEADERS["id"])
            art.id = next_id([r[id_col] for r in rows if len(r) > id_col])
            art.created_at = art.updated_at = now_iso()
            self.ws.append_row(self._to_row(headers, art), value_input_option="RAW")
            return art

    def update(self, art: Artwork) -> Artwork:
        import gspread.utils as gu

        with self._lock:
            headers, rows = self._rows()
            id_col = headers.index(HEADERS["id"])
            for i, r in enumerate(rows):
                if len(r) > id_col and r[id_col] == art.id:
                    art.updated_at = now_iso()
                    row_num = i + 2
                    end = gu.rowcol_to_a1(row_num, len(headers))
                    self.ws.update([self._to_row(headers, art)], f"A{row_num}:{end}", value_input_option="RAW")
                    return art
            raise KeyError(art.id)


def make_store(settings) -> Store:
    if settings.storage_backend == "sheets":
        if not (settings.sheet_id and settings.service_account_file):
            raise ValueError("Google Sheets is selected but the sheet ID or service account file is missing.")
        return SheetsStore(settings.sheet_id, settings.service_account_file, settings.sheet_worksheet)
    return LocalStore(settings.data_path)


assert set(FIELD_NAMES) == set(HEADERS)
