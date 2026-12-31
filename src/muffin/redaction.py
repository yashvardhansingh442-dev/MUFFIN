"""Opt-in redaction helpers for traces and episodic memory."""
from __future__ import annotations

from typing import Any, Callable, Iterable

REDACTED = "[REDACTED]"

DEFAULT_REDACTED_KEYS: frozenset[str] = frozenset(
    {
        "access_token",
        "api_key",
        "apikey",
        "auth",
        "authorization",
        "cookie",
        "credential",
        "credentials",
        "passwd",
        "password",
        "private_key",
        "refresh_token",
        "secret",
        "secret_key",
        "session",
        "session_id",
        "token",
    }
)

Redactor = Callable[[Any], Any]


def resolve_redactor(redact: Redactor | bool) -> Redactor | None:
    """Normalize a ``redact`` option into a callable or ``None``."""
    if redact is False:
        return None
    if redact is True:
        return redact_secrets
    if callable(redact):
        return redact
    raise TypeError("redact must be a bool or callable")


def redact_secrets(
    value: Any,
    *,
    keys: Iterable[str] | None = None,
    replacement: str = REDACTED,
) -> Any:
    """Recursively mask dict entries whose lower-cased key matches ``keys``.

    Handles dicts, lists, and tuples while guarding against cyclic references.
    Leaves other objects untouched so downstream JSON serializers continue to
    represent unsupported types without invoking ``repr()``.
    """
    key_set = (
        DEFAULT_REDACTED_KEYS
        if keys is None
        else frozenset(k.lower() for k in keys)
    )
    seen: set[int] = set()

    def _walk(node: Any) -> Any:
        if isinstance(node, dict):
            node_id = id(node)
            if node_id in seen:
                return replacement
            seen.add(node_id)
            try:
                return {
                    k: (
                        replacement
                        if isinstance(k, str) and k.lower() in key_set
                        else _walk(v)
                    )
                    for k, v in node.items()
                }
            finally:
                seen.discard(node_id)

        if isinstance(node, list):
            node_id = id(node)
            if node_id in seen:
                return replacement
            seen.add(node_id)
            try:
                return [_walk(item) for item in node]
            finally:
                seen.discard(node_id)

        if isinstance(node, tuple):
            node_id = id(node)
            if node_id in seen:
                return replacement
            seen.add(node_id)
            try:
                return tuple(_walk(item) for item in node)
            finally:
                seen.discard(node_id)

        return node

    return _walk(value)
