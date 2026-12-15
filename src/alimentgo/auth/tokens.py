"""Access-JWT: проверка подписи и срока, ротация ключа двумя версиями по `kid` (D92 п. 1).

HS256: токены выдаёт (B2) и проверяет один сервис. Ключи — только из окружения (nfr.md §3).
"""

import base64
import binascii
import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from types import MappingProxyType
from uuid import UUID

import jwt

from alimentgo.core.http.errors import UNAUTHORIZED, ApiError

ALGORITHM = "HS256"
# Тип токена в claims: refresh-JWT, подписанный тем же ключом (B2), не пройдёт как access.
TOKEN_TYPE_CLAIM = "typ"  # noqa: S105 — имя claim, не секрет
ACCESS_TOKEN_TYPE = "access"  # noqa: S105
MIN_KEY_BYTES = 32
MAX_ACTIVE_KEYS = 2


class KeyRingError(ValueError):
    """Ключи подписи заданы неверно — сервер не стартует."""


class Unauthorized(ApiError):
    """`401 unauthorized` в форме `Unauthorized`; клиент обновляет пару через refresh (D41, D42)."""

    def __init__(self) -> None:
        super().__init__(401, UNAUTHORIZED, "Unauthorized", headers={"WWW-Authenticate": "Bearer"})


@dataclass(frozen=True, slots=True)
class AccessClaims:
    account_id: UUID
    expires_at: datetime
    kid: str


@dataclass(frozen=True, slots=True)
class KeyRing:
    keys: Mapping[str, bytes]

    @classmethod
    def from_json(cls, raw: str) -> KeyRing:
        """`{"kid": "<base64>"}`: одна или две версии, каждая не короче 32 байт."""
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise KeyRingError("JWT_KEYS — JSON-объект {kid: секрет в base64}") from exc
        if not isinstance(data, dict) or not 1 <= len(data) <= MAX_ACTIVE_KEYS:
            raise KeyRingError(f"JWT_KEYS — от 1 до {MAX_ACTIVE_KEYS} ключей")
        keys: dict[str, bytes] = {}
        for kid, encoded in data.items():
            if not isinstance(kid, str) or not kid or not isinstance(encoded, str):
                raise KeyRingError("JWT_KEYS — непустой kid и секрет-строка")
            try:
                secret = base64.b64decode(encoded, validate=True)
            except (binascii.Error, ValueError) as exc:
                raise KeyRingError(f"JWT_KEYS[{kid!r}] — не base64") from exc
            if len(secret) < MIN_KEY_BYTES:
                raise KeyRingError(f"JWT_KEYS[{kid!r}] — короче {MIN_KEY_BYTES} байт")
            keys[kid] = secret
        return cls(MappingProxyType(keys))


def verify_access_token(token: str, ring: KeyRing, *, leeway_sec: int = 0) -> AccessClaims:
    """Подпись ключом по `kid`, срок `exp`, `typ` — `access`, `sub` — UUID аккаунта. Любой провал — `401`."""
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise Unauthorized() from exc
    kid = header.get("kid")
    if header.get("alg") != ALGORITHM or not isinstance(kid, str) or kid not in ring.keys:
        raise Unauthorized()
    try:
        payload = jwt.decode(
            token,
            ring.keys[kid],
            algorithms=[ALGORITHM],
            options={"require": ["exp", "sub", TOKEN_TYPE_CLAIM]},
            leeway=leeway_sec,
        )
        if payload[TOKEN_TYPE_CLAIM] != ACCESS_TOKEN_TYPE:
            raise Unauthorized()
        account_id = UUID(str(payload["sub"]))
    except (jwt.PyJWTError, ValueError) as exc:
        raise Unauthorized() from exc
    return AccessClaims(account_id=account_id, expires_at=datetime.fromtimestamp(payload["exp"], UTC), kid=kid)


def sign_access_token(account_id: UUID, ring: KeyRing, *, kid: str, ttl: timedelta, now: datetime | None = None) -> str:
    """Подпись access-токена. Выдача пары — B2; в B0 — для тестов."""
    issued = now or datetime.now(UTC)
    claims = {"sub": str(account_id), "typ": ACCESS_TOKEN_TYPE, "iat": issued, "exp": issued + ttl}
    return jwt.encode(claims, ring.keys[kid], algorithm=ALGORITHM, headers={"kid": kid})
