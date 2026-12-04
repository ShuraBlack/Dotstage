from pyxel.nodes import Context, Scene, from_dict
from pyxel.nodes import weather as W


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
