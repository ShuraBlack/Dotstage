from dotstage.nodes import Context, Scene, from_dict
from dotstage.nodes import weather as W


def test_condition_mapping():
    assert [W.condition(c) for c in (0, 2, 3, 45, 63, 73, 96, None)] == [
        "clear", "partly", "cloudy", "fog", "rain", "snow", "storm", "clear"]


def test_sky_day_brighter_than_night():
    day_top, _ = W.sky_colors(12, 7, 19)
    night_top, _ = W.sky_colors(23, 7, 19)
    assert sum(day_top) > 3 * sum(night_top)
    assert W.sky_colors(7, 7, 19) != W.sky_colors(12, 7, 19)  # dawn differs from noon


def test_weather_scene_animates(monkeypatch):
    monkeypatch.setattr(W, "local_hour", lambda: 12.0)
    scene = Scene(children=[from_dict({"type": "sky"}), from_dict({"type": "weather_icon"})])
    ctx = Context(data={"weather.code": 61, "weather.is_day": True})
    frames = []
    for f in range(10):
        if scene.tick(f / 10, ctx, (32, 16)):
            frames.append(scene._layer.tobytes())
    assert len(set(frames)) > 3  # rain moves


def test_moon_phase_and_node():
    import datetime as dt

    from dotstage.services.builtin import _moon, moon_phase
    full = dt.datetime(2024, 1, 25, 17, 54, tzinfo=dt.UTC).timestamp()
    assert abs(moon_phase(full) - 0.5) < 0.02
    new = moon_phase(dt.datetime(2024, 1, 11, 11, 57, tzinfo=dt.UTC).timestamp())
    assert min(new, 1 - new) < 0.02
    assert _moon(full, "de") == {"moon_phase": 0.493, "moon_illumination": 100, "moon_name": "Vollmond"}
    assert _moon(full - 7.4 * 86400, "en")["moon_name"] == "first quarter"
    lit = lambda img: sum(img.getchannel("R").histogram()[201:])
    assert lit(W.moon_disc(16, 0.5)) > 150 and lit(W.moon_disc(16, 0.0)) == 0
    first = W.moon_disc(16, 0.25)  # waxing: right half lit
    assert first.getpixel((12, 8))[0] > 200 and first.getpixel((3, 8))[0] < 100
    scene = Scene(children=[from_dict({"type": "moon", "size": 16})])
    scene.tick(0, Context(data={"weather.moon_phase": 0.75}), (32, 16))
    assert scene._layer.getpixel((3, 8))[0] > 200  # waning: left half lit


def test_a_still_sky_is_not_redrawn_every_frame(monkeypatch):
    monkeypatch.setattr("dotstage.nodes.sky.local_hour", lambda: 12.0)
    scene = Scene(children=[from_dict({"type": "sky"})])
    ctx = Context(data={"weather.code": 0})  # clear day: nothing moves
    assert sum(scene.tick(f / 25, ctx, (32, 16)) for f in range(250)) <= 2  # was 10 a second
