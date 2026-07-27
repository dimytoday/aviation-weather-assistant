# syntax=docker/dockerfile:1
# Multi-stage: builder installs deps into a venv, base carries the app, and the
# api/bot targets only differ by their CMD. python:3.12-slim (Debian) — Alpine
# often lacks prebuilt asyncpg wheels. Runs as an unprivileged user.

FROM python:3.12-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

FROM python:3.12-slim AS base
RUN useradd --create-home appuser
WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
COPY app/ ./app/
# migrations/ + alembic.ini are needed by the `migrate` service (alembic upgrade
# head); harmless in the api/bot images too.
COPY migrations/ ./migrations/
COPY alembic.ini ./
ENV PATH="/app/.venv/bin:$PATH"
USER appuser

FROM base AS api
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM base AS bot
CMD ["python", "-m", "app.bot.run"]
