# backend/scripts/run_local.ps1
# Start the backend in LOCAL mode.
#   ENVIRONMENT=local → loads backend/.env.local (SQLite, DEBUG=True)
#
# Usage (from backend/):
#   .\scripts\run_local.ps1
#   .\scripts\run_local.ps1 -Reload:$false    # no auto-reload
#   .\scripts\run_local.ps1 -Port 8001

param(
    [int]$Port = 8000,
    [bool]$Reload = $true
)

$ErrorActionPreference = "Stop"

# Run from backend/ (where app/ lives)
if (-not (Test-Path ".\app\main.py")) {
    Write-Host "Run this script from the backend/ directory." -ForegroundColor Red
    exit 1
}

if (-not (Test-Path ".\.env.local")) {
    Write-Host "Missing .env.local in backend/. Create it first." -ForegroundColor Red
    exit 1
}

$env:ENVIRONMENT = "local"

Write-Host "Starting backend in LOCAL mode" -ForegroundColor Green
Write-Host "  ENVIRONMENT=local" -ForegroundColor DarkGray
Write-Host "  Config: .env.local" -ForegroundColor DarkGray
Write-Host "  DB: SQLite (v2.db)" -ForegroundColor DarkGray
Write-Host "  Health: http://localhost:$Port/health" -ForegroundColor Cyan
Write-Host "  Docs:   http://localhost:$Port/docs" -ForegroundColor Cyan
Write-Host ""

if ($Reload) {
    uvicorn app.main:app --reload --host 0.0.0.0 --port $Port
} else {
    uvicorn app.main:app --host 0.0.0.0 --port $Port
}