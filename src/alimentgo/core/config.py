"""Конфиг окружения. Значения — только из переменных окружения (nfr.md §3): секретов по умолчанию нет.

Умолчаний, которые открывают больше, чем нужно, тоже нет: `ENV` обязателен (иначе забытый `ENV` на стенде открыл бы
`/docs`), а `dev` и `prod` не стартуют без БД, ключа хэша почты, почты, базового адреса и адресов прокси.
"""

import ipaddress
import json
from functools import cached_property
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from alimentgo.core.contract_version import parse_contract_version
from alimentgo.core.spec_paths import SpecPaths

# src/alimentgo/core/config.py → корень репозитория — на три уровня выше пакета.
_REPO_ROOT = Path(__file__).resolve().parents[3]

Environment = Literal["local", "test", "dev", "prod"]
SmtpSecurity = Literal["starttls", "tls", "none"]

STANDS: tuple[Environment, ...] = ("dev", "prod")
LOCAL_BASE_URL = "http://localhost:8000"
AUTH_HMAC_KEY_MIN_LENGTH = 32
# Срок уничтожения удалённого аккаунта и дела до ответа ⏳ Q26 (D99, D101): вне prod — умолчание, в prod — только явно.
DEFAULT_DELETED_ACCOUNT_RETENTION_DAYS = 30
DEFAULT_DELETED_CASE_RETENTION_DAYS = 30


class Settings(BaseSettings):
    # Пустая переменная (`LOG_HASH_KEY=` из .env.example) — то же, что её нет: иначе пустая строка прошла бы проверки.
    model_config = SettingsConfigDict(env_file=None, extra="ignore", frozen=True, env_ignore_empty=True)

    env: Environment = Field(alias="ENV")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    spec_dir: Path = Field(default=_REPO_ROOT / "spec", alias="SPEC_DIR")

    database_url: SecretStr | None = Field(default=None, alias="DATABASE_URL")

    # Минимум X-Contract-Version — явный конфиг, а не spec/contract/VERSION: поднимается только с выпуском
    # приложения (D92 п. 6), иначе подъём договора сам ломал бы старое приложение.
    min_contract_version: str = Field(alias="MIN_CONTRACT_VERSION")

    # Ключи подписи access-JWT: JSON {kid: секрет в base64}, одна-две версии на время ротации (D92 п. 1).
    jwt_keys: SecretStr = Field(alias="JWT_KEYS")
    # Ключ, которым подписывает выдача токенов (B2).
    jwt_signing_kid: str = Field(alias="JWT_SIGNING_KID")
    jwt_leeway_sec: int = Field(default=0, ge=0, le=60, alias="JWT_LEEWAY_SEC")

    # Ключ HMAC для ссылки на почту в логах (D92 п. 2).
    log_hash_key: SecretStr | None = Field(default=None, alias="LOG_HASH_KEY")

    # Ключ HMAC кода из письма и ключей окон и лимитов (`rate_limits`) — не путать с LOG_HASH_KEY: разные назначения
    # и ротации. Ротация гасит действующие коды и сбрасывает окна; refresh и ссылки сброса не задевает.
    # Не короче 32 символов: коротким ключом миллион кодов по утёкшей БД перебирается мгновенно (`make env` — 64 hex).
    auth_hmac_key: SecretStr = Field(min_length=AUTH_HMAC_KEY_MIN_LENGTH, alias="AUTH_HMAC_KEY")

    idempotency_ttl_hours: int = Field(default=24, ge=1, alias="IDEMPOTENCY_TTL_HOURS")

    # База ссылки сброса пароля: `{PUBLIC_BASE_URL}/password/reset?token=…`. Домен — ⏳ Q123.
    public_base_url: str = Field(default=LOCAL_BASE_URL, alias="PUBLIC_BASE_URL")

    # Почта (D98): Postbox по SMTP. Отправитель — `AlimentGo <MAIL_FROM>`, домен — ⏳ Q123. В `test` — фейк.
    mail_from: str | None = Field(default=None, alias="MAIL_FROM")
    smtp_host: str | None = Field(default=None, alias="SMTP_HOST")
    smtp_port: int = Field(default=587, ge=1, le=65535, alias="SMTP_PORT")
    smtp_username: str | None = Field(default=None, alias="SMTP_USERNAME")
    smtp_password: SecretStr | None = Field(default=None, alias="SMTP_PASSWORD")
    smtp_security: SmtpSecurity = Field(default="starttls", alias="SMTP_SECURITY")
    smtp_timeout_sec: float = Field(default=5, ge=1, le=30, alias="SMTP_TIMEOUT_SEC")

    # Адреса и сети обратного прокси через запятую: только им верим в `X-Forwarded-For`. Пусто — не верим никому.
    forwarded_allow_ips: str | None = Field(default=None, alias="FORWARDED_ALLOW_IPS")

    deleted_account_retention_days: int = Field(
        default=DEFAULT_DELETED_ACCOUNT_RETENTION_DAYS, ge=1, le=365, alias="DELETED_ACCOUNT_RETENTION_DAYS"
    )
    deleted_case_retention_days: int = Field(
        default=DEFAULT_DELETED_CASE_RETENTION_DAYS, ge=1, le=365, alias="DELETED_CASE_RETENTION_DAYS"
    )

    @field_validator("min_contract_version")
    @classmethod
    def _check_min_contract_version(cls, value: str) -> str:
        if parse_contract_version(value) is None:
            raise ValueError("MIN_CONTRACT_VERSION — числа через точку, например 0.2")
        return value

    @field_validator("public_base_url")
    @classmethod
    def _check_public_base_url(cls, value: str) -> str:
        if not value.startswith(("https://", "http://")) or value.endswith("/") or "?" in value or "#" in value:
            raise ValueError("PUBLIC_BASE_URL — http(s)://хост без завершающего /, query и fragment")
        return value

    @field_validator("mail_from")
    @classmethod
    def _check_mail_from(cls, value: str | None) -> str | None:
        if value is not None and (value.count("@") != 1 or any(c in value for c in ' <>,"\r\n')):
            raise ValueError("MAIL_FROM — адрес вида no-reply@домен")
        return value

    @field_validator("forwarded_allow_ips")
    @classmethod
    def _check_forwarded_allow_ips(cls, value: str | None) -> str | None:
        for item in _split(value):
            try:
                ipaddress.ip_network(item, strict=False)
            except ValueError as exc:
                raise ValueError("FORWARDED_ALLOW_IPS — адреса или сети через запятую") from exc
        return value

    @model_validator(mode="after")
    def _check_environment(self) -> Self:
        required: list[tuple[str, object]] = []
        if self.env != "test":
            required += [("MAIL_FROM", self.mail_from), ("SMTP_HOST", self.smtp_host)]
        if self.env in STANDS:
            required += [
                ("DATABASE_URL", self.database_url),
                ("LOG_HASH_KEY", self.log_hash_key),
                ("PUBLIC_BASE_URL", self.public_base_url if "public_base_url" in self.model_fields_set else None),
                ("FORWARDED_ALLOW_IPS", self.forwarded_allow_ips),
                ("SMTP_USERNAME", self.smtp_username),
                ("SMTP_PASSWORD", self.smtp_password),
            ]
        if self.env == "prod":
            for field, name in (
                ("deleted_account_retention_days", "DELETED_ACCOUNT_RETENTION_DAYS"),
                ("deleted_case_retention_days", "DELETED_CASE_RETENTION_DAYS"),
            ):
                required.append((name, getattr(self, field) if field in self.model_fields_set else None))
        missing = [name for name, value in required if value is None]
        if missing:
            raise ValueError(f"в окружении {self.env} обязательны: {', '.join(missing)}")
        if self.env in STANDS:
            if not self.public_base_url.startswith("https://"):
                raise ValueError(f"PUBLIC_BASE_URL в окружении {self.env} — только https://")
            if self.smtp_security == "none":
                raise ValueError(f"SMTP_SECURITY=none в окружении {self.env} запрещён")
        try:
            kids = json.loads(self.jwt_keys.get_secret_value())
        except json.JSONDecodeError:
            kids = {}  # формат JWT_KEYS проверяет KeyRing при старте
        if not isinstance(kids, dict) or self.jwt_signing_kid not in kids:
            raise ValueError("JWT_SIGNING_KID — kid из JWT_KEYS")
        return self

    @property
    def forwarded_allow_ips_list(self) -> list[str]:
        return _split(self.forwarded_allow_ips)

    @cached_property
    def spec(self) -> SpecPaths:
        return SpecPaths.at(self.spec_dir)


def _split(value: str | None) -> list[str]:
    return [item.strip() for item in (value or "").split(",") if item.strip()]
