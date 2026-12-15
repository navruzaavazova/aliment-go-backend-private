"""Настройки окружения: умолчания не открывают лишнего (nfr.md §3–4)."""

import json

import pytest
from pydantic import ValidationError

from alimentgo.core.config import Settings
from alimentgo.main import create_app
from tests.conftest import KID_CURRENT, make_settings


@pytest.fixture(autouse=True)
def _clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("ENV", "DATABASE_URL", "LOG_HASH_KEY", "JWT_SIGNING_KID", "IDEMPOTENCY_TTL_HOURS"):
        monkeypatch.delenv(name, raising=False)


def test_env_is_required(jwt_keys: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MIN_CONTRACT_VERSION", "0.2")
    monkeypatch.setenv("JWT_KEYS", json.dumps(jwt_keys))
    with pytest.raises(ValidationError, match="ENV"):
        Settings()
    monkeypatch.setenv("ENV", "")  # пустая — то же, что нет
    with pytest.raises(ValidationError, match="ENV"):
        Settings()


@pytest.mark.parametrize("env", ["dev", "prod"])
@pytest.mark.parametrize("missing", ["DATABASE_URL", "LOG_HASH_KEY"])
def test_stand_requires_database_and_hash_key(jwt_keys: dict[str, str], env: str, missing: str) -> None:
    with pytest.raises(ValidationError, match=missing):
        make_settings(jwt_keys, ENV=env, **{missing: None})


def test_stand_settings_are_valid(jwt_keys: dict[str, str]) -> None:
    assert make_settings(jwt_keys, ENV="prod").env == "prod"


def test_signing_kid_must_be_in_key_ring(jwt_keys: dict[str, str]) -> None:
    with pytest.raises(ValidationError, match="JWT_SIGNING_KID"):
        make_settings(jwt_keys, JWT_SIGNING_KID="no-such-kid")
    assert make_settings(jwt_keys, JWT_SIGNING_KID=None).jwt_signing_kid is None
    assert make_settings(jwt_keys).jwt_signing_kid == KID_CURRENT


def test_idempotency_ttl_comes_from_settings(jwt_keys: dict[str, str]) -> None:
    app = create_app(make_settings(jwt_keys, IDEMPOTENCY_TTL_HOURS=1))
    assert app.state.idempotency.ttl.total_seconds() == 3600
