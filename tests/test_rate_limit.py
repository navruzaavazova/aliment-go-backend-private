"""Окна и лимиты в БД (domain/auth.md §9, D99): атомарно между сессиями, окно — по часам приложения."""

import asyncio
from collections.abc import AsyncIterator
from datetime import timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from alimentgo.core.rate_limit import RateLimit, RateLimited, RateLimiter, seconds_until, subject_key
from tests.support.clock import FakeClock

RULE = RateLimit("test_rule", 2, timedelta(minutes=15))
KEY = b"k" * 32


@pytest.fixture
async def sessions(clean_database: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(clean_database)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


async def _hit(sessions: async_sessionmaker[AsyncSession], subject: bytes, clock: FakeClock, pause: float = 0) -> int:
    """Удар в своей транзакции; `pause` держит блокировку строки — окно для гонки."""
    async with sessions() as session, session.begin():
        bucket = await RateLimiter().hit_or_raise(session, RULE, subject, clock())
        await asyncio.sleep(pause)
        return bucket.row.hits


async def test_limit_and_window(sessions: async_sessionmaker[AsyncSession]) -> None:
    clock = FakeClock()
    subject = subject_key("user@example.com", KEY)
    assert await _hit(sessions, subject, clock) == 1
    clock.advance(minutes=5)
    assert await _hit(sessions, subject, clock) == 2
    clock.advance(minutes=1)
    with pytest.raises(RateLimited) as exc:
        await _hit(sessions, subject, clock)
    assert exc.value.retry_after_sec == 9 * 60  # окно — от первого удара
    assert exc.value.extra == {"retry_after_sec": 540}
    clock.advance(minutes=9)
    assert await _hit(sessions, subject, clock) == 1  # окно истекло — счёт с нуля


async def test_subjects_and_scopes_are_separate(sessions: async_sessionmaker[AsyncSession]) -> None:
    clock = FakeClock()
    a, b = subject_key("a@example.com", KEY), subject_key("b@example.com", KEY)
    for _ in range(2):
        await _hit(sessions, a, clock)
    assert await _hit(sessions, b, clock) == 1
    async with sessions() as session, session.begin():
        other = RateLimit("other_rule", 1, timedelta(seconds=60))
        assert (await RateLimiter().hit_or_raise(session, other, a, clock())).row.hits == 1


async def test_concurrent_hits_do_not_overshoot(sessions: async_sessionmaker[AsyncSession]) -> None:
    """Три одновременных удара при лимите 2: строка под блокировкой — ровно один получает `429`."""
    clock = FakeClock()
    subject = subject_key("race@example.com", KEY)
    results = await asyncio.gather(
        *(_hit(sessions, subject, clock, pause=0.05) for _ in range(3)), return_exceptions=True
    )
    assert sorted(r for r in results if isinstance(r, int)) == [1, 2]
    assert sum(isinstance(r, RateLimited) for r in results) == 1


async def test_purge_removes_only_expired(sessions: async_sessionmaker[AsyncSession]) -> None:
    clock = FakeClock()
    await _hit(sessions, subject_key("old@example.com", KEY), clock)
    clock.advance(minutes=10)
    await _hit(sessions, subject_key("new@example.com", KEY), clock)
    clock.advance(minutes=6)
    async with sessions() as session, session.begin():
        assert await RateLimiter().purge_expired(session, clock()) == 1


def test_subject_key_hides_value() -> None:
    assert subject_key("user@example.com", KEY) != subject_key("user@example.com", b"x" * 32)
    assert b"user" not in subject_key("user@example.com", KEY)


def test_seconds_until_rounds_up() -> None:
    clock = FakeClock()
    assert seconds_until(clock() + timedelta(milliseconds=100), clock()) == 1
    assert seconds_until(clock() + timedelta(seconds=59, milliseconds=1), clock()) == 60
    assert seconds_until(clock() - timedelta(seconds=5), clock()) == 1
