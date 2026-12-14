# Ревью — AG-0058

## Вердикт
Нужны исправления. Каркас сделан аккуратно: сквозные правила, JWT, миграции, образ и CI. Мержить пока нельзя по двум
причинам: текст исключений попадает в лог через стандартный `logging`, а указатель `spec/` стоит на ветке задачи.
Кроме того, несколько тестов не ловят то, что заявляют, — это проверено мутациями.

Ревью проводил отдельный агент с чистым контекстом.

## Замечания
### Критичные (блокируют)
- [ ] `src/alimentgo/core/logging/setup.py:55-61` (связано: `core/http/middleware.py:155-156`, `core/db/session.py:26`) —
  **текст исключения попадает в лог.** Проверено на живом uvicorn.
  - Что происходит. Записи стандартного `logging` с `exc_info` проходят через `JSONRenderer`, а он сериализует их
    через `repr()`. В лог попадает `"exc_info": ["<class 'RuntimeError'>", "RuntimeError('…текст…')", "<traceback object>"]`.
  - Кто так пишет. Uvicorn («Exception in ASGI application»), asyncio («Task exception was never retrieved»)
    и сторонние библиотеки.
  - Сценарий. `StreamingResponse` падает после первого чанка с `RuntimeError("… user@example.ru")`. CatchAll видит,
    что ответ уже начат, и делает `raise`. Uvicorn логирует исключение — почта в JSON-логе.
  - Тем же путём уйдут исключения psycopg и SQLAlchemy с `[parameters: …]` и `DETAIL: Key (email)=(…)`. В B2, B3 и B7
    это реальные почта и ФИО.
  - Сам traceback при этом не выводится, только `<traceback object>`. Лог получается и небезопасным, и бесполезным.
  - Исправление:
    - процессор в `shared` и в `foreign_pre_chain`, который заменяет `exc_info` на `exc_type` + `where`,
      как уже делает CatchAll;
    - `create_async_engine(..., hide_parameters=True)`;
    - тест: запись в `uvicorn.error` и `asyncio` с `exc_info=RuntimeError(<маркер>)` не содержит маркера.
- [ ] `spec` (указатель сабмодуля) — **стоит на `ad9b19f`.** Это коммит ветки `tech/AG-0058` спеки, а в `origin` спеки
  этой ветки нет. На тот же коммит смотрит `ea57fe7` приложения.
  - Это шаг 14 плана, но он же условие мержа.
  - Порядок: пуш спеки → мерж спеки → подъём указателя на коммит `staging` спеки, в приложении и здесь.

### Важные
- [ ] `src/alimentgo/core/idempotency.py:89`, `tests/test_idempotency.py:75-98` — **удаление просроченного ключа внутри
  `begin` не покрыто тестом.**
  - Тест сначала зовёт `purge_expired`, потом `begin`, поэтому до строки 89 дело не доходит.
  - Мутация: строка 89 заменена на `pass` — все 6 тестов зелёные.
  - Сценарий. Пока у `purge_expired` нет расписания (стенд `dev` — B0 п. 4), ключ старше 24 ч без этой строки навсегда
    отдаёт старый ресурс.
  - Исправление: до вызова purge добавить шаг «часы +24 ч 01 мин → `begin` → `Fresh`».
- [ ] `tests/support/facts_factory.py:88-95,142-152`, `tests/test_logging.py:29` — **тест логов не проверяет 9 из 55
  полей с `x-pii`.**
  - Маркеров не получают все `*.text` у раскрытий `FollowUpAnswer` — ровно свободный текст из D93:
    - `debtor_profile.sick_leave.text`, `debtor_profile.tax_deductions.text`;
    - `liability.penalty_claimed.text`;
    - `blocks.arrest_sale.{arrest_imposed,appraisal_done,keep_offer_received}.text`;
    - `blocks.koap_5_35_1.ruling_received.text`, `blocks.admin_claim.last_reply.text`;
    - `situation.clarifications[].answer.text` (q7_1).
  - Почему. Фабрика берёт первую не-null ветку `oneOf`, а это enum-строка. Объектная ветка с `text` попадает в `skipped`,
    и проверка покрытия её прощает.
  - Мутация: в `_walk` добавлено `if path.endswith(".text") and not path.startswith("situation"): return value` —
    `tests/test_logging.py` 6/6 зелёные.
  - Проверка покрытия к тому же циклична: эталонный список путей берётся из `PiiRedactor.marks`, то есть из того же кода,
    который проверяется.
  - Исправление:
    - отдельный сэмпл на каждую ветку `oneOf`/`anyOf`;
    - убрать прощение `skipped`;
    - эталон путей — собственный обход схемы в фабрике (`_resolve` с внешними `$ref` там уже есть).
- [ ] `src/alimentgo/core/logging/pii.py:79,82-83` — **фильтр ПДн решает по пути, а не по типу значения.**
  Проверено запуском.
  - Путь с `x-pii: false` пропускает любой скаляр как есть:
    - `{"blocks": "Иванов Иван паспорт 4510 123456"}`;
    - `{"alimony": {"kind": "Иванов Иван Иванович"}}`;
    - строки вместо массивов в `property`, `submissions`, `situation.clarifications`.
  - Ключи словарей выводятся всегда: `{"blocks": {"Иванов Иван": 1}}` — ключ попадёт в лог.
  - Сейчас `facts` в лог никто не пишет. Но фильтр — страховка ровно на случай невалидного `facts`
    (например, 422 у `patchCaseFacts`).
  - Исправление:
    - на путях `false` пропускать только `bool`, `int`, `float`, `None` и строки, допустимые схемой листа
      (`enum`, `const`, `format: date|uuid`, `pattern`);
    - незнакомые ключи маскировать.
  - Отдельно: комментарий `pii.py:49` («true в любом месте — true») неверен. `_resolve_local:31` отдаёт приоритет
    соседнему `x-pii`: `{"$ref": X(x-pii: true), "x-pii": false}` даёт `false`. В текущей схеме таких мест нет,
    но код надо привести к OR по месту ссылки и цели.
- [ ] `tools/gen_models.py`, `tests/test_spec_and_contract.py:49-61` — **у `TurnRequest` нет стабильного класса,
  `ModelTurnResult` не генерируется.**
  - Корень `createTurn` — `TurnRequestRef` или `SchemaModel2`, его ветки — `Schema`, `SchemaModel`, `SchemaModel1`.
  - `ModelTurnResult` из `contract/turn_result.schema.json` не генерируется вовсе: в `openapi.yaml` это не компонент.
  - Критерий спайка из плана («`ModelTurnResult` и `TurnResult` — разные классы») не выполнен, а dev-notes пишут,
    что переименование в `*Ref` проблему убрало.
  - Сценарий. B5 станет различать ветки хода через `isinstance(x, SchemaModel)`, а это имя сдвинется при любой правке
    спеки. Тест корней не проверяет ни `TurnRequest`, ни `ModelTurnResult`, поэтому зелёный.
  - Исправление:
    - во временной копии `openapi.yaml` (спеку не трогая) добавить компонент
      `ModelTurnResult: {$ref: '../../contract/turn_result.schema.json'}`;
    - добавить оба имени в тест корней;
    - имена веток `TurnRequest` — через `title` в спеке (followups §38); в dev-notes описать это честно.
- [ ] `spec/docs/backend/domain/reference.md:84,95`, `confirmation.md:102`, `nfr.md:115-116` — **спека не согласована
  с D96 п. 5** («нераспознанная версия → 426»).
  - Поправлен только README §8.
  - `reference.md:84` прямо говорит: «`426` — только при явной версии ниже минимума». `domain/*` — первый уровень
    иерархии истины, и разработчик B1 по нему станет пропускать `abc`.
  - В D90 п. 5 (`../aliment-go-private/docs/decisions.md:2619`) нет пометки «уточнено D96 п. 5», хотя в реестре так
    принято (D90 ↔ D93).
  - В followups §38, в пункте про описание `UpgradeRequired` для B9 п. 7, дописать «или не распознана».
- [ ] `src/alimentgo/core/contract_version.py:5,15`, `core/http/middleware.py:107-122` — **очень длинный
  `X-Contract-Version` даёт 500 не по договору.** Проверено запуском.
  - Сценарий. Заголовок из 5000 цифр → `int()` падает на лимите в 4300 цифр с `ValueError`.
  - Ошибка возникает во внешнем middleware, мимо CatchAll. Ответ — plain-text `500 Internal Server Error`, без `Date`
    и не в форме `Error`.
  - В `finally` лога запроса тот же разбор падает ещё раз — события `request` нет, текст исключения уходит
    в `uvicorn.error` (см. блокер 1).
  - Исправление: ограничить регулярку (например, `\d{1,9}(?:\.\d{1,9}){0,5}`) или ловить `ValueError` → `None`;
    добавить тест.
- [ ] `.github/workflows/ci.yml:58-64` — **указатель `spec/` проверяется только после мержа.**
  - Проверка «`spec/` — предок `staging` спеки» идёт только на push в `staging`. PR с указателем на ветку задачи
    мержится зелёным, красным становится уже `staging`.
  - Спека по процессу мержится первой, так что к мержу PR бэкенда указатель обязан стоять на `staging` спеки.
  - Исправление: проверять уже на PR или хотя бы выводить `::warning::`.

### Незначительные
- [ ] `src/alimentgo/core/http/pagination.py:28-37` — **курсор не валидируется.**
  - Курсор — base64 от JSON, клиент может собрать его сам. Валидный курсор с чужим содержимым (`{"x":1}`) →
    `KeyError` в роутере → 500 вместо 422.
  - Исправление: `decode_cursor(cursor, model: type[BaseModel])` с 422 на `ValidationError`. Смысл пустого `?cursor=`
    определить в одном месте.
- [ ] `src/alimentgo/core/http/errors.py:63-77` — **битый JSON в теле даёт `fields: ["38"]`.** В `fields` попадает
  позиция символа из `loc=("body", pos)`, а не путь поля. Для `type == "json_invalid"` отдавать `fields: []`.
- [ ] `src/alimentgo/auth/tokens.py:79-85` — **нет claim типа токена.** Сейчас не стреляет. Но если B2 подпишет
  refresh-JWT тем же ключом с `sub` и `exp`, refresh пройдёт как access. Дёшево заложить сейчас: `sign` пишет
  `typ: "access"`, `verify` его требует.
- [ ] `src/alimentgo/core/config.py:22,26,35` — **настройки открыты по умолчанию.**
  - `ENV` по умолчанию `local`: если на стенде забыть `ENV`, откроются `/docs` и `/openapi.json`.
  - `DATABASE_URL` необязателен и в `dev`/`prod`: `/healthz` зелёный, а всё, что ходит в БД, — 500.
  - `JWT_SIGNING_KID` не сверяется с `JWT_KEYS`.
  - Исправление: `ENV` без значения по умолчанию. В `model_validator` для `dev`/`prod` требовать `DATABASE_URL`
    и `LOG_HASH_KEY` и проверять, что `JWT_SIGNING_KID` есть в `JWT_KEYS`.
- [ ] `compose.dev.yaml:14`, `compose.yaml:5-7,28-29` — **лишние секреты и открытые порты.**
  - Контейнер `db` получает всё окружение приложения (`JWT_KEYS`, `LOG_HASH_KEY`, позже всё из Lockbox). Разделить
    на `db.env` и `app.env`; `migrate` — только `DATABASE_URL`.
  - Порты 5432 и 8000 слушают `0.0.0.0`, а у БД пароль `alimentgo`. Лучше `127.0.0.1:`.
- [ ] `tests/test_spec_and_contract.py:29-33` — **тест «каждый `$ref` разрешается» не спускается во вложенные ссылки.**
  `is_valid({})` не заходит в свойства, которых нет в документе. На копии спеки с `Case → $ref: NoSuchSchema` тест
  зелёный. Это ловит кодоген в CI, но заявление теста неверно.
- [ ] `tests/support/probe.py:21` — **`IDEMPOTENCY_TTL_HOURS` нигде не используется.** `IdempotencyStore`
  не собирается из настроек, probe зашивает 24 ч, и роутеры B3/B5 скопируют это. Дать `app.state.idempotency`
  из `create_app`.
- [ ] `CLAUDE.md:94`, `Makefile` — **`make migrate` и `make purge` не работают из коробки.** Без экспорта переменных
  они падают: `.env` не читается, а хост в нём — `db`. Проверено.
- [ ] `pyproject.toml:58` — **mypy strict только на `src/alimentgo`.** `tests/`, `tools/`, `migrations/` типами
  не проверяются.
- [ ] `.workflow/tasks/AG-0058/03-dev-notes.md` — **неточная формулировка.** «Тест соответствия: модели совпадают
  со схемами» — со схемами модели сверяет только дифф кодогена в CI. Сам тест проверяет наличие 9 классов
  и один `model_fields_set`.

## Что проверено и ок
- **Прогоны:**
  - `make check` зелёный: ruff ок, mypy strict ок (29 файлов), pytest 108 passed / 37 skipped
    (векторы сроков — до B4);
  - тесты БД и логов — 5 прогонов подряд, стабильно;
  - `make gen` → `git status` чистый;
  - `alembic check` без расхождений; upgrade → downgrade → upgrade на чистой базе проходит.
- **426:**
  - без заголовка — запрос обслуживается;
  - ниже минимума, мусор, пустая строка — 426 до авторизации и роутинга;
  - `/healthz` исключён; сравнение числовое (`0.10 > 0.9`);
  - минимум — из `MIN_CONTRACT_VERSION`, а не из `VERSION`. Соответствует D90 п. 5, D96 п. 5, D92 п. 6.
- **Ошибки:**
  - 404, 405 (с `Allow`), 422 и 500 — в форме `{detail: {code, message, …}}`;
  - 422 отдаёт только пути, без `input`/`ctx`/`msg`;
  - CatchAll не пишет текст исключения ни в ответ, ни в свой лог;
  - у каждого ответа один `Date` в IMF-fixdate — кроме случая из п. 8.
- **JWT:**
  - только HS256: проверяется и `alg` в заголовке, и `algorithms=[…]`;
  - `kid` обязателен и должен быть в связке; `exp` и `sub` обязательны, `sub` — UUID;
  - связка из 1–2 ключей, каждый не короче 32 байт;
  - 401 приходит с `WWW-Authenticate: Bearer`;
  - `alg: none`, чужая подпись, неизвестный `kid`, выведенный ключ — 401.
- **Идемпотентность** (READ COMMITTED):
  - гонка за новый ключ: второй INSERT ждёт первую транзакцию и получает `Replay`;
  - гонка за просроченный ключ: DELETE блокируется, строка перепроверяется;
  - откат первой транзакции корректен;
  - `Mismatch`, область «аккаунт + операция», не-UUID → 422.
- **Логи:**
  - лог запроса — фиксированный набор полей, путь без query;
  - `request_id` связывает `request` и `unhandled_exception`;
  - `httpx`/`httpcore` — на WARNING; SQLAlchemy по умолчанию на WARNING, SQL не пишется;
  - `email_ref` — HMAC.
- **Секреты и образ:**
  - в диффе нет ключей и паролей, кроме тестового `alimentgo` для локальной БД; `.env*` в `.gitignore`;
  - образ: пользователь uid 10001; нет `.env*`, `tests/`, `tools/`, `.workflow`, `spec/.git` и секретов в env.
- **CI:**
  - `persist-credentials: false`, `permissions: contents: read`;
  - SHA `checkout v7.0.1` и `setup-uv v10.4.2` сверены с тегами через `git ls-remote`; ключ хоста github.com верный;
  - `insteadOf` через `git -c` наследуется сабмодулем; ssh-agent гасится в том же шаге;
  - дифф кодогена ловится через `git status --porcelain`, включая новые файлы;
  - `--allow-remote-refs` нужен для `../../contract/*`, сетевых ссылок нет.
- **Календарь:**
  - файлы проверяются схемой, имя файла совпадает с годом;
  - `working_days` сверяется с расчётом;
  - 15 векторов зелёные, неизвестный вид вектора роняет тест.
- **Спека и приложение:**
  - правки `docs/backend/*` согласованы с кодом, кроме п. 7;
  - номер D96 свободен (в `origin/staging` приложения — D1–D95); Q104 и Q105 ✅; followups §38 на месте;
  - ветки сделаны от свежих `staging`.
- **Не проверялось:**
  - CI на GitHub: ничего не запушено, секрета `SPEC_DEPLOY_KEY` нет;
  - `contract_test` приложения на `ad9b19f` — взято из dev-notes;
  - `make up` целиком: живой сервер поднимался через uvicorn локально;
  - `compose.dev.yaml` на ВМ;
  - лицензии и живость новых зависимостей;
  - цены в `docs/hosting-comparison.md` — сверена только согласованность с D96.

## Тестировщику
- CI на GitHub после пуша и добавления секрета `SPEC_DEPLOY_KEY`:
  - зелёный на PR;
  - на push в `staging` проходит проверка, что указатель `spec/` — предок `staging` спеки.
- `contract_test` приложения на финальном коммите `staging` спеки, после подъёма указателя.
- `make up` с чистого тома:
  - БД, миграции и сервер поднимаются;
  - `/healthz` отвечает;
  - 426 и 404 в форме `Error`;
  - в логах контейнеров нет значений из тел запросов.
- После исправления блокера 1 — живой сценарий: исключение после начала ответа и ошибка во внешнем middleware.
  В логе только тип и место, без текста.
- Стенд `dev` (B0 п. 4, не эта задача):
  - срок хранения journald — 14 дней;
  - расписание `purge_expired`;
  - `--proxy-headers`. Uvicorn доверяет прокси только с `127.0.0.1`, а за портом Docker источником будет шлюз
    bridge-сети, и `X-Forwarded-For` игнорируется. Это важно для лимитов B2.

## Вне scope (на будущее)
- Имена веток `TurnRequest` через `title` в спеке — followups §38, PR в спеку.
- Доверие к прокси (`--proxy-headers`, `forwarded_allow_ips`) — в задаче стенда или в B2 вместе с лимитами.
- `/healthz` в логе запросов при каждом healthcheck — шум. Решить в задаче стенда: фильтр или отдельный уровень.
