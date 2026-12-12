"""Страницы `{items, next_cursor}` по курсору (confirmation.md §5). Курсор для клиента непрозрачен."""

import base64
import binascii
import json
from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel

from alimentgo.core.http.errors import ApiError, validation_error

CURSOR_PARAM = "cursor"

CursorPayload = Mapping[str, str | int | float | bool | None]


class Page[T](BaseModel):
    items: list[T]
    next_cursor: str | None


def encode_cursor(payload: CursorPayload) -> str:
    raw = json.dumps(dict(payload), separators=(",", ":"), sort_keys=True).encode("utf-8")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def decode_cursor(cursor: str) -> dict[str, Any]:
    """Битый курсор — `422 validation_error` с полем `cursor`."""
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        decoded = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))
    except (ValueError, binascii.Error, UnicodeError) as exc:
        raise _invalid_cursor() from exc
    if not isinstance(decoded, dict):
        raise _invalid_cursor()
    return decoded


def _invalid_cursor() -> ApiError:
    return validation_error([CURSOR_PARAM], "Invalid cursor")
