"""Spotify "Now Playing": reference mod for Dotstage.

Setup:
1. https://developer.spotify.com/dashboard -> create app, Web API,
   redirect URI exactly: http://127.0.0.1:8888/callback
2. Dotstage UI -> Services -> new "spotify" service with id "spotify", enter the client ID.
3. "Connect" -> log in -> the browser lands on a page that does not load (that is expected),
   copy its full URL from the address bar into Dotstage.
4. Scenes -> new scene from template "spotify/now-playing".
"""

from __future__ import annotations

import io
import time
from typing import ClassVar

from PIL import Image, ImageStat
from pydantic import Field, PrivateAttr

from dotstage.auth_oauth import OAuth2PKCE, access_token
from dotstage.nodes.decor import Gradient, Icon
from dotstage.nodes.groups import ScrollingText
from dotstage.nodes.primitives import ImageNode, Rect, Text
from dotstage.playback import accent_of, cover_colors, position

PLAYING_URL = "https://api.spotify.com/v1/me/player/currently-playing"
ACCENT = "#1ed760"  # Spotify green: artist and progress bar when the cover has no bright color


def setup(api) -> None:
    @api.register_service("spotify")
    class SpotifyService(api.Service):
        """Current track: title, artist, album, is_playing, progress_ms, duration_ms, track_id.
        The cover is available as image asset "<id>_cover"."""

        help: ClassVar = {
            "en": 'Shows what is playing on your Spotify account. You need your own (free) Spotify '
              'app:\n\n- Open the [Spotify developer '
              'dashboard](https://developer.spotify.com/dashboard) and click **Create app**.\n- '
              'Redirect URI, exactly: `http://127.0.0.1:8888/callback`. API: **Web API**.\n- Copy the '
              "app's **Client ID** into the field below and save.\n- Click **Connect** on the service "
              'card and log in. The browser then lands on a page that does not load. That is '
              'intended: copy its full address into Dotstage.\n\nThen create a scene from the template '
              '**Spotify**. Values: `{spotify.title}`, `{spotify.artist}`, `{spotify.album}`; the '
              'cover is the image `spotify_cover`.',
            "de": 'Zeigt, was auf deinem Spotify-Konto läuft. Dafür brauchst du eine eigene (kostenlose) '
              'Spotify-App:\n\n- Im '
              '[Spotify-Developer-Dashboard](https://developer.spotify.com/dashboard) auf **Create '
              'app** klicken.\n- Redirect URI exakt: `http://127.0.0.1:8888/callback`. API: **Web '
              'API**.\n- Die **Client ID** der App unten eintragen und speichern.\n- Auf der '
              'Service-Karte **Verbinden** klicken und anmelden. Der Browser landet danach auf einer '
              'Seite, die nicht lädt. Das ist so gewollt: ihre komplette Adresse in Dotstage '
              'einfügen.\n\nDanach eine Szene aus der Vorlage **Spotify** anlegen. Werte: '
              '`{spotify.title}`, `{spotify.artist}`, `{spotify.album}`; das Cover ist das Bild '
              '`spotify_cover`.',
        }

        oauth: ClassVar = OAuth2PKCE(
            auth_url="https://accounts.spotify.com/authorize",
            token_url="https://accounts.spotify.com/api/token",
            scopes=("user-read-currently-playing", "user-read-playback-state"),
        )
        client_id: str = Field("", description="Client ID of your Spotify developer app")
        interval: float = Field(5, ge=2)

        _cover_url: str = PrivateAttr("")
        _colors: dict = PrivateAttr(default_factory=lambda: cover_colors(None, ACCENT))

        async def fetch(self):
            token = await access_token(self)
            data = await api.get_json(PLAYING_URL, {"Authorization": f"Bearer {token}"})
            if not data or not data.get("item"):  # HTTP 204: nothing playing
                values = {"is_playing": False, "title": "", "artist": "", "track_id": ""}
                return {**values, **position(values), **self._colors}
            item = data["item"]
            images = (item.get("album") or {}).get("images") or []
            cover = images[-1]["url"] if images else ""  # last = smallest (64 px)
            if cover != self._cover_url:
                img = Image.open(io.BytesIO(await api.get_bytes(cover))) if cover else None
                api.assets.put_memory(f"{self.id}_cover", img)  # RAM only, spares the SD card
                self._colors = cover_colors(img, ACCENT)
                self._cover_url = cover  # after the download: a failed one is tried again next time
            values = {
                "is_playing": bool(data.get("is_playing")),
                "title": item.get("name", ""),
                "artist": ", ".join(a["name"] for a in item.get("artists", [])),
                "album": (item.get("album") or {}).get("name", ""),
                "progress_ms": data.get("progress_ms") or 0,
                "duration_ms": item.get("duration_ms") or 1,
                "track_id": item.get("id") or "",
            }
            return {**values, **position(values), **self._colors}

    @api.register_node("now_playing")
    class NowPlaying(api.Widget):
        """Cover, title, artist, progress bar; the background takes its tint from the cover.
        Wide areas put the cover left, tall ones (e.g. 64x64) put it on top."""

        service: str = "spotify"
        font: str = "5x7"
        small_font: str = "4x6"
        color: str = "#ffffff"
        artist_color: str = "#1ed760"
        bar_color: str = "#1ed760"
        time_color: str = Field("#9a9a9a", description="play icon and position")
        track: str = Field("#2a2a2a", description="progress bar background")
        speed: float = Field(14, gt=0, description="pixels per second of a long title")
        artist_speed: float = Field(12, gt=0, description="pixels per second of a long artist")
        tint: bool = Field(True, description="background gradient in the cover's color")
        cover_accent: bool = Field(False, description="artist and progress bar in a color from the cover")
        update_hz: float = Field(4, ge=0)

        _track: str | None = PrivateAttr(None)  # whose colors are applied
        _bar: tuple = PrivateAttr((0, 1))  # x, full width

        def build(self, ctx, size):
            w, h = size
            s = self.service
            th, sh = ctx.font(self.font).getbbox("Ag")[3], ctx.font(self.small_font).getbbox("Ag")[3]
            if h > w * 0.75:  # tall: cover on top, text centered below
                c = min(w - 16, h - (th + sh + 19))
                cx, cy, tx, tw = (w - c) // 2, 2, 2, w - 4
                ty = cy + c + 3
            else:  # wide: cover left, text right
                c = h
                cx, cy, tx, tw = 0, 0, h + 3, w - h - 4
                ty = 2
            self._bar = (tx, tw)
            self._track = None  # new parts have the default colors
            return [
                Gradient(colors=["#000000", "#000000"], direction="diagonal"),
                ImageNode(asset=f"{s}_cover", x=cx, y=cy, w=c, h=c, fit="cover"),
                ScrollingText(x=tx, y=ty, w=tw, h=th, text=f"{{{s}.title}}", font=self.font,
                              color=self.color, speed=self.speed),
                ScrollingText(x=tx, y=ty + th + 2, w=tw, h=sh, text=f"{{{s}.artist}}",
                              font=self.small_font, color=self.artist_color, speed=self.artist_speed),
                Icon(icon="pause", x=tx, y=h - 9, color=self.time_color),
                Text(x=tx + tw, y=h - 9, align="right", text="", font=self.small_font, color=self.time_color),
                Rect(x=tx, y=h - 2, w=tw, h=1, fill=self.track, outline=None, width=0),
                Rect(x=tx, y=h - 2, w=1, h=1, fill=self.bar_color, outline=None, width=0),
            ]

        def update(self, now, ctx):
            s, d = self.service, ctx.data
            if not self._parts:
                return
            bg, cover, _, artist, icon, clock, _, bar = self._parts
            track = d.get(f"{s}.track_id", "")
            if track != self._track:
                self._track = track
                cover.mark_dirty()  # new cover
                img = ctx.image(f"{s}_cover")
                if self.tint and img is not None:
                    r, g, b = (int(v * 0.35) for v in ImageStat.Stat(img.convert("RGB")).mean[:3])
                    bg.colors = [f"#{r:02x}{g:02x}{b:02x}", "#000000"]
                accent = (accent_of(img) if self.cover_accent and img is not None else None)
                artist.color = accent or self.artist_color
                bar.fill = accent or self.bar_color
                artist.mark_dirty()
                bar.mark_dirty()
            playing = bool(d.get(f"{s}.is_playing"))
            pos = d.get(f"{s}.progress_ms") or 0
            if playing and d.get(f"{s}._updated"):
                pos += (time.time() - d[f"{s}._updated"]) * 1000  # move smoothly between fetches
            total = d.get(f"{s}.duration_ms") or 1
            width = max(1, int(self._bar[1] * min(1.0, pos / total)))
            if bar.w != width:
                bar.w = width
            icon_name = "play" if playing else "pause"
            if icon.icon != icon_name:
                icon.icon = icon_name
            secs = int(min(pos, total) / 1000)
            label = f"{secs // 60}:{secs % 60:02d}"
            if clock.text != label:
                clock.text = label
