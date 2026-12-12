"""Конфиг окружения. Значения — только из переменных окружения (nfr.md §3): секретов по умолчанию нет."""

from functools import cached_property
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from alimentgo.core.contract_version import parse_contract_version
from alimentgo.core.spec_paths import SpecPaths

# src/alimentgo/core/config.py → корень репозитория — на три уровня выше пакета.
_REPO_ROOT = Path(__file__).resolve().parents[3]

Environment = Literal["local", "test", "dev", "prod"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore", frozen=True)

    env: Environment = Field(default="local", alias="ENV")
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

    @cached_property
    def spec(self) -> SpecPaths:
        return SpecPaths.at(self.spec_dir)
