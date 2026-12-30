"""Фильтр ПДн для логов и трекера ошибок (nfr.md §1–2, запреты 2 и 8).

Источник правды — `x-pii` в `contract/facts.schema.json`. Ответ `text` q7_1 в `situation.clarifications[].answer` —
ПДн (D93): с контракта 0.4 он помечен `x-pii: true` (D101). Правило сверх схемы закрывает все ответы в уточнениях
и остаётся страховкой: пометку снимет правка схемы, а лишнее скрытие в логе безопасно.

Фильтр — страховка ровно на случай невалидных `facts` (например, тело `422`), поэтому решает по пути **и** по значению:
- путь, помеченный `true` (у поля, у типа по `$ref` или у любой ветки `oneOf`), закрыт целиком;
- значение открыто, только если путь помечен `false` и значение подходит под лист схемы: тип совпадает, строка — из
  `enum`/`const`, дата, UUID или проходит `pattern`. Свободная строка закрыта и при `false`: схема не гарантирует,
  что в ней нет ПДн;
- путь, неизвестный схеме или без пометки, закрыт; незнакомый ключ объекта заменяется на `"[pii]"`, `"[pii]#2"`, …
"""

import hashlib
import hmac
import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from types import MappingProxyType
from typing import Any

REDACTED = "[pii]"
CLARIFICATION_ANSWER = "situation.clarifications[].answer"

Json = Any

_COMBINATORS = ("oneOf", "anyOf", "allOf")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_UUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
_MISSING = object()


def _combine(*marks: bool | None) -> bool | None:
    """`true` в любом месте — `true`; иначе `false`, если он где-то есть; иначе пометки нет."""
    if any(mark is True for mark in marks):
        return True
    if any(mark is False for mark in marks):
        return False
    return None


def _same(a: Json, b: Json) -> bool:
    return type(a) is type(b) and a == b  # `True == 1` в Python, в JSON — нет


def _is_date(value: str) -> bool:
    if not _DATE_RE.fullmatch(value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


@dataclass(frozen=True, slots=True)
class _Leaf:
    """Допустимые значения листа схемы с `x-pii: false`."""

    types: frozenset[str]
    enum: tuple[Json, ...] | None
    const: Json
    format: str | None
    pattern: re.Pattern[str] | None

    @classmethod
    def of(cls, node: Mapping[str, Json]) -> _Leaf:
        kind = node.get("type")
        types = frozenset(kind if isinstance(kind, list) else [kind] if isinstance(kind, str) else [])
        enum = node.get("enum")
        pattern = node.get("pattern")
        return cls(
            types=types,
            enum=tuple(enum) if isinstance(enum, list) else None,
            const=node.get("const", _MISSING),
            format=node.get("format"),
            pattern=re.compile(pattern) if isinstance(pattern, str) else None,
        )

    def accepts(self, value: Json) -> bool:
        if self.enum is not None:
            return any(_same(value, option) for option in self.enum)
        if self.const is not _MISSING:
            return _same(value, self.const)
        if isinstance(value, bool):
            return "boolean" in self.types
        if isinstance(value, int | float):
            return "number" in self.types or ("integer" in self.types and float(value).is_integer())
        if isinstance(value, str) and "string" in self.types:
            return self._accepts_string(value)
        return False

    def _accepts_string(self, value: str) -> bool:
        checks: list[bool] = []
        if self.format == "date":
            checks.append(_is_date(value))
        elif self.format == "uuid":
            checks.append(_UUID_RE.fullmatch(value) is not None)
        if self.pattern is not None:
            checks.append(self.pattern.search(value) is not None)  # pattern JSON Schema — поиск, не fullmatch
        return bool(checks) and all(checks)


@dataclass(slots=True)
class _PathRule:
    pii: bool | None = None
    leaves: list[_Leaf] = field(default_factory=list)
    properties: set[str] = field(default_factory=set)
    has_items: bool = False


class _SchemaWalker:
    """Обходит схему `facts` со всеми `$ref` (в том числе в соседние файлы `contract/`) и собирает правила путей."""

    def __init__(self, facts_schema: Path) -> None:
        self.base = facts_schema.parent
        self.docs: dict[str, Mapping[str, Json]] = {}
        self.root_doc = facts_schema.name
        self.rules: dict[str, _PathRule] = {}

    def _doc(self, name: str) -> Mapping[str, Json]:
        if name not in self.docs:
            self.docs[name] = json.loads((self.base / name).read_text(encoding="utf-8"))
        return self.docs[name]

    def _resolve(
        self, schema: Mapping[str, Json], doc: str, seen: frozenset[str]
    ) -> tuple[Mapping[str, Json], str, list[bool], frozenset[str]] | None:
        """Цепочка `$ref` → узел, его документ и все `x-pii` по пути: у места ссылки и у каждой цели."""
        marks: list[bool] = []
        node = schema
        while True:
            if "x-pii" in node:
                marks.append(bool(node["x-pii"]))
            ref = node.get("$ref")
            if not isinstance(ref, str):
                return node, doc, marks, seen
            file_part, _, pointer = ref.partition("#")
            doc = file_part or doc
            key = f"{doc}#{pointer}"
            if key in seen:
                return None
            seen = seen | {key}
            target: Json = self._doc(doc)
            for part in pointer.lstrip("/").split("/") if pointer else ():
                target = target[part.replace("~1", "/").replace("~0", "~")]
            siblings = {k: v for k, v in node.items() if k not in ("$ref", "x-pii")}
            node = {**target, **siblings}

    def walk(self) -> Mapping[str, _PathRule]:
        root = self._doc(self.root_doc)
        self._collect(root, self.root_doc, "", None, frozenset())
        return MappingProxyType(self.rules)

    def _collect(
        self, schema: Mapping[str, Json], doc: str, path: str, inherited: bool | None, seen: frozenset[str]
    ) -> None:
        resolved = self._resolve(schema, doc, seen)
        if resolved is None:
            return
        node, doc, marks, seen = resolved
        # Пометка у поля относится к его значению при любой ветке: она наследуется в `oneOf` на том же пути.
        mark = _combine(inherited, *marks)
        rule = self.rules.setdefault(path, _PathRule())
        rule.pii = _combine(rule.pii, mark)
        branches: list[Mapping[str, Json]] = [b for key in _COMBINATORS for b in node.get(key, ())]
        for branch in branches:
            self._collect(branch, doc, path, mark, seen)
        properties: Mapping[str, Json] = node.get("properties") or {}
        rule.properties.update(properties)
        for name, sub in properties.items():
            self._collect(sub, doc, f"{path}.{name}" if path else name, None, seen)
        items = node.get("items")
        if isinstance(items, Mapping):
            rule.has_items = True
            self._collect(items, doc, f"{path}[]", None, seen)
        if mark is False and not branches and not properties and items is None:
            rule.leaves.append(_Leaf.of(node))


def _masked_keys() -> Iterable[str]:
    yield REDACTED
    number = 2
    while True:
        yield f"{REDACTED}#{number}"
        number += 1


@dataclass(frozen=True, slots=True)
class PiiRedactor:
    rules: Mapping[str, _PathRule]

    @classmethod
    def from_schema(cls, facts_schema: Path) -> PiiRedactor:
        return cls(_SchemaWalker(facts_schema).walk())

    def redact(self, facts: Json) -> Json:
        return self._walk(facts, "")

    def _walk(self, value: Json, path: str) -> Json:
        rule = self.rules.get(path)
        if rule is None or rule.pii is True or path == CLARIFICATION_ANSWER:
            return REDACTED
        if value is None:
            return None
        if isinstance(value, Mapping):
            result: dict[str, Json] = {}
            masked = iter(_masked_keys())
            for key, sub in value.items():
                if isinstance(key, str) and key in rule.properties:
                    result[key] = self._walk(sub, f"{path}.{key}" if path else key)
                else:
                    result[next(masked)] = REDACTED  # сам ключ тоже может быть ПДн
            return result
        if isinstance(value, list):
            return [self._walk(item, f"{path}[]") for item in value] if rule.has_items else REDACTED
        if rule.pii is False and any(leaf.accepts(value) for leaf in rule.leaves):
            return value
        return REDACTED


def email_ref(email: str, key: bytes) -> str:
    """Почта в логах — только так: HMAC-SHA256 нормализованной почты (D92 п. 2)."""
    normalized = email.strip().casefold().encode("utf-8")
    return hmac.new(key, normalized, hashlib.sha256).hexdigest()[:32]
