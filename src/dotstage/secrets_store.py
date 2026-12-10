"""<data>/secrets.json (mode 0600): OAuth tokens and other credentials, never sent to the UI."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


class SecretStore:
    def __init__(self, path: Path):
        self.path = path
        self._data: dict[str, Any] = json.loads(path.read_text("utf-8")) if path.exists() else {}

    def get(self, key: str) -> Any:
        return self._data.get(key)

    def all(self) -> dict[str, Any]:
        return dict(self._data)

    def set(self, key: str, value: Any) -> None:
        self._data[key] = value
        self._save()

    def delete(self, key: str) -> None:
        if self._data.pop(key, None) is not None:
            self._save()

    def _save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(self._data, fh, indent=2)
        os.replace(tmp, self.path)
