"""Синтетические `facts`, где заполнено каждое поле с `x-pii` — уникальным маркером.

Экземпляры строятся из `contract/facts.schema.json`, а не лежат фикстурой: новое поле с `x-pii` попадает в тест
логов само. Каждый результат проверяется схемой — генератор, который строит невалидные `facts`, роняет тест.

Фабрика не берёт ничего из `PiiRedactor`: эталон путей с ПДн (`pii_paths`) — собственный обход схемы, иначе тест
фильтра проверял бы фильтр им же самим. Сэмплов несколько: каждая не-`null` ветка каждого `oneOf`/`anyOf`, вложенные
тоже, выбрана хотя бы в одном (раскрытия `FollowUpAnswer` с `text`, все формы ответа q7_1).
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

from alimentgo.core.logging.pii import CLARIFICATION_ANSWER

PATTERN_SAMPLES: Mapping[str, str] = {
    "^[0-9]{4}-(0[1-9]|1[0-2])$": "2026-03",
    "^q[0-9]+_[0-9]+$": "q7_1",  # ответ q7_1 — свободный текст, ПДн (nfr.md §1)
    "^[a-z][a-z0-9_]*$": "synthetic_key",
    "^(req|pet|complaint|claim|notice)_[a-z0-9_]+$": "req_synthetic",  # TemplateId
}
DIGITS_14 = "^\\d{14}$"
PII_DATE_BASE = date(1901, 1, 1)  # ПДн-даты — вне диапазона несекретных дат фикстуры
MAP_KEY = "synthetic_field"  # ключ объекта-словаря (ответ `fields`)

# Место `oneOf`/`anyOf`: путь в `facts` и сам список веток (одно `$defs` встречается на разных путях).
Location = tuple[str, int]


@dataclass
class FactsSample:
    facts: dict[str, Any]
    markers: list[str]
    filled: set[str] = field(default_factory=set)  # пути, куда записан маркер


def _child(path: str, name: str) -> str:
    return f"{path}.{name}" if path else name


class FactsFactory:
    def __init__(self, contract_dir: Path) -> None:
        self.contract_dir = contract_dir
        self.root_doc = "facts.schema.json"
        self._docs: dict[str, dict[str, Any]] = {}
        self._counter = 0
        self.pii_paths = self._collect_pii_paths()

    # --- схема -----------------------------------------------------------------------------------------------------

    def _doc(self, name: str) -> dict[str, Any]:
        if name not in self._docs:
            self._docs[name] = json.loads((self.contract_dir / name).read_text(encoding="utf-8"))
        return self._docs[name]

    def _resolve(self, schema: Mapping[str, Any], doc: str) -> tuple[dict[str, Any], str, list[bool]]:
        """Узел после цепочки `$ref`, его документ и `x-pii` всех звеньев (место ссылки и цели)."""
        marks: list[bool] = []
        node = dict(schema)
        while True:
            if "x-pii" in node:
                marks.append(bool(node["x-pii"]))
            ref = node.get("$ref")
            if not isinstance(ref, str):
                return node, doc, marks
            file_part, _, pointer = ref.partition("#")
            doc = file_part or doc
            target: Any = self._doc(doc)
            for part in pointer.lstrip("/").split("/") if pointer else ():
                target = target[part]
            node = {**target, **{k: v for k, v in node.items() if k not in ("$ref", "x-pii")}}

    def _collect_pii_paths(self) -> frozenset[str]:
        """Эталон: пути, где `x-pii: true` у поля, у цели `$ref` или у ветки на том же пути; плюс ответ q7_1."""
        found: set[str] = {CLARIFICATION_ANSWER}

        def walk(schema: Mapping[str, Any], doc: str, path: str, inherited: bool) -> None:
            node, doc, marks = self._resolve(schema, doc)
            if inherited or any(marks):
                found.add(path)
                return
            for key in ("oneOf", "anyOf", "allOf"):
                for branch in node.get(key, ()):
                    walk(branch, doc, path, False)
            for name, sub in (node.get("properties") or {}).items():
                walk(sub, doc, _child(path, name), False)
            if isinstance(node.get("items"), Mapping):
                walk(node["items"], doc, f"{path}[]", False)
            if isinstance(node.get("additionalProperties"), Mapping):
                walk(node["additionalProperties"], doc, _child(path, MAP_KEY), False)

        walk(self._doc(self.root_doc), self.root_doc, "", False)
        return frozenset(found)

    def is_pii(self, path: str) -> bool:
        """Лист — ПДн, если в эталоне он сам или любой предок (`a.b[]` — предок `a.b[].c`, `a.b` — предок `a.b[]`)."""
        return any(path == p or path.startswith((f"{p}.", f"{p}[]")) for p in self.pii_paths)

    # --- сэмплы ----------------------------------------------------------------------------------------------------

    def build_all(self) -> list[FactsSample]:
        """Первый сэмпл — первые ветки везде; далее по сэмплу на каждую другую ветку каждого места выбора."""
        samples: list[FactsSample] = []
        queue: list[dict[Location, int]] = [{}]
        known: set[Location] = set()
        while queue:
            choices = queue.pop(0)
            sample, locations = self._build(choices)
            samples.append(sample)
            for location, count in locations.items():
                if location not in known:
                    known.add(location)
                    queue.extend({**choices, location: index} for index in range(1, count))
        return samples

    def _build(self, choices: Mapping[Location, int]) -> tuple[FactsSample, dict[Location, int]]:
        sample = FactsSample(facts={}, markers=[])
        locations: dict[Location, int] = {}
        facts = self._gen(self._doc(self.root_doc), self.root_doc, "", sample, choices, locations)
        assert isinstance(facts, dict)
        sample.facts = facts
        return sample, locations

    def _next(self) -> int:
        self._counter += 1
        return self._counter

    def _gen(
        self,
        schema: Mapping[str, Any],
        doc: str,
        path: str,
        sample: FactsSample,
        choices: Mapping[Location, int],
        locations: dict[Location, int],
    ) -> Any:
        node, doc, _ = self._resolve(schema, doc)
        if "const" in node:
            return node["const"]
        if "enum" in node:
            return next(value for value in node["enum"] if value is not None)
        for key in ("oneOf", "anyOf"):
            if key in node:
                branches = [b for b in node[key] if self._resolve(b, doc)[0].get("type") != "null"]
                location = (path, id(node[key]))
                locations[location] = len(branches)
                chosen = branches[choices.get(location, 0)]
                return self._gen(chosen, doc, path, sample, choices, locations)
        kind = node.get("type")
        if isinstance(kind, list):
            kind = next(k for k in kind if k != "null")
        if kind == "object" or "properties" in node:
            result = {
                name: self._gen(sub, doc, _child(path, name), sample, choices, locations)
                for name, sub in (node.get("properties") or {}).items()
            }
            extra = node.get("additionalProperties")
            if isinstance(extra, Mapping) and len(result) < int(node.get("minProperties", 0)):
                result[MAP_KEY] = self._gen(extra, doc, _child(path, MAP_KEY), sample, choices, locations)
            return result
        if kind == "array":
            count = max(1, int(node.get("minItems", 1)))
            return [self._gen(node["items"], doc, f"{path}[]", sample, choices, locations) for _ in range(count)]
        if kind == "string":
            return self._string(node, path, sample)
        if kind in ("number", "integer"):
            value = max(int(node.get("minimum", 1)), 1)
            if self.is_pii(path):
                value = 9_000_000 + self._next()
                self._mark(sample, path, str(value))
            return value
        if kind == "boolean":
            return True
        raise AssertionError(f"генератор не знает схему по пути {path!r}: {sorted(node)}")

    def _mark(self, sample: FactsSample, path: str, marker: str) -> None:
        sample.markers.append(marker)
        sample.filled.add(path)

    def _string(self, node: Mapping[str, Any], path: str, sample: FactsSample) -> str:
        pii = self.is_pii(path)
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
            self._mark(sample, path, value)
        return value[: node["maxLength"]] if "maxLength" in node else value
