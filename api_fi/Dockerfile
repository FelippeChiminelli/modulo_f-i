# Duas imagens do mesmo código: "api" (leve) e "worker" (robôs, com Google Chrome).
FROM python:3.12-slim AS base

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app
COPY pyproject.toml uv.lock ./


FROM base AS api

RUN uv sync --frozen --no-dev --no-install-project
COPY app/ ./app/

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]


FROM base AS worker

# Google Chrome (não o Chromium do Playwright): o BV bloqueia o Chromium sem janela.
# Só existe para amd64.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl wget gnupg libatomic1 \
    && uv sync --frozen --no-dev --no-install-project --extra robo \
    && playwright install --with-deps chrome \
    && rm -rf /var/lib/apt/lists/*
COPY app/ ./app/

CMD ["python", "-m", "app.simulacoes"]
