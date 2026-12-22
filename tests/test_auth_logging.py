"""Логи входа без ПДн и секретов (domain/auth.md §6, nfr.md §2, запреты 2 и 8): ни почты, ни паролей, ни кода
из письма, ни токенов, ни ссылки сброса, ни IP; ни значений `x-pii`-полей `facts`, ни ответа q7_1."""

import json
from collections.abc import AsyncIterator
from urllib.parse import urlsplit

import httpx
import pytest
from fastapi import FastAPI

from alimentgo.core.config import Settings
from alimentgo.main import create_app
from tests.support import probe
from tests.support.clock import FakeClock
from tests.support.contract import assert_conforms_operation
from tests.support.facts_factory import FactsFactory
from tests.support.mail import FakeMailSender
from tests.support.paths import SPEC_DIR

pytestmark = pytest.mark.usefixtures("clean_database")

EMAIL = "piimark-login-4711@example.com"
PASSWORD = "PiiMarkPass-4711"
NEW_PASSWORD = "PiiMarkNewPass-4712"
WRONG_PASSWORD = "PiiMarkWrong-4713"
CLIENT_IP = "198.51.100.77"


@pytest.fixture
def logging_app(settings: Settings, clock: FakeClock, mail: FakeMailSender) -> FastAPI:
    return create_app(settings, extra_routers=[probe.router], clock=clock, mail_sender=mail)


@pytest.fixture
async def ip_client(logging_app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=logging_app, client=(CLIENT_IP, 40000))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    await logging_app.state.database.dispose()


async def _post(client: httpx.AsyncClient, path: str, operation: str, body: dict[str, str]) -> httpx.Response:
    response = await client.post("/api/v1" + path, json=body)
    assert_conforms_operation(response, operation)
    return response


async def test_auth_logs_have_no_pii(
    ip_client: httpx.AsyncClient, mail: FakeMailSender, clock: FakeClock, capfd: pytest.CaptureFixture[str]
) -> None:
    capfd.readouterr()
    secrets: list[str] = [EMAIL, PASSWORD, NEW_PASSWORD, WRONG_PASSWORD, CLIENT_IP]
    client = ip_client

    await _post(client, "/auth/register", "register", {"email": EMAIL, "password": PASSWORD})
    code = mail.last_code(EMAIL)
    await _post(client, "/auth/email/verify", "verifyEmail", {"email": EMAIL, "code": "000000"})
    pair = (await _post(client, "/auth/email/verify", "verifyEmail", {"email": EMAIL, "code": code})).json()
    await _post(client, "/auth/login", "login", {"email": EMAIL, "password": WRONG_PASSWORD})
    login = (await _post(client, "/auth/login", "login", {"email": EMAIL, "password": PASSWORD})).json()
    rotated = (await _post(client, "/auth/refresh", "refreshTokens", {"refresh_token": pair["refresh_token"]})).json()
    await _post(client, "/auth/refresh", "refreshTokens", {"refresh_token": pair["refresh_token"]})  # повтор
    await _post(client, "/auth/logout", "logout", {"refresh_token": login["refresh_token"]})

    await _post(client, "/auth/password/reset", "requestPasswordReset", {"email": EMAIL})
    url = urlsplit(mail.last_reset_url(EMAIL))
    token = url.query.removeprefix("token=")
    await client.get(f"{url.path}?{url.query}")
    form = {"token": token, "password": "short"}
    await client.post(url.path, data=form)
    await client.post(url.path, data={"token": token, "password": NEW_PASSWORD})

    mail.fail = True
    await _post(client, "/auth/email/resend", "resendEmailCode", {"email": "piimark-other-4714@example.com"})
    await _post(client, "/auth/register", "register", {"email": "piimark-fail-4715@example.com", "password": PASSWORD})
    mail.fail = False

    fresh = (await _post(client, "/auth/login", "login", {"email": EMAIL, "password": NEW_PASSWORD})).json()
    headers = {"Authorization": f"Bearer {fresh['access_token']}"}
    assert (await client.get("/api/v1/me", headers=headers)).status_code == 200
    await client.post("/api/v1/me/delete", json={"password": WRONG_PASSWORD}, headers=headers)
    assert (await client.post("/api/v1/me/delete", json={"password": NEW_PASSWORD}, headers=headers)).status_code == 204

    secrets += [code, token, "piimark-other-4714", "piimark-fail-4715", "piimark-login-4711"]
    for pair_ in (pair, login, rotated, fresh):
        secrets += [pair_["access_token"], pair_["refresh_token"]]

    captured = capfd.readouterr().out
    events = [json.loads(line) for line in captured.splitlines() if line.startswith("{")]
    assert len([e for e in events if e["event"] == "request"]) >= 18
    assert {"account_deleted", "password_reset", "refresh_reuse_chain_revoked"} <= {e["event"] for e in events}
    leaked = [value for value in secrets if value in captured]
    assert not leaked, f"в логе: {leaked}"
    assert "@example.com" not in captured
    assert not [e for e in events if "facts" in e]
    # Маркеры `facts` и ответа q7_1 в логах входа не появляются (DoD: новое логирование).
    markers = [m for sample in FactsFactory(SPEC_DIR / "contract").build_all() for m in sample.markers]
    assert not [m for m in markers if m in captured]
