"""Values computed from other services' data, e.g. "{weather.feels_like} - {weather.temp}".

Data: <name> per formula (missing while a referenced key is missing or not a number), and with
levels <name>_level (label of the matching level) and <name>_color.
"""

from __future__ import annotations

import ast
import math
import operator
import re
from collections import ChainMap
from typing import Any, ClassVar

from pydantic import BaseModel, Field, field_validator

from dotstage.nodes.base import live
from dotstage.scenes import rename_refs

REF = re.compile(r"\{([\w.\-]+)\}")
MAX_EXPONENT = 100
BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
          ast.Mod: operator.mod, ast.Pow: operator.pow}
COMPARE = {ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge,
           ast.Eq: operator.eq, ast.NotEq: operator.ne}
FUNCS = {"min": min, "max": max, "abs": abs, "round": lambda x, n=0: round(x, int(n))}
ALLOWED = (ast.Expression, ast.Constant, ast.Name, ast.Load, ast.BinOp, ast.UnaryOp, ast.USub, ast.UAdd,
           ast.Compare, ast.IfExp, ast.Call, *BINARY, *COMPARE)


def parse(expr: str) -> tuple[ast.Expression, dict[str, str]]:
    """'{weather.temp} - 3' -> checked syntax tree and {name in the tree: data key}."""
    refs: dict[str, str] = {}

    def ref(m: re.Match) -> str:
        refs[f"_r{len(refs)}"] = m.group(1)
        return f"_r{len(refs) - 1}"

    try:
        tree = ast.parse(REF.sub(ref, expr), mode="eval")
    except SyntaxError:
        raise ValueError(f"invalid expression {expr!r}") from None
    nodes = list(ast.walk(tree))
    callees = {id(n.func) for n in nodes if isinstance(n, ast.Call)}
    for n in nodes:
        if not isinstance(n, ALLOWED):
            raise ValueError(f"not allowed in a formula: {type(n).__name__}")  # noqa: TRY004 - pydantic shows ValueErrors
        if isinstance(n, ast.Constant) and type(n.value) not in (int, float):
            raise ValueError(f"only numbers are allowed, not {n.value!r}")
        if isinstance(n, ast.Name) and n.id not in refs and not (n.id in FUNCS and id(n) in callees):
            raise ValueError(f"unknown name {n.id!r}, write data keys as {{service.key}}")
        if isinstance(n, ast.Call) and (not isinstance(n.func, ast.Name) or n.keywords):
            raise ValueError("only min(), max(), abs() and round() can be called")
    return tree, refs


def _eval(n: ast.AST, env: dict[str, float]) -> Any:
    if isinstance(n, ast.Expression):
        return _eval(n.body, env)
    if isinstance(n, ast.Constant):
        return float(n.value)  # floats overflow with an error instead of growing huge like ints
    if isinstance(n, ast.Name):
        return env[n.id]
    if isinstance(n, ast.UnaryOp):
        v = _eval(n.operand, env)
        return -v if isinstance(n.op, ast.USub) else +v
    if isinstance(n, ast.BinOp):
        a, b = _eval(n.left, env), _eval(n.right, env)
        if isinstance(n.op, ast.Pow) and abs(b) > MAX_EXPONENT:
            raise ValueError("exponent too large")
        return BINARY[type(n.op)](a, b)
    if isinstance(n, ast.Compare):
        a = _eval(n.left, env)
        for op, right in zip(n.ops, n.comparators, strict=True):
            b = _eval(right, env)
            if not COMPARE[type(op)](a, b):
                return False
            a = b
        return True
    if isinstance(n, ast.IfExp):
        return _eval(n.body if _eval(n.test, env) else n.orelse, env)
    return FUNCS[n.func.id](*(_eval(a, env) for a in n.args))  # ast.Call, checked by parse()


def number(v: Any) -> float | None:
    """Numbers and numeric strings like "21.5" -> float, everything else None."""
    try:
        f = float(v.strip() if isinstance(v, str) else v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def evaluate(expr: str, data: Any) -> int | float | None:
    """Result of the expression with the current data, None if a key is missing or the math fails."""
    tree, refs = parse(expr)
    env = {name: number(live(data.get(key))) for name, key in refs.items()}
    if None in env.values():
        return None
    try:
        result = float(_eval(tree, env))
    except (ArithmeticError, ValueError, TypeError):  # e.g. division by zero, min() without values
        return None
    if not math.isfinite(result):
        return None
    return int(result) if result.is_integer() and abs(result) < 1e15 else result


class Level(BaseModel):
    below: float | None = Field(None, description="applies to values below this; empty = everything above")
    label: str = ""
    color: str = "#ffffff"


class Formula(BaseModel):
    name: str = Field(pattern=r"^\w+$", description="data key of the result")
    expr: str = Field(max_length=500, description="e.g. {weather.feels_like} - {weather.temp}")
    format: str = Field("", description="Python format of the result, e.g. .1f; empty = the number")
    levels: list[Level] = Field(default_factory=list)

    @field_validator("expr")
    @classmethod
    def _check_expr(cls, v: str) -> str:
        parse(v)
        return v

    @field_validator("format")
    @classmethod
    def _check_format(cls, v: str) -> str:
        format(1.0, v)  # ValueError for an invalid format
        return v

    def compute(self, data: Any) -> dict[str, Any]:
        value = evaluate(self.expr, data)
        if value is None:
            return {}
        out: dict[str, Any] = {self.name: format(value, self.format) if self.format else value}
        levels = sorted(self.levels, key=lambda lv: math.inf if lv.below is None else lv.below)
        level = next((lv for lv in levels if lv.below is None or value < lv.below), None)
        if level:
            out |= {f"{self.name}_level": level.label, f"{self.name}_color": level.color}
        return out


def setup(api) -> None:
    @api.register_service("formula")
    class FormulaService(api.Service):
        """Computes values from other services' data, see the module docstring for the keys."""

        help: ClassVar = {
            "en": 'Computes new values from the data of your other services, without code. Each '
              'formula has a **name** (its key) and an **expression**: numbers, data keys in braces like '
              '`{weather.temp}`, `+ - * / % **`, parentheses, comparisons, `a if condition else b` '
              'and `min()`, `max()`, `abs()`, `round(x, digits)`. Text values like `"21.5"` count as '
              'numbers.\n\nExample: name `feels_diff`, expression `{weather.feels_like} - '
              '{weather.temp}`, number format `.1f`, levels: below `0` "colder" in blue, then without '
              '*below* "warmer" in yellow.\n\n- **Levels** (optional): '
              'the first level whose *below* is above the value applies; leave *below* empty for '
              'everything above. They give `{formula.feels_diff_level}` and '
              '`{formula.feels_diff_color}`.\n- If a key is missing or not a number, the result is '
              'missing (shown as `--`); the other formulas still work. Formulas see the results of '
              'the formulas above them.\n\nThe formulas read the latest values of the other '
              'services on every run, so right after a start the results can take one interval to '
              'appear. Give the service the ID `formula` and name a formula `value` to use the '
              'template **Formula**.',
            "de": 'Berechnet neue Werte aus den Daten deiner anderen Dienste, ohne Code. Jede Formel '
              'hat einen **Namen** (ihr Schlüssel) und einen **Ausdruck**: Zahlen, Datenschlüssel '
              'in geschweiften Klammern wie `{weather.temp}`, `+ - * / % **`, Klammern, Vergleiche, '
              '`a if Bedingung else b` und `min()`, `max()`, `abs()`, `round(x, Stellen)`. '
              'Textwerte wie `"21.5"` zählen als Zahlen.\n\nBeispiel: Name `feels_diff`, Ausdruck '
              '`{weather.feels_like} - {weather.temp}`, Zahlenformat `.1f`, Stufen: unter `0` „kälter“ '
              'in Blau, danach ohne *Unter* „wärmer“ in Gelb.\n\n- **Stufen** (optional): Es gilt die '
              'erste Stufe, deren *Unter* über dem Wert liegt; lass *Unter* leer für alles darüber. Sie liefern '
              '`{formula.feels_diff_level}` und `{formula.feels_diff_color}`.\n- Fehlt ein Schlüssel '
              'oder ist er keine Zahl, fehlt das Ergebnis (angezeigt als `--`); die anderen Formeln '
              'laufen weiter. Formeln sehen die Ergebnisse der Formeln über ihnen.\n\nDie Formeln '
              'lesen bei jedem Durchlauf die neuesten Werte der anderen Dienste, direkt nach dem '
              'Start können die Ergebnisse also ein Intervall brauchen. Mit der ID `formula` und '
              'einer Formel namens `value` passt die Vorlage **Formel**.',
        }

        formulas: list[Formula] = Field(default_factory=list)
        interval: float = Field(10, ge=1)

        def renamed_refs(self, old: str, new: str) -> dict[str, Any]:
            before = [f.model_dump() for f in self.formulas]
            after = rename_refs(before, old, new)
            return {"formulas": after} if after != before else {}

        async def fetch(self) -> dict[str, Any]:
            out: dict[str, Any] = {}
            # earlier results of this run first, so chained formulas don't lag one interval behind
            data = ChainMap({}, api.data)
            for f in self.formulas:
                result = f.compute(data)
                out |= result
                data.maps[0].update({f"{self.id}.{k}": v for k, v in result.items()})
            return out
