"""Операции auth с настоящим `SmtpMailSender` и мини-SMTP: адреса с не-ASCII (ревью AG-0061).

Любой сбой сборки или отправки письма — `503 mail_unavailable` по договору, а не `500`; аккаунт и коды не тронуты
(domain/auth.md §3, `register` п. 5). Домен `.рф` уходит в IDNA и работает. Нужен PostgreSQL.
"""

from collections.abc import AsyncIterator

import httpx
import pytest

from alimentgo.core.mail import SmtpMailSender
from tests.support.smtp import FakeSmtpServer, running_smtp_server, smtp_sender
from tests.test_auth_api import PASSWORD, _db, call, detail

pytestmark = pytest.mark.usefixtures("clean_database")


@pytest.fixture
async def smtp_server() -> AsyncIterator[FakeSmtpServer]:
    async with running_smtp_server() as fake:
        yield fake


@pytest.fixture
def mail(smtp_server: FakeSmtpServer) -> SmtpMailSender:
    """Подменяет фейк порта из conftest: приложение шлёт по SMTP."""
    return smtp_sender(smtp_server.port, timeout_sec=2)


async def test_cyrillic_local_part_is_503_and_changes_nothing(
    client: httpx.AsyncClient, smtp_server: FakeSmtpServer, clean_database: str
) -> None:
    email = "пользователь@example.com"
    response = await call(client, "/auth/register", {"email": email, "password": PASSWORD})
    assert response.status_code == 503
    assert detail(response)["code"] == "mail_unavailable"
    assert _db(clean_database, "SELECT id FROM accounts") == []
    assert _db(clean_database, "SELECT account_id FROM email_codes") == []
    assert smtp_server.connections == 0
    # Аккаунта нет: вход — как с неизвестной почтой.
    assert (await call(client, "/auth/login", {"email": email, "password": PASSWORD})).status_code == 400


async def test_idn_domain_registers_and_verifies(client: httpx.AsyncClient, smtp_server: FakeSmtpServer) -> None:
    email = "user@пример.рф"
    assert (await call(client, "/auth/register", {"email": email, "password": PASSWORD})).status_code == 202
    assert smtp_server.rcpt == ["user@xn--e1afmkfd.xn--p1ai"]
    assert smtp_server.message()["To"] == "user@xn--e1afmkfd.xn--p1ai"
    verified = await call(client, "/auth/email/verify", {"email": email, "code": smtp_server.last_code()})
    assert verified.status_code == 200
    me = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {verified.json()['access_token']}"})
    assert me.json()["email"] == email  # в БД — как ввели, IDNA — только при отправке
