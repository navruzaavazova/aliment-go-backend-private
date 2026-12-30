"""Дела для тестов: вызовы шести операций с проверкой по схеме `openapi.yaml` и правка статуса прямо в БД.

В B3 ходов нет — все дела `draft`, через API их не завершить. Правила `active` и `archived` проверяются на деле,
переведённом в `active` фикстурой (`set_status`), как поля следующих эпиков (roadmap.md §2).
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import httpx
from sqlalchemy import create_engine, update

from alimentgo.auth.tokens import KeyRing
from alimentgo.cases.models import Case
from tests.support.accounts import bearer_for, create_account
from tests.support.contract import assert_conforms_operation

API = "/api/v1"
NO_BODY = object()


def set_status(database_url: str, case_id: str, status: str, *, archived_at: datetime | None = None) -> None:
    engine = create_engine(database_url)
    try:
        with engine.begin() as connection:
            connection.execute(
                update(Case).where(Case.id == uuid.UUID(case_id)).values(status=status, archived_at=archived_at)
            )
    finally:
        engine.dispose()


@dataclass
class CasesApi:
    """Клиент одного аккаунта: каждый ответ проверяется схемой своей операции."""

    client: httpx.AsyncClient
    headers: dict[str, str]
    account_id: uuid.UUID

    @classmethod
    def for_new_account(cls, client: httpx.AsyncClient, database_url: str, key_ring: KeyRing) -> CasesApi:
        account_id = create_account(database_url)
        return cls(client, bearer_for(account_id, key_ring), account_id)

    async def _send(self, operation: str, method: str, path: str, **kwargs: Any) -> httpx.Response:
        headers = {**self.headers, **kwargs.pop("headers", {})}
        response = await self.client.request(method, API + path, headers=headers, **kwargs)
        assert_conforms_operation(response, operation)
        return response

    async def list(self) -> httpx.Response:
        return await self._send("listCases", "GET", "/cases")

    async def create(
        self, body: Any = NO_BODY, *, key: str | None = None, headers: dict[str, str] | None = None
    ) -> httpx.Response:
        extra = {**(headers or {}), **({"Idempotency-Key": key} if key else {})}
        kwargs: dict[str, Any] = {} if body is NO_BODY else {"json": body}
        return await self._send("createCase", "POST", "/cases", headers=extra, **kwargs)

    async def create_ok(self, facts: dict[str, Any] | None = None) -> dict[str, Any]:
        response = await self.create({"facts": facts} if facts is not None else NO_BODY)
        assert response.status_code == 201, response.text
        body: dict[str, Any] = response.json()
        return body

    async def get(self, case_id: str) -> httpx.Response:
        return await self._send("getCase", "GET", f"/cases/{case_id}")

    async def update(self, case_id: str, body: Any) -> httpx.Response:
        return await self._send(
            "updateCase",
            "PATCH",
            f"/cases/{case_id}",
            json=body,
            headers={"Content-Type": "application/merge-patch+json"},
        )

    async def delete(self, case_id: str) -> httpx.Response:
        return await self._send("deleteCase", "DELETE", f"/cases/{case_id}")

    async def patch_facts(self, case_id: str, body: Any = NO_BODY, *, content: bytes | None = None) -> httpx.Response:
        kwargs: dict[str, Any] = {"content": content} if content is not None else {"json": body}
        return await self._send(
            "patchCaseFacts",
            "PATCH",
            f"/cases/{case_id}/facts",
            headers={"Content-Type": "application/merge-patch+json"},
            **kwargs,
        )


def detail(response: httpx.Response) -> dict[str, Any]:
    body: dict[str, Any] = response.json()["detail"]
    return body
