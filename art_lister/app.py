"""The local web app. Runs only on this computer (127.0.0.1)."""

from __future__ import annotations

import traceback
from pathlib import Path
from urllib.parse import quote, urlparse

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import __version__
from .config import Settings, find_onedrive, load_settings, save_settings
from .listings import (EBAY_TITLE_MAX, ETSY_TAG_COUNT, ETSY_TITLE_MAX, fill_blanks, issues_for, split_list,
                       suggest_drafts)
from .models import (EDITABLE_FIELDS, PLATFORM_BY_KEY, PLATFORM_STATUS_LABELS, PLATFORMS, SAATCHI_CATEGORIES,
                     Artwork)
from .photos import PhotoError, delete_photo, list_web_photos, make_primary, resolve_web_photo, save_upload
from .secrets import has_secret
from .storage import make_store, now_iso

HERE = Path(__file__).parent
templates = Jinja2Templates(directory=str(HERE / "templates"))

STATUS_LABELS = {"draft": "Not uploaded yet", "listed": "Uploaded", "sold": "Sold"}
templates.env.globals.update(
    version=__version__, ETSY_TITLE_MAX=ETSY_TITLE_MAX, EBAY_TITLE_MAX=EBAY_TITLE_MAX,
    ETSY_TAG_COUNT=ETSY_TAG_COUNT, split_list=split_list, STATUS_LABELS=STATUS_LABELS,
    PLATFORMS=PLATFORMS, PLATFORM_STATUS_LABELS=PLATFORM_STATUS_LABELS, SAATCHI_CATEGORIES=SAATCHI_CATEGORIES,
)


def platform_connected(key: str) -> bool:
    """Etsy/eBay count as connected once a sign-in token is saved (Phase 4)."""
    p = PLATFORM_BY_KEY[key]
    return (not p.has_api) or has_secret(f"{key}_refresh_token")


def short_date(iso: str) -> str:
    return iso[:10] if iso else ""


templates.env.filters["short_date"] = short_date


def create_app(settings: Settings | None = None) -> FastAPI:
    app = FastAPI(title="Art Lister", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings or load_settings()
    app.state.store_cache = {}
    app.mount("/static", StaticFiles(directory=str(HERE / "static")), name="static")

    def S() -> Settings:
        return app.state.settings

    def store():
        s = S()
        key = (s.storage_backend, s.data_dir, s.sheet_id, s.service_account_file, s.sheet_worksheet)
        if key not in app.state.store_cache:
            app.state.store_cache.clear()
            app.state.store_cache[key] = make_store(s)
        return app.state.store_cache[key]

    def redirect(url: str, msg: str = "", error: str = "") -> RedirectResponse:
        url, _, frag = url.partition("#")
        sep = "&" if "?" in url else "?"
        if msg:
            url += f"{sep}msg={quote(msg)}"
        elif error:
            url += f"{sep}error={quote(error)}"
        return RedirectResponse(url + (f"#{frag}" if frag else ""), status_code=303)

    def render(request: Request, name: str, **ctx) -> HTMLResponse:
        ctx.setdefault("msg", request.query_params.get("msg", ""))
        ctx.setdefault("error", request.query_params.get("error", ""))
        ctx.setdefault("at", request.query_params.get("at", ""))  # which upload card a message belongs to
        return templates.TemplateResponse(request, name, ctx)

    def sync_photos(art: Artwork) -> Artwork:
        paths = list_web_photos(S().photos_path, art.id)
        art.photo_files = "|".join(str(p) for p in paths)
        art.photo_folder = str(S().photos_path / art.id)
        return art

    async def save_photos(art: Artwork, photos: list[UploadFile]) -> list[str]:
        problems = []
        for up in photos:
            if not up.filename:
                continue
            try:
                save_upload(S().photos_path, art.id, up.filename, await up.read())
            except PhotoError as e:
                problems.append(str(e))
        sync_photos(art)
        return problems

    def apply_form(art: Artwork, form) -> None:
        for f in EDITABLE_FIELDS:
            if f in form:
                setattr(art, f, str(form[f]).strip())

    def not_found() -> RedirectResponse:
        return redirect("/", error="I couldn't find that artwork.")

    # ---- Safety: only answer this computer, and only accept forms from our own pages ----
    @app.middleware("http")
    async def local_only(request: Request, call_next):
        host = (request.headers.get("host") or "").split(":")[0]
        if host not in ("127.0.0.1", "localhost", "testserver"):
            return PlainTextResponse("Art Lister only runs on this computer.", status_code=403)
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("origin") or request.headers.get("referer")
            if origin:
                o = urlparse(origin).hostname
                if o not in ("127.0.0.1", "localhost", "testserver"):
                    return PlainTextResponse("Blocked a request from another website.", status_code=403)
        try:
            return await call_next(request)
        except Exception as e:  # friendly error page instead of a stack trace
            traceback.print_exc()
            return templates.TemplateResponse(
                request, "error.html", {"message": str(e) or e.__class__.__name__, "msg": "", "error": ""},
                status_code=500)

    # ---- List ----
    @app.get("/", response_class=HTMLResponse)
    def home(request: Request, status: str = ""):
        arts = store().list()
        arts.sort(key=lambda a: a.created_at, reverse=True)
        counts = {k: sum(1 for a in arts if a.status == k) for k in STATUS_LABELS}
        if status in STATUS_LABELS:
            arts = [a for a in arts if a.status == status]
        return render(request, "index.html", arts=arts, counts=counts, filter=status)

    # ---- The artwork form (new and existing share one page) ----
    def form_page(request: Request, art: Artwork, is_new: bool, **extra) -> HTMLResponse:
        photos = [] if is_new else [p.name for p in list_web_photos(S().photos_path, art.id)]
        cards = []
        for p in PLATFORMS:
            cards.append({
                "p": p,
                "status": art.platform_status(p.key),
                "uploaded_at": getattr(art, f"{p.key}_uploaded_at"),
                "link": getattr(art, p.link_field),
                "issues": [] if is_new else issues_for(art, p.key),
                "connected": platform_connected(p.key),
            })
        return render(request, "edit.html", art=art, is_new=is_new, photos=photos, cards=cards, **extra)

    @app.get("/new", response_class=HTMLResponse)
    def new_form(request: Request):
        return form_page(request, Artwork(units=S().units), is_new=True)

    @app.post("/new")
    async def new_submit(request: Request, photos: list[UploadFile] = File(default=[])):
        form = await request.form()
        art = Artwork(units=S().units)
        apply_form(art, form)
        if not art.title:
            return form_page(request, art, is_new=True, error="Please give the artwork a title.")
        art = store().create(art)
        problems = await save_photos(art, photos)
        if form.get("action") == "suggest":
            fill_blanks(art, suggest_drafts(art, S().artist.name))
        store().update(art)
        if problems:
            return redirect(f"/art/{art.id}", error=" ".join(problems))
        return redirect(f"/art/{art.id}", msg="Saved. When everything looks right, use the Upload buttons.")

    @app.get("/art/{art_id}", response_class=HTMLResponse)
    def edit_form(request: Request, art_id: str):
        art = store().get(art_id)
        if not art:
            return not_found()
        return form_page(request, art, is_new=False)

    @app.post("/art/{art_id}")
    async def edit_submit(request: Request, art_id: str):
        art = store().get(art_id)
        if not art:
            return not_found()
        form = await request.form()
        apply_form(art, form)
        action = str(form.get("action", "save"))

        if action == "suggest":
            filled = fill_blanks(art, suggest_drafts(art, S().artist.name))
            store().update(art)
            if filled:
                return redirect(f"/art/{art_id}#platforms", msg=f"Filled in {len(filled)} empty field{'s' if len(filled) != 1 else ''}. Check them over, then Save.")
            return redirect(f"/art/{art_id}#platforms", msg="Nothing to fill: every platform field already has text. Clear a field first if you want a fresh suggestion.")

        store().update(art)
        if action.startswith("upload:"):
            return upload(art, action.split(":", 1)[1])
        return redirect(f"/art/{art_id}", msg="Saved.")

    def upload(art: Artwork, key: str) -> RedirectResponse:
        p = PLATFORM_BY_KEY.get(key)
        if not p:
            return redirect(f"/art/{art.id}", error="Unknown site.")
        problems = [i for i in issues_for(art, key) if i.level == "error"]
        if problems:
            return redirect(f"/art/{art.id}?at={key}#upload-{key}",
                            error=f"Saved, but {p.name} needs a few things first: " + " ".join(i.message for i in problems))
        if not p.has_api:
            return redirect(f"/art/{art.id}/upload/{key}")
        if not platform_connected(key):
            return redirect(f"/art/{art.id}?at={key}#upload-{key}",
                            error=f"Saved. {p.name} isn't connected yet, so I can't upload there. Connect it in Settings first.")
        # Phase 5 plugs the real Etsy/eBay draft creation in here.
        return redirect(f"/art/{art.id}?at={key}#upload-{key}", error=f"Saved. Uploading to {p.name} isn't built yet.")

    # ---- Manual upload helper (sites without an API, e.g. Saatchi) ----
    @app.get("/art/{art_id}/upload/{key}", response_class=HTMLResponse)
    def manual_upload(request: Request, art_id: str, key: str):
        art = store().get(art_id)
        p = PLATFORM_BY_KEY.get(key)
        if not art or not p:
            return not_found()
        photos = [ph.name for ph in list_web_photos(S().photos_path, art.id)]
        fields = [(f, getattr(art, f)) for f in p.text_fields]
        shared = [("Medium", art.medium), ("Surface", art.surface), ("Width", art.width), ("Height", art.height),
                  ("Depth", art.depth), ("Units", art.units), ("Year", art.year), ("Price", art.price),
                  ("Framed", "Yes" if art.framed == "Y" else "No")]
        return render(request, "manual_upload.html", art=art, p=p, photos=photos, fields=fields,
                      shared=[s for s in shared if s[1]])

    # ---- Record where it's uploaded ----
    @app.post("/art/{art_id}/platform/{key}")
    async def set_platform(request: Request, art_id: str, key: str):
        art = store().get(art_id)
        p = PLATFORM_BY_KEY.get(key)
        if not art or not p:
            return not_found()
        form = await request.form()
        status = str(form.get("status", ""))
        if status not in PLATFORM_STATUS_LABELS:
            return redirect(f"/art/{art_id}", error="That status isn't allowed.")
        link = str(form.get("link", "")).strip()
        if link and not link.startswith(("https://", "http://")):
            return redirect(f"/art/{art_id}/upload/{key}" if not p.has_api else f"/art/{art_id}",
                            error="The link should start with https://")
        setattr(art, f"{key}_status", status)
        if link or not status:
            setattr(art, p.link_field, link)
        setattr(art, f"{key}_uploaded_at", now_iso() if status else "")
        art.refresh_overall_status()
        store().update(art)
        label = PLATFORM_STATUS_LABELS[status].lower()
        return redirect(f"/art/{art_id}?at={key}#upload-{key}", msg=f"{p.name}: marked as {label}.")

    # ---- Photos ----
    @app.post("/art/{art_id}/photos")
    async def add_photos(art_id: str, photos: list[UploadFile] = File(default=[])):
        art = store().get(art_id)
        if not art:
            return not_found()
        before = len(art.photos)
        problems = await save_photos(art, photos)
        store().update(art)
        if problems:
            return redirect(f"/art/{art_id}", error=" ".join(problems))
        added = len(art.photos) - before
        return redirect(f"/art/{art_id}", msg=f"Added {added} photo{'s' if added != 1 else ''}.")

    @app.post("/art/{art_id}/photos/{name}/primary")
    def photo_primary(art_id: str, name: str):
        art = store().get(art_id)
        if not art:
            return not_found()
        make_primary(S().photos_path, art_id, name)
        store().update(sync_photos(art))
        return redirect(f"/art/{art_id}", msg="That photo is now first.")

    @app.post("/art/{art_id}/photos/{name}/delete")
    def photo_delete(art_id: str, name: str):
        art = store().get(art_id)
        if not art:
            return not_found()
        delete_photo(S().photos_path, art_id, name)
        store().update(sync_photos(art))
        return redirect(f"/art/{art_id}", msg="Photo removed. (The original is still kept in the data folder.)")

    @app.get("/photos/{art_id}/{name}")
    def photo_file(art_id: str, name: str, download: int = 0):
        try:
            path = resolve_web_photo(S().photos_path, art_id, name)
        except PhotoError:
            return PlainTextResponse("Not found", status_code=404)
        if download:
            return FileResponse(path, filename=f"{art_id}-{name}")
        return FileResponse(path)

    # ---- Settings ----
    @app.get("/settings", response_class=HTMLResponse)
    def settings_page(request: Request):
        connections = [(p, platform_connected(p.key)) for p in PLATFORMS if p.has_api]
        return render(request, "settings.html", s=S(), onedrive=find_onedrive(), connections=connections)

    @app.post("/settings")
    async def settings_save(request: Request):
        form = await request.form()
        s = S()
        if "name" in form:
            s.artist.name = str(form["name"]).strip()
        for f in ("storage_backend", "sheet_id", "sheet_worksheet", "service_account_file",
                  "units", "currency", "data_dir"):
            if f in form:
                setattr(s, f, str(form[f]).strip())
        if s.storage_backend == "sheets":
            try:
                make_store(s)
            except Exception as e:
                s.storage_backend = "local"
                save_settings(s)
                return redirect("/settings", error=f"Couldn't open the Google Sheet ({e}). Still using the local file.")
        Path(s.data_dir).expanduser().joinpath("photos").mkdir(parents=True, exist_ok=True)
        save_settings(s)
        app.state.store_cache.clear()
        return redirect("/settings", msg="Settings saved.")

    @app.get("/healthz")
    def healthz():
        return {"ok": True, "version": __version__}

    return app
