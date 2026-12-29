"""Окна и лимиты в БД (domain/auth.md §9, D99): несколько инстансов не дают лишних попыток.

Одна таблица `rate_limits` на все правила: `scope` — правило (`login_failures`, `ip:register`, …), `subject` — HMAC
значения (почта, id аккаунта, IP). HMAC, а не почта: окно работает и для неизвестной почты, а служебная таблица
не хранит лишнюю копию ПДн.

Окно фиксированное, от первого удара: до 2× попыток на стыке окон — осознанно (D99). Строка блокируется
`SELECT … FOR UPDATE` до конца транзакции: два одновременных запроса на одно окно идут по очереди.
"""

import hashlib
import hmac
import math
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import DateTime, Integer, LargeBinary, String, delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from alimentgo.core.db.base import Base
from alimentgo.core.http.errors import ApiError

RATE_LIMITED = "rate_limited"


class RateLimitRow(Base):
    __tablename__ = "rate_limits"

    scope: Mapped[str] = mapped_column(String(64), primary_key=True)
    subject: Mapped[bytes] = mapped_column(LargeBinary, primary_key=True)
    window_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    hits: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class RateLimited(ApiError):
    """`429 rate_limited` с `retry_after_sec` (форма `Error`)."""

    def __init__(self, retry_after_sec: int, message: str = "Too many requests") -> None:
        super().__init__(429, RATE_LIMITED, message, retry_after_sec=retry_after_sec)
        self.retry_after_sec = retry_after_sec


@dataclass(frozen=True, slots=True)
class RateLimit:
    scope: str
    limit: int
    window: timedelta


def subject_key(value: str, key: bytes) -> bytes:
    """Ключ строки окна: HMAC-SHA256 значения — сама почта или IP в таблице не хранится."""
    return hmac.new(key, value.encode("utf-8"), hashlib.sha256).digest()


def seconds_until(moment: datetime, now: datetime) -> int:
    """Секунды до момента, вверх, не меньше 1 — для `retry_after_sec` и `resend_after_sec`."""
    return max(1, math.ceil((moment - now).total_seconds()))


@dataclass(slots=True)
class Bucket:
    rule: RateLimit
    row: RateLimitRow
    now: datetime

    @property
    def exhausted(self) -> bool:
        return self.row.hits >= self.rule.limit

    @property
    def window_ends_at(self) -> datetime:
        return self.row.window_started_at + self.rule.window

    def retry_after_sec(self) -> int:
        return seconds_until(self.window_ends_at, self.now)

    def hit(self) -> None:
        """Засчитать попытку; первая открывает окно."""
        if self.row.hits == 0:
            self.row.window_started_at = self.now
            self.row.expires_at = self.now + self.rule.window
        self.row.hits += 1


class RateLimiter:
    async def lock(self, session: AsyncSession, rule: RateLimit, subject: bytes, now: datetime) -> Bucket:
        """Строка окна под блокировкой до конца транзакции. Окно истекло — счёт с нуля."""
        await session.execute(
            insert(RateLimitRow)
            .values(scope=rule.scope, subject=subject, window_started_at=now, hits=0, expires_at=now + rule.window)
            .on_conflict_do_nothing()
        )
        row = (
            await session.execute(
                select(RateLimitRow)
                .where((RateLimitRow.scope == rule.scope) & (RateLimitRow.subject == subject))
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        ).scalar_one()
        if row.window_started_at + rule.window <= now:
            row.hits = 0
            row.window_started_at = now
            row.expires_at = now + rule.window
        return Bucket(rule, row, now)

    async def hit_or_raise(self, session: AsyncSession, rule: RateLimit, subject: bytes, now: datetime) -> Bucket:
        """Лимит исчерпан — `429 rate_limited`; иначе попытка засчитана."""
        bucket = await self.lock(session, rule, subject, now)
        if bucket.exhausted:
            raise RateLimited(bucket.retry_after_sec())
        bucket.hit()
        return bucket

    async def purge_expired(self, session: AsyncSession, now: datetime) -> int:
        result = await session.execute(delete(RateLimitRow).where(RateLimitRow.expires_at <= now))
        return int(result.rowcount or 0)  # type: ignore[attr-defined]
