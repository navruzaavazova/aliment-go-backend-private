"""IP клиента за обратным прокси — для лимитов по адресу (D99). В логи IP не пишется.

`X-Forwarded-For` разбирает `ProxyHeadersMiddleware` uvicorn, но только от адресов `FORWARDED_ALLOW_IPS`. Флаг
`--proxy-headers` uvicorn не годится: его умолчание — доверять `127.0.0.1`, а за публикацией порта Docker прокси
приходит с адреса шлюза моста — забытый флаг молча свёл бы всех пользователей в одну корзину лимита. Поэтому в образе
`--no-proxy-headers`, а доверие — настройкой, обязательной на стенде.
"""

import ipaddress

from fastapi import FastAPI, Request
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

UNKNOWN_CLIENT = "unknown"
IPV6_PREFIX = 64  # абонент IPv6 обычно получает целую /64 — адреса внутри неё не различаем


def install_proxy_headers(app: FastAPI, trusted: list[str]) -> None:
    """Самым внешним слоем: зовите последним `add_middleware`. Пустой список — XFF не разбирается вовсе."""
    if trusted:
        app.add_middleware(ProxyHeadersMiddleware, trusted_hosts=trusted)


def client_ip_key(request: Request) -> str:
    """Корзина лимита: IPv4 целиком, IPv6 — сеть `/64`, нет адреса — `unknown`."""
    host = request.client.host if request.client else None
    if not host:
        return UNKNOWN_CLIENT
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return UNKNOWN_CLIENT
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped is not None:
            return str(address.ipv4_mapped)
        return str(ipaddress.IPv6Network((address, IPV6_PREFIX), strict=False))
    return str(address)
