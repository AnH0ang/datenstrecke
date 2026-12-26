# The API server and the Temporal workers. One image, two kinds of process.
FROM python:3.14-slim

RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 curl ca-certificates && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir uv==0.14.0

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    UV_PYTHON_PREFERENCE=only-system UV_COMPILE_BYTECODE=0 \
    VIRTUAL_ENV=/opt/venv PATH=/opt/venv/bin:$PATH

WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN UV_PROJECT_ENVIRONMENT=/opt/venv uv sync --frozen --no-dev --no-install-project \
      --extra server --extra lakes --extra cloud --no-cache

COPY manage.py ./
COPY config ./config
COPY examples ./examples
COPY datenstrecke ./datenstrecke
RUN UV_PROJECT_ENVIRONMENT=/opt/venv uv sync --frozen --no-dev --extra server --extra lakes --extra cloud --no-cache \
 && DJANGO_SECRET_KEY=build python manage.py collectstatic --noinput >/dev/null

# Named volumes take the owner of the folder they are mounted on.
RUN useradd --create-home --uid 1000 app \
 && mkdir -p /var/lib/datenstrecke/repos /var/lib/datenstrecke/store /var/lib/datenstrecke/data /var/cache/uv \
 && chown -R app:app /var/lib/datenstrecke /var/cache/uv
USER app

ENV DATENSTRECKE_REPOS=/var/lib/datenstrecke/repos \
    DATENSTRECKE_DATA=/var/lib/datenstrecke/data \
    DATENSTRECKE_ENVIRONMENTS=/var/cache/uv/environments \
    UV_CACHE_DIR=/var/cache/uv/cache

EXPOSE 8000
CMD ["granian", "--interface", "wsgi", "--host", "0.0.0.0", "--port", "8000", "--workers", "2", "--blocking-threads", "16", "config.wsgi:application"]
