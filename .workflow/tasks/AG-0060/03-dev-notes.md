# Заметки разработки — AG-0060

## Что сделано
- **Шаг 1 — ветки** `tech/AG-0060`: бэкенд и приложение — от `origin/staging`; спека — в сабмодуле `spec/`
  от `origin/staging` спеки (соседний клон на ветке AG-0057 не трогали). Upstream веток снят, чтобы случайный `push`
  не ушёл в `staging`.
- **Шаг 2** — `core/spec_paths.py`: `question_bank(version)`, `question_bank_dir`, `client_docs_dir`, `question_schema`.
- **Шаги 3–6** — компонент `reference`:
  - `registry.py`: `QUESTION_BANK_VERSION = "v5"`, `PUBLISHED_SHA256` (`question_bank/v5.json`), `GUIDES`
    (`admin_claim` → PDF в `docs/client/`);
  - `store.py`: `ReferenceStore.load` — файл есть, JSON, схема `QuestionBank` по `ContractSchemas`, `version`
    в файле = настроенной, модель `QuestionBank`, PDF есть и начинается с `%PDF-`; иначе `ReferenceDataError`;
  - `router.py`: `GET /question-bank` (`CurrentAccountId`) и `GET /guides/{guide_id}` (без авторизации,
    `404 guide_not_found`); ответ — байты из памяти;
  - `main.py`: справочники грузятся до сборки приложения, `app.state.references`, роутер под `/api/v1`.
- **Шаги 7–8** — `tests/test_reference_api.py` (18), `tests/test_reference_store.py` (11; после ревью — 13).
- **Шаг 10 — спека**, 2 коммита на `tech/AG-0060` спеки (`c4d492d`, `eb15920`):
  - `openapi.yaml` — `x-status: confirmed` у `getQuestionBank` и `getGuideFile`, строка шапки про статусы;
  - `confirmation.md` §1 и §3;
  - `domain/reference.md` §1, §2, §7, §8;
  - `roadmap.md` — сводка B1, «Задачи» B1, B0 п. 1 ✅ AG-0056;
  - `spec-repo.md` §4 — job `spec-pointer`, версия справочника — в коде сервера.
- **Шаг 11 — приложение** (`af50c05`): `D97`, `Q122`, followups §39, подъём `spec/` на `eb15920`.
- **Шаг 12** — указатель `spec/` здесь на `eb15920` — коммит ветки задачи спеки.

## Отклонения от плана
| Пункт плана | Что сделано вместо | Почему |
|---|---|---|
| Шаг 7: `..%2F…` → `404` | `404 not_found` маршрутизации, а не `guide_not_found` | id со `/` не совпадает с `{guide_id}`: роут не вызывается, файл вне таблицы недостижим. Тест проверяет `404` в форме `Error` |
| — | Тест `test_catalog_and_meta_are_not_served_yet` | Охраняет D97 п. 1: заглушку каталога не подключат молча. Снимается задачей каталога (followups §39) |
| — | В спеке `getMeta` и `getCatalog` в §3 получили ссылки на D97 и Q122 | Чтобы из таблицы было видно, почему они ещё `proposed` |

## Ключевые решения
- **Байты файла, а не `model_dump()`**: `Content-Type: application/json` без `charset`, как у `JSONResponse`.
  Модель `QuestionBank` строится при старте — проверка, что файл ложится в модели договора, и задел для B5
  (вопросы хода).
- **Хэш проверяется тестом, а не при старте**: правка опубликованной версии ловится на PR, а не падением стенда.
- **Ошибка загрузки без значений**: `ReferenceDataError` несёт путь файла и `json_path` + ключевое слово схемы.
  Тест проверяет, что значение из файла в сообщение не попало.
- **`ContractSchemas.load` теперь и в рантайме** (раньше — только в тестах): справочник проверяется той же схемой, что
  ответ в тесте соответствия. Один раз при старте.
- Имя PDF в git — NFC (`й` = `d0 b9`); строка в коде — тоже NFC, поэтому на Linux (CI, образ) путь совпадает.

## Затронутые файлы
- `src/alimentgo/core/spec_paths.py`, `src/alimentgo/main.py`
- `src/alimentgo/reference/{__init__,registry,store,router}.py` — новые
- `tests/test_reference_api.py`, `tests/test_reference_store.py` — новые
- `spec` (указатель); в спеке — `docs/api/openapi.yaml`, `docs/backend/{confirmation,roadmap,spec-repo}.md`,
  `docs/backend/domain/reference.md`
- `../aliment-go-private`: `docs/decisions.md`, `docs/open-questions.md`, `docs/followups.md`, `spec`

## Проверка
- `make check` → ruff и format чисто, mypy strict — 57 файлов без ошибок, pytest — **162 passed, 37 skipped**
  (пропуски — векторы `deadline` B4, как до задачи). Новых тестов — 29.
- `make gen` — без диффа на новой спеке: `x-status` в модели не попадает.
- `contract_test` приложения на поднятом `spec/` (`fvm dart test` в `tool/contract_test`) — **42 passed**.
- **Локально (`make up`, сервер в Docker, синтетика):**
  - `GET /question-bank` с токеном тестового ключа из `.env` — `200`, 55 874 Б, тело = `v5.json` байт в байт (`cmp`);
    без `X-Contract-Version` — `200`; без токена — `401`; `0.1` — `426`; `abc` — `426`;
  - `GET /guides/admin_claim` — `200`, `application/pdf`, `Content-Length: 1260905`, `Date`, тело = PDF клиента
    байт в байт; с мусорным Bearer — `200`; `/guides/nope` — `404 guide_not_found`;
  - `/catalog` — `404 not_found`;
  - лог запросов: метод, путь, статус, длительность, `contract_version`, `account_id` — тел нет.
- **Мок:** банк мока — тот же `spec/question_bank/v5.json`; PDF мока совпадает с файлом клиента (sha256);
  `401` и `404 guide_not_found` — та же форма `{detail: {code, message}}`, текст `message` свой.
- Стенд `dev` не поднят (B0 п. 4) — на стенде не проверялось. Харнесс не нужен: модель задача не трогает.

## Ревьюверу смотреть особо
- `reference/store.py` — полнота отказов при старте и отсутствие значений в сообщениях.
- `main.py` — порядок: справочники грузятся до `FastAPI(...)`, ошибка роняет `create_app`, а не запрос.
- Спека: формулировки D97 в `reference.md` и `roadmap.md`; `confirmation.md` §1 — счётчик операций.
- Указатель `spec/` стоит на коммите **ветки задачи** спеки: job `spec-pointer` красный, пока спека не влита.
  Это порядок `spec-repo.md` §6, не дефект.

## Известные ограничения / TODO
- **Пуш и PR не делались** — по `CLAUDE.md` только по команде владельца. Порядок: PR спеки и PR приложения
  (подъём сабмодуля) — мерж спеки — подъём `spec/` здесь и в приложении на `staging` спеки — PR бэкенда.
- ⚠️ В моке `500` у `/question-bank` — `{"detail": "Internal Server Error"}`, у `/guides` — код `internal`; сервер
  отдаёт `500 internal_error` в форме `Error` (B0). `500` в договоре операций нет — правка мока в стыковке B9.
- `401` удалённого аккаунта — B2. `getCatalog`, `getMeta` — followups §39.

## Исправления по ревью (итерация 1)
- **Критичное (указатель `spec/` на ветке задачи)** — не дефект кода, а условие мержа: спеку мержить merge-коммитом
  вместе с PR приложения, затем поднять `spec/` на `staging` спеки здесь и в приложении. Передано владельцу.
- **PDF без версии** — файл закреплён в `PUBLISHED_SHA256`, тест `test_served_guides_are_pinned` требует хэш
  у каждого файла `GUIDES`; D97 п. 3, `reference.md` §2, followups §39 — инвалидация кэша PDF к B9.
- `mocks.md` §6 — расхождение запасного `500` мока: 25 роутов `{"detail": "Internal Server Error"}`, у `/guides`
  код `internal`.
- `getCatalog` в `confirmation.md` §3 и сводке `roadmap.md` — ещё Q47 (3), Q49 (2); бриф `README.md` §6 — D97
  и вопросы каталога.
- `decisions.md` — заголовок D1–D97; D97 и Q122 — точнее про тексты мока (цифры сверены по моку: 40 позиций,
  `always` у всех, пустой `purpose` у 22); довод Q122 — запреты 5, 9 вместо D90 п. 7.
- `spec-repo.md` §4 и `Dockerfile` — `docs/client/` обязателен в образе.
- `roadmap.md` B9 п. 7 (`ContractVersion` `required: false`) — к задаче каталога; то же в followups §39.
- Коммиты: спека `403274e`, приложение `9293ba2`, бэкенд `589f84f`, `c98cadd`.
- Проверка: `make check` — **164 passed, 37 skipped**; `make gen` без диффа; `contract_test` приложения на `403274e` —
  42 passed.
