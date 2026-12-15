# AG-0060: Справочники B1 — банк вопросов и справочный PDF (`getQuestionBank`, `getGuideFile`)

## Статус
- [x] 01 Анализ → `01-analysis.md`
- [x] 02 План → `02-plan.md`
- [ ] 03 Разработка → `03-dev-notes.md`
- [ ] 04 Ревью → `04-review.md`
- [ ] 05 Тестирование → `05-testing.md`

## Описание
Эпик B1 роадмапа (`spec/docs/backend/roadmap.md`) — первые операции на каркасе AG-0058. Справочники — версионированные
файлы спеки, сервер отдаёт их как есть. В задаче до `confirmed` доходят `getQuestionBank` (банк `question_bank/v5.json`,
Bearer) и `getGuideFile` (PDF клиента `admin_claim`, без авторизации). `getCatalog` и `getMeta` упираются в каталог
клиента: источника нет, id не подтверждены (⏳ Q4), текстов записей нет (⏳ Q122). Они уходят в следующую задачу B1 (D97).
Попутно: `roadmap.md` B0 п. 1 ✅ AG-0056, `spec-repo.md` §4 — проверка указателя `spec/` отдельным job.

## Ссылки
- Jira: —
- Спека / дока: `spec/docs/backend/roadmap.md` (B1), `domain/reference.md`, `confirmation.md` §2–3, §5;
  D53, D54, D60, D74, D82, D83, D87, D89, D90 п. 5–7; D97

## Файлы
- `docs/` — отчёты, схемы, презентации, тексты для Jira (в корне папки — только итоги стадий)
