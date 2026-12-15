"""The local web app. Runs only on this computer (127.0.0.1)."""

from __future__ import annotations

import traceback
from pathlib import Path
from urllib.parse import quote, urlparse

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import __version__
from .config import Settings, find_onedrive, load_settings, save_settings
from .listings import (EBAY_TITLE_MAX, ETSY_TAG_COUNT, ETSY_TITLE_MAX, generate_drafts, missing_basics,
                       split_list, validate)
from .models import DRAFT_FIELDS, FORM_FIELDS, Artwork
from .photos import PhotoError, delete_photo, list_web_photos, make_primary, resolve_web_photo, save_upload
from .secrets import get_secret, has_secret, set_secret
from .storage import make_store

HERE = Path(__file__).parent
templates = Jinja2Templates(directory=str(HERE / "templates"))
templates.env.globals.update(
    version=__version__, ETSY_TITLE_MAX=ETSY_TITLE_MAX, EBAY_TITLE_MAX=EBAY_TITLE_MAX,
    ETSY_TAG_COUNT=ETSY_TAG_COUNT, split_list=split_list,
)

STATUS_LABELS = {"draft": "Draft", "ready": "Ready to list", "listed": "Listed", "sold": "Sold"}
templates.env.globals["STATUS_LABELS"] = STATUS_LABELS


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
        return templates.TemplateResponse(request, name, ctx)

    def sync_photos(art: Artwork) -> Artwork:
        paths = list_web_photos(S().photos_path, art.id)
        art.photo_files = "|".join(str(p) for p in paths)
        art.photo_folder = str(S().photos_path / art.id)
        return art

    def get_or_404(art_id: str) -> Artwork | None:
        return store().get(art_id)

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

    # ---- Pages ----
    @app.get("/", response_class=HTMLResponse)
    def home(request: Request, status: str = ""):
        arts = store().list()
        arts.sort(key=lambda a: a.created_at, reverse=True)
        counts = {k: sum(1 for a in arts if a.status == k) for k in STATUS_LABELS}
        if status in STATUS_LABELS:
            arts = [a for a in arts if a.status == status]
        return render(request, "index.html", arts=arts, counts=counts, filter=status)

    @app.get("/new", response_class=HTMLResponse)
    def new_form(request: Request):
        return render(request, "new.html", art=Artwork(units=S().units))

    @app.post("/new")
    async def new_submit(request: Request, photos: list[UploadFile] = File(default=[])):
        form = await request.form()
        art = Artwork(**{f: str(form.get(f, "")).strip() for f in FORM_FIELDS})
        if not art.title:
            return render(request, "new.html", art=art, error="Please give the artwork a title.")
        art = store().create(art)
        problems = []
        for up in photos:
            if not up.filename:
                continue
            try:
                save_upload(S().photos_path, art.id, up.filename, await up.read())
            except PhotoError as e:
                problems.append(str(e))
        store().update(sync_photos(art))
        if problems:
            return redirect(f"/art/{art.id}", error=" ".join(problems))
        return redirect(f"/art/{art.id}", msg="Saved! Next: tap “Write my listings”.")

    @app.get("/art/{art_id}", response_class=HTMLResponse)
    def detail(request: Request, art_id: str):
        art = get_or_404(art_id)
        if not art:
            return redirect("/", error="I couldn't find that artwork.")
        photos = [p.name for p in list_web_photos(S().photos_path, art.id)]
        has_drafts = any(getattr(art, f) for f in DRAFT_FIELDS)
        return render(request, "detail.html", art=art, photos=photos, has_drafts=has_drafts,
                      issues=validate(art) if has_drafts else [], missing=missing_basics(art),
                      ai_ready=has_secret("anthropic_api_key"))

    @app.post("/art/{art_id}/info")
    async def save_info(request: Request, art_id: str):
        art = get_or_404(art_id)
        if not art:
            return redirect("/", error="I couldn't find that artwork.")
        form = await request.form()
        for f in FORM_FIELDS:
            if f in form:
                setattr(art, f, str(form[f]).strip())
        store().update(art)
        return redirect(f"/art/{art_id}", msg="Details saved.")

    @app.post("/art/{art_id}/photos")
    async def add_photos(art_id: str, photos: list[UploadFile] = File(default=[])):
        art = get_or_404(art_id)
        if not art:
            return redirect("/", error="I couldn't find that artwork.")
        problems, added = [], 0
        for up in photos:
            if not up.filename:
                continue
            try:
                save_upload(S().photos_path, art.id, up.filename, await up.read())
                added += 1
            except PhotoError as e:
                problems.append(str(e))
        store().update(sync_photos(art))
        if problems:
            return redirect(f"/art/{art_id}", error=" ".join(problems))
        return redirect(f"/art/{art_id}", msg=f"Added {added} photo{'s' if added != 1 else ''}.")

    @app.post("/art/{art_id}/photos/{name}/primary")
    def photo_primary(art_id: str, name: str):
        art = get_or_404(art_id)
        if not art:
            return redirect("/", error="I couldn't find that artwork.")
        make_primary(S().photos_path, art_id, name)
        store().update(sync_photos(art))
        return redirect(f"/art/{art_id}", msg="That photo is now first.")

    @app.post("/art/{art_id}/photos/{name}/delete")
    def photo_delete(art_id: str, name: str):
        art = get_or_404(art_id)
        if not art:
            return redirect("/", error="I couldn't find that artwork.")
        delete_photo(S().photos_path, art_id, name)
        store().update(sync_photos(art))
        return redirect(f"/art/{art_id}", msg="Photo removed. (The original is still kept in the data folder.)")

    @app.get("/photos/{art_id}/{name}")
    def photo_file(art_id: str, name: str):
        try:
            return FileResponse(resolve_web_photo(S().photos_path, art_id, name))
        except PhotoError:
            return PlainTextResponse("Not found", status_code=404)

    @app.post("/art/{art_id}/write")
    def write_listings(art_id: str):
        art = get_or_404(art_id)
        if not art:
            return redirect("/", error="I couldn't find that artwork.")
        try:
            drafts, source = generate_drafts(art, S(), get_secret("anthropic_api_key"))
        except Exception as e:
            traceback.print_exc()
            return redirect(f"/art/{art_id}", error=f"Writing the listings didn't work ({e}). Try again, or check the AI key in Settings.")
        for k, v in drafts.items():
            setattr(art, k, v)
        store().update(art)
        how = "written by AI" if source == "ai" else "filled in from templates (add an AI key in Settings for better writing)"
        return redirect(f"/art/{art_id}#drafts", msg=f"Listings {how}. Read them over and change anything you like.")

    @app.post("/art/{art_id}/drafts")
    async def save_drafts(request: Request, art_id: str):
        art = get_or_404(art_id)
        if not art:
            return redirect("/", error="I couldn't find that artwork.")
        form = await request.form()
        for f in DRAFT_FIELDS:
            if f in form:
                setattr(art, f, str(form[f]).strip())
        if form.get("mark_ready"):
            art.status = "ready"
        store().update(art)
        msg = "Saved and marked ready to list." if form.get("mark_ready") else "Listing text saved."
        return redirect(f"/art/{art_id}#drafts", msg=msg)

    @app.post("/art/{art_id}/status")
    async def set_status(request: Request, art_id: str):
        art = get_or_404(art_id)
        if not art:
            return redirect("/", error="I couldn't find that artwork.")
        form = await request.form()
        status = str(form.get("status", ""))
        if status not in ("draft", "ready"):  # listed/sold are set by later phases
            return redirect(f"/art/{art_id}", error="That status can't be set here.")
        art.status = status
        store().update(art)
        return redirect(f"/art/{art_id}", msg=f"Marked as {STATUS_LABELS[status].lower()}.")

    # ---- Settings ----
    @app.get("/settings", response_class=HTMLResponse)
    def settings_page(request: Request):
        return render(request, "settings.html", s=S(), ai_key_set=has_secret("anthropic_api_key"),
                      onedrive=find_onedrive())

    @app.post("/settings")
    async def settings_save(request: Request):
        form = await request.form()
        s = S()
        a = s.artist
        for f in ("name", "bio", "voice_notes", "example_listings", "default_shipping_note"):
            if f in form:
                setattr(a, f, str(form[f]).strip())
        for f in ("storage_backend", "sheet_id", "sheet_worksheet", "service_account_file",
                  "ai_provider", "ai_model", "units", "currency", "data_dir"):
            if f in form:
                setattr(s, f, str(form[f]).strip())
        s.send_photo_to_ai = bool(form.get("send_photo_to_ai"))
        key = str(form.get("anthropic_api_key", "")).strip()
        note = ""
        if key:
            if not set_secret("anthropic_api_key", key):
                note = " (Couldn't reach the computer's password store, so the AI key wasn't saved.)"
        if form.get("clear_ai_key"):
            set_secret("anthropic_api_key", "")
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
        return redirect("/settings", msg="Settings saved." + note)

    @app.get("/healthz")
    def healthz():
        return {"ok": True, "version": __version__}

    return app
