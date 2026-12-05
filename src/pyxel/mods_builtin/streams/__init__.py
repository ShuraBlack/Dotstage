"""Twitch live status and YouTube channel statistics.

twitch: <id>.live, <id>.viewers, <id>.title, <id>.game, <id>.name (Helix API; needs the client ID
and secret of a free Twitch app, the app access token is cached until it expires).
youtube: <id>.subscribers (None if the channel hides it), <id>.views, <id>.videos, <id>.name
(YouTube Data API v3; needs an API key).
"""

from __future__ import annotations

import time
from typing import Any, ClassVar

from pydantic import Field, PrivateAttr, SecretStr

TWITCH_TOKEN = "https://id.twitch.tv/oauth2/token"
TWITCH_STREAMS = "https://api.twitch.tv/helix/streams"
YOUTUBE_CHANNELS = "https://www.googleapis.com/youtube/v3/channels"


def parse_stream(payload: Any, login: str) -> dict[str, Any]:
    """Helix /streams answer -> values; an empty data list means offline."""
    items = payload.get("data") if isinstance(payload, dict) else None
    s = items[0] if items and isinstance(items[0], dict) else None
    if s is None:
        return {"live": False, "viewers": 0, "title": "", "game": "", "name": login}
    return {
        "live": True,
        "viewers": int(s.get("viewer_count") or 0),
        "title": str(s.get("title") or ""),
        "game": str(s.get("game_name") or ""),
        "name": str(s.get("user_name") or login),
    }


def parse_channel(payload: Any) -> dict[str, Any]:
    """YouTube /channels answer (part=statistics,snippet) -> values."""
    items = payload.get("items") if isinstance(payload, dict) else None
    if not items or not isinstance(items[0], dict):
        raise ValueError("channel not found")
    stats, snippet = items[0].get("statistics") or {}, items[0].get("snippet") or {}
    hidden = stats.get("hiddenSubscriberCount") or "subscriberCount" not in stats
    return {
        "subscribers": None if hidden else int(stats["subscriberCount"]),  # the API sends numbers as strings
        "views": int(stats.get("viewCount") or 0),
        "videos": int(stats.get("videoCount") or 0),
        "name": str(snippet.get("title") or ""),
    }


def setup(api) -> None:
    @api.register_service("twitch")
    class TwitchService(api.Service):
        """Live status of a Twitch channel: live, viewers, title, game, name."""

        help: ClassVar = {
            "en": 'Whether a Twitch channel is live, with viewers, title and game. You need a free '
              'Twitch app:\n\n- Open the [Twitch developer console](https://dev.twitch.tv/console/apps) '
              'and click **Register Your Application**.\n- OAuth Redirect URL: `http://localhost` '
              '(not used), category: any, client type: **Confidential**.\n- Copy the **Client ID**, '
              'click **New Secret** and copy the **Client secret** into the fields below.\n- '
              '**Channel:** the login name from the channel address, e.g. `shroud` for '
              'twitch.tv/shroud.\n\nValues: `{twitch.live}`, `{twitch.viewers}`, `{twitch.title}`, '
              '`{twitch.game}`, `{twitch.name}`. Template: **Live on Twitch**; in the playlist, show '
              'it only with the condition `twitch.live` is set.',
            "de": 'Ob ein Twitch-Kanal live ist, mit Zuschauern, Titel und Spiel. Dafür brauchst du '
              'eine kostenlose Twitch-App:\n\n- Die [Twitch-Developer-Konsole]'
              '(https://dev.twitch.tv/console/apps) öffnen und **Register Your Application** '
              'klicken.\n- OAuth Redirect URL: `http://localhost` (wird nicht benutzt), Kategorie: '
              'beliebig, Client-Typ: **Confidential**.\n- Die **Client ID** kopieren, **New Secret** '
              'klicken und das **Client secret** unten eintragen.\n- **Kanal:** der Login-Name aus '
              'der Kanal-Adresse, z. B. `shroud` für twitch.tv/shroud.\n\nWerte: `{twitch.live}`, '
              '`{twitch.viewers}`, `{twitch.title}`, `{twitch.game}`, `{twitch.name}`. Vorlage: '
              '**Live auf Twitch**; in der Playlist nur mit der Bedingung `twitch.live` gesetzt '
              'zeigen.',
        }

        channel: str = Field("", pattern=r"^[A-Za-z0-9_]{0,25}$", description="login name, e.g. shroud")
        client_id: str = Field("", description="Client ID of your Twitch app")
        client_secret: SecretStr = Field(SecretStr(""), description="Client secret of your Twitch app")
        interval: float = Field(60, ge=60)

        _token: tuple[str, float] = PrivateAttr(("", 0.0))  # app access token, expiry (time.time)

        async def _access_token(self) -> str:
            token, expires = self._token
            if not token or time.time() > expires - 60:
                data = await api.post_form(TWITCH_TOKEN, {
                    "client_id": self.client_id, "client_secret": self.client_secret.get_secret_value(),
                    "grant_type": "client_credentials"})
                token = str(data["access_token"])
                self._token = (token, time.time() + float(data.get("expires_in") or 3600))
            return token

        async def fetch(self) -> dict[str, Any]:
            if not (self.channel and self.client_id and self.client_secret.get_secret_value()):
                raise ValueError("channel, client ID and client secret are needed")
            try:
                data = await api.get_json(f"{TWITCH_STREAMS}?user_login={self.channel}", {
                    "Client-Id": self.client_id, "Authorization": f"Bearer {await self._access_token()}"})
            except Exception:
                self._token = ("", 0.0)  # revoked or expired early: get a new one next time
                raise
            return parse_stream(data, self.channel)

    @api.register_service("youtube")
    class YouTubeService(api.Service):
        """Statistics of a YouTube channel: subscribers, views, videos, name."""

        help: ClassVar = {
            "en": 'Subscribers, views and videos of a YouTube channel, from the YouTube Data API '
              '(free, needs an API key):\n\n- In the [Google Cloud console]'
              '(https://console.cloud.google.com/apis/library/youtube.googleapis.com) create a project '
              'and enable **YouTube Data API v3**.\n- Under **Credentials → Create credentials → API '
              'key** create a key and copy it below.\n- **Channel ID:** starts with `UC`; find it on '
              'the channel page under **About → Share channel → Copy channel ID**.\n\nYouTube rounds '
              'subscriber counts (e.g. 1,230,000), so an interval of 5 minutes or more is enough. '
              'Values: `{youtube.subscribers}` (empty if the channel hides it), `{youtube.views}`, '
              '`{youtube.videos}`, `{youtube.name}`. Template: **Subscribers**.',
            "de": 'Abonnenten, Aufrufe und Videos eines YouTube-Kanals, von der YouTube Data API '
              '(kostenlos, braucht einen API-Key):\n\n- In der [Google Cloud Console]'
              '(https://console.cloud.google.com/apis/library/youtube.googleapis.com) ein Projekt '
              'anlegen und **YouTube Data API v3** aktivieren.\n- Unter **Anmeldedaten → '
              'Anmeldedaten erstellen → API-Schlüssel** einen Key erstellen und unten eintragen.\n- '
              '**Kanal-ID:** beginnt mit `UC`; auf der Kanalseite unter **Mehr → Kanal teilen → '
              'Kanal-ID kopieren**.\n\nYouTube rundet Abonnentenzahlen (z. B. 1.230.000), ein '
              'Intervall ab 5 Minuten genügt. Werte: `{youtube.subscribers}` (leer, wenn der Kanal '
              'sie verbirgt), `{youtube.views}`, `{youtube.videos}`, `{youtube.name}`. Vorlage: '
              '**Abonnenten**.',
        }

        channel_id: str = Field("", pattern=r"^(UC[A-Za-z0-9_-]{22})?$", description="starts with UC")
        youtube_key: SecretStr = Field(SecretStr(""), description="YouTube Data API v3 key")
        interval: float = Field(300, ge=60)

        async def fetch(self) -> dict[str, Any]:
            if not (self.channel_id and self.youtube_key.get_secret_value()):
                raise ValueError("channel ID and API key are needed")
            return parse_channel(await api.get_json(  # key in a header: stays out of URLs and logs
                f"{YOUTUBE_CHANNELS}?part=statistics,snippet&id={self.channel_id}",
                {"X-goog-api-key": self.youtube_key.get_secret_value()}))
