"""Records chosen values of other services, e.g. "weather.temp", as curves for a `graph`.

Data: _<name> per value: at most 32 averages over the chosen time span, oldest first. Kept as averages
of 15 minutes for a week in <data>/mod-data/history/values.json, written once per 15 minutes to spare
the SD card.
"""

from __future__ import annotations

import asyncio
import json
import math
import re
import time
from typing import Any, ClassVar

from pydantic import Field, field_validator

from dotstage.config import write_atomic

SLOT = 900  # seconds per stored average
WEEK = 7 * 86400 // SLOT  # slots kept
POINTS = 32  # points of a curve: what a graph shows by default


def curve(points: list[list], slot: int, hours: int) -> list[float]:
    """Averages over the `hours` up to `slot`, from stored [slot, average] pairs. A gap (Dotstage or
    the display was off) repeats the value before it, so the time axis stays right."""
    step = math.ceil(hours * 3600 / SLOT / POINTS)
    last = slot // step
    first = last - math.ceil(hours * 3600 / SLOT / step) + 1
    groups: dict[int, list[float]] = {}
    for s, v in points:
        groups.setdefault(s // step, []).append(v)
    before = max((g for g in groups if g < first), default=None)  # for a time span that starts in a gap
    out: list[float] = []
    for g in range(first, last + 1):
        if g in groups:
            out.append(round(sum(groups[g]) / len(groups[g]), 3))
        elif out:
            out.append(out[-1])
        elif before is not None:
            out.append(round(groups[before][-1], 3))
    return out


class Recorder:
    """The stored averages by source (e.g. "{weather.temp}"), so they survive a renamed or edited service."""

    def __init__(self, path):
        self.path = path
        self.series: dict[str, list[list]] = {}
        self._counts: dict[str, int] = {}  # samples in the newest average
        self._saved = 0  # slot of the last write
        try:
            self.series = {str(k): [[int(s), float(v)] for s, v in points] for k, points in
                           json.loads(path.read_text(encoding="utf-8")).items() if points}
        except FileNotFoundError:
            pass

    def add(self, source: str, value: float, slot: int) -> None:
        points = self.series.setdefault(source, [])
        if not points or slot > points[-1][0]:
            points.append([slot, value])
            del points[:-WEEK]
            self._counts[source] = 1
        elif slot == points[-1][0]:  # the count is lost on a restart: this one average is a bit off
            n = self._counts[source] = self._counts.get(source, 1) + 1
            points[-1][1] += (value - points[-1][1]) / n
        # else: the clock is behind (a Pi has none of its own until it is online), skip the sample

    async def save(self, slot: int) -> None:
        if slot == self._saved:
            return
        self.series = {k: p for k, p in self.series.items() if p[-1][0] > slot - WEEK}  # no longer recorded
        await asyncio.to_thread(write_atomic, self.path, self._text(), 0o600)
        self._saved = slot

    def rename(self, old: str, new: str) -> None:
        """Averages of the service `old` go on under `new`; saved along with the renamed service."""
        moved = {k: "{" + new + k[len(old) + 1:] for k in self.series if k.startswith("{" + old + ".")}
        if moved:
            self.series = {moved.get(k, k): p for k, p in self.series.items() if k in moved or k not in moved.values()}
            self._counts = {moved.get(k, k): n for k, n in self._counts.items()}
            write_atomic(self.path, self._text(), 0o600)

    def _text(self) -> bytes:
        return json.dumps({k: [[s, round(v, 3)] for s, v in p] for k, p in self.series.items()}).encode()


def setup(api) -> None:
    path = api.storage_dir / "values.json"
    try:
        recorder = Recorder(path)
    except (OSError, ValueError, TypeError, AttributeError):  # unreadable: keep it aside and start anew
        api.log.exception("cannot read %s, starting a new history", path)
        path.replace(path.with_suffix(".broken"))
        recorder = Recorder(path)

    @api.register_service("history")
    class HistoryService(api.Service):
        """Records chosen values, see the module docstring for the keys."""

        help: ClassVar = {
            "en": 'Records values of your other services, so a **Graph** can show the last hours or days, '
              'e.g. the temperature since yesterday. The history survives restarts.\n\n- **Values**: '
              'name → data key, e.g. `temp` → `weather.temp`. Only numbers can be recorded.\n- **Time span**: how '
              'far the curves go back, up to a week. You can change it at any time: a week is always '
              'kept.\n\nGive the service the ID `history` and enter `history._temp` as the **Data source** '
              'of a Graph. The curve grows from the moment you add a value.\n\nEach point is an '
              'average, so short peaks look flatter. While Dotstage or the display is off, nothing is '
              'recorded and the curve stays at its last value. To spare the SD card it is saved every 15 '
              'minutes: a power cut costs at most that much.',
            "de": 'Zeichnet Werte deiner anderen Dienste auf, damit ein **Diagramm** die letzten Stunden oder Tage '
              'zeigen kann, z. B. die Temperatur seit gestern. Der Verlauf übersteht Neustarts.\n\n- '
              '**Werte**: Name → Datenschlüssel, z. B. `temp` → `weather.temp`. Nur Zahlen lassen sich '
              'aufzeichnen.\n- **Zeitraum**: wie weit die Kurven zurückreichen, bis zu einer Woche. Du kannst ihn jederzeit '
              'ändern: Gespeichert wird immer eine Woche.\n\nGib dem Dienst die ID `history` und trag bei einem '
              'Diagramm `history._temp` als **Datenquelle** ein. Die Kurve wächst ab dem Moment, in dem du den '
              'Wert hinzufügst.\n\nJeder Punkt ist ein Mittelwert, kurze Spitzen wirken also flacher. '
              'Solange Dotstage oder das Display aus ist, wird nichts aufgezeichnet und die Kurve bleibt '
              'beim letzten Wert. Um die SD-Karte zu schonen, wird alle 15 Minuten gespeichert: Ein '
              'Stromausfall kostet höchstens so viel.',
        }

        values: dict[str, str] = Field({}, description='name -> data key, e.g. {"temp": "weather.temp"}')
        hours: int = Field(24, ge=1, le=168, description="time span of the curves")
        interval: float = Field(60, ge=1, le=SLOT, description="seconds between samples")

        @field_validator("values")
        @classmethod
        def _check_values(cls, v: dict[str, str]) -> dict[str, str]:
            for name, source in v.items():
                if not re.fullmatch(r"\w+", name):
                    raise ValueError(f"name {name!r}: only letters, digits and _")
                if not re.fullmatch(r"[\w.\-]+|\{[\w.\-]+\}", source.strip()):
                    raise ValueError(f"{name}: needs a data key such as weather.temp")
            return v

        def renamed_refs(self, old: str, new: str) -> dict[str, Any]:
            values = {name: re.sub(rf"^(\s*\{{?){re.escape(old)}\.", rf"\g<1>{new}.", v) for name, v in self.values.items()}
            if values == self.values:
                return {}
            recorder.rename(old, new)
            return {"values": values}

        async def fetch(self) -> dict[str, Any]:
            slot = int(time.time() // SLOT)
            out = {}
            sources = {name: "{" + v.strip().strip("{}") + "}" for name, v in self.values.items()}
            for source in set(sources.values()):  # once each, also under two names
                try:
                    value = float(api.bind(source, api.data))
                except ValueError:  # "--": no data yet
                    continue
                if math.isfinite(value):
                    recorder.add(source, value, slot)
            for name, source in sources.items():
                if points := recorder.series.get(source):
                    out[f"_{name}"] = curve(points, slot, self.hours)
            await recorder.save(slot)
            return out
