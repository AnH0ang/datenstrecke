set dotenv-load

# docker compose, run through portless so that the stack gets a stable HTTPS name
compose := "portless compose -f docker-compose.yml -f docker-compose.dev.yml"

# list the recipes
default:
    @just --list

# install tools, dependencies and git hooks, and write .env with random secrets
setup:
    mise install
    @just install
    prek install
    @test -f .env || sh docker/env.sh

# the dependencies of both halves, and the typed client that the Studio is built with
[private]
install:
    uv sync --quiet --extra ml --extra server --extra lakes
    pnpm --dir frontend install --silent
    pnpm --dir frontend --silent api > /dev/null

# run the whole stack with live reload, at https://studio.<project>.localhost
dev:
    {{compose}} up --build --watch

# stop the stack and remove its routes
down:
    {{compose}} down

# regenerate the OpenAPI schema and the typed client
api:
    DJANGO_DEBUG=on uv run python manage.py spectacular --file frontend/openapi.yaml --validate --fail-on-warn
    pnpm --dir frontend api

# every check that CI runs
check: install check-python check-studio

[private]
check-python:
    uv run ruff format --check
    uv run ruff check
    uv run pyrefly check
    ! grep -rnE '^\s*(def|class) _[a-z]' datenstrecke --include='*.py'

[private]
check-studio:
    pnpm --dir frontend lint

# unit and service tests, against a throwaway Postgres
test: install test-python test-studio

[private]
test-python:
    sh docker/test-postgres.sh uv run pytest

[private]
test-studio:
    pnpm --dir frontend test

# the end-to-end run against a running stack
e2e:
    pnpm --dir frontend e2e

# run a manage.py command in the api container
manage *args:
    {{compose}} exec api python manage.py {{args}}
