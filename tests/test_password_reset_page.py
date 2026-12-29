"""Страница нового пароля (texts.md §3, reset-page.html; D90 п. 1, D99): состояния, одна успешная смена гасит ссылку,
открытие — нет; ошибки не гасят; заголовки безопасности; токен и пароль — не в HTML и не в логах."""

import asyncio
import re
from typing import Any
from urllib.parse import urlsplit

import httpx
import pytest
from sqlalchemy.exc import OperationalError
from starlette.requests import Request

from alimentgo.auth import policy
from alimentgo.auth.service import AuthService
from alimentgo.auth.web import page
from alimentgo.auth.web.router import MAX_FORM_BYTES, PASSWORD_MAX, PASSWORD_MIN, read_form
from tests.support.clock import FakeClock
from tests.support.contract import contract_schemas
from tests.support.mail import FakeMailSender
from tests.test_auth_api import EMAIL, PASSWORD, call, register_and_verify

pytestmark = pytest.mark.usefixtures("clean_database")

NEW_PASSWORD = "Новый-пароль-2026"


async def reset_link(client: httpx.AsyncClient, mail: FakeMailSender) -> tuple[str, str]:
    """Аккаунт, письмо со ссылкой → (путь страницы с query, токен)."""
    await register_and_verify(client, mail)
    await call(client, "/auth/password/reset", {"email": EMAIL})
    url = urlsplit(mail.last_reset_url(EMAIL))
    return f"{url.path}?{url.query}", url.query.removeprefix("token=")


async def submit(client: httpx.AsyncClient, token: str, password: str) -> httpx.Response:
    return await client.post(
        "/password/reset",
        data={"token": token, "password": password, "username": EMAIL},
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )


def _state(response: httpx.Response) -> str:
    title = re.search(r"<title>([^<]*)</title>", response.text)
    assert title is not None
    return title.group(1)


async def test_form_then_done(client: httpx.AsyncClient, mail: FakeMailSender) -> None:
    path, token = await reset_link(client, mail)
    opened = await client.get(path)
    assert opened.status_code == 200
    assert _state(opened) == page.PAGE_FORM_TITLE_TAG
    assert f'<span class="pg-email">{EMAIL}</span>' in opened.text
    assert f'name="token" value="{token}"' in opened.text
    again = await client.get(path)  # открытие ссылку не гасит (почтовые сканеры)
    assert _state(again) == page.PAGE_FORM_TITLE_TAG

    done = await submit(client, token, NEW_PASSWORD)
    assert done.status_code == 200
    assert _state(done) == page.PAGE_DONE_TITLE_TAG
    assert page.PAGE_DONE_SESSIONS in done.text
    assert EMAIL not in done.text

    # Вход новым паролем, старым — нет; сессии не отозваны (AG-0032).
    assert (await call(client, "/auth/login", {"email": EMAIL, "password": NEW_PASSWORD})).status_code == 200
    assert (await call(client, "/auth/login", {"email": EMAIL, "password": PASSWORD})).status_code == 400
    # Ссылка погашена: и открытие, и повторная отправка — «устарела».
    for response in (await client.get(path), await submit(client, token, "Other-pass-77")):
        assert response.status_code == 410
        assert _state(response) == page.PAGE_EXPIRED_TITLE_TAG
        assert EMAIL not in response.text


async def test_sessions_survive_reset(client: httpx.AsyncClient, mail: FakeMailSender) -> None:
    _path, token = await reset_link(client, mail)
    login = (await call(client, "/auth/login", {"email": EMAIL, "password": PASSWORD})).json()
    await submit(client, token, NEW_PASSWORD)
    assert (await call(client, "/auth/refresh", {"refresh_token": login["refresh_token"]})).status_code == 200


@pytest.mark.parametrize(
    ("password", "error"),
    [
        ("", page.PAGE_FORM_ERROR_TOO_SHORT),
        ("Ab1", page.PAGE_FORM_ERROR_TOO_SHORT),
        ("qzwvk", page.PAGE_FORM_ERROR_TOO_SHORT),  # и коротко, и без цифры — одна ошибка по приоритету
        ("Без-цифр-совсем", page.PAGE_FORM_ERROR_NO_DIGIT),
        ("x" * 129, page.PAGE_FORM_ERROR_TOO_LONG),
        ("1" * 200, page.PAGE_FORM_ERROR_TOO_LONG),
    ],
)
async def test_password_rules(client: httpx.AsyncClient, mail: FakeMailSender, password: str, error: str) -> None:
    path, token = await reset_link(client, mail)
    response = await submit(client, token, password)
    assert response.status_code == 422
    assert f'<p class="fld-err" id="pw-err">{error}</p>' in response.text
    assert 'class="fld fld--error"' in response.text
    if password:
        assert password not in response.text  # пароль в HTML не возвращается
    assert _state(await client.get(path)) == page.PAGE_FORM_TITLE_TAG  # ссылка цела


async def test_expired_after_hour(client: httpx.AsyncClient, mail: FakeMailSender, clock: FakeClock) -> None:
    path, token = await reset_link(client, mail)
    clock.advance(policy.RESET_TTL)
    assert (await client.get(path)).status_code == 410
    assert (await submit(client, token, NEW_PASSWORD)).status_code == 410


async def test_new_link_replaces_previous(client: httpx.AsyncClient, mail: FakeMailSender, clock: FakeClock) -> None:
    first_path, _ = await reset_link(client, mail)
    clock.advance(seconds=61)
    await call(client, "/auth/password/reset", {"email": EMAIL})
    second = urlsplit(mail.last_reset_url(EMAIL))
    assert (await client.get(first_path)).status_code == 410
    assert (await client.get(f"{second.path}?{second.query}")).status_code == 200


@pytest.mark.parametrize("query", ["", "?token=", "?token=short", '?token="><script>alert(1)</script>'])
async def test_garbage_token(client: httpx.AsyncClient, query: str) -> None:
    response = await client.get("/password/reset" + query)
    assert response.status_code == 410
    assert "<script>alert" not in response.text


async def test_security_headers(client: httpx.AsyncClient, mail: FakeMailSender) -> None:
    path, _ = await reset_link(client, mail)
    response = await client.get(path)
    nonce = re.search(r'<style nonce="([^"]+)">', response.text)
    assert nonce is not None
    csp = response.headers["content-security-policy"]
    assert f"style-src 'nonce-{nonce.group(1)}'" in csp
    assert f"script-src 'nonce-{nonce.group(1)}'" in csp
    assert f'<script nonce="{nonce.group(1)}">' in response.text
    for part in ("default-src 'none'", "form-action 'self'", "base-uri 'none'", "frame-ancestors 'none'"):
        assert part in csp
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert '<meta name="referrer" content="no-referrer">' in response.text
    assert '<meta name="robots" content="noindex, nofollow">' in response.text
    assert "http://" not in response.text.replace("http://www.w3.org", "")  # внешних ресурсов нет
    assert (await client.get(path)).headers["content-security-policy"] != csp  # nonce — на ответ


async def test_failure_on_submit_keeps_link(
    client: httpx.AsyncClient, mail: FakeMailSender, monkeypatch: pytest.MonkeyPatch
) -> None:
    _path, token = await reset_link(client, mail)

    async def broken(*_: Any, **__: Any) -> bool:
        raise OperationalError("UPDATE", {}, Exception("db down"))

    monkeypatch.setattr(AuthService, "reset_password", broken)
    response = await submit(client, token, NEW_PASSWORD)
    assert response.status_code == 500
    assert page.PAGE_FORM_ERROR_SERVER in response.text
    assert _state(response) == page.PAGE_FORM_TITLE_TAG
    monkeypatch.undo()
    assert (await submit(client, token, NEW_PASSWORD)).status_code == 200


async def test_failure_on_open(
    client: httpx.AsyncClient, mail: FakeMailSender, monkeypatch: pytest.MonkeyPatch
) -> None:
    path, _ = await reset_link(client, mail)

    async def broken(*_: Any, **__: Any) -> str:
        raise OperationalError("SELECT", {}, Exception("db down"))

    monkeypatch.setattr(AuthService, "reset_link_email", broken)
    response = await client.get(path)
    assert response.status_code == 500
    assert _state(response) == page.PAGE_ERROR_TITLE_TAG
    assert '<a class="btn" href="">' in response.text
    assert EMAIL not in response.text


async def test_failure_on_submit_before_link_check_retries_the_link(
    client: httpx.AsyncClient, mail: FakeMailSender, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Сломалась проверка ссылки в `POST`: «Попробовать ещё раз» ведёт на ссылку из письма, а не на URL `POST`."""
    path, token = await reset_link(client, mail)

    async def broken(*_: Any, **__: Any) -> str:
        raise OperationalError("SELECT", {}, Exception("db down"))

    monkeypatch.setattr(AuthService, "reset_link_email", broken)
    response = await submit(client, token, NEW_PASSWORD)
    assert response.status_code == 500
    assert _state(response) == page.PAGE_ERROR_TITLE_TAG
    assert f'<a class="btn" href="{path}">' in response.text
    monkeypatch.undo()
    assert _state(await client.get(path)) == page.PAGE_FORM_TITLE_TAG  # ссылка цела


async def test_two_submits_with_one_link_change_password_once(client: httpx.AsyncClient, mail: FakeMailSender) -> None:
    """Гонка двух `POST` одной ссылки: ровно один «Пароль изменён», второй — «устарела» (D99: одна успешная смена)."""
    _path, token = await reset_link(client, mail)
    first, second = await asyncio.gather(submit(client, token, NEW_PASSWORD), submit(client, token, "Other-pass-77"))
    assert sorted((r.status_code, _state(r)) for r in (first, second)) == [
        (200, page.PAGE_DONE_TITLE_TAG),
        (410, page.PAGE_EXPIRED_TITLE_TAG),
    ]
    winner = NEW_PASSWORD if first.status_code == 200 else "Other-pass-77"
    assert (await call(client, "/auth/login", {"email": EMAIL, "password": winner})).status_code == 200


async def test_too_long_form_keeps_link(client: httpx.AsyncClient, mail: FakeMailSender) -> None:
    path, token = await reset_link(client, mail)
    response = await submit(client, token, "Aa1" * MAX_FORM_BYTES)
    assert response.status_code == 422
    assert f'<p class="fld-err" id="pw-err">{page.PAGE_FORM_ERROR_TOO_LONG}</p>' in response.text
    assert _state(await client.get(path)) == page.PAGE_FORM_TITLE_TAG


async def test_form_body_is_read_only_up_to_limit() -> None:
    """Неаутентифицированный `POST` на сотни мегабайт не читается целиком: поток бросаем после лимита."""
    received = 0

    async def receive() -> dict[str, Any]:
        nonlocal received
        received += 1
        return {"type": "http.request", "body": b"x" * 1024, "more_body": received < 100_000}

    request = Request({"type": "http", "method": "POST", "headers": []}, receive)
    raw, too_long = await read_form(request)
    assert too_long
    assert len(raw) == MAX_FORM_BYTES
    assert received <= MAX_FORM_BYTES // 1024 + 1


async def test_no_contract_header_needed(client: httpx.AsyncClient, mail: FakeMailSender) -> None:
    """Браузер `X-Contract-Version` не шлёт — проверки нет (D90 п. 5)."""
    path, _ = await reset_link(client, mail)
    assert (await client.get(path)).status_code == 200


def test_rule_numbers_match_contract() -> None:
    password = contract_schemas().openapi["components"]["schemas"]["Password"]
    assert (password["minLength"], password["maxLength"]) == (PASSWORD_MIN, PASSWORD_MAX)
    assert "128" in page.PAGE_FORM_ERROR_TOO_LONG
    assert "8" in page.PAGE_FORM_ERROR_TOO_SHORT
    assert "8" in page.PAGE_FORM_RULE_LENGTH
