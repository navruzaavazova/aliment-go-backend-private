# AG-0061: Аккаунт и вход B2 — девять операций auth, сброс пароля, почта Postbox

## Статус
- [x] 01 Анализ → `01-analysis.md`
- [x] 02 План → `02-plan.md`
- [x] 03 Разработка → `03-dev-notes.md`
- [x] 04 Ревью → `04-review.md`
- [x] 05 Тестирование → `05-testing.md`

## Описание
Эпик B2 роадмапа (`spec/docs/backend/roadmap.md`). Девять операций `proposed` → `confirmed`: `register`,
`verifyEmail`, `resendEmailCode`, `login`, `requestPasswordReset`, `refreshTokens`, `logout`, `getAccount`,
`deleteAccount`.

Кроме операций:
- веб-страница сброса пароля;
- проверка токена по состоянию аккаунта (`401` после удаления);
- почта через Yandex Cloud Postbox (Q107);
- непрозрачный refresh-токен;
- лимиты по IP на операции, которые шлют письма или проверяют пароль;
- стыковка `429` у `login` и `register`: новая `contract_version`;
- хвосты AG-0058: внешний ключ `idempotency_keys`, `X-Forwarded-For`.

Удаление аккаунта — `confirmed`, срок уничтожения ждёт ⏳ Q66. Вопросы клиенту и бриф на тексты — в `docs/`.

## Ссылки
- Jira: —
- Спека / дока: `spec/docs/backend/roadmap.md` (B2), `domain/auth.md`, `confirmation.md` §2–3, §5, `nfr.md` §1–2, §5;
  D41, D42, D43, D51, D70, D71, D90 п. 1–4, D91 п. 3; ⏳ Q26, Q66, Q107

## Файлы
- `docs/` — отчёты, схемы, презентации, тексты для Jira (в корне папки — только итоги стадий)
