from PIL import Image

from dotstage.assets import AssetManager
from dotstage.nodes import Context, Scene, from_dict
from dotstage.nodes.primitives import fit_image


def test_fit_modes():
    src = Image.new("RGBA", (40, 20), (255, 0, 0, 255))
    assert fit_image(src, (10, 10), "cover").size == (10, 10)
    contained = fit_image(src, (10, 10), "contain")
    assert contained.size == (10, 10) and contained.getpixel((0, 0))[3] == 0  # letterbox
    assert fit_image(src, (10, 10), "none") is src


def test_slideshow_fades_between_images(tmp_path):
    assets = AssetManager(tmp_path)
    for name, color in [("a.png", (255, 0, 0)), ("b.png", (0, 0, 255))]:
        img = Image.new("RGB", (8, 8), color)
        path = tmp_path / "images" / name
        img.save(path)
    ctx = Context(assets=assets)
    scene = Scene(children=[from_dict({"type": "slideshow", "interval": 2, "fade": 1})])
    def pixel(t):
        scene.tick(t, ctx, (4, 4))
        return scene._layer.getpixel((0, 0))[:3]
    assert pixel(0) == (255, 0, 0)
    mid = pixel(2.5)
    assert 0 < mid[0] < 255 and 0 < mid[2] < 255  # cross-fade
    assert pixel(3.5) == (0, 0, 255)


def test_text_shadow():
    scene = Scene(children=[from_dict({"type": "rect", "w": 20, "h": 20, "fill": "#00ff00", "outline": None}),
                            from_dict({"type": "text", "text": "I", "color": "#ffffff", "shadow": "#000000"})])
    scene.tick(0, Context(), (20, 20))
    colors = {c for _, c in scene._layer.convert("RGB").getcolors()}
    assert (0, 0, 0) in colors and (255, 255, 255) in colors


def test_notification_overlay_and_list_render(tmp_path):
    from dotstage.app import App
    from dotstage.notifications import Notification

    app = App(tmp_path, backend="preview")
    app.notifications.push(Notification(title="Hallo", text="Welt", color="#ff0000", duration=3))
    import time as _t
    overlay = app.scenes.current(_t.monotonic())
    overlay.tick(0, app.ctx, (64, 32))
    img = overlay._layer.convert("RGB")
    assert img.getpixel((32, 0)) == (255, 0, 0)  # frame color bound from notify.last_color
    scene = Scene(children=[from_dict({"type": "notification_list"})])
    scene.tick(0, app.ctx, (64, 32))
    scene.tick(0.1, app.ctx, (64, 32))
    assert (255, 0, 0) in {c for _, c in scene._layer.convert("RGB").getcolors()}


def test_slideshow_does_not_read_the_folder_every_frame(tmp_path, monkeypatch):
    assets = AssetManager(tmp_path)
    Image.new("RGB", (8, 8), (255, 0, 0)).save(tmp_path / "images" / "a.png")
    listed, real = [], assets.files
    monkeypatch.setattr(assets, "files", lambda kind, builtin=False: listed.append(kind) or real(kind, builtin))
    scene = Scene(children=[from_dict({"type": "slideshow"})])
    for f in range(100):
        scene.tick(f / 25, Context(assets=assets), (4, 4))
    assert len(listed) <= 2  # was every update and every draw


def test_notifications_take_turns(tmp_path):
    import time as _t

    from dotstage.app import App
    from dotstage.notifications import Notification

    app = App(tmp_path, backend="preview")
    app.scenes.save("home", Scene())
    now, data = _t.monotonic(), app.ctx.data

    def push(title, duration):
        app.notifications.push(Notification(title=title, duration=duration))

    push("A", 600)
    first = app.scenes.current(now)
    push("B", 5)
    push("C", 5)
    assert app.scenes.current(now + 1) is first and data["notify.last_title"] == "A"
    assert data["notify.count"] == 3  # the list has them all at once
    second = app.scenes.current(now + 11)  # A had its turn, although it asked for 600 s
    assert second is not first and data["notify.last_title"] == "B"
    assert app.scenes.current(now + 15) is second
    app.scenes.current(now + 17)
    assert data["notify.last_title"] == "C"
    assert app.scenes.current(now + 23) is app.scenes.scenes["home"]

    push("alone", 600)
    alone = app.scenes.current(now + 24)
    assert app.scenes.current(now + 500) is alone  # nobody waits: stays for its full time
    push("late", 5)  # queued at about `now`: the display was off or busy until now + 700
    assert app.scenes.current(now + 700) is app.scenes.scenes["home"]
    assert data["notify.last_title"] == "late"

    push("D", 5)
    app.scenes.current(now + 1)
    push("E", 5)
    app.notifications.clear()
    assert app.scenes.current(now + 7) is app.scenes.scenes["home"]  # E is gone


def test_a_notification_replaces_other_overlays_at_once(tmp_path):
    import time as _t

    from dotstage.app import App
    from dotstage.notifications import Notification

    app = App(tmp_path, backend="preview")
    now, live = _t.monotonic(), Scene(name="live")
    app.scenes.show_overlay(live, 60, now)
    app.notifications.push(Notification(title="A"))
    assert app.scenes.current(now + 1) is not live
