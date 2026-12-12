"""Удаление просроченных ключей идемпотентности. Расписание (cron / systemd timer) — задача стенда.

`python -m alimentgo.jobs.purge_expired`
"""

import asyncio
from datetime import timedelta

import structlog

from alimentgo.core.config import Settings
from alimentgo.core.db.session import Database
from alimentgo.core.idempotency import IdempotencyStore
from alimentgo.core.logging.pii import PiiRedactor
from alimentgo.core.logging.setup import configure_logging


async def run(settings: Settings) -> int:
    database = Database.from_settings(settings)
    store = IdempotencyStore(ttl=timedelta(hours=settings.idempotency_ttl_hours))
    try:
        async with database.session() as session, session.begin():
            return await store.purge_expired(session)
    finally:
        await database.dispose()


def main() -> None:
    settings = Settings()  # значения — из окружения
    configure_logging(settings.log_level, PiiRedactor.from_schema(settings.spec.facts_schema))
    deleted = asyncio.run(run(settings))
    structlog.get_logger("alimentgo.jobs").info("idempotency_keys_purged", deleted=deleted)


if __name__ == "__main__":
    main()
