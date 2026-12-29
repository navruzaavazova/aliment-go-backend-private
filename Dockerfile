# Образ сервера (D96). В образе — spec/ без .git: договор, календарь, правила и банк клиента, справочные PDF
# из docs/client/ — без них сервер не стартует (spec-repo.md §4, D97).
# Секретов в образе нет: всё из окружения (nfr.md §3, запрет 1).
FROM ghcr.io/astral-sh/uv:0.13.14 AS uv

FROM python:3.14-slim AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
RUN uv sync --locked --no-dev --no-editable

FROM python:3.14-slim
RUN useradd --system --uid 10001 --no-create-home app
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY alembic.ini ./
COPY migrations ./migrations
COPY spec ./spec
ENV PATH=/app/.venv/bin:$PATH SPEC_DIR=/app/spec PYTHONUNBUFFERED=1
USER app
EXPOSE 8000
# Date — своим middleware (D52), access-лог — свой без тел (nfr.md §2).
# X-Forwarded-For — только от FORWARDED_ALLOW_IPS (core/http/client_ip.py): умолчание uvicorn (127.0.0.1) выключено.
CMD ["uvicorn", "alimentgo.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-date-header", "--no-access-log", "--no-proxy-headers"]
