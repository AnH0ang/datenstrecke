#!/bin/sh
# Writes .env from .env.example with random secrets.
set -eu
secret() { od -An -tx1 -N24 /dev/urandom | tr -d ' \n'; }
key() { head -c 32 /dev/urandom | base64 | tr -d '\n'; }
folder() { basename "$PWD" | tr '[:upper:]' '[:lower:]' | tr -c 'a-z0-9_\n-' '-'; }
while IFS= read -r line; do
  case "$line" in
    APP_KEY=change-me) printf 'APP_KEY=base64:%s\n' "$(key)" ;;
    COMPOSE_PROJECT_NAME=change-me) printf 'COMPOSE_PROJECT_NAME=%s\n' "$(folder)" ;;
    *=change-me) printf '%s=%s\n' "${line%%=*}" "$(secret)" ;;
    *) printf '%s\n' "$line" ;;
  esac
done < .env.example > .env
chmod 600 .env
echo "Wrote .env. The first administrator and the password are in it."
