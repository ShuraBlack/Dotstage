import asyncio
import datetime as dt
import json
import time
from pathlib import Path

import pytest

from dotstage.app import App
from dotstage.mods_builtin import seasonal
from dotstage.mods_builtin.clocks import YearProgress, sunrise_progress
from dotstage.mods_builtin.seasonal import AdventWreath, advent_candles
from dotstage.nodes import Context, Scene
from dotstage.services import SERVICE_TYPES

D = dt.date


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["seasonal"].loaded, app.mods.mods["seasonal"].error
    return app


def test_advent_candles_follow_the_sundays():
    # 2026: Dec 25 is a Friday -> Advent Sundays Nov 29, Dec 6, 13, 20
    for day, lit in ((D(2026, 11, 28), 0), (D(2026, 11, 29), 1), (D(2026, 12, 5), 1), (D(2026, 12, 6), 2),
                     (D(2026, 12, 11), 2), (D(2026, 12, 13), 3), (D(2026, 12, 20), 4), (D(2026, 12, 24), 4),
                     (D(2026, 12, 31), 4), (D(2027, 1, 6), 4), (D(2027, 1, 7), 0), (D(2026, 6, 13), 0)):
        assert advent_candles(day) == lit, day
    # 2022: Dec 25 is a Sunday -> the 4th Advent is a week earlier (Dec 18), the 1st is Nov 27
    assert [advent_candles(D(2022, 12, d)) for d in (17, 18, 24)] == [3, 4, 4]
    assert advent_candles(D(2022, 11, 26)) == 0 and advent_candles(D(2022, 11, 27)) == 1


def _flame_pixels(node: AdventWreath) -> int:
    scene = Scene(children=[node])
    scene.tick(0, Context(), (64, 32))
    img = scene._layer.convert("RGB")
    return sum(1 for r, g, b in img.get_flattened_data() if r > 240 and g > 200 and b > 150)  # white-yellow flame cores


def test_wreath_lights_the_given_candles():
    dark, two, four = (_flame_pixels(AdventWreath(candles=n)) for n in (0, 2, 4))
    assert dark == 0 < two < four
    wreath = AdventWreath(candles=-1, w=40, h=30)
    wreath.update(0, Context())
    assert wreath._lit == advent_candles(dt.date.today())


def test_templates_render(app):
    demo = json.loads((Path(seasonal.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("seasonal/")}
            assert set(tpls) == {"seasonal/advent", "seasonal/new-year", "seasonal/birthday"}
            for tpl in tpls.values():
                scene = app.scenes.parse_dict(tpl)
                scene.tick(0, Context(data={**demo, "time.month": 1, "time.day": 1}), size)
                assert scene._layer.getbbox()
    assert app.templates_for((64, 32), "de")["seasonal/new-year"]["name"] == "Silvester"


def test_new_year_fireworks_only_on_january_first(app):
    tpl = app.templates_for((64, 32), "en")["seasonal/new-year"]
    group = next(c for c in tpl["children"] if c["type"] == "group")
    scene = app.scenes.parse_dict(tpl)
    fireworks = scene.children[1].children[0]
    for month, day, shown in ((12, 31, False), (1, 1, True), (1, 2, False)):
        data = {"time.month": month, "time.day": day}
        assert (scene.children[1].when.check(data) and fireworks.when.check(data)) == shown
    assert group["when"]["key"] == "time.month"


def test_sunrise_progress():
    t = time.mktime((2026, 12, 11, 6, 15, 0, 0, 0, -1))  # local 06:15
    assert sunrise_progress("06:30", t, 30, 30) == pytest.approx(0.5)
    assert sunrise_progress("07:30", t, 30, 30) == 0.0  # long before
    assert sunrise_progress("06:00", t, 30, 30) == 1.0  # stays light for 30 min after
    assert sunrise_progress("05:30", t, 30, 30) == 0.0  # and then night again
    assert sunrise_progress("00:10", time.mktime((2026, 12, 11, 23, 55, 0, 0, 0, -1)), 30, 0) == 0.5  # over midnight
    assert sunrise_progress("25:00", t, 30, 30) == sunrise_progress("soon", t, 30, 30) == 0.0


def test_year_progress_state_and_render():
    node = YearProgress()
    assert node.state(time.mktime((2028, 12, 31, 12, 0, 0, 0, 0, -1)), Context())[1:3] == (366, 366)
    year, day, days, week, quarter = node.state(time.mktime((2026, 12, 11, 12, 0, 0, 0, 0, -1)), Context())
    assert (year, day, days, week, quarter) == (2026, 345, 365, 50, 4)
    node._state = (year, day, days, week, quarter)
    for size in ((64, 32), (60, 52)):
        assert node.render(size, Context()).getbbox()


def test_ical_counts_todays_events(tmp_path, monkeypatch):
    App(tmp_path, backend="preview")
    now = dt.datetime.now()
    today, later = now.date(), now.date() + dt.timedelta(days=2)
    feed = (f"BEGIN:VEVENT\nDTSTART;VALUE=DATE:{today:%Y%m%d}\nSUMMARY:Anna's birthday\nEND:VEVENT\n"
            f"BEGIN:VEVENT\nDTSTART;VALUE=DATE:{later:%Y%m%d}\nSUMMARY:Max\nEND:VEVENT\n")

    async def fake_get_bytes(url, headers=None, timeout=10, limit=None):
        return feed.encode()

    from dotstage import mods
    monkeypatch.setattr(mods.ModAPI, "get_bytes", staticmethod(fake_get_bytes))
    out = asyncio.run(SERVICE_TYPES["ical"](id="birthdays", calendars={"https://x/b.ics": ""}).fetch())
    assert out["today"] == 1 and out["count"] == 2 and out["next_title"] == "Anna's birthday"
