#!/usr/bin/env bash
# Online SQLite backup with integrity verification and 30-day retention.
# Usage: scripts/backup.sh [db_path] [destination_dir]
set -euo pipefail

DB="${1:-data/dietmixer.db}"
DEST="${2:-backups}"

if [ ! -f "$DB" ]; then
  echo "Database not found: $DB" >&2
  exit 1
fi

mkdir -p "$DEST"
STAMP="$(date +%F-%H%M%S)"
OUT="$DEST/dietmixer-$STAMP.db"

# .backup is safe while the app is running (SQLite online backup).
sqlite3 "$DB" ".backup '$OUT'"

CHECK="$(sqlite3 "$OUT" 'PRAGMA integrity_check;')"
if [ "$CHECK" != "ok" ]; then
  echo "Backup failed integrity check: $CHECK" >&2
  rm -f "$OUT"
  exit 1
fi

echo "Backup verified: $OUT"
find "$DEST" -name 'dietmixer-*.db' -type f -mtime +30 -print -delete
