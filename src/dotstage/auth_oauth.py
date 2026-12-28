"""OAuth2 authorization code + PKCE for services (Spotify & co.).

A service opts in with a class attribute and a `client_id` field:

    class Spotify(Service):
        oauth: ClassVar = OAuth2PKCE(auth_url=..., token_url=..., scopes=("user-read-playback-state",))
        client_id: str = ""
        ...
        token = await access_token(self)

Many providers only accept https or loopback redirects (Spotify: http://127.0.0.1:PORT/...).
The Pi can't receive those, so the user pastes the URL the browser ended up on into the UI.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import secrets
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlparse

from pydantic import SecretStr

from .services.base import post_form

if TYPE_CHECKING:
    from .secrets_store import SecretStore
    from .services.base import Service

PENDING_TTL = 15 * 60


class NotConnected(Exception):
    pass


@dataclass(frozen=True)
class OAuth2PKCE:
    auth_url: str
    token_url: str
    scopes: tuple[str, ...] = ()
    redirect_uri: str = "http://127.0.0.1:8888/callback"
    extra_params: tuple[tuple[str, str], ...] = ()  # e.g. Google: access_type=offline


# state -> (service id, code verifier, created); in memory: a restart just means "connect again"
_pending: dict[str, tuple[str, str, float]] = {}
_refreshing: dict[str, asyncio.Task[str]] = {}  # refresh token -> its request on the way


def _key(svc: Service) -> str:
    return f"oauth:{svc.id}"


def _client(svc: Service) -> dict[str, str]:
    data = {"client_id": getattr(svc, "client_id", "")}
    secret = getattr(svc, "client_secret", None)
    if isinstance(secret, SecretStr) and secret.get_secret_value():
        data["client_secret"] = secret.get_secret_value()
    if not data["client_id"]:
        raise ValueError("client_id is not set")
    return data


def start(svc: Service) -> str:
    """Authorization URL the user opens in their browser."""
    cfg: OAuth2PKCE = svc.oauth
    now = time.time()
    for state in [s for s, (_, _, t) in _pending.items() if now - t > PENDING_TTL]:
        _pending.pop(state, None)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=")
    state = secrets.token_urlsafe(16)
    _pending[state] = (svc.id, verifier, now)
    params = {
        "response_type": "code",
        "client_id": _client(svc)["client_id"],
        "redirect_uri": cfg.redirect_uri,
        "scope": " ".join(cfg.scopes),
        "code_challenge": challenge.decode(),
        "code_challenge_method": "S256",
        "state": state,
        **dict(cfg.extra_params),
    }
    return f"{cfg.auth_url}?{urlencode(params)}"


async def finish(svc: Service, store: SecretStore, redirected_url: str) -> None:
    """Exchange the code from the pasted redirect URL for tokens."""
    query = parse_qs(urlparse(redirected_url.strip()).query)
    if "error" in query:
        raise ValueError(f"provider denied access: {query['error'][0]}")
    state, code = query.get("state", [""])[0], query.get("code", [""])[0]
    pending = _pending.pop(state, None)
    if not code or pending is None or pending[0] != svc.id:
        raise ValueError("URL does not belong to this login attempt, please start again")
    tokens = await post_form(svc.oauth.token_url, {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": svc.oauth.redirect_uri,
        "code_verifier": pending[1],
        **_client(svc),
    })
    _store(_key(svc), store, tokens)


def _store(key: str, store: SecretStore, tokens: dict) -> None:
    old = store.get(key) or {}
    store.set(key, {
        "access_token": tokens["access_token"],
        "refresh_token": tokens.get("refresh_token") or old.get("refresh_token"),
        "expires_at": time.time() + int(tokens.get("expires_in", 3600)) - 60,
    })


def connected(svc: Service, store: SecretStore) -> bool:
    return store.get(_key(svc)) is not None


def disconnect(svc: Service, store: SecretStore) -> None:
    store.delete(_key(svc))


async def access_token(svc: Service) -> str:
    """Valid access token for a service, refreshed when expired."""
    store = svc._secrets
    tokens = store.get(_key(svc)) if store else None
    if not tokens:
        raise NotConnected("not connected, use 'Verbinden' in the web UI")
    if tokens["expires_at"] >= time.time():
        return tokens["access_token"]
    if not (sent := tokens.get("refresh_token")):
        raise NotConnected("login expired, use 'Verbinden' again")
    # One request for everyone who asks meanwhile, and it finishes even if the asking service is stopped:
    # many providers accept a refresh token only once, so a lost or second answer would end the login.
    task = _refreshing.get(sent)
    if task is None:
        task = _refreshing[sent] = asyncio.create_task(_refresh(svc, store, sent))
        task.add_done_callback(lambda _: _refreshing.pop(sent, None))
    return await asyncio.shield(task)


async def _refresh(svc: Service, store: SecretStore, sent: str) -> str:
    def holders() -> list[str]:  # moved if the service was renamed meanwhile, none after a new login
        return [k for k, v in store.all().items()
                if k.startswith("oauth:") and isinstance(v, dict) and v.get("refresh_token") == sent]

    try:
        new = await post_form(svc.oauth.token_url, {
            "grant_type": "refresh_token", "refresh_token": sent, **_client(svc),
        })
    except HTTPError as exc:
        if exc.code not in (400, 401):  # server trouble: try again next time
            raise
        for key in holders():
            store.delete(key)  # revoked or expired for good: retrying every fetch only gets us blocked
        raise NotConnected("login expired, use 'Verbinden' again") from exc
    for key in holders():
        _store(key, store, new)
    return new["access_token"]
