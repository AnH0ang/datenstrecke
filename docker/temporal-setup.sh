#!/bin/sh
# Creates or updates Temporal's tables. It runs before every start and changes nothing the second time.
set -eu
schema=/etc/temporal/schema/postgresql/v12
tool() { temporal-sql-tool --plugin postgres12 --ep postgres -p 5432 -u "$POSTGRES_USER" --pw "$POSTGRES_PASSWORD" "$@"; }
for pair in "temporal temporal" "temporal_visibility visibility"; do
  set -- $pair
  tool --db "$1" setup-schema -v 0.0 2>/dev/null || true
  tool --db "$1" update-schema -d "$schema/$2/versioned"
done
