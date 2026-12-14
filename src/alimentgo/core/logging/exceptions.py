"""Исключение в логе — только тип и место, без текста (nfr.md §2, запрет 8).

В тексте исключения бывают значения: `str(ValidationError)` Pydantic, `[parameters: …]` SQLAlchemy,
`DETAIL: Key (email)=(…)` PostgreSQL. `repr` исключения и traceback с локальными переменными — туда же.
"""

import sys
import traceback
from collections.abc import MutableMapping
from types import TracebackType
from typing import Any

from structlog.typing import EventDict

ExcInfo = tuple[type[BaseException], BaseException, TracebackType | None]


def exception_fields(exc: BaseException) -> dict[str, str | None]:
    """`{"exc_type": "RuntimeError", "where": "файл:строка:функция"}` — место по последнему кадру traceback."""
    frames = traceback.extract_tb(exc.__traceback__) if exc.__traceback__ else []
    frame = frames[-1] if frames else None
    return {
        "exc_type": type(exc).__qualname__,
        "where": f"{frame.filename}:{frame.lineno}:{frame.name}" if frame else None,
    }


def _exception_of(exc_info: Any) -> BaseException | None:
    if exc_info is True:
        exc_info = sys.exc_info()
    if isinstance(exc_info, BaseException):
        return exc_info
    if isinstance(exc_info, tuple) and len(exc_info) == 3 and isinstance(exc_info[1], BaseException):
        return exc_info[1]
    return None


def strip_exception_text(_: Any, __: str, event: MutableMapping[str, Any]) -> EventDict:
    """Процессор structlog: `exc_info` → `exc_type` + `where`; рендер исключения не выполняется.

    У записей стандартного `logging` с исключением остаётся только первая строка сообщения: asyncio («Task exception
    was never retrieved») дописывает в следующие строки `repr` задачи, а в нём `exception=RuntimeError('…текст…')`.
    """
    exc = _exception_of(event.pop("exc_info", None))
    event.pop("exception", None)
    if exc is None:
        return event
    for key, value in exception_fields(exc).items():
        event.setdefault(key, value)
    message = event.get("event")
    if event.get("_from_structlog") is False and isinstance(message, str):
        event["event"] = message.split("\n", 1)[0]
    return event
