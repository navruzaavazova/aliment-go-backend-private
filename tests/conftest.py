"""Общие фикстуры: настройки окружения `test`, приложение с служебными роутами, клиент, тестовая БД.

Тестам с БД нужен PostgreSQL (`make db` локально, сервис-контейнер в CI). Нет БД — тесты падают, а не пропускаются.
"""

import base64
import json
import os
import secrets
from collections.abc import AsyncIterator
from datetime import UTC, datetime

import httpx
import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from sqlalchemy import create_engine, text

from alimentgo.auth.tokens import KeyRing
from alimentgo.core.config import Settings
from alimentgo.main import create_app
from tests.support import probe
from tests.support.clock import FakeClock
from tests.support.keys import KID_CURRENT, KID_PREVIOUS
from tests.support.mail import FakeMailSender
from tests.support.paths import REPO, SPEC_DIR

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://alimentgo:alimentgo@localhost:5432/alimentgo_test"
)
MIN_CONTRACT_VERSION = "0.2"


def _secret() -> str:
    return base64.b64encode(secrets.token_bytes(32)).decode()


@pytest.fixture(scope="session")
def jwt_keys() -> dict[str, str]:
    return {KID_PREVIOUS: _secret(), KID_CURRENT: _secret()}


@pytest.fixture(scope="session")
def key_ring(jwt_keys: dict[str, str]) -> KeyRing:
    return KeyRing.from_json(json.dumps(jwt_keys))


def make_settings(jwt_keys: dict[str, str], **overrides: object) -> Settings:
    values: dict[str, object] = {
        "ENV": "test",
        "SPEC_DIR": SPEC_DIR,
        "DATABASE_URL": TEST_DATABASE_URL,
        "MIN_CONTRACT_VERSION": MIN_CONTRACT_VERSION,
        "JWT_KEYS": json.dumps(jwt_keys),
        "JWT_SIGNING_KID": KID_CURRENT,
        "LOG_HASH_KEY": "test-log-hash-key",
        "AUTH_HMAC_KEY": "test-auth-hmac-key-synthetic-32-chars",
        **overrides,
    }
    return Settings(**values)  # type: ignore[arg-type]


@pytest.fixture(scope="session")
def settings(jwt_keys: dict[str, str]) -> Settings:
    return make_settings(jwt_keys)


@pytest.fixture
def clock() -> FakeClock:
    """Старт — реальное «сейчас»: access-JWT проверяется по настоящему времени (PyJWT), а выдаётся по часам."""
    return FakeClock(datetime.now(UTC))


@pytest.fixture
def mail() -> FakeMailSender:
    return FakeMailSender()


@pytest.fixture
def app(settings: Settings, clock: FakeClock, mail: FakeMailSender) -> FastAPI:
    return create_app(settings, extra_routers=[probe.router], clock=clock, mail_sender=mail)


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    await app.state.database.dispose()


@pytest.fixture(scope="session")
def migrated_database() -> str:
    """Схема БД по миграциям — один раз на прогон; таблицы чистятся перед каждым тестом с БД."""
    config = Config(str(REPO / "alembic.ini"), attributes={"configure_logger": False})
    config.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)
    command.upgrade(config, "head")
    return TEST_DATABASE_URL


@pytest.fixture
def clean_database(migrated_database: str) -> str:
    engine = create_engine(migrated_database)
    try:
        with engine.begin() as connection:
            tables = "accounts, cases, email_codes, password_resets, sessions, rate_limits, idempotency_keys"
            connection.execute(text(f"TRUNCATE {tables} CASCADE"))
    finally:
        engine.dispose()
    return migrated_database
