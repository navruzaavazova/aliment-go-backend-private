"""Подключение к PostgreSQL (D96): SQLAlchemy 2 async + psycopg 3. Сессия — одна на запрос."""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from alimentgo.core.config import Settings


class DatabaseNotConfiguredError(RuntimeError):
    """`DATABASE_URL` не задан, а операция обращается к БД."""


@dataclass(slots=True)
class Database:
    engine: AsyncEngine | None
    sessions: async_sessionmaker[AsyncSession] | None

    @classmethod
    def from_settings(cls, settings: Settings) -> Database:
        if settings.database_url is None:
            return cls(None, None)
        # Параметры запроса не попадают в текст исключений SQLAlchemy (`[parameters: …]`): в них ПДн (nfr.md §2).
        engine = create_async_engine(settings.database_url.get_secret_value(), pool_pre_ping=True, hide_parameters=True)
        return cls(engine, async_sessionmaker(engine, expire_on_commit=False))

    def session(self) -> AsyncSession:
        if self.sessions is None:
            raise DatabaseNotConfiguredError("DATABASE_URL не задан")
        return self.sessions()

    async def dispose(self) -> None:
        if self.engine is not None:
            await self.engine.dispose()


async def _request_session(request: Request) -> AsyncIterator[AsyncSession]:
    database: Database = request.app.state.database
    async with database.session() as session:
        yield session


DbSession = Annotated[AsyncSession, Depends(_request_session)]
