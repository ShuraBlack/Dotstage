"""Languages for text that ends up on the matrix. Elements and services with a `lang` field
default to English; the web UI sets the browser's language when it creates them."""

from __future__ import annotations

import copy
import time
from typing import Any, Literal

Lang = Literal["en", "de"]
LANGS: tuple[str, ...] = ("en", "de")

DAYS = {
    "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
    "de": ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"],
}
MONTHS = {
    "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September",
           "October", "November", "December"],
    "de": ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September",
           "Oktober", "November", "Dezember"],
}
_SHORT_DAY = {"en": 3, "de": 2}  # "Fri" / "Fr"

# short texts drawn by elements and services
TEXTS = {
    "no_messages": {"en": "No messages", "de": "Keine Nachrichten"},
    "no_events": {"en": "No events", "de": "Keine Termine"},
    "untitled": {"en": "(untitled)", "de": "(ohne Titel)"},
    "today": {"en": "Today", "de": "Heute"},
    "tomorrow": {"en": "Tomorrow", "de": "Morgen"},
    "no_video": {"en": "No video", "de": "Video fehlt"},
    "no_ffmpeg": {"en": "No ffmpeg", "de": "ffmpeg fehlt"},
}


def text(key: str, lang: str) -> str:
    entry = TEXTS[key]
    return entry.get(lang) or entry["en"]


def strftime(fmt: str, lang: str = "en", t: time.struct_time | None = None) -> str:
    """time.strftime with %a %A %b %B in the given language, independent of the OS locale."""
    t = t or time.localtime()
    days, months = DAYS.get(lang, DAYS["en"]), MONTHS.get(lang, MONTHS["en"])
    day, month = days[t.tm_wday], months[t.tm_mon - 1]
    fmt = (fmt.replace("%A", day).replace("%a", day[: _SHORT_DAY.get(lang, 3)])
           .replace("%B", month).replace("%b", month[:3]))
    return time.strftime(fmt, t)


def localize_template(template: dict[str, Any], lang: str) -> dict[str, Any]:
    """Copy of a scene template for one language: strings listed in its "i18n" block
    ({"de": {"English": "Deutsch"}}) are replaced, and every element type with a `lang` field
    gets `lang`. The "i18n" block itself is removed."""
    from .nodes import REGISTRY

    tpl = copy.deepcopy(template)
    words = (tpl.pop("i18n", None) or {}).get(lang, {})

    def walk(value: Any) -> Any:
        if isinstance(value, str):
            return words.get(value, value)
        if isinstance(value, list):
            return [walk(v) for v in value]
        if isinstance(value, dict):
            out = {k: walk(v) for k, v in value.items()}
            cls = REGISTRY.get(out.get("type", ""))
            if cls is not None and "lang" in cls.model_fields and lang in LANGS:
                out["lang"] = lang
            return out
        return value

    return walk(tpl)
