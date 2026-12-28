"""<data>/secrets.json (mode 0600): OAuth tokens and other credentials, never sent to the UI."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import load_json, write_atomic


class SecretStore:
    def __init__(self, path: Path):
        self.path = path
        self._data: dict[str, Any] = load_json(path, {})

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
        write_atomic(self.path, json.dumps(self._data, indent=2).encode(), 0o600)
