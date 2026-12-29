"""`Date` (D52), курсоры (confirmation.md §5), `/healthz` и служебная схема фреймворка (D87, D96)."""

from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

import httpx
import pytest
from fastapi import FastAPI
from pydantic import AwareDatetime, BaseModel

from alimentgo.core.http.pagination import decode_cursor, encode_cursor
from alimentgo.main import create_app
from tests.conftest import make_settings


@pytest.mark.parametrize(
    ("path", "headers", "status"),
    [
        ("/probe/ok", {}, 200),
        ("/probe/ok", {"X-Contract-Version": "0.1"}, 426),
        ("/no/such/path", {}, 404),
        ("/probe/me", {}, 401),
    ],
)
async def test_date_header_on_every_response(
    client: httpx.AsyncClient, path: str, headers: dict[str, str], status: int
) -> None:
    response = await client.get(path, headers=headers)
    assert response.status_code == status
    assert response.headers["date"].endswith(" GMT")
    sent = parsedate_to_datetime(response.headers["date"])
    assert abs((datetime.now(UTC) - sent).total_seconds()) <= 1.5
    assert len(response.headers.get_list("date")) == 1


class _Position(BaseModel):
    after: int
    at: AwareDatetime


def test_cursor_round_trip() -> None:
    cursor = encode_cursor({"after": 10, "at": "2026-12-12T10:00:00Z"})
    assert "=" not in cursor
    assert decode_cursor(cursor, _Position) == _Position(after=10, at=datetime(2026, 12, 12, 10, tzinfo=UTC))
    assert decode_cursor(None, _Position) is None
    assert decode_cursor("", _Position) is None


@pytest.mark.parametrize(
    "cursor",
    [
        "!!!",  # не base64
        "bm90LWpzb24",  # не JSON
        "WzFd",  # JSON-массив
        encode_cursor({"x": 1}),  # чужой объект
        encode_cursor({"after": "10"}),  # не тот тип
        encode_cursor({"after": 1, "x": 1}),  # лишний ключ
    ],
)
async def test_invalid_cursor_is_422(client: httpx.AsyncClient, cursor: str) -> None:
    response = await client.get("/probe/page", params={"cursor": cursor})
    assert response.status_code == 422
    assert response.json()["detail"] == {
        "code": "validation_error",
        "message": "Invalid cursor",
        "fields": ["cursor"],
    }


async def test_page_shape(client: httpx.AsyncClient) -> None:
    first = (await client.get("/probe/page")).json()
    assert (await client.get("/probe/page", params={"cursor": ""})).json() == first
    second = (await client.get("/probe/page", params={"cursor": first["next_cursor"]})).json()
    assert first["items"] == [0, 1]
    assert second["items"] == [2, 3]


async def test_framework_schema_hidden_outside_local(client: httpx.AsyncClient, app: FastAPI) -> None:
    assert app.openapi_url is None
    assert (await client.get("/openapi.json")).status_code == 404


def test_framework_schema_available_locally(jwt_keys: dict[str, str]) -> None:
    local = make_settings(jwt_keys, ENV="local", MAIL_FROM="no-reply@localhost.example", SMTP_HOST="localhost")
    assert create_app(local).openapi_url == "/openapi.json"
