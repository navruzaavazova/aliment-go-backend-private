"""Кодоген моделей Pydantic v2 из спеки (D87, D88): `spec/contract/` + `spec/docs/api/openapi.yaml`.

Модели не пишутся руками: CI генерирует их заново и падает на диффе (`make gen && git diff --exit-code`).

Генератор работает с копией спеки (сама спека не меняется):
- компоненты-алиасы `openapi.yaml` на схему-объект (`Facts: {$ref: ../../contract/facts.schema.json}`) переименованы
  в `<Имя>Ref`. Без этого модель контракта получает имя с цифрой (`Facts1`), а `Facts` становится обёрткой `RootModel`;
- алиас на схему с корнем `oneOf` (`TurnRequest`) не переименовывается: корень такой схемы генератор называет по имени
  файла (`SchemaModel2`), и стабильное имя у union — только у обёртки-компонента;
- добавлены компоненты для корней договора, которых нет в `openapi.yaml` (`EXTRA_COMPONENTS`): иначе модели
  не генерируются вовсе.

Ветки `oneOf` без `title` получают имена по файлу (`Schema`, `SchemaModel`, `SchemaModel1` у `TurnRequest`) — они
сдвигаются при правке спеки; лечится `title` в спеке (followups §38). Встроенные enum — `Literal`: нумерованные классы
(`Status3`) сдвигались бы при каждой правке спеки. Итоги спайка — `.workflow/tasks/AG-0058/03-dev-notes.md`.
"""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import yaml

REPO = Path(__file__).resolve().parents[1]
DEFAULT_SPEC = REPO / "spec"
DEFAULT_OUT = REPO / "src" / "alimentgo" / "contract" / "models"
CONTRACT_REF_PREFIX = "../../contract/"
SCHEMA_REF_PREFIX = "#/components/schemas/"
HEADER = "# Сгенерировано tools/gen_models.py из spec/ (D87) — не править руками: make gen"

# Корни договора вне `openapi.yaml`: ответ модели — договор сервера с моделью (architecture §7.5), не с приложением.
EXTRA_COMPONENTS = {"ModelTurnResult": CONTRACT_REF_PREFIX + "turn_result.schema.json"}

CODEGEN_ARGS = [
    "--input-file-type", "openapi",
    "--openapi-scopes", "schemas", "parameters",
    "--allow-remote-refs",
    "--output-model-type", "pydantic_v2.BaseModel",
    "--target-python-version", "3.14",
    "--use-annotated",
    "--field-constraints",
    "--use-union-operator",
    "--use-standard-collections",
    "--use-schema-description",
    "--use-double-quotes",
    "--use-title-as-name",
    "--collapse-root-models",
    "--enum-field-as-literal", "all",
    "--disable-timestamp",
    "--formatters", "ruff-format",
]  # fmt: skip


def add_extra_components(openapi: dict[str, Any]) -> None:
    schemas: dict[str, Any] = openapi["components"]["schemas"]
    for name, ref in EXTRA_COMPONENTS.items():
        if name in schemas:
            sys.exit(f"{name} уже есть в openapi.yaml — убрать из EXTRA_COMPONENTS")
        schemas[name] = {"$ref": ref}


def rename_contract_aliases(openapi: dict[str, Any], contract_dir: Path) -> dict[str, str]:
    """`Facts: {$ref: '../../contract/facts.schema.json'}` → `FactsRef`; внутренние `$ref` — на новое имя.

    Алиас на схему без `properties` в корне (`oneOf`) остаётся под своим именем — см. описание модуля.
    """
    schemas: dict[str, Any] = openapi["components"]["schemas"]

    def is_object_schema(ref: str) -> bool:
        target = json.loads((contract_dir / ref.removeprefix(CONTRACT_REF_PREFIX)).read_text(encoding="utf-8"))
        return "properties" in target

    renames = {
        name: f"{name}Ref"
        for name, schema in schemas.items()
        if isinstance(schema, dict)
        and set(schema) == {"$ref"}
        and schema["$ref"].startswith(CONTRACT_REF_PREFIX)
        and "#" not in schema["$ref"]
        and is_object_schema(schema["$ref"])
    }
    for old, new in renames.items():
        schemas[new] = schemas.pop(old)

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "$ref" and isinstance(value, str) and value.startswith(SCHEMA_REF_PREFIX):
                    target = value.removeprefix(SCHEMA_REF_PREFIX)
                    if target in renames:
                        node[key] = SCHEMA_REF_PREFIX + renames[target]
                else:
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(openapi)
    return renames


def generate(spec: Path, out: Path) -> None:
    if not (spec / "contract" / "VERSION").is_file():
        sys.exit("сабмодуль spec/ не инициализирован: git submodule update --init")
    with tempfile.TemporaryDirectory(prefix="alimentgo-gen-") as tmp:
        work = Path(tmp)
        shutil.copytree(spec / "contract", work / "contract")
        api_dir = work / "docs" / "api"
        api_dir.mkdir(parents=True)
        openapi = yaml.safe_load((spec / "docs" / "api" / "openapi.yaml").read_text(encoding="utf-8"))
        add_extra_components(openapi)
        rename_contract_aliases(openapi, work / "contract")
        (api_dir / "openapi.yaml").write_text(yaml.safe_dump(openapi, allow_unicode=True, sort_keys=False))
        generated = work / "models"
        subprocess.run(
            [
                sys.executable, "-m", "datamodel_code_generator",
                "--input", str(api_dir / "openapi.yaml"),
                "--output", str(generated),
                "--custom-file-header", HEADER,
                *CODEGEN_ARGS,
            ],
            check=True,
        )  # fmt: skip
        if out.exists():
            shutil.rmtree(out)
        shutil.copytree(generated, out, ignore=shutil.ignore_patterns(".ruff_cache", "__pycache__"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    generate(args.spec, args.out)


if __name__ == "__main__":
    main()
