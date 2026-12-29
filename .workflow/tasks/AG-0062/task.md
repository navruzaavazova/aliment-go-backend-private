# AG-0062: Дела и `facts` B3 — шесть операций дела, контракт 0.4

## Статус
- [x] 01 Анализ → `01-analysis.md`
- [x] 02 План → `02-plan.md`
- [ ] 03 Разработка → `03-dev-notes.md`
- [ ] 04 Ревью → `04-review.md`
- [ ] 05 Тестирование → `05-testing.md`

## Описание
Эпик B3 роадмапа (`spec/docs/backend/roadmap.md`) целиком — следующий после B2, от ответов клиента не зависит.
Шесть операций `proposed` → `confirmed` по `domain/cases.md`: `listCases`, `createCase`, `getCase`, `updateCase`,
`deleteCase`, `patchCaseFacts`. Merge-patch с хранением `null`, `id` подач, перенос гостевого дела, завершение
и удаление со сроком уничтожения по настройке (как D99), `digest` и `Account.counts` по делам.

Контракт 0.4 (B9 п. 4): `null` в `facts`, строгая схема, описания без пометок закрытых Q. Лимит «одно дело
на аккаунт» — вне задачи, `Qn` фронту. Старт — после мержа AG-0061 в `staging`.

## Ссылки
- Jira: —
- Спека / дока: `spec/docs/backend/roadmap.md` (B3, B9 п. 4), `domain/cases.md`, `auth.md` §4, `confirmation.md` §2–3, §5;
  D44, D45, D47, D50, D51, D63, D67, D69, D70, D84, D90 п. 8–11, D91 п. 1, 4, 7, D92 п. 6, D99

## Файлы
- `docs/` — отчёты, схемы, презентации, тексты для Jira (в корне папки — только итоги стадий)
