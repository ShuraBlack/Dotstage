"""REST API, live preview websocket and the static Svelte UI."""

from __future__ import annotations

import asyncio
import hmac
import io
import json
import logging
import os
import re
import struct
import tempfile
import time
from functools import cache
from importlib.resources import files
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fastapi import (
    Depends,
    FastAPI,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    WebSocket,
    WebSocketException,
)
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel, Field, SecretStr, ValidationError, field_validator
from starlette.background import BackgroundTask
from starlette.requests import HTTPConnection

from .. import __version__, backup, config, screens, sysinfo, transfer, updater
from .. import auth_oauth as oauth
from ..assets import KINDS, check_name
from ..editor import element_bounds, render_png
from ..i18n import LANGS
from ..nodes import REGISTRY
from ..nodes.decor import ICONS, icon_mask, is_icon, lucide_names
from ..notifications import Notification
from ..scenes import SCREENS, Playlist, check_id
from ..services import SERVICE_TYPES, dump_with_secrets, service_from_dict
from ..transitions import TRANSITIONS
from ..wifi import WifiError
from .auth import COOKIE, OLD_COOKIE, Sessions, hash_password, verify_password

MAX_VARS = 100
_RELATIVE = re.compile(r"^\+(\d+(?:\.\d+)?)([smhd])$")


def var_value(value: str | float | bool, now: float) -> str | float | bool:
    """"+90s", "+25m", "+2h", "+1d" -> Unix time that far from now; anything else unchanged."""
    m = _RELATIVE.match(value) if isinstance(value, str) else None
    if not m:
        return value
    return round(now + float(m.group(1)) * {"s": 1, "m": 60, "h": 3600, "d": 86400}[m.group(2)])

if TYPE_CHECKING:
    from ..app import App

log = logging.getLogger(__name__)

MAX_UPLOAD = 10 * 1024 * 1024
MAX_VIDEO = 300 * 1024 * 1024
MAX_IMPORT = 2 * 1024 * 1024 * 1024  # a whole setup with videos
MAX_ANON_BODY = 1024 * 1024  # without a login: login, setup and webhooks only need a little
PREVIEW_FPS = 15
LOGIN_TRIES, LOGIN_WINDOW = 5, 300  # failed logins per client IP within that many seconds, then 429
MASK = "**********"  # how pydantic serializes SecretStr
RESTART_KEYS = {"backend", "fps", "matrix", "web_host", "web_port", "https", "https_port", "https_cert", "https_key"}


class Password(BaseModel):
    password: str


class PasswordChange(BaseModel):
    old: str
    new: str


class RedirectUrl(BaseModel):
    url: str


class PlaylistImport(Playlist):
    scenes: dict[str, dict[str, Any]] = {}


class NewId(BaseModel):
    id: str


class Brightness(BaseModel):
    value: int


class ScheduleSwitch(BaseModel):
    on: bool


class WifiNetwork(BaseModel):
    ssid: str = Field(min_length=1, max_length=32)
    password: str = Field("", pattern=r"^$|^[ -~]{8,63}$", description="WPA2: 8-63 characters; empty = open")
    connect: bool = True

    @field_validator("ssid")
    @classmethod
    def _ssid_bytes(cls, v: str) -> str:
        if len(v.encode()) > 32:
            raise ValueError("network names have at most 32 bytes")
        return v


class AnonBodyLimit:
    """Caps request bodies of clients without a login. FastAPI reads a body before the route's checks
    run, so without this anyone in the network could fill the Pi's memory before getting the 401."""

    def __init__(self, app, logged_in):
        self.app, self.logged_in = app, logged_in

    async def __call__(self, scope, receive, send):
        conn = HTTPConnection(scope) if scope["type"] == "http" else None
        if conn is None or self.logged_in(conn.cookies):
            return await self.app(scope, receive, send)
        if int(conn.headers.get("content-length") or 0) > MAX_ANON_BODY:
            return await PlainTextResponse("request too large", 413)(scope, receive, send)
        seen = 0

        async def limited():  # chunked bodies have no length up front
            nonlocal seen
            message = await receive()
            seen += len(message.get("body", b""))
            if seen > MAX_ANON_BODY:
                raise HTTPException(413, "request too large")
            return message

        await self.app(scope, limited, send)


def _strict(model: BaseModel) -> BaseModel:
    """Check a body FastAPI parsed again, like new input (config.STRICT): e.g. no empty time windows."""
    try:
        return type(model).model_validate(model.model_dump(), context=config.STRICT)
    except ValidationError as exc:
        raise bad_request(exc) from exc


def bad_request(exc: Exception) -> HTTPException:
    if isinstance(exc, ValidationError):
        return HTTPException(422, exc.errors(include_url=False, include_context=False))
    return HTTPException(400, str(exc))


SWAGGER = "https://cdn.jsdelivr.net/npm/swagger-ui-dist@5.36.0"  # hashes: from the npm package of this version
SWAGGER_HTML = f"""<!doctype html><html><head><title>Dotstage API</title><meta charset="utf-8">
<link rel="stylesheet" href="{SWAGGER}/swagger-ui.css" crossorigin="anonymous"
 integrity="sha384-z/AtSaOHGn5MJ5auAHXUypohywlIWLBZo1jeGmhdpVIbCnFhxAH92cwdV41oyINc"></head>
<body><div id="swagger-ui"></div>
<script src="{SWAGGER}/swagger-ui-bundle.js" crossorigin="anonymous"
 integrity="sha384-fUpRgC19yPykTqzdrUbdAg8NTiu16NEKf9U12J+IJWCg8/1mEI8f2+PEIz60Wyd+"></script>
<script>SwaggerUIBundle({{url: "/api/openapi.json", dom_id: "#swagger-ui"}})</script></body></html>"""


def create_api(app: App) -> FastAPI:
    api = FastAPI(
        title="Dotstage", version=__version__, docs_url=None, openapi_url="/api/openapi.json",
        # no OpenTelemetry on a Pi; also avoids fastapi 0.165 crashing with opentelemetry-api 1.46
        telemetry={"tracing": False, "metrics": False, "logs": False},
    )
    sessions = Sessions(app.data_dir / "session.key")

    @api.get("/api/docs", include_in_schema=False)
    async def api_docs() -> HTMLResponse:
        # FastAPI's page loads "swagger-ui-dist@5" (any 5.x) on the admin UI's origin: a changed file on
        # the CDN could act as the logged-in user. Pinned, and the browser checks the hashes.
        return HTMLResponse(SWAGGER_HTML)

    def logged_in(cookies: dict[str, str]) -> bool:
        return any(sessions.valid(cookies.get(c), time.time()) for c in (COOKIE, OLD_COOKIE))

    def require_auth(conn: HTTPConnection) -> None:  # HTTP requests and WebSockets (mod routes)
        if not logged_in(conn.cookies):
            if conn.scope["type"] == "websocket":
                raise WebSocketException(code=4401)
            raise HTTPException(401, "login required")

    def set_cookie(response: Response, request: Request) -> None:
        # SameSite=Strict blocks cross-site requests (CSRF); HttpOnly keeps it from scripts;
        # Secure over HTTPS: a typed http:// address must not send it in clear text
        response.set_cookie(COOKIE, sessions.issue(time.time()), max_age=30 * 24 * 3600,
                            httponly=True, samesite="strict", secure=request.url.scheme == "https")

    auth = [Depends(require_auth)]
    api.add_middleware(AnonBodyLimit, logged_in=logged_in)
    setup_lock = asyncio.Lock()

    @api.middleware("http")
    async def to_https(request: Request, call_next):
        """With HTTPS on, browsers are sent there; /api/ stays on HTTP for webhooks and scripts."""
        port = app.https_port
        if (port and request.url.scheme == "http" and request.method in ("GET", "HEAD")
                and not request.url.path.startswith("/api/")):
            host = request.url.hostname or ""
            host = f"[{host}]" if ":" in host else host
            url = request.url.replace(scheme="https", netloc=host if port == 443 else f"{host}:{port}")
            return RedirectResponse(str(url), status_code=307)
        return await call_next(request)

    @api.get("/api/tls/ca.crt")
    async def tls_ca() -> FileResponse:
        """Dotstage's CA certificate (public), to install on phones and PCs so they trust HTTPS."""
        path = app.data_dir / "tls" / "ca.crt"
        if not path.is_file():
            raise HTTPException(404, "no certificate yet: turn on HTTPS and restart")
        return FileResponse(path, media_type="application/x-x509-ca-cert", filename="dotstage-ca.crt")

    # --- auth ------------------------------------------------------------------
    @api.get("/api/status")
    async def status(request: Request) -> dict[str, Any]:
        scenes, extra = app.scenes, {}
        if logged_in(request.cookies):
            now = time.localtime()  # not for everyone: the times give away the place
            extra["sun"] = {k: config.clock_time(k, now) for k in ("sunrise", "sunset")}
            app.web_seen = time.monotonic()  # the UI polls this every 3 s while its tab is visible
        return {
            "version": __version__,
            "setup_needed": not app.settings.password_hash,
            "logged_in": logged_in(request.cookies),
            "display": {"backend": app.display.name, "width": app.display.width,
                        "height": app.display.height, "brightness": app.display.brightness},
            "current": scenes.current_id(),
            "pinned": scenes.pinned,
            "live_edit": app.engine.live is not None,
            "playlist": scenes.playlist.name or scenes.active,
            "playlist_id": scenes.active,
            **scenes.upcoming(time.monotonic()),
            "restart_required": app.restart_required,
            "schedule_on": app.settings.schedule_on,
            **extra,
        }

    @api.post("/api/setup")
    async def setup(body: Password, request: Request, response: Response) -> dict[str, bool]:
        async with setup_lock:  # hashing awaits: a second request must not get past the check meanwhile
            if app.settings.password_hash:
                raise HTTPException(409, "password already set")
            await _set_password(body.password)
        set_cookie(response, request)
        return {"ok": True}

    attempts: dict[str, list[float]] = {}  # client IP -> times of recent failed (or running) logins

    @api.post("/api/login")
    async def login(body: Password, request: Request, response: Response) -> dict[str, bool]:
        ip, now = request.client.host if request.client else "", time.monotonic()
        recent = [t for t in attempts.get(ip, []) if now - t < LOGIN_WINDOW]
        if len(recent) >= LOGIN_TRIES:
            wait = int(LOGIN_WINDOW - (now - recent[0])) + 1
            raise HTTPException(429, f"too many failed logins, try again in {wait} s",
                                headers={"Retry-After": str(wait)})
        # counted before checking, so parallel requests can't slip past the limit
        attempts[ip] = [*recent, now]
        ok = bool(app.settings.password_hash) and await asyncio.to_thread(
            verify_password, body.password, app.settings.password_hash)
        if not ok:
            raise HTTPException(401, "wrong password")
        attempts.pop(ip, None)
        set_cookie(response, request)
        return {"ok": True}

    @api.post("/api/logout")
    async def logout(request: Request, response: Response) -> dict[str, bool]:
        for c in (COOKIE, OLD_COOKIE):
            sessions.revoke(request.cookies.get(c), time.time())
        response.delete_cookie(COOKIE)
        response.delete_cookie(OLD_COOKIE)
        return {"ok": True}

    @api.post("/api/password", dependencies=auth)
    async def change_password(body: PasswordChange, request: Request, response: Response) -> dict[str, bool]:
        if not await asyncio.to_thread(verify_password, body.old, app.settings.password_hash):
            raise HTTPException(401, "wrong password")
        await _set_password(body.new)
        sessions.rotate()  # logs out all other browsers
        set_cookie(response, request)
        return {"ok": True}

    async def _set_password(password: str) -> None:
        if len(password) < 6:
            raise HTTPException(400, "password must have at least 6 characters")
        app.settings.password_hash = await asyncio.to_thread(hash_password, password)
        config.save(app.data_dir, app.settings)

    # --- types (for schema-generated editors) ---------------------------------------
    @cache  # types only change with a restart, and building all schemas is slow
    def types_json() -> bytes:
        return json.dumps({
            "nodes": {name: cls.model_json_schema() for name, cls in sorted(REGISTRY.items())},
            "services": {name: {**cls.model_json_schema(), "x-help": cls.help}
                         for name, cls in sorted(SERVICE_TYPES.items())},
            "transitions": ["none", *sorted(TRANSITIONS)],
        }, ensure_ascii=False, separators=(",", ":")).encode()

    @api.get("/api/types", dependencies=auth)
    async def types() -> Response:
        return Response(await asyncio.to_thread(types_json), media_type="application/json")

    # --- scenes ----------------------------------------------------------------------
    @api.get("/api/scenes", dependencies=auth)
    async def list_scenes() -> dict[str, Any]:
        return {sid: s.model_dump(mode="json") for sid, s in app.scenes.scenes.items()}

    @api.get("/api/scenes/{scene_id}", dependencies=auth)
    async def get_scene(scene_id: str) -> dict[str, Any]:
        if scene_id not in app.scenes.scenes:
            raise HTTPException(404, "no such scene")
        return app.scenes.scenes[scene_id].model_dump(mode="json")

    @api.put("/api/scenes/{scene_id}", dependencies=auth)
    async def put_scene(scene_id: str, body: dict[str, Any]) -> dict[str, bool]:
        try:
            check_id(scene_id)
            scene = app.scenes.parse_dict(body)
        except (ValueError, ValidationError) as exc:
            raise bad_request(exc) from exc
        app.scenes.save(scene_id, scene)
        return {"ok": True}

    @api.delete("/api/scenes/{scene_id}", dependencies=auth)
    async def delete_scene(scene_id: str) -> dict[str, bool]:
        try:
            app.scenes.delete(scene_id)
        except ValueError as exc:
            raise bad_request(exc) from exc
        return {"ok": True}

    # --- editor: render scenes that are not on the matrix -------------------------------
    def _size() -> tuple[int, int]:
        return (app.display.width, app.display.height)

    def _parse(body: dict[str, Any]):
        try:
            return app.scenes.parse_dict(body)
        except (ValueError, ValidationError) as exc:
            raise bad_request(exc) from exc

    @api.put("/api/editor/scene", dependencies=auth)
    async def editor_scene(body: dict[str, Any], live: bool = False) -> dict[str, Any]:
        """Scene open in the editor -> live stream (WS /api/preview?source=editor) + element boxes.
        live=true: also on the matrix (live edit) until DELETE /api/editor/live or the editor closes."""
        scene = _parse(body)
        bounds = element_bounds(scene, app.ctx, _size())
        app.editor.set_scene(scene)
        if live:
            app.editor.watch()  # counts as open right away, before its stream connects
            app.engine.live = _parse(body)  # own copy: the editor thread ticks the other one
        return {"bounds": bounds}

    @api.delete("/api/editor/live", dependencies=auth)
    async def editor_live_off() -> dict[str, bool]:
        app.engine.live = None
        return {"ok": True}

    @api.post("/api/render", dependencies=auth)
    async def render(body: dict[str, Any]) -> Response:
        png = await asyncio.to_thread(render_png, _parse(body), app.ctx, _size())
        return Response(png, media_type="image/png")

    @api.get("/api/icons", dependencies=auth)
    async def icons() -> dict[str, list[str]]:
        """Names for the icon node: the pixel icons and all Lucide icons (use as "lucide:<name>")."""
        return {"pixel": list(ICONS), "lucide": list(lucide_names())}

    @api.get("/api/icons/{name}.png", dependencies=auth)
    async def icon_png(name: str, size: int = Query(24, ge=6, le=48)) -> Response:
        """White icon on transparent, for the picker."""
        if not is_icon(name):
            raise HTTPException(404, "no such icon")
        img = Image.new("RGBA", icon_mask(name, size).size, (255, 255, 255, 0))
        img.putalpha(icon_mask(name, size))
        buf = io.BytesIO()
        img.save(buf, "PNG")
        return Response(buf.getvalue(), media_type="image/png", headers={"Cache-Control": "max-age=86400"})

    @api.get("/api/scenes/{scene_id}/thumb.png", dependencies=auth)
    async def scene_thumb(scene_id: str) -> Response:
        if scene_id not in app.scenes.scenes:
            raise HTTPException(404, "no such scene")
        copy = app.scenes.parse_dict(app.scenes.scenes[scene_id].model_dump())  # never tick the live one
        png = await asyncio.to_thread(render_png, copy, app.ctx, _size())
        return Response(png, media_type="image/png", headers={"Cache-Control": "no-store"})

    @api.post("/api/scenes/{scene_id}/pin", dependencies=auth)
    async def pin_scene(scene_id: str) -> dict[str, bool]:
        try:
            app.scenes.pin(scene_id)
        except KeyError as exc:
            raise HTTPException(404, "no such scene") from exc
        return {"ok": True}

    @api.post("/api/unpin", dependencies=auth)
    async def unpin() -> dict[str, bool]:
        app.scenes.pin(None)
        return {"ok": True}

    @api.get("/api/playlist", dependencies=auth)
    async def get_playlist() -> Playlist:
        return app.scenes.playlist

    @api.put("/api/playlist", dependencies=auth)
    async def put_playlist(body: Playlist) -> dict[str, bool]:
        app.scenes.save_playlist(_strict(body))
        return {"ok": True}

    # several playlists, one active
    def _playlist(pid: str) -> Playlist:
        if pid not in app.scenes.playlists:
            raise HTTPException(404, "unknown playlist")
        return app.scenes.playlists[pid]

    @api.get("/api/playlists", dependencies=auth)
    async def list_playlists() -> dict[str, Any]:
        return {"active": app.scenes.active, "playlists": [
            {"id": pid, "name": p.name or pid, "count": len(p.items), "timed": bool(p.windows)} for pid, p in app.scenes.playlists.items()]}

    @api.get("/api/playlists/{pid}", dependencies=auth)
    async def get_playlist_by_id(pid: str) -> Playlist:
        return _playlist(pid)

    @api.put("/api/playlists/{pid}", dependencies=auth)
    async def put_playlist_by_id(pid: str, body: Playlist) -> dict[str, bool]:
        try:
            app.scenes.save_playlist(_strict(body), pid)
        except ValueError as exc:
            raise bad_request(exc) from exc
        return {"ok": True}

    @api.delete("/api/playlists/{pid}", dependencies=auth)
    async def delete_playlist(pid: str) -> dict[str, bool]:
        _playlist(pid)
        try:
            app.scenes.delete_playlist(pid)
        except ValueError as exc:
            raise bad_request(exc) from exc
        return {"ok": True}

    @api.post("/api/playlists/{pid}/activate", dependencies=auth)
    async def activate_playlist(pid: str) -> dict[str, bool]:
        _playlist(pid)
        app.scenes.select_playlist(pid)
        return {"ok": True}

    @api.get("/api/playlists/{pid}/export", dependencies=auth)
    async def export_playlist(pid: str) -> dict[str, Any]:
        """The playlist with the scenes it uses, so it can be imported on another Dotstage."""
        p = _playlist(pid)
        used = {i.scene for i in p.items} or set(app.scenes.scenes)  # empty list = all scenes
        return {"dotstage_playlist": 1, **p.model_dump(mode="json"), "name": p.name or pid, "scenes": {
            sid: s.model_dump(mode="json") for sid, s in app.scenes.scenes.items() if sid in used}}

    @api.post("/api/playlists/import", dependencies=auth)
    async def import_playlist(body: PlaylistImport) -> dict[str, Any]:
        """A new playlist from an export; its scenes are added unless one with that id exists."""
        _strict(body)
        new = {}
        for sid, data in body.scenes.items():
            if sid in app.scenes.scenes:
                continue  # never overwrite your own scene
            try:
                check_id(sid)
                new[sid] = app.scenes.parse_dict(data)
            except (ValueError, ValidationError) as exc:
                raise bad_request(ValueError(f"scene {sid!r}: {exc}")) from exc
        base = re.sub(r"[^a-z0-9]+", "-", body.name.lower()).strip("-")[:50] or "playlist"
        pid, n = base, 2
        while pid in app.scenes.playlists:
            pid, n = f"{base}-{n}", n + 1
        for sid, scene in new.items():
            app.scenes.save(sid, scene)
        app.scenes.save_playlist(Playlist(name=body.name or pid, items=body.items), pid)
        return {"id": pid, "added_scenes": sorted(new), "kept_scenes": sorted(set(body.scenes) - set(new))}

    # --- services & data ---------------------------------------------------------------
    def _service(service_id: str):
        if service_id not in app.services.services:
            raise HTTPException(404, "no such service")
        return app.services.services[service_id]

    def _service_json(svc) -> dict[str, Any]:
        out = svc.model_dump(mode="json")  # SecretStr fields come out masked
        if svc.oauth:
            out["_oauth"] = {"connected": oauth.connected(svc, app.secrets),
                             "redirect_uri": svc.oauth.redirect_uri}
        return out

    @api.get("/api/services", dependencies=auth)
    async def list_services() -> list[dict[str, Any]]:
        return [_service_json(s) for s in app.services.services.values()]

    @api.put("/api/services/{service_id}", dependencies=auth)
    async def put_service(service_id: str, body: dict[str, Any]) -> dict[str, bool]:
        body = {k: v for k, v in body.items() if not k.startswith("_")}
        old = app.services.services.get(service_id)
        if old is not None:  # the UI only sees masked secrets; keep the stored ones
            stored = dump_with_secrets(old)
            for key, value in body.items():
                if value == MASK and isinstance(getattr(old, key, None), SecretStr):
                    body[key] = stored[key]
        try:
            svc = service_from_dict({**body, "id": service_id}, config.STRICT)
            app.services.put(svc)
        except (ValueError, ValidationError) as exc:
            raise bad_request(exc) from exc
        return {"ok": True}

    # --- built-in screens you can redesign (boot, notification, update) ---------------------------
    @api.get("/api/screens", dependencies=auth)
    async def list_screens() -> list[dict[str, Any]]:
        return [{"id": s, "custom": s in app.scenes.scenes} for s in SCREENS]

    @api.post("/api/screens/{screen}", dependencies=auth)
    async def customize_screen(screen: str) -> dict[str, str]:
        """Your own scene for this screen, starting from the built-in look (kept if it exists)."""
        if screen not in SCREENS:
            raise HTTPException(404, "unknown screen")
        if screen not in app.scenes.scenes:
            size = (app.display.width, app.display.height)
            app.scenes.save(screen, app.scenes.parse_dict(screens.template(screen, size)))
        return {"id": screen}

    @api.post("/api/services/{service_id}/rename", dependencies=auth)
    async def rename_service(service_id: str, body: NewId) -> dict[str, Any]:
        """New id for a service; every scene and playlist using the old one is rewritten."""
        _service(service_id)
        if body.id != service_id:
            try:
                app.services.rename(service_id, body.id)
            except (ValueError, ValidationError) as exc:
                raise bad_request(exc) from exc
        scenes, playlists = app.scenes.rename_service(service_id, body.id)
        app.engine.redraw()
        return {"ok": True, "scenes": scenes, "playlists": playlists}

    @api.delete("/api/services/{service_id}", dependencies=auth)
    async def delete_service(service_id: str) -> dict[str, bool]:
        app.services.delete(service_id)
        return {"ok": True}

    @api.post("/api/services/{service_id}/refresh", dependencies=auth)
    async def refresh_service(service_id: str) -> dict[str, bool]:
        if not _service(service_id).enabled:
            raise HTTPException(400, "the service is off")
        await app.services.refresh(service_id)
        return {"ok": True}

    @api.post("/api/services/{service_id}/oauth/start", dependencies=auth)
    async def oauth_start(service_id: str) -> dict[str, str]:
        svc = _service(service_id)
        if not svc.oauth:
            raise HTTPException(400, "service does not use OAuth")
        try:
            return {"url": oauth.start(svc)}
        except ValueError as exc:
            raise bad_request(exc) from exc

    @api.post("/api/services/{service_id}/oauth/finish", dependencies=auth)
    async def oauth_finish(service_id: str, body: RedirectUrl) -> dict[str, bool]:
        svc = _service(service_id)
        try:
            await oauth.finish(svc, app.secrets, body.url)
        except (ValueError, KeyError, OSError) as exc:
            raise bad_request(exc) from exc
        await app.services.refresh(service_id)
        return {"ok": True}

    @api.post("/api/services/{service_id}/oauth/disconnect", dependencies=auth)
    async def oauth_disconnect(service_id: str) -> dict[str, bool]:
        oauth.disconnect(_service(service_id), app.secrets)
        return {"ok": True}

    @api.get("/api/data", dependencies=auth)
    async def data() -> dict[str, Any]:
        return dict(app.ctx.data)

    # --- webhooks: notifications and variables ---------------------------------------------
    def webhook_auth(request: Request) -> None:
        """Session cookie, or the notify token as "Authorization: Bearer <token>" / ?token=."""
        token = request.query_params.get("token") or request.headers.get(
            "authorization", "").removeprefix("Bearer ").strip()
        expected = app.settings.notify_token
        if not logged_in(request.cookies) and not (
                expected and hmac.compare_digest(token.encode(), expected.encode())):
            raise HTTPException(401, "login or notify token required")

    @api.post("/api/notify")
    async def notify(note: Notification, request: Request) -> dict[str, bool]:
        webhook_auth(request)
        app.notifications.push(note)
        return {"ok": True}

    @api.post("/api/vars")
    async def set_vars(body: dict[str, str | int | float | bool | None], request: Request) -> dict[str, Any]:
        """Set variables {name: value} -> placeholders {var.name}. "+25m" becomes the Unix time
        25 minutes from now (for timers/countdowns); null deletes a variable."""
        webhook_auth(request)
        current = {k for k in app.ctx.data if k.startswith("var.")}
        for name, value in body.items():
            if not config.VAR_NAME.fullmatch(name) or (isinstance(value, str) and len(value) > 500):
                raise HTTPException(400, f"invalid variable {name!r}")
            if value is None:
                app.ctx.data.pop(f"var.{name}", None)
            elif f"var.{name}" not in current and len(current) >= MAX_VARS:
                raise HTTPException(400, "too many variables")
            else:
                app.ctx.data[f"var.{name}"] = var_value(value, time.time())
                current.add(f"var.{name}")
        return {k.removeprefix("var."): v for k, v in app.ctx.data.items() if k.startswith("var.")}

    @api.get("/api/globals", dependencies=auth)
    async def get_globals() -> dict[str, Any]:
        return app.globals

    @api.put("/api/globals", dependencies=auth)
    async def put_globals(body: dict[str, str | int | float | bool]) -> dict[str, Any]:
        """Replace all global values {name: value} -> placeholders {global.name}."""
        if len(body) > MAX_VARS:
            raise HTTPException(400, "too many values")
        for name, value in body.items():
            if not config.VAR_NAME.fullmatch(name) or (isinstance(value, str) and len(value) > 500):
                raise HTTPException(400, f"invalid value {name!r}")
        await asyncio.to_thread(app.set_globals, body)
        app.engine.redraw()  # colors may have changed in scenes that did not
        return app.globals

    @api.get("/api/vars", dependencies=auth)
    async def get_vars() -> dict[str, Any]:
        return {k.removeprefix("var."): v for k, v in app.ctx.data.items() if k.startswith("var.")}

    @api.get("/api/notifications", dependencies=auth)
    async def notifications() -> list[dict[str, Any]]:
        return app.notifications.items

    @api.delete("/api/notifications", dependencies=auth)
    async def clear_notifications() -> dict[str, bool]:
        app.notifications.clear()
        return {"ok": True}

    # --- templates & mods ----------------------------------------------------------------
    @api.get("/api/templates", dependencies=auth)
    async def templates(lang: str = "en") -> dict[str, Any]:
        return await asyncio.to_thread(app.templates_for, _size(), lang if lang in LANGS else "en")

    thumb_lock = asyncio.Lock()  # the gallery asks for several at once: one at a time leaves the matrix its CPU

    @api.get("/api/templates/thumb.png", dependencies=auth)
    async def template_thumb(name: str, lang: str = "en") -> Response:
        def png() -> bytes | None:
            tpl = app.templates_for(_size(), lang if lang in LANGS else "en", only=name).get(name)
            return render_png(app.scenes.parse_dict(tpl), app.ctx, _size()) if tpl else None

        async with thumb_lock:
            data = await asyncio.to_thread(png)
        if data is None:
            raise HTTPException(404, "no such template")
        return Response(data, media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})

    # --- SD card and RAM (Assets and Mods pages) --------------------------------------------------
    @api.get("/api/system/storage", dependencies=auth)
    async def storage() -> dict[str, Any]:
        return await asyncio.to_thread(sysinfo.storage, app.data_dir, app.assets.root, KINDS,
                                       list(app.mods.mods.values()))

    @api.get("/api/system/memory", dependencies=auth)
    async def memory() -> dict[str, Any]:
        """Now, plus % used every 10 s over the last 15 minutes ([[unix time, %], …])."""
        return {**sysinfo.memory(), "history": list(app.ram_history)}

    @api.get("/api/system/cpu", dependencies=auth)
    async def cpu() -> dict[str, Any]:
        """Load per core every 10 s over the last 15 minutes ([[unix time, [% per core], °C or None], …])
        and the cores reserved with isolcpus."""
        return {"isolated": sysinfo.isolated_cores(), "history": list(app.cpu_history)}

    @api.get("/api/system/logs", dependencies=auth)
    async def logs(after: int = 0) -> list[dict[str, Any]]:
        """Log lines since number `after` (0 = all kept, the last 1000)."""
        return sysinfo.LOGS.since(after)

    @api.get("/api/mods", dependencies=auth)
    async def list_mods() -> list[dict[str, Any]]:
        return [
            {**m.info.model_dump(), "enabled": m.info.name not in app.mods.disabled,
             "loaded": m.loaded, "error": m.error, "removable": m.removable, "page": m.page}
            for m in list(app.mods.mods.values())  # an upload may add one meanwhile
        ]

    @api.get("/api/mods/{name}/preview", dependencies=auth)
    async def mod_preview(name: str) -> FileResponse:
        """The image named by "preview" in the mod's mod.json (the Mods page card)."""
        mod = app.mods.mods.get(name)
        path = (mod.path / mod.info.preview).resolve() if mod and mod.info.preview else None
        if path is None or not path.is_file() or not path.is_relative_to(mod.path.resolve()):
            raise HTTPException(404, "no preview")
        return FileResponse(path)

    mods_lock = asyncio.Lock()  # one after another, but off the event loop: a big mod takes seconds

    @api.post("/api/mods", dependencies=auth)
    async def upload_mod(file: UploadFile) -> dict[str, str]:
        content = await file.read(MAX_UPLOAD + 1)
        if len(content) > MAX_UPLOAD:
            raise HTTPException(413, "file too large")
        try:
            async with mods_lock:
                name = await asyncio.to_thread(app.mods.install_zip, content)
        except Exception as exc:
            raise bad_request(exc) from exc
        app.restart_required = True
        return {"name": name}

    @api.post("/api/mods/{name}/{action}", dependencies=auth)
    async def toggle_mod(name: str, action: str) -> dict[str, bool]:
        if action not in ("enable", "disable"):
            raise HTTPException(404, "unknown action")
        try:
            app.mods.set_enabled(name, action == "enable")
        except KeyError as exc:
            raise HTTPException(404, "no such mod") from exc
        app.restart_required = True
        return {"ok": True}

    @api.delete("/api/mods/{name}", dependencies=auth)
    async def delete_mod(name: str) -> dict[str, bool]:
        try:
            async with mods_lock:
                await asyncio.to_thread(app.mods.remove, name)
        except KeyError as exc:
            raise HTTPException(404, "no such mod or not removable") from exc
        app.restart_required = True
        return {"ok": True}

    # --- assets ------------------------------------------------------------------------
    def _kind(kind: str) -> str:
        if kind not in KINDS:
            raise HTTPException(404, "unknown asset kind")
        return kind

    @api.get("/api/assets/{kind}", dependencies=auth)
    async def list_assets(kind: str, builtin: bool = False) -> list[str]:
        return app.assets.files(_kind(kind), builtin)

    @api.post("/api/assets/{kind}", dependencies=auth)
    async def upload_asset(kind: str, file: UploadFile) -> dict[str, str]:
        if _kind(kind) == "videos":  # big: copy from starlette's spooled temp file in chunks
            chunks = iter(lambda: file.file.read(1024 * 1024), b"")
            try:
                await asyncio.to_thread(app.assets.save_stream, kind, file.filename or "", chunks,
                                        MAX_VIDEO)
            except ValueError as exc:
                raise bad_request(exc) from exc
            return {"name": file.filename or ""}
        content = await file.read(MAX_UPLOAD + 1)
        if len(content) > MAX_UPLOAD:
            raise HTTPException(413, "file too large")
        try:
            await asyncio.to_thread(app.assets.save, kind, file.filename or "", content)
        except Exception as exc:
            raise bad_request(exc) from exc
        return {"name": file.filename or ""}

    @api.get("/api/assets/{kind}/{name}", dependencies=auth)
    async def get_asset(kind: str, name: str) -> FileResponse:
        try:
            path = app.assets.root / _kind(kind) / check_name(kind, name)
        except ValueError as exc:
            raise bad_request(exc) from exc
        if not path.is_file():
            raise HTTPException(404, "not found")
        return FileResponse(path)

    @api.delete("/api/assets/{kind}/{name}", dependencies=auth)
    async def delete_asset(kind: str, name: str) -> dict[str, bool]:
        try:
            app.assets.delete(_kind(kind), name)
        except ValueError as exc:
            raise bad_request(exc) from exc
        return {"ok": True}

    # --- settings & system ----------------------------------------------------------------
    @api.get("/api/settings", dependencies=auth)
    async def get_settings() -> dict[str, Any]:
        return {
            "settings": app.settings.model_dump(mode="json", exclude={"password_hash", "backup_password"}),
            "schema": config.Settings.model_json_schema(),
            "restart_required": app.restart_required,
            "https": {"port": app.https_port, "error": app.https_error,
                      "own_ca": (app.data_dir / "tls" / "ca.crt").is_file()},
        }

    @api.put("/api/settings", dependencies=auth)
    async def put_settings(body: dict[str, Any]) -> dict[str, bool]:
        try:
            new = config.Settings.model_validate(
                {**body, "password_hash": app.settings.password_hash,  # empty = keep the stored one
                 "backup_password": body.get("backup_password") or app.settings.backup_password},
                context=config.STRICT)
        except ValidationError as exc:
            raise bad_request(exc) from exc
        old = app.settings.model_dump()
        config.save(app.data_dir, new)
        app.settings = new
        if new.matrix.brightness != old["matrix"]["brightness"]:
            app.display.set_brightness(new.matrix.brightness)
        changed = {k for k, v in new.model_dump().items() if old[k] != v}
        if changed & RESTART_KEYS and not (
            changed == {"matrix"} and _only_brightness(old["matrix"], new.matrix.model_dump())
        ):
            app.restart_required = True
        return {"ok": True, "restart_required": app.restart_required}

    @api.post("/api/brightness", dependencies=auth)
    async def brightness(body: Brightness) -> dict[str, bool]:
        value = max(0, min(100, body.value))
        app.display.set_brightness(value)
        app.settings.matrix.brightness = value
        config.save(app.data_dir, app.settings)
        return {"ok": True}

    @api.post("/api/schedule", dependencies=auth)
    async def schedule_switch(body: ScheduleSwitch) -> dict[str, bool]:
        """Follow the schedule (brightness and playlists by time of day) or not; applied within 2 s."""
        app.settings.schedule_on = body.on
        config.save(app.data_dir, app.settings)
        return {"ok": True}

    # --- whole setup: export / import (System) --------------------------------------------
    def _temp_zip() -> Path:
        fd, name = tempfile.mkstemp(suffix=".zip", dir=app.data_dir)  # not /tmp: may be RAM on a Pi
        os.close(fd)
        return Path(name)

    @api.get("/api/export", dependencies=auth)
    async def export_all(keys: bool = False, extras: bool = False) -> FileResponse:
        """Scenes, playlists, services (API keys only with keys=true), globals, settings, assets;
        extras=true: also location, account logins, hardware & server settings and mods."""
        path = _temp_zip()
        try:
            await asyncio.to_thread(transfer.export_zip, app, path, keys, extras)
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        return FileResponse(path, media_type="application/zip", filename=f"dotstage-{time.strftime('%Y-%m-%d')}.zip",
                            background=BackgroundTask(path.unlink, missing_ok=True))

    @api.get("/api/backups", dependencies=auth)
    async def list_backups() -> dict[str, Any]:
        return {"files": [{"name": p.name, "bytes": (st := p.stat()).st_size, "time": st.st_mtime}
                          for p in reversed(backup.files(app.data_dir))], "error": app.backup_error}

    @api.post("/api/backups", dependencies=auth)
    async def backup_now() -> dict[str, str]:
        try:
            app.backup_error = await asyncio.to_thread(backup.make, app)
        except OSError as exc:
            raise bad_request(exc) from exc
        return {"error": app.backup_error}

    @api.get("/api/backups/{name}", dependencies=auth)
    async def get_backup(name: str) -> FileResponse:
        # from the folder's listing, not built from the request: nothing the browser sends reaches the path
        path = next((p for p in backup.files(app.data_dir) if p.name == name), None)
        if path is None or not path.is_file():
            raise HTTPException(404, "no such backup")
        return FileResponse(path, media_type="application/zip", filename=name)

    @api.post("/api/import", dependencies=auth)
    async def import_all(file: UploadFile, extras: str = "") -> dict[str, Any]:
        """Apply an export: same ids are overwritten, the rest stays; returns what was skipped and why.
        extras: comma-separated parts of transfer.EXTRAS to apply too, if the file has them."""
        if (file.size or 0) > MAX_IMPORT:
            raise HTTPException(413, "file too large")
        try:  # straight from starlette's temporary file
            report = await asyncio.to_thread(transfer.import_zip, app, file.file, set(extras.split(",")))
        except ValueError as exc:
            raise bad_request(exc) from exc
        for svc in report.pop("_services"):
            try:
                app.services.put(svc)
            except Exception as exc:  # the other services still go in
                log.exception("import: service %s failed", svc.id)
                report["services"].remove(svc.id)
                report["skipped"][f"service {svc.id}"] = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
        app.restart_required = app.restart_required or report["restart_required"]
        app.engine.redraw()
        return report

    @api.post("/api/restart", dependencies=auth)
    async def restart() -> dict[str, bool]:
        app.request_restart()
        return {"ok": True}

    # --- Wi-Fi (NetworkManager, see dotstage.wifi) ---------------------------------------------
    async def nm(fn, *args):
        if not app.wifi.enabled:
            raise HTTPException(400, "Wi-Fi management needs NetworkManager (Raspberry Pi OS)")
        try:
            return await asyncio.to_thread(fn, *args)
        except WifiError as exc:
            msg = str(exc)
            if "privileges" in msg.lower() or "not authorized" in msg.lower():
                msg += " (Dotstage may not change networks yet: run the installer again with the option 'wifi')"
            raise HTTPException(400, msg) from None

    async def saved_network(name: str) -> str:
        """Only saved Wi-Fi networks, never the hotspot or a wired connection."""
        if name not in {n["name"] for n in await nm(app.wifi.nm.saved)}:
            raise HTTPException(404, "no saved Wi-Fi network with this name")
        return name

    @api.get("/api/wifi", dependencies=auth)
    async def wifi_state() -> dict[str, Any]:
        w = app.wifi
        ssid, psk = w.credentials()
        saved = await nm(w.nm.saved) if w.enabled else []
        return {"available": w.enabled, "status": w.status, "saved": saved, "error": w.error,
                "hotspot": {"ssid": ssid, "password": psk, "ip": "10.42.0.1"}}

    @api.get("/api/wifi/scan", dependencies=auth)
    async def wifi_scan() -> list[dict[str, Any]]:
        if app.wifi.status["mode"] == "hotspot":  # the chip can't scan while it is the access point
            return app.wifi.last_scan
        found = await nm(app.wifi.nm.scan)
        app.wifi.last_scan = found
        return found

    @api.post("/api/wifi", dependencies=auth)
    async def wifi_add(body: WifiNetwork) -> dict[str, bool]:
        await nm(app.wifi.nm.add, body.ssid, body.password)
        if body.connect:
            app.wifi.task = asyncio.create_task(app.wifi.connect_later(body.ssid))
        return {"ok": True}

    @api.post("/api/wifi/{name}/connect", dependencies=auth)
    async def wifi_connect(name: str) -> dict[str, bool]:
        app.wifi.task = asyncio.create_task(app.wifi.connect_later(await saved_network(name)))
        return {"ok": True}

    @api.delete("/api/wifi/{name}", dependencies=auth)
    async def wifi_delete(name: str) -> dict[str, bool]:
        await nm(app.wifi.nm.delete, await saved_network(name))
        return {"ok": True}

    # --- updates (performed by the root updater service, see dotstage.updater) -------------------
    @api.get("/api/update", dependencies=auth)
    async def update_status() -> dict[str, Any]:
        state = updater.read_state(updater.PREFIX)
        return {
            **updater.read_status(app.data_dir),
            "installed": updater.installed(),
            "running_version": __version__,
            "repo": state.get("repo", ""),
            "previous": Path(state["previous"]).name if state.get("previous") else "",
            "pending": (app.data_dir / updater.REQUEST).exists(),
            "log": updater.read_log(app.data_dir),
        }

    @api.post("/api/poweroff", dependencies=auth)
    async def poweroff() -> dict[str, bool]:
        if not updater.installed():  # the root updater service does it
            raise HTTPException(409, "shutting down needs the full install (install.sh)")
        updater.request(app.data_dir, "poweroff")
        return {"ok": True}

    @api.post("/api/update/{action}", dependencies=auth)
    async def update_action(action: str) -> dict[str, bool]:
        if not updater.installed():
            raise HTTPException(409, "updater not installed (install.sh sets it up)")
        try:
            updater.request(app.data_dir, action)
        except ValueError as exc:
            raise HTTPException(404, "unknown action") from exc
        return {"ok": True}

    # --- live preview -----------------------------------------------------------------------
    @api.websocket("/api/preview")
    async def preview(ws: WebSocket) -> None:
        if not logged_in(ws.cookies):
            await ws.close(code=4401)
            return
        await ws.accept()
        editor = ws.query_params.get("source") == "editor"
        last = -1
        # the browser sends nothing: this only returns when it goes away. Sending alone would never
        # notice while the picture stands still, and the editor's live edit would stay on the matrix.
        gone = asyncio.create_task(ws.receive())
        try:
            while not gone.done():
                source = app.editor if editor else app.engine
                if editor:
                    app.editor.watch()
                if source.frame_id != last:
                    last = source.frame_id
                    frame = source.frame
                    # 4-byte header (width, height as uint16 LE) + raw RGB bytes
                    await ws.send_bytes(struct.pack("<HH", *frame.size) + frame.tobytes())
                await asyncio.sleep(1 / PREVIEW_FPS)
        except Exception:  # noqa: BLE001 - client went away
            return
        finally:
            gone.cancel()

    # --- mods: own routes and web pages ------------------------------------------------------------
    @api.get("/ext/page.js", include_in_schema=False)
    async def page_js() -> FileResponse:
        # shared by the mods' pages; always checked for changes, so it fits them after an update
        return FileResponse(Path(__file__).with_name("page.js"), headers={"Cache-Control": "no-cache"})

    for mod in app.mods.mods.values():
        if not mod.loaded:
            continue
        if mod.router is not None:
            api.include_router(mod.router, prefix=f"/api/ext/{mod.info.name}", dependencies=auth)
        if mod.page:
            api.mount(mod.page.rstrip("/"), StaticFiles(directory=mod.path / "web", html=True),
                      name=f"ext-{mod.info.name}")

    # --- static UI ------------------------------------------------------------------------------
    dist = Path(str(files("dotstage") / "web" / "dist"))
    if (dist / "index.html").exists():
        api.mount("/assets", StaticFiles(directory=dist / "assets"), name="ui-assets")
        root = os.path.realpath(dist)

        @api.get("/{path:path}", include_in_schema=False)
        async def spa(path: str) -> FileResponse:
            if path.split("/")[0] == "api":  # a script with a typo must not take the page for an answer
                raise HTTPException(404, "not found")
            # realpath + startswith before any file access: the containment check CodeQL recognises
            target = os.path.realpath(os.path.join(root, path))
            if target.startswith(root + os.sep) and os.path.isfile(target):
                return FileResponse(target)
            return FileResponse(dist / "index.html")  # client-side routing
    else:

        @api.get("/", include_in_schema=False)
        async def no_ui() -> HTMLResponse:
            return HTMLResponse("<h1>Dotstage</h1><p>Web UI not built. API docs: "
                                "<a href='/api/docs'>/api/docs</a></p>")

    return api


def _only_brightness(old: dict[str, Any], new: dict[str, Any]) -> bool:
    return {k for k in new if old.get(k) != new[k]} <= {"brightness"}
