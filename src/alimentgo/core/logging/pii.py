"""Фильтр ПДн для логов и трекера ошибок (nfr.md §1–2, запреты 2 и 8).

Источник правды — `x-pii` в `contract/facts.schema.json`. Сверх схемы закрыты все ответы в
`situation.clarifications[].answer`: ответ `text` q7_1 — ПДн, хотя до контракта 0.3 помечен `x-pii: false`
(D93, followups §36); тип вопроса без банка не узнать, а лишнее скрытие в логе безопасно.

Фильтр работает по allowlist: остаётся только лист, явно помеченный `x-pii: false`. Помеченное `true`,
неизвестное схеме и непомеченное — `"[pii]"`.
"""

import hashlib
import hmac
import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REDACTED = "[pii]"
CLARIFICATION_ANSWER = "situation.clarifications[].answer"

Json = Any


def _resolve_local(schema: Mapping[str, Json], root: Mapping[str, Json]) -> Mapping[str, Json]:
    ref = schema.get("$ref")
    if isinstance(ref, str) and ref.startswith("#/"):
        node: Json = root
        for part in ref[2:].split("/"):
            node = node[part.replace("~1", "/").replace("~0", "~")]
        return {**node, **{k: v for k, v in schema.items() if k != "$ref"}}
    return schema


def _collect_marks(
    schema: Mapping[str, Json],
    root: Mapping[str, Json],
    path: str,
    marks: dict[str, bool],
    seen: frozenset[str],
) -> None:
    ref = schema.get("$ref")
    if isinstance(ref, str) and ref.startswith("#/"):
        if ref in seen:
            return
        seen = seen | {ref}
    node = _resolve_local(schema, root)
    if "x-pii" in node:
        # Пометка поля сильнее пометки типа, на который оно ссылается: true в любом месте — true.
        marks[path] = marks.get(path, False) or bool(node["x-pii"])
    for key in ("oneOf", "anyOf", "allOf"):
        for branch in node.get(key, ()):
            _collect_marks(branch, root, path, marks, seen)
    for name, sub in (node.get("properties") or {}).items():
        _collect_marks(sub, root, f"{path}.{name}" if path else name, marks, seen)
    items = node.get("items")
    if isinstance(items, Mapping):
        _collect_marks(items, root, f"{path}[]", marks, seen)


@dataclass(frozen=True, slots=True)
class PiiRedactor:
    marks: Mapping[str, bool]

    @classmethod
    def from_schema(cls, facts_schema: Path) -> PiiRedactor:
        root = json.loads(facts_schema.read_text(encoding="utf-8"))
        marks: dict[str, bool] = {}
        _collect_marks(root, root, "", marks, frozenset())
        return cls(marks)

    def redact(self, facts: Json) -> Json:
        return self._walk(facts, "")

    def _walk(self, value: Json, path: str) -> Json:
        if path == CLARIFICATION_ANSWER or self.marks.get(path) is True:
            return REDACTED
        if isinstance(value, Mapping):
            return {key: self._walk(sub, f"{path}.{key}" if path else str(key)) for key, sub in value.items()}
        if isinstance(value, list):
            return [self._walk(item, f"{path}[]") for item in value]
        if value is None or self.marks.get(path) is False:
            return value
        return REDACTED


def email_ref(email: str, key: bytes) -> str:
    """Почта в логах — только так: HMAC-SHA256 нормализованной почты (D92 п. 2)."""
    normalized = email.strip().casefold().encode("utf-8")
    return hmac.new(key, normalized, hashlib.sha256).hexdigest()[:32]
