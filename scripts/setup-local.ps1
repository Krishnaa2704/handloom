<#
  One-time setup for local development on Windows.
  Run from the project root:   powershell -ExecutionPolicy Bypass -File scripts\setup-local.ps1
  Add -NoDocker if PostgreSQL is installed locally and you don't want to use Docker.
#>
param([switch]$NoDocker)
$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }
function Check($what) {
  if ($LASTEXITCODE -ne 0) { Write-Host "$what failed (exit code $LASTEXITCODE). Fix the error above and rerun." -ForegroundColor Red; exit 1 }
}
function Need($cmd, $hint) {
  if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) { Write-Host "$cmd was not found. $hint" -ForegroundColor Red; exit 1 }
}

Need python "Install Python 3.11+ from python.org and tick 'Add to PATH'."
Need node "Install Node.js 20+ from nodejs.org."
Need npm.cmd "Install Node.js 20+ from nodejs.org."

if (-not $NoDocker) {
  Need docker "Install Docker Desktop, or rerun with -NoDocker."
  Step "Starting PostgreSQL and the Firebase Auth emulator in Docker"
  docker compose up -d --build db firebase
  Check "docker compose"
  Write-Host "Waiting for the database..."
  for ($i = 0; $i -lt 30; $i++) {
    docker exec handlooms_db pg_isready -U postgres -d handlooms | Out-Null
    if ($LASTEXITCODE -eq 0) { break }
    Start-Sleep -Seconds 2
  }
  $exists = docker exec handlooms_db psql -U postgres -tAc "SELECT 1 FROM pg_database WHERE datname='handlooms_test'"
  if ("$exists".Trim() -ne "1") { docker exec handlooms_db psql -U postgres -c "CREATE DATABASE handlooms_test;" | Out-Null }
} else {
  Step "Installing the Firebase Auth emulator (runs with npm, no Java needed)"
  Push-Location firebase; npm.cmd install --no-audit --no-fund; Check "npm install (firebase)"; Pop-Location
  Write-Host "Make sure PostgreSQL is running with databases 'handlooms' and 'handlooms_test' (user postgres / postgres)." -ForegroundColor Yellow
}

Step "Creating the Python virtual environment"
Push-Location backend
if (-not (Test-Path venv)) { python -m venv venv }
& .\venv\Scripts\python.exe -m pip install --upgrade pip | Out-Null
& .\venv\Scripts\python.exe -m pip install -r requirements.txt
Check "pip install"
if (-not (Test-Path .env)) { Copy-Item .env.example .env }

Step "Applying database migrations"
& .\venv\Scripts\python.exe -m alembic upgrade head
Check "alembic upgrade (is PostgreSQL running?)"

Step "Loading sample sarees (skipped if the catalogue already has products)"
& .\venv\Scripts\python.exe -m app.seed
Check "sample data"
Pop-Location

Step "Installing frontend packages"
Push-Location frontend
if (-not (Test-Path .env.local)) { Copy-Item .env.example .env.local }
npm.cmd install --no-audit --no-fund
Check "npm install (frontend)"
Pop-Location

Write-Host "`nSetup complete. Start everything with:  powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1" -ForegroundColor Green
