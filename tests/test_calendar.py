"""Календарь и векторы сроков из `spec/contract/` (D54, D87, D88).

В B0 зелёные векторы `working_days`; `deadline` и `writ_initiation` — расчёт сроков подач, их DoD — B4.
Неизвестный вид вектора — падение: новый вид в спеке не проходит молча.
"""

import json
from datetime import date
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from alimentgo.calendar.working_days import WorkingDayCalendar
from alimentgo.core.spec_paths import SpecPaths
from tests.support.contract import contract_schemas
from tests.support.paths import SPEC_DIR

SPEC = SpecPaths.at(SPEC_DIR)
VECTORS: list[dict[str, Any]] = json.loads(SPEC.deadline_vectors.read_text(encoding="utf-8"))["vectors"]
KINDS_IN_B4 = {"deadline", "writ_initiation"}


@pytest.fixture(scope="module")
def calendar() -> WorkingDayCalendar:
    return WorkingDayCalendar.load(SPEC.calendar_dir, SPEC.calendar_schema)


def test_calendar_files_match_their_working_day_count(calendar: WorkingDayCalendar) -> None:
    """«Синхронизация» бэкенда: поле `working_days` каждого года совпадает с расчётом по датам файла."""
    assert calendar.years
    for year in calendar.years.values():
        assert year.count_working_days() == year.working_days, year.year


def test_vectors_match_their_schema() -> None:
    """Схема векторов ссылается на `facts` и `plan` — разрешение через реестр договора."""
    validator = Draft202012Validator(
        {"$ref": SPEC.deadline_vectors_schema.resolve().as_uri()}, registry=contract_schemas().registry
    )
    validator.validate(json.loads(SPEC.deadline_vectors.read_text(encoding="utf-8")))


@pytest.mark.parametrize("vector", VECTORS, ids=[v["id"] for v in VECTORS])
def test_deadline_vector(vector: dict[str, Any], calendar: WorkingDayCalendar) -> None:
    kind = vector["kind"]
    if kind in KINDS_IN_B4:
        pytest.skip("B4: сроки подач")
    assert kind == "working_days", f"неизвестный вид вектора {kind!r} — добавьте его проверку"
    start = date.fromisoformat(vector["input"]["from"])
    expected = vector["expected"]
    result = calendar.add_working_days(start, vector["input"]["days"])
    assert result == (date.fromisoformat(expected) if expected else None), vector["note"]


def test_working_days_vectors_exist() -> None:
    assert sum(v["kind"] == "working_days" for v in VECTORS) >= 15
