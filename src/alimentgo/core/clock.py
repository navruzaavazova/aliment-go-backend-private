"""Часы сервера: одна точка времени для логики, которая считает сроки, окна и блокировки.

Время берётся отсюда и передаётся в SQL параметром, а не `now()` базы: тесты двигают часы (`FakeClock`), а окна
и сроки считаются одними часами на всех инстансах.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, Request

Clock = Callable[[], datetime]


def utcnow() -> datetime:
    return datetime.now(UTC)


def _request_clock(request: Request) -> Clock:
    clock: Clock = request.app.state.clock
    return clock


AppClock = Annotated[Clock, Depends(_request_clock)]
