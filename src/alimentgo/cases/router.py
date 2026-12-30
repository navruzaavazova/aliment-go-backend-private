"""Шесть операций дела (domain/cases.md §4): `listCases`, `createCase`, `getCase`, `updateCase`, `deleteCase`,
`patchCaseFacts`.

Ответы — `JSONResponse` из моделей кодогена плюс `facts` как хранятся (`cases/digest.py`). Тела `createCase`
и `patchCaseFacts` читаются сырым JSON: `FactsPatch` в кодогене пустой, а модель `Facts` схлопнула бы «ключа нет»
с `null`; в схему фреймворка (справка, D87) тела возвращаются через `openapi_extra`. `case_id` не UUID — дела
с таким id нет: `404` (у `deleteCase` — `204`), `422` в этих операциях договора нет.

Сквозные правила — `426`, `Date`, формат ошибки, `422` без значений, лог запроса — в `core/http`.
"""

import json
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, Response
from fastapi.responses import JSONResponse

from alimentgo.auth.deps import CurrentAccountId
from alimentgo.cases.facts import is_storable_text, too_deep
from alimentgo.cases.repo import parse_case_id
from alimentgo.cases.service import CREATED, CaseService
from alimentgo.contract import models
from alimentgo.core.clock import AppClock
from alimentgo.core.db.session import DbSession
from alimentgo.core.http.errors import validation_error

router = APIRouter(tags=["cases"])

_NO_BODY = object()
FACTS = "facts"


def _service(request: Request) -> CaseService:
    service: CaseService = request.app.state.cases
    return service


Cases = Annotated[CaseService, Depends(_service)]


async def _json_body(request: Request) -> Any:
    """Тело как JSON без модели. Пусто — `_NO_BODY`; битый JSON и тело глубже `MAX_DEPTH` — `422` с пустым
    `fields` (пути у них нет)."""
    raw = await request.body()
    if not raw.strip():
        return _NO_BODY
    try:
        body = json.loads(raw, parse_constant=_reject_constant)
    except ValueError, RecursionError:  # JSONDecodeError, UnicodeDecodeError; RecursionError — у очень глубокого
        raise validation_error([], "Invalid JSON") from None
    if too_deep(body):
        raise validation_error([], "Body is nested too deep")
    return body


def _reject_constant(name: str) -> Any:
    """`NaN` и `Infinity` — не JSON (RFC 8259): JSONB их не примет."""
    raise ValueError(name)


def _body_schema(schema: dict[str, Any], media_type: str, *, required: bool) -> dict[str, Any]:
    return {"requestBody": {"required": required, "content": {media_type: {"schema": schema}}}}


_CREATE_BODY = _body_schema(
    {"type": "object", "additionalProperties": False, "properties": {"facts": {"type": "object"}}},
    "application/json",
    required=False,
)
_FACTS_PATCH_BODY = _body_schema({"type": "object"}, "application/merge-patch+json", required=True)


@router.get("/cases", response_class=JSONResponse)
async def list_cases(account_id: CurrentAccountId, session: DbSession, cases: Cases) -> JSONResponse:
    return JSONResponse(await cases.list(session, account_id))


@router.post("/cases", status_code=CREATED, response_class=JSONResponse, openapi_extra=_CREATE_BODY)
async def create_case(
    request: Request,
    account_id: CurrentAccountId,
    session: DbSession,
    cases: Cases,
    clock: AppClock,
    idempotency_key: Annotated[UUID | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    body = await _json_body(request)
    if body is _NO_BODY:
        body = {}
    if not isinstance(body, dict):
        raise validation_error([], "Body must be an object")
    unknown = sorted(key for key in body if key != FACTS)  # тело строгое (openapi, D101), и у повтора тоже
    if unknown:
        raise validation_error([key for key in unknown if is_storable_text(key)])  # ключ не в UTF-8 — без пути
    kwargs: dict[str, Any] = {"facts": body[FACTS]} if FACTS in body else {}
    case = await cases.create(session, account_id=account_id, key=idempotency_key, now=clock(), **kwargs)
    return JSONResponse(case, status_code=CREATED)


@router.get("/cases/{case_id}", response_class=JSONResponse)
async def get_case(case_id: str, account_id: CurrentAccountId, session: DbSession, cases: Cases) -> JSONResponse:
    return JSONResponse(await cases.get(session, account_id, parse_case_id(case_id)))


@router.patch("/cases/{case_id}", response_class=JSONResponse)
async def update_case(
    case_id: str,
    body: models.CasePatch,
    account_id: CurrentAccountId,
    session: DbSession,
    cases: Cases,
    clock: AppClock,
) -> JSONResponse:
    case = await cases.update(session, account_id=account_id, case_id=parse_case_id(case_id), patch=body, now=clock())
    return JSONResponse(case)


@router.delete("/cases/{case_id}", status_code=204, response_class=Response)
async def delete_case(
    case_id: str, account_id: CurrentAccountId, session: DbSession, cases: Cases, clock: AppClock
) -> Response:
    await cases.delete(session, account_id=account_id, case_id=parse_case_id(case_id), now=clock())
    return Response(status_code=204)


@router.patch("/cases/{case_id}/facts", response_class=JSONResponse, openapi_extra=_FACTS_PATCH_BODY)
async def patch_case_facts(
    case_id: str, request: Request, account_id: CurrentAccountId, session: DbSession, cases: Cases, clock: AppClock
) -> JSONResponse:
    body = await _json_body(request)
    if body is _NO_BODY:
        raise validation_error([], "Body is required")
    case = await cases.patch_facts(
        session, account_id=account_id, case_id=parse_case_id(case_id), patch=body, now=clock()
    )
    return JSONResponse(case)
