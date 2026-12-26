#!/bin/sh
set -eu
if [ ! -f "$PGDATA/PG_VERSION" ]; then
  umask 077
  stage="$(mktemp -d /var/lib/postgresql/data/init.XXXXXXXX)"
  keyfile="$(mktemp)"
  trap 'rm -f "$keyfile"' EXIT
  printf '%s\n' "$POSTGRES_PASSWORD" > "$keyfile"
  initdb -D "$stage" -U "$POSTGRES_USER" --pwfile="$keyfile" --auth-local=trust --auth-host=scram-sha-256 --encoding=UTF8 --locale=C.UTF-8
  rm -f "$keyfile"
  echo 'host all all all scram-sha-256' >> "$stage/pg_hba.conf"
  pg_ctl -D "$stage" -o "-c listen_addresses=''" -w start
  createdb -U "$POSTGRES_USER" "$POSTGRES_DB"
  psql -X --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --set ON_ERROR_STOP=1 \
    --file /docker-entrypoint-initdb.d/01-role.sql
  pg_ctl -D "$stage" -m fast -w stop
  mv "$stage" "$PGDATA"
fi
exec postgres -c listen_addresses='*'
