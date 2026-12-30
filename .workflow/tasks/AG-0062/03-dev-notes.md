# Заметки разработки — AG-0062

Работа автономная, по утверждённому плану (шаги 1–18). Шаг 19 (мерж, сдвиг указателей на `staging` спеки) —
за владельцем, см. «Известные ограничения / TODO».

## Что сделано
- **Шаг 1 — `contract/facts.schema.json` 0.4** (спека `84a7628`), преобразование скриптом с сохранением форматирования:
  - `null` получили 12 листьев, которые его не допускали, — все в элементах массивов: `debtor.known_addresses[].kind`,
    `.address`, `children[].full_name`, `.birth_date`, `property[].kind`, `bailiff_work.refusals[].about`, `.kind`,
    `submissions[].template_id`, `.submitted_at`, `.channel`, `.response`, `situation.clarifications[].question_id`.
    У `enum` — `null` в списке, у `$ref` — `oneOf [ref, null]`. Остальные листья полей `null` уже допускали;
  - `additionalProperties: false` — у 36 объектов полей и у `$defs.Period` (остальные `$defs` строгими уже были);
    словарь ответа `fields` — как есть;
  - `situation.clarifications[].answer` — `x-pii: true`;
  - пометки закрытых Q сняты строго по followups §36: «⏳ Q69» (`plan.schema.json`), «хранение и логи ⏳ Q59»
    (`AnswerValue`), все «⏳ Q22» в `facts.schema.json`, кроме `property[].description`, `gist`, `message`.
    Открытые (⏳ Q9, Q28, Q59 К1/К2/К5, Q102) не тронуты. В корневое описание `Facts` — «`null` хранится, незнакомый
    ключ — ошибка схемы».
- **Шаг 2 — `openapi.yaml`:** описания `patchCaseFacts` и `FactsPatch` — «`null` хранится» (D91 п. 4), проверка мержа.
- **Шаг 3 — `contract/VERSION` 0.4** отдельным коммитом (`3dc30f4`).
- **Шаг 4 — доки спеки** (`2109230`, `6075b81`, `1c65105`): `domain/cases.md` §1 (правила `updated_at`,
  `facts_updated_at`), §3, §4 (`deleteCase`, `updateCase`), §5 (правило `debtor_short_name` с примерами), §8 (мок),
  §9; `data-model.md` §4; `nfr.md` §1–2; `roadmap.md` B3, B9 п. 4; `mocks.md` §6. После зелёных тестов шага 16 —
  `x-status: confirmed # …; подтверждён бэкендом — AG-0062` у шести операций и `CasePatch`, строки 11–16
  `confirmation.md` §3, счётчики §1, заметка §6.
- **Шаг 5** — `spec/` на ветку задачи спеки, `make gen` (`bd8a67c`): изменились только типы 12 полей, имена моделей
  не сдвинулись.
- **Шаг 6** — `DELETED_CASE_RETENTION_DAYS` (`9223673`).
- **Шаг 7** — `cases/models.py`, миграция `0003_cases` (`6e66f1b`).
- **Шаги 8–9** — `cases/facts.py`, `cases/naming.py` (`b8fd7b1`).
- **Шаги 10–13** — `cases/repo.py`, `digest.py`, `service.py`, `router.py`, `errors.py`, подключение в `main.py` (`a3fa5d1`).
- **Шаг 14** — `Account.counts` по делам, `delete_account` скрывает дела, `purge` — правило `deleted_cases` (`8313330`).
- **Шаг 15** — логирование: только `case_created`, `case_deleted` с id; `PiiRedactor` — правило q7_1 оставлено
  страховкой; `CLAUDE.md` (запреты 2, 8), роли `_project.md`, `reviewer.md`, `analyst.md` (`b32dea5`).
- **Шаг 16** — тесты (`6769237`): `test_cases_api.py` (24), `test_cases_facts.py` (29), `test_cases_logging.py` (2),
  `tests/support/cases.py`.
- **Шаг 17** — сверка с моком: расхождения формы — в followups §41, `domain/cases.md` §8, `mocks.md` §6; сервер
  под мок не подгонялся.
- **Шаг 18** — приложение (`498965d`, `f53162a`): D101, Q128, статус Q66, followups §36 (✅ пункты 0.4) и §41;
  подъём `spec/` и `appContractVersion` → `'0.4'` (механическая копия `contract/VERSION`, как в AG-0061).

## Отклонения от плана
| Пункт плана | Что сделано вместо | Почему |
|---|---|---|
| Шаг 1: «`null` допускают все листья» | Поля типов значений `$defs` (`Period.from`, `YearPeriod.from_year`, `MonthPeriod.from_month`, `FollowUpAnswer.status`, `MultiFollowUpAnswer.values`) — без `null`; `null` допускает поле, которое держит значение (оно и так допускало) | Это не поля анкеты, а части формы ответа: `{from: null}` или `{status: null, period: null}` — бессмысленные состояния, которые анкета не шлёт, а валидатор хода (§7.7) не различает с «заполнено». Записано в D101 п. 1 и `cases.md` §3 — см. «Вопросы владельцу» |
| Шаг 6: `compose*.yaml` | Не менялись | Окружение в них приходит через `env_file`, имён переменных срока там нет — менять нечего; `.env.example` дополнен |
| Шаг 12: `status` у черновика | `status: active` у `draft` — тоже `422 fields: [status]` (план называл только `archived`) | `active` черновик становится только итогом хода (D90 п. 9); `200` без изменений вводил бы клиента в заблуждение. В D101 п. 4 и `cases.md` §4 |
| — (сверх плана) | `case_id` не UUID → `404 case_not_found` (у `deleteCase` — `204`), а не `422` фреймворка | `422` у `getCase`, `deleteCase` в договоре нет; «дела с таким id нет» — неотличимо от несуществующего. D101 п. 7 |
| — (сверх плана) | `ContractSchemas.schema_validator(…, check_formats=True)` для записи `facts` | Без `format_checker` jsonschema 2020-12 не проверяет `date` и `uuid`: невалидная дата или `id` подачи записались бы. Тест соответствия ответов — без изменений |
| — (сверх плана) | Индекс `ix_idempotency_keys_resource_id` в миграции 0003 | Удаление ключей дела по `resource_id` при `deleteCase` |
| — (сверх плана) | `mocks.md` §6 — строка о делах | Расхождения мока записаны в спеке, как требует `mocks.md` |

## Ключевые решения
- **`facts` — сырой dict в JSONB, ответ — вариант A:** `CaseSummary`/`CaseDigest` кодогена → `model_dump(mode="json")`,
  `facts` вставляются как хранятся, `JSONResponse` (`cases/digest.py`). Время в ответе — UTC.
- **`createCase`:** тело читается сырым; `facts` мержатся на `{"schema_version": 1}` (текущая версия из
  `facts.schema.json`), поэтому клиент может не слать `schema_version`, а чужая — `422 facts.schema_version`. Пути
  `422` — с префиксом `facts.`. Идемпотентность: `begin` до проверки тела — повтор не проверяет и не применяет тело
  (даже невалидное) и отдаёт дело первого запроса; провал проверки свежего запроса откатывает и ключ.
  `facts_updated_at = created_at`, если в теле есть ключ `facts` (даже `{}`).
- **`updateCase`:** правила — по состоянию до запроса: у `archived` `custom_title` — `409`, даже если тот же патч
  возвращает в работу; ошибка любого поля откатывает весь патч. `{}` — `422 fields: []` (`minProperties: 1`
  кодоген не держит), `{"status": null}` — `422 status` (кодоген пропускает `null`). `maxLength 60` — по сырому
  значению модели, до trim.
- **`patchCaseFacts`:** порядок 404 → 409 → 422. Результат мержа равен прежнему — без записи и без сдвига времени.
  `NaN`/`Infinity` — `422` (JSONB их не примет). Пустое тело — `422`.
- **Пути `422`:** у `additionalProperties` и `required` — до ключа (имя ключа из экземпляра/схемы), `error.message`
  нигде не используется. Дубль `id` подачи — `submissions.N.id` (N — второе вхождение).
- **Удаление:** `deleted_at` + удаление ключей идемпотентности с `resource_id = case.id`; `hide_account_cases`
  в `delete_account`; физически — `purge`, дела аккаунта уходят с ним по `CASCADE`.
- **`Account.counts.submissions`** — сумма `jsonb_array_length(facts->'submissions')` по живым делам с защитой
  `jsonb_typeof = 'array'`.

## Затронутые файлы
- Бэкенд: `src/alimentgo/cases/` (`__init__`, `models`, `facts`, `naming`, `errors`, `repo`, `digest`, `service`,
  `router`); `migrations/versions/0003_cases.py`, `migrations/env.py`; `src/alimentgo/main.py`, `core/config.py`,
  `core/idempotency.py`, `core/logging/pii.py`, `contract/schemas.py`, `contract/models/_internal.py` (кодоген),
  `auth/service.py`, `jobs/purge_expired.py`; `.env.example`, `Makefile`, `CLAUDE.md`, `.workflow/roles/_project.md`,
  `reviewer.md`, `analyst.md`; `tests/conftest.py`, `tests/test_config.py`, `tests/support/cases.py`,
  `tests/test_cases_api.py`, `tests/test_cases_facts.py`, `tests/test_cases_logging.py`; `spec` (указатель).
- Спека (`tech/AG-0062`, worktree `.worktrees/AG-0062`): `contract/facts.schema.json`, `plan.schema.json`,
  `turn_request.schema.json`, `turn_result.schema.json`, `contract/VERSION`, `docs/api/openapi.yaml`,
  `docs/backend/domain/cases.md`, `data-model.md`, `nfr.md`, `roadmap.md`, `mocks.md`, `confirmation.md`.
- Приложение (`tech/AG-0062`, worktree `.worktrees/AG-0062`): `docs/decisions.md` (D101), `docs/open-questions.md`
  (Q128, Q66), `docs/followups.md` (§36, §41), `lib/config/contract_config.dart`, `spec` (указатель).

## Проверка
- `make check` → ruff и format чисто, mypy strict — 0 ошибок в 105 файлах, pytest — 382 passed, 37 skipped (B4:
  сроки подач). Тесты B3 — 55. `make gen` — без диффа. Тест соответствия схеме и векторы — зелёные на `spec/` `1c65105`.
- Приложение: `cd tool/contract_test && fvm dart test` — 42 теста, все зелёные на том же коммите спеки (в том числе
  `version_test` с `appContractVersion = '0.4'`). Остальные тесты приложения не запускались — код приложения,
  кроме этой константы, не менялся.
- Локально (не стенд): `make migrate` (0002 → 0003) на локальной БД, сервер на хосте `uvicorn --factory` + Mailpit,
  синтетика: регистрация и вход → `createCase` с фактами (`201`, `debtor_short_name` «Синтетов П. И.», `id` подаче)
  → повтор с тем же ключом (`201`, то же дело) → `patchCaseFacts` с `null` и `[]` (`200`, `null` хранится,
  `debtor_short_name: null`) → незнакомый ключ (`422 debtor.nickname`) → завершение черновика (`422 status`) →
  `custom_title` с пробелами (trim) → `listCases`, `/me` (`counts` 1/1/0/1) → `deleteCase` дважды (`204`, `204`)
  → `getCase` (`404`) → `426` на 0.1. В логе сервера — только `request`, `case_created`, `case_deleted`,
  `mail_send`; ФИО, названия и почты нет. `make up` (сборка образа) не запускался. Стенд `dev` — вне задачи.
- Харнесс: не запускался — оркестрацию и контракт хода задача не трогает (описания `turn_*.schema.json` — только
  текст, без формы).

## Ревьюверу смотреть особо
- **Объём `null` в 0.4** (D101 п. 1): `submissions[].template_id`, `.submitted_at`, `.channel` и
  `clarifications[].question_id` теперь допускают `null` — B4 (треки) и B5 (валидатор) обязаны их пережить. Это
  буквально «правило одно» плана; поля `$defs` — нет (см. отклонения).
- **Имя незнакомого ключа в `fields`** (`debtor.nickname`) — по плану. Ключ приходит от клиента и теоретически
  может быть ПДн (`PiiRedactor` ключи маскирует); в логи `fields` не пишутся — только в тело ответа клиенту, который
  его прислал.
- `CaseService.create`: `Replay` на удалённое дело невозможен (ключи удаляются в транзакции удаления); если всё же
  случится — `404`, которого у `createCase` в договоре нет.
- `updateCase` «по состоянию до запроса» — выбранная трактовка комбинированного патча `{status, custom_title}`.
- `digest.py` — `status=case.status` (str в `Literal`) без `type: ignore`: mypy с плагином pydantic пропускает;
  значения держит CHECK в БД.
- `CaseDigest`, `NextAction`, `LastTurn`, `NearestReply` остаются `proposed` — их наполняют B4–B6 (так в плане:
  `confirmed` — только операции и `CasePatch`).

## Известные ограничения / TODO
- **Шаг 19 — за владельцем:** пуш трёх веток `tech/AG-0062`, PR спеки (мержится только вместе с PR приложения),
  PR приложения (D101, Q128, followups, подъём `spec/`, `appContractVersion`), PR бэкенда; тег `contract-v0.4`
  на коммит основной ветки спеки после мержа; затем `spec/` в бэкенде и приложении — на коммит `staging` спеки
  (сейчас оба на `4f17450` ветки задачи, после ревью), `make check`, `make gen` без диффа, `contract_test`.
- Хвост 0.4 в приложении (`Remote`, модели фактов, мок) — followups §41; до него клиент 0.3 может не разобрать
  хранимый `null` (`prod` нет, приложение на Mockoon).
- Лимит числа дел и размера `facts` — ⏳ Q128, B12.
- Поля следующих эпиков пустые: `submission_tracks`, `next_action`, `plan_status`, `last_turn`, `active_turn_id`,
  `digest.plan_version`/`documents`/`counts`/`nearest_reply`; `409 turn_in_progress` — B5; отметка `stale` — B6;
  точки расширения помечены в `service.py` и `digest.py`.
- `.workflow/tasks/AG-0060/docs/` — неотслеживаемая папка из прошлой задачи, не тронута.

## Вопросы владельцу
1. **`null` у полей типов значений** (`Period.from`, `FollowUpAnswer.status` и др.) — я их не трогал (D101 п. 1).
   Если «все листья» в плане означало и их — правка в спеке до мержа (после выхода 0.4 сужение — уже 0.5).
2. **`null` у `submissions[].template_id` / `submitted_at` / `channel` и `clarifications[].question_id`** — сделано
   по плану буквально. Подтвердить, что B4/B5 должны жить с подачей без шаблона или даты; иначе — вернуть
   их без `null` до мержа.
3. **`status: active` у черновика — `422`** (а не `200` без изменений) — подтвердить трактовку (D101 п. 4).

## Исправления по ревью (итерация 1)

**Решения владельца (30.12.2026):**
1. `$defs` (типы значений) — без `null`: принято, как было.
2. `status: active` у черновика — `422`: подтверждено.
3. Все 12 листьев элементов массивов, которые 0.4 сделала nullable, — снова без `null`: `debtor.known_addresses[]`
   (`kind`, `address`), `children[]` (`full_name`, `birth_date`), `property[].kind`, `bailiff_work.refusals[]`
   (`about`, `kind`), `submissions[]` (`template_id`, `submitted_at`, `channel`, `response`),
   `situation.clarifications[].question_id`. `null` — только у листьев вне элементов массивов, кроме служебных.
   `VERSION` — 0.4, тега нет.
4. Тело `createCase` строгое: `additionalProperties: false` в `openapi.yaml` (0.4), сервер — `422` с путём ключа.

**Сделано:**
- **Спека** (worktree `tech/AG-0062`): `f168a9d` — 12 листьев вернулись к узлам `1ae23f5` (дифф схемы против
  `1ae23f5` теперь только строгость, описания и q7_1 `x-pii`), описание корня `Facts`, `createCase` —
  `additionalProperties: false`, «⏳ Q66» в `deleteCase` и `deleteAccount` заменён на «настройка сервера, ⏳ Q26»,
  `cases.md` §3 (исключение для элементов массивов), §4 (`createCase` строгое, и у повтора; `maxLength` у
  `custom_title` — до обрезки); `4f17450` — `cases.md` §3: NUL, суррогат и вложенность — `422`.
- **Бэкенд:**
  - `b3ef819` — `spec/` → `f168a9d`, `make gen` (`SubmissionRecord.template_id`, `.submitted_at`, `.channel` и другие
    восемь — снова без `| None`); тест: `null` в каждом из 12 → `422` с путём.
  - `dfe477a`:
    - `500` → `422`: строка или ключ с `\u0000` или одиночным суррогатом в `facts` — путь поля (у ключа — путь его
      объекта, имя ключа в ответ не идёт: суррогат не закодировать), у `custom_title` — `custom_title`;
    - тело глубже `MAX_DEPTH = 32` и `RecursionError` у `json.loads` — `422` без пути (глубина `facts` по схеме — 6:
      граница отсекает только то, что схема и так не пропустит);
    - лишний ключ тела `createCase` — `422` с путём, и у повтора с ключом идемпотентности;
    - корневая ошибка `patchCaseFacts` без префикса больше не даёт `fields: [""]`;
    - тесты: NUL и суррогат (`patchCaseFacts`, `createCase`, `updateCase`), вложенность 33 и 100 000, строгое тело,
      гонки на `asyncio.gather` (4 `patchCaseFacts` по разным полям, 3 `createCase` с одним ключом). Тест гонки
      проверен мутацией: без `FOR UPDATE` падает 3 из 3 прогонов. `"  " + "x"*59` у `custom_title` — `422`,
      закреплено тестом.
  - `056eb66` — индекс `ix_cases_account_id` для `ON DELETE CASCADE` (правка `0003`: миграция не вышла из ветки;
    локальная БД и `alimentgo_test` — `downgrade 0002` → `upgrade head`, `alembic check` чистый).
  - Коммит этой записи — `spec/` → `4f17450`, галочки в `04-review.md`.
- **Приложение** (worktree `tech/AG-0062`): `0ccde35` — D101 п. 1 (элементы массивов без `null`, строгое тело
  `createCase`), п. 7 (NUL, вложенность), «Отвергнуто»; followups §41 (`null` в элементах — `422`, `"id": null` —
  `422` для `Remote`, строгое тело). `7366912` — `spec/` → `4f17450`. `appContractVersion` — `0.4`, без изменений.

**Незначительные замечания:** все пять закрыты — гонки (тест), `maxLength` до trim (записано в `cases.md` §4 и
тестом; длину после trim не проверяю: схема `CasePatch` проверяет значение как прислано), `"id": null` (followups
§41), индекс (`056eb66`), «⏳ Q66» в `openapi.yaml` (`f168a9d`).

**Проверки:** `make check` — ruff чисто, 155 файлов отформатированы, mypy strict 0 ошибок в 105 файлах, pytest
399 passed / 37 skipped; `make gen` без диффа; `contract_test` приложения на `4f17450` — 42/42.

**Не сделано и почему:**
- `updateCase` с телом глубиной ~100 000 — `400 http_400` фреймворка (FastAPI ловит `RecursionError` при разборе
  тела-модели), не `500`. Это сквозное для всех тел-моделей (auth, account), не только B3; `400` в договоре нет.
  Правка — в `core/http/errors.py` (отдать `422 fields: []` вместо `400` разбора тела) отдельной задачей или
  прицепом — решение владельца.

**Вопросы владельцу:**
1. `400` на разборе очень глубокого тела у операций с телом-моделью — закрывать сквозным `422` (см. выше) в этой задаче
   или отдельно?
