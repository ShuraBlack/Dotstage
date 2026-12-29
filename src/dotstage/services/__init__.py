"""Importing this package registers the built-in service types."""

from . import builtin  # noqa: F401
from .base import (
    SERVICE_TYPES,
    Service,
    ServiceManager,
    dump_with_secrets,
    get_bytes,
    get_json,
    pick,
    post_bytes,
    post_form,
    post_json,
    register_service,
    service_from_dict,
)

__all__ = [
    "SERVICE_TYPES", "Service", "ServiceManager", "dump_with_secrets", "get_bytes", "get_json",
    "pick", "post_bytes", "post_form", "post_json", "register_service", "service_from_dict",
]
