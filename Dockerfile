# syntax=docker/dockerfile:1

# One image for the server, its workers and the runtime. They are the same program with different commands.

FROM node:24-trixie-slim AS studio
ENV PNPM_HOME=/pnpm
RUN npm install --global pnpm@12
WORKDIR /app
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN --mount=type=cache,target=/pnpm/store pnpm install --frozen-lockfile
COPY openapi-ts.config.ts tsconfig.json tsr.config.json vite.config.ts ./
COPY public ./public
COPY resources ./resources
RUN pnpm api && pnpm build

FROM rust:1-slim-trixie AS server
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      cmake \
      g++ \
      git \
      make \
      perl \
      pkg-config \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
# The file names the version. The image only has to bring rustup.
COPY rust-toolchain.toml ./
RUN rustup toolchain install --profile minimal
COPY .cargo ./.cargo
COPY Cargo.toml Cargo.lock build.rs ./
COPY crates ./crates
COPY database ./database
COPY examples ./examples
COPY resources/openapi.yaml ./resources/openapi.yaml
COPY src ./src
# What Cargo has built stays in a cache, so only what has changed is built again.
RUN --mount=type=cache,target=/usr/local/cargo/registry \
    --mount=type=cache,target=/usr/local/cargo/git \
    --mount=type=cache,target=/build \
    CARGO_BUILD_BUILD_DIR=/build cargo build --release --locked --bin datenstrecke-server \
 && cp target/release/datenstrecke-server /usr/local/bin/

# Projects bring Python code with them. The server installs their environments with uv, and nothing needs a compiler.
FROM python:3.14-slim-trixie

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      ca-certificates \
      curl \
      libgomp1 \
 && rm -rf /var/lib/apt/lists/*

# Named volumes take the owner of the folder they are mounted on.
RUN useradd --create-home --uid 1000 app \
 && install -d -o app -g app \
      /var/cache/uv \
      /var/lib/datenstrecke \
      /var/lib/datenstrecke/data \
      /var/lib/datenstrecke/repos \
      /var/lib/datenstrecke/store

COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/

ENV APP_BASE_PATH=/app \
    APP_ENV=production \
    DATENSTRECKE_DATA=/var/lib/datenstrecke/data \
    DATENSTRECKE_ENVIRONMENTS=/var/cache/uv/environments \
    DATENSTRECKE_REPOS=/var/lib/datenstrecke/repos \
    DATENSTRECKE_STORE=/var/lib/datenstrecke/store \
    SERVER_HOST=0.0.0.0 \
    UV_CACHE_DIR=/var/cache/uv/cache \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app
COPY python/datenstrecke ./python/datenstrecke
COPY resources/views ./resources/views
COPY --from=studio /app/public ./public
COPY --from=server /usr/local/bin/datenstrecke-server /usr/local/bin/
RUN install -d -o app -g app storage storage/logs

USER app
EXPOSE 8000
ENTRYPOINT ["datenstrecke-server"]
CMD ["serve"]
