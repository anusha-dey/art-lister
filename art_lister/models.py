"""The artwork record, the sheet columns it maps to, and the platforms it's listed on."""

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
    story: str = ""  # her own words about the piece
    keywords: str = ""
    status: str = "draft"  # overall, worked out from the platforms: draft / listed / sold
    photo_folder: str = ""
    photo_files: str = ""  # "|"-separated absolute paths of web-size photos, in order
    # ---- Etsy ----
    etsy_title: str = ""
    etsy_tags: str = ""  # comma-separated
    etsy_description: str = ""
    etsy_status: str = ""  # "" not uploaded / draft / listed / ended / sold
    etsy_uploaded_at: str = ""
    etsy_listing_id: str = ""
    etsy_link: str = ""
    # ---- eBay ----
    ebay_title: str = ""
    ebay_description: str = ""
    ebay_specifics: str = ""  # "Name: value" per line
    ebay_status: str = ""
    ebay_uploaded_at: str = ""
    ebay_sku: str = ""
    ebay_offer_id: str = ""
    ebay_link: str = ""
    # ---- Saatchi Art ----
    saatchi_title: str = ""
    saatchi_category: str = ""  # Painting / Drawing / Photography / ...
    saatchi_description: str = ""
    saatchi_keywords: str = ""  # comma-separated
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
        return [p for p in self.photo_files.split("|") if p]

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
    text_fields: tuple[str, ...]  # editable listing fields for this platform
    link_field: str
    has_api: bool  # True: the app uploads directly; False: copy helper + mark as uploaded
    upload_url: str = ""  # where she uploads by hand when there is no API


PLATFORMS = (
    Platform("etsy", "Etsy", ("etsy_title", "etsy_tags", "etsy_description"), "etsy_link", True),
    Platform("ebay", "eBay", ("ebay_title", "ebay_specifics", "ebay_description"), "ebay_link", True),
    Platform("saatchi", "Saatchi Art",
             ("saatchi_title", "saatchi_category", "saatchi_keywords", "saatchi_description"),
             "saatchi_link", False, "https://www.saatchiart.com/studio"),
)
PLATFORM_BY_KEY = {p.key: p for p in PLATFORMS}

PLATFORM_STATUS_LABELS = {
    "": "Not uploaded",
    "draft": "Draft on site",
    "listed": "Live",
    "ended": "Ended",
    "sold": "Sold here",
}

SAATCHI_CATEGORIES = ["Painting", "Drawing", "Photography", "Printmaking", "Mixed Media", "Collage", "Sculpture"]


FIELD_NAMES = [f.name for f in fields(Artwork)]

# Human-friendly column headers for the spreadsheet, in order.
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
    "story": "Story",
    "keywords": "Keywords",
    "status": "Status",
    "photo_folder": "Photo folder",
    "photo_files": "Photo files",
    "etsy_title": "Etsy title",
    "etsy_tags": "Etsy tags",
    "etsy_description": "Etsy description",
    "etsy_status": "Etsy status",
    "etsy_uploaded_at": "Etsy uploaded",
    "etsy_listing_id": "Etsy listing ID",
    "etsy_link": "Etsy link",
    "ebay_title": "eBay title",
    "ebay_description": "eBay description",
    "ebay_specifics": "eBay item specifics",
    "ebay_status": "eBay status",
    "ebay_uploaded_at": "eBay uploaded",
    "ebay_sku": "eBay SKU",
    "ebay_offer_id": "eBay offer ID",
    "ebay_link": "eBay link",
    "saatchi_title": "Saatchi title",
    "saatchi_category": "Saatchi category",
    "saatchi_description": "Saatchi description",
    "saatchi_keywords": "Saatchi keywords",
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

# Shared fields on the form.
FORM_FIELDS = [
    "title", "year", "medium", "surface", "width", "height", "depth", "units",
    "framed", "signed", "kind", "price", "subject", "style", "colors", "story", "keywords", "notes",
]
# Platform listing fields on the form.
DRAFT_FIELDS = [f for p in PLATFORMS for f in p.text_fields]
# Everything the main form saves.
EDITABLE_FIELDS = FORM_FIELDS + DRAFT_FIELDS
