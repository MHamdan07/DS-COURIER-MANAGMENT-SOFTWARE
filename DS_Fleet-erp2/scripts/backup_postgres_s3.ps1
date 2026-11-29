<#
.SYNOPSIS
    Momentum Courier ERP — Automated PostgreSQL Daily Backup to AWS S3 (Windows).

.DESCRIPTION
    Dumps the PostgreSQL database with pg_dump, compresses to .gz, optionally
    encrypts with GPG (AES-256) if GPG_PASSPHRASE is set, uploads to AWS S3
    with STANDARD_IA storage class, and cleans up local temporary files.
#>

$ErrorActionPreference = "Stop"

$PGHOST = if ($env:PGHOST) { $env:PGHOST } else { "localhost" }
$PGPORT = if ($env:PGPORT) { $env:PGPORT } else { "5432" }
$PGUSER = if ($env:PGUSER) { $env:PGUSER } else { "postgres" }
$PGDATABASE = if ($env:PGDATABASE) { $env:PGDATABASE } else { "momentum_dev" }
$S3_BUCKET = if ($env:S3_BUCKET) { $env:S3_BUCKET } else { "s3://your-company-courier-backups" }
$BACKUP_DIR = if ($env:BACKUP_DIR) { $env:BACKUP_DIR } else { Join-Path $env:TEMP "pg_backups" }

if (-not $env:PGPASSWORD) {
    throw "PGPASSWORD environment variable is required."
}

foreach ($cmd in @("pg_dump", "aws")) {
    if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) {
        throw "$cmd not found in PATH."
    }
}

New-Item -ItemType Directory -Path $BACKUP_DIR -Force | Out-Null

$timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$baseName = "momentum_courier_$timestamp"
$sqlFile = Join-Path $BACKUP_DIR "$baseName.sql"
$gzFile = "$sqlFile.gz"
$uploadFile = $gzFile
$s3Key = "courier-backups/$baseName.sql.gz"

Write-Host "[*] Starting PostgreSQL backup for $PGDATABASE..."
& pg_dump --host="$PGHOST" --port="$PGPORT" --username="$PGUSER" --no-password --format=plain --no-owner --no-acl --file="$sqlFile" "$PGDATABASE"
if ($LASTEXITCODE -ne 0) { throw "pg_dump failed with exit code $LASTEXITCODE" }

# Compress with .NET GZipStream (no external gzip binary required on Windows)
$inStream = [System.IO.File]::OpenRead($sqlFile)
$outStream = [System.IO.File]::Create($gzFile)
$gzipStream = New-Object System.IO.Compression.GZipStream($outStream, [System.IO.Compression.CompressionMode]::Compress)
try {
    $inStream.CopyTo($gzipStream)
} finally {
    $gzipStream.Dispose()
    $outStream.Dispose()
    $inStream.Dispose()
}
Remove-Item -Force $sqlFile

if ($env:GPG_PASSPHRASE) {
    if (-not (Get-Command "gpg" -ErrorAction SilentlyContinue)) {
        throw "GPG_PASSPHRASE is set, but gpg was not found in PATH."
    }
    $encFile = "$gzFile.gpg"
    $env:GPG_PASSPHRASE | & gpg --batch --yes --passphrase-fd 0 --symmetric --cipher-algo AES256 --output "$encFile" "$gzFile"
    if ($LASTEXITCODE -ne 0) { throw "gpg encryption failed with exit code $LASTEXITCODE" }
    Remove-Item -Force $gzFile
    $uploadFile = $encFile
    $s3Key = "$s3Key.gpg"
}

Write-Host "[*] Uploading to $S3_BUCKET/$s3Key..."
& aws s3 cp "$uploadFile" "$S3_BUCKET/$s3Key" --storage-class STANDARD_IA
if ($LASTEXITCODE -ne 0) { throw "aws s3 cp failed with exit code $LASTEXITCODE" }

Remove-Item -Force $uploadFile
Write-Host "[+] Backup completed and synced to S3: $S3_BUCKET/$s3Key"
