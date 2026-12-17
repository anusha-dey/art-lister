"""The local web app. Runs only on this computer (127.0.0.1).

Pages are for her; /api/* is a small data feed for the Art Lister browser extension.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import traceback
from pathlib import Path
from urllib.parse import quote, urlparse

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import __version__
from .config import (DATA_FILE, PHOTOS_DIR, Settings, load_settings, pick_folder_dialog, prepare_art_folder,
                     save_settings, suggested_art_folder)
from .listings import (EBAY_TITLE_MAX, ETSY_TAG_COUNT, ETSY_TAG_MAX, ETSY_TITLE_MAX, auto_ebay_title,
                       auto_etsy_title, ebay_specifics, fill_suggestions, issues_for, listing_for, split_list)
from .models import EDITABLE_FIELDS, PLATFORM_BY_KEY, PLATFORM_STATUS_LABELS, PLATFORMS, Artwork
from .photos import PhotoError, delete_photo, list_photos, make_primary, resolve_photo, save_upload
from .storage import Store, now_iso

HERE = Path(__file__).parent
templates = Jinja2Templates(directory=str(HERE / "templates"))

STATUS_LABELS = {"draft": "Not listed yet", "listed": "Listed", "sold": "Sold"}
LOCAL_HOSTS = ("127.0.0.1", "localhost", "testserver")
templates.env.globals.update(
    version=__version__, ETSY_TITLE_MAX=ETSY_TITLE_MAX, EBAY_TITLE_MAX=EBAY_TITLE_MAX,
    ETSY_TAG_COUNT=ETSY_TAG_COUNT, ETSY_TAG_MAX=ETSY_TAG_MAX, split_list=split_list, STATUS_LABELS=STATUS_LABELS,
    PLATFORMS=PLATFORMS, PLATFORM_STATUS_LABELS=PLATFORM_STATUS_LABELS,
)
templates.env.filters["short_date"] = lambda iso: iso[:10] if iso else ""


def _origin_kind(request: Request) -> str:
    """'none' (no Origin/Referer), 'local' (our own pages), 'extension', or 'web' (some other website)."""
    origin = request.headers.get("origin") or request.headers.get("referer")
    if not origin or origin == "null":
        return "none"
    if origin.startswith("chrome-extension://"):
        return "extension"
    return "local" if urlparse(origin).hostname in LOCAL_HOSTS else "web"


def create_app(settings: Settings | None = None, folder_picker=pick_folder_dialog) -> FastAPI:
    app = FastAPI(title="Art Lister", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings or load_settings()
    app.state.store = None
    app.mount("/static", StaticFiles(directory=str(HERE / "static")), name="static")

    def S() -> Settings:
        return app.state.settings

    def store() -> Store:
        if app.state.store is None or app.state.store.path != S().data_file:
            app.state.store = Store(S().data_file)
        return app.state.store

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
        ctx.setdefault("at", request.query_params.get("at", ""))
        ctx.setdefault("s", S())
        return templates.TemplateResponse(request, name, ctx)

    def sync_photos(art: Artwork) -> Artwork:
        art.photo_names = "|".join(list_photos(S().photos_path, art.id))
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

    def cors(request: Request, resp: Response) -> Response:
        origin = request.headers.get("origin", "")
        if origin.startswith("chrome-extension://"):
            resp.headers["Access-Control-Allow-Origin"] = origin
            resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
            resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
            resp.headers["Vary"] = "Origin"
        return resp

    # ---- Safety ----
    @app.middleware("http")
    async def guard(request: Request, call_next):
        host = (request.headers.get("host") or "").split(":")[0]
        if host not in LOCAL_HOSTS:  # also blocks DNS-rebinding tricks
            return PlainTextResponse("Art Lister only runs on this computer.", status_code=403)
        path = request.url.path
        kind = _origin_kind(request)
        if path.startswith("/api/"):
            # The feed is for the extension (and our own pages). Websites can't use it.
            if kind == "web":
                return JSONResponse({"error": "Not allowed."}, status_code=403)
            if request.method == "OPTIONS":
                return cors(request, Response(status_code=204))
            if not S().is_set_up and path != "/api/status":
                return cors(request, JSONResponse(
                    {"error": "setup", "message": "Open Art Lister to finish setting it up."}, status_code=503))
        elif request.method not in ("GET", "HEAD") and kind not in ("local", "none"):
            return PlainTextResponse("Blocked a request from another website.", status_code=403)
        elif not S().is_set_up and not (path.startswith("/setup") or path.startswith("/static") or path == "/healthz"):
            return RedirectResponse("/setup", status_code=303)
        try:
            resp = await call_next(request)
        except Exception as e:
            traceback.print_exc()
            if path.startswith("/api/"):
                return cors(request, JSONResponse({"error": str(e) or e.__class__.__name__}, status_code=500))
            return templates.TemplateResponse(
                request, "error.html", {"message": str(e) or e.__class__.__name__, "msg": "", "error": "", "s": S()},
                status_code=500)
        return cors(request, resp) if path.startswith("/api/") else resp

    # ---- First-run setup ----
    @app.get("/setup", response_class=HTMLResponse)
    def setup_page(request: Request, folder: str = ""):
        chosen = folder or S().art_folder or str(suggested_art_folder())
        existing = (Path(chosen) / DATA_FILE).exists()
        return render(request, "setup.html", folder=chosen, existing=existing)

    @app.post("/setup/browse")
    async def setup_browse(request: Request):
        form = await request.form()
        picked = folder_picker(str(form.get("folder", "")))
        if not picked:
            return redirect("/setup", error="No folder chosen. You can also type or paste the folder location.")
        return redirect(f"/setup?folder={quote(picked)}")

    @app.post("/setup")
    async def setup_save(request: Request):
        form = await request.form()
        try:
            folder = prepare_art_folder(str(form.get("folder", "")))
        except (ValueError, OSError) as e:
            return redirect("/setup", error=str(e))
        s = S()
        found = (folder / DATA_FILE).exists()
        s.art_folder = str(folder)
        if form.get("artist_name"):
            s.artist_name = str(form["artist_name"]).strip()
        save_settings(s)
        app.state.store = None
        return redirect("/", msg="Welcome back! I found your art in that folder." if found
                        else "All set. Add your first artwork whenever you're ready.")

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
        cards = [{
            "p": p,
            "status": art.platform_status(p.key),
            "since": getattr(art, f"{p.key}_uploaded_at"),
            "link": getattr(art, p.link_field),
            "issues": [] if is_new else [i for i in issues_for(art, p.key) if i.level == "error"],
        } for p in PLATFORMS]
        previews = {
            "etsy_auto": auto_etsy_title(art) if art.title else "",
            "ebay_auto": auto_ebay_title(art) if art.title else "",
            "ebay_specifics": ebay_specifics(art, S().artist_name),
        }
        return render(request, "edit.html", art=art, is_new=is_new, photos=art.photos, cards=cards,
                      previews=previews, **extra)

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
            fill_suggestions(art, S().artist_name)
        store().update(art)
        if problems:
            return redirect(f"/art/{art.id}", error=" ".join(problems))
        return redirect(f"/art/{art.id}", msg="Saved. It's ready for the Art Lister card on Etsy, eBay and Saatchi.")

    @app.get("/art/{art_id}", response_class=HTMLResponse)
    def edit_form(request: Request, art_id: str):
        art = store().get(art_id)
        return form_page(request, art, is_new=False) if art else not_found()

    @app.post("/art/{art_id}")
    async def edit_submit(request: Request, art_id: str):
        art = store().get(art_id)
        if not art:
            return not_found()
        form = await request.form()
        apply_form(art, form)
        if form.get("action") == "suggest":
            changed = fill_suggestions(art, S().artist_name)
            store().update(art)
            if changed:
                what = " and ".join({"description": "a starting description", "tags": "tags"}[c] for c in changed)
                return redirect(f"/art/{art_id}#listing", msg=f"Added {what}. Change anything you like, then Save.")
            return redirect(f"/art/{art_id}#listing", msg="Nothing to add: you already have a description and 13 tags.")
        store().update(art)
        return redirect(f"/art/{art_id}", msg="Saved.")

    # ---- Where it's listed ----
    def set_site(art: Artwork, key: str, status: str, link: str) -> str | None:
        """Update one site's status/link. Returns an error message, or None."""
        p = PLATFORM_BY_KEY.get(key)
        if not p:
            return "Unknown site."
        if status not in PLATFORM_STATUS_LABELS:
            return "That status isn't allowed."
        link = (link or "").strip()
        if link and not link.startswith(("https://", "http://")):
            return "The link should start with https://"
        if getattr(art, f"{key}_status") != status:
            setattr(art, f"{key}_uploaded_at", now_iso() if status else "")
        setattr(art, f"{key}_status", status)
        if link or not status:
            setattr(art, p.link_field, link)
        if status == "sold" and not art.date_sold:
            art.date_sold, art.sold_on = now_iso()[:10], p.name
        art.refresh_overall_status()
        store().update(art)
        return None

    @app.post("/art/{art_id}/platform/{key}")
    async def set_platform(request: Request, art_id: str, key: str):
        art = store().get(art_id)
        if not art:
            return not_found()
        form = await request.form()
        status = str(form.get("status", ""))
        err = set_site(art, key, status, str(form.get("link", "")))
        if err:
            return redirect(f"/art/{art_id}?at={key}#site-{key}", error=err)
        return redirect(f"/art/{art_id}?at={key}#site-{key}", msg=f"Marked as {PLATFORM_STATUS_LABELS[status].lower()}.")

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
        return redirect(f"/art/{art_id}", msg="That photo is now the main one.")

    @app.post("/art/{art_id}/photos/{name}/delete")
    def photo_delete(art_id: str, name: str):
        art = store().get(art_id)
        if not art:
            return not_found()
        delete_photo(S().photos_path, art_id, name)
        store().update(sync_photos(art))
        return redirect(f"/art/{art_id}", msg="Photo removed. Your original file wasn't touched.")

    @app.get("/photos/{art_id}/{name}")
    def photo_file(art_id: str, name: str):
        try:
            return FileResponse(resolve_photo(S().photos_path, art_id, name))
        except PhotoError:
            return PlainTextResponse("Not found", status_code=404)

    @app.get("/photos/{art_id}/thumbs/{name}")
    def photo_thumb(art_id: str, name: str):
        try:
            return FileResponse(resolve_photo(S().photos_path, art_id, name, thumb=True))
        except PhotoError:
            return PlainTextResponse("Not found", status_code=404)

    # ---- Settings ----
    @app.get("/settings", response_class=HTMLResponse)
    def settings_page(request: Request, move_to: str = ""):
        return render(request, "settings.html", move_to=move_to)

    @app.post("/settings")
    async def settings_save(request: Request):
        form = await request.form()
        s = S()
        s.artist_name = str(form.get("artist_name", s.artist_name)).strip()
        if form.get("units") in ("in", "cm"):
            s.units = str(form["units"])
        save_settings(s)
        return redirect("/settings", msg="Settings saved.")

    @app.post("/settings/open-folder")
    def open_folder():
        path = str(S().data_path)
        try:
            if sys.platform == "win32":
                os.startfile(path)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
        except Exception:
            return redirect("/settings", error=f"Couldn't open the folder. It's at: {path}")
        return redirect("/settings")

    @app.post("/settings/move/browse")
    def move_browse():
        picked = folder_picker(str(S().data_path.parent))
        if not picked:
            return redirect("/settings#folder", error="No folder chosen.")
        return redirect(f"/settings?move_to={quote(picked)}#folder")

    @app.post("/settings/move")
    async def move_folder(request: Request):
        form = await request.form()
        try:
            dest = prepare_art_folder(str(form.get("folder", "")))
        except (ValueError, OSError) as e:
            return redirect("/settings#folder", error=str(e))
        src = S().data_path
        if dest.resolve() == src.resolve():
            return redirect("/settings#folder", error="That's already your art folder.")
        if (dest / DATA_FILE).exists():
            return redirect("/settings#folder", error="That folder already has Art Lister data in it. Choose an empty folder.")
        if (src / DATA_FILE).exists():
            shutil.copy2(src / DATA_FILE, dest / DATA_FILE)
        if (src / PHOTOS_DIR).is_dir():
            shutil.copytree(src / PHOTOS_DIR, dest / PHOTOS_DIR, dirs_exist_ok=True)
        S().art_folder = str(dest)
        save_settings(S())
        app.state.store = None
        return redirect("/settings#folder",
                        msg=f"Moved. Your old folder ({src}) is still there; delete it once you've checked everything looks right.")

    # ---- Data feed for the browser extension ----
    def site_summary(art: Artwork) -> dict:
        return {p.key: {"status": art.platform_status(p.key), "link": getattr(art, p.link_field)} for p in PLATFORMS}

    @app.get("/api/status")
    def api_status():
        return {"ok": True, "app": "art-lister", "version": __version__, "set_up": S().is_set_up}

    @app.get("/api/artworks")
    def api_artworks():
        arts = sorted(store().list(), key=lambda a: a.updated_at or a.created_at, reverse=True)
        return {"artworks": [{
            "id": a.id, "title": a.title, "size": a.size_text, "price": a.price, "status": a.status,
            "thumb": f"/photos/{a.id}/thumbs/{a.photos[0]}" if a.photos else None,
            "sites": site_summary(a),
        } for a in arts]}

    @app.get("/api/artworks/{art_id}/listing/{site}")
    def api_listing(art_id: str, site: str):
        art = store().get(art_id)
        if not art:
            return JSONResponse({"error": "Artwork not found."}, status_code=404)
        if site not in PLATFORM_BY_KEY:
            return JSONResponse({"error": "Unknown site."}, status_code=404)
        data = listing_for(art, site, S().artist_name)
        data["photos"] = [{"name": n, "url": f"/photos/{art.id}/{n}"} for n in art.photos]
        data["missing"] = [i.message for i in issues_for(art, site) if i.level == "error"]
        data["site_status"] = site_summary(art)[site]
        return data

    @app.post("/api/artworks/{art_id}/sites/{site}")
    async def api_set_site(request: Request, art_id: str, site: str):
        art = store().get(art_id)
        if not art:
            return JSONResponse({"error": "Artwork not found."}, status_code=404)
        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"error": "Send JSON."}, status_code=400)
        err = set_site(art, site, str(body.get("status", "")), str(body.get("link", "")))
        if err:
            return JSONResponse({"error": err}, status_code=400)
        return {"ok": True, "sites": site_summary(art)}

    @app.get("/healthz")
    def healthz():
        return {"ok": True, "version": __version__}

    return app
