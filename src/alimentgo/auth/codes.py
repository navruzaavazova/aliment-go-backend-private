"""Коды и токены входа: генерация и хэши. Открытые значения не хранятся и не логируются (domain/auth.md §6).

- код из письма — HMAC-SHA256 с ключом `AUTH_HMAC_KEY` и id аккаунта: миллион вариантов перебирается мгновенно,
  поэтому без ключа хэш кода в БД равен самому коду;
- refresh и ссылка сброса — 256 случайных бит, хэш SHA-256 без ключа: перебор невозможен, а ротация `AUTH_HMAC_KEY`
  не разлогинивает всех.
"""

import hashlib
import hmac
import re
import secrets
from uuid import UUID

from alimentgo.auth.policy import CODE_LENGTH

TOKEN_BYTES = 32
# `secrets.token_urlsafe(32)` — 43 символа base64url без `=`.
TOKEN_RE = re.compile(r"[A-Za-z0-9_-]{43}")


def new_code() -> str:
    return f"{secrets.randbelow(10**CODE_LENGTH):0{CODE_LENGTH}d}"


def code_hash(account_id: UUID, code: str, key: bytes) -> bytes:
    return hmac.new(key, account_id.bytes + code.encode("ascii"), hashlib.sha256).digest()


def codes_match(stored: bytes, account_id: UUID, code: str, key: bytes) -> bool:
    return hmac.compare_digest(stored, code_hash(account_id, code, key))


def new_opaque_token() -> str:
    return secrets.token_urlsafe(TOKEN_BYTES)


def token_hash(token: str) -> bytes:
    return hashlib.sha256(token.encode("utf-8")).digest()


def looks_like_token(value: str) -> bool:
    return TOKEN_RE.fullmatch(value) is not None
