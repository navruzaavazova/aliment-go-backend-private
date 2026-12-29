"""`getAccount` и `deleteAccount` (domain/auth.md §3–4, D70, D71, D90): форма, счётчики, удаление со всем."""

import uuid
from datetime import datetime
from typing import Any

import httpx
import pytest

from alimentgo.auth.texts import ru_days
from alimentgo.main import create_app
from tests.conftest import make_settings
from tests.support.clock import FakeClock
from tests.support.contract import assert_conforms_operation
from tests.support.mail import FakeMailSender
from tests.test_auth_api import API, EMAIL, PASSWORD, _db, bearer, call, detail, register_and_verify

pytestmark = pytest.mark.usefixtures("clean_database")


async def get_me(client: httpx.AsyncClient, headers: dict[str, str]) -> httpx.Response:
    response = await client.get(API + "/me", headers=headers)
    assert_conforms_operation(response, "getAccount")
    return response


async def delete_me(client: httpx.AsyncClient, headers: dict[str, str], password: str) -> httpx.Response:
    response = await client.post(API + "/me/delete", json={"password": password}, headers=headers)
    assert_conforms_operation(response, "deleteAccount")
    return response


async def test_get_account(client: httpx.AsyncClient, mail: FakeMailSender, clock: FakeClock) -> None:
    pair = await register_and_verify(client, mail)
    response = await get_me(client, bearer(pair))
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    assert body["email"] == EMAIL
    assert datetime.fromisoformat(body["created_at"]) == clock()
    assert body["counts"] == {"cases_active": 0, "cases_total": 0, "documents": 0, "submissions": 0}


async def test_get_account_without_token(client: httpx.AsyncClient) -> None:
    response = await get_me(client, {})
    assert (response.status_code, detail(response)["code"]) == (401, "unauthorized")


async def test_delete_wrong_password_limit(client: httpx.AsyncClient, mail: FakeMailSender, clock: FakeClock) -> None:
    pair = await register_and_verify(client, mail)
    for _ in range(5):
        wrong = await delete_me(client, bearer(pair), "Wrong-pass-9")
        assert (wrong.status_code, detail(wrong)["code"]) == (400, "invalid_password")
    limited = await delete_me(client, bearer(pair), PASSWORD)
    assert (limited.status_code, detail(limited)["code"], detail(limited)["retry_after_sec"]) == (
        429,
        "rate_limited",
        900,
    )
    clock.advance(minutes=15)
    assert (await delete_me(client, bearer(pair), PASSWORD)).status_code == 204


async def test_delete_account_everywhere(
    client: httpx.AsyncClient, mail: FakeMailSender, clock: FakeClock, clean_database: str, settings: Any
) -> None:
    phone = await register_and_verify(client, mail)
    tablet = (await call(client, "/auth/login", {"email": EMAIL, "password": PASSWORD})).json()
    key = str(uuid.uuid4())
    probe = await client.post("/probe/idempotent", json={}, headers={**bearer(phone), "Idempotency-Key": key})
    assert probe.status_code == 201
    await call(client, "/auth/password/reset", {"email": EMAIL})
    account_id = _db(clean_database, "SELECT id FROM accounts")[0][0]

    deleted = await delete_me(client, bearer(phone), PASSWORD)
    assert deleted.status_code == 204
    assert deleted.content == b""

    # Другое устройство: access — 401 сразу, refresh — refresh_invalid.
    assert (await get_me(client, bearer(tablet))).status_code == 401
    for pair in (phone, tablet):
        refresh = await call(client, "/auth/refresh", {"refresh_token": pair["refresh_token"]})
        assert (refresh.status_code, detail(refresh)["code"]) == (401, "refresh_invalid")
    # Скрыт сразу, связанное удалено; уничтожение — по сроку (jobs/purge_expired).
    assert _db(clean_database, "SELECT status FROM accounts WHERE id = :id", id=account_id) == [("deleted",)]
    for table in ("sessions", "email_codes", "password_resets", "idempotency_keys"):
        assert _db(clean_database, f"SELECT 1 FROM {table} WHERE account_id = :id", id=account_id) == [], table  # noqa: S608
    # Письмо об удалении — со сроком из настройки.
    farewell = mail.to(EMAIL)[-1]
    assert farewell.template == "mail.deleted"
    assert f"в течение {ru_days(settings.deleted_account_retention_days)}." in farewell.text
    # Вход закрыт, регистрация на ту же почту — новый аккаунт без старых данных.
    login = await call(client, "/auth/login", {"email": EMAIL, "password": PASSWORD})
    assert detail(login)["code"] == "invalid_credentials"
    clock.advance(minutes=5)  # access-JWT дальше не нужен: PyJWT сверяет iat с настоящим временем
    await register_and_verify(client, mail)
    rows = _db(clean_database, "SELECT status, created_at FROM accounts WHERE id <> :id", id=account_id)
    assert rows == [("verified", clock())]


async def test_delete_mail_failure_keeps_204(
    clean_database: str, jwt_keys: dict[str, str], capfd: pytest.CaptureFixture[str]
) -> None:
    """В договоре `503` у `deleteAccount` нет: письмо — после ответа, сбой — только `warning` в лог."""
    mail = FakeMailSender()
    app = create_app(make_settings(jwt_keys), mail_sender=mail)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        pair = await register_and_verify(client, mail)
        mail.fail = True
        assert (await delete_me(client, bearer(pair), PASSWORD)).status_code == 204
    await app.state.database.dispose()
    assert "deleted_mail_failed" in capfd.readouterr().out


async def test_delete_validation(client: httpx.AsyncClient, mail: FakeMailSender) -> None:
    pair = await register_and_verify(client, mail)
    response = await client.post(API + "/me/delete", json={}, headers=bearer(pair))
    assert_conforms_operation(response, "deleteAccount")
    assert (response.status_code, detail(response)["fields"]) == (422, ["password"])


async def test_delete_without_token(client: httpx.AsyncClient) -> None:
    response = await delete_me(client, {}, PASSWORD)
    assert (response.status_code, detail(response)["code"]) == (401, "unauthorized")
