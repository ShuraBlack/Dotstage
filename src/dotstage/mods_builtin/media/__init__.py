"""Now playing from Jellyfin, Plex, Last.fm, MPD and Sonos.

Every service publishes the keys of the spotify service (is_playing, title, artist, album,
progress_ms, duration_ms, track_id) and the cover as image "<id>_cover", so the now_playing
element and its templates work with any of them. Last.fm has no progress, MPD no cover.
"""

from __future__ import annotations

import asyncio
import io
import urllib.parse
import xml.etree.ElementTree as ET
from typing import Any, ClassVar

from PIL import Image
from pydantic import Field, PrivateAttr, SecretStr

from dotstage.playback import cover_colors, position
from dotstage.services.base import _get

LASTFM_URL = "https://ws.audioscrobbler.com/2.0/"
URL = r"^(https?://\S+)?$"
HOST = r"^[A-Za-z0-9.-]*$"  # host name or IPv4: goes into a URL or a socket
TICKS_PER_MS = 10_000  # Jellyfin counts in 100 ns ticks
SOAP = ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
        's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body><u:{0} '
        'xmlns:u="urn:schemas-upnp-org:service:AVTransport:1"><InstanceID>0</InstanceID></u:{0}>'
        '</s:Body></s:Envelope>')


ACCENT = "#ffb347"  # artist and progress bar when the cover has no bright color

def idle() -> tuple[dict[str, Any], str]:
    return {"is_playing": False, "title": "", "artist": "", "track_id": ""}, ""


def parse_jellyfin(sessions: Any, user: str = "") -> tuple[dict[str, Any], str]:
    """/Sessions answer -> (values, cover path) of the first session playing something."""
    for s in sessions if isinstance(sessions, list) else []:
        item = s.get("NowPlayingItem")
        if not item or (user and str(s.get("UserName", "")).lower() != user.lower()):
            continue
        play = s.get("PlayState") or {}
        # tracks without an own picture use their album's
        image = item.get("Id") if (item.get("ImageTags") or {}).get("Primary") else item.get("AlbumId")
        return {
            "is_playing": not play.get("IsPaused"),
            "title": str(item.get("Name") or ""),
            "artist": ", ".join(item.get("Artists") or []) or str(item.get("AlbumArtist")
                                                                or item.get("SeriesName") or ""),
            "album": str(item.get("Album") or ""),
            "progress_ms": int(play.get("PositionTicks") or 0) // TICKS_PER_MS,
            "duration_ms": int(item.get("RunTimeTicks") or 0) // TICKS_PER_MS or 1,
            "track_id": str(item.get("Id") or ""),
        }, f"/Items/{urllib.parse.quote(str(image))}/Images/Primary?maxHeight=64" if image else ""
    return idle()


COVER_TRIES = 3  # per cover, then it stays dark until the next track


def parse_plex(payload: Any) -> tuple[dict[str, Any], str]:
    """/status/sessions answer (JSON) -> (values, cover path) of the first session."""
    container = payload.get("MediaContainer") if isinstance(payload, dict) else None
    items = (container or {}).get("Metadata") or []
    if not items:
        return idle()
    m = items[0]
    thumb = m.get("thumb") or m.get("parentThumb") or m.get("grandparentThumb") or ""
    query = {"width": 64, "height": 64, "minSize": 1, "upscale": 1, "url": thumb}
    return {
        "is_playing": (m.get("Player") or {}).get("state") == "playing",
        "title": str(m.get("title") or ""),
        "artist": str(m.get("grandparentTitle") or m.get("originalTitle") or ""),  # artist or show
        "album": str(m.get("parentTitle") or ""),
        "progress_ms": int(m.get("viewOffset") or 0),
        "duration_ms": int(m.get("duration") or 0) or 1,
        "track_id": str(m.get("ratingKey") or ""),
    }, "/photo/:/transcode?" + urllib.parse.urlencode(query) if thumb else ""


def parse_lastfm(payload: Any) -> tuple[dict[str, Any], str]:
    """user.getrecenttracks answer -> (values, cover URL); only a track marked "nowplaying" counts."""
    if isinstance(payload, dict) and "error" in payload:
        raise ValueError(payload.get("message") or f"Last.fm error {payload['error']}")
    tracks = ((payload or {}).get("recenttracks") or {}).get("track") or []
    t = tracks if isinstance(tracks, dict) else tracks[0] if tracks else {}  # a single track comes unwrapped
    if (t.get("@attr") or {}).get("nowplaying") != "true":
        return idle()
    images = {i.get("size"): i.get("#text") for i in t.get("image") or []}
    title, artist = str(t.get("name") or ""), str((t.get("artist") or {}).get("#text") or "")
    return {
        "is_playing": True, "title": title, "artist": artist,
        "album": str((t.get("album") or {}).get("#text") or ""),
        "track_id": t.get("mbid") or f"{artist} - {title}",
    }, images.get("medium") or images.get("large") or ""  # medium = 64 px


def parse_mpd(text: str) -> dict[str, str]:
    """'Key: value' lines of an MPD answer -> dict (the first of repeated keys wins)."""
    out: dict[str, str] = {}
    for line in text.splitlines():
        key, sep, value = line.partition(": ")
        if sep:
            out.setdefault(key, value)
    return out


def mpd_values(song: dict[str, str], status: dict[str, str]) -> dict[str, Any]:
    """currentsong + status -> values."""
    state = status.get("state")
    if state not in ("play", "pause") or not song:
        return idle()[0]
    return {
        "is_playing": state == "play",
        "title": song.get("Title") or song.get("Name") or song.get("file", "").rsplit("/", 1)[-1],
        "artist": song.get("Artist", ""),
        "album": song.get("Album", ""),
        "progress_ms": int(float(status.get("elapsed") or 0) * 1000),
        "duration_ms": int(float(status.get("duration") or song.get("duration") or 0) * 1000) or 1,
        "track_id": song.get("Id") or song.get("file", ""),
    }


async def mpd_query(reader: asyncio.StreamReader, writer: Any, password: str = "") -> tuple[str, str]:
    """Talk MPD's line protocol on an open connection -> (currentsong, status) answers."""
    async def command(cmd: str) -> str:
        writer.write(cmd.encode() + b"\n")
        lines = []
        while True:
            line = (await reader.readline()).decode("utf-8", "replace")
            if not line:
                raise ConnectionError("MPD closed the connection")
            if line.startswith("ACK"):
                raise ValueError(f"MPD: {line.strip()}")
            if line == "OK\n":
                return "".join(lines)
            lines.append(line)

    if not (await reader.readline()).startswith(b"OK MPD "):
        raise ValueError("not an MPD server")
    if password:
        if "\n" in password:
            raise ValueError("the password must not contain line breaks")
        await command('password "{}"'.format(password.replace("\\", "\\\\").replace('"', '\\"')))
    return await command("currentsong"), await command("status")


def _xml(text: str) -> ET.Element:
    # The speaker is on the LAN, trusted like the LAN itself; refuse DTDs anyway, no entity tricks
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        raise ValueError("unexpected DTD in the Sonos answer")
    return ET.fromstring(text)


def _field(root: ET.Element, name: str) -> str:
    """Text of the first element with this local name (namespaces ignored), '' if missing."""
    return next((el.text or "" for el in root.iter() if el.tag.rpartition("}")[2] == name), "")


def hms_ms(text: str) -> int:
    """'0:03:45' -> 225000; 'NOT_IMPLEMENTED' and other junk -> 0."""
    try:
        h, m, s = text.split(":")
        return int((int(h) * 3600 + int(m) * 60 + float(s)) * 1000)
    except ValueError:
        return 0


def parse_sonos(position: str, transport: str, host: str) -> tuple[dict[str, Any], str]:
    """GetPositionInfo + GetTransportInfo answers -> (values, cover URL)."""
    pos = _xml(position)
    state = _field(_xml(transport), "CurrentTransportState")
    meta = _field(pos, "TrackMetaData")  # DIDL-Lite, escaped inside the SOAP answer
    if state not in ("PLAYING", "PAUSED_PLAYBACK", "TRANSITIONING") or not meta.startswith("<"):
        return idle()
    didl = _xml(meta)
    title, art = _field(didl, "title"), _field(didl, "albumArtURI")
    return {
        "is_playing": state != "PAUSED_PLAYBACK",
        "title": title,
        "artist": _field(didl, "creator"),
        "album": _field(didl, "album"),
        "progress_ms": hms_ms(_field(pos, "RelTime")),
        "duration_ms": hms_ms(_field(pos, "TrackDuration")) or 1,
        "track_id": f"{_field(pos, 'TrackURI')}#{title}",  # radio keeps its URI while titles change
    }, art if art.startswith("http") else f"http://{host}:1400{art}" if art else ""


def setup(api) -> None:
    class MediaService(api.Service):
        interval: float = Field(5, ge=2)

        _cover_url: str | None = PrivateAttr("")  # of the cover in RAM; None = the download failed
        _failed: tuple[str, int] = PrivateAttr(("", 0))  # cover URL and how often in a row
        _colors: dict = PrivateAttr(default_factory=lambda: cover_colors(None, ACCENT))

        def _playback(self, values: dict[str, Any]) -> dict[str, Any]:
            """Plus position/progress (smooth between fetches) and tint/accent from the cover."""
            return {**values, **position(values), **self._colors}

        async def _with_cover(self, parsed: tuple[dict[str, Any], str], base: str = "",
                              headers: dict[str, str] | None = None) -> dict[str, Any]:
            """Fetch the cover only when its URL changes; it lives in RAM only, sparing the SD card."""
            values, cover = parsed
            url = base + cover if cover else ""
            if url != self._cover_url:
                self._cover_url = url
                try:
                    img = Image.open(io.BytesIO(await api.get_bytes(url, headers))) if url else None
                except Exception as exc:  # noqa: BLE001 - a missing cover must not hide the title
                    api.log.warning("%s: no cover: %s", self.id, exc)
                    img = None
                    self._failed = (url, self._failed[1] + 1 if self._failed[0] == url else 1)
                    if self._failed[1] < COVER_TRIES:
                        self._cover_url = None
                api.assets.put_memory(f"{self.id}_cover", img)
                self._colors = cover_colors(img, ACCENT)
            return self._playback(values)

    template_help_en = ('\n\nThe template **Now playing** expects the service id `media` (or change '
                        '`{media.…}` in its elements). Values like Spotify: `{media.title}`, '
                        '`{media.artist}`, `{media.album}`, `{media.is_playing}`; the cover is the '
                        'image `media_cover`.')
    template_help_de = ('\n\nDie Vorlage **Läuft gerade** erwartet die Service-ID `media` (oder ändere '
                        '`{media.…}` in ihren Elementen). Werte wie bei Spotify: `{media.title}`, '
                        '`{media.artist}`, `{media.album}`, `{media.is_playing}`; das Cover ist das '
                        'Bild `media_cover`.')

    @api.register_service("jellyfin")
    class JellyfinService(MediaService):
        """What a Jellyfin session plays: the keys of the spotify service, cover as "<id>_cover"."""

        help: ClassVar = {
            "en": 'What is playing on your [Jellyfin](https://jellyfin.org) server.\n\n- **Address:** '
              'e.g. `http://192.168.1.10:8096`.\n- **API key:** in Jellyfin under **Dashboard → API '
              'keys → +**.\n- **User:** only show this user\'s sessions; empty = the first one that '
              'plays something.' + template_help_en,
            "de": 'Was auf deinem [Jellyfin](https://jellyfin.org)-Server läuft.\n\n- **Adresse:** '
              'z. B. `http://192.168.1.10:8096`.\n- **API-Key:** in Jellyfin unter **Dashboard → '
              'API-Schlüssel → +**.\n- **Benutzer:** nur Sitzungen dieses Benutzers; leer = die erste, '
              'in der etwas läuft.' + template_help_de,
        }

        server_url: str = Field("", pattern=URL, description="e.g. http://192.168.1.10:8096")
        jellyfin_key: SecretStr = Field(SecretStr(""), description="Dashboard → API keys")
        user: str = Field("", description="only this user's sessions; empty = anyone")

        async def fetch(self) -> dict[str, Any]:
            key, base = self.jellyfin_key.get_secret_value(), self.server_url.rstrip("/")
            if not (base and key):
                raise ValueError("server address and API key are needed")
            headers = {"Authorization": f'MediaBrowser Token="{key}"'}
            return await self._with_cover(
                parse_jellyfin(await api.get_json(f"{base}/Sessions", headers), self.user), base, headers)

    @api.register_service("plex")
    class PlexService(MediaService):
        """What plays on a Plex server (first session): the keys of the spotify service, cover as
        "<id>_cover"."""

        help: ClassVar = {
            "en": 'What is playing on your [Plex](https://www.plex.tv) server (the first running '
              'session).\n\n- **Address:** e.g. `http://192.168.1.10:32400`.\n- **Token:** see '
              '[Finding an X-Plex-Token](https://support.plex.tv/articles/204059436-finding-an-'
              'authentication-token-x-plex-token/): open any item in Plex Web → **⋯ → Get Info → '
              'View XML**, the address ends in `X-Plex-Token=…`.' + template_help_en,
            "de": 'Was auf deinem [Plex](https://www.plex.tv)-Server läuft (die erste laufende '
              'Sitzung).\n\n- **Adresse:** z. B. `http://192.168.1.10:32400`.\n- **Token:** siehe '
              '[Finding an X-Plex-Token](https://support.plex.tv/articles/204059436-finding-an-'
              'authentication-token-x-plex-token/): in Plex Web einen Titel öffnen → **⋯ → '
              'Informationen → XML anzeigen**, die Adresse endet auf `X-Plex-Token=…`.'
              + template_help_de,
        }

        server_url: str = Field("", pattern=URL, description="e.g. http://192.168.1.10:32400")
        plex_token: SecretStr = Field(SecretStr(""), description="X-Plex-Token")

        async def fetch(self) -> dict[str, Any]:
            token, base = self.plex_token.get_secret_value(), self.server_url.rstrip("/")
            if not (base and token):
                raise ValueError("server address and token are needed")
            headers = {"X-Plex-Token": token, "Accept": "application/json"}  # header: no token in URLs
            return await self._with_cover(
                parse_plex(await api.get_json(f"{base}/status/sessions", headers)), base, headers)

    @api.register_service("lastfm")
    class LastfmService(MediaService):
        """The track a Last.fm user scrobbles right now (no progress): the keys of the spotify
        service, cover as "<id>_cover"."""

        help: ClassVar = {
            "en": 'The track you are scrobbling to [Last.fm](https://www.last.fm) right now, from any '
              'player that scrobbles. Last.fm knows no playing position, so the progress bar stays '
              'empty.\n\n- **User:** your Last.fm user name.\n- **API key:** create one for free at '
              '[last.fm/api/account/create](https://www.last.fm/api/account/create).'
              + template_help_en,
            "de": 'Der Titel, den du gerade zu [Last.fm](https://www.last.fm) scrobbelst, von jedem '
              'Player, der scrobbelt. Last.fm kennt keine Abspielposition, der Fortschrittsbalken '
              'bleibt leer.\n\n- **Benutzer:** dein Last.fm-Benutzername.\n- **API-Key:** kostenlos '
              'unter [last.fm/api/account/create](https://www.last.fm/api/account/create) '
              'anlegen.' + template_help_de,
        }

        user: str = Field("", description="Last.fm user name")
        lastfm_key: SecretStr = Field(SecretStr(""), description="Last.fm API key")
        interval: float = Field(10, ge=5)

        async def fetch(self) -> dict[str, Any]:
            key = self.lastfm_key.get_secret_value()
            if not (self.user and key):
                raise ValueError("user name and API key are needed")
            query = urllib.parse.urlencode({"method": "user.getrecenttracks", "user": self.user,
                                            "api_key": key, "format": "json", "limit": 1})
            return await self._with_cover(parse_lastfm(await api.get_json(f"{LASTFM_URL}?{query}")))

    @api.register_service("mpd")
    class MpdService(MediaService):
        """Current song of a Music Player Daemon: the keys of the spotify service (no cover)."""

        help: ClassVar = {
            "en": 'The current song of an [MPD](https://www.musicpd.org) (Music Player Daemon), e.g. '
              'Volumio, moOde or piCorePlayer with MPD.\n\n- **Host / port:** e.g. `192.168.1.30` '
              'and `6600`.\n- **Password:** only if MPD has one set.\n\nMPD sends no cover, the '
              'cover area stays dark.' + template_help_en,
            "de": 'Der aktuelle Titel eines [MPD](https://www.musicpd.org) (Music Player Daemon), '
              'z. B. Volumio, moOde oder piCorePlayer mit MPD.\n\n- **Host / Port:** z. B. '
              '`192.168.1.30` und `6600`.\n- **Passwort:** nur, wenn MPD eins hat.\n\nMPD liefert '
              'kein Cover, die Cover-Fläche bleibt dunkel.' + template_help_de,
        }

        host: str = Field("localhost", pattern=HOST, description="e.g. 192.168.1.30")
        port: int = Field(6600, description="usually 6600")
        password: SecretStr = Field(SecretStr(""), description="only if MPD has one")

        async def fetch(self) -> dict[str, Any]:
            async def query() -> tuple[str, str]:
                reader, writer = await asyncio.open_connection(self.host, self.port)
                try:
                    return await mpd_query(reader, writer, self.password.get_secret_value())
                finally:
                    writer.close()

            song, status = await asyncio.wait_for(query(), 10)
            return self._playback(mpd_values(parse_mpd(song), parse_mpd(status)))

    @api.register_service("sonos")
    class SonosService(MediaService):
        """What a Sonos speaker plays (UPnP on port 1400): the keys of the spotify service, cover
        as "<id>_cover"."""

        help: ClassVar = {
            "en": 'What a [Sonos](https://www.sonos.com) speaker plays, straight from the speaker in '
              'your network (no account).\n\n- **Host:** the IP address of the speaker, e.g. '
              '`192.168.1.40` (Sonos app → **Settings → System → About my system**). For grouped '
              'speakers use the group coordinator.' + template_help_en,
            "de": 'Was ein [Sonos](https://www.sonos.com)-Lautsprecher spielt, direkt vom Lautsprecher '
              'in deinem Netz (ohne Konto).\n\n- **Host:** die IP-Adresse des Lautsprechers, z. B. '
              '`192.168.1.40` (Sonos-App → **Einstellungen → System → Über mein System**). Bei '
              'gruppierten Lautsprechern den Gruppen-Koordinator nehmen.' + template_help_de,
        }

        host: str = Field("", pattern=HOST, description="IP address of the speaker")

        async def _soap(self, action: str) -> str:
            url = f"http://{self.host}:1400/MediaRenderer/AVTransport/Control"
            headers = {"Content-Type": 'text/xml; charset="utf-8"',
                       "SOAPACTION": f'"urn:schemas-upnp-org:service:AVTransport:1#{action}"'}
            body = await asyncio.to_thread(_get, url, headers, 5, SOAP.format(action).encode())
            return body.decode("utf-8", "replace")

        async def fetch(self) -> dict[str, Any]:
            if not self.host:
                raise ValueError("the speaker's IP address is needed")
            position, transport = await asyncio.gather(self._soap("GetPositionInfo"),
                                                       self._soap("GetTransportInfo"))
            return await self._with_cover(parse_sonos(position, transport, self.host))
