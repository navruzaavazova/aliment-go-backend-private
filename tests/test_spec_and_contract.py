"""Спека как сабмодуль (D95), реестр схем договора и сгенерированные модели (D87, D88)."""

import shutil
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any, get_args

import pytest
from pydantic import ValidationError
from referencing.exceptions import Unresolvable

from alimentgo.contract import models
from alimentgo.contract.schemas import ContractSchemas
from alimentgo.core.spec_paths import NOT_INITIALIZED_HINT, SpecNotInitializedError, SpecPaths
from alimentgo.main import create_app
from tests.conftest import make_settings
from tests.support.contract import contract_schemas
from tests.support.paths import SPEC_DIR


def test_missing_spec_fails_loudly(tmp_path: Path) -> None:
    with pytest.raises(SpecNotInitializedError, match="git submodule update --init"):
        SpecPaths.at(tmp_path / "spec")


def test_app_does_not_start_without_spec(tmp_path: Path, jwt_keys: dict[str, str]) -> None:
    with pytest.raises(SpecNotInitializedError, match=NOT_INITIALIZED_HINT.split(":")[0]):
        create_app(make_settings(jwt_keys, SPEC_DIR=tmp_path))


def test_contract_version_file() -> None:
    assert SpecPaths.at(SPEC_DIR).contract_version()


def _unresolved_refs(schemas: ContractSchemas) -> list[str]:
    """Все `$ref` всех документов спеки (`openapi.yaml` и `contract/*.json`), включая вложенные, — через реестр.

    `is_valid({})` для этого не годится: валидатор не заходит в свойства, которых нет в документе.
    """

    def refs(node: Any, pointer: str) -> Iterator[tuple[str, str]]:
        if isinstance(node, Mapping):
            for key, value in node.items():
                if key == "$ref" and isinstance(value, str):
                    yield pointer, value
                else:
                    yield from refs(value, f"{pointer}/{key}")
        elif isinstance(node, list):
            for index, value in enumerate(node):
                yield from refs(value, f"{pointer}/{index}")

    broken: list[str] = []
    for uri in schemas.registry:
        resolver = schemas.registry.resolver(base_uri=uri)
        for pointer, ref in refs(schemas.registry.contents(uri), ""):
            try:
                resolver.lookup(ref)
            except Unresolvable:
                broken.append(f"{uri.rsplit('/', 1)[-1]}#{pointer}: {ref}")
    return broken


def test_every_ref_resolves() -> None:
    """Каждый `$ref` спеки, включая `../../contract/…` и вложенные, разрешается в реестре."""
    schemas = contract_schemas()
    assert len(list(schemas.registry)) > 5
    assert not _unresolved_refs(schemas)


def test_broken_nested_ref_is_found(tmp_path: Path) -> None:
    spec = tmp_path / "spec"
    shutil.copytree(SPEC_DIR / "contract", spec / "contract")
    (spec / "docs" / "api").mkdir(parents=True)
    openapi = (SPEC_DIR / "docs" / "api" / "openapi.yaml").read_text(encoding="utf-8")
    broken = openapi.replace("$ref: '#/components/schemas/CaseSummary'", "$ref: '#/components/schemas/NoSuchSchema'", 1)
    assert broken != openapi
    (spec / "docs" / "api" / "openapi.yaml").write_text(broken, encoding="utf-8")
    assert [ref for ref in _unresolved_refs(ContractSchemas.load(SpecPaths.at(spec))) if "NoSuchSchema" in ref]


@pytest.mark.parametrize("name", ["UpgradeRequired", "Unauthorized", "ValidationError"])
def test_openapi_responses_resolve(name: str) -> None:
    contract_schemas().response_validator(name).is_valid({"detail": {"code": "x", "message": "y"}})


def test_yaml_enums_stay_strings() -> None:
    """PyYAML (YAML 1.1) читает голые `yes`/`no`/`on`/`off` как bool — в enum договора таких быть не должно."""
    bad = [
        (path, values) for path, values in contract_schemas().iter_enums() if any(isinstance(v, bool) for v in values)
    ]
    assert not bad


def test_generated_models_cover_contract_roots() -> None:
    """Корни договора — под стабильными именами; имена веток `TurnRequest` — пока нет (followups §38)."""
    for name in (
        "Facts",
        "PlanContent",
        "CatalogItem",
        "Question",
        "QuestionBank",
        "Error",
        "Case",
        "Turn",
        "TurnRequest",
        "TurnResult",
        "ModelTurnResult",
    ):
        assert hasattr(models, name), name
    facts = models.Facts.model_validate({"schema_version": 1})
    assert facts.model_fields_set == {"schema_version"}  # «нет ключа» и «null» различимы (D44)


def test_turn_request_and_model_result_roots() -> None:
    message = models.TurnRequest.model_validate({"message": "м" * 40})
    answers = models.TurnRequest.model_validate({"answers": [{"question_id": "q1_1", "value": "yes"}]})
    assert type(message.root) is not type(answers.root)
    with pytest.raises(ValidationError):
        models.TurnRequest.model_validate({"message": "м" * 40, "answers": []})
    # Ответ модели и итог хода — разные схемы (architecture §7.5): `ModelReadyResult` ≠ `ReadyResult`.
    model_branches = get_args(models.ModelTurnResult.model_fields["root"].annotation)
    result_branches = get_args(models.TurnResult.model_fields["root"].annotation)
    assert models.ModelReadyResult in model_branches
    assert models.ReadyResult in result_branches
    assert models.ReadyResult not in model_branches


def test_operation_response_follows_operation() -> None:
    """Схема ответа — по операции и статусу: инлайн, через `components/responses`, общие `426`/`500`, `204` без тела."""
    schemas = contract_schemas()
    rate_limited = {"detail": {"code": "rate_limited", "message": "x", "retry_after_sec": 1}}
    login_429 = schemas.operation_response("login", 429)
    assert login_429 is not None
    assert login_429.is_valid(rate_limited)
    token_pair = schemas.operation_response("login", 200)
    assert token_pair is not None
    assert token_pair.is_valid({"access_token": "a", "refresh_token": "r"})
    assert not token_pair.is_valid({"access_token": "a"})
    mail = schemas.operation_response("register", 503)  # $ref на components/responses
    assert mail is not None
    assert mail.is_valid({"detail": {"code": "mail_unavailable", "message": "x"}})
    assert schemas.operation_response("logout", 204) is None
    for status in (426, 500):
        common = schemas.operation_response("getAccount", status)
        assert common is not None
        assert not common.is_valid({})
    with pytest.raises(KeyError, match="logout"):
        schemas.operation_response("logout", 400)
    with pytest.raises(KeyError, match="noSuchOperation"):
        schemas.operation_response("noSuchOperation", 200)
