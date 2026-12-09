#!/usr/bin/env sh
set -eu

# Automated PostgreSQL backup for docker-compose.prod.yml
# Usage: ./infra/scripts/backup-postgres.sh [output_dir]

BACKUP_DIR="${1:-./backups}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_FILE="${BACKUP_DIR}/ekp_postgres_${TIMESTAMP}.sql.gz"

mkdir -p "${BACKUP_DIR}"

: "${POSTGRES_USER:?POSTGRES_USER must be set}"
: "${POSTGRES_DB:?POSTGRES_DB must be set}"

docker compose -f infra/docker-compose.prod.yml exec -T postgres \
  pg_dump -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" --no-owner --no-acl \
  | gzip -c > "${OUT_FILE}"

echo "Backup written: ${OUT_FILE}"
