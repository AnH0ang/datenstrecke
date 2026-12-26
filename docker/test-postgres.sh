#!/bin/sh
# Runs a command with DATABASE_URL pointing at a Postgres that lives in memory and ends with the command.
set -eu
if [ -n "${DATABASE_URL_TEST:-}" ]; then
  DATABASE_URL="$DATABASE_URL_TEST" exec "$@"
fi
name="datenstrecke-test-$$"
docker run -d --rm --name "$name" -e POSTGRES_PASSWORD=test -p 127.0.0.1::5432 \
  --tmpfs /var/lib/postgresql postgres:18 -c fsync=off >/dev/null
trap 'docker stop -t 1 "$name" >/dev/null' EXIT INT TERM
port=$(docker port "$name" 5432/tcp | head -1 | sed 's/.*://')
until docker exec "$name" pg_isready -q -U postgres -h 127.0.0.1; do sleep 0.3; done
DATABASE_URL="postgres://postgres:test@127.0.0.1:$port/postgres" "$@"
