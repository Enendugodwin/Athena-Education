# ATHENA local stack bootstrap (Windows, no Docker, no administrator rights)
#
# This script documents exactly how the development environment used for this
# repository was built. It downloads portable binaries into C:\Users\<you>\athena-stack
# and runs them as ordinary user processes. Nothing is installed system-wide.
#
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\setup-local.ps1
#
# If you have Docker, prefer `docker compose up -d db redis` instead.

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$Stack = Join-Path $env:USERPROFILE "athena-stack"
New-Item -ItemType Directory -Force -Path $Stack | Out-Null

$PgVersion = "17.12-2"
$RedisVersion = "8.12.0"

# ---------------------------------------------------------------- PostgreSQL
$pgZip = Join-Path $Stack "pg.zip"
$pgRoot = Join-Path $Stack "pgsql"
if (-not (Test-Path (Join-Path $pgRoot "bin\initdb.exe"))) {
  Write-Host "Downloading PostgreSQL $PgVersion binaries..."
  Invoke-WebRequest -Uri "https://get.enterprisedb.com/postgresql/postgresql-$PgVersion-windows-x64-binaries.zip" -OutFile $pgZip -UseBasicParsing
  Expand-Archive -Path $pgZip -DestinationPath $Stack -Force
}
if (-not (Test-Path (Join-Path $pgRoot "share\postgres.bki"))) {
  Write-Host "Completing extraction (the share directory is large)..."
  Add-Type -AssemblyName System.IO.Compression.FileSystem
  $zip = [System.IO.Compression.ZipFile]::OpenRead($pgZip)
  foreach ($entry in $zip.Entries) {
    if ($entry.FullName -like "pgsql/share/*" -and $entry.Name -ne "") {
      $dest = Join-Path $Stack $entry.FullName.Replace("/", "\")
      $dir = Split-Path $dest -Parent
      if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
      [System.IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $dest, $true)
    }
  }
  $zip.Dispose()
}

$Data = Join-Path $Stack "pgdata"
if (-not (Test-Path (Join-Path $Data "PG_VERSION"))) {
  $pwFile = Join-Path $Stack "pw.txt"
  Set-Content -Path $pwFile -Value "athena_pw" -NoNewline
  & "$pgRoot\bin\initdb.exe" -D $Data -U athena --pwfile=$pwFile --encoding=UTF8 --locale=C --auth-local=scram-sha-256 --auth-host=scram-sha-256 | Out-Null
}

& "$pgRoot\bin\pg_isready.exe" -h localhost -p 5432 | Out-Null
if ($LASTEXITCODE -ne 0) {
  Write-Host "Starting PostgreSQL..."
  Start-Process -FilePath "$pgRoot\bin\pg_ctl.exe" `
    -ArgumentList "-D", "`"$Data`"", "-l", "`"$Stack\pg.log`"", "-o", "`"-p 5432 -c listen_addresses=localhost`"", "start" `
    -WindowStyle Hidden | Out-Null
  Start-Sleep -Seconds 5
}

$env:PGPASSWORD = "athena_pw"
$psql = "$pgRoot\bin\psql.exe"

& $psql -h localhost -U athena -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='athena'" | Out-Null
$exists = (& $psql -h localhost -U athena -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='athena'").Trim()
if ($exists -ne "1") {
  & $psql -h localhost -U athena -d postgres -c "CREATE DATABASE athena OWNER athena ENCODING 'UTF8'" | Out-Null
}
$roleExists = (& $psql -h localhost -U athena -d postgres -tAc "SELECT 1 FROM pg_roles WHERE rolname='athena_app'").Trim()
if ($roleExists -ne "1") {
  & $psql -h localhost -U athena -d postgres -c "CREATE ROLE athena_app LOGIN PASSWORD 'athena_app_pw' NOSUPERUSER NOCREATEDB NOCREATEROLE" | Out-Null
}

# --------------------------------------------------------------------- Redis
$redisDir = Join-Path $Stack "redis8\Redis-$RedisVersion-Windows-x64-msys2"
if (-not (Test-Path (Join-Path $redisDir "redis-server.exe"))) {
  Write-Host "Downloading Redis $RedisVersion for Windows..."
  $redisZip = Join-Path $Stack "redis8.zip"
  Invoke-WebRequest -Uri "https://github.com/redis-windows/redis-windows/releases/download/$RedisVersion/Redis-$RedisVersion-Windows-x64-msys2.zip" -OutFile $redisZip -UseBasicParsing
  Expand-Archive -Path $redisZip -DestinationPath (Join-Path $Stack "redis8") -Force
}
& (Join-Path $redisDir "redis-cli.exe") -p 6379 ping 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
  Write-Host "Starting Redis..."
  Start-Process -FilePath (Join-Path $redisDir "redis-server.exe") `
    -ArgumentList "--port", "6379", "--bind", "127.0.0.1", "--save", '""', "--appendonly", "no", "--maxmemory", "256mb" `
    -WorkingDirectory $redisDir -WindowStyle Hidden | Out-Null
  Start-Sleep -Seconds 3
}

Write-Host ""
Write-Host "Infrastructure ready."
Write-Host "  PostgreSQL: localhost:5432  (owner athena / athena_pw, runtime athena_app / athena_app_pw)"
Write-Host "  Redis:      localhost:6379"
Write-Host ""
Write-Host "Next:"
Write-Host "  cd backend; python -m venv .venv; .venv\Scripts\python -m pip install -e `".[dev]`""
Write-Host "  copy .env.example .env   # then set JWT_SECRET"
Write-Host "  .venv\Scripts\alembic upgrade head"
Write-Host "  .venv\Scripts\python -m app.seeds.seed"
Write-Host "  .venv\Scripts\uvicorn app.main:app --port 8000"
Write-Host "  .venv\Scripts\celery -A app.workers.celery_app.celery_app worker --pool=solo -Q athena"
Write-Host "  cd ..\frontend; npm install; npm run dev"
