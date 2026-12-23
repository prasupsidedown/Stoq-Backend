#!/bin/sh
set -eu
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f /opt/stoq/db-init.sql
psql -v ON_ERROR_STOP=1 -v pw="$AUTH_DB_PASSWORD" -U "$POSTGRES_USER" -d "$POSTGRES_DB" <<'SQL'
alter role supabase_auth_admin with password :'pw';
SQL
