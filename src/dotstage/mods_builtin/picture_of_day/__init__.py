"""Picture of the day from NASA's Astronomy Picture of the Day or Wikimedia Commons.

Data: title, source, date (YYYY-MM-DD), credit (author/copyright, for Commons with the licence) and
image: the name of the image asset "<id>_image", downscaled to the matrix size and kept in RAM only.
The picture itself is downloaded only when it changes, i.e. once a day.
"""

from __future__ import annotations

import asyncio
import datetime as dt
from typing import Any, ClassVar, Literal

from pydantic import Field, PrivateAttr, SecretStr

from dotstage.mods_builtin.widgets import shrink

APOD = "https://api.nasa.gov/planetary/apod?thumbs=true"
WIKIMEDIA = "https://api.wikimedia.org/feed/v1/wikipedia/en/featured/{:%Y/%m/%d}"
HEADERS = {"User-Agent": "Dotstage (github.com/ShuraBlack/Dotstage)"}  # Wikimedia asks for a descriptive one
MAX_IMAGE = 8 * 1024 * 1024  # APOD's normal-size pictures reach a few MB; the 960 px Commons thumbnail far less
SOURCES = {"nasa": "NASA APOD", "wikimedia": "Wikimedia Commons"}


def clean(text: Any) -> str:
    return " ".join(str(text or "").split())


def parse_apod(payload: Any) -> dict[str, Any]:
    """APOD answer -> title, date, credit, url ("" on video days without a thumbnail)."""
    if not isinstance(payload, dict) or not payload.get("date"):
        raise ValueError("no picture in the APOD answer")
    url = payload.get("url") if payload.get("media_type") == "image" else payload.get("thumbnail_url")
    return {"title": clean(payload.get("title")), "date": str(payload["date"]),
            "credit": clean(payload.get("copyright")), "url": str(url or "")}


def parse_wikimedia(payload: Any, day: dt.date) -> dict[str, Any]:
    """Wikipedia featured feed -> title, date, credit, url of its Commons picture of the day."""
    img = payload.get("image") if isinstance(payload, dict) else None
    url = ((img or {}).get("thumbnail") or {}).get("source") if isinstance(img, dict) else None
    if not url:
        raise ValueError("no picture of the day in the Wikimedia answer")
    name = str(img.get("title") or "").removeprefix("File:").rpartition(".")[0]
    # shortcut: first line of the artist text, cut at 40 characters; some authors put whole notes
    # there. Parse artist.html (span "licensetpl_attr") if that looks bad too often.
    artist = clean(str((img.get("artist") or {}).get("text") or "").strip().partition("\n")[0])
    artist = artist if len(artist) <= 40 else artist[:39] + "…"
    licence = clean((img.get("license") or {}).get("type"))
    return {"title": clean((img.get("description") or {}).get("text")) or name, "date": day.isoformat(),
            "credit": ", ".join(p for p in (artist, licence) if p), "url": str(url)}


def setup(api) -> None:
    @api.register_service("picture_of_day")
    class PictureOfDayService(api.Service):
        """Picture of the day as image asset <id>_image with title, source, date and credit."""

        help: ClassVar = {
            "en": 'A new picture every day: NASA\'s [Astronomy Picture of the Day]'
              '(https://apod.nasa.gov) or the [Wikimedia Commons picture of the day]'
              '(https://commons.wikimedia.org/wiki/Commons:Picture_of_the_day). Both are free.\n\n- '
              '**NASA:** works with the shared demo key (a few requests per hour per address). For '
              'your own free key, sign up at [api.nasa.gov](https://api.nasa.gov). On days with a '
              'video, its preview picture is shown, or the latest picture before it.\n- **Wikimedia:** '
              'no key needed.\n\nThe picture is downloaded only when it changes and stays in RAM, '
              'downscaled to the matrix size. Values: `{picture_of_day.title}`, '
              '`{picture_of_day.source}`, `{picture_of_day.date}`, `{picture_of_day.credit}`; the '
              'picture is the image `picture_of_day_image` (with another ID: `<id>_image`). Template: '
              '**Picture of the day**.',
            "de": 'Jeden Tag ein neues Bild: das [Astronomy Picture of the Day](https://apod.nasa.gov) '
              'der NASA oder das [Bild des Tages von Wikimedia Commons]'
              '(https://commons.wikimedia.org/wiki/Commons:Bild_des_Tages). Beide kostenlos.\n\n- '
              '**NASA:** klappt mit dem gemeinsamen Demo-Key (ein paar Anfragen pro Stunde und '
              'Adresse). Einen eigenen kostenlosen Key gibt es auf [api.nasa.gov](https://api.nasa.gov). '
              'An Tagen mit einem Video wird sein Vorschaubild gezeigt oder das letzte Bild davor.\n- '
              '**Wikimedia:** ohne Key.\n\nDas Bild wird nur geladen, wenn es sich ändert, und bleibt '
              'auf Matrixgröße verkleinert im RAM. Werte: `{picture_of_day.title}`, '
              '`{picture_of_day.source}`, `{picture_of_day.date}`, `{picture_of_day.credit}`; das '
              'Bild ist das Bild `picture_of_day_image` (bei anderer ID: `<id>_image`). Vorlage: '
              '**Bild des Tages**.',
        }

        source: Literal["wikimedia", "nasa"] = "wikimedia"
        nasa_key: SecretStr = Field(SecretStr(""), description="api.nasa.gov key; empty = DEMO_KEY")
        interval: float = Field(3600, ge=900, description="seconds between checks for a new picture")

        _url: str = PrivateAttr("")  # of the picture in the asset store
        _older: tuple = PrivateAttr(("", {}))  # (date of a video day, the latest picture before it)

        async def _apod(self) -> dict[str, Any]:
            # key in a header (api.data.gov accepts X-Api-Key): stays out of URLs and logs
            headers = {"X-Api-Key": self.nasa_key.get_secret_value() or "DEMO_KEY"}
            info = parse_apod(await api.get_json(APOD, headers, timeout=20))
            if info["url"]:
                return info
            if self._older[0] != info["date"]:  # asked once per video day: the demo key allows few requests
                day = dt.date.fromisoformat(info["date"])
                for back in range(1, 4):
                    older = parse_apod(await api.get_json(
                        f"{APOD}&date={day - dt.timedelta(days=back)}", headers, timeout=20))
                    if older["url"]:
                        break
                else:
                    raise ValueError("APOD had only videos in the last days")
                self._older = (info["date"], older)
            return dict(self._older[1])

        async def fetch(self) -> dict[str, Any]:
            if self.source == "nasa":
                info = await self._apod()
            else:
                day = dt.datetime.now(dt.UTC).date()  # Commons changes its picture at midnight UTC
                info = parse_wikimedia(await api.get_json(WIKIMEDIA.format(day), HEADERS, timeout=20), day)
            url = info.pop("url")
            if url != self._url:
                data = await api.get_bytes(url, HEADERS, timeout=30, limit=MAX_IMAGE)
                # decoding is the check: Pillow refuses non-images and decompression bombs
                img = await asyncio.to_thread(shrink, data, api.display_size)
                api.assets.put_memory(f"{self.id}_image", img)
                self._url = url  # after the download: a failed one is tried again next time
            return {**info, "source": SOURCES[self.source], "image": f"{self.id}_image"}
