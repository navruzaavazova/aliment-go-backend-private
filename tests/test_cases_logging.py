"""Логи дел без ПДн (domain/cases.md §6, nfr.md §2, запреты 2 и 8): ни значений `x-pii`-полей `facts`, ни ответа
q7_1, ни `custom_title`, ни имени должника — ни в логе, ни в теле `422`."""

import json
import uuid

import httpx
import pytest

from alimentgo.auth.tokens import KeyRing
from alimentgo.core.logging.pii import CLARIFICATION_ANSWER, PiiRedactor
from tests.support.cases import CasesApi, detail, set_status
from tests.support.facts_factory import FactsFactory
from tests.support.paths import SPEC_DIR

pytestmark = pytest.mark.usefixtures("clean_database")

TITLE = "piimark-title-5101"


def test_q71_answer_is_pii_in_schema() -> None:
    """С контракта 0.4 ответ q7_1 помечен в самой схеме (D93, D101); правило фильтра сверх схемы — страховка."""
    factory = FactsFactory(SPEC_DIR / "contract")
    redactor = PiiRedactor.from_schema(SPEC_DIR / "contract" / "facts.schema.json")
    assert redactor.rules[CLARIFICATION_ANSWER].pii is True
    schema = json.loads((SPEC_DIR / "contract" / "facts.schema.json").read_text(encoding="utf-8"))
    answer = schema["properties"]["situation"]["properties"]["clarifications"]["items"]["properties"]["answer"]
    assert answer["x-pii"] is True
    assert factory.is_pii(CLARIFICATION_ANSWER)


async def test_cases_logs_have_no_pii(
    client: httpx.AsyncClient, clean_database: str, key_ring: KeyRing, capfd: pytest.CaptureFixture[str]
) -> None:
    samples = FactsFactory(SPEC_DIR / "contract").build_all()
    markers = [marker for sample in samples for marker in sample.markers]
    api = CasesApi.for_new_account(client, clean_database, key_ring)
    capfd.readouterr()

    case_ids: list[str] = []
    for sample in samples:
        created = await api.create({"facts": sample.facts}, key=str(uuid.uuid4()))
        assert created.status_code == 201, detail(created)
        case_ids.append(created.json()["id"])
        patched = await api.patch_facts(created.json()["id"], sample.facts)
        assert patched.status_code == 200
    first = case_ids[0]
    q71 = samples[0].facts["situation"]["clarifications"][0]
    assert q71["question_id"] == "q7_1"

    # `422` со значениями-маркерами: тип не тот, формат не тот, незнакомый ключ рядом со значением.
    bad_values = [
        {"debtor": {"full_name": 1, "birth_date": "piimark-bad-5102"}},
        {"submissions": [{"template_id": "req_ip_status_info", "submitted_at": "2026-11-02", "channel": "post",
                          "tracking_number": "piimark-bad-5103"}]},
        {"debtor": {"nickname": "piimark-bad-5104"}},
        {"situation": {"clarifications": [{"question_id": "q7_1", "answer": "piimark-bad-5105", "extra": 1}]}},
    ]  # fmt: skip
    for body in bad_values:
        for response in (await api.patch_facts(first, body), await api.create({"facts": body})):
            assert response.status_code == 422
            assert "piimark" not in response.text, response.text
    markers += ["piimark-bad-5102", "piimark-bad-5103", "piimark-bad-5104", "piimark-bad-5105"]

    await api.update(first, {"custom_title": TITLE})
    await api.list()
    await api.get(first)
    set_status(clean_database, first, "active")
    await api.update(first, {"status": "archived"})
    await api.delete(case_ids[-1])

    captured = capfd.readouterr().out
    events = [json.loads(line) for line in captured.splitlines() if line.startswith("{")]
    assert {"case_created", "case_deleted"} <= {event["event"] for event in events}
    assert len([event for event in events if event["event"] == "request"]) >= 2 * len(samples) + 8
    leaked = [value for value in [*markers, TITLE] if value in captured]
    assert not leaked, f"в логе: {leaked}"
    assert not [event for event in events if "facts" in event or "custom_title" in event]
    names = [sample.facts["debtor"]["full_name"] for sample in samples]
    assert not [name for name in names if name.split()[0] in captured]
