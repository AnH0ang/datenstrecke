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
    test -f .env || sh docker/env.sh

# Install dependencies from the lockfiles and generate the typed client
[group('deps')]
sync:
    uv sync --extra ml --extra server --extra lakes --locked
    pnpm --dir frontend install --frozen-lockfile
    pnpm --dir frontend api
    pnpm --dir website install --frozen-lockfile

# Upgrade all dependencies
[group('deps')]
upgrade: && sync
    uv lock --upgrade
    pnpm --dir frontend update
    pnpm --dir website update

# --- dev ----------------------------------------------------------------

# Run the app with hot reload
[group('dev')]
dev *args: welcome
    {{ compose }} up --build --watch --remove-orphans "$@"

[private]
welcome:
    #!/usr/bin/env bash
    set -euo pipefail
    if [ "${PORTLESS:-1}" = 0 ]; then
        url="http://localhost:${DATENSTRECKE_PORT:-8080}"
    else
        url=$(portless get --no-worktree studio.{{ project }})
    fi
    echo
    echo "════════════════════════════════════════════════════════════════════════"
    echo
    echo "  🚀 Welcome to datenstrecke!"
    echo
    echo "  Studio     $url"
    echo "  API        $url/api/v1/schema/openapi.yaml"
    echo "  MLflow     $url/mlflow/"
    echo "  Temporal   $url/temporal/"
    echo "  Admin      $url/admin/ (for an account of just manage createsuperuser)"
    echo
    echo "  Sign in with DATENSTRECKE_ADMIN_EMAIL and DATENSTRECKE_ADMIN_PASSWORD from .env"
    echo
    echo "════════════════════════════════════════════════════════════════════════"
    echo

# Stop the app
[group('dev')]
down *args:
    {{ compose }} down --remove-orphans "$@"

# Stop the app and delete its volumes
[group('dev')]
[confirm("Delete the volumes of " + project + " with every project in them? [y/N]")]
reset: (down "--volumes")

# Run a Django management command in the running api container
[group('dev')]
manage *args:
    {{ compose }} exec api python manage.py "$@"

# --- db -----------------------------------------------------------------

# Create Django migrations, without a database
[group('db')]
db-makemigrations *args:
    DATABASE_URL= DJANGO_DEBUG=on uv run --no-sync python manage.py makemigrations "$@"

# Apply Django migrations
[group('db')]
db-migrate *args:
    {{ compose }} exec api python manage.py migrate "$@"

# --- gen ----------------------------------------------------------------

# Generate the OpenAPI schema
[group('gen')]
gen-api-schema:
    DJANGO_DEBUG=on uv run --no-sync python manage.py spectacular --file frontend/openapi.yaml --validate --fail-on-warn

# Generate the OpenAPI schema and the typed client
[group('gen')]
gen-api-client: gen-api-schema
    pnpm --dir frontend api

# --- lint ---------------------------------------------------------------

alias fmt := format
alias check := lint

# Format Python and sort imports, plus the Studio and the website for the full project
[group('lint')]
format *path=".":
    uv run --no-sync ruff format "$@"
    uv run --no-sync ruff check --fix --unsafe-fixes --select I "$@"
    if [ "$1" = . ]; then pnpm --dir frontend format && pnpm --dir website format; fi

# Lint Python without autofix, plus the Studio and the website for the full project
[group('lint')]
lint *args=".":
    uv run --no-sync ruff check "$@"
    if [ "$1" = . ]; then pnpm --dir frontend lint && pnpm --dir website lint; fi

# Type-check Python with Pyrefly
[group('lint')]
typecheck *args:
    uv run --no-sync pyrefly check "$@"

# Check lint, types and formatting, and that no function or class is private, as CI does
[group('lint')]
verify: lint typecheck
    uv run --no-sync ruff format --check
    ! grep -rnE '^\s*(def|class) _[a-z]' datenstrecke --include='*.py'

# --- test ---------------------------------------------------------------

# Run backend and frontend tests
[group('test')]
test: test-backend test-frontend

# Run backend tests, which start a throwaway Postgres in Docker
[group('test')]
test-backend *args:
    uv run --no-sync pytest "$@"

# Run frontend tests
[group('test')]
test-frontend *args:
    pnpm --dir frontend test "$@"

# --- e2e ----------------------------------------------------------------

# Run e2e tests against the running app
[group('e2e')]
e2e *args:
    pnpm --dir frontend e2e "$@"

# --- docs ---------------------------------------------------------------

zensical := "uv run --locked --only-group docs zensical"

# Preview the documentation with live reload
[group('docs')]
docs *args:
    {{ zensical }} serve "$@"

# Build the documentation to site, and fail on a broken link
[group('docs')]
docs-build:
    {{ zensical }} build --clean --strict

# Take the screenshots of the documentation and of the website again, from the running app
[group('docs')]
screenshots *args:
    pnpm --dir frontend screenshots "$@"

# --- website ------------------------------------------------------------

# Run the website with live reload, without the documentation
[group('website')]
website *args:
    pnpm --dir website dev "$@"

# Build the website and the documentation to site as they are published, and fail on a broken link
[group('website')]
site: docs-build
    pnpm --dir website build
    cp -R website/dist/. site/
    node website/scripts/check-links.ts site
