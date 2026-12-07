"""Open tasks from Todoist (API v1, personal token) matching a filter such as "today | overdue".

Data: count, title (first task) and _items (list of {title, due, priority}, by due date, then
priority; due is "Today", "Tomorrow 14:00", "Fri 12/04"; priority 1 = p1 = urgent ... 4 = none).
"""

from __future__ import annotations

import datetime as dt
from typing import Any, ClassVar
from urllib.parse import urlencode

from pydantic import Field, SecretStr

from dotstage.i18n import Lang
from dotstage.mods_builtin.google_calendar import when

API = "https://api.todoist.com/api/v1/tasks/filter"
LIMIT = 200  # the API's page maximum


def tasks(answer: Any, now: dt.datetime, lang: str) -> list[dict[str, Any]]:
    """Filter answer {"results": [...]} -> [{title, due, priority}] sorted; undated tasks last."""
    out = []
    for t in answer.get("results") or [] if isinstance(answer, dict) else []:
        title = " ".join(str(t.get("content") or "").split())
        if not title:
            continue
        date = str((t.get("due") or {}).get("date") or "")  # "2026-12-06" or with a time
        try:
            due = when({"date": date} if len(date) == 10 else {"dateTime": date}, now, lang) if date else ""
        except ValueError:
            date, due = "", ""
        # the API counts 4 = urgent; the apps show that as p1
        out.append({"title": title, "due": due, "priority": 5 - int(t.get("priority") or 1), "_sort": date})
    out.sort(key=lambda t: (not t["_sort"], t["_sort"][:10], t["priority"]))
    for t in out:
        del t["_sort"]
    return out


def setup(api) -> None:
    @api.register_service("todo")
    class TodoService(api.Service):
        """Open Todoist tasks matching a filter: count, title, _items."""

        help: ClassVar = {
            "en": 'Open tasks from **Todoist**.\n\n- **Token:** in Todoist under '
              '[Settings → Integrations → Developer](https://app.todoist.com/app/settings/integrations/developer) '
              '→ *API token*.\n- **Filter:** any [Todoist filter](https://todoist.com/help/articles/introduction-to-filters-V98wIH) '
              'in English, e.g. `today | overdue` (default), `#Shopping` or `p1 & 7 days`.\n\n'
              'Values: `{todo.count}`, `{todo.title}`, the list `todo._items`. Template: **Tasks**.',
            "de": 'Offene Aufgaben aus **Todoist**.\n\n- **Token:** in Todoist unter '
              '[Einstellungen → Integrationen → Entwickler](https://app.todoist.com/app/settings/integrations/developer) '
              '→ *API-Token*.\n- **Filter:** jeder [Todoist-Filter](https://todoist.com/help/articles/introduction-to-filters-V98wIH) '
              'auf Englisch, z. B. `today | overdue` (Standard), `#Einkauf` oder `p1 & 7 days`.\n\n'
              'Werte: `{todo.count}`, `{todo.title}`, die Liste `todo._items`. Vorlage: **Aufgaben**.',
        }

        token: SecretStr = SecretStr("")
        filter: str = Field("today | overdue", min_length=1, max_length=1024)
        lang: Lang = Field("en", description="language of the date labels")
        interval: float = Field(300, ge=60)

        async def fetch(self) -> dict[str, Any]:
            if not self.token.get_secret_value():
                raise ValueError("no Todoist token set")
            # shortcut: one page of up to 200 tasks; follow next_cursor if someone needs more
            url = f"{API}?{urlencode({'query': self.filter, 'limit': LIMIT})}"
            answer = await api.get_json(url, {"Authorization": f"Bearer {self.token.get_secret_value()}"})
            items = tasks(answer, dt.datetime.now().astimezone(), self.lang)
            return {"count": len(items), "title": items[0]["title"] if items else "", "_items": items}
