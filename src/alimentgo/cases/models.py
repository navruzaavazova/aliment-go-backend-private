"""Таблица дел (domain/cases.md §1, data-model.md §1). Миграция — `0003_cases`.

Дело принадлежит аккаунту: внешний ключ `ON DELETE CASCADE` — уничтожение аккаунта уносит его дела (D70, D71).
Удалённое дело скрыто (`deleted_at`) и уничтожается джобой очистки через `DELETED_CASE_RETENTION_DAYS` (D101).

`facts` — JSONB как прислал клиент после мержа: `null` хранится, ключа нет — поле не трогали (D44, D91 п. 4).
`debtor_short_name` не хранится: он ПДн и считается из `facts` на чтение (`cases/naming.py`).
"""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, Uuid, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from alimentgo.core.db.base import Base

CaseStatus = Literal["draft", "active", "archived"]
DRAFT: CaseStatus = "draft"
ACTIVE: CaseStatus = "active"
ARCHIVED: CaseStatus = "archived"


class Case(Base):
    __tablename__ = "cases"
    __table_args__ = (
        CheckConstraint("status IN ('draft', 'active', 'archived')", name="status"),
        # `listCases` и `Account.counts` — живые дела аккаунта, новые сверху.
        Index(
            "ix_cases_account_id_updated_at",
            "account_id",
            text("updated_at DESC"),
            postgresql_where=text("deleted_at IS NULL"),
        ),
        # Джоба очистки — только удалённые.
        Index("ix_cases_deleted_at", "deleted_at", postgresql_where=text("deleted_at IS NOT NULL")),
        # `ON DELETE CASCADE` при уничтожении аккаунта: частичный индекс выше к `WHERE account_id = …` не подходит.
        Index("ix_cases_account_id", "account_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    account_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("accounts.id", ondelete="CASCADE"))
    facts: Mapped[dict[str, Any]] = mapped_column(JSONB)
    title: Mapped[str] = mapped_column(Text)  # «Новое дело» до первого плана, дальше — `gist` хода (B6)
    custom_title: Mapped[str | None] = mapped_column(Text)  # x-pii: true
    status: Mapped[str] = mapped_column(String(16))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    facts_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
