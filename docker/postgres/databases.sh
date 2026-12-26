#!/bin/sh
# One Postgres instance holds all state. Temporal keeps its search index in a database of its own.
set -eu
for name in datenstrecke temporal temporal_visibility mlflow; do
  psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -c "CREATE DATABASE $name"
done
