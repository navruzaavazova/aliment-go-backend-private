"""Веб-страница нового пароля по ссылке из письма (domain/auth.md §3, `requestPasswordReset`; D90 п. 1, D99).

Вне `/api/v1` и вне договора приложения: её открывает браузер, `X-Contract-Version` он не шлёт — проверки нет.
- `GET /password/reset?token=…` — ссылка действует — форма с почтой, иначе «Ссылка больше не действует» (`410`);
  ничего не меняет — сканеры ссылок её не гасят;
- `POST /password/reset` — форма (`application/x-www-form-urlencoded`, токен — скрытым полем, не в URL): пароль по
  правилам `Password` (модель кодогена — правила одни с `register`) — смена и «Пароль изменён»; не по правилам — форма
  с одной ошибкой (`422`), ссылка цела; сбой сервера — форма с плашкой, ссылка цела (откат).

Лог запроса пишет путь без query — токен в лог не попадает. Тело формы не логируется.
"""

import secrets
from typing import Annotated
from urllib.parse import parse_qs, quote

import structlog
from fastapi import APIRouter, Query, Request
from fastapi.responses import HTMLResponse
from pydantic import ValidationError

from alimentgo.auth.service import RESET_PATH, AuthService
from alimentgo.auth.web.page import (
    PAGE_FORM_ERROR_NO_DIGIT,
    PAGE_FORM_ERROR_TOO_LONG,
    PAGE_FORM_ERROR_TOO_SHORT,
    Page,
    done_page,
    error_page,
    expired_page,
    form_page,
)
from alimentgo.contract import models
from alimentgo.core.clock import Clock
from alimentgo.core.db.session import Database
from alimentgo.core.logging.exceptions import exception_fields

MAX_FORM_BYTES = 4096
PASSWORD_MIN, PASSWORD_MAX = 8, 128  # `Password` в openapi.yaml; сверяет tests/test_password_reset_page.py

router = APIRouter(include_in_schema=False)
_log = structlog.get_logger("alimentgo.auth.web")


def _csp(nonce: str) -> str:
    return (
        f"default-src 'none'; style-src 'nonce-{nonce}'; script-src 'nonce-{nonce}'; form-action 'self'; "
        "base-uri 'none'; frame-ancestors 'none'"
    )


def _respond(page: Page, nonce: str) -> HTMLResponse:
    return HTMLResponse(
        page.body,
        status_code=page.status,
        headers={
            "Content-Security-Policy": _csp(nonce),
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
        },
    )


def password_error(password: str) -> str | None:
    """Одна ошибка по приоритету texts.md §3: длиннее 128 → короче 8 → нет цифры. Решает модель `Password`."""
    try:
        models.Password.model_validate(password)
    except ValidationError:
        length = len(password)  # символы, а не UTF-16-единицы — как JSON Schema
        if length > PASSWORD_MAX:
            return PAGE_FORM_ERROR_TOO_LONG
        if length < PASSWORD_MIN:
            return PAGE_FORM_ERROR_TOO_SHORT
        return PAGE_FORM_ERROR_NO_DIGIT
    return None


def _parts(request: Request) -> tuple[AuthService, Database, Clock]:
    state = request.app.state
    return state.auth, state.database, state.clock


async def read_form(request: Request) -> tuple[bytes, bool]:
    """Тело формы — не больше `MAX_FORM_BYTES`: читаем поток до лимита и бросаем остаток. `True` — тело длиннее.

    Страница — единственный эндпоинт без схемы и без токена: 100 МБ в `POST` не ложатся в память целиком.
    """
    raw = bytearray()
    async for chunk in request.stream():
        raw += chunk
        if len(raw) > MAX_FORM_BYTES:
            return bytes(raw[:MAX_FORM_BYTES]), True
    return bytes(raw), False


def retry_href(token: str) -> str:
    """«Попробовать ещё раз» после сбоя `POST`: ссылка из письма (`GET` с токеном), а не пустой `href` — URL `POST`
    без query открыл бы «Ссылка больше не действует»."""
    return f"{RESET_PATH}?token={quote(token, safe='')}" if token else ""


@router.get(RESET_PATH)
async def open_reset_page(request: Request, token: Annotated[str, Query()] = "") -> HTMLResponse:
    nonce = secrets.token_urlsafe(16)
    auth, database, clock = _parts(request)
    try:
        async with database.session() as session:
            email = await auth.reset_link_email(session, token=token, now=clock())
    except Exception as exc:  # noqa: BLE001 — страница вместо 500 в форме API; ссылка цела
        _log.error("reset_page_failed", **exception_fields(exc))
        return _respond(error_page(nonce=nonce), nonce)
    if email is None:
        return _respond(expired_page(nonce=nonce), nonce)
    return _respond(form_page(email=email, token=token, nonce=nonce), nonce)


@router.post(RESET_PATH)
async def submit_reset_page(request: Request) -> HTMLResponse:
    nonce = secrets.token_urlsafe(16)
    auth, database, clock = _parts(request)
    raw, too_long = await read_form(request)
    fields = parse_qs(raw.decode("utf-8", "replace"), keep_blank_values=True)
    token = fields.get("token", [""])[0]
    password = fields.get("password", [""])[0]
    email: str | None = None
    try:
        async with database.session() as session:
            email = await auth.reset_link_email(session, token=token, now=clock())
            if email is None:
                return _respond(expired_page(nonce=nonce), nonce)
            error = PAGE_FORM_ERROR_TOO_LONG if too_long else password_error(password)
            if error is not None:  # поле пустое: пароль в HTML не возвращается
                return _respond(form_page(email=email, token=token, nonce=nonce, error=error), nonce)
            if not await auth.reset_password(session, token=token, password=password, now=clock()):
                return _respond(expired_page(nonce=nonce), nonce)  # ссылку погасили параллельно
    except Exception as exc:  # noqa: BLE001 — откат: ссылка цела, «Попробовать ещё раз» снова откроет форму
        _log.error("reset_submit_failed", **exception_fields(exc))
        if email is None:  # сломалась проверка ссылки — ссылка цела, повтор открывает её заново
            return _respond(error_page(nonce=nonce, retry_href=retry_href(token)), nonce)
        return _respond(form_page(email=email, token=token, nonce=nonce, server_error=True), nonce)
    return _respond(done_page(nonce=nonce), nonce)
