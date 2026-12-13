# Заметки разработки — AG-0058

## Что сделано
- **0. Ветки.**
  - Бэкенд: `tech/AG-0058` от `origin/staging` (upstream снят).
  - Спека: ветка `tech/AG-0058` внутри сабмодуля `spec/`, коммит `ad9b19f`.
  - Приложение: `tech/AG-0058` от свежего `origin/staging`, коммит `ea57fe7`; рабочая копия приложения возвращена на `staging`.
- **1. Спайк кодогена.** Итог:
  - один проход datamodel-code-generator по подготовленной копии `spec/contract/` + `openapi.yaml` работает;
  - компоненты-алиасы `openapi.yaml` (`Facts`, `TurnRequest`, `PlanContent`) переименовываются в `<Имя>Ref`, иначе
    генератор называет корневые модели `Schema_1`;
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
  - тест соответствия: модели совпадают со схемами, ответы сквозных правил валидируются по `openapi.yaml`.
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
