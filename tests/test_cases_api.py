"""Шесть операций дела (domain/cases.md §2–7, D44, D45, D51, D63, D70, D84, D90, D91, D101).

Каждый ответ проходит схему своей операции (`CasesApi`). Ходов в B3 нет: `active` и `archived` — фикстурой в БД.
"""

import asyncio
import uuid
from datetime import datetime, timedelta
from typing import Any

import httpx
import pytest

from alimentgo.auth.tokens import KeyRing
from alimentgo.cases.facts import MAX_DEPTH
from alimentgo.core.config import Settings
from alimentgo.jobs.purge_expired import run
from tests.support.cases import API, CasesApi, detail, set_status
from tests.support.clock import FakeClock
from tests.support.mail import FakeMailSender
from tests.test_auth_api import PASSWORD, _db, bearer, register_and_verify

pytestmark = pytest.mark.usefixtures("clean_database")


@pytest.fixture
def api(client: httpx.AsyncClient, clean_database: str, key_ring: KeyRing) -> CasesApi:
    return CasesApi.for_new_account(client, clean_database, key_ring)


@pytest.fixture
def other(client: httpx.AsyncClient, clean_database: str, key_ring: KeyRing) -> CasesApi:
    return CasesApi.for_new_account(client, clean_database, key_ring)


def submission(**overrides: Any) -> dict[str, Any]:
    return {"template_id": "req_ip_status_info", "submitted_at": "2026-11-02", "channel": "in_person", **overrides}


def at(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value is not None else None


# --- createCase ------------------------------------------------------------------------------------------------------


async def test_create_empty_case(api: CasesApi, clock: FakeClock) -> None:
    case = await api.create_ok()
    assert case["status"] == "draft"
    assert case["title"] == "Новое дело"
    assert case["custom_title"] is None
    assert case["archived_at"] is None
    assert case["facts"] == {"schema_version": 1}
    assert at(case["created_at"]) == at(case["updated_at"]) == clock()
    # Поля следующих эпиков — пустые по контракту (roadmap.md §2).
    assert (case["plan_status"], case["next_action"], case["active_turn_id"], case["last_turn"]) == (
        "none",
        None,
        None,
        None,
    )
    assert case["submission_tracks"] == []
    assert case["digest"] == {
        "debtor_short_name": None,
        "submissions": 0,
        "plan_version": None,
        "documents": 0,
        "counts": {"appeals": 0, "missing_data": 0, "ready_to_submit": 0, "awaiting_reply": 0},
        "nearest_reply": None,
        "facts_updated_at": None,
    }


async def test_create_with_facts(api: CasesApi, clock: FakeClock) -> None:
    """Гость после входа и отложенное создание — тот же `createCase` со снимком анкеты (D45, D50, D51)."""
    case = await api.create_ok(
        {"debtor": {"full_name": "Синтетов Пётр Ильич", "birth_date": None}, "submissions": [submission()]}
    )
    assert case["facts"]["schema_version"] == 1  # текущая версия — сервером
    assert case["facts"]["debtor"] == {"full_name": "Синтетов Пётр Ильич", "birth_date": None}
    assert uuid.UUID(case["facts"]["submissions"][0]["id"])
    assert case["digest"]["debtor_short_name"] == "Синтетов П. И."
    assert case["digest"]["submissions"] == 1
    assert at(case["digest"]["facts_updated_at"]) == at(case["created_at"]) == clock()
    fetched = (await api.get(case["id"])).json()
    assert fetched == case


async def test_create_body_variants(api: CasesApi) -> None:
    assert (await api.create({})).status_code == 201
    assert (await api.create({"facts": {}})).json()["digest"]["facts_updated_at"] is not None  # факты пришли
    for body, fields in [
        ({"facts": {"nickname": "x"}}, ["facts.nickname"]),
        ({"facts": {"schema_version": 2}}, ["facts.schema_version"]),
        ({"facts": None}, ["facts"]),
        ({"facts": []}, ["facts"]),
        ([], []),
    ]:
        response = await api.create(body)
        assert (response.status_code, detail(response)["code"], detail(response)["fields"]) == (
            422,
            "validation_error",
            fields,
        )
    broken = await api.client.post(
        API + "/cases", content=b"{oops", headers={**api.headers, "Content-Type": "application/json"}
    )
    assert (broken.status_code, detail(broken)["fields"]) == (422, [])
    assert len((await api.list()).json()["items"]) == 2


async def test_create_body_is_strict(api: CasesApi) -> None:
    """Тело `createCase` строгое (openapi, D101): лишний ключ — `422` с его путём, и у повтора тоже."""
    for body, fields in [
        ({"facts": {}, "extra": 1}, ["extra"]),
        ({"title": "x", "status": "active"}, ["status", "title"]),
    ]:
        response = await api.create(body)
        assert (response.status_code, detail(response)["code"], detail(response)["fields"]) == (
            422,
            "validation_error",
            fields,
        )
    key = str(uuid.uuid4())
    first = await api.create({"facts": {}}, key=key)
    assert first.status_code == 201
    assert (await api.create({"facts": {}, "extra": 1}, key=key)).status_code == 422
    assert len((await api.list()).json()["items"]) == 1


async def test_create_idempotency(api: CasesApi, other: CasesApi) -> None:
    key = str(uuid.uuid4())
    first = await api.create({"facts": {"debtor": {"full_name": "Первый"}}}, key=key)
    assert first.status_code == 201
    # Повтор с выросшим снимком — то же дело с фактами первого запроса, второго нет (D45, D91 п. 1).
    again = await api.create({"facts": {"debtor": {"full_name": "Второй"}, "writ": {"number": "7"}}}, key=key)
    assert again.status_code == 201
    assert again.json() == first.json()
    # Тело повтора не проверяется: даже невалидное.
    assert (await api.create({"facts": {"nickname": "x"}}, key=key)).json()["id"] == first.json()["id"]
    assert len((await api.list()).json()["items"]) == 1
    # Область ключа — аккаунт: у другого аккаунта тот же ключ — своё дело.
    assert (await other.create(key=key)).json()["id"] != first.json()["id"]
    # Без ключа — каждый раз новое дело.
    assert (await api.create()).json()["id"] != (await api.create()).json()["id"]
    assert len((await api.list()).json()["items"]) == 3


async def test_create_invalid_key_and_failed_create_keeps_key_free(api: CasesApi) -> None:
    bad = await api.create(key="not-a-uuid")
    assert (bad.status_code, detail(bad)["fields"]) == (422, ["Idempotency-Key"])
    key = str(uuid.uuid4())
    assert (await api.create({"facts": {"nickname": "x"}}, key=key)).status_code == 422
    ok = await api.create({"facts": {}}, key=key)  # провал откатил и ключ
    assert ok.status_code == 201


async def test_create_after_delete_with_same_key_creates_new(api: CasesApi, clean_database: str) -> None:
    key = str(uuid.uuid4())
    first = (await api.create(key=key)).json()
    assert (await api.delete(first["id"])).status_code == 204
    assert _db(clean_database, "SELECT count(*) FROM idempotency_keys")[0][0] == 0
    second = await api.create(key=key)
    assert second.status_code == 201
    assert second.json()["id"] != first["id"]


# --- три состояния поля ----------------------------------------------------------------------------------------------


async def test_null_absent_and_empty_array_differ(api: CasesApi) -> None:
    """`null` — «не знаю», ключа нет — «не трогал», `[]` — «ничего» (D44, Q57, D91 п. 4)."""
    case = await api.create_ok({"debtor": {"full_name": None}, "property": []})
    patched = await api.patch_facts(case["id"], {"debtor": {"birth_date": None}, "bailiff_work": {"problems": []}})
    assert patched.status_code == 200
    facts = (await api.get(case["id"])).json()["facts"]
    assert facts["debtor"] == {"full_name": None, "birth_date": None}
    assert "address_actual" not in facts["debtor"]
    assert facts["property"] == []
    assert facts["bailiff_work"] == {"problems": []}
    assert "writ" not in facts


# --- patchCaseFacts --------------------------------------------------------------------------------------------------


async def test_patch_facts_merge_and_timestamps(api: CasesApi, clock: FakeClock) -> None:
    case = await api.create_ok()
    clock.advance(minutes=5)
    patched = (await api.patch_facts(case["id"], {"debtor": {"full_name": "Синтетов Пётр"}})).json()
    assert at(patched["updated_at"]) == at(patched["digest"]["facts_updated_at"]) == clock()
    assert patched["digest"]["debtor_short_name"] == "Синтетов П."
    # Патч без изменений — без записи: время не двигается.
    clock.advance(minutes=5)
    same = (await api.patch_facts(case["id"], {"debtor": {"full_name": "Синтетов Пётр"}})).json()
    assert same["updated_at"] == patched["updated_at"]
    assert same["digest"]["facts_updated_at"] == patched["digest"]["facts_updated_at"]
    empty = (await api.patch_facts(case["id"], {})).json()
    assert empty["updated_at"] == patched["updated_at"]


async def test_patch_facts_validation(api: CasesApi) -> None:
    case = await api.create_ok({"debtor": {"full_name": "Синтетов"}})
    for body, fields in [
        ({"debtor": {"nickname": "x"}}, ["debtor.nickname"]),
        ({"unknown_section": {}}, ["unknown_section"]),
        ({"schema_version": 2}, ["schema_version"]),
        ({"submissions": [submission(channel="post", tracking_number="12345")]}, ["submissions.0.tracking_number"]),
        ({"children": None}, ["children"]),
        ([1, 2], []),
        ("text", []),
    ]:
        response = await api.patch_facts(case["id"], body)
        assert (response.status_code, detail(response)["code"], detail(response)["fields"]) == (
            422,
            "validation_error",
            fields,
        )
    broken = await api.patch_facts(case["id"], content=b'{"debtor": NaN}')
    assert (broken.status_code, detail(broken)["fields"]) == (422, [])
    empty = await api.patch_facts(case["id"], content=b"")
    assert empty.status_code == 422
    # Провал не тронул факты.
    assert (await api.get(case["id"])).json()["facts"] == {"schema_version": 1, "debtor": {"full_name": "Синтетов"}}


def raw_json(api: CasesApi, method: str, path: str, content: bytes, content_type: str) -> Any:
    return api.client.request(
        method, API + path, content=content, headers={**api.headers, "Content-Type": content_type}
    )


async def test_text_postgres_rejects_is_422_with_path(api: CasesApi) -> None:
    """`\\u0000` и одиночный суррогат схема пропускает, JSONB — нет: `422` с путём поля, не `500`."""
    case = await api.create_ok({"debtor": {"full_name": "Синтетов"}})
    patch = "/cases/" + case["id"] + "/facts"
    for content, fields in [
        (rb'{"debtor": {"full_name": "a\u0000b"}}', ["debtor.full_name"]),
        (rb'{"debtor": {"full_name": "a\ud800b"}}', ["debtor.full_name"]),
        (rb'{"children": [{"full_name": "x\u0000", "birth_date": "2020-01-01"}]}', ["children.0.full_name"]),
        (rb'{"debtor": {"a\u0000": 1}}', ["debtor"]),  # плохой ключ — путь объекта, имя ключа не отдаём
        (rb'{"a\ud800": 1}', []),
    ]:
        response = await raw_json(api, "PATCH", patch, content, "application/merge-patch+json")
        assert (response.status_code, detail(response)["code"], detail(response)["fields"]) == (
            422,
            "validation_error",
            fields,
        )
    created = await raw_json(api, "POST", "/cases", rb'{"facts": {"writ": {"number": "1\u0000"}}}', "application/json")
    assert (created.status_code, detail(created)["fields"]) == (422, ["facts.writ.number"])
    surrogate_key = await raw_json(api, "POST", "/cases", rb'{"facts": {}, "\udc00": 1}', "application/json")
    assert (surrogate_key.status_code, detail(surrogate_key)["fields"]) == (422, [])
    for content in (rb'{"custom_title": "a\u0000"}', rb'{"custom_title": "a\ud800"}'):
        titled = await raw_json(api, "PATCH", "/cases/" + case["id"], content, "application/merge-patch+json")
        assert (titled.status_code, detail(titled)["fields"]) == (422, ["custom_title"])
    assert (await api.get(case["id"])).json()["facts"] == {"schema_version": 1, "debtor": {"full_name": "Синтетов"}}
    assert len((await api.list()).json()["items"]) == 1


@pytest.mark.parametrize("depth", [MAX_DEPTH + 1, 100_000])
async def test_deeply_nested_body_is_422(api: CasesApi, depth: int) -> None:
    """Глубже `MAX_DEPTH` (32) — `422` с пустым `fields`; `facts` по схеме — 6 уровней. 100 000 — `RecursionError`
    у `json.loads`, тоже `422`, не `500`. `updateCase` читает тело FastAPI: там 100 000 — `400` фреймворка
    (сквозное для всех тел-моделей, вне B3 — 03-dev-notes)."""
    case = await api.create_ok()
    nested = b'{"debtor": ' + b"[" * depth + b"]" * depth + b"}"
    requests = [
        ("PATCH", "/cases/" + case["id"] + "/facts", "application/merge-patch+json", nested),
        ("POST", "/cases", "application/json", b'{"facts": ' + nested + b"}"),
    ]
    if depth == MAX_DEPTH + 1:
        requests.append(
            ("PATCH", "/cases/" + case["id"], "application/merge-patch+json", b'{"custom_title": ' + nested + b"}")
        )
    for method, path, content_type, content in requests:
        response = await raw_json(api, method, path, content, content_type)
        assert (response.status_code, detail(response)["code"]) == (422, "validation_error"), (method, path)
    assert len((await api.list()).json()["items"]) == 1


async def test_concurrent_patches_and_creates_keep_every_change(api: CasesApi) -> None:
    """Гонки: параллельные `patchCaseFacts` по разным полям не теряют изменений (`FOR UPDATE`); параллельные
    `createCase` с одним ключом — одно дело (`ON CONFLICT` у ключа идемпотентности)."""
    case = await api.create_ok()
    patches = [
        {"debtor": {"full_name": "Синтетов"}},
        {"debtor": {"birth_date": "1990-01-01"}},
        {"writ": {"number": "7"}},
        {"children": []},
    ]
    responses = await asyncio.gather(*(api.patch_facts(case["id"], patch) for patch in patches))
    assert [response.status_code for response in responses] == [200] * 4
    facts = (await api.get(case["id"])).json()["facts"]
    assert facts["debtor"] == {"full_name": "Синтетов", "birth_date": "1990-01-01"}
    assert (facts["writ"], facts["children"]) == ({"number": "7"}, [])

    key = str(uuid.uuid4())
    created = await asyncio.gather(*(api.create({"facts": {}}, key=key) for _ in range(3)))
    assert [response.status_code for response in created] == [201] * 3
    assert len({response.json()["id"] for response in created}) == 1
    assert len((await api.list()).json()["items"]) == 2


async def test_patch_facts_post_without_tracking_number(api: CasesApi) -> None:
    """Обязательность `tracking_number` при `post` здесь не проверяется (D67)."""
    case = await api.create_ok()
    response = await api.patch_facts(case["id"], {"submissions": [submission(channel="post")]})
    assert response.status_code == 200


async def test_submission_ids(api: CasesApi) -> None:
    case = await api.create_ok({"submissions": [submission()]})
    first_id = case["facts"]["submissions"][0]["id"]
    # Массив целиком: прежняя подача с `id` сохраняет его, новая получает свой (D63).
    patched = (
        await api.patch_facts(case["id"], {"submissions": [submission(id=first_id), submission(channel="post")]})
    ).json()
    ids = [item["id"] for item in patched["facts"]["submissions"]]
    assert ids[0] == first_id
    assert uuid.UUID(ids[1])
    assert ids[1] != first_id
    assert patched["digest"]["submissions"] == 2
    # Незнакомый клиенту `id` сохраняется как есть (D63 буквально); дубль — `422` с путём.
    foreign = str(uuid.uuid4())
    kept = (await api.patch_facts(case["id"], {"submissions": [submission(id=foreign)]})).json()
    assert kept["facts"]["submissions"][0]["id"] == foreign
    duplicate = await api.patch_facts(case["id"], {"submissions": [submission(id=foreign), submission(id=foreign)]})
    assert (duplicate.status_code, detail(duplicate)["fields"]) == (422, ["submissions.1.id"])


async def test_patch_ready_case_keeps_hidden_fields(api: CasesApi) -> None:
    """Правка готового дела шлёт разницу: скрытое поле, которого нет в патче, не стирается (D84)."""
    case = await api.create_ok({"enforcement": {"writ_sent": True, "writ_received_at": "2026-01-15"}})
    patched = (await api.patch_facts(case["id"], {"enforcement": {"writ_sent": False}})).json()
    assert patched["facts"]["enforcement"] == {"writ_sent": False, "writ_received_at": "2026-01-15"}


async def test_patch_facts_archived_and_missing(api: CasesApi, other: CasesApi, clean_database: str) -> None:
    case = await api.create_ok()
    set_status(clean_database, case["id"], "archived", archived_at=datetime.now().astimezone())
    archived = await api.patch_facts(case["id"], {"debtor": {"full_name": None}})
    assert (archived.status_code, detail(archived)["code"]) == (409, "case_archived")
    for response in (
        await other.patch_facts(case["id"], {}),
        await api.patch_facts(str(uuid.uuid4()), {}),
        await api.patch_facts("not-a-uuid", {}),
    ):
        assert (response.status_code, detail(response)["code"]) == (404, "case_not_found")


# --- getCase / listCases ---------------------------------------------------------------------------------------------


async def test_get_foreign_missing_and_bad_id(api: CasesApi, other: CasesApi) -> None:
    case = await api.create_ok()
    for response in (await other.get(case["id"]), await api.get(str(uuid.uuid4())), await api.get("not-a-uuid")):
        assert (response.status_code, detail(response)["code"]) == (404, "case_not_found")


async def test_list_cases(api: CasesApi, other: CasesApi, clock: FakeClock) -> None:
    assert (await api.list()).json() == {"items": []}
    first = await api.create_ok({"debtor": {"full_name": "Синтетов Пётр Ильич"}})
    clock.advance(minutes=1)
    second = await api.create_ok()
    await other.create_ok()
    items = (await api.list()).json()["items"]
    assert [item["id"] for item in items] == [second["id"], first["id"]]  # новые сверху
    assert "facts" not in items[1]
    assert "submission_tracks" not in items[1]
    assert items[1]["digest"]["debtor_short_name"] == "Синтетов П. И."
    # Правка поднимает дело наверх.
    clock.advance(minutes=1)
    await api.patch_facts(first["id"], {"writ": {"number": "1"}})
    assert [item["id"] for item in (await api.list()).json()["items"]] == [first["id"], second["id"]]


# --- updateCase ------------------------------------------------------------------------------------------------------


async def test_custom_title(api: CasesApi, clock: FakeClock) -> None:
    case = await api.create_ok()
    clock.advance(minutes=1)
    renamed = (await api.update(case["id"], {"custom_title": "  Своё название  "})).json()
    assert renamed["custom_title"] == "Своё название"
    assert renamed["title"] == "Новое дело"  # название из плана не меняется
    assert at(renamed["updated_at"]) == clock()
    clock.advance(minutes=1)
    assert (await api.update(case["id"], {"custom_title": "Своё название"})).json()["updated_at"] == renamed[
        "updated_at"
    ]
    reset = (await api.update(case["id"], {"custom_title": None})).json()
    assert reset["custom_title"] is None
    # `maxLength: 60` — по значению как прислано, до обрезки (cases.md §4): 59 символов с пробелами по краям — `422`.
    for title in ("   ", "", "x" * 61, "  " + "x" * 59):
        body = {"custom_title": title}
        response = await api.update(case["id"], body)
        assert (response.status_code, detail(response)["fields"]) == (422, ["custom_title"])


async def test_update_body_validation(api: CasesApi) -> None:
    case = await api.create_ok()
    for body, fields in [
        ({}, []),
        ({"title": "x"}, ["title"]),
        ({"status": "draft"}, ["status"]),
        ({"status": None}, ["status"]),
    ]:
        response = await api.update(case["id"], body)
        assert (response.status_code, detail(response)["code"], detail(response)["fields"]) == (
            422,
            "validation_error",
            fields,
        )


async def test_status_transitions(api: CasesApi, clean_database: str, clock: FakeClock) -> None:
    case = await api.create_ok()
    # Черновик не завершить и не «вернуть»: `active` он становится только итогом хода (D90 п. 9).
    for status in ("archived", "active"):
        response = await api.update(case["id"], {"status": status})
        assert (response.status_code, detail(response)["fields"]) == (422, ["status"])
    set_status(clean_database, case["id"], "active")
    clock.advance(minutes=1)
    archived = (await api.update(case["id"], {"status": "archived"})).json()
    assert (archived["status"], at(archived["archived_at"]), at(archived["updated_at"])) == (
        "archived",
        clock(),
        clock(),
    )
    # Тот же статус — `200` без изменений.
    clock.advance(minutes=1)
    again = await api.update(case["id"], {"status": "archived"})
    assert again.status_code == 200
    assert again.json() == archived
    # Завершённое — только чтение: `custom_title` и `facts` — `409`, чтение и возврат в работу работают.
    renamed = await api.update(case["id"], {"custom_title": "Новое"})
    assert (renamed.status_code, detail(renamed)["code"]) == (409, "case_archived")
    both = await api.update(case["id"], {"status": "active", "custom_title": "Новое"})  # по состоянию до запроса
    assert (both.status_code, detail(both)["code"]) == (409, "case_archived")
    assert (await api.get(case["id"])).json()["status"] == "archived"
    restored = (await api.update(case["id"], {"status": "active"})).json()
    assert (restored["status"], restored["archived_at"], at(restored["updated_at"])) == ("active", None, clock())
    assert (await api.update(case["id"], {"status": "active"})).json() == restored
    assert (await api.update(case["id"], {"custom_title": "Новое", "status": "archived"})).json()[
        "custom_title"
    ] == "Новое"


async def test_update_foreign_missing(api: CasesApi, other: CasesApi) -> None:
    case = await api.create_ok()
    for response in (
        await other.update(case["id"], {"custom_title": "x"}),
        await api.update(str(uuid.uuid4()), {"custom_title": "x"}),
        await api.update("not-a-uuid", {"custom_title": "x"}),
    ):
        assert (response.status_code, detail(response)["code"]) == (404, "case_not_found")


# --- deleteCase ------------------------------------------------------------------------------------------------------


async def test_delete_case(api: CasesApi, other: CasesApi, clean_database: str) -> None:
    case = await api.create_ok()
    kept = await api.create_ok()
    assert (await other.delete(case["id"])).status_code == 204  # чужое — тоже `204`, дело на месте
    assert (await api.get(case["id"])).status_code == 200
    response = await api.delete(case["id"])
    assert (response.status_code, response.content) == (204, b"")
    # Скрыто сразу: `404` на всех эндпоинтах дела, в списке нет.
    for gone in (
        await api.get(case["id"]),
        await api.update(case["id"], {"custom_title": "x"}),
        await api.patch_facts(case["id"], {}),
    ):
        assert (gone.status_code, detail(gone)["code"]) == (404, "case_not_found")
    assert [item["id"] for item in (await api.list()).json()["items"]] == [kept["id"]]
    # Повтор, несуществующее и не UUID — `204`.
    for repeat in (await api.delete(case["id"]), await api.delete(str(uuid.uuid4())), await api.delete("x")):
        assert repeat.status_code == 204
    assert _db(clean_database, "SELECT count(*) FROM cases")[0][0] == 2  # уничтожит джоба очистки


async def test_purge_destroys_deleted_case_after_retention(
    api: CasesApi, settings: Settings, clock: FakeClock, clean_database: str
) -> None:
    case = await api.create_ok()
    alive = await api.create_ok()
    await api.delete(case["id"])
    retention = timedelta(days=settings.deleted_case_retention_days)
    clock.advance(retention - timedelta(seconds=1))
    assert (await run(settings, clock))["deleted_cases"] == 0
    clock.advance(seconds=1)
    assert (await run(settings, clock))["deleted_cases"] == 1
    assert [str(row[0]) for row in _db(clean_database, "SELECT id FROM cases")] == [alive["id"]]


# --- аккаунт ---------------------------------------------------------------------------------------------------------


async def test_account_counts(api: CasesApi, clean_database: str) -> None:
    draft = await api.create_ok({"submissions": [submission(), submission()]})
    active = await api.create_ok({"submissions": [submission()]})
    archived = await api.create_ok()
    deleted = await api.create_ok({"submissions": [submission()]})
    set_status(clean_database, active["id"], "active")
    set_status(clean_database, archived["id"], "archived", archived_at=datetime.now().astimezone())
    await api.delete(deleted["id"])
    del draft
    me = await api.client.get(API + "/me", headers=api.headers)
    assert me.json()["counts"] == {"cases_active": 2, "cases_total": 3, "documents": 0, "submissions": 3}


async def test_delete_account_hides_cases(client: httpx.AsyncClient, mail: FakeMailSender, clean_database: str) -> None:
    pair = await register_and_verify(client, mail)
    account_id = _db(clean_database, "SELECT id FROM accounts")[0][0]
    api = CasesApi(client, bearer(pair), account_id)
    case = await api.create_ok()
    assert (await client.post(API + "/me/delete", json={"password": PASSWORD}, headers=api.headers)).status_code == 204
    assert _db(clean_database, "SELECT count(*) FROM cases WHERE deleted_at IS NOT NULL")[0][0] == 1
    # Другое устройство с живым access — `401` на операциях дела.
    for response in (await api.get(case["id"]), await api.list(), await api.create(), await api.delete(case["id"])):
        assert (response.status_code, detail(response)["code"]) == (401, "unauthorized")


async def test_unauthorized_and_upgrade_required(api: CasesApi) -> None:
    case = await api.create_ok()
    anonymous = CasesApi(api.client, {}, api.account_id)
    for response in (
        await anonymous.list(),
        await anonymous.create(),
        await anonymous.get(case["id"]),
        await anonymous.update(case["id"], {"custom_title": "x"}),
        await anonymous.delete(case["id"]),
        await anonymous.patch_facts(case["id"], {}),
    ):
        assert (response.status_code, detail(response)["code"]) == (401, "unauthorized")
    old = CasesApi(api.client, {**api.headers, "X-Contract-Version": "0.1"}, api.account_id)
    for response in (await old.list(), await old.get(case["id"]), await old.patch_facts(case["id"], {})):
        assert (response.status_code, detail(response)["code"]) == (426, "upgrade_required")
    current = CasesApi(api.client, {**api.headers, "X-Contract-Version": "0.4"}, api.account_id)
    assert (await current.get(case["id"])).status_code == 200
