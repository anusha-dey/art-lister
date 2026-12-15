"""Per-platform listing text: rules, checks, and suggestions built from the shared details."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .models import SAATCHI_CATEGORIES, Artwork

ETSY_TITLE_MAX = 140
ETSY_TAG_COUNT = 13
ETSY_TAG_MAX = 20
EBAY_TITLE_MAX = 80
SAATCHI_KEYWORDS_MAX = 10  # keep keyword lists focused; Saatchi warns against keyword stuffing

ETSY_TAG_ALLOWED = re.compile(r"[^A-Za-z0-9 \-'™©®]")


@dataclass
class Issue:
    platform: str
    level: str  # "error" must fix / "warn" worth a look
    message: str


def split_list(s: str) -> list[str]:
    return [x.strip() for x in re.split(r"[,\n]", s or "") if x.strip()]


def clean_etsy_tags(tags: list[str]) -> list[str]:
    """Make tags Etsy-safe: allowed characters, max length, no duplicates, max 13."""
    out: list[str] = []
    seen = set()
    for t in tags:
        t = ETSY_TAG_ALLOWED.sub("", t).strip()
        t = re.sub(r"\s+", " ", t)
        if len(t) > ETSY_TAG_MAX:
            t = t[:ETSY_TAG_MAX].rsplit(" ", 1)[0] if " " in t[:ETSY_TAG_MAX] else t[:ETSY_TAG_MAX]
        key = t.lower()
        if t and key not in seen:
            seen.add(key)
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


def validate(art: Artwork) -> list[Issue]:
    issues: list[Issue] = []
    # Etsy
    if not art.etsy_title:
        issues.append(Issue("Etsy", "error", "Title is empty."))
    elif len(art.etsy_title) > ETSY_TITLE_MAX:
        issues.append(Issue("Etsy", "error", f"Title is {len(art.etsy_title)} characters; the limit is {ETSY_TITLE_MAX}."))
    for ch in "%:&":
        if art.etsy_title.count(ch) > 1:
            issues.append(Issue("Etsy", "warn", f"Etsy only allows the character '{ch}' once in a title."))
    tags = split_list(art.etsy_tags)
    if len(tags) > ETSY_TAG_COUNT:
        issues.append(Issue("Etsy", "error", f"{len(tags)} tags; Etsy allows {ETSY_TAG_COUNT}."))
    elif len(tags) < ETSY_TAG_COUNT:
        issues.append(Issue("Etsy", "warn", f"Only {len(tags)} tags. Etsy allows {ETSY_TAG_COUNT}; using all of them helps people find it."))
    for t in tags:
        if len(t) > ETSY_TAG_MAX:
            issues.append(Issue("Etsy", "error", f"Tag '{t}' is longer than {ETSY_TAG_MAX} characters."))
        if ETSY_TAG_ALLOWED.search(t):
            issues.append(Issue("Etsy", "error", f"Tag '{t}' has characters Etsy doesn't allow."))
    if not art.etsy_description:
        issues.append(Issue("Etsy", "error", "Description is empty."))
    # eBay
    if not art.ebay_title:
        issues.append(Issue("eBay", "error", "Title is empty."))
    elif len(art.ebay_title) > EBAY_TITLE_MAX:
        issues.append(Issue("eBay", "error", f"Title is {len(art.ebay_title)} characters; the limit is {EBAY_TITLE_MAX}."))
    if not art.ebay_description:
        issues.append(Issue("eBay", "error", "Description is empty."))
    # Saatchi
    if not art.saatchi_title:
        issues.append(Issue("Saatchi", "error", "Title is empty."))
    if not art.saatchi_description:
        issues.append(Issue("Saatchi", "error", "Description is empty."))
    if not art.saatchi_category:
        issues.append(Issue("Saatchi", "error", "Pick a category."))
    if len(split_list(art.saatchi_keywords)) > SAATCHI_KEYWORDS_MAX:
        issues.append(Issue("Saatchi", "warn", f"More than {SAATCHI_KEYWORDS_MAX} keywords can look like keyword stuffing."))
    # Shared
    if not art.photos:
        issues.append(Issue("All", "error", "No photos yet. Every site needs at least one."))
    if not art.price:
        issues.append(Issue("All", "error", "No price yet."))
    return issues


PLATFORM_ISSUE_NAMES = {"etsy": "Etsy", "ebay": "eBay", "saatchi": "Saatchi"}


def issues_for(art: Artwork, key: str) -> list[Issue]:
    """Problems that block uploading to one platform (its own plus shared ones)."""
    name = PLATFORM_ISSUE_NAMES[key]
    return [i for i in validate(art) if i.platform in (name, "All")]


def fill_blanks(art: Artwork, drafts: dict[str, str]) -> list[str]:
    """Copy suggestions only into empty fields. Returns the fields that were filled."""
    filled = []
    for k, v in drafts.items():
        if v and not getattr(art, k, ""):
            setattr(art, k, v)
            filled.append(k)
    return filled


def missing_basics(art: Artwork) -> list[str]:
    need = {"title": "title", "medium": "medium", "width": "width", "height": "height", "price": "price"}
    return [label for f, label in need.items() if not getattr(art, f)]


# ---------- Suggestions built from the details (no AI) ----------

def _kind_word(art: Artwork) -> str:
    m = art.medium.lower()
    if any(w in m for w in ("photo", "photograph")):
        return "Photograph"
    if any(w in m for w in ("drawing", "pencil", "charcoal", "graphite", "ink", "pastel")):
        return "Drawing"
    if any(w in m for w in ("collage", "mixed")):
        return "Mixed Media Art"
    if "print" in art.kind.lower():
        return "Art Print"
    return "Painting"


def template_drafts(art: Artwork, artist_name: str = "") -> dict[str, str]:
    kind = _kind_word(art)
    original = "Original" if art.kind.lower().startswith("orig") else "Print"
    size = art.size_text
    subject_words = split_list(art.subject)
    style = art.style.strip()
    medium = art.medium.strip()

    title_bits = [art.title, f"{original} {medium} {kind}".replace("  ", " ").strip()]
    if size:
        title_bits.append(size)
    if style:
        title_bits.append(f"{style} Wall Art")
    else:
        title_bits.append("Wall Art")
    if subject_words:
        title_bits.append(" ".join(subject_words[:2]).title() + " Art")
    etsy_title = truncate_words(" | ".join(b for b in title_bits if b), ETSY_TITLE_MAX)

    ebay_bits = [original, art.title, medium, kind, size, style]
    ebay_title = truncate_words(" ".join(b for b in ebay_bits if b), EBAY_TITLE_MAX)

    tag_candidates = []
    tag_candidates += [f"original {kind.lower()}" if original == "Original" else "art print"]
    if medium:
        tag_candidates += [f"{medium.lower()} {kind.lower()}", f"{medium.lower()} art"]
    tag_candidates += [f"{s.lower()} art" for s in subject_words]
    tag_candidates += [f"{s.lower()} {kind.lower()}" for s in subject_words]
    if style:
        tag_candidates += [f"{style.lower()} art", f"{style.lower()} {kind.lower()}"]
    tag_candidates += split_list(art.keywords)
    tag_candidates += [f"{c.lower()} wall art" for c in split_list(art.colors)[:2]]
    if size and art.width and art.height:
        tag_candidates.append(f"{art.width}x{art.height} {kind.lower()}")
    tag_candidates += ["wall art", "wall decor", "living room art", "artwork for home",
                       "gift for art lover", "one of a kind art", "handmade art", "home decor art"]
    tags = clean_etsy_tags(tag_candidates)

    by = f" by {artist_name}" if artist_name else ""
    story = art.story.strip()
    details = [
        f"Title: {art.title}" if art.title else "",
        f"Medium: {medium}" + (f" on {art.surface.lower()}" if art.surface else "") if medium else "",
        f"Size: {size}" if size else "",
        f"Year: {art.year}" if art.year else "",
        f"Framed: {'Yes' if art.framed.upper().startswith('Y') else 'No, ready to frame or hang as is'}",
        f"{original} artwork" + (", signed by the artist" if art.signed.upper().startswith("Y") else ""),
    ]
    details_text = "\n".join(f"• {d}" for d in details if d)
    intro = f"{art.title}, an {original.lower()} {medium.lower()} {kind.lower()}{by}.".replace(" an p", " a p")
    desc = f"{intro}\n\n{story}\n\n{details_text}".strip()
    desc = re.sub(r"\n{3,}", "\n\n", desc)

    specifics = [
        ("Type", kind), ("Original/Licensed Reproduction", "Original" if original == "Original" else "Licensed Reproduction"),
        ("Medium", medium), ("Material", art.surface), ("Subject", ", ".join(subject_words)),
        ("Style", style), ("Year of Production", art.year),
        ("Height", f"{art.height} {art.units}" if art.height else ""),
        ("Width", f"{art.width} {art.units}" if art.width else ""),
        ("Framing", "Framed" if art.framed.upper().startswith("Y") else "Unframed"),
        ("Signed", {"Y": "Yes", "N": "No"}.get(art.signed.upper()[:1], "")), ("Artist", artist_name),
        ("Color", ", ".join(split_list(art.colors))),
    ]
    ebay_specifics = "\n".join(f"{k}: {v}" for k, v in specifics if v)

    saatchi_keywords = ", ".join(clean_etsy_tags(subject_words + ([style] if style else []) + split_list(art.colors) + split_list(art.keywords))[:SAATCHI_KEYWORDS_MAX])
    saatchi_desc = f"{story}\n\n{details_text}".strip() if story else details_text

    return {
        "etsy_title": etsy_title,
        "etsy_tags": ", ".join(tags),
        "etsy_description": desc,
        "ebay_title": ebay_title,
        "ebay_description": desc,
        "ebay_specifics": ebay_specifics,
        "saatchi_title": art.title,  # Saatchi asks for the plain artwork title
        "saatchi_category": {"Photograph": "Photography", "Drawing": "Drawing", "Mixed Media Art": "Mixed Media",
                             "Art Print": "Printmaking"}.get(kind, "Painting"),
        "saatchi_description": saatchi_desc,
        "saatchi_keywords": saatchi_keywords,
    }


def suggest_drafts(art: Artwork, artist_name: str = "") -> dict[str, str]:
    """Suggested platform text built from the shared details (no AI, no network)."""
    return template_drafts(art, artist_name)
