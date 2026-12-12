# One-time setup: Python venv for the transcriber and npm packages for the web client.
# Run from the repo root:  powershell -ExecutionPolicy Bypass -File scripts/setup.ps1
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot

Write-Host '== Transcriber (Python 3.11)'
Push-Location "$root/transcriber"
if (-not (Test-Path .venv)) { python -m venv .venv }
& .venv/Scripts/python -m pip install --upgrade pip --quiet
& .venv/Scripts/python -m pip install -r requirements.txt --quiet
Pop-Location

Write-Host '== Web client'
Push-Location "$root/web"
npm install
Pop-Location

Write-Host '== API'
dotnet restore "$root/api/Hackstage.sln"

Write-Host 'Done. Start everything with scripts/dev.ps1'
