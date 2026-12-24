"""Вход по почте (domain/auth.md §2–5, D90, D91, D99): register, verifyEmail, resendEmailCode, login,
requestPasswordReset, refreshTokens, logout. Каждый ответ — по схеме своей операции. Нужен PostgreSQL."""

import asyncio
from typing import Any

import httpx
import pytest
from sqlalchemy import create_engine, text

from alimentgo.auth import policy
from tests.support.accounts import DEFAULT_PASSWORD, create_account
from tests.support.clock import FakeClock
from tests.support.contract import assert_conforms_operation
from tests.support.mail import FakeMailSender

pytestmark = pytest.mark.usefixtures("clean_database")

API = "/api/v1"
EMAIL = "new-user@example.com"
PASSWORD = "Synthetic-pass-2"
OPERATIONS = {
    "/auth/register": "register",
    "/auth/email/verify": "verifyEmail",
    "/auth/email/resend": "resendEmailCode",
    "/auth/login": "login",
    "/auth/password/reset": "requestPasswordReset",
    "/auth/refresh": "refreshTokens",
    "/auth/logout": "logout",
}


async def call(client: httpx.AsyncClient, path: str, body: dict[str, Any], **kwargs: Any) -> httpx.Response:
    response = await client.post(API + path, json=body, **kwargs)
    assert_conforms_operation(response, OPERATIONS[path])
    return response


def detail(response: httpx.Response) -> dict[str, Any]:
    body: dict[str, Any] = response.json()["detail"]
    return body


def _db(database_url: str, sql: str, **params: Any) -> list[Any]:
    engine = create_engine(database_url)
    try:
        with engine.begin() as connection:
            result = connection.execute(text(sql), params)
            return list(result) if result.returns_rows else []
    finally:
        engine.dispose()


async def register_and_verify(client: httpx.AsyncClient, mail: FakeMailSender, email: str = EMAIL) -> dict[str, str]:
    assert (await call(client, "/auth/register", {"email": email, "password": PASSWORD})).status_code == 202
    response = await call(client, "/auth/email/verify", {"email": email, "code": mail.last_code(email)})
    assert response.status_code == 200
    pair: dict[str, str] = response.json()
    return pair


def bearer(pair: dict[str, str]) -> dict[str, str]:
    return {"Authorization": f"Bearer {pair['access_token']}"}


# --- сквозной путь -------------------------------------------------------------------------------------------------


async def test_full_path(client: httpx.AsyncClient, mail: FakeMailSender) -> None:
    registered = await call(client, "/auth/register", {"email": "  New-User@Example.com ", "password": PASSWORD})
    assert registered.status_code == 202
    assert registered.json() == {"resend_after_sec": 60}
    assert [m.template for m in mail.to(EMAIL)] == ["mail.code"]  # почта нормализована

    verified = await call(client, "/auth/email/verify", {"email": EMAIL, "code": mail.last_code(EMAIL)})
    assert verified.status_code == 200
    pair = verified.json()
    me = await client.get(API + "/me", headers=bearer(pair))
    assert me.status_code == 200
    assert me.json()["email"] == EMAIL

    rotated = await call(client, "/auth/refresh", {"refresh_token": pair["refresh_token"]})
    assert rotated.status_code == 200
    assert rotated.json()["refresh_token"] != pair["refresh_token"]
    assert (await client.get(API + "/me", headers=bearer(rotated.json()))).status_code == 200

    logout = await call(client, "/auth/logout", {"refresh_token": rotated.json()["refresh_token"]})
    assert logout.status_code == 204
    assert logout.content == b""
    after = await call(client, "/auth/refresh", {"refresh_token": rotated.json()["refresh_token"]})
    assert after.status_code == 401
    assert detail(after)["code"] == "refresh_invalid"
    assert "www-authenticate" not in after.headers

    login = await call(client, "/auth/login", {"email": EMAIL.upper(), "password": PASSWORD})
    assert login.status_code == 200


# --- register ------------------------------------------------------------------------------------------------------


async def test_register_repeat_inside_window_sends_nothing(
    client: httpx.AsyncClient, mail: FakeMailSender, clock: FakeClock
) -> None:
    await call(client, "/auth/register", {"email": EMAIL, "password": PASSWORD})
    first_code = mail.last_code(EMAIL)
    clock.advance(seconds=20)
    repeat = await call(client, "/auth/register", {"email": EMAIL, "password": PASSWORD})
    assert repeat.status_code == 202
    assert repeat.json() == {"resend_after_sec": 40}
    assert len(mail.to(EMAIL)) == 1

    clock.advance(seconds=41)
    after = await call(client, "/auth/register", {"email": EMAIL, "password": PASSWORD})
    assert after.json() == {"resend_after_sec": 60}
    assert len(mail.to(EMAIL)) == 2
    second_code = mail.last_code(EMAIL)
    if second_code != first_code:  # новый код гасит прежний
        stale = await call(client, "/auth/email/verify", {"email": EMAIL, "code": first_code})
        assert detail(stale)["code"] == "code_invalid"
    assert (await call(client, "/auth/email/verify", {"email": EMAIL, "code": second_code})).status_code == 200


async def test_register_unverified_overwrites_password(client: httpx.AsyncClient, mail: FakeMailSender) -> None:
    await call(client, "/auth/register", {"email": EMAIL, "password": PASSWORD})
    await call(client, "/auth/register", {"email": EMAIL, "password": "Other-pass-3"})
    await call(client, "/auth/email/verify", {"email": EMAIL, "code": mail.last_code(EMAIL)})
    old = await call(client, "/auth/login", {"email": EMAIL, "password": PASSWORD})
    assert detail(old)["code"] == "invalid_credentials"
    assert (await call(client, "/auth/login", {"email": EMAIL, "password": "Other-pass-3"})).status_code == 200


async def test_register_verified_is_taken(client: httpx.AsyncClient, mail: FakeMailSender) -> None:
    await register_and_verify(client, mail)
    taken = await call(client, "/auth/register", {"email": EMAIL, "password": PASSWORD})
    assert taken.status_code == 409
    assert detail(taken)["code"] == "email_taken"


@pytest.mark.parametrize("password", ["Short-1", "NoDigitsHere", "x1" * 64 + "x"])
async def test_register_password_rules(client: httpx.AsyncClient, password: str) -> None:
    response = await call(client, "/auth/register", {"email": EMAIL, "password": password})
    assert response.status_code == 422
    assert detail(response)["fields"] == ["password"]
    assert password not in response.text


async def test_register_mail_failure_changes_nothing(
    client: httpx.AsyncClient, mail: FakeMailSender, clean_database: str
) -> None:
    mail.fail = True
    failed = await call(client, "/auth/register", {"email": EMAIL, "password": PASSWORD})
    assert failed.status_code == 503
    assert detail(failed)["code"] == "mail_unavailable"
    assert _db(clean_database, "SELECT id FROM accounts") == []
    assert _db(clean_database, "SELECT account_id FROM email_codes") == []

    mail.fail = False
    # Окно не засчитано: письмо уходит сразу, а не через 60 с.
    assert (await call(client, "/auth/register", {"email": EMAIL, "password": PASSWORD})).json() == {
        "resend_after_sec": 60
    }
    assert len(mail.to(EMAIL)) == 1


async def test_register_mail_failure_keeps_old_password(
    client: httpx.AsyncClient, mail: FakeMailSender, clock: FakeClock
) -> None:
    await call(client, "/auth/register", {"email": EMAIL, "password": PASSWORD})
    clock.advance(seconds=61)
    mail.fail = True
    assert (await call(client, "/auth/register", {"email": EMAIL, "password": "Other-pass-3"})).status_code == 503
    mail.fail = False
    code = mail.last_code(EMAIL)  # прежний код цел
    assert (await call(client, "/auth/email/verify", {"email": EMAIL, "code": code})).status_code == 200
    assert (await call(client, "/auth/login", {"email": EMAIL, "password": PASSWORD})).status_code == 200


async def test_concurrent_register_creates_one_account(
    client: httpx.AsyncClient, mail: FakeMailSender, clean_database: str
) -> None:
    responses = await asyncio.gather(
        *(call(client, "/auth/register", {"email": EMAIL, "password": PASSWORD}) for _ in range(3))
    )
    assert {r.status_code for r in responses} == {202}
    assert len(_db(clean_database, "SELECT id FROM accounts")) == 1
    assert len(mail.to(EMAIL)) == 1


# --- verifyEmail ---------------------------------------------------------------------------------------------------


async def test_code_expired_is_one_answer(
    client: httpx.AsyncClient, mail: FakeMailSender, clock: FakeClock, clean_database: str
) -> None:
    """Нет аккаунта, почта подтверждена, код истёк, кода нет — одно тело (не раскрываем)."""
    answers = [await call(client, "/auth/email/verify", {"email": "nobody@example.com", "code": "123456"})]
    await register_and_verify(client, mail, "done@example.com")
    answers.append(await call(client, "/auth/email/verify", {"email": "done@example.com", "code": "123456"}))
    await call(client, "/auth/register", {"email": EMAIL, "password": PASSWORD})
    clock.advance(policy.CODE_TTL)
    answers.append(await call(client, "/auth/email/verify", {"email": EMAIL, "code": mail.last_code(EMAIL)}))
    create_account(clean_database, email="nocode@example.com", status="unverified")
    answers.append(await call(client, "/auth/email/verify", {"email": "nocode@example.com", "code": "123456"}))
    assert {(r.status_code, r.text) for r in answers} == {(400, answers[0].text)}
    assert detail(answers[0])["code"] == "code_expired"


def _wrong(code: str) -> str:
    return f"{(int(code) + 1) % 1_000_000:06d}"


async def test_attempts_then_lock(client: httpx.AsyncClient, mail: FakeMailSender, clock: FakeClock) -> None:
    await call(client, "/auth/register", {"email": EMAIL, "password": PASSWORD})
    code = mail.last_code(EMAIL)
    for left in (4, 3, 2, 1):
        response = await call(client, "/auth/email/verify", {"email": EMAIL, "code": _wrong(code)})
        assert response.status_code == 400
        assert detail(response) == {**detail(response), "code": "code_invalid", "attempts_left": left}
    locked = await call(client, "/auth/email/verify", {"email": EMAIL, "code": _wrong(code)})
    assert locked.status_code == 429
    assert detail(locked)["code"] == "code_locked"
    assert detail(locked)["retry_after_sec"] == 900
    # В блокировке верный код не проверяется; новый код не выдаётся.
    clock.advance(minutes=1)
    still = await call(client, "/auth/email/verify", {"email": EMAIL, "code": code})
    assert (still.status_code, detail(still)["code"], detail(still)["retry_after_sec"]) == (429, "code_locked", 840)
    resend = await call(client, "/auth/email/resend", {"email": EMAIL})
    assert (resend.status_code, detail(resend)["code"]) == (429, "code_locked")
    register = await call(client, "/auth/register", {"email": EMAIL, "password": PASSWORD})
    assert register.json() == {"resend_after_sec": 840}
    assert len(mail.to(EMAIL)) == 1
    # После блокировки — новый код проходит.
    clock.advance(minutes=14)
    assert (await call(client, "/auth/email/resend", {"email": EMAIL})).status_code == 202
    assert (
        await call(client, "/auth/email/verify", {"email": EMAIL, "code": mail.last_code(EMAIL)})
    ).status_code == 200


async def test_new_code_does_not_reset_counter(
    client: httpx.AsyncClient, mail: FakeMailSender, clock: FakeClock
) -> None:
    """«5 подряд» — через новые коды тоже: иначе повтор раз в 60 с давал бы бесконечные попытки (D99)."""
    await call(client, "/auth/register", {"email": EMAIL, "password": PASSWORD})
    for _ in range(3):
        await call(client, "/auth/email/verify", {"email": EMAIL, "code": _wrong(mail.last_code(EMAIL))})
    clock.advance(seconds=61)
    await call(client, "/auth/email/resend", {"email": EMAIL})
    response = await call(client, "/auth/email/verify", {"email": EMAIL, "code": _wrong(mail.last_code(EMAIL))})
    assert detail(response)["attempts_left"] == 1


# --- resendEmailCode -----------------------------------------------------------------------------------------------


async def test_resend_same_for_known_and_unknown(
    client: httpx.AsyncClient, mail: FakeMailSender, clock: FakeClock
) -> None:
    await call(client, "/auth/register", {"email": EMAIL, "password": PASSWORD})
    clock.advance(seconds=61)
    known = await call(client, "/auth/email/resend", {"email": EMAIL})
    unknown = await call(client, "/auth/email/resend", {"email": "nobody@example.com"})
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json()) == (202, {"resend_after_sec": 60})
    assert len(mail.to(EMAIL)) == 2
    assert mail.to("nobody@example.com") == []
    clock.advance(seconds=15)
    known_429 = await call(client, "/auth/email/resend", {"email": EMAIL})
    unknown_429 = await call(client, "/auth/email/resend", {"email": "nobody@example.com"})
    assert known_429.status_code == unknown_429.status_code == 429
    assert (
        detail(known_429)
        == detail(unknown_429)
        == {
            "code": "rate_limited",
            "message": "Too many requests",
            "retry_after_sec": 45,
        }
    )


async def test_resend_for_verified_sends_nothing(
    client: httpx.AsyncClient, mail: FakeMailSender, clock: FakeClock
) -> None:
    await register_and_verify(client, mail)
    clock.advance(seconds=61)
    response = await call(client, "/auth/email/resend", {"email": EMAIL})
    assert response.status_code == 202
    assert len(mail.to(EMAIL)) == 1


async def test_resend_mail_failure(client: httpx.AsyncClient, mail: FakeMailSender, clock: FakeClock) -> None:
    await call(client, "/auth/register", {"email": EMAIL, "password": PASSWORD})
    code = mail.last_code(EMAIL)
    clock.advance(seconds=61)
    mail.fail = True
    assert (await call(client, "/auth/email/resend", {"email": EMAIL})).status_code == 503
    mail.fail = False
    assert (await call(client, "/auth/email/verify", {"email": EMAIL, "code": code})).status_code == 200


async def test_concurrent_resend_sends_one_mail(
    client: httpx.AsyncClient, mail: FakeMailSender, clock: FakeClock
) -> None:
    await call(client, "/auth/register", {"email": EMAIL, "password": PASSWORD})
    clock.advance(seconds=61)
    responses = await asyncio.gather(*(call(client, "/auth/email/resend", {"email": EMAIL}) for _ in range(3)))
    assert sorted(r.status_code for r in responses) == [202, 429, 429]
    assert len(mail.to(EMAIL)) == 2


# --- login ---------------------------------------------------------------------------------------------------------


async def test_login_does_not_reveal_account(client: httpx.AsyncClient, mail: FakeMailSender) -> None:
    await register_and_verify(client, mail)
    wrong = await call(client, "/auth/login", {"email": EMAIL, "password": "Wrong-pass-9"})
    unknown = await call(client, "/auth/login", {"email": "nobody@example.com", "password": PASSWORD})
    assert (wrong.status_code, wrong.text) == (unknown.status_code, unknown.text)
    assert detail(wrong)["code"] == "invalid_credentials"


async def test_login_unverified(client: httpx.AsyncClient, mail: FakeMailSender, clock: FakeClock) -> None:
    await call(client, "/auth/register", {"email": EMAIL, "password": PASSWORD})
    clock.advance(seconds=10)
    inside = await call(client, "/auth/login", {"email": EMAIL, "password": PASSWORD})
    assert inside.status_code == 403
    assert detail(inside)["code"] == "email_not_verified"
    assert detail(inside)["resend_after_sec"] == 50
    assert len(mail.to(EMAIL)) == 1
    clock.advance(seconds=51)
    after = await call(client, "/auth/login", {"email": EMAIL, "password": PASSWORD})
    assert detail(after)["resend_after_sec"] == 60
    assert len(mail.to(EMAIL)) == 2
    wrong = await call(client, "/auth/login", {"email": EMAIL, "password": "Wrong-pass-9"})
    assert detail(wrong)["code"] == "invalid_credentials"  # при неверном пароле статус не раскрывается
    clock.advance(seconds=61)
    mail.fail = True
    failed = await call(client, "/auth/login", {"email": EMAIL, "password": PASSWORD})
    assert (failed.status_code, detail(failed)["code"]) == (503, "mail_unavailable")


async def test_login_failures_limit(client: httpx.AsyncClient, mail: FakeMailSender, clock: FakeClock) -> None:
    await register_and_verify(client, mail)
    for _ in range(10):
        assert (await call(client, "/auth/login", {"email": EMAIL, "password": "Wrong-pass-9"})).status_code == 400
        clock.advance(seconds=10)
    limited = await call(client, "/auth/login", {"email": EMAIL, "password": PASSWORD})
    assert limited.status_code == 429  # даже с верным паролем
    assert detail(limited)["code"] == "rate_limited"
    assert detail(limited)["retry_after_sec"] == 15 * 60 - 100
    clock.advance(seconds=15 * 60 - 100)
    assert (await call(client, "/auth/login", {"email": EMAIL, "password": PASSWORD})).status_code == 200


async def test_login_success_does_not_reset_failures(
    client: httpx.AsyncClient, mail: FakeMailSender, clean_database: str
) -> None:
    await register_and_verify(client, mail)
    for _ in range(9):
        await call(client, "/auth/login", {"email": EMAIL, "password": "Wrong-pass-9"})
    assert (await call(client, "/auth/login", {"email": EMAIL, "password": PASSWORD})).status_code == 200
    await call(client, "/auth/login", {"email": EMAIL, "password": "Wrong-pass-9"})
    assert (await call(client, "/auth/login", {"email": EMAIL, "password": PASSWORD})).status_code == 429


async def test_login_rehashes_weaker_hash(client: httpx.AsyncClient, clean_database: str) -> None:
    import argon2

    weak = argon2.PasswordHasher(time_cost=1, memory_cost=8192).hash(DEFAULT_PASSWORD)
    account = create_account(clean_database, email=EMAIL)
    _db(clean_database, "UPDATE accounts SET password_hash = :h WHERE id = :id", h=weak, id=account)
    assert (await call(client, "/auth/login", {"email": EMAIL, "password": DEFAULT_PASSWORD})).status_code == 200
    stored = _db(clean_database, "SELECT password_hash FROM accounts")[0][0]
    assert stored != weak
    assert "m=19456,t=2,p=1" in stored


# --- лимиты с адреса -----------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("path", "rule", "body"),
    [
        ("/auth/register", policy.IP_REGISTER, {"password": PASSWORD}),
        ("/auth/email/resend", policy.IP_RESEND, {}),
        ("/auth/password/reset", policy.IP_PASSWORD_RESET, {}),
        ("/auth/login", policy.IP_LOGIN, {"password": PASSWORD}),
    ],
)
async def test_ip_limits(client: httpx.AsyncClient, path: str, rule: Any, body: dict[str, str]) -> None:
    """Считаются все запросы операции с адреса, с любым исходом; другая операция — своя корзина."""
    for index in range(rule.limit):
        response = await call(client, path, {"email": f"u{index}@example.com", **body})
        assert response.status_code != 429, index
    limited = await call(client, path, {"email": "last@example.com", **body})
    assert limited.status_code == 429
    assert detail(limited)["code"] == "rate_limited"
    assert detail(limited)["retry_after_sec"] == 15 * 60
    other = "/auth/login" if path != "/auth/login" else "/auth/register"
    assert (await call(client, other, {"email": "other@example.com", "password": PASSWORD})).status_code != 429


async def test_ip_limit_buckets_by_client_address(clean_database: str, jwt_keys: dict[str, str]) -> None:
    """За доверенным прокси корзина — адрес из XFF; от недоверенного адреса XFF корзину не меняет."""
    from alimentgo.main import create_app
    from tests.conftest import make_settings

    app = create_app(make_settings(jwt_keys, FORWARDED_ALLOW_IPS="10.0.0.1"), mail_sender=FakeMailSender())
    sent = 0

    async def resend(client_ip: str, xff: str) -> int:
        nonlocal sent
        sent += 1  # каждой попытке — своя почта: окно повтора письма не мешает
        transport = httpx.ASGITransport(app=app, client=(client_ip, 1234))
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                API + "/auth/email/resend", json={"email": f"x{sent}@example.com"}, headers={"X-Forwarded-For": xff}
            )
            return response.status_code

    attempts = policy.IP_RESEND.limit + 1
    try:
        untrusted = [await resend("198.51.100.1", f"203.0.113.{i}") for i in range(attempts)]
        assert untrusted == [202] * (attempts - 1) + [429]
        proxied = [await resend("10.0.0.1", f"203.0.113.{i}") for i in range(attempts)]
        assert proxied == [202] * attempts
    finally:
        await app.state.database.dispose()


# --- requestPasswordReset ------------------------------------------------------------------------------------------


async def test_reset_same_for_any_email(client: httpx.AsyncClient, mail: FakeMailSender, clock: FakeClock) -> None:
    await register_and_verify(client, mail)
    known = await call(client, "/auth/password/reset", {"email": EMAIL})
    unknown = await call(client, "/auth/password/reset", {"email": "nobody@example.com"})
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json()) == (202, {"resend_after_sec": 60})
    assert mail.to(EMAIL)[-1].template == "mail.reset"
    assert mail.last_reset_url(EMAIL).startswith("http://localhost:8000/password/reset?token=")
    assert mail.to("nobody@example.com") == []
    clock.advance(seconds=30)
    for email in (EMAIL, "nobody@example.com"):
        limited = await call(client, "/auth/password/reset", {"email": email})
        assert (limited.status_code, detail(limited)["retry_after_sec"]) == (429, 30)


async def test_reset_for_unverified_sends_nothing(client: httpx.AsyncClient, mail: FakeMailSender) -> None:
    await call(client, "/auth/register", {"email": EMAIL, "password": PASSWORD})
    assert (await call(client, "/auth/password/reset", {"email": EMAIL})).status_code == 202
    assert [m.template for m in mail.to(EMAIL)] == ["mail.code"]


async def test_reset_mail_failure(client: httpx.AsyncClient, mail: FakeMailSender, clean_database: str) -> None:
    await register_and_verify(client, mail)
    mail.fail = True
    assert (await call(client, "/auth/password/reset", {"email": EMAIL})).status_code == 503
    assert _db(clean_database, "SELECT account_id FROM password_resets") == []


# --- refreshTokens / logout ----------------------------------------------------------------------------------------


async def test_refresh_reuse_revokes_chain(client: httpx.AsyncClient, mail: FakeMailSender) -> None:
    first = await register_and_verify(client, mail)
    other_device = (await call(client, "/auth/login", {"email": EMAIL, "password": PASSWORD})).json()
    second = (await call(client, "/auth/refresh", {"refresh_token": first["refresh_token"]})).json()
    reuse = await call(client, "/auth/refresh", {"refresh_token": first["refresh_token"]})
    assert (reuse.status_code, detail(reuse)["code"]) == (401, "refresh_invalid")
    # Вся цепочка отозвана, в том числе новый токен; другая цепочка (другое устройство) жива.
    assert (await call(client, "/auth/refresh", {"refresh_token": second["refresh_token"]})).status_code == 401
    assert (await call(client, "/auth/refresh", {"refresh_token": other_device["refresh_token"]})).status_code == 200


async def test_concurrent_refresh_one_wins(client: httpx.AsyncClient, mail: FakeMailSender) -> None:
    pair = await register_and_verify(client, mail)
    responses = await asyncio.gather(
        *(call(client, "/auth/refresh", {"refresh_token": pair["refresh_token"]}) for _ in range(2))
    )
    assert sorted(r.status_code for r in responses) == [200, 401]
    # Проигравший — повтор погашенного refresh: цепочка отозвана, пара победителя тоже не работает (D90 п. 2).
    winner = next(r for r in responses if r.status_code == 200).json()
    after = await call(client, "/auth/refresh", {"refresh_token": winner["refresh_token"]})
    assert (after.status_code, detail(after)["code"]) == (401, "refresh_invalid")


async def test_refresh_expires(client: httpx.AsyncClient, mail: FakeMailSender, clock: FakeClock) -> None:
    pair = await register_and_verify(client, mail)
    clock.advance(policy.REFRESH_TTL)
    assert (await call(client, "/auth/refresh", {"refresh_token": pair["refresh_token"]})).status_code == 401


@pytest.mark.parametrize("token", ["", "garbage", "x" * 43, "a.b.c"])
async def test_refresh_and_logout_with_unknown_token(client: httpx.AsyncClient, token: str) -> None:
    refresh = await call(client, "/auth/refresh", {"refresh_token": token})
    assert (refresh.status_code, detail(refresh)["code"]) == (401, "refresh_invalid")
    assert (await call(client, "/auth/logout", {"refresh_token": token})).status_code == 204


@pytest.mark.parametrize(
    "content", [b"", b"{}", b"not json", b"[]", b'{"refresh_token": 1}', b'{"token": "x"}'], ids=repr
)
async def test_refresh_and_logout_with_invalid_body(client: httpx.AsyncClient, content: bytes) -> None:
    """`422` в договоре у этих операций нет (AG-0061, тестирование): refresh — `401`, logout — `204`."""
    headers = {"Content-Type": "application/json"}
    refresh = await client.post(API + "/auth/refresh", content=content, headers=headers)
    assert_conforms_operation(refresh, "refreshTokens")
    assert (refresh.status_code, detail(refresh)["code"]) == (401, "refresh_invalid")
    logout = await client.post(API + "/auth/logout", content=content, headers=headers)
    assert_conforms_operation(logout, "logout")
    assert logout.status_code == 204


async def test_logout_is_idempotent(client: httpx.AsyncClient, mail: FakeMailSender) -> None:
    pair = await register_and_verify(client, mail)
    for _ in range(2):
        assert (await call(client, "/auth/logout", {"refresh_token": pair["refresh_token"]})).status_code == 204
    refresh = await call(client, "/auth/refresh", {"refresh_token": pair["refresh_token"]})
    assert refresh.status_code == 401


async def test_logout_ignores_authorization(client: httpx.AsyncClient, mail: FakeMailSender) -> None:
    pair = await register_and_verify(client, mail)
    response = await call(
        client, "/auth/logout", {"refresh_token": pair["refresh_token"]}, headers={"Authorization": "Bearer expired"}
    )
    assert response.status_code == 204


# --- сквозные правила ----------------------------------------------------------------------------------------------


async def test_upgrade_required_on_auth(client: httpx.AsyncClient) -> None:
    response = await call(
        client, "/auth/login", {"email": EMAIL, "password": PASSWORD}, headers={"X-Contract-Version": "0.1"}
    )
    assert (response.status_code, detail(response)["code"]) == (426, "upgrade_required")
    assert "date" in response.headers


async def test_validation_without_values(client: httpx.AsyncClient) -> None:
    response = await call(client, "/auth/email/verify", {"email": "not-an-email", "code": "12a456"})
    assert response.status_code == 422
    assert sorted(detail(response)["fields"]) == ["code", "email"]
    assert "not-an-email" not in response.text
    assert "12a456" not in response.text
