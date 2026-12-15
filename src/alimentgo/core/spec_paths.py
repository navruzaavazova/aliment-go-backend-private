"""Единственная точка доступа к спеке — сабмодулю `spec/` (D95).

Нет `spec/` или он пуст — громкое падение с подсказкой, а не молчаливый пропуск: пропуск дал бы ложный зелёный.
"""

from dataclasses import dataclass
from pathlib import Path

NOT_INITIALIZED_HINT = "сабмодуль spec/ не инициализирован: git submodule update --init"


class SpecNotInitializedError(RuntimeError):
    """`spec/` не найден или пуст."""


@dataclass(frozen=True, slots=True)
class SpecPaths:
    root: Path

    @classmethod
    def at(cls, root: Path) -> SpecPaths:
        paths = cls(root.resolve())
        if not paths.contract_version_file.is_file():
            raise SpecNotInitializedError(f"{NOT_INITIALIZED_HINT} (нет {paths.contract_version_file})")
        return paths

    @property
    def contract_dir(self) -> Path:
        return self.root / "contract"

    @property
    def contract_version_file(self) -> Path:
        return self.contract_dir / "VERSION"

    @property
    def facts_schema(self) -> Path:
        return self.contract_dir / "facts.schema.json"

    @property
    def calendar_dir(self) -> Path:
        return self.contract_dir / "calendar"

    @property
    def calendar_schema(self) -> Path:
        return self.calendar_dir / "calendar.schema.json"

    @property
    def deadline_vectors(self) -> Path:
        return self.contract_dir / "vectors" / "deadlines.json"

    @property
    def deadline_vectors_schema(self) -> Path:
        return self.contract_dir / "vectors" / "deadlines.schema.json"

    @property
    def question_schema(self) -> Path:
        return self.contract_dir / "question.schema.json"

    @property
    def openapi(self) -> Path:
        return self.root / "docs" / "api" / "openapi.yaml"

    @property
    def question_bank_dir(self) -> Path:
        return self.root / "question_bank"

    def question_bank(self, version: str) -> Path:
        """`question_bank/<версия>.json` — банк вопросов клиента (D74, D89)."""
        return self.question_bank_dir / f"{version}.json"

    @property
    def client_docs_dir(self) -> Path:
        """`docs/client/` — материалы клиента как есть, источник справочных PDF (D83)."""
        return self.root / "docs" / "client"

    def contract_version(self) -> str:
        return self.contract_version_file.read_text(encoding="utf-8").strip()
