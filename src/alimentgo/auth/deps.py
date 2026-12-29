"""Зависимость FastAPI «текущий аккаунт» по Bearer: подпись и срок access-JWT плюс состояние аккаунта.

Аккаунт удалён, не подтверждён или его нет — `401` сразу, в том числе на другом устройстве после `deleteAccount`
(domain/auth.md §2). Статус читается своей короткой сессией, а не сессией запроса: иначе autobegin открыл бы
транзакцию до `async with session.begin()` в роутере.
"""

from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select

from alimentgo.auth.models import VERIFIED, Account
from alimentgo.auth.tokens import KeyRing, Unauthorized, verify_access_token
from alimentgo.core.config import Settings
from alimentgo.core.db.session import Database

_bearer = HTTPBearer(auto_error=False)


async def current_account_id(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> UUID:
    if credentials is None:
        raise Unauthorized()
    ring: KeyRing = request.app.state.key_ring
    settings: Settings = request.app.state.settings
    claims = verify_access_token(credentials.credentials, ring, leeway_sec=settings.jwt_leeway_sec)
    database: Database = request.app.state.database
    async with database.session() as session:
        status = await session.scalar(select(Account.status).where(Account.id == claims.account_id))
    if status != VERIFIED:
        raise Unauthorized()
    request.state.account_id = claims.account_id  # для лога запроса — только id
    return claims.account_id


CurrentAccountId = Annotated[UUID, Depends(current_account_id)]
