"""Spotify "Now Playing": reference mod for Pyxel.

Setup:
1. https://developer.spotify.com/dashboard -> create app, Web API,
   redirect URI exactly: http://127.0.0.1:8888/callback
2. Pyxel UI -> Services -> new "spotify" service with id "spotify", enter the client ID.
3. "Verbinden" -> log in -> the browser lands on a page that does not load (that is expected),
   copy its full URL from the address bar into Pyxel.
4. Scenes -> new scene from template "spotify/now-playing".
"""

from __future__ import annotations

import io
import time
from typing import ClassVar

from PIL import Image
from pydantic import Field, PrivateAttr

from pyxel.auth_oauth import OAuth2PKCE, access_token
from pyxel.nodes.groups import ScrollingText
from pyxel.nodes.primitives import ImageNode, Rect, Text

PLAYING_URL = "https://api.spotify.com/v1/me/player/currently-playing"


def setup(api) -> None:
    @api.register_service("spotify")
    class SpotifyService(api.Service):
        """Current track: title, artist, album, is_playing, progress_ms, duration_ms, track_id.
        The cover is available as image asset "<id>_cover"."""

        oauth: ClassVar = OAuth2PKCE(
            auth_url="https://accounts.spotify.com/authorize",
            token_url="https://accounts.spotify.com/api/token",
            scopes=("user-read-currently-playing", "user-read-playback-state"),
        )
        client_id: str = Field("", description="Client ID of your Spotify developer app")
        interval: float = Field(5, ge=2)

        _cover_url: str = PrivateAttr("")

        async def fetch(self):
            token = await access_token(self)
            data = await api.get_json(PLAYING_URL, {"Authorization": f"Bearer {token}"})
            if not data or not data.get("item"):  # HTTP 204: nothing playing
                return {"is_playing": False, "title": "", "artist": "", "track_id": ""}
            item = data["item"]
            images = (item.get("album") or {}).get("images") or []
            cover = images[-1]["url"] if images else ""  # last = smallest (64 px)
            if cover != self._cover_url:
                self._cover_url = cover
                img = Image.open(io.BytesIO(await api.get_bytes(cover))) if cover else None
                api.assets.put_memory(f"{self.id}_cover", img)  # RAM only, spares the SD card
            return {
                "is_playing": bool(data.get("is_playing")),
                "title": item.get("name", ""),
                "artist": ", ".join(a["name"] for a in item.get("artists", [])),
                "album": (item.get("album") or {}).get("name", ""),
                "progress_ms": data.get("progress_ms") or 0,
                "duration_ms": item.get("duration_ms") or 1,
                "track_id": item.get("id") or "",
            }

    @api.register_node("now_playing")
    class NowPlaying(api.Widget):
        """Cover, scrolling title, artist and a progress bar."""

        service: str = "spotify"
        font: str = ""
        color: str = "#ffffff"
        artist_color: str = "#1db954"
        bar_color: str = "#1db954"
        update_hz: float = Field(4, ge=0)

        _track: str = PrivateAttr("")
        _bar_w: int = PrivateAttr(1)

        def build(self, ctx, size):
            w, h = size
            s = self.service
            tx = h + 2  # cover is h x h on the left
            self._bar_w = max(1, w - tx)
            return [
                ImageNode(asset=f"{s}_cover", w=h, h=h),
                ScrollingText(x=tx, w=self._bar_w, h=h // 2, text=f"{{{s}.title}}",
                              font=self.font, color=self.color, speed=15),
                Text(x=tx, y=h // 2, text=f"{{{s}.artist}}", font=self.font,
                     color=self.artist_color, update_hz=1),
                Rect(x=tx, y=h - 2, w=1, h=2, fill=self.bar_color, outline=None, width=0),
            ]

        def update(self, now, ctx):
            s, d = self.service, ctx.data
            if not self._parts:
                return
            track = d.get(f"{s}.track_id", "")
            if track != self._track:
                self._track = track
                self._parts[0].mark_dirty()  # new cover
            pos = d.get(f"{s}.progress_ms") or 0
            if d.get(f"{s}.is_playing") and d.get(f"{s}._updated"):
                pos += (time.time() - d[f"{s}._updated"]) * 1000  # move smoothly between fetches
            total = d.get(f"{s}.duration_ms") or 1
            width = max(1, int(self._bar_w * min(1.0, pos / total)))
            bar = self._parts[3]
            if bar.w != width:
                bar.w = width
