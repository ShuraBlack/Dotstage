"""Rain in the next 2 hours from open-meteo.com's 15-minute forecast (no API key).

Data: rain_now (bool), rain_mm (mm in the current 15 minutes), total_mm (next 2 h), minutes (until
the rain starts or stops, None if nothing changes within 2 h), summary ("Rain in 30 min",
"Rain stops in 45 min", "Dry for 2 h", "Rain for 2 h") and _rain (8 values in mm, one per
15 minutes, for a `graph` with style bars).
"""

from __future__ import annotations

from typing import Any, ClassVar

from pydantic import Field

from dotstage.i18n import Lang

URL = "https://api.open-meteo.com/v1/forecast"
SLOTS = 8  # 15-minute steps = 2 hours
WET = 0.1  # mm per 15 minutes; below that it counts as dry
TEXT = {
    "en": {"starts": "Rain in {} min", "stops": "Rain stops in {} min", "dry": "Dry for 2 h", "wet": "Rain for 2 h"},
    "de": {"starts": "Regen in {} min", "stops": "Regen hört in {} min auf", "dry": "2 h trocken",
           "wet": "2 h Regen"},
}


def summarize(payload: Any, lang: str = "en") -> dict[str, Any]:
    """open-meteo's "minutely_15" block -> data keys, see the module docstring."""
    block = payload.get("minutely_15") if isinstance(payload, dict) else None
    rain = [v if isinstance(v, int | float) else 0.0 for v in (block or {}).get("precipitation") or []][:SLOTS]
    if not rain:
        raise ValueError("no 15-minute forecast for this place")
    texts = TEXT.get(lang, TEXT["en"])
    now = rain[0] >= WET
    # the first slot is the current quarter hour, so slot i starts in about i * 15 minutes
    change = next((i for i, v in enumerate(rain) if (v >= WET) != now), None)
    minutes = change * 15 if change is not None else None
    if minutes is None:
        summary = texts["wet" if now else "dry"]
    else:
        summary = texts["stops" if now else "starts"].format(minutes)
    return {"rain_now": now, "rain_mm": rain[0], "total_mm": round(sum(rain), 1), "minutes": minutes,
            "summary": summary, "_rain": rain}


def setup(api) -> None:
    @api.register_service("nowcast")
    class NowcastService(api.Service):
        """Rain in the next 2 hours in 15-minute steps, see the module docstring for the keys."""

        help: ClassVar = {
            "en": 'Rain in the next 2 hours from [open-meteo.com](https://open-meteo.com), free and '
              'without an API key. The 15-minute forecast is most precise in Central Europe and North '
              'America; elsewhere it is interpolated from hourly values.\n\n**Finding your '
              'coordinates:** right-click your place in [Google Maps](https://www.google.com/maps); '
              'the first menu entry shows latitude and longitude.\n\nValues: `{nowcast.summary}` '
              '(e.g. *Rain in 30 min*, *Dry for 2 h*), `{nowcast.rain_now}`, `{nowcast.rain_mm}` '
              '(mm in the current 15 minutes), `{nowcast.total_mm}` (next 2 h), `{nowcast.minutes}` '
              'and the list `nowcast._rain` (8 values in mm) for a `graph` with style *bars*. Give '
              'the service the ID `nowcast` to use the template **Rain forecast**.',
            "de": 'Regen in den nächsten 2 Stunden von [open-meteo.com](https://open-meteo.com), '
              'kostenlos und ohne API-Key. Die 15-Minuten-Vorhersage ist in Mitteleuropa und '
              'Nordamerika am genauesten; anderswo wird sie aus Stundenwerten interpoliert.\n\n'
              '**Koordinaten finden:** In [Google Maps](https://www.google.com/maps) mit der rechten '
              'Maustaste auf deinen Ort klicken; der erste Eintrag zeigt Breiten- und '
              'Längengrad.\n\nWerte: `{nowcast.summary}` (z. B. *Regen in 30 min*, *2 h trocken*), '
              '`{nowcast.rain_now}`, `{nowcast.rain_mm}` (mm in der aktuellen Viertelstunde), '
              '`{nowcast.total_mm}` (nächste 2 h), `{nowcast.minutes}` und die Liste '
              '`nowcast._rain` (8 Werte in mm) für einen `graph` mit Stil *bars*. Mit der ID '
              '`nowcast` passt die Vorlage **Regenvorschau**.',
        }

        latitude: float | None = Field(None, ge=-90, le=90, description="empty = location from the settings")
        longitude: float | None = Field(None, ge=-180, le=180, description="empty = location from the settings")
        lang: Lang = Field("en", description="language of the summary")
        interval: float = Field(600, ge=300)

        async def fetch(self) -> dict[str, Any]:
            lat, lon = self.place()
            data = await api.get_json(f"{URL}?latitude={lat}&longitude={lon}"
                                      f"&minutely_15=precipitation&forecast_minutely_15={SLOTS}&timezone=auto")
            return summarize(data, self.lang)
