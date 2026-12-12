# План реализации — AG-0058

## Подход
Каркас сервера в одном PR бэкенда (ветка `tech/AG-0058`): этапы — отдельные проверяемые коммиты `[AG-0058] …`.
Плюс PR в спеку (доки) и PR в приложение (D96, подъём сабмодуля) — ветки `tech/AG-0058` там же.

- **Структура — по компонентам брифа §3** (как feature-based во Flutter): `src/alimentgo/<компонент>/`, сквозное —
  `src/alimentgo/core/`. В B0 есть `core/`, `auth/` (только проверка токена), `calendar/`, `contract/`; остальные
  компоненты появляются в своих эпиках. Отвергнуто: плоские слои (`api/`, `services/`, `repos/`) — фича размазывается
  по дереву.
- **Стек:** Python 3.14; FastAPI, Pydantic v2, pydantic-settings, uvicorn; SQLAlchemy 2 (async) + psycopg 3 (один
  драйвер для async-приложения и синхронного Alembic); Alembic; PyJWT; structlog; jsonschema + referencing (проверка
  ответов по схемам); PyYAML (чтение `openapi.yaml`); datamodel-code-generator, pytest, pytest-asyncio, httpx, ruff,
  mypy (strict) — dev. PostgreSQL 17. Менеджер — uv, `uv.lock` в репозитории.
- **Первым — спайк кодогена:** главный технический риск (OpenAPI 3.1 с относительными `$ref` в JSON Schema 2020-12).
- **JWT — HS256 с `kid`:** токены выдаёт и проверяет один сервис; асимметрия нужна, только если проверять будет
  другой сервис.
- **Логи — allowlist:** лог запроса собирается из фиксированного набора полей, тела в него физически не попадают;
  структуры с `facts` — через `PiiRedactor` по `x-pii`.

Уточнения к анализу (согласованы):
- **Минимум версии контракта — явный конфиг** `MIN_CONTRACT_VERSION` (на старте `0.2`), не чтение
  `spec/contract/VERSION`: иначе подъём договора сам поднимал бы минимум и ломал старое приложение (D92 п. 6).
- **Job деплоя не делается:** без аккаунта его не проверить, выключенный job — мёртвый код. CI собирает образ без push;
  деплой — задача стенда.

## Шаги

0. **Ветки.** Здесь `tech/AG-0058` от `staging`. Спека правится **через сабмодуль `spec/` этого репозитория** (ветка
   `tech/AG-0058` внутри `spec/`), рабочую копию `../aliment-go-spec-private` не трогать. В приложении — ветка
   `tech/AG-0058` от свежего `origin/staging` (перед переключением — `git status` чистый, иначе стоп и вопрос).

1. **Спайк кодогена** (timebox ~2 ч, итог — в `03-dev-notes.md`).
   - datamodel-code-generator: вход `spec/docs/api/openapi.yaml` (`--input-file-type openapi`), выход
     `--output-model-type pydantic_v2.BaseModel`, модульный вывод в каталог, `--disable-timestamp`,
     `--use-annotated`, `--field-constraints`, `--target-python-version 3.14`; подобрать флаги для `oneOf`
     с `discriminator`, `const`, `nullable` 3.1 (`type: [..., "null"]`).
   - Проверить: все `$ref` в `../../contract/*.json` разрешены; `ModelTurnResult` и `TurnResult` — разные классы,
     нет `ReadyResult1` / `Model1`; `x-pii` не теряется для реестра (реестр читает схему напрямую, не модели);
     модели различают «`null`» и «нет ключа» через `model_fields_set` (D44).
   - Не справляется одним проходом — **запасной путь:** два прохода (`contract/*.schema.json` как JSON Schema →
     `contract/models/contract/`, затем `openapi.yaml` с подменой `$ref` на готовые модули). Оба не работают —
     стоп и вопрос: ручные модели противоречат D87.

2. **Каркас.**
   - `git submodule add -b staging https://github.com/navruzaavazova/aliment-go-spec.git spec`, указатель —
     текущий `origin/staging` спеки (D95 п. 3).
   - `pyproject.toml`: `requires-python = ">=3.14,<3.15"`, зависимости — точные пины `==` (последние стабильные
     на момент `uv add`), `[tool.ruff]`, `[tool.mypy]` strict (сгенерированные модели — без строгих правил ruff,
     но под mypy), `[tool.pytest.ini_options]`. `.python-version`.
   - `Makefile`: `install` (`uv sync`), `gen`, `lint`, `typecheck`, `test`, `migrate`, `up`, `down`.
   - `src/alimentgo/core/spec_paths.py` — **единственная точка** к `spec/`: корень из конфига (`SPEC_DIR`, по умолчанию
     `<repo>/spec`); нет `spec/contract/VERSION` — `RuntimeError("сабмодуль spec/ не инициализирован: git submodule
     update --init")`. Тесты используют её же — пропуска без `spec/` нет (как D95 п. 5).
   - `src/alimentgo/core/config.py` — `Settings` (pydantic-settings, только окружение): `ENV` (`local|test|dev|prod`),
     `DATABASE_URL`, `MIN_CONTRACT_VERSION`, `JWT_KEYS`, `JWT_LEEWAY_SEC`, `LOG_HASH_KEY`, `SPEC_DIR`. Секретов
     по умолчанию нет; `.env.example` без значений.
   - `src/alimentgo/main.py` — `create_app(settings)`; FastAPI `docs_url`/`openapi_url` включены только в `local`
     (схема фреймворка — справка, D87). `/healthz` → `200 {"status": "ok"}`, без БД, без авторизации, вне `/api/v1`.

3. **CI** — `.github/workflows/ci.yml` (push и PR в `staging`).
   - `actions/checkout` (по SHA) без сабмодулей → ssh-agent с `secrets.SPEC_DEPLOY_KEY` (своими шагами, без сторонних
     actions) → `git config --global url."git@github.com:navruzaavazova/aliment-go-spec".insteadOf
     "https://github.com/navruzaavazova/aliment-go-spec"` → `git submodule update --init`.
   - Указатель `spec/` — предок `origin/staging` спеки (`git -C spec merge-base --is-ancestor HEAD origin/staging`) —
     только на push в `staging` (на PR ветка спеки задачи допустима).
   - `astral-sh/setup-uv` (по SHA), `uv sync --locked`, `make lint typecheck`, `make gen && git diff --exit-code`,
     `make test` с сервис-контейнером `postgres:17`, `docker build`.
   - Шаг владельца: read-only deploy key на спеке, приватная часть — секрет `SPEC_DEPLOY_KEY` бэкенда.

4. **Кодоген и реестр схем.**
   - `make gen` → `src/alimentgo/contract/models/` (сгенерированное, в репозитории; шапка — «generated from spec/,
     не править руками»).
   - `src/alimentgo/contract/schemas.py` — `referencing.Registry` из `spec/contract/*.json` и компонентов
     `openapi.yaml` (URI файлов — как у `$ref`); функция `schema_for(component)`.
   - `tests/support/contract.py` — `assert_conforms(response, "Error" | "UpgradeRequired" | "Unauthorized" | …)`:
     для `responses/*` берёт `content.application/json.schema`, валидирует `Draft202012Validator`. Этим же хелпером
     B1+ проверяют операции.

5. **HTTP-правила** — `src/alimentgo/core/http/`.
   - `errors.py`: `ApiError(status, code, message, **extra)` → `{detail: {code, message, …}}`. Обработчики:
     `RequestValidationError` → `422 validation_error`, `fields` — пути в формате договора (`answers.0.question_id`:
     без `body`, индексы числами; параметры — по имени), без `input`, `ctx`, `msg` со значением; Starlette 404 →
     `not_found`, 405 → `method_not_allowed`; необработанное → `500 internal_error` (в лог — тип исключения
     и место, без `str(exc)`).
   - `contract_version.py` — чистое ASGI-middleware, самое внешнее (до роутинга и авторизации): заголовка нет —
     пропуск (D90 п. 5); значение — `^\d+(\.\d+)*$` → кортеж чисел, сравнение с `MIN_CONTRACT_VERSION`; ниже или
     не распознано (D96) — `426` в форме `UpgradeRequired`. `/healthz` не проверяется.
   - `date_header.py` — `Date` (IMF-fixdate, `email.utils.format_datetime(usegmt=True)`) в момент отправки ответа;
     у uvicorn `date_header=False` (его дата кэшируется до секунды).
   - `pagination.py` — `Page[T] {items, next_cursor}`, курсор — base64url(JSON) непрозрачный; битый → `422
     validation_error`, `fields: ["cursor"]`.
   - Порядок middleware: contract_version → date → request_log → роутинг.

6. **Bearer JWT** — `src/alimentgo/auth/tokens.py`, `auth/deps.py`.
   - `KeyRing` из `JWT_KEYS` (JSON `{kid: секрет base64}`, 1–2 ключа, ≥ 32 байт); подпись B2 — ключом
     `JWT_SIGNING_KID` (в B0 только поле конфига).
   - `verify_access_token(token) -> AccessClaims(sub: UUID, exp, kid)`: HS256 только (`algorithms=["HS256"]`),
     обязательны `kid` в заголовке, `exp`, `sub`; неизвестный `kid`, плохая подпись, истёк, нет токена → `401
     unauthorized` в форме `Unauthorized` + `WWW-Authenticate: Bearer`.
   - `current_account_id` — зависимость FastAPI. Проверка состояния аккаунта — B2.
   - `tests/support/tokens.py` — подпись тестовым ключом окружения `test`.

7. **Логи без ПДн** — `src/alimentgo/core/logging/`.
   - `setup.py`: structlog → JSON в stdout; уровень из конфига; стандартный `logging` (uvicorn, SQLAlchemy) — через
     тот же рендер; access-лог uvicorn выключен (свой ниже).
   - `request_log.py`: одно событие на запрос — `method`, `path` (без query), `status`, `duration_ms`,
     `contract_version`, `request_id`, `account_id` (если есть). Других полей нет.
   - `pii.py`: `PiiRedactor` строится при старте из `spec/contract/facts.schema.json` (обход с `$ref`): листья
     и массивы с `x-pii: true` → `"[pii]"`; плюс **все** `situation.clarifications[].answer` (q7_1 до контракта 0.3,
     `nfr.md` §1; тип вопроса без банка не узнать — лишнее скрытие безопасно). Процессор structlog прогоняет через
     него ключ `facts` и `compact_facts` любого события.
   - `email_ref(email) -> str` — HMAC-SHA256 нормализованной почты на `LOG_HASH_KEY` (D92 п. 2), для B2.
   - Тест `test_logs_have_no_pii`: синтетическая фикстура `tests/fixtures/facts_all_pii.json` — все `x-pii`-поля
     заполнены уникальными маркерами плюс ответ q7_1 текстом; (а) запрос на тестовый роут с этим телом и ошибкой
     валидации, (б) событие с `facts=` — в захваченном выводе нет ни одного маркера. Фикстура проходит
     `facts.schema.json`.

8. **БД, миграции, идемпотентность.**
   - `src/alimentgo/core/db/`: `engine`/`async_sessionmaker` из `DATABASE_URL` (`postgresql+psycopg://`), `Base`
     с naming convention ограничений; сессия на запрос — зависимость.
   - Alembic: `migrations/` (`env.py` синхронный, тот же URL), `make migrate`; первая миграция —
     `idempotency_keys`: `account_id uuid`, `operation text`, `key uuid`, `fingerprint bytea null`,
     `resource_id uuid null`, `response_status smallint null`, `created_at`, `expires_at timestamptz`;
     PK (`account_id`, `operation`, `key`); индекс по `expires_at`. FK на аккаунт нет — таблицы аккаунтов ещё нет.
   - `src/alimentgo/core/idempotency.py`: `IdempotencyStore.begin(session, account_id, operation, key,
     fingerprint | None) -> Fresh | Replay(resource_id, status) | Mismatch(resource_id, status)`; запись ключа —
     `INSERT … ON CONFLICT DO NOTHING` + `SELECT … FOR UPDATE` в транзакции ресурса; просроченный ключ —
     удаляется и считается отсутствующим; `complete(resource_id, status)`. TTL — 24 ч (конфиг). Что делать при
     `Mismatch`, решает операция (до B9 — `Replay`).
   - `python -m alimentgo.jobs.purge_expired` — удаление просроченных ключей; расписание — задача стенда.
   - Тест на роуте, который монтирует только `tests/support/probe_app.py`: повтор → тот же ресурс; после срока —
     новый; чужой аккаунт с тем же ключом — свой ресурс; гонка двух запросов с одним ключом — один ресурс;
     не UUID → `422`.

9. **Календарь** — `src/alimentgo/calendar/working_days.py`.
   - `WorkingDayCalendar.load(spec_paths)` — все `contract/calendar/ru/*.json`, проверка по `calendar.schema.json`
     при загрузке; `is_working(d)`, `add_working_days(start, days) -> date | None` (`None` за покрытыми годами —
     правило векторов; старт в непокрытом году допустим — вектор `wd_start_outside_years`).
   - Тесты: каждый файл проходит схему; поле `working_days` года = расчёт (будни − `non_working_weekdays` +
     `working_weekends`) — это «синхронизация» бэкенда; `deadlines.json` проходит `deadlines.schema.json`;
     параметризованно по векторам: `working_days` (15) — зелёные; `deadline`, `writ_initiation` — `skip("B4: сроки
     подач")`; неизвестный `kind` — `fail`.

10. **Docker и окружения.**
    - `Dockerfile`: multi-stage (uv из образа `ghcr.io/astral-sh/uv` по тегу-пину, `python:3.14-slim`), non-root,
      `uv sync --locked --no-dev`, копия `spec/` без `.git` в образ (spec-repo §4), запуск uvicorn.
    - `compose.yaml` (локально): `postgres:17` (том), `migrate` (one-shot `alembic upgrade head`), `api`; переменные —
      из `.env` (в `.gitignore`), пример — `.env.example`. `make up` — всё одной командой; `/healthz` отвечает.
    - `compose.dev.yaml` (стенд): то же, драйвер логов `journald`; срок 14 дней (`MaxRetentionSec`) — в задаче стенда.
    - `.dockerignore`.

11. **Документы бэкенда.**
    - `CLAUDE.md`: «Стек» — реальные команды вместо плейсхолдеров, структура пакета, `make`-цели; «⏳ AG-0058» убрать.
    - `.workflow/roles/_project.md` «Стек и правила кода»; плейсхолдеры `<⏳ AG-0058>` в `roles/planner.md`
      и других ролях — `grep -rn "AG-0058" .workflow/roles CLAUDE.md`.
    - `README.md` бэкенда — короткий: клон с сабмодулем, `make install up test`.

12. **PR в спеку** (коммит внутри `spec/`, ветка `tech/AG-0058` спеки):
    - `docs/backend/nfr.md` §7 — Q104, Q105 ✅ D96 (Yandex Cloud `ru-central1`; PostgreSQL: `dev` — контейнер,
      `prod` — управляемый);
    - `docs/backend/data-model.md` — вводная («СУБД не выбирается» → PostgreSQL, D96);
    - `docs/backend/spec-repo.md` — §4 «Бэкенд» (подключён AG-0058), §7 п. 6 ✅;
    - `docs/backend/roadmap.md` — B0: п. 3 ✅ AG-0058, новый п. 4 «Стенд `dev`» (ВМ 2 vCPU 20 % / 2 ГБ, Compose,
      деплой из CI, Lockbox, срок логов 14 дней, расписание `purge_expired`), «Решить» — ✅; DoD «стенд поднят» — п. 4;
    - `docs/backend/README.md` §8 — сабмодуль подключён.

13. **PR в приложение** (`tech/AG-0058`, один PR):
    - `docs/decisions.md` — **D96 «Стек и инфраструктура бэкенда»** (номер сверить по свежему `origin/staging`;
      счётчик в заголовке реестра): стек и инструменты; Q104 — Yandex Cloud `ru-central1`, стенд `dev` ≈ 1 700 ₽/мес
      (`docs/hosting-comparison.md` задачи); Q105 — PostgreSQL 17 (`dev` — контейнер, `prod` — управляемый, B12);
      `/healthz` — служебный, вне договора; срок логов `dev` — 14 дней, `prod` — после Q66; нераспознаваемое
      `X-Contract-Version` — `426`; минимум версии — явный конфиг; «стенд `dev` поднят» — отдельная задача B0.
      Почему / Отвергнуто — из анализа и сравнения;
    - `docs/open-questions.md` — Q104, Q105 ✅ D96;
    - `docs/followups.md` — описание `UpgradeRequired` («…или заголовка нет») противоречит D90 п. 5 — править
      в задаче стыковки B9 п. 7 вместе с `required: false`;
    - подъём сабмодуля `spec/` на коммит из шага 12; `contract_test` и тесты на спеке зелёные.

14. **Мерж и указатель:** спека → приложение (подъём на коммит `staging` спеки) → здесь указатель `spec/` на тот же
    коммит `staging` спеки, CI зелёный → PR бэкенда. Пуш — только по команде владельца.

## Затрагиваемые модули и файлы
- Новое: `pyproject.toml`, `uv.lock`, `.python-version`, `Makefile`, `.gitmodules`, `spec/`, `Dockerfile`,
  `.dockerignore`, `compose.yaml`, `compose.dev.yaml`, `.env.example`, `README.md`, `.github/workflows/ci.yml`,
  `migrations/`, `alembic.ini`.
- `src/alimentgo/`: `main.py`; `core/` — `config.py`, `spec_paths.py`, `http/` (`errors.py`, `contract_version.py`,
  `date_header.py`, `pagination.py`), `logging/` (`setup.py`, `request_log.py`, `pii.py`), `db/`, `idempotency.py`;
  `auth/` — `tokens.py`, `deps.py`; `calendar/working_days.py`; `contract/` — `models/` (генерация), `schemas.py`;
  `jobs/purge_expired.py`.
- `tests/`: `support/` (`contract.py`, `tokens.py`, `probe_app.py`, `db.py`), `fixtures/facts_all_pii.json`, тесты
  по шагам 4–9.
- Правки: `CLAUDE.md`, `.workflow/roles/*.md`, `.gitignore` (при необходимости).
- Спека: `docs/backend/{nfr,data-model,spec-repo,roadmap,README}.md`.
- Приложение: `docs/{decisions,open-questions,followups}.md`, указатель `spec/`.

## Вне scope
- Операции B1+ и их модели в работе (модели генерируются, но не используются).
- Выдача токенов, таблица аккаунтов, проверка состояния аккаунта (B2); FK `idempotency_keys` на аккаунт
  и удаление ключей с аккаунтом — B2, с делом — B3.
- Стенд `dev`, деплой из CI, Lockbox, домен и TLS, расписание `purge_expired` — задача стенда.
- Трекер ошибок (B12), rate limit (B2, B9), воркер хода и очереди (B5), файловое хранилище (B7), почта (B2).
- Векторы `deadline` и `writ_initiation` (B4); правка формы договора — не здесь.

## Риски и запасные варианты
- **Кодоген** не переваривает `$ref` между файлами или `oneOf` — запасной путь шага 1 (два прохода); оба нет — стоп.
- **Доступ к приватной спеке в CI:** нет deploy key — CI красный громко. Если `insteadOf` не срабатывает
  у `submodule update` — `git -c url…insteadOf=… submodule update` в той же команде.
- **psycopg 3 — LGPL-3.0:** для серверного использования без модификации допустимо; запасной — asyncpg (BSD)
  + psycopg2 для Alembic.
- **Python 3.14:** нет колеса у зависимости — откат на 3.13 (одна строка в `pyproject` и Dockerfile).
- **Pydantic и D44** (`null` против нет ключа) — проверяется в спайке; бизнес-логика — B3.
- **Ошибки валидации несут значение** (`input` в `RequestValidationError`, `str(ValidationError)`) — обработчик
  и тест п. 7 ловят.
- **YAML 1.1** при чтении `openapi.yaml` (PyYAML: `yes`/`no` → bool): сейчас голых `yes`/`no` в файле нет; тест
  реестра сверяет, что строковые `enum` остались строками.
- **Нет паритета СУБД `dev`/`prod`** — та же major-версия 17, миграции в CI на PostgreSQL.

## Критерии готовности
- CI зелёный на коммите `staging` спеки: ruff, mypy strict, кодоген без диффа, pytest, `docker build`.
- Тесты:
  - `426`: ниже минимума, без токена, на несуществующем пути, `0.10` против `0.9`, мусор → `426`; без заголовка —
    обслуживается; `/healthz` — без проверки; ответ проходит `assert_conforms("UpgradeRequired")`;
  - формат ошибки: `422` с `fields` в формате договора без значений, `404`, `405`, `500` — по `Error`;
  - Bearer: нет токена, истёк, чужая подпись, неизвестный `kid`, второй ключ ротации проходит, выведенный ключ —
    `401` по `Unauthorized`;
  - `Date` в каждом ответе, IMF-fixdate, расхождение с часами теста ≤ 1 с;
  - курсор: круговой тест, битый → `422`;
  - идемпотентность — сценарии шага 8, включая гонку;
  - логи: `test_logs_have_no_pii` — ни одного маркера `x-pii` и ответа q7_1;
  - календарь: схема, сверка `working_days`, 15 векторов зелёные, неизвестный вид — падение;
  - без `spec/` — падение с подсказкой `git submodule update --init`.
- `make up` поднимает локальное окружение, `/healthz` → `200`.
- `CLAUDE.md` и роли без «⏳ AG-0058»; команды в `CLAUDE.md` работают.
- PR спеки и PR приложения (D96, Q104/Q105 ✅, followups, подъём) готовы к мержу вместе; указатель здесь — на коммит
  `staging` спеки после её мержа.
