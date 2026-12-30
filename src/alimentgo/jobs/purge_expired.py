"""Очистка по срокам: ключи идемпотентности, коды, ссылки, сессии, окна лимитов; уничтожение дел и аккаунтов.

Расписание (cron / systemd timer) — задача стенда. Каждое правило — своя транзакция: сбой одного не откатывает
остальные. В лог — только числа.

- неподтверждённый аккаунт — через 7 дней от `created_at` (D90 п. 3, ⏳ Q125); повторная `register` его сдвигает;
- удалённый — через `DELETED_ACCOUNT_RETENTION_DAYS` от `deleted_at` (⏳ Q26). Физически, со всем связанным: внешние
  ключи `ON DELETE CASCADE`, его дела — тоже;
- удалённое дело — через `DELETED_CASE_RETENTION_DAYS` от `deleted_at` (D101, ⏳ Q26). Его сущности следующих эпиков
  (ходы, планы, документы, события) уходят с ним по `ON DELETE CASCADE`, файлы — правилом B7.

`python -m alimentgo.jobs.purge_expired`
"""

import asyncio
from datetime import datetime, timedelta

import structlog
from sqlalchemy import Delete, delete

from alimentgo.auth import policy
from alimentgo.auth.models import DELETED, UNVERIFIED, Account, AuthSession, EmailCode, PasswordReset
from alimentgo.cases.models import Case
from alimentgo.core.clock import Clock, utcnow
from alimentgo.core.config import Settings
from alimentgo.core.db.session import Database
from alimentgo.core.idempotency import IdempotencyStore
from alimentgo.core.logging.pii import PiiRedactor
from alimentgo.core.logging.setup import configure_logging
from alimentgo.core.rate_limit import RateLimitRow


def _rules(settings: Settings, now: datetime) -> dict[str, Delete]:
    retention = timedelta(days=settings.deleted_account_retention_days)
    case_retention = timedelta(days=settings.deleted_case_retention_days)
    return {
        # Код с действующей блокировкой остаётся: блокировка живёт на его строке.
        "email_codes": delete(EmailCode).where(
            (EmailCode.expires_at <= now) & (EmailCode.locked_until.is_(None) | (EmailCode.locked_until <= now))
        ),
        "password_resets": delete(PasswordReset).where(PasswordReset.expires_at <= now),
        "sessions": delete(AuthSession).where(AuthSession.expires_at <= now),
        "rate_limits": delete(RateLimitRow).where(RateLimitRow.expires_at <= now),
        "unverified_accounts": delete(Account).where(
            (Account.status == UNVERIFIED) & (Account.created_at <= now - policy.UNVERIFIED_TTL)
        ),
        "deleted_cases": delete(Case).where(Case.deleted_at <= now - case_retention),
        "deleted_accounts": delete(Account).where(
            (Account.status == DELETED) & (Account.deleted_at <= now - retention)
        ),
    }


async def run(settings: Settings, clock: Clock = utcnow) -> dict[str, int]:
    database = Database.from_settings(settings)
    now = clock()
    store = IdempotencyStore.from_settings(settings, now=lambda: now)
    counts: dict[str, int] = {}
    try:
        async with database.session() as session, session.begin():
            counts["idempotency_keys"] = await store.purge_expired(session)
        for name, statement in _rules(settings, now).items():
            async with database.session() as session, session.begin():
                result = await session.execute(statement)
                counts[name] = int(result.rowcount or 0)  # type: ignore[attr-defined]
    finally:
        await database.dispose()
    return counts


def main() -> None:
    settings = Settings()  # значения — из окружения
    configure_logging(settings.log_level, PiiRedactor.from_schema(settings.spec.facts_schema))
    counts = asyncio.run(run(settings))
    structlog.get_logger("alimentgo.jobs").info("purged", **counts)


if __name__ == "__main__":
    main()
