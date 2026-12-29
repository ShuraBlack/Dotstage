"""Notifications, variables and global values. Webhooks may send the first two with a token."""

from __future__ import annotations

import asyncio
import hmac
import re
import time
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, HTTPException, Request

from ... import config
from ...notifications import Notification

if TYPE_CHECKING:
    from ...app import App

MAX_VARS = 100
_RELATIVE = re.compile(r"^\+(\d+(?:\.\d+)?)([smhd])$")


def var_value(value: str | float | bool, now: float) -> str | float | bool:
    """"+90s", "+25m", "+2h", "+1d" -> Unix time that far from now; anything else unchanged."""
    m = _RELATIVE.match(value) if isinstance(value, str) else None
    if not m:
        return value
    return round(now + float(m.group(1)) * {"s": 1, "m": 60, "h": 3600, "d": 86400}[m.group(2)])


def router(app: App, auth: list[Any], logged_in: Callable[[dict[str, str]], bool]) -> APIRouter:
    api = APIRouter()  # no login for all: notify and vars also take the token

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

    return api
