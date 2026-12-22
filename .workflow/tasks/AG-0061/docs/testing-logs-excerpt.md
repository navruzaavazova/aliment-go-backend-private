# Выдержка логов api при ручном прогоне AG-0061 (без ПДн)

Источник — `docker compose logs api` после сценариев S1–S17 (`docs/testing-manual-run.md`), 471 строк JSON.
`request_id`, `timestamp` и `account_id` в примерах заменены на `…`.

## Поиск запрещённого (число строк с совпадением)

| Что искали | Шаблон | Строк |
|---|---|---|
| почта целиком | `@` | 0 |
| домен example.com | `example\.com` | 0 |
| IDN-домен | `пример` | 0 |
| punycode | `xn--` | 0 |
| кириллическая локальная часть | `тест-qa` | 0 |
| синтетические пароли (7 шаблонов) | `Qa-test-pass \| Other-pass \| Новый-пароль \| abcdefg1 \| Wrong-pass \| Qa-secret \| Changed-pass` | 0 |
| ссылка сброса с токеном | `token=` | 0 |
| имя поля refresh_token | `refresh_token` | 0 |
| Authorization | `Bearer` | 0 |
| IP из XFF и клиента | `203\.0\.113 \| 198\.51\.100 \| 2001:db8 \| 172\. \| 192\.168\.` | 0 |

Шести цифр отдельным словом (коды) нет: совпадения — только куски hex в `request_id`. Строк base64url длиной 40+
(refresh-токены, токены ссылок) нет. «password» встречается только в путях `/password/reset` и в событии
`password_reset`.

## События

```text
   1 "event": "Application startup complete."
   1 "event": "Started server process [1]"
   1 "event": "Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)"
   1 "event": "Waiting for application startup."
   1 "event": "account_deleted"
  43 "event": "mail_send"
   2 "event": "password_reset"
   6 "event": "refresh_reuse_chain_revoked"
 415 "event": "request"
```

## Поля (сколько строк содержат)

```text
 471 "timestamp": 
 471 "logger": 
 471 "level": 
 471 "event": 
 467 "request_id": 
 458 "duration_ms": 
 424 "account_id": 
 415 "status": 
 415 "path": 
 415 "method": 
 415 "contract_version": 
  43 "template": 
  43 "stage": 
  43 "smtp_code": 
  43 "outcome": 
  43 "exc_type": 
```

## Примеры строк

```json
{"method": "POST", "path": "/api/v1/auth/login", "status": 400, "duration_ms": 44.9, "contract_version": "0.3", "account_id": null, "event": "request", "request_id": "…", "level": "info", "logger": "alimentgo.http", "timestamp": "…"}
{"method": "GET", "path": "/password/reset", "status": 200, "duration_ms": 13.3, "contract_version": null, "account_id": null, "event": "request", "request_id": "…", "level": "info", "logger": "alimentgo.http", "timestamp": "…"}
{"template": "mail.code", "outcome": "sent", "stage": "data", "duration_ms": 21.6, "exc_type": null, "smtp_code": null, "event": "mail_send", "request_id": "…", "level": "info", "logger": "alimentgo.mail", "timestamp": "…"}
{"template": "mail.code", "outcome": "failed", "stage": "build", "duration_ms": 0.2, "exc_type": "NonAsciiAddressError", "smtp_code": null, "event": "mail_send", "request_id": "…", "level": "warning", "logger": "alimentgo.mail", "timestamp": "…"}
{"template": "mail.code", "outcome": "failed", "stage": "connect", "duration_ms": 5007.6, "exc_type": "TimeoutError", "smtp_code": null, "event": "mail_send", "request_id": "…", "level": "warning", "logger": "alimentgo.mail", "timestamp": "…"}
{"template": "mail.code", "outcome": "failed", "stage": "connect", "duration_ms": 80.4, "exc_type": "SMTPConnectError", "smtp_code": null, "event": "mail_send", "request_id": "…", "level": "warning", "logger": "alimentgo.mail", "timestamp": "…"}
{"account_id": "…", "event": "refresh_reuse_chain_revoked", "request_id": "…", "level": "warning", "logger": "alimentgo.auth", "timestamp": "…"}
{"account_id": "…", "event": "account_deleted", "request_id": "…", "level": "info", "logger": "alimentgo.auth", "timestamp": "…"}
```
