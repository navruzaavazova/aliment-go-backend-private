"""Справочники: `getQuestionBank` и `getGuideFile` (domain/reference.md §2, D97).

`getCatalog` и `getMeta` — следующей задачей B1, когда есть каталог клиента (D97). Сквозные правила — `426`, `Date`,
формат ошибки, лог запроса — в middleware `core/http`, здесь их нет.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from alimentgo.auth.deps import CurrentAccountId
from alimentgo.core.http.errors import ApiError
from alimentgo.reference.store import ReferenceStore

GUIDE_NOT_FOUND = "guide_not_found"
JSON_MEDIA_TYPE = "application/json"
PDF_MEDIA_TYPE = "application/pdf"

router = APIRouter(tags=["reference"])


def _references(request: Request) -> ReferenceStore:
    store: ReferenceStore = request.app.state.references
    return store


References = Annotated[ReferenceStore, Depends(_references)]


@router.get("/question-bank", response_class=Response)
async def get_question_bank(_: CurrentAccountId, references: References) -> Response:
    """Банк вопросов текущей версии целиком — байты файла спеки (D53, D74, D89)."""
    return Response(content=references.question_bank_json, media_type=JSON_MEDIA_TYPE)


@router.get("/guides/{guide_id}", response_class=Response)
async def get_guide_file(guide_id: str, references: References) -> Response:
    """Справочный PDF клиента без авторизации (D83). `guide_id` — ключ таблицы, не путь на диске."""
    content = references.guides.get(guide_id)
    if content is None:
        raise ApiError(404, GUIDE_NOT_FOUND, "Guide not found")
    return Response(content=content, media_type=PDF_MEDIA_TYPE)
