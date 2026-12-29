"""Очистка по срокам (`jobs/purge_expired`): коды, ссылки, сессии, лимиты; уничтожение аккаунтов со всем связанным."""

import uuid
from datetime import timedelta

import httpx
import pytest

from alimentgo.auth import policy
from alimentgo.core.config import Settings
from alimentgo.jobs.purge_expired import run
from tests.support.accounts import create_account
from tests.support.clock import FakeClock
from tests.support.mail import FakeMailSender
from tests.test_auth_api import EMAIL, PASSWORD, _db, bearer, call, register_and_verify

pytestmark = pytest.mark.usefixtures("clean_database")

TABLES = ("accounts", "email_codes", "password_resets", "sessions", "rate_limits", "idempotency_keys")


def _counts(database_url: str) -> dict[str, int]:
    return {table: _db(database_url, f"SELECT count(*) FROM {table}")[0][0] for table in TABLES}  # noqa: S608


async def test_nothing_due_nothing_purged(
    client: httpx.AsyncClient, mail: FakeMailSender, settings: Settings, clock: FakeClock, clean_database: str
) -> None:
    await call(client, "/auth/register", {"email": EMAIL, "password": PASSWORD})
    before = _counts(clean_database)
    assert set((await run(settings, clock)).values()) == {0}
    assert _counts(clean_database) == before


async def test_expired_rows_are_purged(
    client: httpx.AsyncClient, mail: FakeMailSender, settings: Settings, clock: FakeClock, clean_database: str
) -> None:
    await register_and_verify(client, mail)  # сессия, окно письма
    await call(client, "/auth/password/reset", {"email": EMAIL})  # ссылка
    await call(client, "/auth/register", {"email": "pending@example.com", "password": PASSWORD})  # код
    clock.advance(policy.RESET_TTL)
    counts = await run(settings, clock)
    assert counts["email_codes"] == 1
    assert counts["password_resets"] == 1
    assert counts["rate_limits"] >= 2  # окна писем и сброса; IP-лимиты (15 мин) — тоже
    assert counts["sessions"] == 0
    clock.advance(policy.REFRESH_TTL)
    counts = await run(settings, clock)
    assert counts["sessions"] == 1


async def test_locked_code_stays_until_lock_ends(
    client: httpx.AsyncClient, mail: FakeMailSender, settings: Settings, clock: FakeClock, clean_database: str
) -> None:
    await call(client, "/auth/register", {"email": EMAIL, "password": PASSWORD})
    for _ in range(policy.CODE_MAX_FAILED):
        await call(client, "/auth/email/verify", {"email": EMAIL, "code": "000000"})
    clock.advance(policy.CODE_TTL)  # код истёк, блокировка идёт
    assert (await run(settings, clock))["email_codes"] == 0
    clock.advance(policy.CODE_LOCK - policy.CODE_TTL)
    assert (await run(settings, clock))["email_codes"] == 1


async def test_unverified_account_destroyed_after_7_days(
    settings: Settings, clock: FakeClock, clean_database: str
) -> None:
    young = create_account(clean_database, status="unverified", created_at=clock() - timedelta(days=6, hours=23))
    old = create_account(clean_database, status="unverified", created_at=clock() - policy.UNVERIFIED_TTL)
    verified = create_account(clean_database, created_at=clock() - timedelta(days=30))
    counts = await run(settings, clock)
    assert counts["unverified_accounts"] == 1
    assert {row[0] for row in _db(clean_database, "SELECT id FROM accounts")} == {young, verified}
    assert old not in {row[0] for row in _db(clean_database, "SELECT id FROM accounts")}


async def test_reregistration_restarts_unverified_ttl(
    client: httpx.AsyncClient, mail: FakeMailSender, settings: Settings, clock: FakeClock, clean_database: str
) -> None:
    """Перерегистрировался на 7-й день — срок считается от последней регистрации, код не пропадёт посреди ввода."""
    await call(client, "/auth/register", {"email": EMAIL, "password": PASSWORD})
    clock.advance(policy.UNVERIFIED_TTL - timedelta(minutes=5))
    assert (await call(client, "/auth/register", {"email": EMAIL, "password": PASSWORD})).status_code == 202
    clock.advance(minutes=6)  # 7 дней от первой регистрации прошли, код ещё жив
    assert (await run(settings, clock))["unverified_accounts"] == 0
    code = mail.last_code(EMAIL)
    assert (await call(client, "/auth/email/verify", {"email": EMAIL, "code": code})).status_code == 200


async def test_deleted_account_destroyed_after_retention(
    client: httpx.AsyncClient, mail: FakeMailSender, settings: Settings, clock: FakeClock, clean_database: str
) -> None:
    """Удалённый — скрыт сразу, физически — через `DELETED_ACCOUNT_RETENTION_DAYS` со всем связанным (CASCADE)."""
    pair = await register_and_verify(client, mail)
    key = str(uuid.uuid4())
    await client.post("/probe/idempotent", json={}, headers={**bearer(pair), "Idempotency-Key": key})
    response = await client.post("/api/v1/me/delete", json={"password": PASSWORD}, headers=bearer(pair))
    assert response.status_code == 204
    retention = timedelta(days=settings.deleted_account_retention_days)
    clock.advance(retention - timedelta(minutes=1))
    assert (await run(settings, clock))["deleted_accounts"] == 0
    assert _db(clean_database, "SELECT status FROM accounts") == [("deleted",)]
    clock.advance(minutes=1)
    assert (await run(settings, clock))["deleted_accounts"] == 1
    assert _counts(clean_database)["accounts"] == 0


async def test_destroying_account_cascades(settings: Settings, clock: FakeClock, clean_database: str) -> None:
    account = create_account(clean_database, status="unverified", created_at=clock() - policy.UNVERIFIED_TTL)
    _db(
        clean_database,
        "INSERT INTO email_codes (account_id, code_hash, expires_at) VALUES (:id, '\\x00', :exp)",
        id=account,
        exp=clock() + timedelta(days=1),
    )
    await run(settings, clock)
    assert _counts(clean_database)["email_codes"] == 0
