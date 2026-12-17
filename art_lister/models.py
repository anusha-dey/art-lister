"""The artwork record, its field labels, and the sites it's listed on."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields


@dataclass
class Artwork:
    id: str = ""
    # ---- Shared details ----
    title: str = ""
    year: str = ""
    medium: str = ""  # e.g. "Acrylic"
    surface: str = ""  # e.g. "Stretched canvas"
    width: str = ""
    height: str = ""
    depth: str = ""
    units: str = "in"
    framed: str = "N"  # Y / N
    signed: str = ""  # Y / N / "" (unknown)
    kind: str = "Original"  # Original / Print
    price: str = ""
    subject: str = ""  # e.g. "Ocean, waves"
    style: str = ""  # e.g. "Abstract", "Impressionist"
    colors: str = ""  # main colors
    description: str = ""  # her words about the piece; used on every site
    tags: str = ""  # comma-separated, up to 13 (Etsy tags; first 10 are Saatchi keywords)
    status: str = "draft"  # overall, worked out from the sites: draft / listed / sold
    photo_names: str = ""  # "|"-separated file names in Photos/<ID>/, in order (01.jpg = main)
    # ---- Etsy ----
    etsy_title_custom: str = ""  # blank = build the Etsy title automatically
    etsy_status: str = ""  # "" not uploaded / draft / listed / ended / sold
    etsy_uploaded_at: str = ""
    etsy_link: str = ""
    # ---- eBay ----
    ebay_title_custom: str = ""  # blank = build the eBay title automatically
    ebay_status: str = ""
    ebay_uploaded_at: str = ""
    ebay_link: str = ""
    # ---- Saatchi Art ----
    saatchi_status: str = ""
    saatchi_uploaded_at: str = ""
    saatchi_link: str = ""
    # ---- Selling / bookkeeping ----
    date_sold: str = ""
    sold_on: str = ""
    notes: str = ""
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Artwork":
        known = {f.name for f in fields(cls)}
        return cls(**{k: ("" if v is None else str(v)) for k, v in d.items() if k in known})

    @property
    def photos(self) -> list[str]:
        return [p for p in self.photo_names.split("|") if p]

    @property
    def size_text(self) -> str:
        dims = [d for d in (self.width, self.height) if d]
        if not dims:
            return ""
        s = " x ".join(dims)
        if self.depth:
            s += f" x {self.depth}"
        return f"{s} {self.units}".strip()

    def platform_status(self, key: str) -> str:
        return getattr(self, f"{key}_status", "")

    def refresh_overall_status(self) -> None:
        if self.date_sold or any(self.platform_status(p.key) == "sold" for p in PLATFORMS):
            self.status = "sold"
        elif any(self.platform_status(p.key) in ("draft", "listed") for p in PLATFORMS):
            self.status = "listed"
        else:
            self.status = "draft"


@dataclass(frozen=True)
class Platform:
    key: str
    name: str
    link_field: str


PLATFORMS = (
    Platform("etsy", "Etsy", "etsy_link"),
    Platform("ebay", "eBay", "ebay_link"),
    Platform("saatchi", "Saatchi Art", "saatchi_link"),
)
PLATFORM_BY_KEY = {p.key: p for p in PLATFORMS}

PLATFORM_STATUS_LABELS = {
    "": "Not uploaded",
    "draft": "Draft on site",
    "listed": "Live",
    "ended": "Ended",
    "sold": "Sold here",
}



FIELD_NAMES = [f.name for f in fields(Artwork)]

# Human-friendly field labels, in order.
HEADERS = {
    "id": "ID",
    "title": "Title",
    "year": "Year",
    "medium": "Medium",
    "surface": "Surface",
    "width": "Width",
    "height": "Height",
    "depth": "Depth",
    "units": "Units",
    "framed": "Framed",
    "signed": "Signed",
    "kind": "Original/Print",
    "price": "Price",
    "subject": "Subject",
    "style": "Style",
    "colors": "Colors",
    "description": "Description",
    "tags": "Tags",
    "status": "Status",
    "photo_names": "Photos",
    "etsy_title_custom": "Etsy title (custom)",
    "etsy_status": "Etsy status",
    "etsy_uploaded_at": "Etsy uploaded",
    "etsy_link": "Etsy link",
    "ebay_title_custom": "eBay title (custom)",
    "ebay_status": "eBay status",
    "ebay_uploaded_at": "eBay uploaded",
    "ebay_link": "eBay link",
    "saatchi_status": "Saatchi status",
    "saatchi_uploaded_at": "Saatchi uploaded",
    "saatchi_link": "Saatchi link",
    "date_sold": "Date sold",
    "sold_on": "Sold on",
    "notes": "Notes",
    "created_at": "Created",
    "updated_at": "Updated",
}
assert list(HEADERS) == FIELD_NAMES, "HEADERS must cover every Artwork field in order"
HEADER_TO_FIELD = {v: k for k, v in HEADERS.items()}

# Everything the main form saves.
EDITABLE_FIELDS = [
    "title", "year", "medium", "surface", "width", "height", "depth", "units",
    "framed", "signed", "kind", "price", "subject", "style", "colors", "description", "tags", "notes",
    "etsy_title_custom", "ebay_title_custom",
]
