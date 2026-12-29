set dotenv-load
set positional-arguments
set shell := ["bash", "-cu"]

export PORTLESS_UNPRIVILEGED := env("PORTLESS_UNPRIVILEGED", "1")
export PORTLESS_PORT := env("PORTLESS_PORT", "1355")

# The name in .env goes first, because the volumes belong to it.
project := env("COMPOSE_PROJECT_NAME", lowercase(file_name(justfile_directory())))
compose := "portless compose -p " + project + " -f docker-compose.yml -f docker-compose.dev.yml"

# List available recipes
default:
    @just --list

# --- deps ---------------------------------------------------------------

# Install tools, git hooks and all dependencies, and write .env with random secrets
[group('deps')]
install: && sync
    mise install
    prek install
    test -f .env || sh env.sh

# Install dependencies from the lockfiles and generate the typed client
[group('deps')]
sync:
    cargo fetch --locked
    uv sync --project python --all-extras --no-install-project --locked
    pnpm install --frozen-lockfile
    pnpm api

# Upgrade all dependencies
[group('deps')]
upgrade: && sync
    cargo update
    uv lock --project python --upgrade
    pnpm update

# --- dev ----------------------------------------------------------------

# Run the app with hot reload. Postgres, Redis, MLflow and the proxy run in Docker, and everything else on this machine
[group('dev')]
dev:
    #!/usr/bin/env bash
    set -euo pipefail
    free() { python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])'; }
    export SERVER_PORT="${SERVER_PORT:-$(free)}" VITE_PORT="${VITE_PORT:-$(free)}"
    {{ compose }} up --detach --wait --remove-orphans
    at() { {{ compose }} port "$1" "$2"; }
    if [ "${PORTLESS:-1}" = 0 ]; then
        export APP_URL="http://localhost:${DATENSTRECKE_PORT:-8080}"
    else
        APP_URL="$(portless get --no-worktree studio.{{ project }})"; export APP_URL
    fi
    export DATABASE_URL="postgres://postgres:$POSTGRES_PASSWORD@$(at postgres 5432)/datenstrecke"
    export REDIS_URL="redis://$(at redis 6379)" MLFLOW_TRACKING_URI="http://$(at mlflow 5000)/mlflow"
    # The proxy is in a container, and reaches this machine under this name.
    export DATENSTRECKE_RUNTIME_HOST=host.docker.internal
    echo
    echo "  Studio  $APP_URL"
    echo "  MLflow  $APP_URL/mlflow/"
    echo
    echo "  Sign in with DATENSTRECKE_ADMIN_EMAIL and DATENSTRECKE_ADMIN_PASSWORD from .env"
    echo
    exec pnpm dev

# Stop the containers of the app
[group('dev')]
down *args:
    {{ compose }} down --remove-orphans "$@"

# Stop the containers and delete their volumes. The files of projects are in storage/app
[group('dev')]
[confirm("Delete the volumes of " + project + " with every project in them? [y/N]")]
reset: (down "--volumes")

# --- gen ----------------------------------------------------------------

# Generate the typed client of the Studio from resources/openapi.yaml
[group('gen')]
gen-api-client:
    pnpm api

# --- lint ---------------------------------------------------------------

alias fmt := format
alias check := lint

# Format Rust, Python and the Studio
[group('lint')]
format:
    cargo fmt --all
    uv run --project python --no-sync ruff format python
    uv run --project python --no-sync ruff check --fix --select I python
    pnpm format

# Lint everything without a change
[group('lint')]
lint: lint-rust lint-python lint-studio

[group('lint')]
lint-rust:
    cargo fmt --all --check
    cargo clippy --workspace --all-targets --locked -- -D warnings

[group('lint')]
[working-directory: 'python']
lint-python:
    uv run --no-sync ruff check
    uv run --no-sync ruff format --check
    uv run --no-sync pyrefly check

[group('lint')]
lint-studio:
    pnpm lint

# Check lint, types, formatting and the Helm chart, as CI does
[group('lint')]
verify: lint verify-chart

# Check the Helm chart against the schemas of Kubernetes, with the default values and with every option
[group('lint')]
verify-chart:
    helm lint --strict --quiet ./helm
    set -o pipefail; helm template datenstrecke ./helm | kubeconform -strict
    set -o pipefail; helm template datenstrecke ./helm --values helm/ci/all.yaml | kubeconform -strict -skip HTTPRoute

# --- test ---------------------------------------------------------------

# Run all tests but the ones in a browser, as CI does
[group('test')]
test: test-rust test-python test-studio

# Run the tests of the engine and of the server, which needs a Postgres. .env.testing says where it is
[group('test')]
test-rust *args:
    test -f .env.testing || cp .env.testing.example .env.testing
    cargo test --workspace --locked "$@"

# Run the tests of the Python package, with the command line that Cargo builds
[group('test')]
test-python *args:
    cargo build --workspace --bin datenstrecke --locked
    cd python && PYTHONPATH=. uv run --no-sync pytest "$@"

# Run the tests of the Studio
[group('test')]
test-studio *args:
    pnpm test "$@"

# --- e2e ----------------------------------------------------------------

# Run e2e tests against the running app
[group('e2e')]
e2e *args:
    pnpm e2e "$@"

# --- docs ---------------------------------------------------------------

zensical := "uv run --project python --locked --only-group docs zensical"

# Preview the documentation with live reload
[group('docs')]
docs *args:
    {{ zensical }} serve "$@"

# Build the documentation to site, and fail on a broken link
[group('docs')]
docs-build:
    {{ zensical }} build --clean --strict

# Take the screenshots of the documentation again, from the running app
[group('docs')]
screenshots *args:
    pnpm screenshots "$@"
