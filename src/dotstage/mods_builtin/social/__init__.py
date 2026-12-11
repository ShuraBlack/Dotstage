"""Follower counts from Mastodon and Bluesky, public profiles without login.

Both services: <id>.followers, <id>.following, <id>.posts, <id>.name (display name), <id>.handle and
<id>.change (followers gained since the end of yesterday; negative = lost).
"""

from __future__ import annotations

import datetime as dt
import urllib.parse
from typing import Any, ClassVar

from pydantic import Field, PrivateAttr

BLUESKY = "https://public.api.bsky.app/xrpc/app.bsky.actor.getProfile?actor="


def parse_mastodon(payload: Any, handle: str) -> dict[str, Any]:
    """Mastodon /api/v1/accounts/lookup answer -> values."""
    if not isinstance(payload, dict) or "followers_count" not in payload:
        raise ValueError("account not found")
    return {"followers": int(payload["followers_count"] or 0), "following": int(payload.get("following_count") or 0),
            "posts": int(payload.get("statuses_count") or 0),
            "name": str(payload.get("display_name") or payload.get("username") or handle), "handle": handle}


def parse_bluesky(payload: Any) -> dict[str, Any]:
    """Bluesky app.bsky.actor.getProfile answer -> values."""
    if not isinstance(payload, dict) or "handle" not in payload:
        raise ValueError("profile not found")
    handle = f"@{payload['handle']}"
    return {"followers": int(payload.get("followersCount") or 0), "following": int(payload.get("followsCount") or 0),
            "posts": int(payload.get("postsCount") or 0), "name": str(payload.get("displayName") or handle),
            "handle": handle}


class Change:
    """Followers gained since the end of yesterday: the day's base is the last count before midnight.
    shortcut: kept in RAM, so after a restart it counts from the first fetch; save it under
    api.storage_dir if users want it to survive restarts."""

    def __init__(self) -> None:
        self.day: dt.date | None = None
        self.base = self.last = 0

    def __call__(self, followers: int, today: dt.date) -> int:
        if today != self.day:
            self.base = self.last if self.day else followers
            self.day = today
        self.last = followers
        return followers - self.base


def setup(api) -> None:
    @api.register_service("mastodon")
    class MastodonService(api.Service):
        """Followers, following and posts of a Mastodon account, see the module docstring."""

        help: ClassVar = {
            "en": 'Followers and posts of a public Mastodon account, on any instance; no login or key '
              'needed.\n\n- **Account:** the full address, e.g. `@Gargron@mastodon.social`.\n\nValues: '
              '`{mastodon.followers}`, `{mastodon.following}`, `{mastodon.posts}`, `{mastodon.name}`, '
              '`{mastodon.handle}` and `{mastodon.change}`: followers gained since yesterday (after a '
              'restart counted from then). Template: **Mastodon followers**.',
            "de": 'Follower und Beiträge eines öffentlichen Mastodon-Kontos, auf jeder Instanz; ohne '
              'Login oder Key.\n\n- **Konto:** die volle Adresse, z. B. `@Gargron@mastodon.social`.\n\n'
              'Werte: `{mastodon.followers}`, `{mastodon.following}`, `{mastodon.posts}`, '
              '`{mastodon.name}`, `{mastodon.handle}` und `{mastodon.change}`: neue Follower seit '
              'gestern (nach einem Neustart ab dann gezählt). Vorlage: '
              '**Mastodon-Follower**.',
        }

        account: str = Field("", pattern=r"^(@?[A-Za-z0-9_]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+)?$",
                             description="e.g. @Gargron@mastodon.social")
        interval: float = Field(300, ge=60)

        _change: Change = PrivateAttr(default_factory=Change)

        async def fetch(self) -> dict[str, Any]:
            if not self.account:
                raise ValueError("account is needed, e.g. @Gargron@mastodon.social")
            user, _, instance = self.account.lstrip("@").partition("@")
            data = parse_mastodon(await api.get_json(
                f"https://{instance}/api/v1/accounts/lookup?acct={user}"), f"@{user}@{instance}")
            return {**data, "change": self._change(data["followers"], dt.date.today())}

    @api.register_service("bluesky")
    class BlueskyService(api.Service):
        """Followers, following and posts of a Bluesky account, see the module docstring."""

        help: ClassVar = {
            "en": 'Followers and posts of a Bluesky account, from Bluesky\'s public API; no login or '
              'key needed.\n\n- **Handle:** e.g. `bsky.app` or `name.bsky.social`, as shown on the '
              'profile without the @.\n\nValues: `{bluesky.followers}`, `{bluesky.following}`, '
              '`{bluesky.posts}`, `{bluesky.name}`, `{bluesky.handle}` and `{bluesky.change}`: '
              'followers gained since yesterday (after a restart counted from then). '
              'Template: **Bluesky followers**.',
            "de": 'Follower und Beiträge eines Bluesky-Kontos, von der öffentlichen Bluesky-API; ohne '
              'Login oder Key.\n\n- **Handle:** z. B. `bsky.app` oder `name.bsky.social`, wie im '
              'Profil, ohne das @.\n\nWerte: `{bluesky.followers}`, `{bluesky.following}`, '
              '`{bluesky.posts}`, `{bluesky.name}`, `{bluesky.handle}` und `{bluesky.change}`: neue '
              'Follower seit gestern (nach einem Neustart ab dann gezählt). Vorlage: '
              '**Bluesky-Follower**.',
        }

        handle: str = Field("", pattern=r"^(@?[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+)?$",
                            description="e.g. name.bsky.social")
        interval: float = Field(300, ge=60)

        _change: Change = PrivateAttr(default_factory=Change)

        async def fetch(self) -> dict[str, Any]:
            if not self.handle:
                raise ValueError("handle is needed, e.g. name.bsky.social")
            data = parse_bluesky(await api.get_json(BLUESKY + urllib.parse.quote(self.handle.lstrip("@"))))
            return {**data, "change": self._change(data["followers"], dt.date.today())}
