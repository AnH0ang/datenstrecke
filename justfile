set quiet
set dotenv-load
set positional-arguments

# portless gives the stack a stable HTTPS name.
compose := "portless compose -f docker-compose.yml -f docker-compose.dev.yml"

alias fmt := format
alias check := lint

[private]
default:
    just --list --unsorted

[doc("Run the whole stack with live reload at https://studio.<project>.localhost")]
[group("Stack")]
dev:
    {{ compose }} up --build --watch

[doc("Stop the stack and remove its routes, but keep the volumes")]
[group("Stack")]
down:
    {{ compose }} down

[doc("Run a manage.py command in the api container")]
[group("Stack")]
manage *args:
    {{ compose }} exec api python manage.py "$@"

[doc("Install tools, git hooks and dependencies, and write .env with random secrets")]
[group("Dev")]
setup: && sync
    mise install
    prek install
    test -f .env || sh docker/env.sh

[doc("Install Python and Studio dependencies from the lockfiles and generate the typed client")]
[group("Dev")]
sync:
    uv sync --extra ml --extra server --extra lakes --locked
    pnpm --dir frontend install --frozen-lockfile
    pnpm --dir frontend api

[doc("Update both lockfiles and sync the environment")]
[group("Dev")]
upgrade: && sync
    uv lock --upgrade
    pnpm --dir frontend update

[doc("Regenerate the OpenAPI schema and the typed client")]
[group("Dev")]
api:
    DJANGO_DEBUG=on uv run --no-sync python manage.py spectacular --file frontend/openapi.yaml --validate --fail-on-warn
    pnpm --dir frontend api

[doc("Format Python and sort imports, plus the Studio for the full project")]
[group("Dev")]
format *path=".":
    uv run --no-sync ruff format "$@"
    uv run --no-sync ruff check --fix --unsafe-fixes --select I "$@"
    if [ "$1" = . ]; then pnpm --dir frontend format; fi

[doc("Lint Python without autofix, plus the Studio for the full project")]
[group("Dev")]
lint *args=".":
    uv run --no-sync ruff check "$@"
    if [ "$1" = . ]; then pnpm --dir frontend lint; fi

[doc("Type-check Python with Pyrefly")]
[group("Dev")]
typecheck *args:
    uv run --no-sync pyrefly check "$@"

[doc("Check lint, types, formatting and structure, as CI does")]
[group("Dev")]
verify: lint typecheck
    uv run --no-sync ruff format --check
    # No function or class is private.
    ! grep -rnE '^\s*(def|class) _[a-z]' datenstrecke --include='*.py'

[doc("Run Studio and Python tests, forwarding arguments to pytest")]
[group("Test")]
test *args: test-studio
    just test-python "$@"

[doc("Run the unit tests of the Studio")]
[group("Test")]
test-studio *args:
    pnpm --dir frontend test "$@"

[doc("Run the Python suite against a throwaway Postgres")]
[group("Test")]
test-python *args:
    sh docker/test-postgres.sh uv run --no-sync pytest "$@"

[doc("Run the end-to-end tests against a running stack")]
[group("Test")]
e2e *args:
    pnpm --dir frontend e2e "$@"
