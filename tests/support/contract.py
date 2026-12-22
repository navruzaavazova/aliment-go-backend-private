"""Тест соответствия схеме: ответ сервера проходит схему `openapi.yaml` (D87).

Этим же хелпером B1+ проверяют операции.
"""

from functools import cache

import httpx

from alimentgo.contract.schemas import ContractSchemas
from alimentgo.core.spec_paths import SpecPaths
from tests.support.paths import SPEC_DIR


@cache
def contract_schemas() -> ContractSchemas:
    return ContractSchemas.load(SpecPaths.at(SPEC_DIR))


def assert_conforms_response(response: httpx.Response, component: str) -> None:
    """`component` — имя из `components/responses` (`UpgradeRequired`, `Unauthorized`, `ValidationError`, …)."""
    contract_schemas().response_validator(component).validate(response.json())


def assert_conforms_schema(response: httpx.Response, component: str) -> None:
    """`component` — имя из `components/schemas` (`Error`, …)."""
    contract_schemas().schema_validator(component).validate(response.json())


def assert_conforms_operation(response: httpx.Response, operation_id: str) -> None:
    """Статус объявлен в операции (или общий: `426`, `500`), тело проходит его схему; `204` — без тела."""
    validator = contract_schemas().operation_response(operation_id, response.status_code)
    if validator is None:
        assert not response.content, f"{operation_id} {response.status_code}: тело у ответа без тела"
        return
    validator.validate(response.json())
