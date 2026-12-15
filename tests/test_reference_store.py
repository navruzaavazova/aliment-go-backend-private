"""Справочники спеки: загрузка при старте, отказ на плохом файле, неизменность версии, guide ↔ `StepLink` (D97)."""

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from alimentgo.contract.schemas import ContractSchemas
from alimentgo.core.spec_paths import SpecPaths
from alimentgo.main import create_app
from alimentgo.reference.registry import GUIDES, PUBLISHED_SHA256, QUESTION_BANK_VERSION
from alimentgo.reference.store import ReferenceDataError, ReferenceStore
from tests.conftest import make_settings
from tests.support.paths import SPEC_DIR

GUIDE_SUFFIX = "_guide"
SPEC = SpecPaths.at(SPEC_DIR)


@pytest.fixture
def spec_copy(tmp_path: Path) -> SpecPaths:
    """Часть спеки, которую читает `ReferenceStore`, во временной папке: реальный `spec/` тесты не меняют."""
    root = tmp_path / "spec"
    shutil.copytree(SPEC.contract_dir, root / "contract")
    shutil.copytree(SPEC.openapi.parent, root / "docs" / "api")
    shutil.copytree(SPEC.question_bank_dir, root / "question_bank")
    (root / "docs" / "client").mkdir()
    for name in GUIDES.values():
        shutil.copy2(SPEC.client_docs_dir / name, root / "docs" / "client" / name)
    return SpecPaths.at(root)


def _load(spec: SpecPaths) -> ReferenceStore:
    return ReferenceStore.load(spec, ContractSchemas.load(spec))


def test_current_spec_loads() -> None:
    store = _load(SPEC)
    assert store.question_bank_version == QUESTION_BANK_VERSION
    assert store.question_bank.version == QUESTION_BANK_VERSION
    assert store.question_bank_json == SPEC.question_bank(QUESTION_BANK_VERSION).read_bytes()
    assert set(store.guides) == set(GUIDES)


# --- неизменность опубликованной версии (D53, D54) ---------------------------------------------------------------


def test_served_version_is_pinned() -> None:
    """Версию, которую отдаёт сервер, нельзя выпустить без записи хэша."""
    assert f"question_bank/{QUESTION_BANK_VERSION}.json" in PUBLISHED_SHA256


def test_served_guides_are_pinned() -> None:
    """Справочный PDF без версии: подмена файла должна быть видна в PR бэкенда, а не пройти молча."""
    for name in GUIDES.values():
        assert f"docs/client/{name}" in PUBLISHED_SHA256


@pytest.mark.parametrize("relative", sorted(PUBLISHED_SHA256))
def test_published_file_is_unchanged(relative: str) -> None:
    """Правка файла под той же версией — красный CI: клиент с этой версией в кэше правку не увидит.
    Законный путь — новая версия файла в спеке и новая запись в `PUBLISHED_SHA256`."""
    digest = hashlib.sha256((SPEC_DIR / relative).read_bytes()).hexdigest()
    assert digest == PUBLISHED_SHA256[relative], f"{relative} изменён под той же версией — нужна новая версия"


# --- справочные PDF ↔ StepLink -----------------------------------------------------------------------------------


def test_guides_match_step_links() -> None:
    """id файла — `StepLink` `<id>_guide` без суффикса (описание `guide_id` в openapi.yaml), в обе стороны:
    у каждой ссылки-файла есть файл, у каждого файла — ссылка, по которой его откроют."""
    schema = json.loads(SPEC.question_schema.read_text(encoding="utf-8"))
    links = schema["$defs"]["StepLink"]["enum"]
    guide_links = {link.removesuffix(GUIDE_SUFFIX) for link in links if link.endswith(GUIDE_SUFFIX)}
    assert guide_links == set(GUIDES)


# --- отказ при старте (D60) --------------------------------------------------------------------------------------


def test_missing_question_bank_version(spec_copy: SpecPaths) -> None:
    spec_copy.question_bank(QUESTION_BANK_VERSION).unlink()
    with pytest.raises(ReferenceDataError, match="нет файла справочника"):
        _load(spec_copy)


def test_question_bank_not_json(spec_copy: SpecPaths) -> None:
    spec_copy.question_bank(QUESTION_BANK_VERSION).write_text("{", encoding="utf-8")
    with pytest.raises(ReferenceDataError, match="не JSON"):
        _load(spec_copy)


def test_question_bank_breaks_schema(spec_copy: SpecPaths) -> None:
    path = spec_copy.question_bank(QUESTION_BANK_VERSION)
    bank = json.loads(path.read_text(encoding="utf-8"))
    marker = "значение-которого-нет-в-сообщении"
    bank["questions"][0]["type"] = marker
    path.write_text(json.dumps(bank, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ReferenceDataError, match="не проходит схему QuestionBank") as error:
        _load(spec_copy)
    assert marker not in str(error.value)


def test_question_bank_version_mismatch(spec_copy: SpecPaths) -> None:
    path = spec_copy.question_bank(QUESTION_BANK_VERSION)
    bank = json.loads(path.read_text(encoding="utf-8"))
    bank["version"] = "v999"
    path.write_text(json.dumps(bank, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ReferenceDataError, match="v999"):
        _load(spec_copy)


def test_missing_guide_file(spec_copy: SpecPaths) -> None:
    for name in GUIDES.values():
        (spec_copy.client_docs_dir / name).unlink()
    with pytest.raises(ReferenceDataError, match="нет файла справочника"):
        _load(spec_copy)


def test_guide_file_not_pdf(spec_copy: SpecPaths) -> None:
    for name in GUIDES.values():
        (spec_copy.client_docs_dir / name).write_bytes(b"PK\x03\x04 not a pdf")
    with pytest.raises(ReferenceDataError, match="не PDF"):
        _load(spec_copy)


def test_app_does_not_start_with_broken_reference(spec_copy: SpecPaths, jwt_keys: dict[str, str]) -> None:
    spec_copy.question_bank(QUESTION_BANK_VERSION).unlink()
    with pytest.raises(ReferenceDataError):
        create_app(make_settings(jwt_keys, SPEC_DIR=spec_copy.root))
