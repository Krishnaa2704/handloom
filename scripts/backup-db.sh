#!/usr/bin/env bash
# Back up the Handlooms database to a local file (PostgreSQL custom format).
#
#   DATABASE_URL='postgresql://user:pass@host/db?sslmode=require' scripts/backup-db.sh [output-dir]
#
# Writes <output-dir>/handlooms-YYYYmmdd-HHMMSS.dump (default output-dir: ./backups).
# Keep the file on your own machine or private storage. NEVER commit it to GitHub:
# it contains customer and business data.
#
# Restore into a NEW database (safe default):
#   DATABASE_URL='postgresql://user:pass@host/handlooms_restore' scripts/restore-db.sh backups/<file>.dump
# See docs/BACKUP_AND_RESTORE.md.
set -euo pipefail

if [[ -z "${DATABASE_URL:-}" ]]; then
  echo "Set DATABASE_URL to the database to back up." >&2
  exit 2
fi
command -v pg_dump >/dev/null || { echo "pg_dump not found: install the PostgreSQL client tools (same major version as the server or newer)." >&2; exit 2; }

# pg_dump speaks libpq URLs, not SQLAlchemy ones.
url="${DATABASE_URL/postgresql+psycopg2:\/\//postgresql://}"
out_dir="${1:-backups}"
mkdir -p "$out_dir"
chmod 700 "$out_dir" 2>/dev/null || true
file="$out_dir/handlooms-$(date -u +%Y%m%d-%H%M%S).dump"

umask 077
pg_dump --format=custom --no-owner --no-privileges --compress=9 --file="$file" "$url"
pg_restore --list "$file" >/dev/null  # sanity check: the archive is readable

echo "Backup written: $file ($(du -h "$file" | cut -f1))"
echo "Restore into a new database with: DATABASE_URL=<new database URL> scripts/restore-db.sh $file"
