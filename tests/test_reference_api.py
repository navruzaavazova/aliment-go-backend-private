"""`getQuestionBank` и `getGuideFile` (domain/reference.md §2–4, D97): ответы, ошибки, сквозные правила."""

import base64
import json
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from alimentgo.auth.tokens import KeyRing, sign_access_token
from alimentgo.reference.registry import GUIDES, QUESTION_BANK_VERSION
from tests.support.accounts import create_account
from tests.support.contract import assert_conforms_response, assert_conforms_schema
from tests.support.keys import KID_CURRENT
from tests.support.paths import SPEC_DIR

ACCOUNT = uuid.UUID("00000000-0000-4000-8000-000000000060")
QUESTION_BANK = "/api/v1/question-bank"
GUIDE = "/api/v1/guides/admin_claim"
BANK_FILE = SPEC_DIR / "question_bank" / f"{QUESTION_BANK_VERSION}.json"
GUIDE_FILE = SPEC_DIR / "docs" / "client" / GUIDES["admin_claim"]


@pytest.fixture(autouse=True)
def _account(clean_database: str) -> None:
    create_account(clean_database, account_id=ACCOUNT)


def _token(key_ring: KeyRing, *, now: datetime | None = None) -> str:
    return sign_access_token(ACCOUNT, key_ring, kid=KID_CURRENT, ttl=timedelta(minutes=30), now=now)


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _assert_unauthorized(response: httpx.Response) -> None:
    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "unauthorized"
    assert_conforms_response(response, "Unauthorized")


def _assert_upgrade_required(response: httpx.Response) -> None:
    assert response.status_code == 426
    assert response.json()["detail"]["code"] == "upgrade_required"
    assert_conforms_response(response, "UpgradeRequired")


# --- getQuestionBank ---------------------------------------------------------------------------------------------


async def test_question_bank_is_the_spec_file(client: httpx.AsyncClient, key_ring: KeyRing) -> None:
    response = await client.get(QUESTION_BANK, headers=_bearer(_token(key_ring)))
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    # Байт в байт: версия — ключ кэша клиента (D53, D54), сервер отдаёт файл как есть.
    assert response.content == BANK_FILE.read_bytes()
    assert response.json()["version"] == QUESTION_BANK_VERSION
    assert_conforms_schema(response, "QuestionBank")
    assert "date" in response.headers


async def test_question_bank_with_supported_contract_version(client: httpx.AsyncClient, key_ring: KeyRing) -> None:
    headers = {**_bearer(_token(key_ring)), "X-Contract-Version": "0.2"}
    assert (await client.get(QUESTION_BANK, headers=headers)).status_code == 200


async def test_question_bank_without_token(client: httpx.AsyncClient) -> None:
    _assert_unauthorized(await client.get(QUESTION_BANK))


async def test_question_bank_with_expired_token(client: httpx.AsyncClient, key_ring: KeyRing) -> None:
    token = _token(key_ring, now=datetime.now(UTC) - timedelta(hours=1))
    _assert_unauthorized(await client.get(QUESTION_BANK, headers=_bearer(token)))


async def test_question_bank_with_foreign_signature(client: httpx.AsyncClient) -> None:
    foreign = KeyRing.from_json(json.dumps({KID_CURRENT: base64.b64encode(secrets.token_bytes(32)).decode()}))
    _assert_unauthorized(await client.get(QUESTION_BANK, headers=_bearer(_token(foreign))))


@pytest.mark.parametrize("version", ["0.1", "abc"])
async def test_question_bank_426_with_valid_token(client: httpx.AsyncClient, key_ring: KeyRing, version: str) -> None:
    headers = {**_bearer(_token(key_ring)), "X-Contract-Version": version}
    _assert_upgrade_required(await client.get(QUESTION_BANK, headers=headers))


# --- getGuideFile ------------------------------------------------------------------------------------------------


async def test_guide_is_the_client_pdf(client: httpx.AsyncClient) -> None:
    """Приложение качает файл без токена и без `X-Contract-Version` (D83, D90 п. 5)."""
    response = await client.get(GUIDE)
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    content = GUIDE_FILE.read_bytes()
    assert response.content == content
    # «Скачано · 1,2 МБ» на S8 — по Content-Length.
    assert int(response.headers["content-length"]) == len(content)
    assert "date" in response.headers


async def test_guide_ignores_authorization(client: httpx.AsyncClient) -> None:
    """Авторизации у операции нет: мусорный Bearer не мешает."""
    response = await client.get(GUIDE, headers={"Authorization": "Bearer not.a.jwt"})
    assert response.status_code == 200


@pytest.mark.parametrize("guide_id", ["unknown", "ADMIN_CLAIM", "admin_claim_guide", "admin_claim.pdf"])
async def test_unknown_guide(client: httpx.AsyncClient, guide_id: str) -> None:
    response = await client.get(f"/api/v1/guides/{guide_id}")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "guide_not_found"
    assert_conforms_schema(response, "Error")


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/guides/..%2F..%2Fquestion_bank%2Fv5.json",
        "/api/v1/guides/%2E%2E%2Fcontract%2FVERSION",
    ],
)
async def test_guide_id_is_not_a_path(client: httpx.AsyncClient, path: str) -> None:
    """id — ключ таблицы, а не путь на диске: файл вне таблицы не отдаётся."""
    response = await client.get(path)
    assert response.status_code == 404
    assert response.headers["content-type"] == "application/json"
    assert_conforms_schema(response, "Error")


@pytest.mark.parametrize("version", ["0.1", "abc"])
async def test_guide_426_with_explicit_old_version(client: httpx.AsyncClient, version: str) -> None:
    """Без заголовка проверки нет, но явная старая или нераспознанная версия — `426` и здесь (D90 п. 5, D96 п. 5)."""
    _assert_upgrade_required(await client.get(GUIDE, headers={"X-Contract-Version": version}))


async def test_catalog_and_meta_are_not_served_yet(client: httpx.AsyncClient, key_ring: KeyRing) -> None:
    """`getCatalog` и `getMeta` — после каталога клиента (D97): заглушку и пустой каталог сервер не отдаёт."""
    for path in ("/api/v1/catalog", "/api/v1/meta"):
        response = await client.get(path, headers=_bearer(_token(key_ring)))
        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "not_found"
