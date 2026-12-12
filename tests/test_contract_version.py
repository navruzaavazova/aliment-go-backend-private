"""`X-Contract-Version` и `426` (D70, D90 п. 5, D92 п. 6, D96)."""

import httpx
import pytest

from alimentgo.core.contract_version import is_supported, parse_contract_version
from tests.support.contract import assert_conforms_response


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("0.2", (0, 2)), ("0.2.0", (0, 2)), (" 1.10 ", (1, 10)), ("0", (0,)), ("abc", None), ("", None), ("0.", None)],
)
def test_parse(raw: str, expected: tuple[int, ...] | None) -> None:
    assert parse_contract_version(raw) == expected


def test_numeric_comparison() -> None:
    assert is_supported("0.10", (0, 9))
    assert not is_supported("0.9", (0, 10))
    assert is_supported("0.2.0", (0, 2))
    assert not is_supported("garbage", (0, 1))


async def _assert_upgrade_required(response: httpx.Response) -> None:
    assert response.status_code == 426
    assert response.json()["detail"]["code"] == "upgrade_required"
    assert_conforms_response(response, "UpgradeRequired")


async def test_no_header_is_served(client: httpx.AsyncClient) -> None:
    response = await client.get("/probe/ok")
    assert response.status_code == 200


@pytest.mark.parametrize("version", ["0.2", "0.2.0", "0.3", "1.0", "0.10"])
async def test_supported_version_is_served(client: httpx.AsyncClient, version: str) -> None:
    response = await client.get("/probe/ok", headers={"X-Contract-Version": version})
    assert response.status_code == 200


@pytest.mark.parametrize("version", ["0.1", "0.1.9", "0", "abc", "", "0.2-beta", "v0.2"])
async def test_unsupported_or_unparseable_version_is_426(client: httpx.AsyncClient, version: str) -> None:
    await _assert_upgrade_required(await client.get("/probe/ok", headers={"X-Contract-Version": version}))


async def test_426_before_auth(client: httpx.AsyncClient) -> None:
    """Без токена на защищённом пути — `426`, а не `401`: проверка версии раньше авторизации."""
    await _assert_upgrade_required(await client.get("/probe/me", headers={"X-Contract-Version": "0.1"}))


async def test_426_before_routing(client: httpx.AsyncClient) -> None:
    await _assert_upgrade_required(await client.get("/no/such/path", headers={"X-Contract-Version": "0.1"}))


async def test_healthz_is_exempt(client: httpx.AsyncClient) -> None:
    response = await client.get("/healthz", headers={"X-Contract-Version": "0.1"})
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
