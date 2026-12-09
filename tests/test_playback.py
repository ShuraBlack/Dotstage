import time

from PIL import Image

from dotstage.app import App
from dotstage.nodes import Context
from dotstage.nodes.base import Condition, bind, running
from dotstage.playback import cover_colors, position


def test_running_values_move_between_fetches(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(time, "time", lambda: clock[0])
    data = {f"s.{k}": v for k, v in position({"is_playing": True, "progress_ms": 83_000, "duration_ms": 200_000}).items()}
    assert bind("{s.position:m:ss} {s.progress:.3f} {s.length}", data) == "1:23 0.415 200.0"
    clock[0] += 10
    assert bind("{s.position:m:ss} {s.progress:.3f}", data) == "1:33 0.465"
    clock[0] += 1000
    assert bind("{s.position:m:ss} {s.progress}", data) == "3:20 1.0"  # stops at the end
    assert Condition(key="s.progress", op=">", value="0.9").check(data)
    paused = position({"is_playing": False, "progress_ms": 5_000, "duration_ms": 10_000})
    clock[0] += 60
    assert bind("{p:m:ss}", {"p": paused["position"]}) == "0:05"  # paused: it stays
    assert bind("{x:m:ss}", {"x": running(-3, 0)}) == "0:00"


def test_cover_colors():
    red = Image.new("RGB", (8, 8), (240, 30, 30))
    assert cover_colors(red, "#1ed760") == {"tint": "#540a0a", "accent": "#f01e1e"}
    assert cover_colors(Image.new("RGB", (8, 8), (128, 128, 128)), "#1ed760")["accent"] == "#1ed760"  # grey
    assert cover_colors(None, "#ffb347") == {"tint": "#000000", "accent": "#ffb347"}


def test_now_playing_templates_are_plain_elements_and_the_bar_moves(tmp_path, monkeypatch):
    app = App(tmp_path, backend="preview")
    app.assets.put_memory("spotify_cover", Image.new("RGB", (64, 64), (240, 30, 30)))
    clock = [1000.0]
    monkeypatch.setattr(time, "time", lambda: clock[0])
    values = {"is_playing": True, "title": "Song", "artist": "Band", "progress_ms": 0, "duration_ms": 100_000}
    data = {f"spotify.{k}": v for k, v in {**values, **position(values),
                                           **cover_colors(app.assets.image("spotify_cover"), "#1ed760")}.items()}
    for size in ((64, 32), (64, 64)):
        tpl = app.templates_for(size, "en")["spotify/now-playing"]
        assert "now_playing" not in {c["type"] for c in tpl["children"]}  # every part editable
        assert "media/now-playing" in app.templates_for(size, "en")
        lit = []
        for t in (0.0, 50.0):
            clock[0] = 1000 + t
            scene = app.scenes.parse_dict(tpl)
            scene.tick(t, Context(data=data, assets=app.assets), size)
            bar_y = 30 if size == (64, 32) else 62
            lit.append(sum(scene._layer.getpixel((x, bar_y))[1] > 150 for x in range(size[0])))  # green bar
        assert lit[0] < lit[1]  # half the song later, the bar is longer without a new fetch
