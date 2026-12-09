#!/usr/bin/env sh
set -eu

# Restore PostgreSQL dump into docker-compose.prod.yml
# Usage: ./infra/scripts/restore-postgres.sh <backup_file.sql.gz>

if [ "$#" -lt 1 ]; then
  echo "Usage: $0 <backup_file.sql.gz>" >&2
  exit 1
fi

BACKUP_FILE="$1"
if [ ! -f "${BACKUP_FILE}" ]; then
  echo "Backup file not found: ${BACKUP_FILE}" >&2
  exit 1
fi

: "${POSTGRES_USER:?POSTGRES_USER must be set}"
: "${POSTGRES_DB:?POSTGRES_DB must be set}"

gunzip -c "${BACKUP_FILE}" | docker compose -f infra/docker-compose.prod.yml exec -T postgres \
  psql -v ON_ERROR_STOP=1 -U "${POSTGRES_USER}" -d "${POSTGRES_DB}"

echo "Restore completed from: ${BACKUP_FILE}"
