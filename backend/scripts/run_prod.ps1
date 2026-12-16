# backend/scripts/run_prod.ps1
# Start the backend in PROD mode LOCALLY — for smoke testing.
# NOT for real deployment: on Render, set env vars in the dashboard and
# use the start command defined in Render's settings.
#
# Usage (from backend/):
#   .\scripts\run_prod.ps1

param(
    [int]$Port = 8000
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path ".\app\main.py")) {
    Write-Host "Run this script from the backend/ directory." -ForegroundColor Red
    exit 1
}

$env:ENVIRONMENT = "prod"

Write-Host "Starting backend in PROD mode (LOCAL smoke test)" -ForegroundColor Yellow
Write-Host "  ENVIRONMENT=prod" -ForegroundColor DarkGray
Write-Host "  Requires: real secrets (JWT/QR), Postgres DATABASE_URL, DEBUG=False" -ForegroundColor DarkGray
Write-Host "  If any prod guard fails, the app will refuse to start." -ForegroundColor DarkGray
Write-Host ""

uvicorn app.main:app --host 0.0.0.0 --port $Port