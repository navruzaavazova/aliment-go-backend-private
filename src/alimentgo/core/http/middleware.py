"""Сквозные ASGI-middleware (confirmation.md §5). Порядок снаружи внутрь задаёт `install_middleware`:

`Date` → лог запроса → `X-Contract-Version` → перехват исключений → роутинг.

- `Date` — самый внешний: заголовок есть у каждого ответа, в том числе у `426` и `500`.
- Лог запроса видит и `426`.
- `X-Contract-Version` — до роутинга и авторизации: `426` на любом пути, в том числе без токена и на несуществующем.
- Перехват исключений — внутри остальных: необработанное исключение превращается в `500` в форме `Error`,
  а не уходит в `ServerErrorMiddleware` Starlette мимо `Date` и лога.
"""

import time
import traceback
import uuid
from datetime import UTC, datetime
from email.utils import format_datetime

import structlog
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from alimentgo.core.contract_version import ContractVersion, is_supported, parse_contract_version
from alimentgo.core.http.errors import INTERNAL_ERROR, UPGRADE_REQUIRED, ApiError, error_response

CONTRACT_VERSION_HEADER = b"x-contract-version"
EXEMPT_PATHS = frozenset({"/healthz"})

_log = structlog.get_logger("alimentgo.http")


def _header(scope: Scope, name: bytes) -> str | None:
    for key, value in scope.get("headers", ()):
        if key == name:
            return bytes(value).decode("latin-1")
    return None


def http_date(moment: datetime | None = None) -> str:
    """IMF-fixdate (RFC 9110): `Sat, 12 Dec 2026 10:00:00 GMT`."""
    return format_datetime((moment or datetime.now(UTC)).astimezone(UTC), usegmt=True)


class DateHeaderMiddleware:
    """Точный `Date` на момент отправки ответа (D52); дата uvicorn выключена — она кэшируется до секунды."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_date(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = [(k, v) for k, v in message.get("headers", []) if k.lower() != b"date"]
                headers.append((b"date", http_date().encode("latin-1")))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_date)


class ContractVersionMiddleware:
    """`X-Contract-Version` ниже минимума или не распознан — `426 upgrade_required` (D70, D96).

    Нет заголовка — проверки нет (D90 п. 5): так качается `getGuideFile`.
    """

    def __init__(self, app: ASGIApp, *, minimum: ContractVersion) -> None:
        self.app = app
        self.minimum = minimum

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"] not in EXEMPT_PATHS:
            raw = _header(scope, CONTRACT_VERSION_HEADER)
            if raw is not None and not is_supported(raw, self.minimum):
                response = error_response(ApiError(426, UPGRADE_REQUIRED, "Contract version is not supported"))
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


class RequestLogMiddleware:
    """Одно событие на запрос из фиксированного набора полей — тел нет физически (nfr.md §2, запрет 8)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = time.perf_counter()
        request_id = uuid.uuid4().hex
        status = 500

        async def capture_status(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = int(message["status"])
            await send(message)

        with structlog.contextvars.bound_contextvars(request_id=request_id):
            try:
                await self.app(scope, receive, capture_status)
            finally:
                raw_version = _header(scope, CONTRACT_VERSION_HEADER)
                state = scope.get("state") or {}
                account_id = state.get("account_id")
                _log.info(
                    "request",
                    method=scope["method"],
                    path=scope["path"],  # без query: в нём могут оказаться значения
                    status=status,
                    duration_ms=round((time.perf_counter() - started) * 1000, 1),
                    contract_version=(
                        None
                        if raw_version is None
                        else raw_version
                        if parse_contract_version(raw_version)
                        else "invalid"
                    ),
                    account_id=str(account_id) if account_id is not None else None,
                )


class CatchAllMiddleware:
    """Необработанное исключение → `500 internal_error`. В лог — тип и место, без текста исключения:
    в нём может оказаться значение (например, `str(ValidationError)` Pydantic)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        response_started = False

        async def track(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, track)
        except Exception as exc:
            frame = traceback.extract_tb(exc.__traceback__)[-1] if exc.__traceback__ else None
            _log.error(
                "unhandled_exception",
                exc_type=type(exc).__qualname__,
                where=f"{frame.filename}:{frame.lineno}:{frame.name}" if frame else None,
            )
            if response_started:
                raise
            response = error_response(ApiError(500, INTERNAL_ERROR, "Internal server error"))
            await response(scope, receive, send)
