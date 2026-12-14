"""Конфиг окружения. Значения — только из переменных окружения (nfr.md §3): секретов по умолчанию нет.

Умолчаний, которые открывают больше, чем нужно, тоже нет: `ENV` обязателен (иначе забытый `ENV` на стенде открыл бы
`/docs`), а `dev` и `prod` не стартуют без БД и ключа хэша почты.
"""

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
    # Ключ, которым подписывает выдача токенов (B2). В B0 только проверка.
    jwt_signing_kid: str | None = Field(default=None, alias="JWT_SIGNING_KID")
    jwt_leeway_sec: int = Field(default=0, ge=0, le=60, alias="JWT_LEEWAY_SEC")

    # Ключ HMAC для ссылки на почту в логах (D92 п. 2).
    log_hash_key: SecretStr | None = Field(default=None, alias="LOG_HASH_KEY")

    idempotency_ttl_hours: int = Field(default=24, ge=1, alias="IDEMPOTENCY_TTL_HOURS")

    @field_validator("min_contract_version")
    @classmethod
    def _check_min_contract_version(cls, value: str) -> str:
        if parse_contract_version(value) is None:
            raise ValueError("MIN_CONTRACT_VERSION — числа через точку, например 0.2")
        return value

    @model_validator(mode="after")
    def _check_environment(self) -> Self:
        if self.env in ("dev", "prod"):
            missing = [
                name
                for name, value in (("DATABASE_URL", self.database_url), ("LOG_HASH_KEY", self.log_hash_key))
                if value is None
            ]
            if missing:
                raise ValueError(f"в окружении {self.env} обязательны: {', '.join(missing)}")
        if self.jwt_signing_kid is not None:
            try:
                kids = json.loads(self.jwt_keys.get_secret_value())
            except json.JSONDecodeError:
                kids = {}  # формат JWT_KEYS проверяет KeyRing при старте
            if not isinstance(kids, dict) or self.jwt_signing_kid not in kids:
                raise ValueError("JWT_SIGNING_KID — kid из JWT_KEYS")
        return self

    @cached_property
    def spec(self) -> SpecPaths:
        return SpecPaths.at(self.spec_dir)
