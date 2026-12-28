import asyncio
import json
import time
from pathlib import Path

import pytest

from dotstage.app import App
from dotstage.mods_builtin import formula
from dotstage.mods_builtin.formula import Formula, evaluate, parse
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES

DATA = {"weather.temp": 20, "weather.feels_like": "23.5", "energy.price": 31.25, "energy.min": "abc",
        "fuel.open": True}


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["formula"].loaded, app.mods.mods["formula"].error
    return app


@pytest.mark.parametrize(("expr", "result"), [
    ("1 + 2 * 3", 7), ("(1 + 2) * 3", 9), ("-2 ** 2", -4), ("2 ** -1", 0.5), ("7 % 3", 1), ("7 / 2", 3.5),
    ("1 < 2 < 3", 1), ("3 > 2 > 2", 0), ("1 == 1.0", 1),
    ("10 if 1 > 2 else 20", 20), ("min(3, 1, 2) + max(4, 5)", 6), ("abs(-3)", 3),
    ("round(2.567, 1)", 2.6), ("round(2.5)", 2),
    ("{weather.feels_like} - {weather.temp}", 3.5),  # numeric strings count as numbers
    ("{energy.price} * 1.19 if {energy.price} > 30 else 0", 37.1875), ("{fuel.open} + 1", 2),
])
def test_evaluate(expr, result):
    assert evaluate(expr, DATA) == result


@pytest.mark.parametrize("expr", [
    "__import__('os')", "().__class__", "{weather.temp}.real", "(lambda: 1)()", "[x for x in (1, 2)]",
    "open('x')", "x", "max", "'a'", "{weather.temp}[0]", "min(*[1])", "round(1, ndigits=1)", "1 and 2",
    "1 +", "",
])
def test_rejects_unsafe(expr):
    with pytest.raises(ValueError):
        parse(expr)
    with pytest.raises(ValueError):
        Formula(name="x", expr=expr)


def test_math_errors_give_no_result():
    start = time.monotonic()
    assert evaluate("9**9**9", {}) is None and evaluate("10.0 ** 300 * 10 ** 300", {}) is None
    assert time.monotonic() - start < 1
    assert evaluate("1 / 0", {}) is None and evaluate("min()", {}) is None


def test_missing_or_text_keys_give_no_result():
    assert evaluate("{weather.rain} + 1", DATA) is None
    assert evaluate("{energy.min} + 1", DATA) is None
    assert evaluate("1 if 1 else {weather.rain}", DATA) is None  # every key must be there


def test_levels_and_format():
    f = Formula(name="diff", expr="{weather.feels_like} - {weather.temp}", format=".1f", levels=[
        {"label": "hot", "color": "#ff4d4d"}, {"below": 0, "label": "colder", "color": "#4da6ff"},
        {"below": 5, "label": "warmer", "color": "#ffd166"}])
    assert f.compute(DATA) == {"diff": "3.5", "diff_level": "warmer", "diff_color": "#ffd166"}
    assert f.compute({**DATA, "weather.temp": 30})["diff_level"] == "colder"
    assert f.compute({**DATA, "weather.temp": 10})["diff_level"] == "hot"
    assert f.compute({}) == {}
    only_low = Formula(name="t", expr="{weather.temp}", levels=[{"below": 0, "label": "frost"}])
    assert only_low.compute(DATA) == {"t": 20}  # no level matches: no level keys
    with pytest.raises(ValueError):
        Formula(name="bad name", expr="1")
    with pytest.raises(ValueError):
        Formula(name="x", expr="1", format="%Q")


def test_service_fetch(app):
    app.ctx.data.update(DATA)
    svc = SERVICE_TYPES["formula"](id="calc", formulas=[
        {"name": "diff", "expr": "{weather.feels_like} - {weather.temp}"},
        {"name": "broken", "expr": "{weather.rain} * 2"},
        {"name": "twice", "expr": "{calc.diff} * 2"},  # sees the result above in the same run
    ])
    assert svc.interval == 10
    assert asyncio.run(svc.fetch()) == {"diff": 3.5, "twice": 7}
    with pytest.raises(ValueError):
        SERVICE_TYPES["formula"](id="calc", formulas=[{"name": "x", "expr": "__import__('os')"}])


def test_templates_render(app):
    demo = json.loads((Path(formula.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("formula/")}
            assert set(tpls) == {"formula/formula"}
            for tpl in tpls.values():
                scene = app.scenes.parse_dict(tpl)
                scene.tick(0, Context(data=demo), size)
                assert scene._layer.getbbox()
    assert app.templates_for((64, 32), "de")["formula/formula"]["name"] == "Formel"


def test_values_that_keep_moving_count():
    from dotstage.nodes.base import running

    assert evaluate("{media.position} * 2", {"media.position": running(30, 0)}) == 60
