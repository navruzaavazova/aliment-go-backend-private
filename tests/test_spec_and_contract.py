"""Спека как сабмодуль (D95), реестр схем договора и сгенерированные модели (D87, D88)."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from alimentgo.contract import models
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


@pytest.mark.parametrize("name", ["Error", "Case", "Turn", "Plan", "Facts", "PlanContent", "Catalog", "QuestionBank"])
def test_openapi_schemas_resolve(name: str) -> None:
    """Каждый `$ref` компонента, включая `../../contract/…`, разрешается в реестре."""
    validator = contract_schemas().schema_validator(name)
    validator.is_valid({})  # разрешение ссылок происходит при проверке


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
    assert models.ModelTurnResult is not models.TurnResult
    assert models.ModelReadyResult is not models.ReadyResult
