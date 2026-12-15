"""Справочники в памяти: читаются из spec/ при сборке приложения и проверяются по схеме договора (D60).

Невалидный или отсутствующий файл — сервер не стартует: ошибка сборки лучше `ParseFailure` у клиента
(domain/reference.md §1). Отдаются байты файла как есть — повторная сериализация изменила бы содержимое версии.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from alimentgo.contract.models import QuestionBank
from alimentgo.contract.schemas import ContractSchemas
from alimentgo.core.spec_paths import SpecPaths
from alimentgo.reference.registry import GUIDES, QUESTION_BANK_VERSION

PDF_MAGIC = b"%PDF-"


class ReferenceDataError(RuntimeError):
    """Справочник спеки нельзя отдавать: нет файла, он не проходит схему или не та версия."""


def _read(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        raise ReferenceDataError(f"нет файла справочника: {path}") from None


@dataclass(frozen=True, slots=True)
class ReferenceStore:
    question_bank_version: str
    question_bank_json: bytes
    question_bank: QuestionBank
    guides: Mapping[str, bytes]

    @classmethod
    def load(
        cls,
        spec: SpecPaths,
        schemas: ContractSchemas,
        *,
        question_bank_version: str = QUESTION_BANK_VERSION,
        guides: Mapping[str, str] = GUIDES,
    ) -> ReferenceStore:
        path = spec.question_bank(question_bank_version)
        raw = _read(path)
        try:
            document = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ReferenceDataError(f"{path}: не JSON (строка {exc.lineno})") from None
        error = next(iter(schemas.schema_validator("QuestionBank").iter_errors(document)), None)
        if error is not None:
            # Путь и правило схемы, без значения: так же, как ошибки валидации запросов.
            raise ReferenceDataError(f"{path}: не проходит схему QuestionBank в {error.json_path} ({error.validator})")
        if document["version"] != question_bank_version:
            raise ReferenceDataError(
                f"{path}: version {document['version']!r}, а сервер отдаёт {question_bank_version!r}"
            )
        bank = QuestionBank.model_validate(document)

        files: dict[str, bytes] = {}
        for guide_id, name in guides.items():
            content = _read(spec.client_docs_dir / name)
            if not content.startswith(PDF_MAGIC):
                raise ReferenceDataError(f"справочный файл {guide_id!r} — не PDF: {name}")
            files[guide_id] = content

        return cls(
            question_bank_version=question_bank_version,
            question_bank_json=raw,
            question_bank=bank,
            guides=MappingProxyType(files),
        )
