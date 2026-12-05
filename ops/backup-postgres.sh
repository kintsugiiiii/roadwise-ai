#!/usr/bin/env bash
set -euo pipefail

: "${DATABASE_URL:?DATABASE_URL is required}"
BACKUP_DIR="${BACKUP_DIR:-./backups}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
mkdir -p "$BACKUP_DIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUTPUT="$BACKUP_DIR/roadwise-$STAMP.dump"

pg_dump "$DATABASE_URL" --format=custom --file="$OUTPUT"
pg_restore --list "$OUTPUT" >/dev/null
find "$BACKUP_DIR" -type f -name 'roadwise-*.dump' -mtime "+$RETENTION_DAYS" -delete
echo "created $OUTPUT"
