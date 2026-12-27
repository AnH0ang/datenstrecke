#!/bin/sh
# Writes .env from .env.example with random secrets.
set -eu
secret() { od -An -tx1 -N24 /dev/urandom | tr -d ' \n'; }
while IFS= read -r line; do
  case "$line" in
    *=change-me) printf '%s=%s\n' "${line%%=*}" "$(secret)" ;;
    *) printf '%s\n' "$line" ;;
  esac
done < .env.example > .env
chmod 600 .env
echo "Wrote .env. The first administrator and the password are in it."
