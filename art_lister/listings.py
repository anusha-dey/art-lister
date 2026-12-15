"""Per-platform listing text: rules, a built-in template writer, and an optional AI writer."""

from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass
from pathlib import Path

from .models import Artwork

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
    if len(split_list(art.saatchi_keywords)) > SAATCHI_KEYWORDS_MAX:
        issues.append(Issue("Saatchi", "warn", f"More than {SAATCHI_KEYWORDS_MAX} keywords can look like keyword stuffing."))
    # Shared
    if not art.photos:
        issues.append(Issue("All", "error", "No photos yet. Every site needs at least one."))
    if not art.price:
        issues.append(Issue("All", "error", "No price yet."))
    return issues


def missing_basics(art: Artwork) -> list[str]:
    need = {"title": "title", "medium": "medium", "width": "width", "height": "height", "price": "price"}
    return [label for f, label in need.items() if not getattr(art, f)]


# ---------- Built-in template writer (works with no AI key) ----------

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
        "saatchi_description": saatchi_desc,
        "saatchi_keywords": saatchi_keywords,
    }


# ---------- AI writer ----------

AI_INSTRUCTIONS = """You write marketplace listings for an independent artist's ORIGINAL artwork.
Write in the artist's voice (see profile and examples). Be warm, specific and honest. No hype, no invented facts:
only use details given or clearly visible in the photo. Never invent awards, exhibitions or materials.

Return ONLY a JSON object with these keys:
- etsy_title: <=140 characters, readable, front-load what it is (e.g. "Original Acrylic Ocean Painting 16x20 ...").
  Use at most one each of the characters % : &.
- etsy_tags: array of exactly 13 tags, each <=20 characters, letters/numbers/spaces only, no repeats,
  phrases buyers would search (subject, medium, style, room, color, gift ideas).
- etsy_description: 120-250 words. Open with 1-2 sentences about the piece, then the artist's story, then a
  short bullet list of details (medium, surface, size, year, framed or not; say signed only if signed is Y).
- ebay_title: <=80 characters, keyword-dense but readable, starts with "Original".
- ebay_description: similar to Etsy, may be slightly shorter.
- ebay_specifics: object of eBay art item specifics, e.g. Type, Original/Licensed Reproduction, Medium,
  Material, Subject, Style, Year of Production, Height, Width, Framing, Signed, Artist, Color. Only fill what's known.
- saatchi_title: the artwork's title only (Saatchi discourages keyword stuffing in titles).
- saatchi_description: 80-200 words, gallery tone: what it depicts, technique, mood, and the artist's intent.
- saatchi_keywords: array of up to 10 keywords (subjects, styles, mood, colors).
"""


def _photo_block(path: str) -> dict | None:
    p = Path(path)
    if not p.is_file():
        return None
    data = p.read_bytes()
    if len(data) > 4_500_000:  # keep under API image limits
        from io import BytesIO

        from PIL import Image

        with Image.open(p) as im:
            im.thumbnail((1600, 1600))
            buf = BytesIO()
            im.convert("RGB").save(buf, "JPEG", quality=85)
            data = buf.getvalue()
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(data).decode()}}


def ai_drafts(art: Artwork, settings, api_key: str) -> dict[str, str]:
    import anthropic

    a = settings.artist
    facts = {k: v for k, v in art.to_dict().items() if k in (
        "title", "year", "medium", "surface", "width", "height", "depth", "units", "framed", "signed",
        "kind", "price", "subject", "style", "colors", "story", "keywords") and v}
    profile = (
        f"Artist name: {a.name or '(not given)'}\nBio: {a.bio or '(not given)'}\n"
        f"Voice notes: {a.voice_notes or '(none)'}\n"
        f"Example listings she likes:\n{a.example_listings or '(none)'}\n"
    )
    content: list[dict] = []
    if settings.send_photo_to_ai and art.photos:
        block = _photo_block(art.photos[0])
        if block:
            content.append(block)
    content.append({"type": "text", "text": f"ARTIST PROFILE\n{profile}\nARTWORK FACTS (JSON)\n{json.dumps(facts, ensure_ascii=False)}"})

    client = anthropic.Anthropic(api_key=api_key)
    msg = client.messages.create(
        model=settings.ai_model,
        max_tokens=2500,
        system=AI_INSTRUCTIONS,
        messages=[{"role": "user", "content": content}],
    )
    text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
    return normalize_ai_output(parse_json_object(text), art, a.name)


def parse_json_object(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("The AI didn't return listing data.")
    return json.loads(m.group(0))


def normalize_ai_output(data: dict, art: Artwork, artist_name: str = "") -> dict[str, str]:
    """Coerce AI output into our text fields and enforce hard limits; fill gaps from templates."""
    fallback = template_drafts(art, artist_name)

    def as_text(v) -> str:
        if isinstance(v, list):
            return ", ".join(str(x) for x in v)
        if isinstance(v, dict):
            return "\n".join(f"{k}: {val}" for k, val in v.items() if val)
        return str(v or "").strip()

    out = {k: as_text(data.get(k)) or fallback[k] for k in fallback}
    out["etsy_title"] = truncate_words(out["etsy_title"], ETSY_TITLE_MAX)
    out["ebay_title"] = truncate_words(out["ebay_title"], EBAY_TITLE_MAX)
    tags = clean_etsy_tags(split_list(out["etsy_tags"]))
    if len(tags) < ETSY_TAG_COUNT:  # top up from template tags
        tags = clean_etsy_tags(tags + split_list(fallback["etsy_tags"]))
    out["etsy_tags"] = ", ".join(tags)
    out["saatchi_keywords"] = ", ".join(split_list(out["saatchi_keywords"])[:SAATCHI_KEYWORDS_MAX])
    return out


def generate_drafts(art: Artwork, settings, api_key: str | None) -> tuple[dict[str, str], str]:
    """Returns (drafts, source) where source is 'ai' or 'template'."""
    use_ai = settings.ai_provider == "anthropic" or (settings.ai_provider == "auto" and api_key)
    if use_ai and api_key:
        return ai_drafts(art, settings, api_key), "ai"
    return template_drafts(art, settings.artist.name), "template"
