"""Формат ошибки — `{detail: {code, message, …}}` со статусом по контракту (`Error`, D42, confirmation.md §5).

Ошибки валидации отдают пути полей и код, но не значения: значение может быть ПДн (nfr.md §2).
"""

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

VALIDATION_ERROR = "validation_error"
NOT_FOUND = "not_found"
METHOD_NOT_ALLOWED = "method_not_allowed"
INTERNAL_ERROR = "internal_error"
UNAUTHORIZED = "unauthorized"
UPGRADE_REQUIRED = "upgrade_required"

# Части `loc` Pydantic, которые не входят в путь поля договора (`answers.0.question_id`, а не `body.answers.0…`).
_LOC_SOURCES = frozenset({"body", "query", "path", "header", "cookie"})

_STATUS_CODES: Mapping[int, str] = {404: NOT_FOUND, 405: METHOD_NOT_ALLOWED}


class ApiError(Exception):
    """Ошибка API в форме договора. `extra` — дополнительные поля `detail` (`fields`, `retry_after_sec`, …)."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        *,
        headers: Mapping[str, str] | None = None,
        **extra: Any,
    ) -> None:
        super().__init__(code)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.headers = dict(headers or {})
        self.extra = extra


def error_body(code: str, message: str, **extra: Any) -> dict[str, Any]:
    return {"detail": {"code": code, "message": message, **extra}}


def error_response(error: ApiError) -> JSONResponse:
    return JSONResponse(
        status_code=error.status_code,
        content=error_body(error.code, error.message, **error.extra),
        headers=error.headers or None,
    )


def validation_error(fields: Sequence[str], message: str = "Request validation failed") -> ApiError:
    return ApiError(422, VALIDATION_ERROR, message, fields=list(fields))


def field_path(loc: Iterable[str | int]) -> str:
    """`("body", "answers", 0, "question_id")` → `"answers.0.question_id"`."""
    parts = [str(part) for part in loc]
    if parts and parts[0] in _LOC_SOURCES:
        parts = parts[1:]
    return ".".join(parts)


def _validation_fields(exc: RequestValidationError) -> list[str]:
    fields: list[str] = []
    for err in exc.errors():
        if err.get("type") == "json_invalid":
            continue  # `loc` битого JSON — `("body", <позиция символа>)`, а не путь поля
        path = field_path(err.get("loc", ()))
        if path and path not in fields:
            fields.append(path)
    return fields


async def _handle_api_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ApiError)  # noqa: S101 — регистрация ниже гарантирует тип
    return error_response(exc)


async def _handle_validation_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)  # noqa: S101
    # `input`, `ctx` и `msg` Pydantic несут значение поля — наружу и в лог уходят только пути.
    return error_response(validation_error(_validation_fields(exc)))


async def _handle_http_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)  # noqa: S101
    code = _STATUS_CODES.get(exc.status_code, f"http_{exc.status_code}")
    message = exc.detail if isinstance(exc.detail, str) else code
    return error_response(ApiError(exc.status_code, code, message, headers=exc.headers))


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _handle_api_error)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
    app.add_exception_handler(StarletteHTTPException, _handle_http_error)
