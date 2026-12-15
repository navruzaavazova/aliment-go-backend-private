"""Логи без ПДн (nfr.md §1–2, запреты 2 и 8): ни значений `x-pii`-полей, ни ответа q7_1."""

import asyncio
import json
import logging
from pathlib import Path

import httpx
import pytest
import structlog
from jsonschema import Draft202012Validator

from alimentgo.core.logging.pii import CLARIFICATION_ANSWER, REDACTED, PiiRedactor, email_ref
from tests.support.contract import contract_schemas
from tests.support.facts_factory import FactsFactory, FactsSample
from tests.support.paths import SPEC_DIR


@pytest.fixture(scope="module")
def samples() -> list[FactsSample]:
    return FactsFactory(SPEC_DIR / "contract").build_all()


@pytest.fixture(scope="module")
def redactor() -> PiiRedactor:
    return PiiRedactor.from_schema(SPEC_DIR / "contract" / "facts.schema.json")


def _log_lines(captured: str) -> list[dict[str, object]]:
    return [json.loads(line) for line in captured.splitlines() if line.startswith("{")]


def _all_markers(samples: list[FactsSample]) -> list[str]:
    return [marker for sample in samples for marker in sample.markers]


def test_samples_are_valid_and_cover_every_pii_field(samples: list[FactsSample]) -> None:
    schemas = contract_schemas()
    facts_uri = (SPEC_DIR / "contract" / "facts.schema.json").resolve().as_uri()
    validator = Draft202012Validator({"$ref": facts_uri}, registry=schemas.registry)
    for sample in samples:
        validator.validate(sample.facts)
    pii_paths = FactsFactory(SPEC_DIR / "contract").pii_paths
    filled = set().union(*(sample.filled for sample in samples))
    uncovered = sorted(p for p in pii_paths if not any(f == p or f.startswith((f"{p}.", f"{p}[]")) for f in filled))
    assert not uncovered, f"поля с x-pii не заполнены маркером ни в одном сэмпле: {uncovered}"
    assert len(pii_paths) >= 40
    assert len(set(_all_markers(samples))) == len(_all_markers(samples))
    # Раскрытия `text` у FollowUpAnswer — свободный текст (D93): заполнены маркером.
    assert {"debtor_profile.sick_leave.text", "blocks.admin_claim.last_reply.text"} <= filled
    q71 = samples[0].facts["situation"]["clarifications"][0]
    assert q71["question_id"] == "q7_1"
    assert q71["answer"] in samples[0].markers


def test_redactor_agrees_with_reference(redactor: PiiRedactor) -> None:
    """Два независимых обхода схемы — фильтра и фабрики — сходятся в том, что считать ПДн."""
    factory = FactsFactory(SPEC_DIR / "contract")
    closed = {path for path, rule in redactor.rules.items() if rule.pii}
    assert not [p for p in factory.pii_paths if p not in closed and p != CLARIFICATION_ANSWER]
    assert not [p for p in closed if not factory.is_pii(p)]


def test_redactor_hides_every_marker(samples: list[FactsSample], redactor: PiiRedactor) -> None:
    for sample in samples:
        dumped = json.dumps(redactor.redact(sample.facts), ensure_ascii=False)
        assert not [m for m in sample.markers if m in dumped]


def test_redactor_keeps_non_pii(samples: list[FactsSample], redactor: PiiRedactor) -> None:
    facts = samples[0].facts
    redacted = redactor.redact(facts)
    assert redacted["schema_version"] == facts["schema_version"]
    assert redacted["situation"]["clarifications"][0]["answer"] == REDACTED
    assert redacted["situation"]["clarifications"][0]["question_id"] == "q7_1"
    assert redacted["submissions"][0]["template_id"] == facts["submissions"][0]["template_id"]


def test_unknown_keys_are_redacted(redactor: PiiRedactor) -> None:
    assert redactor.redact({"unexpected": "Иванов", "debtor": {"nickname": "Ваня", "Петров": 1}}) == {
        REDACTED: REDACTED,
        "debtor": {REDACTED: REDACTED, f"{REDACTED}#2": REDACTED},
    }


@pytest.mark.parametrize(
    "facts",
    [
        {"blocks": "Иванов Иван паспорт 4510 123456"},
        {"alimony": {"kind": "Иванов Иван Иванович"}},
        {"property": "Иванов"},
        {"submissions": ["Иванов"]},
        {"situation": {"clarifications": "Иванов"}},
        {"submissions": [{"template_id": "Иванов"}]},
        {"enforcement": {"in_fssp_database": 4510123456}},
        {"submissions": [{"template_id": 4510123456}]},
        {"schema_version": "Иванов"},
    ],
)
def test_invalid_facts_values_are_redacted(redactor: PiiRedactor, facts: dict[str, object]) -> None:
    """Путь с `x-pii: false` пропускает только значения, допустимые схемой листа (фильтр — страховка для 422)."""
    dumped = json.dumps(redactor.redact(facts), ensure_ascii=False)
    assert "Иванов" not in dumped
    assert "4510123456" not in dumped


def test_pii_mark_is_or_of_ref_site_and_target(tmp_path: Path) -> None:
    """`{"$ref": T(x-pii: true), "x-pii": false}` — ПДн: `true` у места ссылки или у цели побеждает."""
    schema = {
        "type": "object",
        "properties": {
            "site_false": {"$ref": "#/$defs/Pii", "x-pii": False},
            "site_true": {"$ref": "#/$defs/Open", "x-pii": True},
            "open": {"$ref": "#/$defs/Open"},
        },
        "$defs": {
            "Pii": {"type": "string", "enum": ["a"], "x-pii": True},
            "Open": {"type": "string", "enum": ["a"], "x-pii": False},
        },
    }
    path = tmp_path / "facts.schema.json"
    path.write_text(json.dumps(schema), encoding="utf-8")
    redacted = PiiRedactor.from_schema(path).redact({"site_false": "a", "site_true": "a", "open": "a"})
    assert redacted == {"site_false": REDACTED, "site_true": REDACTED, "open": "a"}


async def test_logs_have_no_pii(
    client: httpx.AsyncClient, samples: list[FactsSample], capfd: pytest.CaptureFixture[str]
) -> None:
    capfd.readouterr()
    # (а) событие с facts — через фильтр, каждый сэмпл
    for sample in samples:
        assert (await client.post("/probe/log-facts", json=sample.facts)).status_code == 200
    # (б) ошибка валидации запроса с ПДн в теле
    first = samples[0]
    bad = {"answers": [{"question_id": first.markers[0], "value": first.markers[1]}], "facts": first.facts}
    response = await client.post("/probe/validate", json=bad)
    assert response.status_code == 422
    # (в) исключение с ПДн в тексте
    assert (await client.get("/probe/boom", params={"marker": first.markers[2]})).status_code == 500

    captured = capfd.readouterr().out
    leaked = [m for m in _all_markers(samples) if m in captured or m in response.text]
    assert not leaked, f"в логе или ответе ПДн: {leaked[:5]}"
    events = {line["event"] for line in _log_lines(captured)}
    assert {"facts_snapshot", "request", "unhandled_exception"} <= events


async def test_request_log_fields(client: httpx.AsyncClient, capfd: pytest.CaptureFixture[str]) -> None:
    capfd.readouterr()
    await client.get("/probe/ok", params={"q": "piimark-query"}, headers={"X-Contract-Version": "0.2"})
    await client.get("/probe/ok", headers={b"X-Contract-Version": "Иванов".encode()})
    lines = [line for line in _log_lines(capfd.readouterr().out) if line["event"] == "request"]
    assert set(lines[0]) == {
        "event", "level", "logger", "timestamp", "request_id",
        "method", "path", "status", "duration_ms", "contract_version", "account_id",
    }  # fmt: skip
    assert lines[0]["path"] == "/probe/ok"
    assert lines[0]["contract_version"] == "0.2"
    assert lines[1]["status"] == 426
    assert lines[1]["contract_version"] == "invalid"
    assert "piimark-query" not in json.dumps(lines, ensure_ascii=False)


async def _fail(marker: str) -> None:
    raise RuntimeError(f"сбой со значением {marker}")


@pytest.mark.usefixtures("app")  # create_app настраивает логи
async def test_exception_text_is_not_logged(capfd: pytest.CaptureFixture[str]) -> None:
    """Ни записи стандартного logging (uvicorn, asyncio, библиотеки), ни события structlog не выводят текст ошибки."""
    marker = "piimark-exc-0001"
    capfd.readouterr()
    try:
        raise RuntimeError(f"сбой со значением {marker}")
    except RuntimeError as exc:
        logging.getLogger("uvicorn.error").error("Exception in ASGI application", exc_info=exc)
        logging.getLogger("some.library").exception("ошибка")
        structlog.get_logger("alimentgo.test").error("failed", exc_info=True)
    # asyncio пишет repr задачи в текст сообщения: `exception=RuntimeError('…')`.
    task = asyncio.ensure_future(_fail(marker))
    await asyncio.gather(task, return_exceptions=True)
    loop = asyncio.get_running_loop()
    assert loop.get_exception_handler() is None  # иначе вызов ниже не дойдёт до логгера asyncio
    loop.call_exception_handler(
        {"message": "Task exception was never retrieved", "exception": task.exception(), "future": task}
    )

    captured = capfd.readouterr().out
    assert marker not in captured
    lines = _log_lines(captured)
    assert len(lines) == 4
    for line in lines:
        assert line["exc_type"] == "RuntimeError"
        assert str(line["where"]).endswith(("test_exception_text_is_not_logged", "_fail"))
        assert "exc_info" not in line
    assert lines[3] == {**lines[3], "logger": "asyncio", "event": "Task exception was never retrieved"}


def test_email_ref_is_stable_and_opaque() -> None:
    key = b"k" * 32
    assert email_ref(" User@Example.ru ", key) == email_ref("user@example.ru", key)
    assert "example" not in email_ref("user@example.ru", key)
    assert email_ref("user@example.ru", key) != email_ref("user@example.ru", b"other-key")
