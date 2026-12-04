import pytest

from pyxel.config import MatrixConfig
from pyxel.display import PreviewDisplay
from pyxel.engine import Engine
from pyxel.nodes import Context, Scene
from pyxel.scenes import Playlist, PlaylistItem, SceneManager


def test_default_scene_and_rotation(tmp_path):
    mgr = SceneManager(tmp_path)
    assert list(mgr.scenes) == ["welcome"]
    mgr.save("a", Scene(duration=5))
    mgr.save_playlist(Playlist(items=[PlaylistItem(scene="a", duration=1),
                                      PlaylistItem(scene="welcome"), PlaylistItem(scene="gone")]))
    assert mgr.current(0) is mgr.scenes["a"]
    assert mgr.current(0.5) is mgr.scenes["a"]
    assert mgr.current(1.0) is mgr.scenes["welcome"]
    mgr.pin("a")
    assert mgr.current(2) is mgr.scenes["a"]
    assert SceneManager(tmp_path).scenes.keys() == {"a", "welcome"}  # persisted


def test_scene_id_is_validated(tmp_path):
    with pytest.raises(ValueError):
        SceneManager(tmp_path).save("../evil", Scene())


def test_overlay_then_back(tmp_path):
    mgr = SceneManager(tmp_path)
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
