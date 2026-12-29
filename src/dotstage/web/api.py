"""REST API, live preview websocket and the static Svelte UI."""

from __future__ import annotations

import asyncio
import logging
import os
import struct
import time
from importlib.resources import files
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fastapi import (
    Depends,
    FastAPI,
    HTTPException,
    Request,
    Response,
    WebSocket,
    WebSocketException,
)
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.requests import HTTPConnection

from .. import __version__, config
from .auth import COOKIE, OLD_COOKIE, Sessions, hash_password, verify_password
from .routes import library, scenes, services, system, variables

if TYPE_CHECKING:
    from ..app import App

log = logging.getLogger(__name__)

MAX_ANON_BODY = 1024 * 1024  # without a login: login, setup and webhooks only need a little
PREVIEW_FPS = 15
LOGIN_TRIES, LOGIN_WINDOW = 5, 300  # failed logins per client IP within that many seconds, then 429


class Password(BaseModel):
    password: str


class PasswordChange(BaseModel):
    old: str
    new: str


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
        upcoming = scenes.upcoming(time.monotonic())
        if logged_in(request.cookies):
            now = time.localtime()  # not for everyone: the times give away the place
            extra["sun"] = {k: config.clock_time(k, now) for k in ("sunrise", "sunset")}
            names = {i: s.name or i for i, s in scenes.scenes.copy().items()}
            extra["current_name"] = names.get(scenes.current_id())
            extra["next_name"] = names.get(upcoming["next"])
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
            **upcoming,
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

    # --- everything else, by area (dotstage.web.routes) ------------------------------------
    for area in (scenes, services, library, system):
        api.include_router(area.router(app, auth))
    api.include_router(variables.router(app, auth, logged_in))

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
