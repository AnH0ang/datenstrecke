set dotenv-load
set positional-arguments
set shell := ["bash", "-cu"]

export PORTLESS_UNPRIVILEGED := env("PORTLESS_UNPRIVILEGED", "1")
export PORTLESS_PORT := env("PORTLESS_PORT", "1355")
export TURBO_TELEMETRY_DISABLED := "1"

# The name in .env goes first, because the volumes belong to it.
project := env("COMPOSE_PROJECT_NAME", lowercase(file_name(justfile_directory())))
just := quote(just_executable()) + " --justfile " + quote(justfile())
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
    uv sync --extra ml --extra xgboost --extra catboost --extra notebooks --extra server --extra lakes --extra databases --extra files --extra mcp --locked
    pnpm install --frozen-lockfile
    pnpm generate

# Upgrade all dependencies
[group('deps')]
upgrade: && sync
    uv lock --upgrade
    pnpm --recursive update

# --- dev ----------------------------------------------------------------

# Run the app with hot reload
[group('dev')]
dev *args: welcome
    DATENSTRECKE_STUDIO_URL="${DATENSTRECKE_STUDIO_URL:-$({{ just }} address studio "${DATENSTRECKE_PORT:-8080}")}" {{ compose }} up --build --watch --remove-orphans "$@"

# Where a service of the stack is. The port is for a start without portless
[private]
@address name port:
    if [ "${PORTLESS:-1}" = 0 ]; then echo "http://localhost:$2"; else portless get --no-worktree "$1.{{ project }}"; fi

[private]
welcome:
    #!/usr/bin/env bash
    set -euo pipefail
    url=$({{ just }} address studio "${DATENSTRECKE_PORT:-8080}")
    mail=$({{ just }} address mail "${DATENSTRECKE_MAIL_PORT:-8025}")
    echo
    echo "════════════════════════════════════════════════════════════════════════"
    echo
    echo "  🚀 Welcome to datenstrecke!"
    echo
    echo "  Studio     $url"
    echo "  Mail       $mail (what the app sends to anybody)"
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
    DJANGO_DEBUG=on uv run --no-sync python manage.py spectacular --file packages/api-client/openapi.yaml --validate --fail-on-warn

# Generate the OpenAPI schema and the typed client
[group('gen')]
gen-api-client: gen-api-schema
    pnpm generate

# Write the texts that are new in the code into the catalogs, and compile the ones of the server. Needs GNU gettext
[group('gen')]
gen-messages:
    pnpm --dir apps/studio messages
    DATABASE_URL= DJANGO_DEBUG=on uv run --no-sync python manage.py makemessages --locale de --locale es --locale vi --no-wrap --add-location file --ignore node_modules --ignore apps --ignore '*/tests/*'
    DATABASE_URL= DJANGO_DEBUG=on uv run --no-sync python manage.py compilemessages --locale de --locale es --locale vi --ignore .venv --ignore node_modules --ignore apps

# --- lint ---------------------------------------------------------------

alias fmt := format
alias check := lint

# Format Python and sort imports, plus the TypeScript for the full project
[group('lint')]
format *path=".":
    uv run --no-sync ruff format "$@"
    uv run --no-sync ruff check --fix --unsafe-fixes --select I "$@"
    if [ "$1" = . ]; then pnpm format; fi

# Lint Python without autofix, plus the TypeScript for the full project
[group('lint')]
lint *args=".":
    uv run --no-sync ruff check "$@"
    if [ "$1" = . ]; then pnpm lint; fi

# Type-check Python with Pyrefly
[group('lint')]
typecheck *args:
    uv run --no-sync pyrefly check "$@"

# Check the import contracts of Python with import-linter
[group('lint')]
imports *args:
    uv run --no-sync lint-imports "$@"

# Check lint, types, imports and formatting, and that no function or class is private, as CI does
[group('lint')]
verify: lint typecheck imports verify-chart
    uv run --no-sync ruff format --check
    ! grep -rnE '^\s*(def|class) _[a-z]' datenstrecke --include='*.py'

# Check the Helm chart against the schemas of Kubernetes, with the default values and with every option
[group('lint')]
verify-chart:
    helm lint --strict --quiet ./helm
    set -o pipefail; helm template datenstrecke ./helm | kubeconform -strict
    set -o pipefail; helm template datenstrecke ./helm --values helm/ci/all.yaml | kubeconform -strict -skip HTTPRoute

# --- test ---------------------------------------------------------------

# Run backend and frontend tests, and fail if the backend tests cover too little, as CI does
[group('test')]
test: (test-backend "--cov-report=term" "--cov-fail-under=90") test-frontend

# Run backend tests, which start a throwaway Postgres in Docker
[group('test')]
test-backend *args:
    uv run --no-sync pytest "$@"

# Run frontend tests
[group('test')]
test-frontend *args:
    pnpm run test -- "$@"

# --- e2e ----------------------------------------------------------------

e2e-compose := "docker compose -p " + project + "-e2e -f docker-compose.yml -f docker-compose.e2e.yml"

# Run e2e tests against a stack of their own, which stays up for the next run
[group('e2e')]
e2e *args:
    {{ e2e-compose }} up --build --wait
    uv run --no-sync pytest e2e/studio "$@"

# Remove the e2e stack and its volumes
[group('e2e')]
e2e-down:
    {{ e2e-compose }} down --volumes

# --- desktop ------------------------------------------------------------

desktop := "mise -C apps/desktop"

# Run the desktop app from the checkout, with services and data of its own. For macOS
[group('desktop')]
desktop *args: static
    {{ desktop }} install
    {{ desktop }} exec -- pnpm dev "$@"

# Build the desktop app for macOS to apps/desktop/dist/package
[group('desktop')]
desktop-package: static
    {{ desktop }} install
    {{ desktop }} exec -- pnpm run build
    {{ desktop }} exec -- pnpm run package

# What Django serves, in the folder where the image has it too
[private]
static:
    pnpm build --filter @datenstrecke/studio
    rm -rf static
    mkdir static
    cp -R apps/studio/dist static/studio
    DJANGO_SECRET_KEY=build uv run --no-sync python manage.py collectstatic --noinput

# --- docs ---------------------------------------------------------------

# Preview the documentation with live reload
[group('docs')]
docs *args:
    pnpm --dir apps/docs dev "$@"

# Build the documentation to apps/docs/.output/public, and fail on a broken link
[group('docs')]
docs-build:
    pnpm build --filter @datenstrecke/docs

# Take the screenshots of the documentation again, from the e2e stack
[group('docs')]
screenshots *args:
    {{ e2e-compose }} up --build --wait
    uv run --no-sync pytest e2e/screenshots "$@"
