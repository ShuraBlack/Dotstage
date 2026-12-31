"""The German texts for what the backend sends (mod and field descriptions) are keyed by the English text."""

import json
from pathlib import Path

import dotstage
from dotstage.app import App
from dotstage.config import Settings
from dotstage.nodes.base import REGISTRY
from dotstage.services import SERVICE_TYPES

GERMAN = Path(__file__).parent.parent / "web/src/lib/i18n/de/backend.json"


def descriptions(schema):
    if isinstance(schema, dict):
        if isinstance(schema.get("description"), str):
            yield schema["description"]
        schema = list(schema.values())
    if isinstance(schema, list):
        for item in schema:
            yield from descriptions(item)


def test_german_backend_texts_match_the_english_ones(tmp_path):
    App(tmp_path, backend="preview")  # registers the elements and services of the built-in mods
    german = json.loads(GERMAN.read_text(encoding="utf-8"))
    builtin = Path(dotstage.__file__).parent / "mods_builtin"
    mods = {json.loads(p.read_text(encoding="utf-8"))["description"] for p in builtin.glob("*/mod.json")}
    fields = {text for cls in [Settings, *REGISTRY.values(), *SERVICE_TYPES.values()]
              for text in descriptions(cls.model_json_schema())}
    assert not mods - german.keys(), "mod descriptions without a German text"
    assert not german.keys() - mods - fields, "German texts whose English text changed or is gone"
