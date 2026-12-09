import asyncio

from dotstage.app import App
from dotstage.nodes import Context, from_dict
from dotstage.nodes import weather as W
from dotstage.services import builtin

# trimmed open-meteo response (timezone=auto, forecast_days=4, forecast_hours=24)
PAYLOAD = {
    "current": {"temperature_2m": 21.3, "apparent_temperature": 20.1, "relative_humidity_2m": 64,
                "wind_speed_10m": 12.4, "weather_code": 2, "is_day": 1},
    "daily": {
        "time": ["2026-12-05", "2026-12-06", "2026-12-07", "2026-12-08"],
        "temperature_2m_min": [14.2, 12.8, None, 13.9],
        "temperature_2m_max": [23.1, 18.6, 17.9, 25.4],
        "sunrise": ["2026-12-05T08:05"] * 4, "sunset": ["2026-12-05T15:54"] * 4,
        "weather_code": [2, 61, 3, 0],
        "precipitation_probability_max": [10, 70, 20],  # shorter column: missing -> None
    },
    "hourly": {
        "time": [f"2026-12-05T{h % 24:02d}:00" for h in range(14, 38)],
        "temperature_2m": [20 - abs(i - 12) * 0.5 for i in range(24)],
        "weather_code": [2] * 24, "precipitation_probability": [5] * 24,
    },
}


def _fetch(monkeypatch, lang):
    async def fake_get_json(url, headers=None, timeout=10):
        assert "forecast_days=4" in url and "forecast_hours=24" in url
        return PAYLOAD

    monkeypatch.setattr(builtin, "get_json", fake_get_json)
    return asyncio.run(builtin.WeatherService(id="weather", lang=lang).fetch())


def test_weather_service_publishes_forecast(monkeypatch):
    out = _fetch(monkeypatch, "en")
    assert out["temp"] == 21.3 and out["today_max"] == 23.1 and out["sunrise"] == "08:05"  # unchanged keys
    assert 0 <= out["moon_phase"] < 1 and 0 <= out["moon_illumination"] <= 100 and out["moon_name"]
    assert [d["day"] for d in out["_daily"]] == ["Today", "Sun", "Mon", "Tue"]
    assert out["_daily"][1] == {"day": "Sun", "date": "2026-12-06", "code": 61, "min": 12.8, "max": 18.6,
                                "precip": 70}
    assert out["_daily"][2]["min"] is None and out["_daily"][3]["precip"] is None
    assert len(out["_hourly"]) == 24
    assert out["_hourly"][0] == {"hour": "14", "temp": 14.0, "code": 2, "precip": 5}
    assert out["_hourly"][10]["hour"] == "00"
    de = _fetch(monkeypatch, "de")
    assert [d["day"] for d in de["_daily"]] == ["Heute", "So", "Mo", "Di"]


def test_small_icons_cover_every_condition():
    for code in (0, 2, 3, 45, 61, 73, 95):
        icon = W.small_icon(W.condition(code))
        assert icon.size == (12, 12) and icon.getbbox()
    assert all(len(rows) == 12 and all(len(r) == 12 for r in rows) for rows in W._SMALL.values())


def _render(node: dict, data: dict, size):
    scene = from_dict({"type": "scene", "children": [node]})
    for f in range(3):
        scene.tick(f / 10, Context(data=data), size)
    return scene._layer.convert("RGB")


def test_forecast_widget_renders_and_survives_bad_data(monkeypatch):
    daily = _fetch(monkeypatch, "en")["_daily"]
    for size in ((64, 32), (64, 64)):
        img = _render({"type": "forecast", "days": 3}, {"weather._daily": daily}, size)
        assert img.getbbox()
        # the second column shows the rain icon: blue drops
        assert any(b > 200 and r < 120 for _, (r, g, b) in img.crop((21, 0, 42, 32)).getcolors())
    assert not _render({"type": "forecast"}, {}, (64, 32)).getbbox()  # no data yet: empty, no crash
    _render({"type": "forecast"}, {"weather._daily": ["x", {"day": None, "max": "?"}]}, (64, 32))


def test_forecast_templates_in_both_languages(tmp_path, monkeypatch):
    app = App(tmp_path, backend="preview")
    out = _fetch(monkeypatch, "de")
    data = {f"weather.{k}": v for k, v in out.items()}
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            for name in ("dotstage/forecast", "dotstage/sun-moon"):
                scene = app.scenes.parse_dict(app.templates_for(size, lang)[name])
                for f in range(3):
                    scene.tick(f / 10, Context(data=data), size)
                assert scene._layer.convert("RGB").getbbox()
    assert app.templates_for((64, 64), "de")["dotstage/forecast"]["name"] == "Vorhersage"
    assert app.templates_for((64, 32), "de")["dotstage/sun-moon"]["name"] == "Sonne & Mond"


def test_forecast_precip_color():
    daily = [{"day": "Mo", "code": 61, "max": 9, "min": 3, "precip": 80}]
    img = _render({"type": "forecast", "days": 1, "precip_color": "#ff00ff"}, {"weather._daily": daily}, (64, 64))
    assert (255, 0, 255) in {c for _, c in img.getcolors()}
