import contextlib
import socket
import sys
import threading
import time

import pytest

from dotstage.config import MatrixConfig
from dotstage.display import PreviewDisplay
from dotstage.engine import Engine
from dotstage.nodes import Context, Scene
from dotstage.scenes import Playlist, PlaylistItem, SceneManager


def test_rotation_and_the_idle_screen(tmp_path):
    from dotstage.scenes import Condition

    mgr = SceneManager(tmp_path)
    assert mgr.scenes == {}  # a fresh install has no scenes: the idle screen plays
    assert mgr.current(0).name == "Idle" and mgr.current(1) is mgr.idle()
    mgr.save("idle", Scene(name="Mine", duration=3))
    assert mgr.current(2) is mgr.scenes["idle"]  # your own look (System -> Screens)
    mgr.delete("idle")
    mgr.save("welcome", Scene())
    mgr.save_playlist(Playlist(items=[PlaylistItem(scene="welcome", when=Condition(key="nope"))]))
    assert mgr.current(3).name == "Idle"  # nothing played yet and nothing qualifies
    mgr.save("a", Scene(duration=5))
    mgr.save_playlist(Playlist(items=[PlaylistItem(scene="a", duration=1),
                                      PlaylistItem(scene="welcome"), PlaylistItem(scene="gone")]))
    assert mgr.current(0) is mgr.scenes["a"]
    assert mgr.current(0.5) is mgr.scenes["a"]
    assert mgr.current(1.0) is mgr.scenes["welcome"]
    mgr.pin("a")
    assert mgr.current(2) is mgr.scenes["a"]
    assert SceneManager(tmp_path).scenes.keys() == {"a", "welcome"}  # persisted


def test_saving_the_playlist_keeps_the_current_scene(tmp_path):
    from dotstage.scenes import Playlist, PlaylistItem

    mgr = SceneManager(tmp_path)
    for sid in ("a", "b", "c"):
        mgr.save(sid, Scene())
    mgr.save_playlist(Playlist(items=[PlaylistItem(scene="a", duration=10), PlaylistItem(scene="b")]))
    assert mgr.current(0) is mgr.scenes["a"]
    mgr.save_playlist(Playlist(items=[PlaylistItem(scene="a", duration=10), PlaylistItem(scene="c")]))
    assert mgr.current(1) is mgr.scenes["a"]  # no jump on every autosave
    assert mgr.current(10) is mgr.scenes["c"]  # the edited list from the next switch


def test_skip_goes_to_the_next_or_previous_entry_that_may_play(tmp_path):
    from dotstage.scenes import Condition

    data = {}
    mgr = SceneManager(tmp_path, data)
    for sid in ("a", "b", "c", "d"):
        mgr.save(sid, Scene(duration=10))
    mgr.save_playlist(Playlist(items=[PlaylistItem(scene="a"), PlaylistItem(scene="b", when=Condition(key="nope")),
                                      PlaylistItem(scene="c"), PlaylistItem(scene="d")]))
    playing = lambda now: (mgr.current(now), mgr.current_id())[1]
    assert playing(0) == "a"
    mgr.skip()
    assert playing(1) == "c"  # "b" may not play
    assert playing(10.9) == "c" and playing(11) == "d"  # its full time, then on as usual
    mgr.skip(back=True)
    assert playing(12) == "c"
    mgr.skip(back=True)
    assert playing(13) == "a"
    mgr.skip(back=True)
    assert playing(14) == "d"  # around the end
    assert playing(24) == "a"  # back counts once
    # while "only this while" entries hold, only between them
    mgr.save_playlist(Playlist(items=[PlaylistItem(scene="a"), *(
        PlaylistItem(scene=s, when=Condition(key="on"), trigger="while") for s in ("b", "c", "d"))]))
    data["on"] = True
    assert playing(25) == "b"
    mgr.skip(back=True)
    assert playing(26) == "d"
    mgr.skip()
    assert playing(27) == "b"


def test_scene_id_is_validated(tmp_path):
    with pytest.raises(ValueError):
        SceneManager(tmp_path).save("../evil", Scene())


def test_playlist_skips_items_whose_condition_fails(tmp_path):
    from dotstage.scenes import Condition, Playlist, PlaylistItem

    data = {"spotify.is_playing": False, "temp": 21.5, "mode": "Party"}
    mgr = SceneManager(tmp_path, data)
    mgr.save("welcome", Scene())
    mgr.save("music", Scene(duration=5))
    mgr.save_playlist(Playlist(items=[
        PlaylistItem(scene="welcome", duration=5),
        PlaylistItem(scene="music", when=Condition(key="spotify.is_playing")),
    ]))
    assert [mgr.current(t) for t in (0, 5, 10)] == [mgr.scenes["welcome"]] * 3  # music skipped
    data["spotify.is_playing"] = True
    assert mgr.current(15) is mgr.scenes["music"]
    assert mgr.upcoming(16)["next"] == "welcome"

    for cond, ok in [({"key": "temp", "op": ">", "value": "20"}, True), ({"key": "temp", "op": "<", "value": "x"}, False),
                     ({"key": "mode", "op": "==", "value": "party"}, True), ({"key": "temp", "op": "==", "value": "21.50"}, True),
                     ({"key": "nope", "op": "unset"}, True), ({"key": "nope", "op": "!=", "value": "a"}, True)]:
        assert Condition(**cond).check(data) == ok, cond

    mgr.save_playlist(Playlist(items=[PlaylistItem(scene="music", when=Condition(key="nope"))]))
    assert mgr.current(20) is mgr.scenes["music"]  # nothing qualifies: stay on the current scene


def test_playlist_time_windows(tmp_path, monkeypatch):
    import time

    from dotstage.config import TimeWindow
    from dotstage.scenes import Playlist, PlaylistItem

    mgr = SceneManager(tmp_path)
    mgr.save("welcome", Scene())
    mgr.save("morning", Scene(duration=5))
    mgr.save_playlist(Playlist(items=[
        PlaylistItem(scene="welcome", duration=5),
        PlaylistItem(scene="morning", window=TimeWindow(start="06:00", end="09:00", days=[0, 1, 2, 3, 4])),
    ]))
    clock = time.strptime("2026-12-07 07:30", "%Y-%m-%d %H:%M")  # Monday
    monkeypatch.setattr(time, "localtime", lambda *a: clock)
    assert [mgr.current(t) for t in (0, 5)] == [mgr.scenes["welcome"], mgr.scenes["morning"]]
    clock = time.strptime("2026-12-12 07:30", "%Y-%m-%d %H:%M")  # Saturday: weekdays only
    assert [mgr.current(t) for t in (10, 15)] == [mgr.scenes["welcome"]] * 2


def test_overlay_then_back(tmp_path):
    mgr = SceneManager(tmp_path)
    mgr.save("welcome", Scene())
    overlay = Scene(name="ring")
    mgr.show_overlay(overlay, 2, now=0)
    assert mgr.current(1) is overlay
    assert mgr.current(3) is mgr.scenes["welcome"]


def test_engine_only_pushes_changed_frames(tmp_path):
    mgr = SceneManager(tmp_path)
    mgr.save("static", Scene(children=[]))
    mgr.pin("static")
    engine = Engine(PreviewDisplay(MatrixConfig(rows=8, cols=8)), mgr, Context())
    assert engine.step(0)
    assert not engine.step(0.1)
    assert engine.frame.size == (8, 8)


def test_paused_engine_shows_nothing_then_redraws(tmp_path):
    import time

    shown = []
    display = PreviewDisplay(MatrixConfig(rows=8, cols=8))
    display.show = shown.append
    mgr = SceneManager(tmp_path)
    mgr.save("static", Scene(background="#ff0000", children=[]))
    mgr.pin("static")
    engine = Engine(display, mgr, Context(), fps=100)
    engine.start()

    def wait_for(n):
        deadline = time.monotonic() + 5
        while len(shown) < n and time.monotonic() < deadline:
            time.sleep(0.01)
        time.sleep(0.1)  # and no frame more

    wait_for(1)
    assert len(shown) == 1  # static scene: drawn once
    engine.paused = True
    wait_for(2)
    assert len(shown) == 2 and shown[-1].getbbox() is None  # cleared once, not frozen on the last frame
    shown.clear()
    engine.paused = False
    wait_for(1)
    engine.stop()
    assert len(shown) == 1  # redrawn after the pause although nothing changed


def test_transitions_start_and_end_on_the_scenes():
    from PIL import Image

    from dotstage.transitions import TRANSITIONS

    a, b = Image.new("RGB", (8, 4), (255, 0, 0)), Image.new("RGB", (8, 4), (0, 0, 255))
    for name, fn in TRANSITIONS.items():
        assert fn(a, b, 0).tobytes() == a.tobytes(), name
        assert fn(a, b, 1).tobytes() == b.tobytes(), name
        assert fn(a, b, 0.5).size == (8, 4), name


def test_engine_blends_into_the_next_scene(tmp_path):
    mgr = SceneManager(tmp_path)
    mgr.save("red", Scene(background="#ff0000", children=[]))
    mgr.save("blue", Scene(background="#0000ff", children=[], transition="fade", transition_time=1))
    mgr.pin("red")
    engine = Engine(PreviewDisplay(MatrixConfig(rows=8, cols=8)), mgr, Context(),
                    transition=lambda: ("none", 0))
    engine.step(0)
    mgr.pin("blue")
    assert engine.step(10.5)  # transition starts at 10.5
    assert engine.step(11.0)
    r, _, b = engine.frame.getpixel((0, 0))
    assert 0 < r < 255 and 0 < b < 255  # halfway: a mix of both
    assert engine.step(11.6)
    assert engine.frame.getpixel((0, 0)) == (0, 0, 255)  # done: clean new scene
    assert not engine.step(11.7)  # and quiet again


def test_boot_screen_plays_builtin_animation(tmp_path):
    from dotstage.boot import BootScreen

    shown = []

    class Display:
        width, height = 64, 64

        def show(self, frame):
            shown.append(frame)

    boot = BootScreen.start(Display(), "dotstage", tmp_path)
    boot.finish(max_wait=0.2)
    assert shown and shown[0].size == (64, 64)
    assert BootScreen.start(Display(), "", tmp_path) is None
    assert BootScreen.start(Display(), "missing", tmp_path) is None


def test_idle_screen_types_welcome(monkeypatch):
    from dotstage.nodes.base import REGISTRY
    from dotstage.screens import idle_template as default_scene

    monkeypatch.setitem(REGISTRY, "animated_text", object)
    text = default_scene((64, 64))["children"][0]
    assert (text["type"], text["text"], text["animation"]) == ("animated_text", "Welcome", "typewriter")
    assert (text["x"], text["y"]) == (32, 27)  # centered on the matrix
    monkeypatch.delitem(REGISTRY, "animated_text")
    assert default_scene((64, 32))["children"][0]["type"] == "clock"  # textfx mod off: still loads


def test_every_template_loads_in_both_sizes_and_languages(tmp_path):
    from dotstage.app import App

    app = App(tmp_path, backend="preview")
    assert not [m.error for m in app.mods.mods.values() if m.error]
    names = set()
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            for name, tpl in app.templates_for(size, lang).items():
                app.scenes.parse_dict(tpl)  # unknown element types or fields fail here
                names.add(name)
    assert {"dotstage/morning", "dotstage/night-clock", "effects/ambient", "textfx/party"} <= names


def test_playlist_triggers_jump_in_and_hold(tmp_path):
    from dotstage.scenes import Condition

    data = {}
    mgr = SceneManager(tmp_path, data)
    for sid in ("welcome", "a", "bell", "print"):
        mgr.save(sid, Scene(duration=10))
    mgr.save_playlist(Playlist(items=[
        PlaylistItem(scene="welcome", duration=10), PlaylistItem(scene="a", duration=10),
        PlaylistItem(scene="bell", duration=3, when=Condition(key="door.ring"), trigger="once"),
        PlaylistItem(scene="print", duration=5, when=Condition(key="printer.printing"), trigger="while"),
    ]))
    assert mgr.current(0) is mgr.scenes["welcome"]
    data["door.ring"] = True  # becomes true: jumps in at once, for its own duration
    assert mgr.current(1) is mgr.scenes["bell"]
    assert mgr.current(3.9) is mgr.scenes["bell"]
    assert mgr.current(4) is not mgr.scenes["bell"]  # still true, but it fired already
    data["door.ring"] = False
    assert mgr.current(5) is not mgr.scenes["bell"]

    data["printer.printing"] = True  # holds: only this scene, as long as it lasts
    assert [mgr.current(t) for t in (6, 12, 30)] == [mgr.scenes["print"]] * 3
    data["door.ring"] = True  # a "once" trigger still gets its turn
    assert mgr.current(31) is mgr.scenes["bell"]
    assert mgr.current(35) is mgr.scenes["print"]
    data["printer.printing"] = False
    assert mgr.current(41) in (mgr.scenes["welcome"], mgr.scenes["a"])  # back to the rotation


def test_own_screens_render_and_stay_out_of_the_rotation(tmp_path):
    import time

    from dotstage import screens
    from dotstage.scenes import SCREENS

    mgr = SceneManager(tmp_path, size=(64, 32))
    mgr.save("welcome", Scene())
    for screen in SCREENS:  # the built-in looks load as scenes, for both sizes
        mgr.save(screen, mgr.parse_dict(screens.template(screen, (64, 32))))
        mgr.parse_dict(screens.template(screen, (64, 64)))
    assert {i.scene for i in mgr._rotation()} == {"welcome"}  # empty playlist: all but the screens

    shown = []
    display = PreviewDisplay(MatrixConfig(rows=32, cols=64))
    display.show = shown.append
    screen = screens.SceneScreen(display, Scene(background="#ff0000", duration=0.2, children=[]), Context())
    time.sleep(0.1)
    screen.finish()
    assert shown and shown[0].getpixel((0, 0)) == (255, 0, 0) and not screen._thread.is_alive()


def test_engine_notices_a_stuck_render_thread(tmp_path, monkeypatch):
    from dotstage import engine as engine_mod

    engine = Engine(PreviewDisplay(MatrixConfig(rows=8, cols=8)), SceneManager(tmp_path), Context())
    assert not engine.alive()  # not started
    release = threading.Event()
    monkeypatch.setattr(engine_mod, "HANG", 0.3)
    engine.start()
    try:
        time.sleep(0.5)
        assert engine.alive()
        monkeypatch.setattr(engine, "step", lambda now: release.wait(10))
        time.sleep(0.6)
        assert not engine.alive()
        release.set()
        time.sleep(0.2)
        assert engine.alive()
    finally:
        release.set()
        engine.stop()
    assert not engine.alive()


def test_watchdog_only_reports_while_the_render_thread_lives(tmp_path, monkeypatch):
    import asyncio

    from dotstage import app as app_mod

    app = app_mod.App(tmp_path, backend="preview")
    sent = []
    monkeypatch.setattr(app_mod.sysinfo, "sd_notify", sent.append)

    async def once():
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(app._watchdog(), 0.05)

    monkeypatch.setattr(app.engine, "alive", lambda: True)
    asyncio.run(once())
    assert sent == ["WATCHDOG_USEC=120000000", "WATCHDOG=1"]
    sent.clear()
    monkeypatch.setattr(app.engine, "alive", lambda: False)
    asyncio.run(once())
    assert sent == ["WATCHDOG_USEC=120000000"]


@pytest.mark.skipif(not hasattr(socket, "AF_UNIX") or sys.platform == "win32", reason="needs unix sockets")
def test_sd_notify(tmp_path, monkeypatch):
    from dotstage.sysinfo import sd_notify

    path = str(tmp_path / "s")
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as srv:
        srv.bind(path)
        monkeypatch.setenv("NOTIFY_SOCKET", path)
        sd_notify("WATCHDOG=1")
        assert srv.recv(100) == b"WATCHDOG=1"
    sd_notify("WATCHDOG=1")  # nobody listens: only a log line
    monkeypatch.delenv("NOTIFY_SOCKET")
    sd_notify("WATCHDOG=1")


def test_playlists_switch_by_time_window(tmp_path, monkeypatch):
    from dotstage.config import TimeWindow

    def at(hhmm, on=True):
        clock = time.strptime(f"2026-12-07 {hhmm}", "%Y-%m-%d %H:%M")
        monkeypatch.setattr(time, "localtime", lambda *a: clock)
        mgr.follow_plan(on)
        return mgr.active

    mgr = SceneManager(tmp_path)
    mgr.save("welcome", Scene())
    for pid in ("day", "guests"):
        mgr.save_playlist(Playlist(name=pid), pid)
    mgr.save_playlist(Playlist(name="night", windows=[TimeWindow(start="20:00", end="06:00")]), "night")
    mgr.select_playlist("day")
    assert [at(t) for t in ("12:00", "20:00", "23:00", "05:59", "06:00")] == ["day", "night", "night", "night", "day"]

    at("21:00")
    mgr.select_playlist("guests")  # by hand while the window is open: until it closes
    assert at("22:00") == "guests" and at("07:00") == "day"
    mgr.select_playlist("night")  # by hand before its window: stays, and "day" remains the normal one
    assert at("12:00") == "night" and at("20:00") == "night" and at("06:00") == "day"
    mgr.select_playlist("guests")  # no window open: the new normal one
    assert at("20:00") == "night" and at("06:00") == "guests"

    at("20:00")
    with pytest.raises(ValueError):
        mgr.delete_playlist("guests")  # plays again in the morning
    assert SceneManager(tmp_path).active == "guests"  # restarted: not stuck on the planned one
    assert at("21:00", on=False) == "guests"  # schedule switched off
    mgr.select_playlist("day")
    assert at("22:00", on=False) == "day" and at("22:00") == "night"
    assert SceneManager(tmp_path).normal == "day"


def test_playlist_item_with_several_conditions(tmp_path):
    from dotstage.scenes import Condition

    now = time.localtime()
    item = PlaylistItem(scene="a", when=Condition(key="x"), also=[Condition(key="y"), Condition(key="z", op="unset")])
    assert not item.plays({"x": 1}, now) and item.plays({"x": 1, "y": 1}, now)
    assert not item.plays({"x": 1, "y": 1, "z": 1}, now)
    item.match = "any"
    assert item.plays({"y": 1, "z": 1}, now) and not item.plays({"z": 1}, now)

    data = {}
    mgr = SceneManager(tmp_path, data)
    mgr.save("welcome", Scene(duration=10))
    mgr.save("bell", Scene(duration=3))
    mgr.save_playlist(Playlist(items=[PlaylistItem(scene="welcome"), PlaylistItem(
        scene="bell", trigger="once", when=Condition(key="door.ring"), also=[Condition(key="home.awake")])]))
    mgr.current(0)
    data["door.ring"] = True
    assert mgr.current(1) is mgr.scenes["welcome"]
    data["home.awake"] = True
    assert mgr.current(2) is mgr.scenes["bell"]
    assert mgr.rename_service("home", "house")[1] == ["default"]
    assert mgr.playlist.items[1].also[0].key == "house.awake"


def test_brightness_reaches_a_static_scene(tmp_path):
    mgr = SceneManager(tmp_path)
    mgr.save("static", Scene(children=[]))
    mgr.pin("static")
    display = PreviewDisplay(MatrixConfig(rows=8, cols=8))
    engine = Engine(display, mgr, Context())
    assert engine.step(0) and not engine.step(0.1)
    display.set_brightness(20)
    assert engine.step(0.2) and not engine.step(0.3)  # shown again once


def test_the_schedule_survives_a_full_sd_card(tmp_path, monkeypatch):
    import asyncio
    import datetime

    from dotstage import app as app_module
    from dotstage import scenes
    from dotstage.app import App

    app = App(tmp_path, backend="preview")
    app.scenes.save_playlist(Playlist(windows=[{"start": "00:00", "end": "23:59", "days": [datetime.date.today().weekday()]}]), "day")
    monkeypatch.setattr(scenes.TimeWindow, "active", lambda self, t: True)

    def full(path, data):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(scenes, "write_atomic", full)
    app.settings.matrix.brightness = 33
    real, rounds = asyncio.sleep, []

    async def sleep(seconds):
        rounds.append(seconds)
        await real(0 if len(rounds) < 3 else 60)

    async def run():
        monkeypatch.setattr(app_module.asyncio, "sleep", sleep)
        task = asyncio.create_task(app._schedule())
        for _ in range(20):
            await real(0)
        assert not task.done()
        task.cancel()

    asyncio.run(run())
    assert app.display.brightness == 33 and app.scenes.active == "day"


def test_once_triggers_that_come_true_together_take_turns(tmp_path):
    from dotstage.scenes import Condition

    data = {}
    mgr = SceneManager(tmp_path, data)
    for sid in ("a", "bell", "mail", "print"):
        mgr.save(sid, Scene(duration=100))
    mgr.save_playlist(Playlist(items=[PlaylistItem(scene="a"), *(
        PlaylistItem(scene=s, duration=3, when=Condition(key=s), trigger="once") for s in ("bell", "mail", "print"))]))
    assert mgr.current(0) is mgr.scenes["a"]
    data.update(bell=1, mail=1, print=1)
    assert [mgr.current(t) for t in (1, 1.1, 3.9)] == [mgr.scenes["bell"]] * 3
    data["mail"] = 0  # over before its turn
    assert [mgr.current(t) for t in (4.1, 7)] == [mgr.scenes["print"]] * 2
    assert mgr.current(7.2) is mgr.scenes["a"] or mgr._oneshot is False  # each only once
    assert not mgr._late


def test_clearing_notifications_takes_the_one_on_screen_away(tmp_path):
    from dotstage.app import App
    from dotstage.notifications import Notification

    app = App(tmp_path, backend="preview")
    app.notifications.push(Notification(title="Hi", duration=60))
    now = time.monotonic()
    shown = app.scenes.current(now)
    assert app.scenes._overlay
    app.notifications.clear()
    assert app.scenes.current(now + 0.1) is not shown
