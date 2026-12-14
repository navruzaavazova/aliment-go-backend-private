# Заметки разработки — AG-0058

## Что сделано
- **0. Ветки.**
  - Бэкенд: `tech/AG-0058` от `origin/staging` (upstream снят).
  - Спека: ветка `tech/AG-0058` внутри сабмодуля `spec/`, коммит `ad9b19f`.
  - Приложение: `tech/AG-0058` от свежего `origin/staging`, коммит `ea57fe7`; рабочая копия приложения возвращена на `staging`.
- **1. Спайк кодогена.** Итог:
  - один проход datamodel-code-generator по подготовленной копии `spec/contract/` + `openapi.yaml` работает;
  - компоненты-алиасы `openapi.yaml` (`Facts`, `TurnRequest`, `PlanContent`) переименовываются в `<Имя>Ref`, иначе
    генератор называет корневые модели `Schema_1`. *Уточнено в итерации 1:* для объектных корней это сработало,
    для `oneOf`-корня `TurnRequest` — нет: корень `createTurn` получался `TurnRequestRef` или `SchemaModel2`.
    `ModelTurnResult` не генерировался вовсе, так что критерий спайка «`ModelTurnResult` и `TurnResult` — разные
    классы» выполнен не был;
  - флаги `--use-title-as-name --collapse-root-models --enum-field-as-literal all` убирают нумерованные `Kind1…`
    и `Status1…`;
  - `Error` сохраняет extra-поля в `detail`; `Facts.model_fields_set` различает «ключа нет» и `null` (merge-patch, D44);
    `TurnResult` отвергает мусор;
  - генерация детерминирована: повторный `make gen` без диффа.
- **2. Каркас.**
  - `pyproject.toml`: Python `>=3.14,<3.15`, точные пины, `uv_build`; ruff, mypy strict с плагином pydantic, pytest;
  - `uv.lock`, `.python-version`, `Makefile`, `.env.example`, `tools/make_env.py` (`make env`);
  - сабмодуль `spec/`: https-URL, `branch = staging`;
  - `core/spec_paths.py`: нет спеки — `SpecNotInitializedError` с подсказкой D95;
  - `core/config.py`: настройки только из окружения, `JWT_KEYS` и `MIN_CONTRACT_VERSION` обязательны.
- **3. CI** — `.github/workflows/ci.yml`, push и PR в `staging`:
  - действия запинены по SHA: checkout v7.0.1, setup-uv v10.4.2;
  - спека — через ssh-agent с `SPEC_DEPLOY_KEY` и `url.insteadOf` только на вызов `git submodule update`;
  - ключ хоста github.com зашит, отпечаток сверен с опубликованным GitHub;
  - на push в `staging` проверяется, что `spec/` — предок `staging` спеки;
  - шаги: `uv sync --locked` → `make lint typecheck` → `make gen` без диффа → `make test` с сервис-контейнером
    `postgres:17` → `docker build` без push.
- **4. Кодоген и реестр.**
  - `tools/gen_models.py` → `src/alimentgo/contract/models/` (коммитится, исключён из ruff);
  - `contract/schemas.py`: `referencing.Registry` с file-URI спеки, `schema_validator`, `response_validator`
    по компонентам `openapi.yaml`;
  - тест соответствия проверяет, что корневые классы договора есть и `Facts.model_fields_set` различает «ключа нет»
    и `null`; ответы сквозных правил валидируются по `openapi.yaml`. Со схемами модели сверяет дифф `make gen`
    в CI, а не этот тест (*уточнено в итерации 1*).
- **5. HTTP-правила** (`core/http/`):
  - `ApiError` и обработчики: 422 `validation_error` — только пути полей, без значений; 404 и 405 в форме `Error`;
  - `ContractVersionMiddleware`: нет заголовка — пропуск; ниже минимума или не распознан — 426 на любом пути, кроме
    `/healthz`;
  - `DateHeaderMiddleware`: точный `Date` (D52), дата uvicorn выключена (`--no-date-header`);
  - `CatchAllMiddleware`: 500 `internal_error`, в лог — тип исключения и место, без текста;
  - курсоры base64url(JSON), `Page[T]`; битый курсор → 422.
- **6. Bearer JWT** (`auth/`): `KeyRing` из 1–2 ключей (base64, ≥ 32 байт), HS256 с `kid`, обязательные `exp`
  и `sub` (UUID), `leeway`; 401 `unauthorized` с `WWW-Authenticate: Bearer`; ротация — старый ключ принимается, пока
  он в связке. `sign_access_token` — для тестов B1 и для B2.
- **7. Логи без ПДн** (`core/logging/`):
  - structlog → JSON в stdout;
  - лог запроса — фиксированный набор полей: метод, путь без query, статус, длительность, `contract_version`,
    `account_id`, `request_id`;
  - `PiiRedactor.from_schema` по `x-pii` из `facts.schema.json`: открыт только лист, явно помеченный `x-pii: false`,
    плюс скрываются все `situation.clarifications[].answer` (q7_1);
  - processor скрывает ключ `facts` целиком; `email_ref` — HMAC-SHA256 почты.
- **8. БД, миграции, идемпотентность.**
  - `core/db/`: async SQLAlchemy + psycopg 3, `NAMING_CONVENTION`;
  - Alembic: синхронный psycopg, `DATABASE_URL` из окружения, миграция `0001_idempotency_keys`;
  - `core/idempotency.py`: `IdempotencyStore.begin` — удаляет просроченный ключ, затем
    `INSERT … ON CONFLICT DO NOTHING RETURNING`, затем `SELECT … FOR UPDATE` и сравнение отпечатка; исходы
    `Fresh` / `Replay` / `Mismatch`;
  - `complete`, `purge_expired` и CLI `python -m alimentgo.jobs.purge_expired` (`make purge`).
- **9. Календарь** (`calendar/working_days.py`):
  - файлы `spec/contract/calendar/` валидируются схемой, имя файла должно совпадать с годом;
  - непокрытый год → `None`, а не догадка;
  - векторы `working_days` зелёные, `deadline` и `writ_initiation` пропущены с причиной «B4: сроки подач»,
    неизвестный вид вектора — падение.
- **10. Docker и окружения.**
  - `Dockerfile`: multi-stage, uv 0.13.14, `python:3.14-slim`, `uv sync --locked --no-dev`, non-root uid 10001,
    в образ идут `spec/` без `.git`, `alembic.ini`, `migrations`;
  - `.dockerignore`;
  - `compose.yaml`: `db` → `migrate` → `api` с healthcheck, init-скрипт базы `alimentgo_test`;
  - `compose.dev.yaml` для стенда: образ из Container Registry, env-файл с ВМ, драйвер логов journald, порт только
    на `127.0.0.1`.
- **11. Документы бэкенда.**
  - `CLAUDE.md` «Стек»: команды и структура, плейсхолдеры AG-0058 убраны;
  - `_project.md` «Стек и правила кода»; роли планировщика, разработчика и тестировщика;
  - короткий `README.md`.
- **12. Спека** (`ad9b19f`):
  - `nfr.md`: Q104 и Q105 ✅ D96 в §7, локализация §1, срок логов `dev` 14 дней;
  - вводная `data-model.md`;
  - `spec-repo.md`: §4 «Бэкенд», §7 п. 6 ✅;
  - `roadmap.md` B0: п. 3 ✅, новый п. 4 «Стенд `dev`», «Решить» ✅, DoD → п. 4;
  - бриф: §6 и §8, 426 на нераспознанную версию.
- **13. Приложение** (`ea57fe7`):
  - D96 «Стек и инфраструктура бэкенда», счётчик в заголовке — D1–D96;
  - Q104, Q105 ✅ D96;
  - followups §38: описание `UpgradeRequired` → B9 п. 7, нумерованные классы кодогена, стенд `dev`;
  - подъём `spec/` на `ad9b19f`.
- **14. Указатель.** `spec/` бэкенда стоит на `ad9b19f` — это коммит ветки задачи спеки (коммит `4f05c66`). Мерж
  и сдвиг на `staging` спеки — после пуша и мержа, по команде владельца.

## Отклонения от плана
| Пункт плана | Что сделано вместо | Почему |
|---|---|---|
| 7: фикстура `tests/fixtures/facts_all_pii.json` | `tests/support/facts_factory.py` генерирует `facts` из схемы: каждое поле с `x-pii` заполнено маркером (`piimark0001`, даты от 1901-01-01, 14 цифр с 9…, числа от 9 000 000) | Файл устаревал бы с каждой правкой схемы; генератор сам видит новое поле. Ведёт множества посещённых и пропущенных путей |
| 5: порядок middleware «contract_version → date → request_log» | Снаружи внутрь: Date → лог запроса → `X-Contract-Version` → перехват исключений → роутинг | `Date` нужен и у 426 и 500; лог должен видеть 426; без внутреннего перехвата исключение уходило в `ServerErrorMiddleware` Starlette мимо `Date` и лога |
| 7: фильтр ПДн на `compact_facts` | Фильтр скрывает только ключ `facts`; `compact_facts` не трогает | `compact_facts` появится в B10 вместе с `Pseudonymizer`; фильтровать сейчас нечего |
| 8: `tests/support/probe_app.py`, `tokens.py`, `db.py` | Один `tests/support/probe.py` (роутер `/probe`) подключается через `create_app(extra_routers=…)`; токены и БД — фикстуры `tests/conftest.py` | Отдельное приложение дублировало бы сборку middleware; фикстуры короче отдельных модулей |
| Коммиты по шагам — каждый зелёный | 8 коммитов по шагам; зелёная вершина ветки, промежуточные — не обязательно | Код писался не строго по порядку шагов; при мерже squash, промежуточные коммиты в `staging` не попадут |
| 10: `.dockerignore` | Исключает ещё `tools/` и `docker/` | В образе не нужны |
| — | `make env` (`tools/make_env.py`) | Локальные ключи JWT и хэша почты не должны быть общими и не должны лежать в репозитории |
| 10: проверка `make up` | По ходу проверки 426 и 500 переведены на общий `error_response` | Middleware собирал тело через `json.dumps` — формат отличался от остальных ошибок (пробелы) |
| — | Alembic CLI пишет шаги миграций (`fileConfig` в `env.py`), тесты передают `configure_logger=False` | Лог `migrate` был пустым; в тестах `fileConfig` ломал бы настройку логов приложения |
| 12–13: стенд | В D96 п. 7 и roadmap B0 п. 4 добавлены «адрес с TLS» и расписание `purge_expired` | Домен и TLS — из открытых вопросов анализа, расписание очистки — из плана; в решение раньше не входили |

## Ключевые решения
- **Минимум версии — `MIN_CONTRACT_VERSION`**, а не `contract/VERSION` спеки (D92 п. 6). Сравнение по компонентам,
  хвостовые нули отбрасываются (`0.2` = `0.2.0`); пустая строка и мусор → 426 (D96 п. 5).
- **Лог запроса — allowlist полей, а не фильтр тела:** тел в событии нет физически. `contract_version` пишется как
  есть, только если распознан, иначе `"invalid"`; путь без query.
- **Текст исключения в лог не идёт** (`str(ValidationError)` Pydantic содержит значения) — только тип и
  `файл:строка:функция`.
- **`PiiRedactor` — allowlist:** открыт только лист с явным `x-pii: false` по пути, всё неизвестное скрыто. Разрешает
  локальные `$ref`, обходит `oneOf`/`anyOf`/`allOf`, `items` как `[]`.
- **Идемпотентность:** гонка двух запросов с одним ключом решается `ON CONFLICT DO NOTHING` + `SELECT … FOR UPDATE`;
  второй ждёт первого и получает `Replay`. Ключ без ресурса (первый упал до `complete`) →
  `IncompleteIdempotencyKeyError`. Отпечаток тела считает роутер; служебный роут берёт sha256 сырого тела, способ
  для операций (сырое тело или канонический JSON) выбирают B3 и B5.
- **`_StdoutHandler`** берёт текущий `sys.stdout` на каждую запись: иначе обработчик держал stdout с момента
  настройки, и логи не попадали в `capfd`.
- **`httpx` и `httpcore` — WARNING:** на INFO httpx пишет URL запроса.
- **`/docs` и `/openapi.json` — только при `ENV=local`:** схема фреймворка — справка, не договор (D87).
- **CI: `insteadOf` через `git -c` на одну команду**, а не `--global`, и ssh-agent гасится в том же шаге —
  ключ не живёт дольше нужного.

## Затронутые файлы
- Бэкенд:
  - корень: `.gitignore`, `.gitmodules`, `spec`, `.python-version`, `pyproject.toml`, `uv.lock`, `Makefile`,
    `.env.example`, `alembic.ini`, `Dockerfile`, `.dockerignore`, `compose.yaml`, `compose.dev.yaml`, `README.md`,
    `CLAUDE.md`;
  - `.github/workflows/ci.yml`, `docker/postgres-init/01-test-db.sql`;
  - `tools/gen_models.py`, `tools/make_env.py`;
  - `src/alimentgo/`: `main.py`; `core/` (`config`, `spec_paths`, `contract_version`, `idempotency`, `http/`,
    `logging/`, `db/`); `auth/`; `calendar/`; `contract/` (`schemas.py`, `models/` — сгенерировано); `jobs/`;
  - `migrations/` (`env.py`, `script.py.mako`, `versions/0001_idempotency_keys.py`);
  - `tests/`: `conftest.py`, `support/` (`paths`, `contract`, `probe`, `facts_factory`), `test_auth`, `test_calendar`,
    `test_contract_version`, `test_errors`, `test_http_misc`, `test_idempotency`, `test_logging`,
    `test_spec_and_contract`;
  - `.workflow/roles/_project.md`, `developer.md`, `planner.md`, `tester.md`.
- Спека: `docs/backend/{nfr,data-model,spec-repo,roadmap,README}.md`.
- Приложение: `docs/decisions.md`, `docs/open-questions.md`, `docs/followups.md`, `spec`.

## Проверка
- Тесты и линтер:
  - `make check` → ruff check «All checks passed!», `ruff format --check` без изменений, mypy strict «Success: no
    issues found in 29 source files», pytest **108 passed, 37 skipped** — пропущены векторы `deadline` и
    `writ_initiation` с причиной «B4: сроки подач»;
  - `make gen` → `.py` моделей совпадают байт в байт до и после;
  - на указателе `ad9b19f` всё то же.
- Мутационные проверки, исходники после них восстановлены:
  - фильтр ПДн выключен → `test_logs_have_no_pii` падает и находит маркеры;
  - обработчик 422 отдаёт `str(exc.errors())` → падают 3 теста.
- Приложение: `tool/contract_test` (`fvm dart test`) на указателе `ad9b19f` → 42 passed. Остальные тесты приложения
  не гонялись: в спеке изменились только `docs/backend/*.md`, `contract/` и `openapi.yaml` не тронуты.
- Локально (Docker 29.7.2):
  - `docker build` проходит, образ ≈ 400 МБ, пользователь `app` (uid 10001); в образе нет `.env*`, `tests/`, `tools/`,
    `.workflow`, `spec/.git`;
  - `make up` → `db` и `api` healthy, `migrate` применил `0001` (таблицы `alembic_version`, `idempotency_keys`);
  - `GET /healthz` → 200 `{"status":"ok"}`; `GET /api/v1/x` с версией `0.2` → 404 `not_found`; с `0.1` и `abc` → 426
    `upgrade_required`; `/docs` → 200 при `ENV=local`;
  - в логах `api` — JSON-события `request` только из allowlist-полей.
- `compose.dev.yaml`: `docker compose config` на копии с подменённым путём env-файла — валиден. На ВМ не поднимался.
- **Не проверено:**
  - CI на GitHub — нет deploy key спеки и секрета `SPEC_DEPLOY_KEY`, ничего не запушено;
  - стенд `dev` — отдельная задача B0 п. 4.
- Харнесс: не запускался — оркестрации и контракта хода задача не трогает.

## Ревьюверу смотреть особо
- `src/alimentgo/core/logging/pii.py` — полнота обхода схемы (`$ref`, комбинаторы, `items`) и исключение q7_1.
  Утечка здесь — нарушение запрета 8.
- `src/alimentgo/core/http/middleware.py` — порядок middleware, поведение при исключении после начала ответа
  (`raise`), 426 на `/healthz` не распространяется.
- `src/alimentgo/core/idempotency.py` — транзакционная логика `begin` под конкурентными запросами, удаление
  просроченного ключа внутри `begin`.
- `src/alimentgo/auth/tokens.py` — фиксированный `alg`, поиск ключа по `kid`, отказ без `exp` и `sub`.
- `.github/workflows/ci.yml` — работа с deploy key, `persist-credentials: false`, проверка предка только на push.
- `tools/gen_models.py` — переименование алиасов в `*Ref`: не теряются ли ссылки при росте договора.
- `tests/support/facts_factory.py` — тест требует, чтобы каждый `x-pii`-путь был в `visited` или `skipped`.
  `skipped` — невыбранные ветки `oneOf`: маркерами они не заполняются, поэтому на утечку проверяются только косвенно
  (тем же обходом схемы в `PiiRedactor`).

## Известные ограничения / TODO
- **Нумерованные классы кодогена** (`Counts1`, `Submission1`, `Clarification1`, `Turn1`, `SchemaModel1`–`2`,
  `FollowUpAnswer1`–`3`): одинаковые имена вложенных объектов в разных схемах договора. Лечится `title` в спеке —
  followups §38.
- **`Mismatch`** хранилище различает, но реакцию выбирает роутер операции: `422 idempotency_key_reused` — D91, задача
  стыковки B9. Служебный роут отвечает на `Mismatch` так же, как на `Replay`.
- **Нет FK `idempotency_keys.account_id` → аккаунт:** таблицы аккаунтов ещё нет. FK с `ON DELETE CASCADE` и строку
  в удалении аккаунта добавляет B2.
- **CI красный до шага владельца:** read-only deploy key на спеке и секрет `SPEC_DEPLOY_KEY` в бэкенде.
- **`gh` на машине нет** — PR открывает владелец.
- **Указатель `spec/`** здесь и в приложении стоит на коммите ветки задачи спеки. После мержа спеки нужно сдвинуть
  на коммит её `staging` (шаг 14).
- **`/healthz` пишется в лог запроса** при каждом healthcheck Docker. На стенде это шум в journald; убрать
  из лога — по решению в задаче стенда.
- **Описание `UpgradeRequired`** в `openapi.yaml` противоречит D90 п. 5 — followups §38, B9 п. 7.

## Исправления по ревью/тестам (итерация 1)
Коммиты `de5390e`…`e21311b` (13 шт.), спека — `f0e6831` на ветке `tech/AG-0058`, приложение — `93da812` на ветке
`tech/AG-0058`. Исправлено 18 замечаний из 19; не исправлен блокер 2 (указатель `spec/`), причина — ниже.

### Исправлено
- **Блокер 1 — текст исключения в логе** (`de5390e`):
  - новый `core/logging/exceptions.py`, процессор `strip_exception_text` в `shared`. `shared` — это и цепочка
    structlog, и `foreign_pre_chain`, так что процессор видит и записи стандартного `logging`;
  - процессор убирает `exc_info` и `exception` и пишет `exc_type` и `where` (`файл:строка:функция`);
    `exc_info=True` разворачивается через `sys.exc_info()`;
  - у записей `logging` сообщение обрезается до первой строки: asyncio кладёт `repr(task)` с текстом исключения
    в строки после первой;
  - CatchAll берёт поля из того же `exception_fields`;
  - у движков приложения и Alembic — `hide_parameters=True`;
  - тест `test_exception_text_is_not_logged`: `uvicorn.error`, сторонний логгер, structlog с `exc_info=True`
    и настоящий `loop.call_exception_handler` asyncio. Маркера в логе нет, у каждой записи есть `exc_type` и `where`.
- **Просроченный ключ в `begin`** (`56aadb8`). Тест идёт по шагам:
  - ключ просрочен → `begin` без очистки → `Fresh`;
  - `complete` с другим ресурсом → `Replay` этого ресурса;
  - +24 ч 01 мин → `purge_expired` возвращает 1, потом 0 → `Fresh`.
- **Тест логов и фабрика `facts`** (`c00ed6f`):
  - эталон путей ПДн — собственный обход схемы в фабрике (`pii_paths`: 51 путь плюс q7_1), от `PiiRedactor`
    не зависит;
  - `build_all()` строит сэмпл на каждую не-null ветку каждого `oneOf`/`anyOf`, вложенные тоже: 34 сэмпла,
    1506 маркеров. Прощение `skipped` убрано;
  - каждый сэмпл валиден по схеме. Каждый путь из `pii_paths` заполнен хотя бы в одном сэмпле;
    `debtor_profile.sick_leave.text` и `blocks.admin_claim.last_reply.text` проверяются явно;
  - `test_redactor_agrees_with_reference` сверяет два независимых обхода: фабрики и фильтра.
- **Фильтр ПДн — по пути и значению** (`c00ed6f`):
  - пометка пути — OR места `$ref`, цели и комбинаторов (`true` сильнее `false`, `false` сильнее «нет пометки»).
    Комментарий в коде теперь говорит правду;
  - на пути `false` скаляр проходит, только если его допускает схема листа:
    - `enum` и `const` — с точным совпадением типа;
    - `bool` — только у листа `boolean`, числа — только у `number`/`integer`;
    - строка — только через `format: date|uuid` или `pattern`; свободная строка скрывается;
  - незнакомые ключи → `"[pii]"`, `"[pii]#2"`, …; список там, где схема его не ждёт, скрывается целиком;
  - тесты: невалидные `facts` из ревью и `template_id` числом, незнакомые ключи, OR пометок на временной схеме.
- **Кодоген** (`5fe1726`):
  - `tools/gen_models.py`: `EXTRA_COMPONENTS` добавляет во временную копию `openapi.yaml` компонент
    `ModelTurnResult` → `contract/turn_result.schema.json`. Спека не тронута;
  - в `<Имя>Ref` переименовываются только алиасы на объектные корни (с `properties`). `oneOf`-корень
    `TurnRequest` генерируется под своим именем;
  - тест корней дополнен `TurnRequest` и `ModelTurnResult`;
  - `test_turn_request_and_model_result_roots`:
    - `message` и `answers` разбираются в разные ветки `TurnRequest`, а оба поля сразу — ошибка;
    - по `get_args` в ветках `ModelTurnResult` есть `ModelReadyResult` и нет `ReadyResult`
      (architecture §7.5).
- **Спека и D96 п. 5** (`f0e6831`, `93da812`, указатель — `e21311b`):
  - спека:
    - `reference.md` §3: нераспознанная версия → `426`;
    - `confirmation.md`: «ниже минимума или не распознан»;
    - `nfr.md`: раздел «Совместимость»;
    - таблицы ошибок восьми `domain/*` (`auth`, `cases`, `documents`, `history`, `plan`, `reference`,
      `submissions`, `turns`): «или не распознан»;
  - приложение: D90 п. 5 — «уточнено D96 п. 5»; followups §38 — «или не распознана»;
  - `spec/` здесь и в приложении поднят на `f0e6831`.
- **Длинный `X-Contract-Version`** (`0bbe1d4`):
  - регулярка `\d{1,9}(?:\.\d{1,9}){0,5}`;
  - тесты: 5000 цифр и 7 компонентов → `None`; заголовок из 5000 цифр → `426` в форме `Error` с `Date`,
    в логе запроса — `contract_version: "invalid"`.
- **CI** (`28d42e2`):
  - отдельный job `spec-pointer` на PR и на push;
  - работа с deploy key вынесена в `.github/scripts/spec-submodule.sh` (режимы `init` и `pointer`), job `check`
    использует тот же скрипт.
- **Курсор** (`1b48fb8`):
  - `decode_cursor(cursor, model)` разбирает курсор через `model_validate_json(strict=True)`, любая ошибка → `422`
    с полем `cursor`;
  - пустой курсор и курсор без значения — первая страница;
  - тесты: чужой объект, неверный тип, лишний ключ.
- **Битый JSON в теле** (`1b48fb8`): у `json_invalid` теперь `fields: []`, есть тест.
- **Тип токена** (`642b194`): `sign` пишет `typ: "access"`, `verify` требует `exp`, `sub` и `typ == "access"`.
  Тесты: токен без `typ` и с `typ: refresh` → `401`.
- **Настройки** (`33cfaee`):
  - `ENV` без значения по умолчанию, `env_ignore_empty=True`;
  - в `dev` и `prod` обязательны `DATABASE_URL` и `LOG_HASH_KEY`;
  - `JWT_SIGNING_KID` должен быть в `JWT_KEYS`;
  - тесты — `tests/test_config.py`.
- **TTL идемпотентности** (`33cfaee`): `IdempotencyStore.from_settings` и `app.state.idempotency` из `create_app`,
  зависимость `Idempotency`. `probe` и `purge_expired` берут хранилище из настроек.
- **Compose** (`d03b032`):
  - `db` получает только `POSTGRES_*`, `migrate` — только `DATABASE_URL`, `api` — `.env`;
  - на стенде — `db.env` и `app.env`;
  - порты на `127.0.0.1`.
- **`make migrate` и `make purge`** (`d03b032`):
  - запуск через `uv run --env-file $(ENV_FILE)`;
  - в `.env.example` `DATABASE_URL` указывает на `localhost`;
  - `make env` берёт `JWT_KEYS` в одинарные кавычки: на JSON без кавычек парсер uv молча пропускает весь файл.
    Compose кавычки снимает, `make up` это не задевает;
  - строка в `CLAUDE.md` обновлена.
- **Тест `$ref`** (`427b675`):
  - обходит каждый `$ref` каждого ресурса реестра и разрешает его резолвером, вложенные ссылки тоже;
  - тест на копии спеки, где вложенная ссылка заменена на `NoSuchSchema`, — битая ссылка находится.
- **mypy strict** (`0c7ec13`): `files = ["src", "tests", "tools", "migrations"]`, это 51 файл. Найденные ошибки
  типов исправлены.
- **Неточная формулировка в dev-notes**: исправлен п. 4 «Тест соответствия». В п. 1 «Спайк» честно дописано,
  что переименование в `*Ref` не решило `TurnRequest` и `ModelTurnResult`.

### Не исправлено
- **Блокер 2 — указатель `spec/`.** Нужны пуш и мерж спеки, а пуш делается только по команде владельца.
  - Сейчас `spec/` здесь и в приложении стоит на `f0e6831` — коммите ветки задачи спеки, которой в `origin` нет.
  - Порядок:
    1. пуш веток `tech/AG-0058` спеки, приложения и бэкенда;
    2. PR;
    3. мерж спеки;
    4. подъём указателя на коммит `staging` спеки в приложении и здесь.
  - До этого новый job `spec-pointer` на PR будет красным — так и задумано.

### Отклонения от рекомендаций ревью
| Замечание | Что сделано | Почему |
|---|---|---|
| Блокер 1: процессор в `shared` и в `foreign_pre_chain` | Один процессор в `shared`; у записей `logging` сообщение обрезается до первой строки | `foreign_pre_chain` и есть `shared`. Обрезка нужна из-за asyncio: текст исключения у него в теле сообщения, а не в `exc_info` |
| Фильтр: пропускать строки, допустимые схемой листа | Свободные строки на путях `x-pii: false` (`alimony.share`, `enforcement.region`, `property[].description`) теперь скрываются | Схема не может подтвердить, что в свободной строке нет ПДн. Понадобятся в логах — открыть точечно |
| Спека: `reference.md`, `confirmation.md`, `nfr.md` | Плюс таблицы ошибок восьми `domain/*` | Иначе они противоречили бы D96 п. 5 и §3 `reference.md` |
| Кодоген: имена веток `TurnRequest` — через `title` в спеке | Ветки по-прежнему `Schema`, `SchemaModel`, `SchemaModel1`; дубли `SchemaModel2` и `Schema_1` (модули `turn_request.py` и `turn_result.py`) остались | `title` — правка договора, это followups §38, а не эта задача. Риск из ревью (`isinstance(x, SchemaModel)` в B5) до §38 остаётся |
| `make migrate`/`make purge` | В `Makefile` — `ENV_FILE ?= .env` | Для стенда или другого файла окружения |
| Тест `$ref` | 8 параметризованных тестов заменены двумя (обход и негативный кейс) | Поэтому pytest показывает 133 теста вместо 139. Покрытие не уменьшилось: обходятся все ссылки всех документов |

### Проверка
- `make check`:
  - ruff — «All checks passed!», `ruff format --check` — 77 файлов без изменений;
  - mypy strict — «Success: no issues found in 51 source files»;
  - pytest — **133 passed, 37 skipped** (векторы `deadline` и `writ_initiation`, B4).
- `make gen` без диффа, повторный прогон даёт те же байты.
- Мутации; после каждой исходники восстановлены, тесты её ловят:
  - `strip_exception_text` убран из `shared`;
  - убрана обрезка до первой строки;
  - мутация ревьювера в `idempotency.py:89` (строка → `pass`);
  - мутация ревьювера с `.text` в фильтре — падают 2 теста;
  - игнор пометки места `$ref` — 2;
  - пропуск любой строки;
  - сохранение незнакомого ключа;
  - пропуск любого числа;
  - регулярка версии без ограничений — 3.
- Живой uvicorn (`--factory`, тестовое приложение в scratchpad):
  - стрим падает после первого чанка с почтой и маркером в тексте исключения. Запись uvicorn «Exception in ASGI
    application» содержит только `exc_type` и `where`, маркеров в логе 0;
  - заголовок из 5000 цифр → `426` в форме `Error`.
- `make up` с новым compose:
  - `db` и `api` healthy, `migrate` завершился с кодом 0, порты на `127.0.0.1`;
  - `/healthz` → 200, `abc` → `426`, `0.2` → `404 not_found`;
  - в контейнере `migrate` из наших переменных — только `DATABASE_URL`, в `db` — только `POSTGRES_*`;
  - в логах `api` маркеров нет.
- `make migrate` и `make purge` с `.env` от свежего `make env` (копия в scratchpad): Alembic отработал,
  `purge` → `deleted 0`.
- `docker compose config` валиден для `compose.yaml` и `compose.dev.yaml` (второй — на копии).
- Проверка предка в CI — локально: `ad9b19f` не предок `origin/staging` спеки (так и ожидалось), `089bfc6` — предок.
- **Не проверено:**
  - CI на GitHub: ничего не запушено, секрета `SPEC_DEPLOY_KEY` нет;
  - `contract_test` приложения на `f0e6831`. Изменились только `docs/backend/*.md`, `contract/` и `openapi.yaml`
    не тронуты.

### Владельцу и тестировщику
- **Локальный `.env`, созданный до правки,** не работает с `make migrate` и `make purge`: в `DATABASE_URL` хост `db`,
  а `JWT_KEYS` без кавычек. Пересоздать: `rm .env && make env`.
- `make up` пересоздал контейнер `db` с портом на `127.0.0.1`; том сохранён.
- Два коммита ушли без линтера: `642b194` (`S105` в `tokens.py`) и `d03b032` (длинная строка в `make_env.py`).
  Исправлено в `33cfaee` и `0c7ec13`, при squash пропадёт.
