FROM python:3.12-slim-bookworm

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

# libzbar0: shared library required by pyzbar (bindings only)
# libmagic1: required by python-magic for content sniffing
# curl: compose healthcheck
RUN apt-get update && apt-get install -y --no-install-recommends \
        libzbar0 \
        libmagic1 \
        curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen

COPY . .

RUN useradd --create-home --uid 1000 app \
    && mkdir -p /uploads \
    && chown -R app:app /app /uploads

USER app

EXPOSE 8000
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "4"]
