import datetime as dt
import logging
import sys
import time

import pytest
from fastapi.testclient import TestClient

from dotstage.app import App
from dotstage.mods_builtin.clocks import (
    GRIDS,
    WORDS,
    Pomodoro,
    PomodoroTimer,
    pong,
    pong_sizes,
    segments,
    target_time,
    time_words,
)
from dotstage.nodes import Context, Scene, from_dict
from dotstage.web.api import create_api

T = time.mktime((2026, 12, 5, 14, 32, 10, 0, 0, -1))  # Saturday 14:32:10, local time
ELEMENTS = [
    {"type": "word_clock"}, {"type": "word_clock", "lang": "de"}, {"type": "analog_clock"},
    {"type": "binary_clock"}, {"type": "nixie_clock", "format": "%H:%M:%S"},
    {"type": "countdown", "title": "Christmas"},
    {"type": "countdown", "target": "{var.timer_end}", "bar_color": "#ff7a18"},
    {"type": "countdown", "target": "{var.unset}"},
    {"type": "pomodoro"}, {"type": "pomodoro", "lang": "de", "rounds": 12},
]


def local(*parts: int) -> float:
    return time.mktime((*parts, *(0,) * (6 - len(parts)), 0, 0, -1))


@pytest.fixture
def app(tmp_path):
    return App(tmp_path, backend="preview")  # loads the built-in mods, which register the types


@pytest.fixture
def at_t(monkeypatch):
    monkeypatch.setattr(time, "time", lambda: T)


def test_word_clock_words():
    assert time_words("en", 14, 32) == ["IT", "IS", "HALF", "PAST", "TWO"]
    assert time_words("de", 14, 32) == ["ES", "IST", "HALB", "DREI"]
    assert time_words("en", 13, 2) == ["IT", "IS", "ONE", "OCLOCK"]
    assert time_words("de", 13, 4) == ["ES", "IST", "EIN", "UHR"]
    assert time_words("de", 0, 47) == ["ES", "IST", "VIERTEL", "VOR", "EINS"]
    assert time_words("de", 9, 25) == ["ES", "IST", "FÜNF_M", "VOR", "HALB", "ZEHN"]
    assert time_words("en", 23, 57) == ["IT", "IS", "FIVE_M", "TO", "TWELVE"]
    assert time_words("en", 8, 40) == ["IT", "IS", "TWENTY", "TO", "NINE"]


def test_word_positions_match_the_grids():
    for lang, words in WORDS.items():
        assert all(len(row) == 11 for row in GRIDS[lang]) and len(GRIDS[lang]) == 10
        for word, (r, c, n) in words.items():
            assert GRIDS[lang][r][c:c + n] == word.removesuffix("_M"), (lang, word)


def test_countdown_targets():
    assert target_time("1767225600", T) == 1767225600
    assert target_time("2026-12-24 18:00", T) == local(2026, 12, 24, 18)
    assert target_time("2026-12-24T18:00:00+00:00", T) == dt.datetime(2026, 12, 24, 18, tzinfo=dt.UTC).timestamp()
    assert target_time("12-24", T) == local(2026, 12, 24)
    assert target_time("12-24 18:30", T) == local(2026, 12, 24, 18, 30)
    assert target_time("11-01", T) == local(2027, 11, 1)  # passed this year: next year
    assert target_time("12-05", T) == local(2026, 12, 5)  # today: done for the whole day
    assert target_time("--", T) is None  # unset placeholder
    assert target_time("2026-13-01", T) is None


def test_countdown_segments():
    assert segments(90061) == [("1", "DAY"), ("01", "HRS"), ("01", "MIN")]
    assert segments(3 * 86400, "de") == [("3", "TAGE"), ("00", "STD"), ("00", "MIN")]
    assert segments(3725, "de") == [("1", "STD"), ("02", "MIN"), ("05", "SEK")]
    assert segments(59) == [("00", "MIN"), ("59", "SEC")]


def test_countdown_placeholder_bar_and_done(app):
    node = from_dict({"type": "countdown", "target": "{var.timer_end}", "bar_color": "#ff7a18"})
    ctx = Context(data={})
    assert node.state(T, ctx)[1] is None  # no timer set
    ctx.data["var.timer_end"] = T + 1500  # what POST /api/vars {"timer_end": "+25m"} stores
    assert node.state(T, ctx)[1:] == (1500, 1.0)
    assert node.state(T + 750, ctx)[1:] == (750, 0.5)  # bar: half of the time left
    ctx.data["var.timer_end"] = "2026-12-05T14:32:00"  # ISO works too
    assert node.state(T, ctx)[1] == "done"
    assert {node.state(T + i / 2, ctx)[2] for i in range(4)} == {True, False}  # blinks at first
    assert node.state(T + 120, ctx)[2] is False  # then stays on


@pytest.mark.parametrize("size", [(64, 32), (64, 64)])
def test_elements_render(app, at_t, caplog, size):
    ctx = Context(data={"var.timer_end": T + 100}, assets=app.assets)
    for spec in ELEMENTS:
        scene = Scene(children=[from_dict(spec)])
        with caplog.at_level(logging.ERROR):
            assert scene.tick(0, ctx, size)
        assert not caplog.records, spec
        assert scene._layer.size == size and scene._layer.convert("L").getbbox(), spec
        assert not scene.tick(0.6, ctx, size), spec  # same second: nothing to redraw


def test_word_clock_lights_the_right_letters(app, at_t):
    ctx = Context(assets=app.assets)
    scene = Scene(children=[from_dict({"type": "word_clock", "color": "#ffffff", "color2": None})])
    scene.tick(0, ctx, (64, 64))
    img = scene._layer.convert("RGB")
    lit = [(x, y) for y in range(64) for x in range(64) if img.getpixel((x, y)) == (255, 255, 255)]
    rows = sorted({(y - 2) // 6 for x, y in lit if 5 <= x < 58})  # grid starts at (5, 2), 5x6 cells
    assert rows == [0, 3, 4, 6]  # IT IS / HALF / PAST / TWO


def test_templates_validate_in_both_languages(app):
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("clocks/")}
            assert set(tpls) == {f"clocks/{n}" for n in
                                 ("word-clock", "analog", "binary", "nixie", "countdown", "timer", "pomodoro", "pong",
                                  "sunrise-alarm", "year-progress")}
            for tpl in tpls.values():
                app.scenes.parse_dict(tpl)
    de = app.templates_for((64, 64), "de")
    assert de["clocks/word-clock"]["name"] == "Wortuhr"
    assert de["clocks/word-clock"]["children"][1]["lang"] == "de"


def test_pong_misses_only_when_the_score_changes():
    w, h = 64, 32
    ball, pw, ph = pong_sizes(w, h)
    near, far = 1 + pw, w - 1 - pw - ball
    t0 = local(2026, 12, 5, 13, 58)
    out, turns, last = set(), 0, None
    for i in range(4 * 60 * 100):  # 13:58 to 14:02 at 100 fps
        now = t0 + i / 100
        x, y, left, right = pong(now, w, h)
        assert 0 <= y <= h - ball and 0 <= left <= h - ph and 0 <= right <= h - ph
        top = right if x > w / 2 else left
        covered = y < top + ph and y + ball > top
        if x > far + 1e-6 or x < near - 1e-6:  # past a paddle: it must have missed
            assert not covered
            out.add((time.localtime(now + 2).tm_min, "R" if x > w / 2 else "L"))
        if last and abs(x - last[0]) < 5 and (x - last[0]) * last[1] < 0:  # the ball turned: a hit
            assert covered
            turns += 1
        if last is None or abs(x - last[0]) < 5:
            last = (x, x - last[0] if last else 0)
        else:
            last = (x, 0)  # a serve from the middle
    assert out == {(59, "L"), (0, "R"), (1, "L"), (2, "L")}  # the left misses: minute point; the right: hour
    assert turns > 140


@pytest.mark.parametrize("size", [(64, 32), (64, 64)])
def test_pong_score_changes_with_the_time(app, monkeypatch, size):
    ctx = Context(assets=app.assets)

    def frame(t):
        monkeypatch.setattr(time, "time", lambda: t)
        scene = Scene(children=[from_dict({"type": "pong_clock", "color": "#000000"})])  # score only
        assert scene.tick(0, ctx, size)
        img = scene._layer.convert("L")
        w = size[0]
        return img.crop((0, 0, w // 2 - 3, size[1])).tobytes(), img.crop((w // 2 + 3, 0, w, size[1])).tobytes()

    before, after = frame(local(2026, 12, 5, 13, 59, 59) + 0.9), frame(local(2026, 12, 5, 14, 0, 0) + 0.1)
    assert before[0] != after[0] and before[1] != after[1]  # 13:59 -> 14:00
    before, after = frame(local(2026, 12, 5, 14, 0, 59) + 0.9), frame(local(2026, 12, 5, 14, 1, 0) + 0.1)
    assert before[0] == after[0] and before[1] != after[1]  # 14:00 -> 14:01


def test_pomodoro_state_machine():
    cfg, timer = Pomodoro(focus=25, short_break=5, long_break=15, rounds=2), PomodoroTimer()
    assert timer.remaining(0, cfg) == 1500 and not timer.running
    timer.start(1000, cfg)
    assert timer.remaining(1600, cfg) == 900 and not timer.due(2499) and timer.due(2500)
    timer.pause(1600, cfg)
    assert timer.remaining(5000, cfg) == 900  # paused: the time stands still
    timer.start(5000, cfg)
    assert timer.ends_at == 5900 and timer.state(5000, cfg)["total"] == 1500
    phases = []
    for _ in range(5):  # skip keeps it running, each phase from its full length
        timer.skip(6000, cfg)
        phases.append((timer.phase, timer.round, timer.remaining(6000, cfg)))
    assert phases == [("short", 1, 300), ("focus", 2, 1500), ("long", 2, 900), ("focus", 1, 1500), ("short", 1, 300)]
    assert timer.running
    timer.reset(7000, cfg)
    assert (timer.phase, timer.round, timer.running, timer.remaining(7000, cfg)) == ("focus", 1, False, 1500)


@pytest.fixture
def client(app):
    c = TestClient(create_api(app))
    assert c.post("/api/setup", json={"password": "secret123"}).status_code == 200
    return c


def test_pomodoro_routes(app, client):
    timer = sys.modules["dotstage_mods.clocks"].TIMER  # the module instance the app loaded
    url = "/api/ext/clocks/pomodoro/"
    assert TestClient(create_api(app)).get(url + "state").status_code == 401  # login required
    assert TestClient(create_api(app)).post(url + "start").status_code == 401
    assert client.get(url + "state").json() | {"color": None} == {
        "phase": "focus", "round": 1, "rounds": 4, "running": False, "left": 1500, "total": 1500, "lang": "en",
        "color": None}
    assert client.post(url + "start").json()["running"] is True
    assert app.ctx.data["pomodoro.running"] is True and app.ctx.data["pomodoro.phase"] == "focus"
    assert client.post(url + "pause").json()["running"] is False
    assert client.post(url + "skip").json()["phase"] == "short"
    assert client.post(url + "reset").json()["phase"] == "focus"
    assert client.post(url + "explode").status_code == 404
    assert "pomodoro.js" in client.get("/ext/clocks/").text  # the remote page
    assert client.get("/ext/clocks/pomodoro.js").status_code == 200
    # the scene's element sets the minutes; a phase that runs out waits for Start and says so
    app.scenes.save("pomo", app.scenes.parse_dict(
        {"type": "scene", "name": "P", "children": [{"type": "pomodoro", "focus": 1, "lang": "de"}]}))
    assert client.post(url + "start").json()["total"] == 60
    timer.ends_at = time.time() - 1
    state = client.get(url + "state").json()
    assert (state["phase"], state["running"], state["left"]) == ("short", False, 300)
    assert app.ctx.data["pomodoro.running"] is False
    assert app.notifications.items[0]["title"] == "Zeit für eine Pause"
