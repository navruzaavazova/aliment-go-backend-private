# План реализации — AG-0061

Прогон автономный (`docs/run-brief.md`): спорные места решены здесь в рамках `01-analysis.md` и решений владельца,
нерешаемое — в «Вопросы владельцу». Тексты — только из `docs/texts.md` (версия 1) и макета `docs/reset-page.html`,
дословно. Своих строк пользователю разработчик не пишет: нет строки — вопрос в заметках, не импровизация.

## Подход

Компонент `auth` (бриф §3, «auth и account»): одна схема БД аккаунта и входа, сервисный слой поверх
`AsyncSession`, роутер API под `/api/v1` и HTML-страница сброса вне `/api/v1`. Общая инфраструктура, которая
понадобится B3+ (лимиты, почта, часы, IP клиента), — в `core/`. Модели запросов и ответов — только кодоген
(`contract/models`), своих Pydantic-моделей договора нет.

Ключевые решения (номера `Dn` — шаг 14):

1. **Почта — Postbox по SMTP через `aiosmtplib`** (D98, закрывает Q107). Сравнение:

   | | SMTP + `aiosmtplib` | HTTP API Postbox (SES v2) |
   |---|---|---|
   | Зависимости | одна, чистый Python, async, MIT | `httpx` в рантайм; подпись SigV4 (своя или boto3/aiobotocore — тяжёлые) либо IAM-токен из метаданных ВМ (`X-YaCloud-SubjectToken`) — свой провайдер токена |
   | Локально | тот же код против Mailpit в `compose.yaml` — код из письма виден в веб-интерфейсе, в логи не пишется | нужен второй отправитель или фейк — локальный вход без кода не пройти |
   | Секрет | API-ключ с областью `yc.postbox.send` — Lockbox (nfr §3 прямо допускает «ключи почты») | с IAM-токеном статического секрета нет |
   | Переносимость | любой SMTP-провайдер | только SES-совместимые |

   SMTP проще и одним путём кода покрывает локальное окружение, стенд и `prod`. IAM-вариант — запасной: провайдер
   IAM-токена появится в B10 (YandexGPT), тогда переход — одна реализация порта `MailSender`. Сервер
   `postbox.cloud.yandex.net:587`, STARTTLS, логин — идентификатор API-ключа (сверить формат пароля с документацией
   при записи D98). Квоты по умолчанию — 1 письмо/с и 200 писем/сутки (документация «Квоты и лимиты», поднимаются
   через поддержку), бесплатного пакета в документации не нашли — **в D98 с пометкой «сверить с консолью»**.
2. **Refresh — непрозрачный токен**: `secrets.token_urlsafe(32)`, в БД — SHA-256 (токен 256 бит — медленный хэш
   не нужен; без ключа — ротация секрета не разлогинивает всех). Одна строка на токен, `chain_id` — цепочка входа.
   Ротация — `SELECT … FOR UPDATE` по хэшу в одной транзакции. Повтор погашенного — отзыв цепочки, коммит, потом
   `401` (D90 п. 2). Grace-окна для гонки двух refresh нет — по D90; риск — в «Рисках».
3. **Ссылка сброса — одноразовая на одну успешную смену пароля** (указание оркестратора, texts.md «Открыто» Г1–Г2):
   `GET` страницы только проверяет токен и показывает форму, гасит ссылку успешный `POST`; ошибка сервера и пароль
   не по правилам её не гасят. Новая ссылка заменяет прежнюю (одна активная на аккаунт). Это уточнение поведения при
   той же форме → строка в `domain/auth.md` и пункт D99.
4. **Окна, лимиты и блокировки — одна таблица `rate_limits`** (`scope`, `subject` = HMAC почты / id аккаунта / IP)
   со строчной блокировкой `INSERT … ON CONFLICT DO NOTHING` + `SELECT … FOR UPDATE`. Ключ — HMAC, а не почта:
   окно должно работать и для неизвестной почты (`resendEmailCode`, `requestPasswordReset` «отвечают одинаково»),
   а почта в служебной таблице — лишняя копия ПДн. Счётчик кода и блокировка ввода — на строке кода аккаунта
   (data-model §1).
5. **Состояние аккаунта в проверке токена**: после подписи JWT — запрос `status` аккаунта в **своей короткой
   сессии** (не в сессии запроса: иначе autobegin ломает `async with session.begin()` в роутерах). Удалён, нет,
   не подтверждён — `401 unauthorized`.
6. **IP клиента — свой слой поверх `uvicorn.middleware.proxy_headers.ProxyHeadersMiddleware`** с доверенными адресами
   из настройки `FORWARDED_ALLOW_IPS` (обязательна в `dev`/`prod`), в образе — `--no-proxy-headers`. Почему не флаг
   uvicorn, как в анализе: умолчание uvicorn — доверять `127.0.0.1`, а за Docker-публикацией порта прокси приходит
   с адреса шлюза моста; забытый флаг молча сводил бы всех пользователей в одну корзину лимита. Настройка
   с проверкой при старте и тест на `ASGITransport(client=…)` это ловят. Реализация XFF — та же, uvicorn.
7. **Числа политики — константы `auth/policy.py`**, а не окружение: они вписаны в тексты писем и `.arb`
   (texts.md §0), смена — PR вместе с текстами; тест сверяет. Исключение — срок уничтожения удалённого аккаунта
   `DELETED_ACCOUNT_RETENTION_DAYS` (до ⏳ Q66, решение владельца): умолчание 30 для `local`/`test`/`dev`, в `prod`
   обязателен явно. Время — через инъекцию часов (`core/clock.py`), в SQL `now()` в логике auth не используется.
8. **Пароль — argon2id (`argon2-cffi`)**, параметры OWASP: `m=19 MiB, t=2, p=1` (умолчание библиотеки 64 MiB × 4
   потоков на ВМ 2 ГБ опасно). Хэширование — в потоке через `anyio.to_thread.run_sync` с отдельным
   `CapacityLimiter(4)`. Неизвестная почта при входе сверяется с фиктивным хэшем — время ответа не выдаёт аккаунт.
   Отвергнуто: `hashlib.scrypt` без зависимости — свой формат строки хэша и параметры, argon2id — первый выбор OWASP.
9. **Шаблоны писем и страницы — константы Python** (`auth/texts.py`, `auth/web/page.py`), имена — ID из texts.md.
   Без Jinja2 (зависимость ради пяти состояний) и без файлов-ресурсов (не надо проверять, что `uv_build` кладёт их
   в образ). Подстановки — `html.escape`. Форма — `urllib.parse.parse_qs` тела, без `python-multipart`.
10. **Контракт 0.3 — `429 rate_limited` у `login` и `register`** (D100). Минимум версии на сервере остаётся `0.2`
    (D92 п. 6, D96 п. 5): поведение сервера от версии клиента не зависит, приложение на стенд выходит в B9.
    Обещанное B3 «0.3» становится «0.4» (run-brief).

## Шаги

Каждый шаг — коммит `[AG-0061] …` с `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` в конце. Пуша нет,
PR не открывать, upstream не ставить. Перед каждым коммитом бэкенда — `make lint typecheck` и тесты шага.

### Спека и модели

1. **Спека, коммит «contract: v0.3»** — worktree `/Users/navruza/Documents/aliment-go/aliment-go-spec-private/.worktrees/AG-0061`
   (ветка `tech/AG-0061`; основную копию спеки не трогать). Коммит
   `[AG-0061] contract: v0.3 — 429 rate_limited у login и register`:
   - `contract/VERSION` → `0.3`;
   - `openapi.yaml`, `login`: ответ `429` — `rate_limited` + `retry_after_sec`, описание «10 неверных паролей
     за 15 мин на почту или лимит запросов с адреса» (форма и пример — как у `requestPasswordReset`);
   - `register`: `429` — `rate_limited` + `retry_after_sec`, «лимит запросов с адреса»;
   - `resendEmailCode`, `requestPasswordReset`: в описание `429 rate_limited` дописать «или лимит запросов с адреса»
     (форма та же);
   - новый компонент `RefreshTokenRequest` (`{refresh_token: string}`, описание «refresh-токен сессии — непрозрачная
     строка, клиент её не разбирает») и `$ref` на него у `refreshTokens` и `logout` вместо двух инлайн-схем — форма
     на проводе та же, зато кодоген даёт модель (`--openapi-scopes schemas`, инлайн-тела он не генерирует);
   - описание `refreshTokens`: «access — JWT ~30 мин, refresh — непрозрачный токен 60 дней» вместо «Оба токена — JWT»;
   - пример `ContractVersion` → `'0.3'`.
2. **Указатель `spec/` и модели** — `git -C spec fetch <worktree спеки> tech/AG-0061`, checkout коммита шага 1,
   `make gen`. Новые модели (`RefreshTokenRequest`) и изменившиеся описания — в коммит
   `[AG-0061] spec/ — contract 0.3; модели — make gen`. Проверить, что имена `Account`, `TokenPair`, `EmailSent`,
   `RegisterRequest`, `LoginRequest`, `VerifyEmailRequest`, `EmailRequest`, `DeleteAccountRequest`, `Password`
   не сдвинулись; вложенные нумерованные (`Counts`/`Counts1`) по имени не импортировать — `Account.model_validate({…})`.
3. **Тест соответствия по операции** — `contract/schemas.py`: `ContractSchemas.operation_response(operation_id,
   status) -> Draft202012Validator | None` (ищет операцию в `paths`, разворачивает `$ref` на `components/responses`;
   статуса нет в операции — `KeyError`; `204` — `None`). `426` и `500` — общие правила, через `UpgradeRequired`
   и `Error`. В `tests/support/contract.py` — `assert_conforms_operation(response, operation_id)`: статус объявлен
   в операции **и** тело проходит схему. Это ловит `429` у `login` на спеке 0.2. Тест хелпера — в
   `tests/test_spec_and_contract.py`.

### Каркас: настройки, часы, IP, БД

4. **Настройки** — `core/config.py`, `.env.example`, `tools/make_env.py`, `tests/conftest.py::make_settings`,
   `tests/test_config.py`:
   - `JWT_SIGNING_KID` — теперь обязателен (B2 выдаёт токены); тест `JWT_SIGNING_KID=None` переписать на ошибку;
   - `AUTH_HMAC_KEY` (SecretStr, обязателен везде; `make env` генерирует) — HMAC кода из письма и ключей `rate_limits`;
     не путать с `LOG_HASH_KEY` (логи) — разные назначения и ротации;
   - `PUBLIC_BASE_URL` (`https://…`, без завершающего `/`; обязателен в `dev`/`prod`, локально `http://localhost:8000`)
     — база ссылки сброса;
   - `MAIL_FROM` — адрес отправителя (`{sender}` texts.md; домен ⏳ Q123), обязателен везде, кроме `test`;
   - `SMTP_HOST`, `SMTP_PORT` (587), `SMTP_USERNAME`, `SMTP_PASSWORD` (SecretStr), `SMTP_SECURITY`
     (`starttls` | `tls` | `none`; `none` — только `local`/`test`), `SMTP_TIMEOUT_SEC` (умолч. 5, 1–30). В `test`
     необязательны — тесты подставляют фейк;
   - `FORWARDED_ALLOW_IPS` — список адресов/сетей прокси; пусто — XFF не доверяем; в `dev`/`prod` непустой;
   - `DELETED_ACCOUNT_RETENTION_DAYS` — умолч. 30 (⏳ Q66), в `prod` — только явно, 1–365;
   - `.env.example` — все новые переменные с комментарием, локальные SMTP — Mailpit (`localhost:1025`, `none`).
     Существующий `.env` у разработчика — пересоздать (`make env`) — в заметки.
5. **`core/clock.py`** — `Clock = Callable[[], datetime]`, `utcnow`, зависимость `CurrentTime` из `app.state.clock`;
   `create_app(settings, *, extra_routers=(), mail_sender=None, clock=None)`. В тестах — `FakeClock` с `advance()`
   (`tests/support/clock.py`). Вся логика auth берёт время отсюда и передаёт его в SQL параметром.
6. **IP клиента** — `core/http/client_ip.py`: `ProxyHeadersMiddleware(trusted_hosts=settings.forwarded_allow_ips)`
   самым внешним слоем в `main.py` (без настройки — не подключать); `client_ip_key(request) -> str` — IPv4 целиком,
   IPv6 — префикс `/64`, нет `request.client` — `"unknown"`. `Dockerfile` CMD: `--proxy-headers` → `--no-proxy-headers`;
   `compose.dev.yaml` — комментарий: `FORWARDED_ALLOW_IPS` — адрес обратного прокси стенда (задача стенда B0 п. 4).
   IP в логи не пишется.
7. **Схема БД** — `auth/models.py` (SQLAlchemy, `Base`), миграция `migrations/versions/0002_accounts.py`,
   импорт моделей в `migrations/env.py`:
   - `accounts`: `id` uuid PK; `email` text (нормализованная); `password_hash` text; `status`
     (`unverified` | `verified` | `deleted`, CHECK); `created_at`, `verified_at`, `deleted_at` timestamptz;
     частичный уникальный индекс `email WHERE status <> 'deleted'`; индекс `(status, created_at)` для очистки;
   - `email_codes`: PK `account_id` → `accounts` ON DELETE CASCADE (один действующий код на аккаунт — «новый гасит
     прежние»); `code_hash` bytea; `expires_at`; `failed_attempts` smallint; `locked_until` timestamptz null;
   - `password_resets`: PK `account_id` → CASCADE; `token_hash` bytea UNIQUE; `expires_at`;
   - `sessions`: `id` uuid PK; `account_id` → CASCADE; `chain_id` uuid; `token_hash` bytea UNIQUE; `created_at`,
     `expires_at`, `used_at`, `revoked_at`; индексы `chain_id`, `account_id`, `expires_at`;
   - `rate_limits`: PK `(scope, subject)`; `subject` bytea; `window_started_at`; `hits` int; `expires_at` + индекс;
   - `idempotency_keys.account_id` → `accounts.id` ON DELETE CASCADE (хвост AG-0058): перед FK удалить строки без
     аккаунта (данные только синтетические); `downgrade` — обратно. Докстринг `core/idempotency.py` — убрать
     «Удаление ключей вместе с аккаунтом — B2».
8. **Тесты под новую проверку токена** — `tests/support/accounts.py`: `create_account(engine/session, *, email,
   password=None, status="verified") -> UUID` и `bearer_for(account_id, key_ring)`; в `conftest.py` —
   `clean_database` делает `TRUNCATE accounts, email_codes, password_resets, sessions, rate_limits, idempotency_keys
   CASCADE`; фикстура `account` (подтверждённый аккаунт + заголовки). Переделать `tests/test_auth.py`,
   `tests/test_reference_api.py`, `tests/test_idempotency.py`: токен на случайный UUID без строки в БД после шага 11
   даёт `401`, а ключ идемпотентности — нарушение FK. Коммит шагов 4–8:
   `[AG-0061] каркас B2: настройки, часы, IP за прокси, таблицы аккаунта, FK idempotency_keys`.

### Примитивы

9. **`auth/policy.py`** — числа домена (одно место):
   `CODE_TTL = 10 мин`, `CODE_LENGTH = 6`, `CODE_RESEND_WINDOW = 60 с`, `CODE_MAX_FAILED = 5`, `CODE_LOCK = 15 мин`,
   `RESET_TTL = 1 ч`, `RESET_WINDOW = 60 с`, `ACCESS_TTL = 30 мин`, `REFRESH_TTL = 60 дн`,
   `LOGIN_FAILURES = Limit(10, 15 мин)` на почту, `DELETE_FAILURES = Limit(5, 15 мин)` на аккаунт,
   `UNVERIFIED_TTL = 7 дн` (от `created_at`, D90 п. 3 буквально). Лимиты с IP (план, D99; за CGNAT сотни абонентов
   на адрес, приложение нишевое — пороги заведомо выше живого трафика): `register` 20, `resendEmailCode` 20,
   `requestPasswordReset` 20, `login` 60 — за 15 мин, считаются все запросы операции.
10. **Примитивы безопасности** — `auth/passwords.py` (`PasswordHasher` argon2id, `hash`/`verify`/`needs_rehash`,
    `DUMMY_HASH`, вызовы через лимитер потоков), `auth/secrets.py` (`new_code()` — `secrets.randbelow(10**6)` с
    ведущими нулями; `code_hash(account_id, code, key)` — HMAC-SHA256; `new_opaque_token()` + `token_hash()` —
    SHA-256; сравнение — `hmac.compare_digest`), `auth/email.py` (`normalize_email` = `strip().lower()`).
    Пакет: `uv add argon2-cffi==<актуальная>` и `uv add aiosmtplib==<актуальная>` — точный пин, лицензии MIT,
    оба живые; версии — в заметки.
11. **`core/rate_limit.py`** — `RateLimit(scope, limit, window)`, `subject_key(value, key) -> bytes` (HMAC), класс
    `RateLimiter` поверх таблицы:
    - `lock(session, rule, subject, now) -> Bucket` — `INSERT … ON CONFLICT DO NOTHING` + `SELECT … FOR UPDATE`;
      просроченное окно — обнуляется;
    - `Bucket.exhausted`, `Bucket.retry_after_sec(now)` (≥ 1, округление вверх), `Bucket.hit(now)` — `hits += 1`,
      первый удар открывает окно `window_started_at = now`;
    - `hit_or_raise(session, rule, subject, now)` — для IP-лимитов и окон повтора: исчерпано — `RateLimited`.
    Окно фиксированное от первого удара (до 2× на стыке окон — осознанно, в D99). Тесты — гонка двух `hit` в разных
    сессиях не даёт лишнего удара; окно истекает по `FakeClock`.
12. **Ошибки** — `auth/errors.py`: подклассы `ApiError` с кодами домена §5 (`InvalidCredentials`,
    `CodeInvalid(attempts_left)`, `CodeExpired`, `CodeLocked(retry_after_sec)`, `RateLimited(retry_after_sec)`,
    `InvalidPassword`, `RefreshInvalid` (401 без `WWW-Authenticate`), `EmailNotVerified(resend_after_sec)`,
    `EmailTaken`, `MailUnavailable` (503)). `message` — служебный английский, как в примерах `openapi.yaml`.
    Заголовка `Retry-After` нет — его нет в договоре. Коммит шагов 9–12: `[AG-0061] примитивы B2: политика, пароли,
    токены, лимиты в БД, коды ошибок`.

### Почта

13. **Порт и SMTP** — `core/mail/`: `OutgoingMail(to, subject, text, html)`; `MailSender` (Protocol, `async send`);
    `MailUnavailableError` — письмо **точно не принято**: ответ SMTP 4xx/5xx (в том числе 454 throttling Postbox,
    534 auth), отказ соединения, TLS, таймаут **до** отправки `DATA`. Таймаут ожидания ответа на `DATA` — исход
    неизвестен: считаем отправленным, `warning` в лог (домен §9: `503` — только явный отказ). `SmtpMailSender`
    (`aiosmtplib`, соединение на письмо, `timeout=SMTP_TIMEOUT_SEC`). Сообщение — `email.message.EmailMessage`,
    `multipart/alternative` (plain + HTML), `From: AlimentGo <MAIL_FROM>` (`formataddr`), `Message-ID` с доменом
    отправителя. В лог — шаблон, длительность, исход, класс исключения и SMTP-код; адреса, темы и тела — нет;
    `str(exc)` aiosmtplib несёт адрес — не логировать. `tests/support/mail.py` — `FakeMailSender` (`outbox`,
    `fail_with`, `hang_after_data`).
14. **Письма** — `auth/texts.py`: строки §1–§2 texts.md дословно, имена констант = ID (`MAIL_CODE_SUBJECT` для
    `mail.code.subject`, комментарий с ID); три HTML-фрагмента и обёртка — как в texts.md; подстановки
    `{code}`, `{reset_url}`, `{retention_days}`, `{subject}`, `{preheader}` с `html.escape` в HTML.
    `ru_days(n)` — склонение по таблице §0. Сборщики `code_mail(to, code)`, `reset_mail(to, url)`,
    `deleted_mail(to, retention_days)`. Ссылка: `{PUBLIC_BASE_URL}/password/reset?token=<токен>`.
    Тест сверки чисел (texts.md Г6): «10 минут» ↔ `CODE_TTL`, «час» ↔ `RESET_TTL`, «8»/«128» ↔ `minLength`/`maxLength`
    `Password` из `openapi.yaml`; кода нет в теме и прехедере; plain и HTML совпадают по набору строк.
    `compose.yaml` — сервис `mailpit` (образ `axllent/mailpit` с точным тегом, порты `127.0.0.1:8025` и `:1025`),
    `api` — `SMTP_HOST=mailpit`. Коммит 13–14: `[AG-0061] почта: порт, SMTP (Postbox), письма из texts.md, Mailpit локально`.

### Операции

15. **Сервис входа** — `auth/service.py` (или `registration.py`, `sessions.py`, `account.py` — на усмотрение,
    без дублей). Транзакция — `async with session.begin()`; письмо уходит **внутри** транзакции после записи кода,
    `MailUnavailableError` → откат → `503` (аккаунт, пароль и код не тронуты). IP-лимит — отдельной короткой
    транзакцией до основной: попытка засчитана при любом исходе.
    - `register`: IP → хэш пароля (вне транзакции) → лок окна кода `email_code:<HMAC почты>` → живой аккаунт
      `FOR UPDATE`: `verified` — `409 email_taken`; `unverified` — перезаписать хэш; нет — создать (на гонку —
      `IntegrityError` → повтор ветки «есть»). Ввод кода заблокирован — кода не шлём, `202` с остатком блокировки;
      окно не истекло — `202` с остатком окна (пароль перезаписан); иначе — новый код, удар окна, письмо,
      `202 {resend_after_sec: 60}`.
    - `verifyEmail`: живой `unverified` аккаунт `FOR UPDATE` с кодом. Нет аккаунта или подтверждён — `400 code_expired`;
      `locked_until > now` — `429 code_locked`; кода нет или истёк — `code_expired`; неверный — `failed_attempts += 1`,
      пятый — `locked_until = now + 15 мин`, `failed_attempts = 0` и `429 code_locked (900)`, иначе
      `400 code_invalid (attempts_left)`; ошибки с изменением счётчика — **коммит до** ответа. Верный — `verified`,
      строка кода удалена, сессия — `200 TokenPair`. Счётчик новым кодом не сбрасывается («5 подряд»; иначе повтор
      кода раз в 60 с давал бы бесконечные попытки) — D99.
    - `resendEmailCode`: IP → лок окна кода; аккаунт заблокирован — `429 code_locked`; окно — `429 rate_limited`;
      нет `unverified` аккаунта — удар окна, `202` без письма (не раскрываем); есть — новый код, удар, письмо, `202`.
    - `login`: IP → лок `login_failures:<HMAC почты>`; исчерпано — `429 rate_limited`; аккаунт (не удалённый) или
      `DUMMY_HASH`; неверно — удар, коммит, `400 invalid_credentials`; верно и `unverified` — как `register` п. «код
      с учётом окна», `403 email_not_verified (resend_after_sec)` или `503`; верно — сессия, `200`. Успех счётчик
      не сбрасывает (лимит — «10 неверных за 15 мин»). `needs_rehash` — перехэшировать.
    - `requestPasswordReset`: IP → лок окна `password_reset:<HMAC почты>`; окно — `429`; удар; подтверждённого
      аккаунта нет (в том числе `unverified` — ему проще зарегистрироваться заново) — `202` без письма; есть —
      новый токен (upsert, прежняя ссылка гаснет), письмо, `202 {resend_after_sec: 60}`.
    - `refreshTokens` / `logout` — по «Подходу» п. 2: неизвестный, истёк, отозван, аккаунт не `verified` — `401
      refresh_invalid`; `used_at` уже стоит — отзыв цепочки (`UPDATE … WHERE chain_id`), коммит, `401`.
      `logout` — `revoked_at` у токена, на всё остальное тоже `204` без тела.
    - Выдача пары: `sign_access_token(…, kid=settings.jwt_signing_kid, ttl=ACCESS_TTL)` (B0) + новая строка `sessions`.
16. **Роутер API** — `auth/router.py`, `include_router(…, prefix=API_PREFIX)` в `main.py`. Тела — модели кодогена
    (`RegisterRequest`, `VerifyEmailRequest`, `EmailRequest`, `LoginRequest`, `RefreshTokenRequest`,
    `DeleteAccountRequest`), ответы — `EmailSent`, `TokenPair`, `Account`, `204` без тела. Почта нормализуется
    в сервисе, а не в модели. Сквозные правила — уже middleware B0.
17. **Аккаунт и проверка токена**:
    - `auth/deps.py::current_account_id` — после `verify_access_token` статус аккаунта своей сессией (`Database`
      из `app.state`), не `verified` — `Unauthorized`;
    - `getAccount` — почта, `created_at`, `counts` = нули из `account_counts(session, account_id)` с докстрингом
      «дополняют B3, B4, B7» (roadmap §2);
    - `deleteAccount`: лок `delete_failures:<HMAC id>` → исчерпано — `429`; пароль не совпал — удар, коммит,
      `400 invalid_password`; совпал — в одной транзакции `status = deleted`, `deleted_at = now`, удалить
      `sessions`, `email_codes`, `password_resets`, `idempotency_keys` аккаунта; функция `delete_account()` —
      единственное место, куда B3 и B5 допишут скрытие дел и отмену ходов. После коммита — письмо об удалении
      через `BackgroundTasks` (в договоре `503` у операции нет): сбой — `warning` в лог, ответ `204` уже ушёл.
    Коммит 15–17: `[AG-0061] B2: девять операций auth и account`.
18. **Страница сброса** — `auth/web/` (`router.py`, `page.py`), роутер без префикса:
    - `GET /password/reset?token=…` — токен проверяется (формат `token_urlsafe(32)`, иначе сразу «устарела»),
      действует — форма с `{email}`; иначе — `410` «Ссылка больше не действует». Ничего не меняет;
    - `POST /password/reset` — тело `application/x-www-form-urlencoded` (`parse_qs`, лимит 4 КБ), поля `token`
      (скрытое поле формы — токен не уходит в URL `POST`) и `password`; пароль — `Password.model_validate` (модель
      кодогена, правила одни с `register`), ошибка → форма `422` с одной ошибкой по приоритету texts.md
      (длиннее 128 → короче 8 → нет цифры), поле пустое; верный — в транзакции `FOR UPDATE` по хэшу токена:
      новый хэш пароля, строка ссылки удалена, сессии не трогаем (AG-0032) → «Пароль изменён»;
    - исключение при `GET` — `500` «Страница не открылась», при `POST` — форма с `page.form.error_server`; ссылка
      цела (откат);
    - разметка, CSS и скрипт — из `docs/reset-page.html` (рабочие состояния без демо-обвязки `mock-*`), строки —
      из texts.md §3; скрипт и стили — инлайн с `nonce`, заголовки: `Content-Security-Policy: default-src 'none';
      style-src 'nonce-…'; script-src 'nonce-…'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'`,
      `Cache-Control: no-store`, `Referrer-Policy: no-referrer`, `X-Content-Type-Options: nosniff`, meta
      `referrer`/`robots` как в макете. Без JS страница работает (texts.md §3);
    - лог запроса пишет путь без query — токен в логи не попадает (тест); `/password/reset` без
      `X-Contract-Version` — проверки нет (браузер заголовок не шлёт).
    Коммит: `[AG-0061] веб-страница нового пароля`.
19. **Очистка** — `jobs/purge_expired.py` → общая джоба (имя модуля то же, `make purge` — описание): по очереди,
    каждая в своей транзакции, в лог — только числа:
    ключи идемпотентности (как было); `email_codes` с истёкшим кодом и без действующей блокировки;
    `password_resets` и `sessions` с `expires_at <= now`; `rate_limits` с `expires_at <= now`; `unverified`
    аккаунты старше 7 дней — физически (CASCADE); `deleted` с `deleted_at <= now − DELETED_ACCOUNT_RETENTION_DAYS` —
    физически (CASCADE). Расписание — задача стенда (как в AG-0058). Коммит: `[AG-0061] очистка: сроки кодов,
    ссылок, сессий, лимитов; уничтожение аккаунтов`.

### Тесты

20. **Поведение** — `tests/test_auth_api.py`, `tests/test_account_api.py`, `tests/test_password_reset_page.py`,
    `tests/test_rate_limit.py`, `tests/test_mail.py`, `tests/test_purge.py`. Каждый ответ API —
    `assert_conforms_operation`. Почты — синтетика `@example.com` (`.test` валидатор почты отвергает — проверить).
    Обязательный минимум:
    - сквозной путь: `register` → письмо в `FakeMailSender` → `verifyEmail` → `200` → `/me` → `refresh` → `logout`
      → refresh тем же токеном `401`;
    - `register`: повтор в окне — письма нет, остаток окна; после окна — новый код, прежний не принимается;
      неподтверждённая — пароль перезаписан (вход старым — `400`); подтверждённая — `409`; `422` пароля (7 символов,
      без цифры, 129) — `fields: [password]` без значения; `503` — аккаунта нет / пароль прежний / кода нет;
    - `verifyEmail`: `code_expired` для нет аккаунта / подтверждён / истёк (`FakeClock`) / нет кода — одно тело;
      `attempts_left` 4…1; пятый — `429 code_locked 900`; в блокировке верный код — `429`; после — проходит;
      новый код счётчик не сбрасывает;
    - `resendEmailCode`: неизвестная и известная почта — одинаковые `202` и одинаковое окно `429`; `code_locked`;
      `503`; две параллельные отправки — одно письмо;
    - `login`: `400` неизвестная и неверный пароль — одно тело; `403` с `resend_after_sec`; 10 неверных → 11-й
      `429` даже с верным паролем; окно истекло — вход; `503` у `403`-ветки;
    - IP-лимиты всех четырёх операций; XFF от недоверенного адреса не меняет корзину, от доверенного — меняет;
    - `requestPasswordReset`: `202` для любой почты, окно `429`, письмо со ссылкой на `PUBLIC_BASE_URL`; вторая
      ссылка гасит первую;
    - страница: форма с почтой; `GET` дважды — форма оба раза (сканер не гасит); пароль не по правилам — `422`,
      ссылка цела, пароля нет в HTML; успех → вход новым паролем `200`, старым `400`, старый refresh жив;
      повтор `POST`/`GET` — «устарела»; через час — «устарела»; сбой БД при `POST` — ссылка цела; заголовки
      безопасности; мусорный токен в HTML экранирован;
    - `refreshTokens`: ротация; повтор погашенного — `401` и отзыв всей цепочки (новый токен тоже `401`), другая
      цепочка того же аккаунта жива; две параллельные ротации — ровно одна `200`;
    - `deleteAccount`: `400` ×5 → `429`; `204` → access с другого устройства `401`, refresh `401`, письмо
      с `{retention_days}` из настройки; регистрация на ту же почту — новый аккаунт с новым `created_at`;
      ключи идемпотентности удалены; сбой почты не меняет `204`;
    - `getAccount`: форма `Account`, `counts` — нули, `401` без токена и после удаления;
    - очистка: каждое правило шага 19 по `FakeClock`, CASCADE уносит всё связанное;
    - `426` на `login` с `0.1` и без проверки без заголовка.
21. **Логи без ПДн** — `tests/test_auth_logging.py`: весь сквозной путь, неверные пароли, `503`, удаление, страница
    — с уникальными маркерами (почта, пароль, новый пароль); собрать stdout (как `test_logging.py`) и проверить, что
    нет почты, паролей, кода из письма, access и refresh, токена ссылки, IP, а `email_ref` если и есть — только HMAC.
    Тот же прогон: в событиях нет ключа `facts`, а маркеры `facts_factory` и ответа q7_1 не встречаются (DoD,
    запрет 8). Коммит 20–21: `[AG-0061] тесты B2: поведение, лимиты, страница, логи без ПДн`.
22. **Сверка с моком** — `mockoon/alimentgo_mock.json` в worktree приложения (только чтение): для каждой из девяти
    операций тело ответа сервера совпадает по форме (ключи, типы, коды ошибок) с демо-ответами мока; расхождения —
    в заметки и в followups (правка мока — задача приложения). Локально: `make up` → Mailpit → полный путь
    `curl`'ом, страница в браузере, `make purge`. `make check` зелёный, `make gen` без диффа.

### Договор, решения, указатели

23. **Спека, коммит «B2 confirmed»** (worktree спеки) `[AG-0061] B2: девять операций auth и account — confirmed`:
    - `openapi.yaml`: `x-status: confirmed # AG-0061` у девяти операций и схемы `Account`;
    - `confirmation.md` §1 (счётчики: `confirmed` — 11, `proposed` — 21; пометок вне операций — 10, схем 9), §3
      строки 1–9 (`confirmed`, AG-0061, вопросы — D98–D100, ⏳ Q26 у `deleteAccount`), §4;
    - `domain/auth.md`: «refresh-JWT» → «refresh-токен (непрозрачный)»; §3 `register` и `login` — `429`, лимит
      входа действует (0.3); IP-лимиты; ссылка — одна успешная смена, `GET` не гасит, новая гасит прежнюю; счётчик
      кода не сбрасывается новым кодом; неподтверждённый — 7 дней от `created_at`; удаление — срок из настройки до
      ⏳ Q66; §5 таблица `429 rate_limited` + `login`, `register`; §6 — Postbox (D98); §8 — Q107 ✅ D98; §9 — окна
      в `rate_limits` по HMAC;
    - `data-model.md` §1, §4 — сущность «Лимит» (scope, HMAC-ключ, окно), сессии (хэш, цепочка, `used_at`,
      `revoked_at`), уничтожение по сроку настройки;
    - `nfr.md`: вступление и §1, §7 — почта ✅ D98 (Postbox, `ru-central1`); §5 — лимиты входа и по IP;
      §3 — `AUTH_HMAC_KEY`, ключ SMTP;
    - `roadmap.md`: B2 ✅ AG-0061 (сводка, «Решить» — ✅ Q107 D98), B9 п. 3 — ✅ AG-0061 (`login` и `register`,
      контракт 0.3); `README.md` бэкенда — Q107 → D98.
24. **Спека, коммит «к B3 — 0.4»** `[AG-0061] контракт к B3 — 0.4 (0.3 занят стыковкой B2)`: «контракт 0.3» → «0.4»
    там, где речь о B3 и исключении q7_1: `roadmap.md` B9 п. 4, `nfr.md` §1–2, `domain/cases.md` (3 места),
    описания `contract/`, если найдутся (`grep -rn "0\.3"` по `docs/` и `contract/`, кроме календаря и векторов).
25. **Бэкенд, «0.4» у себя**: `CLAUDE.md` (запрет 2), `.workflow/roles/_project.md`, `.workflow/roles/reviewer.md`,
    докстринг `core/logging/pii.py` — «до контракта 0.4». В коммит шага 27.
26. **Приложение** — worktree `/Users/navruza/Documents/aliment-go/aliment-go-private/.worktrees/AG-0061`
    (`tech/AG-0061`; основную копию не трогать). Перед записью — `git fetch` и сверка номеров по `origin/staging`
    (сейчас последние D97 и Q122). Один коммит `[AG-0061] D98–D100, Q123–Q127; followups §36, §40; spec/ — contract 0.3`:
    - **D98** — почта Yandex Cloud Postbox по SMTP (сравнение из «Подхода» п. 1, квоты — «сверить с консолью»);
      закрывает Q107;
    - **D99** — поведение B2 при той же форме: непрозрачный refresh и отзыв цепочки; ссылка сброса — одна успешная
      смена, `GET` не гасит, новая гасит прежнюю; счётчик кода «подряд» через новые коды; окна и лимиты в
      `rate_limits` по HMAC, фиксированное окно; IP-лимиты (числа шага 9) и доверие XFF только `FORWARDED_ALLOW_IPS`;
      `deleteAccount` `confirmed` до ⏳ Q66: скрыть сразу, уничтожение по `DELETED_ACCOUNT_RETENTION_DAYS`, релиз
      по-прежнему блокирует D71; неподтверждённый — 7 дней от `created_at`; письмо об удалении — без `503`;
      `register` в текущей форме, согласие — после ⏳ Q26 (3);
    - **D100** — contract 0.3: `429 rate_limited` у `login` и `register`; обещанное B3 — 0.4. Уточняет D91 п. 3, 4, 7:
      под заголовками D91 и D44 (строка «контракт 0.3…») — пометка «> Уточнено D100: 0.3 → 0.4»; минимум на сервере
      0.2 (D92 п. 6);
    - `open-questions.md`: Q107 → ✅ D98; новые **Q123** домен и зона, кто добавит DNS-записи почты (клиент,
      вопрос 7); **Q124** утверждение «нашего текста» писем и страницы (`docs/texts.md` бэкенда — 39 строк и решения
      Б1–Б7; владелец, юридическое — клиенту); **Q125** срок 7 дней незавершённой регистрации и строка в политике
      (клиент, вопрос 3); **Q126** поручение обработки почтовому сервису (клиент, вопрос 4, к Q26 (4));
      **Q127** содержание письма об удалении и второе письмо (клиент, вопрос 6); у Q26 и Q66 — «уточнено 21.12,
      вопросы 1, 2, 5 — `.workflow/tasks/AG-0061/docs/questions-client.md` бэкенда»;
    - `followups.md` §36 — «контракт 0.3» → «0.4» (3 места); новый **§40 «B2: что ждёт приложение (AG-0061)»** —
      только предупреждения: `Remote` и мок — `429 rate_limited` у `login` и `register` (мок: магическое значение,
      как `limit`), `appContractVersion` → `0.3`, refresh — последовательно (две параллельные ротации разлогинят
      по D90 п. 2), хранение согласия — после Q26 (3), расхождения мока из шага 22;
    - подъём `spec/` на последний коммит ветки спеки: `git submodule update --init`, затем
      `git -C spec fetch <worktree спеки> tech/AG-0061` и checkout. `contract_test` (`fvm dart test` в
      `tool/contract_test`) — прогнать и записать результат: **`version_test` ожидаемо красный** — см. «Вопросы
      владельцу», п. 1. Код Flutter, `Remote`, мок — не трогать.
27. **Указатель `spec/` здесь** — на последний коммит ветки спеки (после шагов 23–24), `make gen` без диффа,
    `make check`; коммит `[AG-0061] spec/ — B2 confirmed, к B3 — 0.4; CLAUDE.md и роли — 0.4`. В заметках —
    указатель на ветке задачи спеки, job `spec-pointer` красный до мержа спеки.
28. **Заметки** — `03-dev-notes.md` по шаблону: версии новых пакетов, отклонения, результат `make check`, мок,
    `contract_test`, локальная проверка; отметка «03» в `task.md`.

## Затрагиваемые модули и файлы
- `src/alimentgo/core/`: `config.py`, `clock.py` (нов.), `rate_limit.py` (нов.), `http/client_ip.py` (нов.),
  `mail/{__init__,port,smtp}.py` (нов.), `idempotency.py` (докстринг), `logging/pii.py` (докстринг)
- `src/alimentgo/auth/`: `deps.py`, `tokens.py` (без смены логики JWT), новые `models.py`, `policy.py`,
  `passwords.py`, `secrets.py`, `email.py`, `errors.py`, `texts.py`, `service.py` (или по сценариям), `router.py`,
  `web/{__init__,router,page}.py`
- `src/alimentgo/contract/schemas.py` (`operation_response`), `contract/models/*` — только `make gen`
- `src/alimentgo/main.py`, `src/alimentgo/jobs/purge_expired.py`
- `migrations/env.py`, `migrations/versions/0002_accounts.py`
- `tests/conftest.py`, `tests/support/{contract,accounts,mail,clock}.py`, правка `test_auth.py`,
  `test_reference_api.py`, `test_idempotency.py`, `test_config.py`, `test_spec_and_contract.py`; новые тесты шагов 20–21
- `pyproject.toml`, `uv.lock` (`argon2-cffi`, `aiosmtplib`), `.env.example`, `tools/make_env.py`, `compose.yaml`
  (Mailpit), `compose.dev.yaml` (комментарий), `Dockerfile` (`--no-proxy-headers`), `Makefile` (описание `purge`)
- `CLAUDE.md`, `.workflow/roles/{_project,reviewer}.md` — «0.4»
- Спека (worktree): `contract/VERSION`, `docs/api/openapi.yaml`, `docs/backend/{confirmation,data-model,nfr,roadmap,README}.md`,
  `docs/backend/domain/{auth,cases}.md`
- Приложение (worktree): `docs/{decisions,open-questions,followups}.md`, указатель `spec`

Переиспользуется: `ApiError` и обработчики, `validation_error`/`field_path` (422 без значений), middleware `426`,
`Date`, лог запроса и перехват исключений (B0), `KeyRing`/`sign_access_token`/`verify_access_token`, `Database`
и `DbSession`, `IdempotencyStore` (удаление — по FK и в `delete_account`), `email_ref`, `strip_exception_text`,
`ContractSchemas`, `facts_factory` (маркеры для теста логов), модели кодогена.

## Вне scope
- `Remote`, мок, `appContractVersion` и любой код приложения — только предупреждения в followups §40.
- Хранение согласия при регистрации (⏳ Q26 (3)) — отдельная задача, `register` в текущей форме.
- Скрытие дел, отмена ходов, `counts` по делам — B3, B5, B4, B7 (точка расширения — `delete_account`,
  `account_counts`).
- Второе письмо об уничтожении, контакты оператора в письме (⏳ Q127, Q26 (2)).
- Стенд `dev`: домен, DKIM/SPF/DMARC, Lockbox, расписание `purge`, `FORWARDED_ALLOW_IPS`, логи прокси без query —
  задача стенда B0 п. 4.
- Общая защита от потока запросов — B12. Лимит на `verifyEmail` по IP — не в анализе (защищает блокировка кода).
- Отзыв сессий при сбросе пароля — нет по AG-0032. Отзыв access при `logout` — не требуется доменом.
- `UpgradeRequired`, `required: false` у `ContractVersion` — B9 п. 7. Нумерованные классы кодогена — followups §38.
- Тег `contract-v0.3` — на мерж-коммите `staging` спеки, после мержа (не в этом прогоне).

## Риски и запасные варианты
- **Сканеры ссылок** — сняты решением п. 3 «Подхода». Если владелец потребует буквального «открывается один раз»
  (гасить на `GET`) — меняется одна ветка `GET`, тексты верны в обоих вариантах (texts.md Г1).
- **Гонка двух refresh** (две вкладки запросов по `401`) по D90 п. 2 отзывает цепочку — человека разлогинит.
  Предупреждение приложению (followups §40); запасной вариант — короткое grace-окно повтора, решением владельца.
- **Доставляемость и квоты Postbox**: без своего домена и DKIM письма в спаме; 200 писем/сутки и 1/с по умолчанию —
  `454` даст `503` у клиента. Поднять квоты до `prod` (D98). Отправка внутри транзакции держит лок строки окна
  и соединение пула. *Ревью:* таймаут `aiosmtplib` — на команду, поэтому фактически до ~8 × `SMTP_TIMEOUT_SEC`
  (~40 с при 5 с); исправлено одним дедлайном на письмо — теперь ≤ `SMTP_TIMEOUT_SEC` (03-dev-notes, «Исправления»).
- **`AUTH_HMAC_KEY` в ротации** гасит действующие коды (10 мин) и сбрасывает окна лимитов — refresh и ссылки не
  задевает (SHA-256 без ключа). Записать в D99.
- **Существующие тесты** с токеном на случайный UUID станут `401`, ключи идемпотентности — нарушение FK: шаг 8
  до шага 17, иначе красный `make check` посреди работы.
- **argon2 и память ВМ**: лимитер 4 потока × 19 MiB. Под нагрузкой вход ждёт очереди — приемлемо.
- **`EmailStr`** принимает `Имя <a@b.ru>` и отвергает служебные домены (`.test`, `.local`) — поведение договора
  (`format: email`), не наше; в тестах — `@example.com`.
- **`\d` в `Password`** у Pydantic — Unicode-цифры, у приложения — 0–9: расхождение на экзотических цифрах,
  не исправляем (правило одно с `register`).
- **Фиксированное окно лимита** допускает до 2× попыток на стыке окон — осознанно (D99); запасной — скользящее окно
  по журналу попыток.
- **Спека и приложение** — PR спеки мержится только с PR приложения (`spec-repo.md` §6), а тот красный по
  `version_test` до решения владельца (вопрос 1).

## Вопросы владельцу
1. **Блокер мержа PR приложения:** подъём `spec/` на contract 0.3 краснит `tool/contract_test/test/version_test.dart` —
   он требует `appContractVersion = '0.3'` в `lib/config/contract_config.dart` (D88). Это строка кода приложения:
   по правилу «только бэкенд» и run-brief мы её не трогаем. Варианты: (а) разрешить эту одну строку в PR приложения
   AG-0061 как часть подъёма сабмодуля — **предлагаем**: это механическая копия `VERSION`, `Remote` и `ServerError`
   разбирают `429` по общему правилу D42; (б) подъём сабмодуля в приложении — задачей стыковки приложения
   (`Remote` и мок), PR спеки ждёт её. В прогоне делаем без (а): указатель поднят, тест красный, это в заметках.
2. **Ссылка сброса гасится успешной сменой, не открытием** (D99, по texts.md Г1 и указанию оркестратора) —
   подтвердить формулировку «открывается один раз = одна успешная смена пароля».
3. **Числа лимитов по IP** (20/20/20/60 за 15 мин) — план, подтвердить или поправить в D99.
4. **`DELETED_ACCOUNT_RETENTION_DAYS = 30` по умолчанию** вне `prod` — до ⏳ Q66; в `prod` без явного значения
   сервер не стартует.
5. **Тексты** — «наш текст» texts.md (39 строк, решения Б1–Б7) ждёт утверждения (Q124); код берёт версию 1 дословно,
   правка текстов — правка констант `auth/texts.py` и `auth/web/page.py`.

## Критерии готовности
- `make check` зелёный (ruff, mypy strict, pytest на PostgreSQL 17), `make gen` без диффа на текущем `spec/`.
- Девять операций проходят `assert_conforms_operation` на всех статусах, которые сервер отдаёт; `429` у `login`
  и `register` объявлен в спеке 0.3; формы совпадают с моком (шаг 22).
- Тесты шага 20 покрывают каждый пункт «Edge cases» анализа: окна, блокировки, нераскрытие, гонки, `503` без
  изменений, ротацию и отзыв цепочки, `401` после удаления, одноразовую ссылку и страницу во всех состояниях.
- Тест логов (шаг 21) зелёный: нет почты, паролей, кода, токенов, ссылки, IP, маркеров `facts` и q7_1.
- Удаление: аккаунт скрыт сразу, сессии, коды, ссылки и ключи идемпотентности удалены; физическое уничтожение —
  джобой по настройке; FK `idempotency_keys` с CASCADE.
- Сброс пароля до конца на локальном стенде: письмо в Mailpit → страница → вход новым паролем.
- Спека: VERSION 0.3, `x-status: confirmed # AG-0061` у девяти операций и `Account`, `confirmation.md` §3, доки,
  «0.4» для B3; приложение: D98–D100, Q123–Q127, followups §36 и §40, указатель `spec/`; указатель `spec/` здесь —
  на ветке задачи спеки (ждёт мержа). Секретов в репозиториях и логах нет.
