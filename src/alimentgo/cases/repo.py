"""Доступ к делам: «владелец и не удалено» — в одном месте (domain/cases.md §10), счётчики аккаунта, скрытие."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Integer, case, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from alimentgo.cases.errors import CaseNotFound
from alimentgo.cases.models import ARCHIVED, Case


def parse_case_id(raw: str) -> UUID | None:
    """`case_id` пути: не UUID — `None`, дела с таким id нет (`404`, у `deleteCase` — `204`; `422` в договоре нет)."""
    try:
        return UUID(raw)
    except ValueError:
        return None


async def find_case(session: AsyncSession, account_id: UUID, case_id: UUID, *, for_update: bool = False) -> Case | None:
    query = select(Case).where((Case.id == case_id) & (Case.account_id == account_id) & Case.deleted_at.is_(None))
    if for_update:
        query = query.with_for_update()
    row: Case | None = await session.scalar(query)
    return row


async def owned_case(
    session: AsyncSession, account_id: UUID, case_id: UUID | None, *, for_update: bool = False
) -> Case:
    """Живое дело аккаунта; нет, удалено или чужое — `404 case_not_found`."""
    row = None if case_id is None else await find_case(session, account_id, case_id, for_update=for_update)
    if row is None:
        raise CaseNotFound()
    return row


async def list_cases(session: AsyncSession, account_id: UUID) -> list[Case]:
    """Живые дела аккаунта, новые сверху по `updated_at`; при равном — по `id`, чтобы порядок был стабилен."""
    result = await session.scalars(
        select(Case)
        .where((Case.account_id == account_id) & Case.deleted_at.is_(None))
        .order_by(Case.updated_at.desc(), Case.id.desc())
    )
    return list(result)


async def hide_account_cases(session: AsyncSession, account_id: UUID, now: datetime) -> None:
    """Удаление аккаунта скрывает его дела сразу; уничтожает их уничтожение аккаунта (`ON DELETE CASCADE`)."""
    await session.execute(
        update(Case).where((Case.account_id == account_id) & Case.deleted_at.is_(None)).values(deleted_at=now)
    )


def _submissions_count() -> object:
    submissions = Case.facts["submissions"]
    return case((func.jsonb_typeof(submissions) == "array", func.jsonb_array_length(submissions)), else_=0)


async def account_case_counts(session: AsyncSession, account_id: UUID) -> dict[str, int]:
    """`Account.counts` по делам (domain/auth.md §4): удалённые не считаются.

    `cases_active` — все, кроме `archived` (черновики входят); `cases_total` — все; `submissions` — сумма
    `CaseDigest.submissions`. `documents` — сумма `CaseDigest.documents`: до B7 документов нет — `0`.
    """
    row = (
        await session.execute(
            select(
                func.count().filter(Case.status != ARCHIVED),
                func.count(),
                func.coalesce(func.sum(_submissions_count()), 0).cast(Integer),
            ).where((Case.account_id == account_id) & Case.deleted_at.is_(None))
        )
    ).one()
    active, total, submissions = row
    return {"cases_active": int(active), "cases_total": int(total), "documents": 0, "submissions": int(submissions)}
