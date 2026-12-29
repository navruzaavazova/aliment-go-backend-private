"""Bearer JWT: подпись, срок, `401`, ротация двумя версиями ключа (D92 п. 1, confirmation.md §5);
состояние аккаунта — удалён, не подтверждён или нет — `401` (domain/auth.md §2)."""

import base64
import json
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import httpx
import jwt
import pytest

from alimentgo.auth.tokens import KeyRing, KeyRingError, sign_access_token, verify_access_token
from alimentgo.main import create_app
from tests.conftest import make_settings
from tests.support import probe
from tests.support.accounts import bearer_for, create_account
from tests.support.contract import assert_conforms_response
from tests.support.keys import KID_CURRENT, KID_PREVIOUS

ACCOUNT = uuid.UUID("00000000-0000-4000-8000-000000000001")


@pytest.fixture(autouse=True)
def _account(clean_database: str) -> None:
    create_account(clean_database, account_id=ACCOUNT)


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _assert_unauthorized(response: httpx.Response) -> None:
    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "unauthorized"
    assert response.headers["www-authenticate"] == "Bearer"
    assert_conforms_response(response, "Unauthorized")


async def test_valid_token(client: httpx.AsyncClient, key_ring: KeyRing) -> None:
    token = sign_access_token(ACCOUNT, key_ring, kid=KID_CURRENT, ttl=timedelta(minutes=30))
    response = await client.get("/probe/me", headers=_bearer(token))
    assert response.status_code == 200
    assert response.json() == {"account_id": str(ACCOUNT)}


async def test_previous_key_still_accepted_during_rotation(client: httpx.AsyncClient, key_ring: KeyRing) -> None:
    token = sign_access_token(ACCOUNT, key_ring, kid=KID_PREVIOUS, ttl=timedelta(minutes=30))
    assert (await client.get("/probe/me", headers=_bearer(token))).status_code == 200


async def test_retired_key_rejected(jwt_keys: dict[str, str], key_ring: KeyRing) -> None:
    """После ротации старый ключ убран из окружения — его токены получают `401`."""
    token = sign_access_token(ACCOUNT, key_ring, kid=KID_PREVIOUS, ttl=timedelta(minutes=30))
    rotated = make_settings(jwt_keys, JWT_KEYS=json.dumps({KID_CURRENT: jwt_keys[KID_CURRENT]}))
    app = create_app(rotated, extra_routers=[probe.router])
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        await _assert_unauthorized(await client.get("/probe/me", headers=_bearer(token)))


async def test_missing_token(client: httpx.AsyncClient) -> None:
    await _assert_unauthorized(await client.get("/probe/me"))


@pytest.mark.parametrize("header", ["Basic abc", "Bearer", "Bearer not.a.jwt"])
async def test_malformed_authorization(client: httpx.AsyncClient, header: str) -> None:
    await _assert_unauthorized(await client.get("/probe/me", headers={"Authorization": header}))


async def test_expired_token(client: httpx.AsyncClient, key_ring: KeyRing) -> None:
    issued = datetime.now(UTC) - timedelta(hours=1)
    token = sign_access_token(ACCOUNT, key_ring, kid=KID_CURRENT, ttl=timedelta(minutes=30), now=issued)
    await _assert_unauthorized(await client.get("/probe/me", headers=_bearer(token)))


async def test_foreign_signature(client: httpx.AsyncClient) -> None:
    foreign = KeyRing.from_json(json.dumps({KID_CURRENT: base64.b64encode(secrets.token_bytes(32)).decode()}))
    token = sign_access_token(ACCOUNT, foreign, kid=KID_CURRENT, ttl=timedelta(minutes=30))
    await _assert_unauthorized(await client.get("/probe/me", headers=_bearer(token)))


async def test_unknown_kid(client: httpx.AsyncClient, key_ring: KeyRing) -> None:
    token = jwt.encode(
        {"sub": str(ACCOUNT), "typ": "access", "exp": datetime.now(UTC) + timedelta(minutes=5)},
        key_ring.keys[KID_CURRENT],
        algorithm="HS256",
        headers={"kid": "unknown"},
    )
    await _assert_unauthorized(await client.get("/probe/me", headers=_bearer(token)))


@pytest.mark.parametrize(
    "claims",
    [
        {"sub": str(ACCOUNT), "typ": "access"},  # нет exp
        {"exp": 4_102_444_800, "typ": "access"},  # нет sub
        {"sub": "not-a-uuid", "exp": 4_102_444_800, "typ": "access"},
        {"sub": str(ACCOUNT), "exp": 4_102_444_800},  # нет typ
        {"sub": str(ACCOUNT), "exp": 4_102_444_800, "typ": "refresh"},  # refresh тем же ключом
    ],
)
async def test_required_claims(client: httpx.AsyncClient, key_ring: KeyRing, claims: dict[str, object]) -> None:
    token = jwt.encode(claims, key_ring.keys[KID_CURRENT], algorithm="HS256", headers={"kid": KID_CURRENT})
    await _assert_unauthorized(await client.get("/probe/me", headers=_bearer(token)))


async def test_alg_none_rejected(client: httpx.AsyncClient) -> None:
    token = jwt.encode(
        {"sub": str(ACCOUNT), "typ": "access", "exp": 4_102_444_800},
        None,
        algorithm="none",
        headers={"kid": KID_CURRENT},
    )
    await _assert_unauthorized(await client.get("/probe/me", headers=_bearer(token)))


def test_verify_returns_claims(key_ring: KeyRing) -> None:
    token = sign_access_token(ACCOUNT, key_ring, kid=KID_CURRENT, ttl=timedelta(minutes=30))
    claims = verify_access_token(token, key_ring)
    assert claims.account_id == ACCOUNT
    assert claims.kid == KID_CURRENT


@pytest.mark.parametrize(
    "raw",
    [
        "not json",
        "[]",
        "{}",
        json.dumps({"a": base64.b64encode(b"x" * 32).decode(), "b": "", "c": ""}),  # больше двух
        json.dumps({"a": base64.b64encode(b"short").decode()}),
        json.dumps({"a": "%%%not-base64%%%"}),
        json.dumps({"": base64.b64encode(b"x" * 32).decode()}),
    ],
)
def test_key_ring_validation(raw: str) -> None:
    with pytest.raises(KeyRingError):
        KeyRing.from_json(raw)


@pytest.mark.parametrize("status", ["unverified", "deleted", None])
async def test_account_state_is_checked(
    client: httpx.AsyncClient, key_ring: KeyRing, clean_database: str, status: str | None
) -> None:
    """Подпись и срок верны, но аккаунт не подтверждён, удалён или его нет — `401` (domain/auth.md §2)."""
    other = uuid.uuid4()
    if status is not None:
        create_account(clean_database, account_id=other, status=status)
    await _assert_unauthorized(await client.get("/probe/me", headers=bearer_for(other, key_ring)))
