"""Services: settings, sign-ins and their data."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, SecretStr, ValidationError

from ... import auth_oauth as oauth
from ... import config
from ...services import dump_with_secrets, service_from_dict
from . import bad_request

if TYPE_CHECKING:
    from ...app import App

MASK = "**********"  # how pydantic serializes SecretStr


class RedirectUrl(BaseModel):
    url: str


class NewId(BaseModel):
    id: str


def router(app: App, auth: list[Any]) -> APIRouter:
    api = APIRouter(dependencies=auth)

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

    @api.get("/api/services")
    async def list_services() -> list[dict[str, Any]]:
        return [_service_json(s) for s in app.services.services.values()]

    @api.put("/api/services/{service_id}")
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

    @api.post("/api/services/{service_id}/rename")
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

    @api.delete("/api/services/{service_id}")
    async def delete_service(service_id: str) -> dict[str, bool]:
        app.services.delete(service_id)
        return {"ok": True}

    @api.post("/api/services/{service_id}/refresh")
    async def refresh_service(service_id: str) -> dict[str, bool]:
        if not _service(service_id).enabled:
            raise HTTPException(400, "the service is off")
        await app.services.refresh(service_id)
        return {"ok": True}

    @api.post("/api/services/{service_id}/oauth/start")
    async def oauth_start(service_id: str) -> dict[str, str]:
        svc = _service(service_id)
        if not svc.oauth:
            raise HTTPException(400, "service does not use OAuth")
        try:
            return {"url": oauth.start(svc)}
        except ValueError as exc:
            raise bad_request(exc) from exc

    @api.post("/api/services/{service_id}/oauth/finish")
    async def oauth_finish(service_id: str, body: RedirectUrl) -> dict[str, bool]:
        svc = _service(service_id)
        try:
            await oauth.finish(svc, app.secrets, body.url)
        except (ValueError, KeyError, OSError) as exc:
            raise bad_request(exc) from exc
        await app.services.refresh(service_id)
        return {"ok": True}

    @api.post("/api/services/{service_id}/oauth/disconnect")
    async def oauth_disconnect(service_id: str) -> dict[str, bool]:
        oauth.disconnect(_service(service_id), app.secrets)
        return {"ok": True}

    @api.get("/api/data")
    async def data() -> dict[str, Any]:
        return dict(app.ctx.data)

    return api
