"""`Idempotency-Key`: область — аккаунт и операция, срок — 24 ч (D91 п. 1, data-model.md §1, §3).

Ключ записывается в транзакции создаваемого ресурса: `begin` → создание ресурса → `complete` → коммит. Повтор с тем же
ключом ждёт коммита первой транзакции (уникальность первичного ключа) и получает её ресурс. Просроченный ключ
считается отсутствующим.

Что делать с `Mismatch` (другое тело), решает операция: у `createTurn` — `422 idempotency_key_reused` после задачи
стыковки B9 (до неё — как `Replay`), у `createCase` тело не сравнивается.

Ключи удаляются вместе с аккаунтом: внешний ключ `ON DELETE CASCADE` и `delete_account` (B2), с делом — при его скрытии
(`deleteCase`, B3): повтор `createCase` с ключом удалённого дела создаёт новое дело (D101).
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy import DateTime, ForeignKey, LargeBinary, SmallInteger, String, Uuid, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from alimentgo.core.config import Settings
from alimentgo.core.db.base import Base


class IdempotencyKey(Base):
    __tablename__ = "idempotency_keys"

    account_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    operation: Mapped[str] = mapped_column(String(64), primary_key=True)
    key: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    fingerprint: Mapped[bytes | None] = mapped_column(LargeBinary)
    resource_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)  # удаление дела уносит его ключи (B3)
    response_status: Mapped[int | None] = mapped_column(SmallInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


@dataclass(frozen=True, slots=True)
class Fresh:
    """Ключ новый: создавайте ресурс и зовите `complete` в той же транзакции."""


@dataclass(frozen=True, slots=True)
class Replay:
    resource_id: UUID
    status: int


@dataclass(frozen=True, slots=True)
class Mismatch:
    """Тот же ключ, другой отпечаток тела."""

    resource_id: UUID
    status: int


Outcome = Fresh | Replay | Mismatch


class IncompleteIdempotencyKeyError(RuntimeError):
    """Ключ записан без ресурса — `begin` и `complete` разошлись по транзакциям."""


def _utcnow() -> datetime:
    return datetime.now(UTC)


class IdempotencyStore:
    def __init__(self, ttl: timedelta, now: Callable[[], datetime] = _utcnow) -> None:
        self.ttl = ttl
        self.now = now

    @classmethod
    def from_settings(cls, settings: Settings, now: Callable[[], datetime] = _utcnow) -> IdempotencyStore:
        return cls(ttl=timedelta(hours=settings.idempotency_ttl_hours), now=now)

    async def begin(
        self,
        session: AsyncSession,
        *,
        account_id: UUID,
        operation: str,
        key: UUID,
        fingerprint: bytes | None = None,
    ) -> Outcome:
        now = self.now()
        pk = (
            (IdempotencyKey.account_id == account_id)
            & (IdempotencyKey.operation == operation)
            & (IdempotencyKey.key == key)
        )
        await session.execute(delete(IdempotencyKey).where(pk & (IdempotencyKey.expires_at <= now)))
        inserted = await session.execute(
            insert(IdempotencyKey)
            .values(
                account_id=account_id,
                operation=operation,
                key=key,
                fingerprint=fingerprint,
                expires_at=now + self.ttl,
            )
            .on_conflict_do_nothing()
            .returning(IdempotencyKey.key)
        )
        if inserted.scalar_one_or_none() is not None:
            return Fresh()
        row = (await session.execute(select(IdempotencyKey).where(pk).with_for_update())).scalar_one()
        if row.resource_id is None or row.response_status is None:
            raise IncompleteIdempotencyKeyError(operation)
        if fingerprint is not None and row.fingerprint != fingerprint:
            return Mismatch(row.resource_id, row.response_status)
        return Replay(row.resource_id, row.response_status)

    async def complete(
        self,
        session: AsyncSession,
        *,
        account_id: UUID,
        operation: str,
        key: UUID,
        resource_id: UUID,
        status: int,
    ) -> None:
        await session.execute(
            update(IdempotencyKey)
            .where(
                (IdempotencyKey.account_id == account_id)
                & (IdempotencyKey.operation == operation)
                & (IdempotencyKey.key == key)
            )
            .values(resource_id=resource_id, response_status=status)
        )

    async def purge_expired(self, session: AsyncSession) -> int:
        result = await session.execute(delete(IdempotencyKey).where(IdempotencyKey.expires_at <= self.now()))
        return int(result.rowcount or 0)  # type: ignore[attr-defined]


def _request_store(request: Request) -> IdempotencyStore:
    store: IdempotencyStore = request.app.state.idempotency
    return store


# Хранилище собирает `create_app` из настроек (`IDEMPOTENCY_TTL_HOURS`): роутеры B3 и B5 берут его отсюда.
Idempotency = Annotated[IdempotencyStore, Depends(_request_store)]
