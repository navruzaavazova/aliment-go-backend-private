"""Версия контракта из `X-Contract-Version`: разбор и сравнение по числовым компонентам (`0.10` > `0.9`)."""

import re

_VERSION_RE = re.compile(r"\d+(?:\.\d+)*")

ContractVersion = tuple[int, ...]


def parse_contract_version(raw: str) -> ContractVersion | None:
    """`"0.2"` → `(0, 2)`; хвостовые нули не значимы (`0.2.0` == `0.2`). Не распознано — `None`."""
    value = raw.strip()
    if not _VERSION_RE.fullmatch(value):
        return None
    parts = [int(part) for part in value.split(".")]
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def is_supported(raw: str, minimum: ContractVersion) -> bool:
    """Нераспознанная версия не поддержана — `426` (D96)."""
    parsed = parse_contract_version(raw)
    return parsed is not None and parsed >= minimum
