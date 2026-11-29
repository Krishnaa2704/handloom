<#
  Starts the backend and frontend in their own windows (with hot reload).
  Run from the project root:   powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1
  Add -NoDocker to also start the Firebase Auth emulator with npm instead of Docker.
#>
param([switch]$NoDocker)
$root = Split-Path -Parent $PSScriptRoot

if ($NoDocker) {
  Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root\firebase'; npm.cmd start"
  Start-Sleep -Seconds 8
} else {
  Set-Location $root
  docker compose up -d db firebase
  Start-Sleep -Seconds 3
}

Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root\backend'; .\venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000"
Start-Sleep -Seconds 4
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root\frontend'; npm.cmd run dev"

Write-Host ""
Write-Host "Store:          http://localhost:3000" -ForegroundColor Green
Write-Host "Staff console:  http://localhost:3000/admin" -ForegroundColor Green
Write-Host "API docs:       http://localhost:8000/docs" -ForegroundColor Green
Write-Host "Admin  login:   admin@handlooms.local / Admin@12345 (sets up SMS two-step on first sign-in)"
Write-Host "Worker login:   weaver@handlooms.local / Worker@12345"
