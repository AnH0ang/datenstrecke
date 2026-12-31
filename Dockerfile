# syntax=docker/dockerfile:1

# The API server, which also serves the Studio, and the Temporal workers. One image, two kinds of process.

# The development stack runs the Vite dev server, and a release has the built files.
FROM node:24-trixie-slim AS studio-base
ENV PNPM_HOME=/pnpm
RUN npm install --global pnpm@12
ENV TURBO_TELEMETRY_DISABLED=1
WORKDIR /repo
COPY --parents package.json pnpm-lock.yaml pnpm-workspace.yaml apps/studio/package.json packages/*/package.json ./

# The dependencies are in a volume instead of the image, because writing them to a layer takes longer than installing
# them. The store is in the same volume, so that pnpm can use hard links.
FROM studio-base AS studio-dev
COPY --parents turbo.json apps/studio packages ./
EXPOSE 5173
CMD ["sh", "-c", "pnpm install --frozen-lockfile --store-dir node_modules/.store --config.confirm-modules-purge=false && exec pnpm exec turbo run dev --filter @datenstrecke/studio -- --host 0.0.0.0"]

FROM studio-base AS studio
RUN --mount=type=cache,target=/pnpm/store pnpm install --frozen-lockfile
COPY --parents turbo.json apps/studio packages ./
RUN pnpm build --filter @datenstrecke/studio

# The jail that the workers run the code of projects in. Nobody publishes a build of it.
FROM python:3.14-slim-trixie AS nsjail
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      autoconf bison ca-certificates flex g++ gcc git libnl-route-3-dev libprotobuf-dev libtool make pkg-config \
      protobuf-compiler
RUN git clone --quiet --depth 1 --branch 3.6 --recurse-submodules --shallow-submodules \
      https://github.com/google/nsjail.git /nsjail \
 && make -C /nsjail -j4 \
 && strip /nsjail/nsjail

# Nothing needs a compiler, and the workers use uv to install the environments of projects.
FROM python:3.14-slim-trixie AS base

# From iproute2 on, they are for the jail.
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      ca-certificates \
      curl \
      libgomp1 \
      iproute2 \
      libnl-route-3-200 \
      libprotobuf32t64 \
      passt \
 && rm -rf /var/lib/apt/lists/*
COPY --from=nsjail /nsjail/nsjail /usr/local/bin/

# Named volumes take the owner of the folder they are mounted on.
RUN useradd --create-home --uid 1000 app \
 && install -d -o app -g app \
      /var/cache/uv \
      /var/lib/datenstrecke \
      /var/lib/datenstrecke/data \
      /var/lib/datenstrecke/repos \
      /var/lib/datenstrecke/store

COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/

ENV DATENSTRECKE_DATA=/var/lib/datenstrecke/data \
    DATENSTRECKE_ENVIRONMENTS=/var/cache/uv/environments \
    DATENSTRECKE_REPOS=/var/lib/datenstrecke/repos \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app
EXPOSE 8000

# The development stack stops here. The dependencies are not in this image, because writing them to a layer takes far
# longer than installing them: `uv run` puts what is missing into the volume of uv, next to its cache.
FROM base AS dev
COPY --parents README.md config datenstrecke examples manage.py pyproject.toml uv.lock ./
USER app
ENV PATH=/var/cache/uv/server/bin:$PATH \
    UV_CACHE_DIR=/var/cache/uv/cache \
    UV_PROJECT_ENVIRONMENT=/var/cache/uv/server
ENTRYPOINT ["uv", "run", "--frozen", "--exact", "--no-dev", "--extra=server", "--extra=lakes", "--extra=cloud", "--compile-bytecode", "--"]

FROM base
ENV PATH=/opt/venv/bin:$PATH

# For the build only. As ENV they would also apply to the environments of projects,
# where copies instead of hard links to the cache fill the volume.
ARG UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_DEV=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv

# The dependencies have a layer of their own, which only the lockfile and pyproject.toml change.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    uv sync --locked --no-install-project --extra server --extra lakes --extra cloud

COPY --parents README.md config datenstrecke examples manage.py pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --extra server --extra lakes --extra cloud
COPY --from=studio /repo/apps/studio/dist static/studio
RUN DJANGO_SECRET_KEY=build python manage.py collectstatic --noinput

USER app

# This comes last, so that the cache of the build is not the cache of the workers.
ENV UV_CACHE_DIR=/var/cache/uv/cache

# Where the processes of the server add up how many requests they have answered.
ENV PROMETHEUS_MULTIPROC_DIR=/tmp/prometheus

CMD ["granian", "--interface", "wsgi", "--host", "0.0.0.0", "--port", "8000", "--workers", "2", "--blocking-threads", "16", "config.wsgi:application"]
