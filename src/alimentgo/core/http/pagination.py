"""Страницы `{items, next_cursor}` по курсору (confirmation.md §5). Курсор для клиента непрозрачен."""

import base64
import binascii
import json
from collections.abc import Mapping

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


def decode_cursor[M: BaseModel](cursor: str | None, model: type[M]) -> M | None:
    """Курсор → модель позиции операции; `None` — первая страница.

    Пустой `?cursor=` — тоже первая страница: позиции в нём нет («нет — первая страница», параметр `Cursor`).
    Клиент может собрать курсор сам, поэтому содержимое проверяется моделью: битый или чужой курсор —
    `422 validation_error` с полем `cursor`, а не `KeyError` в роутере.
    """
    if not cursor:
        return None
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        raw = base64.urlsafe_b64decode(padded.encode("ascii"))
        # Строго, но в JSON-режиме: `"10"` не станет числом, а время и UUID строкой — допустимы.
        return model.model_validate_json(raw, strict=True)
    except (ValueError, binascii.Error, UnicodeError) as exc:  # ValidationError — подкласс ValueError
        raise _invalid_cursor() from exc


def _invalid_cursor() -> ApiError:
    return validation_error([CURSOR_PARAM], "Invalid cursor")
