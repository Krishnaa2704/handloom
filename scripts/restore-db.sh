#!/usr/bin/env bash
# Restore a backup made by scripts/backup-db.sh.
#
#   DATABASE_URL='postgresql://user:pass@host/handlooms_restore' scripts/restore-db.sh <file.dump> [--force]
#
# By default the target must be a NEW, EMPTY database (create it first, e.g. a new
# Neon branch or `createdb handlooms_restore`). The script refuses to restore into
# a database that already has tables unless --force is given; with --force,
# existing objects in the dump are dropped and replaced (--clean --if-exists).
# Check the restored data, then point the API's DATABASE_URL at it.
set -euo pipefail

file=""
force=0
for arg in "$@"; do
  case "$arg" in
    --force) force=1 ;;
    -h|--help) sed -n '2,11p' "$0"; exit 0 ;;
    *) file="$arg" ;;
  esac
done

[[ -n "$file" && -f "$file" ]] || { echo "Usage: DATABASE_URL=... $0 <file.dump> [--force]" >&2; exit 2; }
[[ -n "${DATABASE_URL:-}" ]] || { echo "Set DATABASE_URL to the database to restore INTO." >&2; exit 2; }
for tool in psql pg_restore; do
  command -v "$tool" >/dev/null || { echo "$tool not found: install the PostgreSQL client tools." >&2; exit 2; }
done

url="${DATABASE_URL/postgresql+psycopg2:\/\//postgresql://}"
pg_restore --list "$file" >/dev/null

tables=$(psql "$url" -XAtqc "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'")
if [[ "$tables" != "0" && "$force" != "1" ]]; then
  echo "Refusing to restore: the target database already has $tables table(s)." >&2
  echo "Restore into a new, empty database, or re-run with --force to overwrite it." >&2
  exit 1
fi

clean_opts=()
if [[ "$force" == "1" ]]; then
  echo "--force: existing objects in the target will be dropped and replaced."
  clean_opts=(--clean --if-exists)
fi
# Convert the dump to SQL and apply it in one transaction (all or nothing). Newer pg_restore
# versions emit settings that older servers reject (e.g. PostgreSQL 17 tools add
# "SET transaction_timeout", unknown to a PostgreSQL 16 server), so those lines are dropped.
pg_restore "${clean_opts[@]}" --no-owner --no-privileges --file=- "$file" \
  | grep -v -E '^SET (transaction_timeout) ' \
  | psql "$url" -X -q -v ON_ERROR_STOP=1 --single-transaction >/dev/null
echo "Restore finished. Check it, e.g.: psql \"\$DATABASE_URL\" -c 'SELECT count(*) FROM products'"
