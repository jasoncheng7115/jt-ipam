#!/usr/bin/env bash
# Runs once, when the database volume is created (docker-entrypoint-initdb.d): the application gets an account of its
# own that owns the database but is not a superuser. An .env from before 1.0.44 uses one account for both.
set -euo pipefail
[[ "$APP_DB_USER" == "$POSTGRES_USER" ]] && exit 0
psql -v ON_ERROR_STOP=1 -v app="$APP_DB_USER" -v pw="$APP_DB_PASSWORD" -v db="$POSTGRES_DB" \
     --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
CREATE ROLE :"app" LOGIN PASSWORD :'pw' NOSUPERUSER NOCREATEDB NOCREATEROLE;
ALTER DATABASE :"db" OWNER TO :"app";
GRANT ALL ON SCHEMA public TO :"app";
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS citext;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE EXTENSION IF NOT EXISTS vector;
SQL
