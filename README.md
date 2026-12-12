# Alimentgo — бэкенд

Сервер приложения для взыскателей алиментов. Что он делает, где проходит граница с приложением и откуда берётся
договор — в брифе `spec/docs/backend/README.md`. Правила разработки и запреты — в [CLAUDE.md](CLAUDE.md).

## Запуск

Нужны [uv](https://docs.astral.sh/uv/) и Docker. Спека (`spec/`) — приватный сабмодуль.

```bash
git clone --recurse-submodules https://github.com/navruzaavazova/aliment-go-backend-private.git
cd aliment-go-backend-private
make install   # зависимости по uv.lock (Python 3.14 uv поставит сам)
make env       # .env со случайными локальными ключами
make db        # PostgreSQL 17 в Docker
make check     # ruff, mypy, pytest
make up        # БД, миграции и сервер: http://localhost:8000/healthz, /docs
```

Остальные команды — `Makefile` и раздел «Стек» в [CLAUDE.md](CLAUDE.md).

## Договор

Модели запросов и ответов генерируются из `spec/contract/` и `spec/docs/api/openapi.yaml` (`make gen`) и
коммитятся. Здесь договор не правится: изменение — PR в спеку (`spec/docs/backend/spec-repo.md` §6).
