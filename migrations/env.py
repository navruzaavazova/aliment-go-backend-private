"""Alembic: синхронный psycopg 3 по тому же `DATABASE_URL`, что у приложения."""

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from alimentgo.auth import models as auth_models  # noqa: F401
from alimentgo.cases import models as cases_models  # noqa: F401
from alimentgo.core.db.base import Base
from alimentgo.core.idempotency import IdempotencyKey  # noqa: F401 — регистрирует таблицы в metadata
from alimentgo.core.rate_limit import RateLimitRow  # noqa: F401

config = context.config
# CLI пишет шаги миграций (`alembic.ini`, логгер alembic). Вызов из кода (тесты) передаёт
# configure_logger=False и не трогает настройку логов приложения.
if config.config_file_name and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name, disable_existing_loggers=False)


def _database_url() -> str:
    url = config.get_main_option("sqlalchemy.url") or os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL не задан")
    return url


url = _database_url()


def run_migrations_offline() -> None:
    context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(url, poolclass=pool.NullPool, hide_parameters=True)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
