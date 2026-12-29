"""Служебные роуты, которые монтируют только тесты: на них проверяются сквозные правила B0 (операций ещё нет)."""

import asyncio
import hashlib
import uuid
from typing import Annotated, Any

import structlog
from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from alimentgo.auth.deps import CurrentAccountId
from alimentgo.core.db.session import DbSession
from alimentgo.core.http.client_ip import client_ip_key
from alimentgo.core.http.pagination import Page, decode_cursor, encode_cursor
from alimentgo.core.idempotency import Fresh, Idempotency

router = APIRouter(prefix="/probe")
_log = structlog.get_logger("tests.probe")
OPERATION = "probeCreate"


class Answer(BaseModel):
    question_id: Annotated[str, Field(pattern=r"^q[0-9]+_[0-9]+$")]
    value: int


class ValidateBody(BaseModel):
    answers: list[Answer]
    facts: dict[str, Any]


@router.get("/ok")
async def ok() -> dict[str, bool]:
    return {"ok": True}


@router.get("/ip")
async def ip(request: Request) -> dict[str, str]:
    return {"key": client_ip_key(request)}


@router.get("/me")
async def me(account_id: CurrentAccountId) -> dict[str, str]:
    return {"account_id": str(account_id)}


@router.post("/validate")
async def validate(body: ValidateBody) -> dict[str, int]:
    return {"answers": len(body.answers)}


@router.post("/log-facts")
async def log_facts(request: Request) -> dict[str, bool]:
    _log.info("facts_snapshot", facts=await request.json())
    return {"logged": True}


@router.get("/boom")
async def boom(marker: str) -> None:
    raise RuntimeError(f"сбой со значением {marker}")


class PageCursor(BaseModel):
    model_config = ConfigDict(extra="forbid")

    after: int


@router.get("/page")
async def page(cursor: str | None = None) -> Page[int]:
    position = decode_cursor(cursor, PageCursor)
    start = position.after if position else 0
    items = list(range(start, start + 2))
    return Page[int](items=items, next_cursor=encode_cursor({"after": start + 2}))


@router.post("/idempotent", status_code=201)
async def idempotent(
    request: Request,
    session: DbSession,
    account_id: CurrentAccountId,
    idempotency_key: Annotated[uuid.UUID, Header(alias="Idempotency-Key")],
    store: Idempotency,
) -> JSONResponse:
    fingerprint = hashlib.sha256(await request.body()).digest()
    async with session.begin():
        outcome = await store.begin(
            session, account_id=account_id, operation=OPERATION, key=idempotency_key, fingerprint=fingerprint
        )
        if not isinstance(outcome, Fresh):
            return JSONResponse({"id": str(outcome.resource_id), "replay": type(outcome).__name__}, outcome.status)
        await asyncio.sleep(0.05)  # окно для гонки двух запросов с одним ключом
        resource_id = uuid.uuid4()
        await store.complete(
            session,
            account_id=account_id,
            operation=OPERATION,
            key=idempotency_key,
            resource_id=resource_id,
            status=201,
        )
    return JSONResponse({"id": str(resource_id), "replay": None}, 201)
