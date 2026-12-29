# Ручной прогон AG-0061 — журнал запросов

22.12.2026, локально: `make up` (api, migrate, mailpit; БД — уже запущенная `make db`), сервер `http://127.0.0.1:8000`,
Mailpit `http://127.0.0.1:8025`, `X-Contract-Version: 0.3`, если не сказано иное. Только синтетические адреса
`test+qaN@example.com`, `test+qa8@пример.рф`, `тест-qa@example.com`, `iptN-…@example.com`. Пароли, коды и токены
в журнал не пишутся (`<скрыт>`). Где окна или сроки ускорены правкой локальной БД (`rate_limits`, `expires_at`,
`created_at`, `deleted_at`), это указано в строке. Тексты писем сверялись скриптом с блоками `texts.md` (plain
и HTML с обёрткой, тема, `From`, `Reply-To`).

## S1 Основной путь (test+qa1@example.com)
- register → 202 {"resend_after_sec":60}
- письмо 1: plain и HTML с обёрткой совпали с texts.md побайтно; From `AlimentGo <no-reply@…>`, Reply-To нет, multipart/alternative, Госуслуг нет
- verifyEmail неверный код → 400 {"detail":{"code":"code_invalid","message":"Verification code is invalid","attempts_left":4}}
- verifyEmail верный → 200 {"access_token":"<скрыт>","refresh_token":"<скрыт>"}
- getAccount → 200 {"email":"test+qa1@example.com","created_at":"2026-12-22T09:11:21.208577Z","counts":{"cases_active":0,"cases_total":0,"documents":0,"submissions":0}}
- refreshTokens → 200 {"access_token":"<скрыт>","refresh_token":"<скрыт>"}
- повтор погашенного refresh → 401 {"detail":{"code":"refresh_invalid","message":"Refresh token is invalid or expired"}}
- новый refresh той же цепочки после повтора → 401 {"detail":{"code":"refresh_invalid","message":"Refresh token is invalid or expired"}}
- /me с access отозванной цепочки → 200 {"email":"test+qa1@example.com","created_at":"2026-12-22T09:11:21.208577Z","counts":{"cases_active":0,"cases_total":0,"documents":0,"submissions":0}}
- register подтверждённой почты → 409 {"detail":{"code":"email_taken","message":"Account with this email already exists"}}

## S2 Повторная регистрация, login, resend (test+qa2@example.com, test+qa1 — подтверждённый)
- register → 202 {"resend_after_sec":60}
- register повторно через 3 с, другой пароль → 202 {"resend_after_sec":57}; писем: 1
- login старым паролем (перезаписан) → 400 {"detail":{"code":"invalid_credentials","message":"Invalid email or password"}}
- login новым паролем, почта не подтверждена → 403 {"detail":{"code":"email_not_verified","message":"Email is not verified","resend_after_sec":57}}; писем: 1
- login неизвестная почта и неверный пароль — ответы идентичны: 400 {"detail":{"code":"invalid_credentials","message":"Invalid email or password"}}
- login почтой в другом регистре и с пробелами → 200
- resend подтверждённой: 202 {"resend_after_sec":60}; неизвестной: 202 {"resend_after_sec":60}; писем подтверждённой: 1
- resend неизвестной повторно → 429 {"detail":{"code":"rate_limited","message":"Too many requests","retry_after_sec":60}}
- resend подтверждённой повторно → 429 {"detail":{"code":"rate_limited","message":"Too many requests","retry_after_sec":60}}

## S3 Блокировка кода (test+qa3@example.com)
- register → 202
- неверный код #1 → 400 {"detail":{"code":"code_invalid","message":"Verification code is invalid","attempts_left":4}}
- неверный код #2 → 400 {"detail":{"code":"code_invalid","message":"Verification code is invalid","attempts_left":3}}
- неверный код #3 → 400 {"detail":{"code":"code_invalid","message":"Verification code is invalid","attempts_left":2}}
- неверный код #4 → 400 {"detail":{"code":"code_invalid","message":"Verification code is invalid","attempts_left":1}}
- неверный код #5 → 429 {"detail":{"code":"code_locked","message":"Too many attempts","retry_after_sec":900}}
- верный код во время блокировки → 429 {"detail":{"code":"code_locked","message":"Too many attempts","retry_after_sec":900}}
- resend во время блокировки → 429 {"detail":{"code":"code_locked","message":"Too many attempts","retry_after_sec":900}}
- verify неизвестной: 400 {"detail":{"code":"code_expired","message":"Verification code has expired"}}; подтверждённой: 400 {"detail":{"code":"code_expired","message":"Verification code has expired"}}

## S4 Окно повтора и гонка resend (test+qa2@example.com)
- два параллельных resend после окна → 202 {"resend_after_sec":60} | 429 {"detail":{"code":"rate_limited","message":"Too many requests","retry_after_sec":60}}; писем 1 → 2
- прежний код после нового письма → 400 {"detail":{"code":"code_invalid","message":"Verification code is invalid","attempts_left":4}}
- новый код → 200
- login паролем последней регистрации → 200

## S5 Сброс пароля (test+qa1@example.com)
- login до сброса → 200
- requestPasswordReset известной: 202 {"resend_after_sec":60}; неизвестной: 202 {"resend_after_sec":60}
- reset для неподтверждённого → 202; писем-ссылок: 0
- GET страницы ×2 → 200/200, одинаковая форма; заголовки: Cache-Control no-store, Referrer-Policy no-referrer, nosniff, CSP default-src 'none' с nonce, frame-ancestors 'none'; meta robots noindex,nofollow и referrer no-referrer; внешних ресурсов нет; почта аккаунта в подзаголовке
- POST пароль длины 4 не по правилам → 422, «Пароль короче 8 символов. Дополните его»
- POST пароль длины 10 не по правилам → 422, «В пароле нет цифры. Добавьте хотя бы одну»
- POST пароль длины 130 не по правилам → 422, «Пароль длиннее 128 символов. Сократите его»
- POST пароль длины 0 не по правилам → 422, «Пароль короче 8 символов. Дополните его»
- POST валидный пароль (кириллица) → 200, Пароль изменён · AlimentGo
- повторный POST той же ссылкой → 410, Ссылка не действует · AlimentGo
- GET после смены → 410, Ссылка не действует · AlimentGo
- GET с мусорным токеном → 410, Ссылка не действует · AlimentGo
- GET без токена → 410, Ссылка не действует · AlimentGo
- login старым паролем → 400
- login новым паролем → 200
- refresh сессии, открытой до сброса → 200 (сессии не отзываются, AG-0032)

## S6 Ссылка сброса: новая гасит прежнюю, просрочка, граница длины (test+qa1@example.com)
- прежняя ссылка после новой → GET 410
- новая ссылка → GET 200
- ссылка после истечения (expires_at сдвинут в БД) → GET 410, Ссылка не действует · AlimentGo
- POST по истёкшей ссылке → 410
- POST 129 символов кириллицы → 422
- POST 128 символов кириллицы → 200
- login паролем из 128 символов кириллицы → 200
- register пароль ровно 8 символов → 202
- register пароль 129 символов кириллицы → 422 {"detail":{"code":"validation_error","message":"Request validation failed","fields":["password"]}}
- register пароль 128 символов кириллицы → 202

## S7 Лимит неверных паролей при удалении (test+qa4)
- verify → 200
- 5 неверных паролей → 400 {"detail":{"code":"invalid_password","message":"Invalid password"}}
- 6-я попытка верным паролем → 429 {"detail":{"code":"rate_limited","message":"Too many attempts","retry_after_sec":900}}
- аккаунт жив → /me 200

## S8 Удаление на двух устройствах (test+qa2)
- до удаления: sessions=4, email_codes=0, password_resets=1
- deleteAccount неверный пароль → 400 {"detail":{"code":"invalid_password","message":"Invalid password"}}
- deleteAccount → 204, тело пустое: да
- другое устройство /me старым access → 401 {"detail":{"code":"unauthorized","message":"Unauthorized"}}
- то же устройство /me → 401
- повторный deleteAccount тем же access → 401 {"detail":{"code":"unauthorized","message":"Unauthorized"}}
- phone refresh → 401 {"detail":{"code":"refresh_invalid","message":"Refresh token is invalid or expired"}}
- tablet refresh → 401 {"detail":{"code":"refresh_invalid","message":"Refresh token is invalid or expired"}}
- logout удалённой сессией → 204
- после удаления: status=deleted, deleted_at задан=t, sessions=0, email_codes=0, password_resets=0, idempotency_keys=0
- login удалённого → 400 {"detail":{"code":"invalid_credentials","message":"Invalid email or password"}}
- reset для удалённого → 429 (окно 60 с на почту — ссылку на эту почту запрашивали минутой раньше, до удаления; ключ окна — HMAC почты)
- register той же почты → 202 {"resend_after_sec":60}
- аккаунтов с этой почтой: deleted,unverified

## S9 Очистка по срокам (jobs/purge_expired в контейнере api)
- удалён 31 дн. назад → строк в accounts: 0
- не подтверждён, 7 дн. 1 мин → строк в accounts: 0
- не подтверждён, 6 дн. 23 ч → строк в accounts: 1

## S10 Почта недоступна → 503 mail_unavailable
- подготовка: register test+qa6 → 202
- Mailpit на паузе (SMTP молчит), register новой почты → 503 {"detail":{"code":"mail_unavailable","message":"Mail service unavailable"}} за 5.08 с (SMTP_TIMEOUT_SEC=5); аккаунт создан: 0
- на паузе resend неподтверждённой → 503 {"detail":{"code":"mail_unavailable","message":"Mail service unavailable"}} за 5.03 с
- Mailpit остановлен, register → 503 {"detail":{"code":"mail_unavailable","message":"Mail service unavailable"}} за 0.14 с
- Mailpit остановлен, resend → 503 {"detail":{"code":"mail_unavailable","message":"Mail service unavailable"}} за 0.03 с
- Mailpit остановлен, login403 → 503 {"detail":{"code":"mail_unavailable","message":"Mail service unavailable"}} за 0.06 с
- Mailpit остановлен, reset → 503 {"detail":{"code":"mail_unavailable","message":"Mail service unavailable"}} за 0.03 с
- после 503 на повторной register пароль test+qa6 не перезаписан (хэш тот же)
- ссылок сброса test+qa1 после 503: 0 (прежняя ссылка из S6 погашена сменой)

## S11 Адреса: IDNA-домен и кириллица в локальной части
- register `тест-qa@example.com` → 503 {"detail":{"code":"mail_unavailable","message":"Mail service unavailable"}}; аккаунт создан: 0 (известный вопрос владельцу — SMTPUTF8/отказ)
- register `test+qa8@пример.рф` → 202; письмо в Mailpit: To `test+qa8@xn--e1afmkfd.xn--p1ai`; verify кодом → 200; /me → 200, email test+qa8@пример.рф
- login той же почтой в punycode → 200
- register той же почты в punycode → 409 {"detail":{"code":"email_taken","message":"Account with this email already exists"}}

## S12 Сквозные правила
- login X-Contract-Version: 0.1 → 426 "upgrade_required"
- login X-Contract-Version: abc → 426 "upgrade_required"
- login X-Contract-Version: 0.3 → 400 "invalid_credentials"
- login X-Contract-Version: 0.4 → 400 "invalid_credentials"
- login X-Contract-Version: 1.0 → 400 "invalid_credentials"
- login без X-Contract-Version → 400 (D90 п. 5: обслуживается)
- /auth/refresh тело `{}` → 422 {"detail":{"code":"validation_error","message":"Request validation failed","fields":["refresh_token"]}}
- /auth/refresh тело `not json` → 422 {"detail":{"code":"validation_error","message":"Request validation failed","fields":[]}}
- /auth/logout тело `{}` → 422 {"detail":{"code":"validation_error","message":"Request validation failed","fields":["refresh_token"]}}
- /auth/logout тело `not json` → 422 {"detail":{"code":"validation_error","message":"Request validation failed","fields":[]}}
- /auth/email/verify тело `{"email":"x@example.com","code":"12345"}` → 422 {"detail":{"code":"validation_error","message":"Request validation failed","fields":["code"]}}
- /auth/register тело `{"email":"bad","password":"<синтетический пароль>"}` → 422 {"detail":{"code":"validation_error","message":"Request validation failed","fields":["email"]}}
- register с лишним полем → 202
- login дважды с одним Idempotency-Key (в договоре у B2 его нет) → 400, 400
- login с Idempotency-Key не UUID → 400

## S13 Лимиты по IP, X-Forwarded-For от недоверенного адреса (FORWARDED_ALLOW_IPS пуст)
- /auth/register: 20 запросов с разными XFF → коды [   1    20 202 ]; 21-й → 429 {"detail":{"code":"rate_limited","message":"Too many requests","retry_after_sec":899}}
- /auth/email/resend: 20 запросов с разными XFF и уникальными почтами → коды [   1    20 202 ]; 21-й → 429 {"detail":{"code":"rate_limited","message":"Too many requests","retry_after_sec":900}} (первый прогон с совпавшими почтами — ошибка скрипта, отброшен)
- /auth/password/reset: 20 запросов с разными XFF → коды [   1    20 202 ]; 21-й → 429 {"detail":{"code":"rate_limited","message":"Too many requests","retry_after_sec":900}}
- /auth/login: 60 запросов с разными XFF → коды [   1    40 400   20 403 ]; 61-й → 429 {"detail":{"code":"rate_limited","message":"Too many requests","retry_after_sec":897}} (403 — почты совпали с зарегистрированными выше из-за $RANDOM в подоболочке; на счёт лимита не влияет — считаются все исходы)
- после исчерпания лимитов /me без токена → 401 (не затронут)
- verifyEmail (лимита по IP нет) → 400

## S14 Доверенный прокси (второй экземпляр api на :8001, FORWARDED_ALLOW_IPS=172.16.0.0/12,192.168.0.0/16)
- 21 resend с разными XFF → [   1    21 202 ] (у каждого адреса своя корзина)
- 21 resend с одним XFF 198.51.100.9 → [   1    20 202    1 429 ], 21-й — 429
- XFF «2001:db8:1:2::N, 198.51.100.200» → 202 202  (берётся правый недоверенный адрес; корзина 198.51.100.200)

## S15 Гонка двух refresh одного токена (test+qa8@пример.рф)
- прогон 1: два параллельных refresh → 401/200; следующий refresh победителя → 401
- прогон 2: два параллельных refresh → 401/200; следующий refresh победителя → 401
- прогон 3: два параллельных refresh → 200/401; следующий refresh победителя → 401
- прогон 4: два параллельных refresh → 200/401; следующий refresh победителя → 401
- прогон 5: два параллельных refresh → 200/401; следующий refresh победителя → 401

## S16 logout, /me с плохим токеном
- logout с мусорным Authorization → 204
- повторный logout → 204
- refresh после logout → 401 {"detail":{"code":"refresh_invalid","message":"Refresh token is invalid or expired"}}
- logout неизвестным токеном → 204
- /me с мусорным access → 401 {"detail":{"code":"unauthorized","message":"Unauthorized"}}
- /me без токена → 401 {"detail":{"code":"unauthorized","message":"Unauthorized"}}

## S17 Лимит неверных паролей login — 10 за 15 мин на почту (test+qa8@пример.рф)
- 10 неверных → [400 400 400 400 400 400 400 400 400 400 ]; 11-й с верным паролем → 429 {"detail":{"code":"rate_limited","message":"Too many requests","retry_after_sec":900}}
- та же почта в верхнем регистре → 429 (корзина та же)
- другая почта не задета → 400
