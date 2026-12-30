"""Настройки окружения: умолчания не открывают лишнего (nfr.md §3–4)."""

import json

import pytest
from pydantic import ValidationError

from alimentgo.core.config import AUTH_HMAC_KEY_MIN_LENGTH, Settings
from alimentgo.main import create_app
from tests.conftest import make_settings
from tests.support.keys import KID_CURRENT


@pytest.fixture(autouse=True)
def _clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "ENV", "DATABASE_URL", "LOG_HASH_KEY", "JWT_SIGNING_KID", "IDEMPOTENCY_TTL_HOURS", "AUTH_HMAC_KEY",
        "PUBLIC_BASE_URL", "MAIL_FROM", "SMTP_HOST", "SMTP_PORT", "SMTP_USERNAME", "SMTP_PASSWORD", "SMTP_SECURITY",
        "SMTP_TIMEOUT_SEC", "FORWARDED_ALLOW_IPS", "DELETED_ACCOUNT_RETENTION_DAYS", "DELETED_CASE_RETENTION_DAYS",
    ):  # fmt: skip
        monkeypatch.delenv(name, raising=False)


def test_env_is_required(jwt_keys: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MIN_CONTRACT_VERSION", "0.2")
    monkeypatch.setenv("JWT_KEYS", json.dumps(jwt_keys))
    monkeypatch.setenv("JWT_SIGNING_KID", KID_CURRENT)
    monkeypatch.setenv("AUTH_HMAC_KEY", "k" * 32)
    with pytest.raises(ValidationError, match="ENV"):
        Settings()
    monkeypatch.setenv("ENV", "")  # пустая — то же, что нет
    with pytest.raises(ValidationError, match="ENV"):
        Settings()


STAND = {
    "PUBLIC_BASE_URL": "https://api.aliment-go.example",
    "MAIL_FROM": "no-reply@aliment-go.example",
    "SMTP_HOST": "postbox.cloud.yandex.net",
    "SMTP_USERNAME": "key-id",
    "SMTP_PASSWORD": "key-secret",
    "FORWARDED_ALLOW_IPS": "172.17.0.1, 10.0.0.0/8",
    "DELETED_ACCOUNT_RETENTION_DAYS": 30,
    "DELETED_CASE_RETENTION_DAYS": 30,
}
RETENTION = ("DELETED_ACCOUNT_RETENTION_DAYS", "DELETED_CASE_RETENTION_DAYS")


@pytest.mark.parametrize("env", ["dev", "prod"])
@pytest.mark.parametrize(
    "missing", ["DATABASE_URL", "LOG_HASH_KEY", *(name for name in STAND if name not in RETENTION)]
)
def test_stand_requires_settings(jwt_keys: dict[str, str], env: str, missing: str) -> None:
    with pytest.raises(ValidationError, match=missing):
        make_settings(jwt_keys, ENV=env, **{**STAND, missing: None})


def test_stand_settings_are_valid(jwt_keys: dict[str, str]) -> None:
    settings = make_settings(jwt_keys, ENV="prod", **STAND)
    assert settings.env == "prod"
    assert settings.forwarded_allow_ips_list == ["172.17.0.1", "10.0.0.0/8"]


@pytest.mark.parametrize(("name", "field"), [(n, n.lower()) for n in RETENTION])
def test_retention_days_explicit_in_prod_only(jwt_keys: dict[str, str], name: str, field: str) -> None:
    """Срок уничтожения удалённого аккаунта и дела — до ⏳ Q26 (D99, D101): вне prod умолчание 30, в prod — явно."""
    without = {k: v for k, v in STAND.items() if k != name}
    with pytest.raises(ValidationError, match=name):
        make_settings(jwt_keys, ENV="prod", **without)
    assert getattr(make_settings(jwt_keys, ENV="dev", **without), field) == 30
    assert getattr(make_settings(jwt_keys), field) == 30
    assert getattr(make_settings(jwt_keys, **{name: 45}), field) == 45
    with pytest.raises(ValidationError):
        make_settings(jwt_keys, **{name: 0})


@pytest.mark.parametrize(
    ("overrides", "match"),
    [
        ({"PUBLIC_BASE_URL": "http://api.aliment-go.example"}, "https"),
        ({"SMTP_SECURITY": "none"}, "SMTP_SECURITY"),
        ({"FORWARDED_ALLOW_IPS": "proxy.local"}, "FORWARDED_ALLOW_IPS"),
        ({"PUBLIC_BASE_URL": "https://api.aliment-go.example/"}, "PUBLIC_BASE_URL"),
        ({"MAIL_FROM": "AlimentGo <no-reply@aliment-go.example>"}, "MAIL_FROM"),
    ],
)
def test_stand_rejects_unsafe_values(jwt_keys: dict[str, str], overrides: dict[str, str], match: str) -> None:
    with pytest.raises(ValidationError, match=match):
        make_settings(jwt_keys, ENV="dev", **{**STAND, **overrides})


def test_local_requires_mail(jwt_keys: dict[str, str]) -> None:
    """Вне `test` без отправителя и SMTP сервер не стартует: письмо с кодом — единственный путь входа."""
    with pytest.raises(ValidationError, match="MAIL_FROM, SMTP_HOST"):
        make_settings(jwt_keys, ENV="local")
    local = make_settings(jwt_keys, ENV="local", MAIL_FROM="no-reply@localhost.example", SMTP_HOST="localhost")
    assert local.public_base_url == "http://localhost:8000"


def test_signing_kid_must_be_in_key_ring(jwt_keys: dict[str, str]) -> None:
    """B2 выдаёт токены: ключ подписи обязателен и есть среди JWT_KEYS."""
    with pytest.raises(ValidationError, match="JWT_SIGNING_KID"):
        make_settings(jwt_keys, JWT_SIGNING_KID="no-such-kid")
    with pytest.raises(ValidationError, match="JWT_SIGNING_KID"):
        make_settings(jwt_keys, JWT_SIGNING_KID=None)
    assert make_settings(jwt_keys).jwt_signing_kid == KID_CURRENT


def test_auth_hmac_key_is_required(jwt_keys: dict[str, str]) -> None:
    with pytest.raises(ValidationError, match="AUTH_HMAC_KEY"):
        make_settings(jwt_keys, AUTH_HMAC_KEY=None)


def test_auth_hmac_key_min_length(jwt_keys: dict[str, str]) -> None:
    """Короткий ключ — перебор кодов по утёкшей БД тривиален (ревью AG-0061)."""
    with pytest.raises(ValidationError, match="AUTH_HMAC_KEY"):
        make_settings(jwt_keys, AUTH_HMAC_KEY="k" * (AUTH_HMAC_KEY_MIN_LENGTH - 1))
    assert make_settings(jwt_keys, AUTH_HMAC_KEY="k" * AUTH_HMAC_KEY_MIN_LENGTH).auth_hmac_key


def test_idempotency_ttl_comes_from_settings(jwt_keys: dict[str, str]) -> None:
    app = create_app(make_settings(jwt_keys, IDEMPOTENCY_TTL_HOURS=1))
    assert app.state.idempotency.ttl.total_seconds() == 3600
