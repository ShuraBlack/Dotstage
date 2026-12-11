import shutil
import subprocess
import time

import pytest

from dotstage.assets import AssetManager
from dotstage.nodes import Context, Scene, from_dict
from dotstage.nodes.video import ffmpeg_filter

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")


def test_filter_strings():
    assert "crop=64:32" in ffmpeg_filter("cover", 64, 32, 25)
    assert "pad=64:32" in ffmpeg_filter("contain", 64, 32, 25)


def test_video_plays_and_stops(tmp_path):
    assets = AssetManager(tmp_path)
    # 2 s test pattern: red, then blue
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=red:s=160x90:d=1",
                    "-f", "lavfi", "-i", "color=blue:s=160x90:d=1", "-filter_complex",
                    "[0][1]concat=n=2:v=1", "-pix_fmt", "yuv420p", str(tmp_path / "videos" / "t.mp4")],
                   check=True)
    node = from_dict({"type": "video", "asset": "t", "fps": 10, "loop": False})
    scene = Scene(children=[node])
    ctx = Context(assets=assets)
    colors, start = set(), time.monotonic()
    while time.monotonic() - start < 4:
        if scene.tick(time.monotonic(), ctx, (16, 8)):
            colors.add(scene._layer.getpixel((8, 4))[:3])
        time.sleep(0.02)
    assert any(r > 200 and b < 60 for r, g, b in colors)  # red part
    assert any(b > 200 and r < 60 for r, g, b in colors)  # blue part
    assert node._ended and not node._thread.is_alive()


def test_thumbnails_start_no_ffmpeg(monkeypatch):
    from dotstage.editor import render_png
    from dotstage.nodes import video

    started = []
    monkeypatch.setattr(video.Video, "_start", lambda self, ctx: started.append(self.asset))
    render_png(Scene(children=[from_dict({"type": "video", "asset": "clip"})]), Context(), (16, 8))
    assert not started  # its first frame would come too late for the thumbnail anyway
