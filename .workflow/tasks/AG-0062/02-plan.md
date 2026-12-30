# План реализации — AG-0062

## Подход
- **Порядок.** Сначала договор 0.4 в спеке, затем код по нему. Старт — от свежего `staging` после мержа AG-0061, во всех
  трёх репозиториях ветка `tech/AG-0062`. Со строгой схемой «незнакомый ключ → `422`» проверяет сама схема: отдельного
  правила сервера и промежуточного мержа по RFC 7396 со снятием ключа нет.
- **`facts` — сырой dict в JSONB**, проверка — jsonschema через `ContractSchemas.schema_validator("Facts")`.
  Сгенерированная модель `Facts` не используется: все её поля `= None`, и «ключа нет» на ответе схлопывается с `null` —
  ломает три состояния D44.
- **Ответ — вариант A:** всё, кроме `facts`, собирают модели кодогена (`CaseSummary`, `CaseDigest`) через
  `model_dump(mode="json")`, `facts` вставляются как хранятся, отдаётся `JSONResponse`; форму держит тест соответствия.
  Альтернатива B (`models.Case` + `response_model_exclude_unset=True`) отклонена: держится на `fields_set` вложенных
  моделей и приведении типов (числа, даты) и ломается незаметно.
- **Тела `createCase` и `patchCaseFacts`** читаются сырым JSON (`FactsPatch` в кодогене пустой); тело для схемы
  фреймворка — `openapi_extra`, как у `refreshTokens` (`auth/router.py`).
- **Удаление** — скрыть сразу, уничтожить через `DELETED_CASE_RETENTION_DAYS` (как D99). Ключи идемпотентности дела
  удаляются при скрытии: повтор `createCase` с ключом удалённого дела создаёт новое дело (`404` у `createCase` в договоре нет).
- **`facts_updated_at` у `createCase`** — `created_at`, если факты пришли в теле, иначе `null`.
- `debtor_short_name` считается на чтение из `facts.debtor.full_name`, отдельной колонкой (ПДн) не хранится.
  `title` — колонка («Новое дело» до первого плана, дальше пишет B6).
- `updated_at` меняют `custom_title`, смена `status` и `patchCaseFacts` с изменением; повтор того же `status`
  и патч без изменений — нет.

## Шаги

### Спека (`../aliment-go-spec-private`, ветка `tech/AG-0062` от `staging`)
1. **`contract/facts.schema.json` → 0.4:**
   - `null` допускают все листья, кроме массивов, `schema_version` и `submissions[].id`; у `enum` — `null` в списке.
     Правило одно, `blocks` и `situation` — тоже;
   - `additionalProperties: false` у всех объектов с `properties`; словари (`additionalProperties: {type: …}`) — как есть;
   - `situation.clarifications[].answer` — `x-pii: true` (q7_1, D93, followups §36);
   - снять пометки закрытых Q строго по followups §36: «⏳ Q69» у `Plan.blocks` (`plan.schema.json`), «⏳ Q59»
     у `AnswerValue`, все «⏳ Q22» в `facts.schema.json`, у `gist` (`turn_result.schema.json`) и `message`
     (`turn_request.schema.json`). `property[].description` не трогать; открытые Q (например, ⏳ Q9) остаются.
2. **`docs/api/openapi.yaml`:** описания `FactsPatch` и `patchCaseFacts` — «`null` хранится» (D91 п. 4) вместо
   «стирает значение».
3. **Отдельный коммит** `[AG-0062] contract: v0.4 — null в facts, строгая схема, q7_1 x-pii` — только `contract/VERSION`.
   Тег `contract-v0.4` — на коммит основной ветки спеки после мержа.
4. **Доки:**
   - `domain/cases.md`: §3 — `null` хранится, строгая схема, без «до 0.4 снимаем ключ»; §4 `deleteCase` — срок —
     настройка, ключи идемпотентности удаляются при скрытии; §5 — правило `debtor_short_name` (trim, split по пробелам;
     пусто → `null`; первое слово — фамилия как есть, с дефисом; инициалы двух следующих слов «И. О.»; дальше
     отбрасываются; одно слово — только фамилия); §9 — пункты закрыты;
   - `data-model.md` §4 — `DELETED_CASE_RETENTION_DAYS`;
   - `nfr.md` §1–2 — исключение q7_1 снято;
   - `roadmap.md` — B3 ✅ AG-0062, B9 п. 4 ✅;
   - **в конце, после шага 16:** `x-status: confirmed # AG-0062` у шести операций и `CasePatch`, строки 11–16
     в `confirmation.md` §3; у `getCase` блокер ⏳ Q53 снимается — он про `submission_tracks` (B4), в B3 поле `[]`
     (`roadmap.md` §2).

### Бэкенд
5. **Подъём `spec/`** на ветку задачи спеки, `make gen`; модели — в коммит, `make gen` без диффа. Тест соответствия
   и векторы — зелёные.
6. **`core/config.py`:** `deleted_case_retention_days` (`DELETED_CASE_RETENTION_DAYS`), по умолчанию 30, в `prod` —
   только явно, по образцу `deleted_account_retention_days`; `.env.example`, `compose*.yaml`.
7. **`cases/models.py` + миграция `0003_cases`.** Таблица `cases`: `id`, `account_id` (FK `accounts`,
   `ON DELETE CASCADE`), `facts` JSONB, `title`, `custom_title`, `status` (CHECK `draft|active|archived`),
   `archived_at`, `created_at`, `updated_at`, `facts_updated_at`, `deleted_at`. Индексы: `(account_id, updated_at DESC)`
   с условием `deleted_at IS NULL`; `deleted_at` — для очистки.
8. **`cases/facts.py`** — чистые функции без БД:
   - `merge(current, patch)`: RFC 7396, но `null` записывается, а не снимает ключ; массивы и скаляры заменяются,
     объекты мержатся рекурсивно; корень патча — не объект → `422`;
   - `assign_submission_ids(facts)`: подаче без `id` — новый UUID; с `id` — сохраняется (D63);
   - `validate(facts) -> list[str]`: пути из `iter_errors`; у `additionalProperties` и `required` путь включает имя
     ключа; `error.message` никуда не идёт (в нём значение); дубль `submissions[].id` → путь `submissions.N.id`;
   - порядок: мерж → `id` подачам → проверка → запись. Формат `tracking_number` — схемой, обязательность при `post`
     не проверяется (D67).
9. **`cases/naming.py`:** `NEW_CASE_TITLE = "Новое дело"` (D90 п. 8); `debtor_short_name(full_name)` — по правилу шага 4.
10. **`cases/repo.py`:**
    - `owned_case(session, account_id, case_id, *, for_update)` — единственное место «владелец и не удалено»,
      иначе `404 case_not_found`;
    - `hide_account_cases(session, account_id, now)`;
    - `account_case_counts(session, account_id)`: `cases_active` — кроме `archived`, `draft` входят; `cases_total` —
      все; `submissions` — сумма `jsonb_array_length(facts->'submissions')`; удалённые не считаются; `documents` — `0`
      до B7.
11. **`cases/digest.py`:** `debtor_short_name`, `submissions`, `facts_updated_at` — считаются; `plan_version: null`,
    `documents: 0`, `counts` — нули, `nearest_reply: null`; у дела `plan_status: none`, `next_action`,
    `active_turn_id`, `last_turn` — `null`, `submission_tracks: []`. У каждого пустого поля — комментарий, какой
    эпик его наполняет (B4–B7).
12. **`cases/service.py`** — операция в одной транзакции, изменение — под `SELECT … FOR UPDATE`:
    - `create`: ключ есть → `IdempotencyStore.begin(operation="createCase", fingerprint=None)`; `Replay` → дело
      с фактами первого запроса; `Fresh` → создать и `complete` в той же транзакции; ключа нет — без идемпотентности;
    - `update`, `custom_title`: trim; пустая → `422 fields: [custom_title]`; `null` — название из плана;
      `archived` → `409 case_archived`;
    - `update`, `status`: `archived` из `draft` → `422`; из `active` → `archived_at`; `active` → снять `archived_at`;
      тот же статус → `200` без изменений; проверка «идёт ход» (`409 turn_in_progress`) — точка расширения B5;
    - `patch_facts`: `archived` → `409`; мерж по шагу 8; результат равен прежнему → без записи; иначе
      `facts_updated_at` и `updated_at` = сейчас; отметка `stale` — точка расширения B6 в той же транзакции;
    - `delete`: нет, чужое или удалено → `204`; иначе `deleted_at` + удаление ключей идемпотентности
      с `resource_id = case.id`.
13. **`cases/router.py`:** шесть операций под `/api/v1`, подключение в `main.py`. `Idempotency-Key` необязателен,
    не UUID → `422`; битый JSON → `422` с пустым `fields`.
14. **Связка с аккаунтом:** `auth/service.py::account_counts` → `account_case_counts`; `delete_account` →
    `hide_account_cases` (докстринг обновить); `jobs/purge_expired.py` — правило `deleted_cases`, описание `make purge`.
15. **Логи:** новое логирование — только `case_created` и `case_deleted` с id. `PiiRedactor`: правило q7_1 сверх схемы
    остаётся страховкой; тест — схема 0.4 сама помечает поле `x-pii: true`. Обновить `CLAUDE.md` (запреты 2 и 8)
    и `.workflow/roles/_project.md`, `reviewer.md`: «известное исключение до 0.4» снято.
16. **Тесты** — `tests/test_cases_api.py`, `test_cases_facts.py`, `test_cases_logging.py`, фикстура
    `tests/support/cases.py` (перевод в `active` прямо в БД):
    - соответствие: каждый ответ шести операций — `assert_conforms_operation`;
    - три состояния: `null`, ключа нет и `[]` различаются в `getCase` после `create` и `patch`;
    - `422` с путём: незнакомый ключ, чужая `schema_version`, `tracking_number` не из 14 цифр; `post` без
      `tracking_number` → `200`;
    - `id` подач: присвоение, сохранение, дубль → `422`; D84 — патч без скрытого поля его не стирает;
    - идемпотентность: повтор с выросшим снимком → то же дело с фактами первого запроса; без ключа → два дела;
      повтор после удаления → новое дело;
    - `updateCase`: trim и пустой `custom_title`, `null`, все переходы статуса, `409 case_archived` на фикстуре
      `active` → `archived`;
    - удаление: `404` везде, нет в `listCases`, повтор и чужое → `204`; `purge` уничтожает после срока и не раньше;
      удаление аккаунта скрывает дела;
    - `listCases`: порядок по `updated_at`, `items: []`, `digest`; `debtor_short_name` — таблица случаев;
    - `Account.counts`: `draft`, `archived`, удалённые, подачи;
    - логи: тело `create` и `patch` с `facts_factory` + q7_1, `422` со значениями-маркерами → маркеров нет в логе
      и в теле ошибки;
    - `401` после удаления аккаунта, `426`.
17. **Сверка с моком:** формы `listCases`, `getCase`, `createCase` — с демо-сценариями `../aliment-go-private/mockoon/`
    (`mocks.md`). Расхождение — пункт followups, сервер под мок не подгоняется.

### Приложение (`../aliment-go-private`, ветка `tech/AG-0062`, один PR)
18. **D101** (номер — по свежему `staging`): срок уничтожения дела; `archived` до B5; `debtor_short_name`;
    `null`, строгая схема и q7_1 в 0.4; одно поведение 0.4 для клиентов 0.3, минимум не поднимается; ключи
    идемпотентности удаляются при скрытии дела. **Q128** — «одно дело на аккаунт» (владелец + фронт, альтернативы —
    из анализа). **followups** — хвост 0.4 в приложении (`Remote`, мок, `contract_test`). Подъём сабмодуля — на коммит
    основной ветки спеки.
19. **Мерж:** спека — вместе с PR приложения; затем `spec/` здесь — на коммит основной ветки спеки; `make check`,
    `make gen` без диффа.

## Затрагиваемые модули и файлы
- Спека: `contract/facts.schema.json`, `plan.schema.json`, `turn_result.schema.json`, `turn_request.schema.json`,
  `contract/VERSION`, `docs/api/openapi.yaml`, `docs/backend/domain/cases.md`, `data-model.md`, `nfr.md`, `roadmap.md`,
  `confirmation.md`.
- Бэкенд: новый `src/alimentgo/cases/` (`models.py`, `facts.py`, `naming.py`, `repo.py`, `digest.py`, `service.py`,
  `router.py`); `migrations/versions/0003_cases.py`; `core/config.py`, `.env.example`, `compose*.yaml`; `main.py`;
  `auth/service.py`; `jobs/purge_expired.py`; `contract/models/` (кодоген); `Makefile` (описание `purge`);
  `CLAUDE.md`, `.workflow/roles/_project.md`, `reviewer.md`; тесты и `tests/support/cases.py`.
- Переиспользуется: `IdempotencyStore`, `CurrentAccountId`, `ApiError` / `validation_error` / `field_path`,
  `ContractSchemas`, `PiiRedactor`, `facts_factory`, `tests/support/contract.py`, `AppClock`.
- Приложение: `docs/decisions.md`, `docs/open-questions.md`, `docs/followups.md`, указатель `spec/`.

## Вне scope
- Лимит числа дел и размера `facts` (Q128, B12).
- `submission_tracks`, `next_action`, `plan_status`, `last_turn`, `active_turn_id` — наполняют B4–B6.
- `409 turn_in_progress` — B5; отметка `stale` и исключение дозаполнения с S9 — B6, B7.
- `Remote`, мок и `contract_test` в приложении — только предупреждение и пункт followups.
- Стенд `dev`.

## Риски и запасные варианты
- ⚠️ В приложении клиент на 0.3 может не разобрать хранимый `null` до хвоста 0.4 в приложении — `prod` нет,
  приложение до B9 на Mockoon.
- Строгая схема ломает клиента с лишним ключом — сейчас то же даёт правило сервера.
- `make gen` после 0.4 может сдвинуть имена моделей — чинится в генераторе или `title` в спеке, не руками.
- `facts_factory` под строгой схемой: генератор с лишним ключом роняет тест — чинится генератор.
- Незнакомый `id` подачи от клиента сохраняется как есть (D63 буквально); дубль — `422`.
- ✅ AG-0061 влит (29.12.2026): бэкенд `27f4305`, приложение `4aa2dbe`, спека `1ae23f5` (`contract-v0.3`) — ветки
  задачи от `staging`.
- Три PR одной задачи: спека мержится только вместе с PR приложения.

## Критерии готовности
- Шесть операций и `CasePatch` — `confirmed`, строки 11–16 в `confirmation.md` §3 отмечены.
- `make check` зелёный, `make gen` без диффа; тест соответствия и векторы зелёные на коммите спеки с 0.4.
- Тесты шага 16 зелёные, включая тест логов на маркеры `x-pii` и q7_1.
- `Account.counts` считает дела и подачи; удаление дела и аккаунта уносит дела и их ключи; `purge` уничтожает в срок.
- D101, Q128 и followups записаны; подъём сабмодуля в приложении — тем же PR.
