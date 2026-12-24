"""Девять операций `auth` и `account` (domain/auth.md §3). Тела и ответы — модели кодогена (D87).

Сквозные правила — `426`, `Date`, формат ошибки, `422` без значений, лог запроса — в middleware и обработчиках
`core/http`. Почта нормализуется в сервисе, а не в модели.
"""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from pydantic import ValidationError

from alimentgo.auth.deps import CurrentAccountId
from alimentgo.auth.errors import RefreshInvalid
from alimentgo.auth.service import AuthService
from alimentgo.contract import models
from alimentgo.core.clock import AppClock
from alimentgo.core.db.session import DbSession
from alimentgo.core.http.client_ip import client_ip_key

router = APIRouter()


def _service(request: Request) -> AuthService:
    service: AuthService = request.app.state.auth
    return service


Auth = Annotated[AuthService, Depends(_service)]


@router.post("/auth/register", status_code=202, tags=["auth"])
async def register(
    body: models.RegisterRequest, request: Request, session: DbSession, auth: Auth, clock: AppClock
) -> models.EmailSent:
    return await auth.register(
        session, email=str(body.email), password=body.password, ip=client_ip_key(request), now=clock()
    )


@router.post("/auth/email/verify", tags=["auth"])
async def verify_email(
    body: models.VerifyEmailRequest, session: DbSession, auth: Auth, clock: AppClock
) -> models.TokenPair:
    return await auth.verify_email(session, email=str(body.email), code=body.code, now=clock())


@router.post("/auth/email/resend", status_code=202, tags=["auth"])
async def resend_email_code(
    body: models.EmailRequest, request: Request, session: DbSession, auth: Auth, clock: AppClock
) -> models.EmailSent:
    return await auth.resend_email_code(session, email=str(body.email), ip=client_ip_key(request), now=clock())


@router.post("/auth/login", tags=["auth"])
async def login(
    body: models.LoginRequest, request: Request, session: DbSession, auth: Auth, clock: AppClock
) -> models.TokenPair:
    return await auth.login(
        session, email=str(body.email), password=body.password, ip=client_ip_key(request), now=clock()
    )


@router.post("/auth/password/reset", status_code=202, tags=["auth"])
async def request_password_reset(
    body: models.EmailRequest, request: Request, session: DbSession, auth: Auth, clock: AppClock
) -> models.EmailSent:
    return await auth.request_password_reset(session, email=str(body.email), ip=client_ip_key(request), now=clock())


async def _refresh_token(request: Request) -> str | None:
    """Тело `refreshTokens` и `logout`, разобранное без `422`: у этих операций в договоре его нет.

    Битый JSON или тело не по схеме — `None`: refresh отвечает `401 refresh_invalid`, logout — `204`
    (`openapi.yaml`, `domain/auth.md` §3).
    """
    try:
        return models.RefreshTokenRequest.model_validate_json(await request.body()).refresh_token
    except ValidationError:
        return None


RefreshToken = Annotated[str | None, Depends(_refresh_token)]
# Тело читается вручную, поэтому в схему фреймворка (справка, D87) оно возвращается явно.
_REFRESH_BODY = {
    "requestBody": {
        "required": True,
        "content": {"application/json": {"schema": models.RefreshTokenRequest.model_json_schema()}},
    }
}


@router.post("/auth/refresh", tags=["auth"], openapi_extra=_REFRESH_BODY)
async def refresh_tokens(
    refresh_token: RefreshToken, session: DbSession, auth: Auth, clock: AppClock
) -> models.TokenPair:
    if refresh_token is None:
        raise RefreshInvalid()
    return await auth.refresh(session, refresh_token=refresh_token, now=clock())


@router.post("/auth/logout", status_code=204, response_class=Response, tags=["auth"], openapi_extra=_REFRESH_BODY)
async def logout(refresh_token: RefreshToken, session: DbSession, auth: Auth, clock: AppClock) -> Response:
    if refresh_token is not None:
        await auth.logout(session, refresh_token=refresh_token, now=clock())
    return Response(status_code=204)


@router.get("/me", tags=["account"])
async def get_account(account_id: CurrentAccountId, session: DbSession, auth: Auth) -> models.Account:
    return await auth.get_account(session, account_id)


@router.post("/me/delete", status_code=204, response_class=Response, tags=["account"])
async def delete_account(
    body: models.DeleteAccountRequest,
    account_id: CurrentAccountId,
    session: DbSession,
    auth: Auth,
    clock: AppClock,
    background: BackgroundTasks,
) -> Response:
    mail = await auth.delete(session, account_id=account_id, password=body.password, now=clock())
    background.add_task(auth.send_deleted_mail, mail)  # после ответа: сбой почты `204` не меняет
    return Response(status_code=204)
