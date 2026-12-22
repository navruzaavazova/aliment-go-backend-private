"""`Idempotency-Key`: аккаунт и операция, 24 ч, ресурс в той же транзакции (D91 п. 1). Нужен PostgreSQL."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from alimentgo.auth.tokens import KeyRing, sign_access_token
from alimentgo.core.idempotency import Fresh, IdempotencyStore, Mismatch, Replay
from tests.support.accounts import create_account
from tests.support.keys import KID_CURRENT
from tests.support.probe import OPERATION

ALICE = uuid.UUID("00000000-0000-4000-8000-00000000000a")
BOB = uuid.UUID("00000000-0000-4000-8000-00000000000b")


@pytest.fixture(autouse=True)
def _accounts(clean_database: str) -> None:
    """Ключ идемпотентности ссылается на аккаунт (внешний ключ, удаление вместе с аккаунтом)."""
    create_account(clean_database, account_id=ALICE)
    create_account(clean_database, account_id=BOB)


def _headers(ring: KeyRing, account: uuid.UUID, key: str) -> dict[str, str]:
    token = sign_access_token(account, ring, kid=KID_CURRENT, ttl=timedelta(minutes=30))
    return {"Authorization": f"Bearer {token}", "Idempotency-Key": key}


async def test_replay_returns_same_resource(client: httpx.AsyncClient, key_ring: KeyRing) -> None:
    key = str(uuid.uuid4())
    first = await client.post("/probe/idempotent", json={"a": 1}, headers=_headers(key_ring, ALICE, key))
    second = await client.post("/probe/idempotent", json={"a": 1}, headers=_headers(key_ring, ALICE, key))
    assert first.status_code == second.status_code == 201
    assert first.json()["id"] == second.json()["id"]
    assert second.json()["replay"] == "Replay"


async def test_other_body_is_mismatch(client: httpx.AsyncClient, key_ring: KeyRing) -> None:
    key = str(uuid.uuid4())
    first = await client.post("/probe/idempotent", json={"a": 1}, headers=_headers(key_ring, ALICE, key))
    second = await client.post("/probe/idempotent", json={"a": 2}, headers=_headers(key_ring, ALICE, key))
    assert second.json() == {"id": first.json()["id"], "replay": "Mismatch"}


async def test_key_is_scoped_to_account(client: httpx.AsyncClient, key_ring: KeyRing) -> None:
    key = str(uuid.uuid4())
    alice = await client.post("/probe/idempotent", json={}, headers=_headers(key_ring, ALICE, key))
    bob = await client.post("/probe/idempotent", json={}, headers=_headers(key_ring, BOB, key))
    assert alice.json()["id"] != bob.json()["id"]
    assert bob.json()["replay"] is None


async def test_concurrent_requests_create_one_resource(client: httpx.AsyncClient, key_ring: KeyRing) -> None:
    key = str(uuid.uuid4())
    responses = await asyncio.gather(
        *(client.post("/probe/idempotent", json={}, headers=_headers(key_ring, ALICE, key)) for _ in range(3))
    )
    assert {r.status_code for r in responses} == {201}
    assert len({r.json()["id"] for r in responses}) == 1
    assert sorted(str(r.json()["replay"]) for r in responses) == ["None", "Replay", "Replay"]


async def test_key_must_be_uuid(client: httpx.AsyncClient, key_ring: KeyRing) -> None:
    response = await client.post("/probe/idempotent", json={}, headers=_headers(key_ring, ALICE, "not-a-uuid"))
    assert response.status_code == 422
    assert response.json()["detail"]["fields"] == ["Idempotency-Key"]


class _Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 12, 10, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


async def test_expired_key_is_fresh_and_purged(clean_database: str) -> None:
    engine = create_async_engine(clean_database)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    clock = _Clock()
    store = IdempotencyStore(ttl=timedelta(hours=24), now=clock)
    key, resource, other = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()

    async def begin(session: AsyncSession, fingerprint: bytes = b"f") -> Fresh | Replay | Mismatch:
        return await store.begin(session, account_id=ALICE, operation=OPERATION, key=key, fingerprint=fingerprint)

    try:
        async with sessions() as session, session.begin():
            assert isinstance(await begin(session), Fresh)
            await store.complete(
                session, account_id=ALICE, operation=OPERATION, key=key, resource_id=resource, status=201
            )
        clock.now += timedelta(hours=23, minutes=59)
        async with sessions() as session, session.begin():
            assert await begin(session) == Replay(resource, 201)
        # Просроченный ключ без очистки по расписанию: `begin` сам удаляет его и пишет ключ заново.
        clock.now += timedelta(minutes=2)
        async with sessions() as session, session.begin():
            assert isinstance(await begin(session), Fresh)
            await store.complete(session, account_id=ALICE, operation=OPERATION, key=key, resource_id=other, status=201)
        async with sessions() as session, session.begin():
            assert await begin(session) == Replay(other, 201)
        # Очистка по расписанию удаляет только просроченные ключи.
        clock.now += timedelta(hours=24, minutes=1)
        async with sessions() as session, session.begin():
            assert await store.purge_expired(session) == 1
            assert await store.purge_expired(session) == 0
        async with sessions() as session, session.begin():
            assert isinstance(await begin(session), Fresh)
    finally:
        await engine.dispose()


async def test_keys_are_deleted_with_account(client: httpx.AsyncClient, key_ring: KeyRing, clean_database: str) -> None:
    """Внешний ключ `ON DELETE CASCADE`: физическое удаление аккаунта уносит его ключи (D70, D71)."""
    from sqlalchemy import create_engine, text

    await client.post("/probe/idempotent", json={}, headers=_headers(key_ring, ALICE, str(uuid.uuid4())))
    await client.post("/probe/idempotent", json={}, headers=_headers(key_ring, BOB, str(uuid.uuid4())))
    engine = create_engine(clean_database)
    try:
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM accounts WHERE id = :id"), {"id": ALICE})
            owners = connection.execute(text("SELECT account_id FROM idempotency_keys")).scalars().all()
    finally:
        engine.dispose()
    assert owners == [BOB]
