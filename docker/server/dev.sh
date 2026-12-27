#!/bin/sh
# Installs what uv.lock asks for, then starts the process. The services share one environment, and uv locks it.
# The variable is for uv alone, because the workers would pass it on to the environments of projects.
set -eu
sync() {
  UV_PROJECT_ENVIRONMENT=/var/cache/uv/server \
    uv sync --frozen --no-dev --extra server --extra lakes --extra cloud "$@"
}
sync --check --quiet 2>/dev/null || sync --compile-bytecode
exec "$@"
