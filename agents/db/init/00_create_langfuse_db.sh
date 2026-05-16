#!/usr/bin/env bash
# Postgres entrypoint init: create the langfuse database alongside the
# hackathon database. Langfuse v2 will create its own schema on first boot.
set -e
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    CREATE DATABASE langfuse;
EOSQL
