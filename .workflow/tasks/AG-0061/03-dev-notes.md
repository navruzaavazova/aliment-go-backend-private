# Заметки разработки — AG-0061

## Прогресс
Прогон автономный (`docs/run-brief.md`). Шаги — `02-plan.md`. Все шаги сделаны, `make check` зелёный.

- [x] 1. Спека: contract v0.3
- [x] 2. Указатель `spec/` и модели
- [x] 3. Тест соответствия по операции
- [x] 4–8. Каркас: настройки, часы, IP, БД, тесты под проверку токена
- [x] 9–12. Примитивы: политика, пароли, токены, лимиты, ошибки
- [x] 13–14. Почта: порт, SMTP, письма, Mailpit
- [x] 15–17. Девять операций
- [x] 18. Страница сброса
- [x] 19. Очистка
- [x] 20–21. Тесты поведения и логов
- [x] 22. Сверка с моком, локальный прогон
- [x] 23–24. Спека: B2 confirmed, «0.4» для B3
- [x] 25. «0.4» в бэкенде
- [x] 26. Приложение: D98–D100, Q123–Q127, followups, `spec/`
- [x] 27. Указатель `spec/` здесь
- [x] 28. Заметки, `task.md`

`make check` на старте: 164 passed, 37 skipped; в конце: 306 passed, 37 skipped.

## Что сделано
- **Спека** (worktree `aliment-go-spec-private/.worktrees/AG-0061`, ветка `tech/AG-0061`):
  - `923da29` contract: v0.3 — `429 rate_limited` у `login` и `register`, `RefreshTokenRequest`;
  - `aea6901` B2 confirmed: девять операций и `Account` — `x-status: confirmed`; `confirmation.md`, `domain/auth.md`,
    `data-model.md`, `nfr.md`, `roadmap.md`, README бэкенда;
  - `9296edc` контракт к B3 — 0.4 (`roadmap` B9 п. 4, `nfr` §1–2, `domain/cases.md` ×3; в `contract/` упоминаний
    0.3 нет).
- **Бэкенд** (`tech/AG-0061`): `1dc1415` spec/ 0.3 + `make gen`; `d22129b` тест соответствия по операции;
  `c8d2c9f` каркас; `6231cc6` примитивы; `e7571e1` почта; `65e2580` девять операций; `be938c9` страница
  сброса; `199512b` очистка; `e31df6c` тест логов; `92c56a8` `message` у `mail_unavailable` как в моке;
  `7549d8d` spec/ → `9296edc`, «0.4» в `CLAUDE.md`, ролях, `core/logging/pii.py`.
- **Приложение** (worktree `aliment-go-private/.worktrees/AG-0061`, `tech/AG-0061`): `e480ed0` — D98 (Postbox),
  D99 (поведение B2), D100 (0.3 / 0.4; пометки под D44 и D91); Q107 → ✅ D98; Q123–Q127; пометки у Q26 и Q66;
  followups §36 (0.3 → 0.4), §39 (поля трека — «новая версия»), новый §40; `spec/` → `9296edc`.

## Отклонения от плана
| Пункт плана | Что сделано вместо | Почему |
|---|---|---|
| 10: `auth/secrets.py`, `auth/email.py` | `auth/codes.py`, `auth/emails.py` | не затенять модули stdlib `secrets` и `email` |
| 11–12: `RateLimited` в `auth/errors` | в `core/rate_limit.py`, `auth/errors` реэкспортирует | `core` не зависит от `auth` |
| 15: гонка двух `register` — перехват `IntegrityError` | блокировка строки окна почты до поиска аккаунта | два запроса сериализуются, уникальный индекс — страховка |
| 13, 20: `FakeMailSender.hang_after_data` | исход «uncertain» проверяет мини-SMTP-сервер в `test_mail.py` | фейк порта не видит этапов SMTP |
| 20: access после `clock.advance` | проверки после сдвига часов — через БД | PyJWT сверяет `iat`/`exp` с реальным временем (B0 не меняли) |
| 18: скрипт страницы из макета как есть | `render(initial)` не стирает ошибку сервера при загрузке | иначе `422` от сервера не видна |
| 18: сбой `POST` | без известной почты — `error_page` | форме нечего подставить |
| 5: часы только у auth | `IdempotencyStore` тоже получает часы приложения | очистка и тесты на одном `FakeClock` |
| 22: — | `message` `mail_unavailable` → «Mail service unavailable» | как в моке; поле служебное |
| 26: followups — только §36 | ещё §39: «поля трека — 0.3» → «новая `contract_version`» | 0.3 занят B2 |

## Ключевые решения
- Окна, лимиты и блокировки — одна таблица `rate_limits` (scope, HMAC-ключ); захват `INSERT … ON CONFLICT DO NOTHING`
  + `SELECT … FOR UPDATE`; порядок блокировок: окно → аккаунт → код.
- Пятый неверный код отвечает сразу `429 code_locked` (блокировку включает эта попытка).
- Пароли — argon2id m=19 MiB, t=2, p=1, в потоке, `CapacityLimiter(4)`; неизвестная почта — сверка с `DUMMY_HASH`.
- Таймаут или обрыв SMTP после DATA — «uncertain», считается отправленным (без `503`).
- Версии новых пакетов: argon2-cffi 25.1.0 (MIT; тянет argon2-cffi-bindings 26.2.0, cffi 2.1.1, pycparser 3.12),
  aiosmtplib 5.1.3 (MIT); Mailpit `axllent/mailpit:v1.35.1` (только локально).

## Затронутые файлы
- `src/alimentgo/auth/` (models, deps, passwords, policy, codes, emails, errors, texts, service, router, web/),
  `src/alimentgo/core/` (config, clock, http/client_ip, idempotency, rate_limit, mail/), `jobs/purge_expired.py`,
  `main.py`, `contract/schemas.py`, `migrations/versions/0002_accounts.py`, `Dockerfile`, `compose*.yaml`,
  `.env.example`, `tools/make_env.py`, `pyproject.toml`, `uv.lock`, `Makefile`, `CLAUDE.md`, роли.
- Тесты: `test_auth_api`, `test_account_api`, `test_password_reset_page`, `test_rate_limit`, `test_auth_primitives`,
  `test_mail`, `test_purge`, `test_auth_logging`, `test_client_ip`, `test_config`; `tests/support/` (keys, accounts,
  clock, mail, contract).

## Проверка
- `make check`: ruff и mypy strict чисто, pytest — 306 passed, 37 skipped (B4). `make gen` — без диффа.
- `contract_test` приложения на `spec/` 9296edc: 41 passed, 1 failed — `version_test` (`appContractVersion` 0.2
  ≠ `contract/VERSION` 0.3). **Ожидаемо, блокер мержа PR приложения** (решение владельца: строку не трогаем).
- Локально (`make up`, Mailpit, синтетическая почта): register → письмо → verify (неверный → `code_invalid`, верный →
  пара) → `/me` → refresh → повтор refresh `401` → login неверный `400` → login с `0.1` `426` → reset → письмо →
  страница `GET 200` → `POST 200` → повторный `POST 410` → login новым паролем → logout `204` → delete неверный
  `400` → delete `204` + письмо → login удалённого `400` → register той же почты `202`. В логах API почты, паролей,
  токенов и ссылок нет. `make purge` отработал. `.env` пересоздан `make env` (в старом не было новых переменных).
- Сверка с моком: форма ответов девяти операций совпадает; в моке нет `429` у `login` и `register` (followups §40),
  `message` у `/me` `401` другой — служебное поле.
- На стенде `dev` не прогонялось: деплой в задачу не входил, секреты стенда (Lockbox) не проверялись.
- Харнесс — не относится.

## Ревьюверу смотреть особо
- `auth/service.py`: транзакции и порядок блокировок в `register`, `login`, `verify_email`, `refresh` (отзыв цепочки
  коммитится до `401`).
- `core/http/client_ip.py` и `FORWARDED_ALLOW_IPS`: XFF только от доверенных; в образе `--no-proxy-headers`.
- `core/mail/smtp.py`: классификация исходов отправки.
- `migrations/versions/0002_accounts.py`: `DELETE FROM idempotency_keys` перед FK (данные B0 без аккаунтов).

## Известные ограничения / TODO
- Стенд `dev`: до деплоя завести в хранилище секретов `AUTH_HMAC_KEY`, `SMTP_USERNAME`/`SMTP_PASSWORD` (API-ключ
  Postbox), задать `PUBLIC_BASE_URL`, `MAIL_FROM`, `FORWARDED_ALLOW_IPS`; квоты Postbox — сверить с консолью (D98).
- Спека: PR спеки мержится только вместе с PR приложения; job `spec-pointer` бэкенда красный, пока `9296edc`
  не в основной ветке спеки.
- Приложение: `appContractVersion`, `Remote` и мок (`429` у `login`/`register`) — задача приложения (§40).
- Не-ASCII адрес почты → `MailUnavailableError` (`503`): SMTPUTF8 не поддержан.
- Тексты писем и страницы — черновик до ⏳ Q124; срок уничтожения удалённых — настройка до ⏳ Q66, релиз удаления
  блокирует D71.
