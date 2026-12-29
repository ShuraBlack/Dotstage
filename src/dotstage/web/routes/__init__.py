"""The REST API by area. Each module's router(app, auth) returns its routes; auth = the login check
for all of them (variables.py: per route, because webhooks have a token instead)."""

from __future__ import annotations

from fastapi import HTTPException
from pydantic import BaseModel, ValidationError

from ... import config

MAX_UPLOAD = 10 * 1024 * 1024


def strict(model: BaseModel) -> BaseModel:
    """Check a body FastAPI parsed again, like new input (config.STRICT): e.g. no empty time windows."""
    try:
        return type(model).model_validate(model.model_dump(), context=config.STRICT)
    except ValidationError as exc:
        raise bad_request(exc) from exc


def bad_request(exc: Exception) -> HTTPException:
    if isinstance(exc, ValidationError):
        return HTTPException(422, exc.errors(include_url=False, include_context=False))
    return HTTPException(400, str(exc))
