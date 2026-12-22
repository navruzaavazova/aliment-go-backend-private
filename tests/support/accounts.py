"""Аккаунты для тестов: строка в `accounts` и заголовки с access-токеном. Почты — синтетика `@example.com`."""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine, insert

from alimentgo.auth.models import Account
from alimentgo.auth.passwords import PasswordHasher
from alimentgo.auth.tokens import KeyRing, sign_access_token
from tests.support.keys import KID_CURRENT

# Хэш — те же параметры, что у сервера: проверка пароля в тестах идёт настоящим путём.
_HASHER = PasswordHasher()
DEFAULT_PASSWORD = "Synthetic-pass-1"


@dataclass(frozen=True, slots=True)
class TestAccount:
    __test__ = False  # не класс тестов pytest

    id: uuid.UUID
    email: str
    password: str
    headers: dict[str, str] = field(default_factory=dict)


def create_account(
    database_url: str,
    *,
    account_id: uuid.UUID | None = None,
    email: str | None = None,
    password: str = DEFAULT_PASSWORD,
    status: str = "verified",
    created_at: datetime | None = None,
) -> uuid.UUID:
    account_id = account_id or uuid.uuid4()
    created = created_at or datetime.now(UTC)
    engine = create_engine(database_url)
    try:
        with engine.begin() as connection:
            connection.execute(
                insert(Account).values(
                    id=account_id,
                    email=email or f"user-{account_id.hex}@example.com",
                    password_hash=_HASHER.hash_sync(password),
                    status=status,
                    created_at=created,
                    verified_at=created if status == "verified" else None,
                    deleted_at=created if status == "deleted" else None,
                )
            )
    finally:
        engine.dispose()
    return account_id


def bearer_for(account_id: uuid.UUID, key_ring: KeyRing, *, now: datetime | None = None) -> dict[str, str]:
    token = sign_access_token(account_id, key_ring, kid=KID_CURRENT, ttl=timedelta(minutes=30), now=now)
    return {"Authorization": f"Bearer {token}"}
