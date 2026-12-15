"""Builds each site's listing from ONE set of fields (title, description, tags + details).

She writes things once. Site versions are generated:
  - Etsy title (<=140) and eBay title (<=80) are built from the title + details,
    unless she types a custom one.
  - Descriptions = her description + an automatic "Details" list (size, medium, ...).
  - eBay item specifics come from the details.
  - Saatchi uses the plain title, her description, and the first 10 tags as keywords.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .models import Artwork

ETSY_TITLE_MAX = 140
ETSY_TAG_COUNT = 13
ETSY_TAG_MAX = 20
EBAY_TITLE_MAX = 80
SAATCHI_KEYWORDS_MAX = 10

ETSY_TAG_ALLOWED = re.compile(r"[^A-Za-z0-9 \-'™©®]")


@dataclass
class Issue:
    platform: str  # "etsy" / "ebay" / "saatchi" / "all"
    level: str  # "error" must fix / "warn" worth a look
    message: str


def split_list(s: str) -> list[str]:
    return [x.strip() for x in re.split(r"[,\n]", s or "") if x.strip()]


def clean_tags(tags: list[str]) -> list[str]:
    """Etsy-safe tags: allowed characters, max length, no duplicates, max 13."""
    out: list[str] = []
    seen = set()
    for t in tags:
        t = re.sub(r"\s+", " ", ETSY_TAG_ALLOWED.sub("", t)).strip()
        if len(t) > ETSY_TAG_MAX:
            cut = t[:ETSY_TAG_MAX]
            t = cut.rsplit(" ", 1)[0] if " " in cut else cut
        if t and t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
        if len(out) == ETSY_TAG_COUNT:
            break
    return out


def truncate_words(s: str, limit: int) -> str:
    s = re.sub(r"\s+", " ", s or "").strip()
    if len(s) <= limit:
        return s
    cut = s[:limit]
    return cut.rsplit(" ", 1)[0].rstrip(" ,-|") if " " in cut else cut


# ---------- Words derived from the details ----------

def is_original(art: Artwork) -> bool:
    return not art.kind.lower().startswith("print")


def kind_word(art: Artwork) -> str:
    m = art.medium.lower()
    if "photo" in m:
        return "Photograph"
    if any(w in m for w in ("drawing", "pencil", "charcoal", "graphite", "ink", "pastel")):
        return "Drawing"
    if any(w in m for w in ("collage", "mixed")):
        return "Mixed Media Art"
    if not is_original(art):
        return "Art Print"
    return "Painting"


def _join(bits: list[str], sep: str) -> str:
    return sep.join(b for b in bits if b and b.strip())


# ---------- Site versions ----------

def auto_etsy_title(art: Artwork) -> str:
    what = _join(["Original" if is_original(art) else "", art.medium, kind_word(art)], " ")
    subject = " ".join(split_list(art.subject)[:2]).title()
    bits = [art.title, what, art.size_text, f"{art.style} Wall Art" if art.style else "Wall Art",
            f"{subject} Art" if subject else ""]
    return truncate_words(_join(bits, " | "), ETSY_TITLE_MAX)


def auto_ebay_title(art: Artwork) -> str:
    bits = ["Original" if is_original(art) else "Print", art.title, art.medium, kind_word(art), art.size_text, art.style]
    return truncate_words(_join(bits, " "), EBAY_TITLE_MAX)


def etsy_title(art: Artwork) -> str:
    return art.etsy_title_custom or auto_etsy_title(art)


def ebay_title(art: Artwork) -> str:
    return art.ebay_title_custom or auto_ebay_title(art)


def details_lines(art: Artwork) -> list[str]:
    lines = []
    if art.medium:
        lines.append(f"Medium: {art.medium}" + (f" on {art.surface.lower()}" if art.surface else ""))
    if art.size_text:
        lines.append(f"Size: {art.size_text}")
    if art.year:
        lines.append(f"Year: {art.year}")
    lines.append("Framed: Yes" if art.framed == "Y" else "Framed: No, ready to frame or hang as is")
    lines.append(("Original artwork" if is_original(art) else "Art print") +
                 (", signed by the artist" if art.signed == "Y" else ""))
    return lines


def full_description(art: Artwork) -> str:
    """Her description followed by an automatic details list (used for Etsy and eBay)."""
    details = "\n".join(f"• {d}" for d in details_lines(art))
    return _join([art.description.strip(), f"Details\n{details}"], "\n\n")


def ebay_specifics(art: Artwork, artist_name: str = "") -> list[tuple[str, str]]:
    signed = {"Y": "Yes", "N": "No"}.get(art.signed, "")
    pairs = [
        ("Type", kind_word(art)),
        ("Original/Licensed Reproduction", "Original" if is_original(art) else "Licensed Reproduction"),
        ("Medium", art.medium), ("Material", art.surface), ("Subject", ", ".join(split_list(art.subject))),
        ("Style", art.style), ("Year of Production", art.year),
        ("Height", f"{art.height} {art.units}" if art.height else ""),
        ("Width", f"{art.width} {art.units}" if art.width else ""),
        ("Framing", "Framed" if art.framed == "Y" else "Unframed"),
        ("Signed", signed), ("Artist", artist_name), ("Color", ", ".join(split_list(art.colors))),
    ]
    return [(k, v) for k, v in pairs if v]


def saatchi_category(art: Artwork) -> str:
    return {"Photograph": "Photography", "Drawing": "Drawing", "Mixed Media Art": "Mixed Media",
            "Art Print": "Printmaking"}.get(kind_word(art), "Painting")


def saatchi_keywords(art: Artwork) -> list[str]:
    return split_list(art.tags)[:SAATCHI_KEYWORDS_MAX]


# ---------- Suggestions (fill only what's empty) ----------

def suggest_tags(art: Artwork) -> list[str]:
    k = kind_word(art).lower()
    subjects = split_list(art.subject)
    cands = ["original " + k if is_original(art) else "art print"]
    if art.medium:
        cands += [f"{art.medium.lower()} {k}", f"{art.medium.lower()} art"]
    cands += [f"{s.lower()} art" for s in subjects] + [f"{s.lower()} {k}" for s in subjects]
    if art.style:
        cands += [f"{art.style.lower()} art", f"{art.style.lower()} {k}"]
    cands += [f"{c.lower()} wall art" for c in split_list(art.colors)[:2]]
    if art.width and art.height:
        cands.append(f"{art.width}x{art.height} {k}")
    cands += ["wall art", "wall decor", "living room art", "gift for art lover", "one of a kind art", "handmade art"]
    return clean_tags(cands)


def suggest_description(art: Artwork, artist_name: str = "") -> str:
    what = _join(["an original" if is_original(art) else "a print of a", art.medium.lower(), kind_word(art).lower()], " ")
    by = f" by {artist_name}" if artist_name else ""
    subj = split_list(art.subject)
    about = f" It shows {', '.join(subj[:-1]) + ' and ' + subj[-1] if len(subj) > 1 else subj[0]}." if subj else ""
    return f"{art.title} is {what}{by}.{about}".replace(" a print of a art print", " an art print")


def fill_suggestions(art: Artwork, artist_name: str = "") -> list[str]:
    """Fill empty description and top up tags to 13. Never changes what she wrote. Returns what changed."""
    changed = []
    if not art.description.strip() and art.title:
        art.description = suggest_description(art, artist_name)
        changed.append("description")
    have = split_list(art.tags)
    if len(have) < ETSY_TAG_COUNT:
        merged = clean_tags(have + suggest_tags(art))
        if len(merged) > len(have):
            art.tags = ", ".join(merged)
            changed.append("tags")
    return changed


# ---------- Checks ----------

def validate(art: Artwork) -> list[Issue]:
    issues: list[Issue] = []
    if not art.title:
        issues.append(Issue("all", "error", "Add a title."))
    if not art.photos:
        issues.append(Issue("all", "error", "Add at least one photo."))
    if not art.price:
        issues.append(Issue("all", "error", "Add a price."))
    if not art.description.strip():
        issues.append(Issue("all", "error", "Add a description."))
    if not (art.width and art.height):
        issues.append(Issue("all", "error", "Add the width and height."))
    if not art.medium:
        issues.append(Issue("all", "error", "Add the medium."))

    tags = split_list(art.tags)
    if len(tags) > ETSY_TAG_COUNT:
        issues.append(Issue("etsy", "error", f"{len(tags)} tags; Etsy allows {ETSY_TAG_COUNT}."))
    elif len(tags) < ETSY_TAG_COUNT:
        issues.append(Issue("etsy", "warn", f"{len(tags)} of {ETSY_TAG_COUNT} tags used. More tags help people find it."))
    for t in tags:
        if len(t) > ETSY_TAG_MAX:
            issues.append(Issue("etsy", "error", f"Tag “{t}” is over {ETSY_TAG_MAX} letters."))
        elif ETSY_TAG_ALLOWED.search(t):
            issues.append(Issue("etsy", "error", f"Tag “{t}” has symbols Etsy doesn't allow."))
    et = etsy_title(art)
    if len(et) > ETSY_TITLE_MAX:
        issues.append(Issue("etsy", "error", f"Etsy title is {len(et)} letters; the limit is {ETSY_TITLE_MAX}."))
    for ch in "%:&":
        if et.count(ch) > 1:
            issues.append(Issue("etsy", "error", f"Etsy allows “{ch}” only once in a title."))
    eb = ebay_title(art)
    if len(eb) > EBAY_TITLE_MAX:
        issues.append(Issue("ebay", "error", f"eBay title is {len(eb)} letters; the limit is {EBAY_TITLE_MAX}."))
    return issues


def issues_for(art: Artwork, key: str) -> list[Issue]:
    """Problems that matter for one site (its own plus shared ones)."""
    return [i for i in validate(art) if i.platform in (key, "all")]


# ---------- Everything a site needs, in one place ----------

def listing_for(art: Artwork, key: str, artist_name: str = "") -> dict:
    if key == "etsy":
        return {"title": etsy_title(art), "description": full_description(art), "tags": split_list(art.tags),
                "price": art.price, "who_made": "i_did", "is_supply": False, "quantity": 1}
    if key == "ebay":
        return {"title": ebay_title(art), "description": full_description(art),
                "specifics": ebay_specifics(art, artist_name), "price": art.price, "quantity": 1}
    if key == "saatchi":
        return {"title": art.title, "category": saatchi_category(art), "description": art.description,
                "keywords": saatchi_keywords(art), "medium": art.medium, "surface": art.surface,
                "width": art.width, "height": art.height, "depth": art.depth, "units": art.units,
                "year": art.year, "price": art.price, "framed": art.framed == "Y"}
    raise KeyError(key)


def chatgpt_saatchi_instructions(art: Artwork, photo_folder: str, photo_count: int) -> str:
    """Text she pastes into ChatGPT in Chrome so it can fill in Saatchi's upload form."""
    s = listing_for(art, "saatchi")
    size = f"{s['width']} x {s['height']}" + (f" x {s['depth']}" if s["depth"] else "") + f" {s['units']}"
    lines = [
        "Please upload one of my artworks to my Saatchi Art account, using my signed-in Chrome.",
        "",
        "Rules:",
        "- Go to https://www.saatchiart.com/studio and start a new artwork upload.",
        "- Fill in every field you can from the details below. If a field isn't covered, ask me.",
        f"- When you reach the photos, stop and ask me to add them myself: {photo_count} photo(s) in this folder on my computer: {photo_folder}",
        "  (the file named 01.jpg is the main photo).",
        "- Do NOT click the final Submit/Publish button. Stop on the review screen and tell me it's ready to check.",
        "- Don't change my account settings, prices of other artworks, or anything else.",
        "",
        "Artwork details:",
        f"Title: {s['title']}",
        f"Category: {s['category']}",
        f"Medium: {s['medium']}",
        f"Surface / material: {s['surface']}" if s["surface"] else None,
        f"Size: {size}",
        f"Year: {s['year']}" if s["year"] else None,
        f"Framed: {'Yes' if s['framed'] else 'No'}",
        f"Price: ${s['price']}",
        f"Keywords: {', '.join(s['keywords'])}" if s["keywords"] else None,
        "",
        "Description:",
        s["description"],
        "",
        "When I've published it, I'll paste its link into my Art Lister app.",
    ]
    return "\n".join(line for line in lines if line is not None)
