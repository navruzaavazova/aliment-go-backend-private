"""Сборка приложения: сквозные правила, логи, БД. Операции эпиков подключаются своими роутерами."""

from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from alimentgo.auth.passwords import PasswordHasher
from alimentgo.auth.router import router as auth_router
from alimentgo.auth.service import AuthService
from alimentgo.auth.tokens import KeyRing
from alimentgo.auth.web.router import router as reset_page_router
from alimentgo.cases.facts import FactsSchema
from alimentgo.cases.router import router as cases_router
from alimentgo.cases.service import CaseService
from alimentgo.contract.schemas import ContractSchemas
from alimentgo.core.clock import Clock, utcnow
from alimentgo.core.config import Settings
from alimentgo.core.contract_version import parse_contract_version
from alimentgo.core.db.session import Database
from alimentgo.core.http.client_ip import install_proxy_headers
from alimentgo.core.http.errors import install_error_handlers
from alimentgo.core.http.middleware import (
    CatchAllMiddleware,
    ContractVersionMiddleware,
    DateHeaderMiddleware,
    RequestLogMiddleware,
)
from alimentgo.core.idempotency import IdempotencyStore
from alimentgo.core.logging.pii import PiiRedactor
from alimentgo.core.logging.setup import configure_logging
from alimentgo.core.mail import MailSender, SmtpMailSender, UnconfiguredMailSender
from alimentgo.core.rate_limit import RateLimiter
from alimentgo.reference.router import router as reference_router
from alimentgo.reference.store import ReferenceStore

API_PREFIX = "/api/v1"


def create_app(
    settings: Settings | None = None,
    *,
    extra_routers: Iterable[APIRouter] = (),
    clock: Clock | None = None,
    mail_sender: MailSender | None = None,
) -> FastAPI:
    """`clock` и `mail_sender` — подмены в тестах; по умолчанию — `utcnow` и SMTP из настроек."""
    settings = settings or Settings()  # значения — из окружения
    spec = settings.spec  # нет spec/ — громкое падение при старте
    configure_logging(settings.log_level, PiiRedactor.from_schema(spec.facts_schema))
    # Справочники — до сборки приложения: невалидный файл спеки роняет старт, а не запрос клиента (D60).
    schemas = ContractSchemas.load(spec)
    references = ReferenceStore.load(spec, schemas)
    facts_schema = FactsSchema.load(spec, schemas)

    database = Database.from_settings(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await database.dispose()

    is_local = settings.env == "local"
    # Схема, которую строит фреймворк, — справка, не контракт (D87): наружу только локально.
    app = FastAPI(
        title="Alimentgo API",
        lifespan=lifespan,
        docs_url="/docs" if is_local else None,
        redoc_url=None,
        openapi_url="/openapi.json" if is_local else None,
    )
    app.state.settings = settings
    app.state.database = database
    app.state.key_ring = KeyRing.from_json(settings.jwt_keys.get_secret_value())
    app.state.clock = clock or utcnow
    app.state.idempotency = IdempotencyStore.from_settings(settings, now=app.state.clock)
    app.state.passwords = PasswordHasher()
    app.state.rate_limiter = RateLimiter()
    app.state.mail = mail_sender or (
        SmtpMailSender.from_settings(settings)
        if settings.smtp_host and settings.mail_from
        else UnconfiguredMailSender()
    )
    app.state.auth = AuthService(
        settings=settings,
        passwords=app.state.passwords,
        limiter=app.state.rate_limiter,
        mail=app.state.mail,
        key_ring=app.state.key_ring,
    )
    app.state.references = references
    app.state.cases = CaseService(facts_schema=facts_schema, idempotency=app.state.idempotency)

    install_error_handlers(app)
    minimum = parse_contract_version(settings.min_contract_version)
    assert minimum is not None  # noqa: S101 — проверено валидатором Settings
    # add_middleware оборачивает снаружи: последний добавленный — самый внешний.
    app.add_middleware(CatchAllMiddleware)
    app.add_middleware(ContractVersionMiddleware, minimum=minimum)
    app.add_middleware(RequestLogMiddleware)
    app.add_middleware(DateHeaderMiddleware)
    install_proxy_headers(app, settings.forwarded_allow_ips_list)  # самый внешний: IP клиента — до всех слоёв

    @app.get("/healthz", include_in_schema=False)
    async def healthz() -> dict[str, str]:
        """Служебная проверка живости для деплоя (D96): вне договора, без авторизации и БД."""
        return {"status": "ok"}

    app.include_router(auth_router, prefix=API_PREFIX)
    app.include_router(reference_router, prefix=API_PREFIX)
    app.include_router(cases_router, prefix=API_PREFIX)
    app.include_router(reset_page_router)  # веб-страница нового пароля — вне /api/v1 и договора приложения
    for router in extra_routers:
        app.include_router(router)
    return app
