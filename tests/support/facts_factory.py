"""Синтетические `facts`, где заполнено каждое поле с `x-pii` — уникальным маркером.

Экземпляр строится из `contract/facts.schema.json`, а не лежит фикстурой: новое поле с `x-pii` попадает в тест
логов само. Результат проверяется схемой — генератор, который строит невалидные `facts`, роняет тест.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

from alimentgo.core.logging.pii import CLARIFICATION_ANSWER, PiiRedactor

PATTERN_SAMPLES: Mapping[str, str] = {
    "^[0-9]{4}-(0[1-9]|1[0-2])$": "2026-03",
    "^q[0-9]+_[0-9]+$": "q7_1",  # ответ q7_1 — свободный текст, ПДн (nfr.md §1)
    "^[a-z][a-z0-9_]*$": "synthetic_key",
    "^(req|pet|complaint|claim|notice)_[a-z0-9_]+$": "req_synthetic",  # TemplateId
}
DIGITS_14 = "^\\d{14}$"
PII_DATE_BASE = date(1901, 1, 1)  # ПДн-даты — вне диапазона несекретных дат фикстуры


@dataclass
class FactsSample:
    facts: dict[str, Any]
    markers: list[str]
    visited: set[str] = field(default_factory=set)
    skipped: set[str] = field(default_factory=set)


class FactsFactory:
    def __init__(self, contract_dir: Path) -> None:
        self.contract_dir = contract_dir
        self.root = self._load("facts.schema.json")
        self.marks = PiiRedactor.from_schema(contract_dir / "facts.schema.json").marks
        self._counter = 0

    def _load(self, name: str) -> dict[str, Any]:
        data: dict[str, Any] = json.loads((self.contract_dir / name).read_text(encoding="utf-8"))
        return data

    def _resolve(self, schema: Mapping[str, Any], doc: Mapping[str, Any]) -> tuple[dict[str, Any], Mapping[str, Any]]:
        ref = schema.get("$ref")
        if not isinstance(ref, str):
            return dict(schema), doc
        file_part, _, pointer = ref.partition("#")
        target_doc = self._load(file_part) if file_part else doc
        node: Any = target_doc
        for part in pointer.lstrip("/").split("/") if pointer else ():
            node = node[part]
        merged = {**node, **{k: v for k, v in schema.items() if k != "$ref"}}
        return self._resolve(merged, target_doc) if "$ref" in node else (merged, target_doc)

    def _is_pii(self, path: str) -> bool:
        """Лист — ПДн, если помечен он сам или любой предок (массив `x-pii: true` — все его элементы)."""
        if path == CLARIFICATION_ANSWER or path.startswith(f"{CLARIFICATION_ANSWER}."):
            return True
        parts = path.split(".")
        for end in range(1, len(parts) + 1):
            prefix = ".".join(parts[:end])
            if self.marks.get(prefix) is True or self.marks.get(prefix.removesuffix("[]")) is True:
                return True
        return False

    def _next(self) -> int:
        self._counter += 1
        return self._counter

    def build(self) -> FactsSample:
        sample = FactsSample(facts={}, markers=[])
        facts = self._gen(self.root, self.root, "", sample)
        assert isinstance(facts, dict)
        sample.facts = facts
        return sample

    def _gen(self, schema: Mapping[str, Any], doc: Mapping[str, Any], path: str, sample: FactsSample) -> Any:
        node, doc = self._resolve(schema, doc)
        if path:
            sample.visited.add(path)
        if "const" in node:
            return node["const"]
        if "enum" in node:
            return next(value for value in node["enum"] if value is not None)
        for key in ("oneOf", "anyOf"):
            if key in node:
                branches = node[key]
                chosen = next(b for b in branches if self._resolve(b, doc)[0].get("type") != "null")
                for branch in branches:
                    if branch is not chosen:
                        self._mark_skipped(branch, doc, path, sample)
                return self._gen(chosen, doc, path, sample)
        kind = node.get("type")
        if isinstance(kind, list):
            kind = next(k for k in kind if k != "null")
        if kind == "object" or "properties" in node:
            return {
                name: self._gen(sub, doc, f"{path}.{name}" if path else name, sample)
                for name, sub in (node.get("properties") or {}).items()
            }
        if kind == "array":
            count = max(1, int(node.get("minItems", 1)))
            return [self._gen(node["items"], doc, f"{path}[]", sample) for _ in range(count)]
        if kind == "string":
            return self._string(node, path, sample)
        if kind in ("number", "integer"):
            value = max(int(node.get("minimum", 1)), 1)
            if self._is_pii(path):
                value = 9_000_000 + self._next()
                sample.markers.append(str(value))
            return value
        if kind == "boolean":
            return True
        raise AssertionError(f"генератор не знает схему по пути {path!r}: {sorted(node)}")

    def _string(self, node: Mapping[str, Any], path: str, sample: FactsSample) -> str:
        pii = self._is_pii(path)
        fmt, pattern = node.get("format"), node.get("pattern")
        if fmt == "date":
            if not pii:
                return "2026-01-15"
            value = (PII_DATE_BASE + timedelta(days=self._next())).isoformat()
        elif fmt == "uuid":
            return str(UUID(int=self._next()))
        elif pattern == DIGITS_14:
            value = f"9{self._next():013d}"
        elif pattern is not None:
            if pattern not in PATTERN_SAMPLES:
                raise AssertionError(f"генератор не знает паттерн {pattern!r} ({path})")
            return PATTERN_SAMPLES[pattern]
        elif not pii:
            return "synthetic"
        else:
            value = f"piimark{self._next():04d}"
        if pii:
            sample.markers.append(value)
        return value[: node["maxLength"]] if "maxLength" in node else value

    def _mark_skipped(self, branch: Mapping[str, Any], doc: Mapping[str, Any], path: str, sample: FactsSample) -> None:
        """Пути внутри невыбранной ветки `oneOf` — для проверки покрытия."""
        node, doc = self._resolve(branch, doc)
        sample.skipped.add(path)
        for name, sub in (node.get("properties") or {}).items():
            self._mark_skipped(sub, doc, f"{path}.{name}", sample)
        if isinstance(node.get("items"), Mapping):
            self._mark_skipped(node["items"], doc, f"{path}[]", sample)
        for key in ("oneOf", "anyOf"):
            for sub in node.get(key, ()):
                self._mark_skipped(sub, doc, path, sample)
