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

# Bake static assets into the image — Railway's pre-deploy command runs in an
# ephemeral container, so collectstatic output there would be discarded.
# Settings import requires these two vars to exist; collectstatic connects to
# neither the database nor Redis.
RUN SECRET_KEY=build-placeholder DATABASE_URL=sqlite:///build-placeholder \
    python manage.py collectstatic --noinput

RUN useradd --create-home --uid 1000 app \
    && chown -R app:app /app

USER app

EXPOSE 8000
# Shell form so $PORT (injected by Railway and similar platforms) expands.
CMD gunicorn config.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers ${WEB_CONCURRENCY:-2}
