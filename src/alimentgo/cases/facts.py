"""Запись `facts` (domain/cases.md §3): мерж, `id` подачам, проверка результата. Чистые функции, без БД.

Порядок — мерж → `id` подачам → проверка → запись (`CaseService`). Проверяется результат мержа целиком
по `contract/facts.schema.json` 0.4: схема строгая (`additionalProperties: false`), незнакомый ключ и чужая
`schema_version` — `422` с путём (D90 п. 10, D91 п. 7). Обязательность `tracking_number` при `post` (D67) здесь
не проверяется — только формат, его держит схема.

В ответ и лог уходят только пути: `error.message` jsonschema несёт значение поля — ПДн (nfr.md §2).

Сверх схемы — то, что схема пропускает, а JSONB не примет: строка с `\\u0000` или одиночным суррогатом (`\\ud800`)
даёт `422` с путём, а не `500`. Тело глубже `MAX_DEPTH` отвергается до мержа (`too_deep`): мерж, копия и проверка
рекурсивны, а глубина `facts` по схеме — 6 уровней, так что граница отсекает только то, что схема не пропустит.
"""

import copy
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from jsonschema import Draft202012Validator, ValidationError

from alimentgo.contract.schemas import ContractSchemas
from alimentgo.core.http.errors import validation_error
from alimentgo.core.spec_paths import SpecPaths

Json = Any
Facts = dict[str, Json]

FACTS_SCHEMA = "Facts"
SUBMISSIONS = "submissions"
MAX_DEPTH = 32  # объектов и массивов друг в друге; `facts` по схеме — 6, тело `createCase` — 7


def merge(current: Facts, patch: Facts) -> Facts:
    """RFC 7396 с одним отступлением (D91 п. 4): `null` записывается, а не снимает ключ.

    Объект мержится с объектом рекурсивно; всё остальное — скаляр, массив, `null` или объект на месте не-объекта —
    заменяет значение целиком. Ключ, которого в патче нет, остаётся как был. `current` не меняется.
    """
    result = dict(current)
    for key, value in patch.items():
        previous = result.get(key)
        if isinstance(value, dict) and isinstance(previous, dict):
            result[key] = merge(previous, value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def assign_submission_ids(facts: Facts) -> Facts:
    """Подаче без `id` — новый UUID, с `id` — сохраняется как есть (D63). Не список и не объект — дело проверки."""
    submissions = facts.get(SUBMISSIONS)
    if not isinstance(submissions, list):
        return facts
    assigned = [
        {**item, "id": str(uuid4())} if isinstance(item, dict) and "id" not in item else item for item in submissions
    ]
    return {**facts, SUBMISSIONS: assigned}


def too_deep(value: Json, limit: int = MAX_DEPTH) -> bool:
    """Вложенность объектов и массивов больше `limit`. Без рекурсии: тело может быть сколь угодно глубоким."""
    stack: list[tuple[Json, int]] = [(value, 0)]
    while stack:
        node, depth = stack.pop()
        if isinstance(node, dict | list):
            if depth >= limit:
                return True
            children = node.values() if isinstance(node, dict) else node
            stack.extend((child, depth + 1) for child in children)
    return False


def is_storable_text(text: str) -> bool:
    """Строку примет JSONB: без `\\u0000` и одиночных суррогатов (их нет в UTF-8)."""
    if "\x00" in text:
        return False
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _unstorable_text_paths(facts: Facts) -> list[str]:
    """Пути строк, которые JSONB не примет. Плохой ключ — путь его объекта: имя ключа в ответ не идёт."""
    paths: list[str] = []
    stack: list[tuple[Json, tuple[str, ...]]] = [(facts, ())]
    while stack:
        node, path = stack.pop()
        if isinstance(node, str):
            if not is_storable_text(node):
                paths.append(".".join(path))
        elif isinstance(node, dict):
            if not all(is_storable_text(key) for key in node):
                paths.append(".".join(path))
            stack.extend((value, (*path, key)) for key, value in node.items() if is_storable_text(key))
        elif isinstance(node, list):
            stack.extend((value, (*path, str(index))) for index, value in enumerate(node))
    return sorted(paths)


def _key_paths(base: list[str], keys: Iterable[str]) -> list[str]:
    """Путь ключа; ключ, которого нет в UTF-8, — путь его объекта: такой ключ не закодировать в ответ."""
    return [".".join([*base, key]) if is_storable_text(key) else ".".join(base) for key in keys]


def _error_paths(error: ValidationError) -> list[str]:
    """Путь поля без значения. У незнакомого и пропущенного ключа путь включает имя ключа — имя берётся из схемы
    или экземпляра, не из `error.message`."""
    base = [str(part) for part in error.absolute_path]
    instance = error.instance
    if error.validator == "additionalProperties" and isinstance(instance, dict):
        schema = error.schema if isinstance(error.schema, Mapping) else {}
        known = set(schema.get("properties") or {})
        return _key_paths(base, sorted(key for key in instance if key not in known))
    if error.validator == "required" and isinstance(instance, dict) and isinstance(error.validator_value, list):
        return _key_paths(base, [key for key in error.validator_value if key not in instance])
    return [".".join(base)]


def _duplicate_submission_ids(facts: Facts) -> list[str]:
    submissions = facts.get(SUBMISSIONS)
    if not isinstance(submissions, list):
        return []
    seen: set[str] = set()
    paths: list[str] = []
    for index, item in enumerate(submissions):
        value = item.get("id") if isinstance(item, dict) else None
        if not isinstance(value, str):
            continue
        if value in seen:
            paths.append(f"{SUBMISSIONS}.{index}.id")
        seen.add(value)
    return paths


@dataclass(frozen=True, slots=True)
class FactsSchema:
    """Проверка `facts` по схеме договора и текущая `schema_version` — её получают новые дела."""

    validator: Draft202012Validator
    schema_version: int

    @classmethod
    def load(cls, spec: SpecPaths, schemas: ContractSchemas) -> FactsSchema:
        root = json.loads(spec.facts_schema.read_text(encoding="utf-8"))
        version = root["properties"]["schema_version"]["const"]
        if not isinstance(version, int):
            raise TypeError("schema_version.const в facts.schema.json — не число")
        return cls(validator=schemas.schema_validator(FACTS_SCHEMA, check_formats=True), schema_version=version)

    def errors(self, facts: Facts) -> list[str]:
        """Пути полей, не прошедших проверку, по порядку и без повторов; пусто — `facts` по схеме."""
        paths: list[str] = []
        for error in self.validator.iter_errors(facts):
            for path in _error_paths(error):
                if path not in paths:
                    paths.append(path)
        for path in [*_duplicate_submission_ids(facts), *_unstorable_text_paths(facts)]:
            if path not in paths:
                paths.append(path)
        return paths

    def empty(self) -> Facts:
        return {"schema_version": self.schema_version}

    def prepare(self, current: Facts, patch: Json, *, prefix: str = "") -> Facts:
        """Мерж, `id` подачам и проверка. Не по схеме — `422 validation_error` с путями (с `prefix`, если тело
        вложено: `facts.` у `createCase`)."""
        if not isinstance(patch, dict):
            raise validation_error([prefix.rstrip(".")] if prefix else [])
        merged = assign_submission_ids(merge(current, patch))
        errors = self.errors(merged)
        if errors:
            fields = [f"{prefix}{path}" if path else prefix.rstrip(".") for path in errors]
            raise validation_error([field for field in fields if field])  # корень тела без префикса — без пути
        return merged
