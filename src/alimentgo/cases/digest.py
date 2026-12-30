"""Ответы дела: `CaseSummary` и `Case` (domain/cases.md §5) — модели кодогена, кроме `facts` (вариант A, AG-0062).

Всё, кроме `facts`, собирают модели кодогена и сериализуют `model_dump(mode="json")`. `facts` вставляются как
хранятся: сгенерированная модель `Facts` схлопнула бы «ключа нет» с `null` и сломала три состояния D44. Форму
ответа держит тест соответствия схеме `openapi.yaml`.

Поля следующих эпиков отдаются пустыми, как разрешает контракт (roadmap.md §2), — у каждого написано, кто их наполняет.
"""

from datetime import UTC, datetime
from typing import Any

from alimentgo.cases.models import Case
from alimentgo.cases.naming import debtor_short_name
from alimentgo.contract import models

Json = dict[str, Any]


def _utc(moment: datetime | None) -> datetime | None:
    return moment.astimezone(UTC) if moment is not None else None


def _submissions(facts: Json) -> int:
    submissions = facts.get("submissions")
    return len(submissions) if isinstance(submissions, list) else 0


def _debtor_full_name(facts: Json) -> Any:
    debtor = facts.get("debtor")
    return debtor.get("full_name") if isinstance(debtor, dict) else None


def case_digest(case: Case) -> models.CaseDigest:
    return models.CaseDigest.model_validate(
        {
            "debtor_short_name": debtor_short_name(_debtor_full_name(case.facts)),
            "submissions": _submissions(case.facts),
            "plan_version": None,  # B6: версия текущего плана
            "documents": 0,  # B6, B7: показанные документы плана (D83, D89)
            # B4: `appeals`, `awaiting_reply` — по трекам подач; B6: `missing_data`, `ready_to_submit` — по плану.
            "counts": {"appeals": 0, "missing_data": 0, "ready_to_submit": 0, "awaiting_reply": 0},
            "nearest_reply": None,  # B4: ближайший срок ответа по подачам
            "facts_updated_at": _utc(case.facts_updated_at),
        }
    )


def case_summary(case: Case) -> Json:
    summary = models.CaseSummary(
        id=case.id,
        title=case.title,
        custom_title=case.custom_title,
        status=case.status,  # CHECK в БД: draft | active | archived
        archived_at=_utc(case.archived_at),
        plan_status="none",  # B6: `actual` / `stale` по текущему плану
        active_turn_id=None,  # B5: ход в `processing`
        next_action=None,  # B4–B6: старший повод (domain/cases.md §5)
        digest=case_digest(case),
        created_at=_utc(case.created_at),
        updated_at=_utc(case.updated_at),
    )
    return summary.model_dump(mode="json")


def case_full(case: Case) -> Json:
    """`Case` = `CaseSummary` + `facts` как хранятся + поля B4, B5."""
    return {
        **case_summary(case),
        "facts": case.facts,
        "last_turn": None,  # B5: последний законченный ход
        "submission_tracks": [],  # B4: сроки по подачам на дату запроса
    }
