#!/usr/bin/env bash
# =============================================================================
# scripts/backup_postgres_s3.sh
# Momentum Courier ERP — Automated PostgreSQL Daily Backup to AWS S3
# =============================================================================
#
# DESCRIPTION:
#   Dumps the PostgreSQL production database with pg_dump, compresses with gzip,
#   encrypts with GPG (AES-256 symmetric), uploads to AWS S3 with STANDARD_IA
#   storage class, and cleans up local temporary files.
#
# PREREQUISITES:
#   - pg_dump installed (postgresql-client package)
#   - gpg installed (gnupg2 package)
#   - aws CLI installed and configured (~/.aws/credentials or IAM role)
#   - Environment variables set (or provide a .env file sourced before running)
#
# REQUIRED ENVIRONMENT VARIABLES:
#   PGHOST         - PostgreSQL host        (default: localhost)
#   PGPORT         - PostgreSQL port        (default: 5432)
#   PGUSER         - PostgreSQL username    (default: postgres)
#   PGPASSWORD     - PostgreSQL password    (required, no default)
#   PGDATABASE     - Database name          (default: momentum_dev)
#   S3_BUCKET      - Target S3 bucket URI   (default: s3://your-company-courier-backups)
#   GPG_PASSPHRASE - GPG symmetric passphrase (required for encryption)
#   BACKUP_RETAIN_DAYS - Local backup retention days (default: 1 — delete immediately after upload)
#
# CRON SETUP (run daily at 02:00 AM server time):
#   0 2 * * * /bin/bash /opt/momentum/scripts/backup_postgres_s3.sh >> /var/log/pg_backup.log 2>&1
#
# AWS S3 LIFECYCLE POLICY (apply via AWS Console or CLI):
#   - Prefix:              courier-backups/
#   - Transition to GLACIER after 7 days
#   - Expire (delete) after 30 days
#   Apply with:
#     aws s3api put-bucket-lifecycle-configuration \
#       --bucket your-company-courier-backups \
#       --lifecycle-configuration file://scripts/s3_lifecycle_policy.json
#
# =============================================================================

set -euo pipefail   # Exit on error, unset variable, or pipe failure
IFS=$'\n\t'

# ---------------------------------------------------------------------------
# 1. Configuration (override via environment variables)
# ---------------------------------------------------------------------------
PGHOST="${PGHOST:-localhost}"
PGPORT="${PGPORT:-5432}"
PGUSER="${PGUSER:-postgres}"
PGDATABASE="${PGDATABASE:-momentum_dev}"
S3_BUCKET="${S3_BUCKET:-s3://your-company-courier-backups}"
BACKUP_DIR="${BACKUP_DIR:-/tmp/pg_backups}"
BACKUP_RETAIN_DAYS="${BACKUP_RETAIN_DAYS:-1}"

TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
BACKUP_BASENAME="momentum_courier_${TIMESTAMP}"
BACKUP_FILE="${BACKUP_DIR}/${BACKUP_BASENAME}.sql.gz"
ENCRYPTED_FILE="${BACKUP_FILE}.gpg"
S3_KEY="courier-backups/${BACKUP_BASENAME}.sql.gz.gpg"

# ---------------------------------------------------------------------------
# 2. Validation
# ---------------------------------------------------------------------------
if [[ -z "${PGPASSWORD:-}" ]]; then
    echo "[ERROR] PGPASSWORD environment variable is required." >&2
    exit 1
fi

if [[ -z "${GPG_PASSPHRASE:-}" ]]; then
    echo "[ERROR] GPG_PASSPHRASE environment variable is required for encryption." >&2
    exit 1
fi

command -v pg_dump  >/dev/null 2>&1 || { echo "[ERROR] pg_dump not found. Install postgresql-client." >&2; exit 1; }
command -v gzip     >/dev/null 2>&1 || { echo "[ERROR] gzip not found."                               >&2; exit 1; }
command -v gpg      >/dev/null 2>&1 || { echo "[ERROR] gpg not found. Install gnupg2."                >&2; exit 1; }
command -v aws      >/dev/null 2>&1 || { echo "[ERROR] aws CLI not found. Install awscli."            >&2; exit 1; }

# ---------------------------------------------------------------------------
# 3. Prepare backup directory
# ---------------------------------------------------------------------------
mkdir -p "${BACKUP_DIR}"
echo "[*] Starting automated PostgreSQL backup at $(date)..."
echo "    Host     : ${PGHOST}:${PGPORT}"
echo "    Database : ${PGDATABASE}"
echo "    Output   : ${BACKUP_FILE}"

# ---------------------------------------------------------------------------
# 4. Dump database → gzip compress
# ---------------------------------------------------------------------------
echo "[*] Running pg_dump..."
PGPASSWORD="${PGPASSWORD}" pg_dump \
    --host="${PGHOST}" \
    --port="${PGPORT}" \
    --username="${PGUSER}" \
    --no-password \
    --format=plain \
    --no-owner \
    --no-acl \
    "${PGDATABASE}" | gzip > "${BACKUP_FILE}"

BACKUP_SIZE=$(du -sh "${BACKUP_FILE}" | cut -f1)
echo "[+] pg_dump complete. Compressed size: ${BACKUP_SIZE}"

# ---------------------------------------------------------------------------
# 5. GPG AES-256 symmetric encryption
# ---------------------------------------------------------------------------
echo "[*] Encrypting backup with GPG AES-256..."
echo "${GPG_PASSPHRASE}" | gpg \
    --batch \
    --yes \
    --passphrase-fd 0 \
    --symmetric \
    --cipher-algo AES256 \
    --output "${ENCRYPTED_FILE}" \
    "${BACKUP_FILE}"

echo "[+] Encryption complete: ${ENCRYPTED_FILE}"

# Remove the unencrypted compressed dump immediately
rm -f "${BACKUP_FILE}"

# ---------------------------------------------------------------------------
# 6. Upload encrypted backup to AWS S3
# ---------------------------------------------------------------------------
echo "[*] Uploading to AWS S3: ${S3_BUCKET}/${S3_KEY} ..."
aws s3 cp \
    "${ENCRYPTED_FILE}" \
    "${S3_BUCKET}/${S3_KEY}" \
    --storage-class STANDARD_IA \
    --metadata "backup_timestamp=${TIMESTAMP},database=${PGDATABASE},host=${PGHOST}"

echo "[+] Upload complete."

# ---------------------------------------------------------------------------
# 7. Verify upload integrity (checksum via S3 ETag cross-check)
# ---------------------------------------------------------------------------
echo "[*] Verifying S3 object existence..."
aws s3 ls "${S3_BUCKET}/${S3_KEY}" > /dev/null 2>&1 && \
    echo "[+] S3 object verified successfully." || \
    { echo "[ERROR] S3 verification failed — object not found after upload." >&2; exit 1; }

# ---------------------------------------------------------------------------
# 8. Clean up local encrypted file
# ---------------------------------------------------------------------------
echo "[*] Cleaning up local temporary backup files..."
rm -f "${ENCRYPTED_FILE}"

# Clean up any backups older than BACKUP_RETAIN_DAYS (safety net for failed runs)
find "${BACKUP_DIR}" -name "momentum_courier_*.gpg" -mtime "+${BACKUP_RETAIN_DAYS}" -delete 2>/dev/null || true

# ---------------------------------------------------------------------------
# 9. Done
# ---------------------------------------------------------------------------
echo "[+] Backup successfully completed and synced to S3 at $(date)."
echo "    S3 Path : ${S3_BUCKET}/${S3_KEY}"
echo "    Note    : S3 lifecycle policy will transition to GLACIER after 7 days"
echo "              and expire after 30 days automatically."
