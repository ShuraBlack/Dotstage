"""Air quality and pollen from open-meteo.com (no API key, pollen only in Europe).

Data: aqi, aqi_level (0-5), aqi_text, aqi_color, aqi_index, european_aqi, us_aqi, pm2_5, pm10,
no2, ozone, uv; pollen (name of the strongest type, "" without data), pollen_level (0-4),
pollen_text, pollen_color, pollen_value and _pollen (list of {name, value, level, text, color}).
"""

from __future__ import annotations

from typing import Any, ClassVar, Literal

from PIL import ImageColor
from pydantic import Field, PrivateAttr

from dotstage.i18n import Lang
from dotstage.nodes.primitives import color

URL = "https://air-quality-api.open-meteo.com/v1/air-quality"

# Upper bounds of each level (the last one is only for drawing) and the official colors.
AQI = {
    "european": ((0, 20, 40, 60, 80, 100, 150),
                 ("#50f0e6", "#50ccaa", "#f0e641", "#ff5050", "#960032", "#7d2181")),
    "us": ((0, 50, 100, 150, 200, 300, 500),
           ("#00e400", "#ffff00", "#ff7e00", "#ff0000", "#8f3f97", "#7e0023")),
}
AQI_TEXT = {
    "european": {"en": ("good", "fair", "moderate", "poor", "very poor", "extremely poor"),
                 "de": ("gut", "mittel", "mäßig", "schlecht", "sehr schlecht", "extrem schlecht")},
    "us": {"en": ("good", "moderate", "unhealthy for sensitive groups", "unhealthy", "very unhealthy",
                  "hazardous"),
           "de": ("gut", "mäßig", "ungesund für Empfindliche", "ungesund", "sehr ungesund", "gefährlich")},
}

# grains/m³ up to which a type counts as low / moderate / high (above: very high).
# shortcut: rough thresholds after common European pollen scales, the same all year and everywhere;
# use regional scales if users report that levels feel off.
POLLEN = {
    "alder": ("Alder", "Erle", (10, 50, 100)),
    "birch": ("Birch", "Birke", (10, 50, 100)),
    "grass": ("Grass", "Gräser", (5, 20, 50)),
    "mugwort": ("Mugwort", "Beifuß", (5, 15, 50)),
    "olive": ("Olive", "Olive", (10, 50, 200)),
    "ragweed": ("Ragweed", "Ambrosia", (5, 15, 50)),
}
POLLEN_TEXT = {"en": ("none", "low", "moderate", "high", "very high"),
               "de": ("keine", "gering", "mäßig", "hoch", "sehr hoch")}
POLLEN_COLORS = ("#3a3f4a", "#3ddc97", "#ffd166", "#ff8c42", "#ff4d4d")


def aqi_level(value: float, index: str = "european") -> int:
    bounds = AQI[index][0]
    return next((i for i in range(5) if value <= bounds[i + 1]), 5)


def pollen_level(value: float, kind: str) -> int:
    if value < 1:
        return 0
    return next((i + 1 for i, top in enumerate(POLLEN[kind][2]) if value <= top), 4)


def summarize(cur: dict[str, Any], index: str = "european", lang: str = "en") -> dict[str, Any]:
    """open-meteo's "current" block -> data keys."""
    de = lang == "de"
    aqi = cur.get(f"{index}_aqi")
    out: dict[str, Any] = {
        "european_aqi": cur.get("european_aqi"), "us_aqi": cur.get("us_aqi"), "aqi_index": index,
        "pm2_5": cur.get("pm2_5"), "pm10": cur.get("pm10"), "no2": cur.get("nitrogen_dioxide"),
        "ozone": cur.get("ozone"), "uv": cur.get("uv_index"),
    }
    if aqi is not None:
        level = aqi_level(aqi, index)
        out |= {"aqi": aqi, "aqi_level": level, "aqi_text": AQI_TEXT[index][lang][level],
                "aqi_color": AQI[index][1][level]}
    else:
        out |= {"aqi_text": "-", "aqi_color": "#555555"}
    pollen = []
    for kind, (en, de_name, _) in POLLEN.items():
        value = cur.get(f"{kind}_pollen")
        if value is None:  # outside Europe, or out of season for olive/ragweed in some areas
            continue
        level = pollen_level(value, kind)
        pollen.append({"name": de_name if de else en, "value": value, "level": level,
                       "text": POLLEN_TEXT[lang][level], "color": POLLEN_COLORS[level]})
    pollen.sort(key=lambda p: (-p["level"], -p["value"]))
    top = pollen[0] if pollen and pollen[0]["level"] else None
    out |= {"_pollen": pollen, "pollen": top["name"] if top else "",
            "pollen_level": top["level"] if top else 0,
            "pollen_text": top["text"] if top else (POLLEN_TEXT[lang][0] if pollen else "-"),
            "pollen_color": top["color"] if top else POLLEN_COLORS[0],
            "pollen_value": top["value"] if top else 0}
    return out


def _dim(c: str, f: float) -> tuple[int, int, int]:
    r, g, b = ImageColor.getrgb(c)[:3]
    return (round(r * f), round(g * f), round(b * f))


def setup(api) -> None:
    @api.register_service("air")
    class AirService(api.Service):
        """Air quality index, particulate matter, ozone, UV and pollen for one place."""

        help: ClassVar = {
            "en": 'Air quality and pollen from [open-meteo.com](https://open-meteo.com/en/docs/'
              'air-quality-api), free and without an API key.\n\n**Finding your coordinates:** '
              'right-click your place in [Google Maps](https://www.google.com/maps); the first menu '
              'entry shows latitude and longitude. Or search on '
              '[latlong.net](https://www.latlong.net).\n\n- **AQI scale:** *european* (0-100+, '
              'levels good, fair, moderate, poor, very poor) or *us* (0-500).\n- **Pollen** (alder, '
              'birch, grass, mugwort, olive, ragweed) is only available in Europe and in season; '
              'elsewhere the pollen values stay empty.\n\nThe data is updated hourly, so an interval '
              'of 30-60 minutes is enough. Values: `{air.aqi}`, `{air.aqi_text}`, `{air.pm2_5}`, '
              '`{air.pm10}`, `{air.uv}`, `{air.pollen}` (strongest type) and `{air.pollen_text}`. '
              'Give the service the ID `air` to use the templates **Air quality** and **Pollen**.',
            "de": 'Luftqualität und Pollenflug von [open-meteo.com](https://open-meteo.com/en/docs/'
              'air-quality-api), kostenlos und ohne API-Key.\n\n**Koordinaten finden:** In [Google '
              'Maps](https://www.google.com/maps) mit der rechten Maustaste auf deinen Ort klicken; '
              'der erste Eintrag zeigt Breiten- und Längengrad. Oder auf '
              '[latlong.net](https://www.latlong.net) suchen.\n\n- **AQI-Skala:** *european* '
              '(0-100+, Stufen gut, mittel, mäßig, schlecht, sehr schlecht) oder *us* (0-500).\n- '
              '**Pollen** (Erle, Birke, Gräser, Beifuß, Olive, Ambrosia) gibt es nur in Europa und '
              'während der Saison; anderswo bleiben die Pollenwerte leer.\n\nDie Daten werden '
              'stündlich aktualisiert, ein Intervall von 30-60 Minuten genügt. Werte: `{air.aqi}`, '
              '`{air.aqi_text}`, `{air.pm2_5}`, `{air.pm10}`, `{air.uv}`, `{air.pollen}` (stärkste '
              'Art) und `{air.pollen_text}`. Mit der ID `air` passen die Vorlagen **Luftqualität** '
              'und **Pollen**.',
        }

        latitude: float | None = Field(None, ge=-90, le=90, description="empty = location from the settings")
        longitude: float | None = Field(None, ge=-180, le=180, description="empty = location from the settings")
        aqi_index: Literal["european", "us"] = Field("european", description="scale of aqi and its levels")
        lang: Lang = Field("en", description="language of the level texts")
        interval: float = Field(1800, ge=300)

        async def fetch(self) -> dict[str, Any]:
            lat, lon = self.place()
            fields = ["european_aqi", "us_aqi", "pm10", "pm2_5", "nitrogen_dioxide", "ozone", "uv_index",
                      *(f"{k}_pollen" for k in POLLEN)]
            data = await api.get_json(f"{URL}?latitude={lat}&longitude={lon}"
                                      f"&current={','.join(fields)}&timezone=auto")
            return summarize((data or {}).get("current") or {}, self.aqi_index, self.lang)

    @api.register_node("aqi_gauge")
    class AqiGauge(api.Node):
        """Air quality index on the official color scale (six levels) with a marker at the
        current value. w of 0 = to the parent's edge."""

        service: str = "air"
        w: int = Field(0, ge=0)
        h: int = Field(6, ge=3, le=16)
        dim: float = Field(0.3, ge=0, le=1, description="brightness of the other levels")
        marker_color: str = "#ffffff"
        update_hz: float = Field(0.5, ge=0)

        _state: tuple = PrivateAttr(())

        def bounds(self, ctx, parent):
            return (self.x, self.y, self.w or parent[0] - self.x, self.h)

        def update(self, now, ctx):
            state = (ctx.data.get(f"{self.service}.aqi"), ctx.data.get(f"{self.service}.aqi_index", "european"))
            if state != self._state:
                self._state = state
                self.mark_dirty()

        def draw(self, img, draw, ctx):
            value, index = self._state or (None, "european")
            bounds, colors = AQI.get(index, AQI["european"])
            w, x0, y0 = self.w or img.width - self.x, self.x, self.y + 2  # 2 rows for the marker
            level = aqi_level(value, index) if isinstance(value, int | float) else -1
            edges = [x0 + round(i * (w + 1) / 6) for i in range(7)]  # 1 px gap between levels
            for i, c in enumerate(colors):
                fill = ImageColor.getrgb(c) if i == level else _dim(c, self.dim)
                draw.rectangle((edges[i], y0, edges[i + 1] - 2, self.y + self.h - 1), fill=fill)
            if level < 0:
                return
            frac = min(1.0, max(0.0, (value - bounds[level]) / (bounds[level + 1] - bounds[level])))
            mx = edges[level] + round(frac * (edges[level + 1] - edges[level] - 2))
            mc = color(self.marker_color, ctx)
            draw.line((mx - 1, self.y, mx + 1, self.y), fill=mc)
            draw.line((mx, self.y, mx, self.y + self.h - 1), fill=mc)

    @api.register_node("pollen_bars")
    class PollenBars(api.Node):
        """Pollen types, strongest first: name and a four-step bar that lights up green, yellow,
        orange and red with the level. w of 0 = to the parent's edge."""

        service: str = "air"
        font: str = "4x6"
        lines: int = Field(3, ge=1, le=6)
        w: int = Field(0, ge=0)
        color: str = "#c8d0dc"
        track: str = "#1e222b"
        empty_text: str = Field("No pollen data", description="outside Europe there is no pollen data")
        empty_color: str = "#555555"
        update_hz: float = Field(0.5, ge=0)

        _items: Any = PrivateAttr(None)

        def bounds(self, ctx, parent):
            row = ctx.font(self.font).getbbox("Ag")[3] + 2
            return (self.x, self.y, self.w or parent[0] - self.x, row * self.lines - 2)

        def update(self, now, ctx):
            items = ctx.data.get(f"{self.service}._pollen")
            if items is not self._items:  # the service publishes a new list on every fetch
                self._items = items
                self.mark_dirty()

        def draw(self, img, draw, ctx):
            font = ctx.font(self.font)
            fh = font.getbbox("Ag")[3]
            items = (self._items or [])[: self.lines]
            if not items:
                draw.text((self.x, self.y), self.empty_text, fill=color(self.empty_color, ctx), font=font)
                return
            w = self.w or img.width - self.x
            label_w = max(int(font.getlength(str(p.get("name", "")))) for p in items) + 2
            seg = max(2, (w - label_w + 1) // 4)
            for row, p in enumerate(items):
                y = self.y + row * (fh + 2)
                draw.text((self.x, y), str(p.get("name", "")), fill=color(self.color, ctx), font=font)
                for i in range(4):
                    x = self.x + label_w + i * seg
                    fill = POLLEN_COLORS[i + 1] if i < p.get("level", 0) else self.track
                    draw.rectangle((x, y + 1, x + seg - 2, y + fh - 2), fill=fill)
