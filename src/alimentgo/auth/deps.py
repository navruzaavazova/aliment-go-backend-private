"""Зависимость FastAPI «текущий аккаунт» по Bearer. Состояние аккаунта (удалён — `401`) добавляет B2."""

from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from alimentgo.auth.tokens import KeyRing, Unauthorized, verify_access_token
from alimentgo.core.config import Settings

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
    request.state.account_id = claims.account_id  # для лога запроса — только id
    return claims.account_id


CurrentAccountId = Annotated[UUID, Depends(current_account_id)]
