"""Реестр схем договора: `spec/contract/*.json` и компоненты `spec/docs/api/openapi.yaml` (D87, D88).

Тест соответствия проверяет ответы сервера валидатором JSON Schema 2020-12 по этим схемам. `$ref` разрешаются так же,
как в файлах спеки: относительно файла, в котором стоят.
"""

import json
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Any

import yaml
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

from alimentgo.core.spec_paths import SpecPaths

JSON_CONTENT = "application/json"


def _pointer_escape(token: str) -> str:
    return token.replace("~", "~0").replace("/", "~1")


@dataclass(frozen=True, slots=True)
class ContractSchemas:
    registry: Registry[Any]
    openapi_uri: str
    openapi: Mapping[str, Any]

    @classmethod
    def load(cls, spec: SpecPaths) -> ContractSchemas:
        resources: list[tuple[str, Resource[Any]]] = []
        for path in sorted(spec.contract_dir.rglob("*.json")):
            contents = json.loads(path.read_text(encoding="utf-8"))
            resources.append((path.resolve().as_uri(), DRAFT202012.create_resource(contents)))
        openapi = yaml.safe_load(spec.openapi.read_text(encoding="utf-8"))
        openapi_uri = spec.openapi.resolve().as_uri()
        resources.append((openapi_uri, DRAFT202012.create_resource(openapi)))
        return cls(Registry().with_resources(resources), openapi_uri, openapi)

    def _validator(self, pointer: str, *, check_formats: bool = False) -> Draft202012Validator:
        return Draft202012Validator(
            {"$ref": f"{self.openapi_uri}#{pointer}"},
            registry=self.registry,
            format_checker=Draft202012Validator.FORMAT_CHECKER if check_formats else None,
        )

    def schema_validator(self, name: str, *, check_formats: bool = False) -> Draft202012Validator:
        """`components/schemas/<name>`. `check_formats` — `format` (`date`, `uuid`) проверяется, а не только описывает:
        так проверяет запись сервер (`facts`); тест соответствия ответов — без него, как раньше."""
        if name not in self.openapi["components"]["schemas"]:
            raise KeyError(f"нет схемы {name} в openapi.yaml")
        return self._validator(f"/components/schemas/{_pointer_escape(name)}", check_formats=check_formats)

    def response_validator(self, name: str) -> Draft202012Validator:
        """`components/responses/<name>` — схема тела `application/json`."""
        response = self.openapi["components"]["responses"][name]
        if JSON_CONTENT not in response.get("content", {}):
            raise KeyError(f"у ответа {name} нет {JSON_CONTENT}")
        return self._validator(
            f"/components/responses/{_pointer_escape(name)}/content/{_pointer_escape(JSON_CONTENT)}/schema"
        )

    def operation_response(self, operation_id: str, status: int) -> Draft202012Validator | None:
        """Схема тела ответа операции на статус; `None` — ответ без тела (`204`).

        `426` и `500` в операциях не перечисляются — общие правила (`UpgradeRequired`, форма `Error`). Статуса нет
        в операции — `KeyError`: сервер отдаёт то, чего нет в договоре.
        """
        path, method, operation = self._operation(operation_id)
        responses: Mapping[str, Any] = operation.get("responses", {})
        key = str(status)
        if key not in responses:
            if status == 426:
                return self.response_validator("UpgradeRequired")
            if status == 500:
                return self.schema_validator("Error")
            raise KeyError(f"у {operation_id} нет ответа {status} в openapi.yaml")
        response = responses[key]
        ref = response.get("$ref")
        if isinstance(ref, str):
            name = ref.removeprefix("#/components/responses/")
            if JSON_CONTENT not in self.openapi["components"]["responses"][name].get("content", {}):
                return None
            return self.response_validator(name)
        if JSON_CONTENT not in response.get("content", {}):
            return None
        return self._validator(
            f"/paths/{_pointer_escape(path)}/{method}/responses/{key}/content/{_pointer_escape(JSON_CONTENT)}/schema"
        )

    def _operation(self, operation_id: str) -> tuple[str, str, Mapping[str, Any]]:
        for path, item in self.openapi["paths"].items():
            for method, operation in item.items():
                if isinstance(operation, Mapping) and operation.get("operationId") == operation_id:
                    return path, method, operation
        raise KeyError(f"нет операции {operation_id} в openapi.yaml")

    def iter_enums(self) -> Iterator[tuple[str, list[Any]]]:
        """Все `enum` из `openapi.yaml` с путём — для проверки чтения YAML (PyYAML читает голые `yes`/`no` как bool)."""

        def walk(node: Any, path: str) -> Iterator[tuple[str, list[Any]]]:
            if isinstance(node, Mapping):
                for key, value in node.items():
                    if key == "enum" and isinstance(value, list):
                        yield path, value
                    else:
                        yield from walk(value, f"{path}/{key}")
            elif isinstance(node, list):
                for index, value in enumerate(node):
                    yield from walk(value, f"{path}/{index}")

        yield from walk(self.openapi, "")
