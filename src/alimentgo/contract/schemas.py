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

    def _validator(self, pointer: str) -> Draft202012Validator:
        return Draft202012Validator({"$ref": f"{self.openapi_uri}#{pointer}"}, registry=self.registry)

    def schema_validator(self, name: str) -> Draft202012Validator:
        """`components/schemas/<name>`."""
        if name not in self.openapi["components"]["schemas"]:
            raise KeyError(f"нет схемы {name} в openapi.yaml")
        return self._validator(f"/components/schemas/{_pointer_escape(name)}")

    def response_validator(self, name: str) -> Draft202012Validator:
        """`components/responses/<name>` — схема тела `application/json`."""
        response = self.openapi["components"]["responses"][name]
        if JSON_CONTENT not in response.get("content", {}):
            raise KeyError(f"у ответа {name} нет {JSON_CONTENT}")
        return self._validator(
            f"/components/responses/{_pointer_escape(name)}/content/{_pointer_escape(JSON_CONTENT)}/schema"
        )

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
