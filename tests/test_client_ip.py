"""IP клиента для лимитов: `X-Forwarded-For` — только от `FORWARDED_ALLOW_IPS`, IPv6 — сетью /64 (D99)."""

import httpx
import pytest

from alimentgo.main import create_app
from tests.conftest import make_settings
from tests.support import probe

XFF = {"X-Forwarded-For": "203.0.113.7"}


async def _key(jwt_keys: dict[str, str], client_ip: str, headers: dict[str, str], **settings: str) -> str:
    app = create_app(make_settings(jwt_keys, **settings), extra_routers=[probe.router])
    transport = httpx.ASGITransport(app=app, client=(client_ip, 50000))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/probe/ip", headers=headers)
    await app.state.database.dispose()
    return str(response.json()["key"])


async def test_forwarded_for_ignored_without_trusted_proxy(jwt_keys: dict[str, str]) -> None:
    """Без настройки XFF не разбирается даже с 127.0.0.1 — умолчание uvicorn выключено."""
    assert await _key(jwt_keys, "127.0.0.1", XFF) == "127.0.0.1"


async def test_forwarded_for_from_untrusted_address_ignored(jwt_keys: dict[str, str]) -> None:
    assert await _key(jwt_keys, "198.51.100.9", XFF, FORWARDED_ALLOW_IPS="172.17.0.1") == "198.51.100.9"


@pytest.mark.parametrize("trusted", ["172.17.0.1", "172.16.0.0/12"])
async def test_forwarded_for_from_trusted_proxy(jwt_keys: dict[str, str], trusted: str) -> None:
    assert await _key(jwt_keys, "172.17.0.1", XFF, FORWARDED_ALLOW_IPS=trusted) == "203.0.113.7"


async def test_ipv6_is_grouped_by_64(jwt_keys: dict[str, str]) -> None:
    first = await _key(jwt_keys, "2001:db8:1:2::1", {})
    second = await _key(jwt_keys, "2001:db8:1:2:ffff::9", {})
    assert first == second == "2001:db8:1:2::/64"
    assert await _key(jwt_keys, "2001:db8:1:3::1", {}) != first
