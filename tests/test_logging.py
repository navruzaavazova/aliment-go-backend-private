"""Логи без ПДн (nfr.md §1–2, запреты 2 и 8): ни значений `x-pii`-полей, ни ответа q7_1."""

import asyncio
import json
import logging

import httpx
import pytest
import structlog
from jsonschema import Draft202012Validator

from alimentgo.core.logging.pii import REDACTED, PiiRedactor, email_ref
from tests.support.contract import contract_schemas
from tests.support.facts_factory import FactsFactory, FactsSample
from tests.support.paths import SPEC_DIR


@pytest.fixture(scope="module")
def sample() -> FactsSample:
    return FactsFactory(SPEC_DIR / "contract").build()


def _log_lines(captured: str) -> list[dict[str, object]]:
    return [json.loads(line) for line in captured.splitlines() if line.startswith("{")]


def test_sample_is_valid_and_covers_every_pii_field(sample: FactsSample) -> None:
    schemas = contract_schemas()
    facts_uri = (SPEC_DIR / "contract" / "facts.schema.json").resolve().as_uri()
    Draft202012Validator({"$ref": facts_uri}, registry=schemas.registry).validate(sample.facts)
    marks = PiiRedactor.from_schema(SPEC_DIR / "contract" / "facts.schema.json").marks
    uncovered = {p for p, pii in marks.items() if pii and p not in sample.visited and p not in sample.skipped}
    assert not uncovered, f"поля с x-pii не заполнены фикстурой: {sorted(uncovered)}"
    assert len(sample.markers) >= 40
    q71 = sample.facts["situation"]["clarifications"][0]
    assert q71["question_id"] == "q7_1"
    assert q71["answer"] in sample.markers


def test_redactor_keeps_non_pii(sample: FactsSample) -> None:
    redactor = PiiRedactor.from_schema(SPEC_DIR / "contract" / "facts.schema.json")
    redacted = redactor.redact(sample.facts)
    dumped = json.dumps(redacted, ensure_ascii=False)
    assert not [m for m in sample.markers if m in dumped]
    assert redacted["schema_version"] == sample.facts["schema_version"]
    assert redacted["situation"]["clarifications"][0]["answer"] == REDACTED
    assert redacted["situation"]["clarifications"][0]["question_id"] == "q7_1"


def test_unknown_keys_are_redacted() -> None:
    redactor = PiiRedactor.from_schema(SPEC_DIR / "contract" / "facts.schema.json")
    assert redactor.redact({"unexpected": "Иванов", "debtor": {"nickname": "Ваня"}}) == {
        "unexpected": REDACTED,
        "debtor": {"nickname": REDACTED},
    }


async def test_logs_have_no_pii(
    client: httpx.AsyncClient, sample: FactsSample, capfd: pytest.CaptureFixture[str]
) -> None:
    capfd.readouterr()
    # (а) событие с facts — через фильтр
    assert (await client.post("/probe/log-facts", json=sample.facts)).status_code == 200
    # (б) ошибка валидации запроса с ПДн в теле
    bad = {"answers": [{"question_id": sample.markers[0], "value": sample.markers[1]}], "facts": sample.facts}
    response = await client.post("/probe/validate", json=bad)
    assert response.status_code == 422
    # (в) исключение с ПДн в тексте
    assert (await client.get("/probe/boom", params={"marker": sample.markers[2]})).status_code == 500

    captured = capfd.readouterr().out
    leaked = [m for m in sample.markers if m in captured or m in response.text]
    assert not leaked, f"в логе или ответе ПДн: {leaked[:5]}"
    events = {line["event"] for line in _log_lines(captured)}
    assert {"facts_snapshot", "request", "unhandled_exception"} <= events


async def test_request_log_fields(client: httpx.AsyncClient, capfd: pytest.CaptureFixture[str]) -> None:
    capfd.readouterr()
    await client.get("/probe/ok", params={"q": "piimark-query"}, headers={"X-Contract-Version": "0.2"})
    await client.get("/probe/ok", headers={"X-Contract-Version": "Иванов".encode()})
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
