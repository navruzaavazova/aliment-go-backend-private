"""Таблицы аккаунта и входа (domain/auth.md §1, data-model.md §1). Миграция — `0002_accounts`.

Всё, что принадлежит аккаунту, удаляется вместе с ним: внешние ключи `ON DELETE CASCADE` (D70, D71). Секретов
в открытом виде нет: пароль — argon2id, код из письма — HMAC, refresh и ссылка сброса — SHA-256.
"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    SmallInteger,
    String,
    Text,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from alimentgo.core.db.base import Base

AccountStatus = Literal["unverified", "verified", "deleted"]
UNVERIFIED: AccountStatus = "unverified"
VERIFIED: AccountStatus = "verified"
DELETED: AccountStatus = "deleted"


class Account(Base):
    """Почта уникальна среди живых аккаунтов: удалённый не мешает новой регистрации на ту же почту."""

    __tablename__ = "accounts"
    __table_args__ = (
        CheckConstraint("status IN ('unverified', 'verified', 'deleted')", name="status"),
        Index(
            "uq_accounts_email_alive",
            "email",
            unique=True,
            postgresql_where=text("status <> 'deleted'"),
        ),
        Index("ix_accounts_status_created_at", "status", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    email: Mapped[str] = mapped_column(Text)  # после trim и нижнего регистра
    password_hash: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EmailCode(Base):
    """Один действующий код на аккаунт: новый перезаписывает прежний. Счётчик и блокировка — «5 подряд» через коды."""

    __tablename__ = "email_codes"

    account_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    code_hash: Mapped[bytes] = mapped_column(LargeBinary)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    failed_attempts: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PasswordReset(Base):
    """Одна действующая ссылка на аккаунт: новая гасит прежнюю, успешная смена пароля — эту."""

    __tablename__ = "password_resets"

    account_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    token_hash: Mapped[bytes] = mapped_column(LargeBinary, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AuthSession(Base):
    """Refresh-токен: строка на токен, `chain_id` — цепочка одного входа. `used_at` — погашен ротацией."""

    __tablename__ = "sessions"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    account_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("accounts.id", ondelete="CASCADE"), index=True)
    chain_id: Mapped[UUID] = mapped_column(Uuid, index=True)
    token_hash: Mapped[bytes] = mapped_column(LargeBinary, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
