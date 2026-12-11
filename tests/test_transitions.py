import time

import pytest
from PIL import Image

from dotstage.transitions import TRANSITIONS

NEW = ("iris", "pixelate", "blinds", "zoom", "glitch")


def _scenes(size):
    down = Image.linear_gradient("L").resize(size)
    a = Image.merge("RGB", (down.rotate(90).resize(size), down, Image.new("L", size, 90)))
    b = Image.new("RGB", size, (20, 200, 90))
    b.paste((250, 40, 0), (0, 0, size[0] // 2, size[1] // 3))
    return a, b


@pytest.mark.parametrize("size", [(64, 32), (64, 64)])
@pytest.mark.parametrize("name", NEW)
def test_transition_runs_from_old_to_new(name, size):
    a, b = _scenes(size)
    fn = TRANSITIONS[name]
    assert fn(a, b, 0).tobytes() == a.tobytes()
    assert fn(a, b, 1).tobytes() == b.tobytes()
    middle = [fn(a, b, t / 10) for t in range(1, 10)]
    assert all(m.size == size and m.mode == "RGB" for m in middle)
    assert all(m.tobytes() not in (a.tobytes(), b.tobytes()) for m in middle[2:7])  # something happens
    assert len({m.tobytes() for m in middle}) == 9  # and it moves


@pytest.mark.parametrize("name", NEW)
def test_transition_is_fast(name):
    a, b = _scenes((64, 64))
    fn = TRANSITIONS[name]
    start = time.perf_counter()
    for f in range(50):
        fn(a, b, f / 49)
    assert (time.perf_counter() - start) / 50 < 0.005  # ~0.1-0.2 ms here
