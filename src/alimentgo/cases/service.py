"""Шесть операций дела B3 — поведение по domain/cases.md §2–4 и решениям D44, D45, D51, D63, D70, D84, D90, D91, D101.

Каждая операция — одна транзакция; изменение дела — под `SELECT … FOR UPDATE`: мерж `facts`, `id` подачам и отметка
`stale` (B6) не расходятся с параллельным ходом (domain/cases.md §10). `updated_at` меняют `custom_title`, смена
`status` и `patchCaseFacts` с изменением; тот же `status` и патч без изменений — нет.

В лог — только id: `facts`, `custom_title` и имя должника — ПДн (domain/cases.md §6, nfr.md §2).
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

import structlog
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from alimentgo.cases import repo
from alimentgo.cases.digest import Json, case_full, case_summary
from alimentgo.cases.errors import CaseArchived
from alimentgo.cases.facts import FactsSchema, is_storable_text
from alimentgo.cases.models import ACTIVE, ARCHIVED, DRAFT, Case
from alimentgo.cases.naming import NEW_CASE_TITLE
from alimentgo.contract import models
from alimentgo.core.http.errors import validation_error
from alimentgo.core.idempotency import Fresh, IdempotencyKey, IdempotencyStore

CREATE_CASE = "createCase"
CREATED = 201
FACTS_PREFIX = "facts."

_log = structlog.get_logger("alimentgo.cases")

_MISSING = object()


@dataclass(frozen=True, slots=True)
class CaseService:
    facts_schema: FactsSchema
    idempotency: IdempotencyStore

    # --- listCases / getCase ---------------------------------------------------------------------------------------

    async def list(self, session: AsyncSession, account_id: UUID) -> Json:
        async with session.begin():
            cases = await repo.list_cases(session, account_id)
            return {"items": [case_summary(case) for case in cases]}

    async def get(self, session: AsyncSession, account_id: UUID, case_id: UUID | None) -> Json:
        async with session.begin():
            return case_full(await repo.owned_case(session, account_id, case_id))

    # --- createCase ------------------------------------------------------------------------------------------------

    async def create(
        self, session: AsyncSession, *, account_id: UUID, facts: Any = _MISSING, key: UUID | None, now: datetime
    ) -> Json:
        """`facts` — значение ключа `facts` тела; нет ключа — `_MISSING`, дело с пустыми `facts`.

        Повтор с тем же ключом отдаёт дело первого запроса: тело повтора не проверяется, не сравнивается и не
        применяется (D45, D91 п. 1). Ключ удалённого дела удалён вместе с ним (`delete`) — повтор создаёт новое.
        """
        async with session.begin():
            if key is not None:
                outcome = await self.idempotency.begin(session, account_id=account_id, operation=CREATE_CASE, key=key)
                if not isinstance(outcome, Fresh):  # без отпечатка `Mismatch` не бывает — только `Replay`
                    return case_full(await repo.owned_case(session, account_id, outcome.resource_id))
            sent = facts is not _MISSING
            prepared = self.facts_schema.prepare(self.facts_schema.empty(), facts if sent else {}, prefix=FACTS_PREFIX)
            case = Case(
                id=uuid4(),
                account_id=account_id,
                facts=prepared,
                title=NEW_CASE_TITLE,
                custom_title=None,
                status=DRAFT,
                archived_at=None,
                created_at=now,
                updated_at=now,
                facts_updated_at=now if sent else None,
                deleted_at=None,
            )
            session.add(case)
            await session.flush()
            if key is not None:
                await self.idempotency.complete(
                    session, account_id=account_id, operation=CREATE_CASE, key=key, resource_id=case.id, status=CREATED
                )
            response = case_full(case)
        _log.info("case_created", account_id=str(account_id), case_id=str(case.id))
        return response

    # --- updateCase ------------------------------------------------------------------------------------------------

    async def update(
        self, session: AsyncSession, *, account_id: UUID, case_id: UUID | None, patch: models.CasePatch, now: datetime
    ) -> Json:
        """Правила проверяются по состоянию дела до запроса: у завершённого `custom_title` — `409`, даже если тот же
        патч возвращает его в работу. Ошибка любого поля откатывает весь патч."""
        fields = patch.model_fields_set
        if not fields:
            raise validation_error([], "Patch must not be empty")  # `CasePatch.minProperties: 1`
        if "status" in fields and patch.status is None:
            raise validation_error(["status"])  # модель кодогена пропускает `null`, схема — нет
        async with session.begin():
            case = await repo.owned_case(session, account_id, case_id, for_update=True)
            was = case.status
            changed = False
            if "custom_title" in fields:
                if was == ARCHIVED:
                    raise CaseArchived()
                title = patch.custom_title.strip() if patch.custom_title is not None else None
                if title == "":
                    raise validation_error(["custom_title"], "Title must not be blank")
                if title is not None and not is_storable_text(title):  # NUL и одиночный суррогат PostgreSQL не примет
                    raise validation_error(["custom_title"])
                if title != case.custom_title:
                    case.custom_title = title
                    changed = True
            if patch.status is not None and patch.status != was:
                changed = self._change_status(case, patch.status, now) or changed
            if changed:
                case.updated_at = now
            return case_full(case)

    @staticmethod
    def _change_status(case: Case, status: str, now: datetime) -> bool:
        if case.status == DRAFT:
            # Черновик становится `active` только итогом хода (D90 п. 9): ни завершить, ни «вернуть» его нельзя.
            raise validation_error(["status"], "Draft case cannot change status")
        if status == ARCHIVED:
            # B5: идёт ход — `409 turn_in_progress` (domain/cases.md §4), проверка — здесь.
            case.status = ARCHIVED
            case.archived_at = now
        else:
            case.status = ACTIVE
            case.archived_at = None
        return True

    # --- patchCaseFacts --------------------------------------------------------------------------------------------

    async def patch_facts(
        self, session: AsyncSession, *, account_id: UUID, case_id: UUID | None, patch: Any, now: datetime
    ) -> Json:
        async with session.begin():
            case = await repo.owned_case(session, account_id, case_id, for_update=True)
            if case.status == ARCHIVED:
                raise CaseArchived()
            merged = self.facts_schema.prepare(case.facts, patch)
            if merged != case.facts:
                case.facts = merged
                case.facts_updated_at = now
                case.updated_at = now
                # B6: есть план и правка не дозаполнение с S9 — план `stale` в этой же транзакции (D90 п. 20).
            return case_full(case)

    # --- deleteCase ------------------------------------------------------------------------------------------------

    async def delete(self, session: AsyncSession, *, account_id: UUID, case_id: UUID | None, now: datetime) -> None:
        """Идемпотентно: нет, удалено или чужое — тоже `204`. Скрыто сразу, уничтожается джобой очистки через
        `DELETED_CASE_RETENTION_DAYS` (D101). Ключи `createCase` дела удаляются сразу.

        B5 — отмена идущего хода, B4–B7 — напоминания и файлы: здесь же (domain/cases.md §4).
        """
        if case_id is None:
            return
        async with session.begin():
            case = await repo.find_case(session, account_id, case_id, for_update=True)
            if case is None:
                return
            case.deleted_at = now
            await session.execute(
                delete(IdempotencyKey).where(
                    (IdempotencyKey.account_id == account_id) & (IdempotencyKey.resource_id == case.id)
                )
            )
        _log.info("case_deleted", account_id=str(account_id), case_id=str(case_id))
