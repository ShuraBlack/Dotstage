"""Services fetch data in the asyncio loop and publish it as flat keys "<id>.<field>".

Nodes read those keys via placeholders, e.g. {weather.temp}. Services must never block:
use `await get_json(...)` or `asyncio.to_thread` for slow work.
"""

from __future__ import annotations

import asyncio
import http.client
import json
import logging
import ssl
import time
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, SecretStr

from .. import __version__
from ..config import load_json, write_atomic
from ..scenes import SCENE_ID

log = logging.getLogger(__name__)

SERVICE_TYPES: dict[str, type[Service]] = {}
MAX_RESPONSE = 2 * 1024 * 1024  # keep a 1 GB Pi safe from huge responses
RETRY = 30  # seconds until the first retry after a failed fetch, doubled each time up to the interval
RESERVED = ("var", "global", "notify", "wifi")  # key prefixes of Dotstage's own values, no service ids
TOTAL = 3  # a whole request may take this many times its timeout


def register_service(type_name: str):
    def deco(cls: type[Service]) -> type[Service]:
        old = SERVICE_TYPES.get(type_name)
        if old is not None and old.__module__ != cls.__module__:  # same module = mod reloaded
            raise ValueError(f"service type {type_name!r} already registered")
        cls.type_name = type_name
        SERVICE_TYPES[type_name] = cls
        return cls

    return deco


# latitude/longitude from the settings; the app points this at its live settings
home_location: Callable[[], tuple[float, float]] = lambda: (52.52, 13.41)


class Service(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type_name: ClassVar[str] = ""
    oauth: ClassVar[Any] = None  # OAuth2PKCE config, see dotstage.auth_oauth
    # Shown in the web UI when creating/editing the service: a string or {"en": ..., "de": ...}.
    # Small Markdown subset: paragraphs, "- " lists, **bold**, `code`, [links](https://...).
    help: ClassVar[str | dict[str, str]] = ""
    type: str = ""
    id: str = Field(pattern=SCENE_ID.pattern, description="prefix of the data keys")
    enabled: bool = True
    interval: float = Field(60, ge=1, description="seconds between fetches")

    _secrets: Any = PrivateAttr(None)  # SecretStore, set by the ServiceManager

    def model_post_init(self, _ctx: Any) -> None:
        if not self.type:
            self.type = self.type_name
        elif self.type != self.type_name:
            raise ValueError(f"type {self.type!r} does not match class {type(self).__name__}")

    async def fetch(self) -> dict[str, Any]:
        """Return the current values; keys become "<id>.<key>"."""
        return {}

    def renamed_refs(self, old: str, new: str) -> dict[str, Any]:
        """Fields to change when the service `old` gets the id `new`; for services that name others."""
        return {}

    def place(self) -> tuple[float, float]:
        """The service's own latitude/longitude, or the location from the settings if they are empty."""
        lat, lon = getattr(self, "latitude", None), getattr(self, "longitude", None)
        return (lat, lon) if lat is not None and lon is not None else home_location()


def retry_delay(svc: Service, failures: int) -> float:
    """Seconds until the next fetch after this many failures in a row: soon, but never sooner than the
    shortest interval the service type allows (the limits of free APIs)."""
    shortest = next((m.ge for m in type(svc).model_fields["interval"].metadata if hasattr(m, "ge")), 0)
    return min(svc.interval, max(shortest, RETRY * 2 ** min(failures - 1, 20)))


def service_from_dict(data: dict[str, Any], context: dict | None = None) -> Service:
    try:
        cls = SERVICE_TYPES[data["type"]]
    except KeyError:
        raise ValueError(f"unknown service type {data.get('type')!r}") from None
    return cls.model_validate(data, context=context)


# for verify=False: self-signed certificates of devices on the LAN (Proxmox, Pi-hole, OctoPi ...)
_UNVERIFIED = ssl.create_default_context()
_UNVERIFIED.check_hostname = False
_UNVERIFIED.verify_mode = ssl.CERT_NONE


class _KeepCredentialsHome(urllib.request.HTTPRedirectHandler):
    """urllib passes every header on when redirected, also to another host or from https to http:
    API keys and tokens would go along."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        old, to = urllib.parse.urlsplit(req.full_url), urllib.parse.urlsplit(newurl)
        if new is not None and (to.netloc != old.netloc or (old.scheme == "https" and to.scheme != "https")):
            new.headers = {k: v for k, v in new.headers.items() if k == "User-agent"}
        return new


_OPENERS = {verify: urllib.request.build_opener(
    urllib.request.HTTPSHandler(context=None if verify else _UNVERIFIED), _KeepCredentialsHome)
    for verify in (True, False)}


def _get(url: str, headers: dict[str, str], timeout: float, data: bytes | None = None,
         limit: int = MAX_RESPONSE, verify: bool = True) -> bytes:
    # errors name only the host: the rest of a URL may hold keys, and they end up in the log and the UI
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https"):  # no file:// from an API's answer
        raise ValueError(f"not an http(s) URL: {parts.scheme or '?'}://…")
    host = parts.hostname
    req = urllib.request.Request(
        url, data=data, headers={"User-Agent": f"Dotstage/{__version__}", **headers})
    deadline = time.monotonic() + TOTAL * timeout  # timeout alone is per read: a trickling server never ends
    body = bytearray()
    try:
        resp = _OPENERS[verify].open(req, timeout=timeout)
    except http.client.InvalidURL:  # quotes the whole path
        raise ValueError(f"invalid URL for {host}: spaces or control characters") from None
    with resp:
        while len(body) <= limit and (chunk := resp.read1(65536)):
            body += chunk
            if time.monotonic() > deadline:
                raise TimeoutError(f"{host} took longer than {TOTAL * timeout:g} s")
    if len(body) > limit:
        raise ValueError(f"response from {host} is larger than {limit} bytes")
    return bytes(body)


async def _threaded(url: str, headers: dict[str, str], timeout: float, data: bytes | None,
                    limit: int, verify: bool) -> bytes:
    # shortcut: a server that trickles its headers keeps the thread until it gives up; only the
    # service moves on. Add a socket watchdog if that ever shows up for real.
    return await asyncio.wait_for(asyncio.to_thread(_get, url, headers, timeout, data, limit, verify),
                                  TOTAL * timeout + 5)


async def get_json(url: str, headers: dict[str, str] | None = None, timeout: float = 10,
                   verify: bool = True) -> Any:
    """GET and parse JSON; None for an empty body (e.g. HTTP 204). verify=False accepts any TLS
    certificate (only behind a user's "Verify TLS" switch)."""
    body = await _threaded(url, headers or {}, timeout, None, MAX_RESPONSE, verify)
    return json.loads(body) if body.strip() else None


async def get_bytes(url: str, headers: dict[str, str] | None = None, timeout: float = 10,
                    limit: int = MAX_RESPONSE, verify: bool = True) -> bytes:
    """GET raw bytes; limit = maximum size (raise it only for sources that need it)."""
    return await _threaded(url, headers or {}, timeout, None, limit, verify)


async def post_bytes(url: str, data: bytes, headers: dict[str, str] | None = None, timeout: float = 10,
                     limit: int = MAX_RESPONSE, verify: bool = True) -> bytes:
    """POST raw bytes (their Content-Type goes into headers), returns the raw answer."""
    return await _threaded(url, headers or {}, timeout, data, limit, verify)


async def post_form(url: str, data: dict[str, str], headers: dict[str, str] | None = None,
                    timeout: float = 10, verify: bool = True) -> Any:
    hdrs = {"Content-Type": "application/x-www-form-urlencoded", **(headers or {})}
    return json.loads(await post_bytes(url, urllib.parse.urlencode(data).encode(), hdrs, timeout, verify=verify))


async def post_json(url: str, data: Any, headers: dict[str, str] | None = None,
                    timeout: float = 10, verify: bool = True) -> Any:
    hdrs = {"Content-Type": "application/json", **(headers or {})}
    return json.loads(await post_bytes(url, json.dumps(data).encode(), hdrs, timeout, verify=verify))


def dump_with_secrets(svc: Service) -> dict[str, Any]:
    """JSON dict for services.json; SecretStr fields keep their real value (the API masks them)."""
    out = svc.model_dump(mode="json")
    for name in type(svc).model_fields:
        value = getattr(svc, name)
        if isinstance(value, SecretStr):
            out[name] = value.get_secret_value()
    return out


def pick(data: Any, path: str) -> Any:
    """'current.temperature_2m' or 'items.0.name' -> value, None if missing."""
    for part in path.split("."):
        if isinstance(data, list) and part.isdigit() and int(part) < len(data):
            data = data[int(part)]
        elif isinstance(data, dict) and part in data:
            data = data[part]
        else:
            return None
    return data


class ServiceManager:
    """Owns <data>/services.json and one asyncio task per enabled service."""

    def __init__(self, data_dir: Path, data: dict[str, Any], secrets: Any = None):
        self.path = data_dir / "services.json"
        self.data = data
        self.secrets = secrets
        self.services: dict[str, Service] = {}
        self._tasks: dict[str, asyncio.Task] = {}
        self.paused = False  # display off: no fetching
        # configs that can't load now (their mod is off or broken): saved along, so they come back with it
        self._unloaded: list[dict[str, Any]] = []
        for item in load_json(self.path, []):
            if not isinstance(item, dict):
                continue
            try:
                svc = service_from_dict(item)
                svc._secrets = secrets
                self.services[svc.id] = svc
            except Exception:
                log.exception("skipping broken service config %r", item.get("id"))
                self._unloaded.append(item)

    def start(self) -> None:
        for svc in self.services.values():
            self._start(svc)

    async def stop(self) -> None:
        for sid in list(self._tasks):
            await self._stop(sid)

    async def pause(self) -> None:
        self.paused = True
        await self.stop()

    def resume(self) -> None:
        """Restart every loop. Each fetches once its interval since the last fetch is over: turning
        the display off and on must not get around minimum intervals or daily API budgets."""
        self.paused = False
        now = time.time()
        for svc in self.services.values():
            last = self.data.get((getattr(svc, "replaces", "") or svc.id) + "._updated")
            self._start(svc, last + svc.interval - now if isinstance(last, (int, float)) else 0)

    def put(self, svc: Service) -> None:
        """Add or replace a service (web thread runs in the same event loop)."""
        old = self.services.get(svc.id)
        if old is None:
            self._check_new_id(svc.id)
        self._stop_nowait(svc.id)
        svc._secrets = self.secrets
        self._forget_unloaded(svc.id)
        self.services = {**self.services, svc.id: svc}
        self._save()
        self._start(svc)
        self._wake(getattr(old, "replaces", ""))

    def _check_new_id(self, sid: str) -> None:
        if sid in RESERVED:
            raise ValueError(f"the id {sid!r} is reserved for Dotstage's own values")

    def rename(self, old: str, new: str) -> None:
        """Same service under a new id; its data, its OAuth login and other services' references move along."""
        svc = self.services[old]
        self._check_new_id(new)
        if new in self.services or any(i.get("id") == new for i in self._unloaded):
            raise ValueError(f"a service with the id {new!r} exists already")
        service_from_dict({**dump_with_secrets(svc), "id": new})  # validates the id
        changed = {}  # by their id until now
        for sid, s in self.services.items():
            if (fields := s.renamed_refs(old, new)) or sid == old:
                changed[sid] = service_from_dict({**dump_with_secrets(s), **fields, "id": new if sid == old else sid})
                changed[sid]._secrets = self.secrets
                self._stop_nowait(sid)
        self.services = {s.id: s for s in (changed.get(k, v) for k, v in self.services.items())}
        self._save()
        for key in [k for k in self.data if k.startswith(old + ".")]:
            self.data[new + key[len(old):]] = self.data.pop(key)
        if self.secrets and (login := self.secrets.get(f"oauth:{old}")) is not None:
            self.secrets.set(f"oauth:{new}", login)
            self.secrets.delete(f"oauth:{old}")
        for s in changed.values():
            self._start(s)

    def delete(self, sid: str) -> None:
        old = self.services.get(sid)
        self._stop_nowait(sid)
        self._forget_unloaded(sid)
        self.services = {k: v for k, v in self.services.items() if k != sid}
        self._save()
        for key in [k for k in self.data if k.startswith(sid + ".")]:
            self.data.pop(key, None)
        if self.secrets:
            self.secrets.delete(f"oauth:{sid}")
        self._wake(getattr(old, "replaces", ""))

    async def refresh(self, sid: str) -> None:
        if self.services[sid].enabled:  # off: MQTT would connect, test data overwrite real values
            await self._fetch_once(self.services[sid])

    def _forget_unloaded(self, sid: str) -> None:
        self._unloaded = [i for i in self._unloaded if i.get("id") != sid]

    def _save(self) -> None:
        items = [dump_with_secrets(s) for s in self.services.values()] + self._unloaded
        write_atomic(self.path, json.dumps(items, indent=2).encode(), 0o600)

    def _start(self, svc: Service, delay: float = 0) -> None:
        if svc.enabled and not self.paused:
            self._tasks[svc.id] = asyncio.create_task(self._loop(svc, delay), name=f"service-{svc.id}")

    def _wake(self, sid: str) -> None:
        """Fetch a service now (e.g. its test stand-in was changed or removed: real values back)."""
        if sid in self.services:
            self._stop_nowait(sid)
            self._start(self.services[sid])

    def _replaced(self, sid: str) -> bool:
        return any(s.enabled and getattr(s, "replaces", "") == sid for s in self.services.values())

    def _stop_nowait(self, sid: str) -> None:
        task = self._tasks.pop(sid, None)
        if task:
            task.cancel()

    async def _stop(self, sid: str) -> None:
        task = self._tasks.pop(sid, None)
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def _fetch_once(self, svc: Service) -> bool:
        """False if the fetch failed."""
        stand_in = getattr(svc, "replaces", "")  # test data written over another service's values
        if not stand_in and self._replaced(svc.id):
            return True
        prefix = (stand_in or svc.id) + "."
        try:
            fetched = await svc.fetch()
            if self.services.get(svc.id) is not svc:  # deleted, renamed or edited meanwhile
                return True
            values = {prefix + k: v for k, v in fetched.items()}
            keep = (prefix + "_error", prefix + "_updated", prefix + "_stale")
            stale = [] if stand_in else [  # a stand-in overrides single values and keeps the rest
                k for k in self.data if k.startswith(prefix) and k not in values and k not in keep]
            for key in stale:
                self.data.pop(key, None)  # no longer reported (e.g. an option was removed): no stale values
            self.data.update(values)
            self.data[prefix + "_error"] = ""
            self.data[prefix + "_updated"] = time.time()
            self.data[prefix + "_stale"] = False
            return True
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - shown in the UI via <id>._error
            if self.services.get(svc.id) is not svc:
                return True
            log.warning("service %s failed: %s", svc.id, exc)
            self.data[prefix + "_error"] = str(exc) or type(exc).__name__
            # for conditions in scenes; a single failed fetch doesn't count yet
            age = time.time() - self.data.get(prefix + "_updated", 0)
            self.data[prefix + "_stale"] = age > 2 * max(svc.interval, RETRY)
            return False

    async def _loop(self, svc: Service, delay: float = 0) -> None:
        if delay > 0:
            await asyncio.sleep(delay)
        failures = 0
        while True:
            failures = 0 if await self._fetch_once(svc) else failures + 1
            await asyncio.sleep(retry_delay(svc, failures) if failures else svc.interval)
