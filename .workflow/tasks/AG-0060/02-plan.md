# План реализации — AG-0060

## Подход
Компонент `reference` (бриф §3): справочники читаются из `spec/` один раз при сборке приложения, проверяются
по схеме договора и держатся в памяти (`domain/reference.md` §8). Роуты отдают **байты файла как есть**: так
соблюдается «сервер отдаёт как есть» (§1), а модель `QuestionBank` из кодогена подтверждает, что файл ложится
в модели договора.

Почему так:
- **Версия и таблица guide — константы в `reference/registry.py`, а не переменные окружения.** Смена версии — PR
  и деплой (D97), окружения не расходятся по содержимому. Хэш отдаваемой версии лежит рядом: правка опубликованного
  файла видна в одном диффе.
- **Байты, а не `model_dump()`.** Повторная сериализация меняет порядок ключей и форму `null`, и «одна версия — одно
  содержимое байт в байт» перестаёт быть правдой для ответа. Валидация при старте — та же схема, что у теста
  соответствия (`ContractSchemas`).
- **Отвергнуто: `FileResponse` для PDF.** Он читает файл на каждый запрос, и отсутствие файла видно только на запросе.
  Файл маленький (7 страниц), его читаем при старте.
- **Отвергнуто: чтение справочников на каждый запрос.** Ошибка в файле проявилась бы у клиента, а не при старте (D60).

## Шаги
1. **Ветки.** Бэкенд: `tech/AG-0060` от `origin/staging`. Спека — в сабмодуле `spec/` (соседний клон занят веткой
   AG-0057, его не трогаем): `tech/AG-0060` от `origin/staging` спеки. Приложение: `tech/AG-0060` от `origin/staging`.
2. **`core/spec_paths.py`** — пути справочников: `question_bank(version)` → `question_bank/<v>.json`, `client_docs_dir`
   → `docs/client`. Других точек доступа к спеке нет.
3. **`reference/registry.py`** — что отдаёт сервер:
   - `QUESTION_BANK_VERSION = "v5"`;
   - `PUBLISHED_SHA256: Mapping[str, str]` — `"question_bank/v5.json"` → sha256 файла;
   - `GUIDES: Mapping[str, str]` — `"admin_claim"` → имя файла в `docs/client/`.
4. **`reference/store.py`** — `ReferenceStore` (frozen dataclass): `question_bank_version`, `question_bank_json: bytes`,
   `question_bank: QuestionBank` (модель из кодогена), `guides: Mapping[str, bytes]`. Конструктор
   `ReferenceStore.load(spec, schemas)`:
   - нет файла → `ReferenceDataError` (не встроенный `ReferenceError`) с путём;
   - JSON не проходит `schemas.schema_validator("QuestionBank")` → `ReferenceDataError` с путём JSON-указателя ошибки,
     без значения;
   - `version` в файле ≠ настроенной → `ReferenceDataError`;
   - `QuestionBank.model_validate`;
   - каждый PDF из `GUIDES` есть и начинается с `%PDF-`.
   Хэш при старте не проверяется: это правило CI (шаг 8), иначе подъём сабмодуля ронял бы стенд, а не PR.
5. **`reference/router.py`** — `APIRouter(tags=["reference"])`, зависимость `References` из `request.app.state.references`:
   - `GET /question-bank` — `CurrentAccountId` (B0); `Response(content=store.question_bank_json,
     media_type="application/json")`;
   - `GET /guides/{guide_id}` — без авторизации; нет id → `ApiError(404, "guide_not_found", "Guide not found")`;
     есть → `Response(content=…, media_type="application/pdf")`, `Content-Length` ставит Starlette.
   Код `guide_not_found` — константа модуля `reference`, формат — `core/http/errors.py`.
6. **`main.py`** — в `create_app`: `ContractSchemas.load(spec)`, `ReferenceStore.load(...)` до сборки приложения
   (громкое падение при старте), `app.state.references`, `include_router(reference_router, prefix=API_PREFIX)`.
   Сквозные правила — уже middleware B0: `426`, `Date`, формат ошибки, лог запроса.
7. **Тесты операций** — `tests/test_reference_api.py`:
   - `question-bank`: `200` с токеном — тело байт в байт = файл, `application/json`, схема `QuestionBank`
     (`assert_conforms_schema`); `401` без токена, с протухшим, с чужой подписью — компонент `Unauthorized`;
     `426` при `0.1` и `abc` с валидным токеном — `UpgradeRequired`; без заголовка — `200`; есть `Date`;
   - `guides`: `200` — тело = файл, `application/pdf`, `Content-Length` = размер, без `X-Contract-Version`
     и с мусорным Bearer; `404 guide_not_found` на неизвестный id и `ADMIN_CLAIM` — схема `Error`; `..%2F…` — `404`,
     PDF не отдан; `426` при явной `0.1`.
8. **Тесты справочников** — `tests/test_reference_store.py`:
   - текущий `spec/` грузится, `version` банка = `QUESTION_BANK_VERSION`;
   - **неизменность:** у настроенной версии есть запись в `PUBLISHED_SHA256`; каждая запись совпадает с sha256 файла;
   - **guide ↔ `StepLink`:** id из `GUIDES` = значения `$defs/StepLink` в `contract/question.schema.json` с суффиксом
     `_guide` без суффикса — в обе стороны;
   - отказ при старте: нет файла версии, файл не проходит схему, чужая `version`, нет PDF, не PDF — на копии спеки
     во временной папке (`tmp_path`), реальная спека не меняется.
9. **`make check`, `make gen`** — зелёные, без диффа (модели не меняются: правка спеки — только `x-status` и доки).
10. **Спека** (сабмодуль, ветка `tech/AG-0060`), два коммита:
    - `openapi.yaml`: `x-status: confirmed` у `getQuestionBank` и `getGuideFile` с AG-0060; строка шапки «Сейчас все
      эндпоинты — `proposed`» — по факту;
    - `confirmation.md` §1, §3 (строки 31, 32: `confirmed`, «Подтверждено» — AG-0060); `domain/reference.md` — версия
      в коде сервера и хэш в CI (§1), таблица `guide_id` → файл (§2), §7 — что осталось для `getCatalog` и `getMeta`;
      `roadmap.md` B1 — разрез по D97, столбец «Решить» сводки;
    - отдельным коммитом: `roadmap.md` B0 п. 1 ✅ AG-0056; `spec-repo.md` §4 — job `spec-pointer` на PR и push.
11. **Приложение** (`tech/AG-0060`), один коммит: `D97` в `docs/decisions.md`; `Q122` в `docs/open-questions.md`;
    followups §39 «Каталог и `/meta`: что отложено в AG-0060»; подъём сабмодуля `spec/` на коммит спеки этой задачи.
    `contract_test` приложения — прогнать, если есть Dart; нет — так и записать.
12. **Указатель `spec/` здесь** — на коммит ветки задачи спеки. После мержа спеки — на её `staging` (`spec-repo.md` §6):
    до этого job `spec-pointer` красный — это ожидаемо.

## Затрагиваемые модули и файлы
- `src/alimentgo/core/spec_paths.py`, `src/alimentgo/main.py`
- `src/alimentgo/reference/{__init__,registry,store,router}.py` — новые
- `tests/test_reference_api.py`, `tests/test_reference_store.py` — новые
- `spec/` (сабмодуль): `docs/api/openapi.yaml`, `docs/backend/{confirmation,roadmap,spec-repo}.md`,
  `docs/backend/domain/reference.md`
- `../aliment-go-private`: `docs/decisions.md`, `docs/open-questions.md`, `docs/followups.md`, указатель `spec`

Переиспользуется: `CurrentAccountId` и `KeyRing` (B0), `ApiError` и обработчики, middleware `426` и `Date`,
`ContractSchemas`, `assert_conforms_*` из `tests/support/contract.py`, генерированная модель `QuestionBank`.

## Вне scope
- `getCatalog`, `getMeta`, `catalog/v1.json`, проверка `has_template` ⇔ `templates/`, `min_app_version` — задача
  каталога (D97, followups §39).
- `ETag` и `304` (`reference.md` §8 — не договор, клиент `If-None-Match` не шлёт).
- `HEAD` на `/guides`, `Content-Disposition` — не в договоре.
- `401` для удалённого аккаунта — B2.
- Миграций нет: таблиц нет.

## Риски и запасные варианты
- **Хэш в бэкенде расходится со спекой после подъёма сабмодуля** — это и есть сигнал. Законная правка — новая версия
  файла в спеке и новая запись здесь.
- **Кириллица и пробелы в имени PDF** в образе и на CI (`COPY spec ./spec`): путь читается через `pathlib`, тест
  проверяет загрузку. Сломается — переименовывать файл клиента нельзя, тогда запасной вариант — копия под ASCII-именем
  при сборке образа.
- **`ContractSchemas.load` при старте** парсит `openapi.yaml` (~2,5 тыс. строк) — десятки мс, один раз.

## Критерии готовности
- `make check` зелёный, `make gen` без диффа; тесты шагов 7–8 проверяют требования анализа.
- Ответы обеих операций проходят компоненты `openapi.yaml`; форма = мок (банк — тот же `v5.json`, PDF — те же байты,
  `401` и `404` — форма `Error`).
- В спеке `x-status: confirmed` у двух операций, `confirmation.md` §3 отмечен; `D97`, `Q122`, followups §39 записаны;
  сабмодуль поднят в приложении и здесь.
- Локально: `make up` → `curl` по обеим операциям на живом сервере (токен — тестовым ключом из `.env`).
