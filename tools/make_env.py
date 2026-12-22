"""Создаёт локальный `.env` из `.env.example` со случайными ключами. Существующий `.env` не трогает."""

import base64
import json
import secrets
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def main() -> None:
    target = REPO / ".env"
    if target.exists():
        print(".env уже есть — не трогаю")
        return
    kid = "local-1"
    generated = {
        # JSON — в одинарных кавычках: без них парсер .env в uv (--env-file) пропускает весь файл;
        # compose кавычки снимает.
        "JWT_KEYS": "'" + json.dumps({kid: base64.b64encode(secrets.token_bytes(32)).decode()}) + "'",
        "JWT_SIGNING_KID": kid,
        "LOG_HASH_KEY": secrets.token_hex(32),
        "AUTH_HMAC_KEY": secrets.token_hex(32),
    }
    lines = []
    for line in (REPO / ".env.example").read_text(encoding="utf-8").splitlines():
        name = line.split("=", 1)[0]
        lines.append(f"{name}={generated[name]}" if name in generated and not line.startswith("#") else line)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(".env создан")


if __name__ == "__main__":
    main()
