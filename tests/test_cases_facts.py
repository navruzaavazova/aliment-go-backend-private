"""Запись `facts` без БД (domain/cases.md §3, D44, D63, D67, D91 п. 4 и 7) и `debtor_short_name` (§5, D101)."""

import uuid
from typing import Any

import pytest

from alimentgo.cases.facts import FactsSchema, assign_submission_ids, merge
from alimentgo.cases.naming import NEW_CASE_TITLE, debtor_short_name
from alimentgo.core.http.errors import ApiError
from alimentgo.core.spec_paths import SpecPaths
from tests.support.contract import contract_schemas
from tests.support.facts_factory import FactsFactory
from tests.support.paths import SPEC_DIR


@pytest.fixture(scope="module")
def schema() -> FactsSchema:
    return FactsSchema.load(SpecPaths.at(SPEC_DIR), contract_schemas())


def submission(**overrides: Any) -> dict[str, Any]:
    return {"template_id": "req_ip_status_info", "submitted_at": "2026-11-02", "channel": "in_person", **overrides}


# --- merge -----------------------------------------------------------------------------------------------------------


def test_merge_keeps_null_and_absent_keys() -> None:
    current = {"schema_version": 1, "debtor": {"full_name": "A", "birth_date": "1990-01-01"}, "children": [{"x": 1}]}
    patched = merge(current, {"debtor": {"full_name": None}, "writ": {"number": "1"}})
    assert patched == {
        "schema_version": 1,
        "debtor": {"full_name": None, "birth_date": "1990-01-01"},  # null хранится, соседний ключ не тронут
        "children": [{"x": 1}],
        "writ": {"number": "1"},
    }
    assert current["debtor"] == {"full_name": "A", "birth_date": "1990-01-01"}  # исходник не меняется


def test_merge_replaces_arrays_and_scalars_whole() -> None:
    current = {"children": [{"a": 1}, {"b": 2}], "debtor": "x"}
    assert merge(current, {"children": [], "debtor": {"full_name": "B"}}) == {
        "children": [],  # `[]` — заполненное поле, а не отсутствие (Q57)
        "debtor": {"full_name": "B"},
    }
    assert merge({"debtor": {"full_name": "A"}}, {"debtor": None}) == {"debtor": None}


# --- id подач --------------------------------------------------------------------------------------------------------


def test_submission_ids_assigned_and_kept() -> None:
    known = str(uuid.uuid4())
    facts = assign_submission_ids({"submissions": [submission(), submission(id=known)]})
    first, second = facts["submissions"]
    assert uuid.UUID(first["id"])
    assert second["id"] == known
    assert assign_submission_ids({"submissions": None}) == {"submissions": None}  # не список — дело проверки


# --- проверка --------------------------------------------------------------------------------------------------------


def test_valid_facts_pass(schema: FactsSchema) -> None:
    assert schema.schema_version == 1
    assert schema.errors(schema.empty()) == []
    for sample in FactsFactory(SPEC_DIR / "contract").build_all():  # каждое поле заполнено
        assert schema.errors(sample.facts) == []


@pytest.mark.parametrize(
    ("facts", "paths"),
    [
        ({"schema_version": 1, "nickname": "x"}, ["nickname"]),
        ({"schema_version": 1, "debtor": {"nickname": "x", "full_name": "A"}}, ["debtor.nickname"]),
        ({"schema_version": 2}, ["schema_version"]),
        ({}, ["schema_version"]),
        ({"schema_version": 1, "debtor": {"birth_date": "1990-13-40"}}, ["debtor.birth_date"]),  # формат даты
        ({"schema_version": 1, "submissions": [submission(tracking_number="123")]}, ["submissions.0.tracking_number"]),
        ({"schema_version": 1, "submissions": [submission(id="not-a-uuid")]}, ["submissions.0.id"]),
        (
            {"schema_version": 1, "submissions": [{"channel": "post"}]},
            ["submissions.0.template_id", "submissions.0.submitted_at"],
        ),
        ({"schema_version": 1, "children": None}, ["children"]),  # массивы `null` не допускают
    ],
)
def test_invalid_facts_paths(schema: FactsSchema, facts: dict[str, Any], paths: list[str]) -> None:
    assert schema.errors(facts) == paths


def test_null_allowed_in_every_leaf_but_arrays_and_service_fields(schema: FactsSchema) -> None:
    """0.4: `null` у листьев полей, в том числе в элементах массивов и у `enum` (D91 п. 4, D101)."""
    facts = {
        "schema_version": 1,
        "debtor": {"full_name": None, "known_addresses": [{"kind": None, "address": None}]},
        "children": [{"full_name": None, "birth_date": None}],
        "property": [{"kind": None}],
        "submissions": [{"template_id": None, "submitted_at": None, "channel": None, "response": None}],
        "situation": {"clarifications": [{"question_id": None, "answer": None}]},
    }
    assert schema.errors(facts) == []
    assert schema.errors({"schema_version": None}) == ["schema_version"]
    assert schema.errors({"schema_version": 1, "submissions": [submission(id=None)]}) == ["submissions.0.id"]


def test_post_without_tracking_number_is_valid(schema: FactsSchema) -> None:
    """Обязательность `tracking_number` при `post` (D67) — не здесь: только формат."""
    assert schema.errors({"schema_version": 1, "submissions": [submission(channel="post")]}) == []
    assert schema.errors({"schema_version": 1, "submissions": [submission(channel="post", tracking_number=None)]}) == []


def test_duplicate_submission_id(schema: FactsSchema) -> None:
    same = str(uuid.uuid4())
    facts = {"schema_version": 1, "submissions": [submission(id=same), submission(), submission(id=same)]}
    assert schema.errors(facts) == ["submissions.2.id"]


def test_prepare_merges_assigns_and_validates(schema: FactsSchema) -> None:
    prepared = schema.prepare(schema.empty(), {"submissions": [submission()]})
    assert uuid.UUID(prepared["submissions"][0]["id"])
    with pytest.raises(ApiError) as error:
        schema.prepare(schema.empty(), {"debtor": {"nickname": "x"}}, prefix="facts.")
    assert (error.value.status_code, error.value.extra["fields"]) == (422, ["facts.debtor.nickname"])
    with pytest.raises(ApiError) as error:
        schema.prepare(schema.empty(), [1], prefix="facts.")
    assert error.value.extra["fields"] == ["facts"]
    with pytest.raises(ApiError) as error:
        schema.prepare(schema.empty(), "x")
    assert error.value.extra["fields"] == []


def test_error_paths_have_no_values(schema: FactsSchema) -> None:
    marker = "piimark-value-0001"
    facts = {"schema_version": 1, "debtor": {"full_name": 7, "birth_date": marker}, "children": [{"full_name": marker}]}
    paths = schema.errors(facts)
    assert paths == ["debtor.full_name", "debtor.birth_date", "children.0.birth_date"]
    assert marker not in " ".join(paths)


# --- debtor_short_name -----------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("full_name", "short"),
    [
        ("Иванов Иван Иванович", "Иванов И. И."),
        ("  Петров-Водкин   кузьма  ", "Петров-Водкин К."),
        ("Иванова Анна Мария Петровна", "Иванова А. М."),
        ("Иванов", "Иванов"),
        ("иванов иван", "иванов И."),  # фамилия — как есть
        ("Иванов\tИван\nИванович", "Иванов И. И."),
        ("", None),
        ("   ", None),
        (None, None),
        (42, None),
    ],
)
def test_debtor_short_name(full_name: Any, short: str | None) -> None:
    assert debtor_short_name(full_name) == short


def test_new_case_title() -> None:
    assert NEW_CASE_TITLE == "Новое дело"
