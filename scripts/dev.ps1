# Starts the transcriber, the API and the web client, each in its own window.
# Run from the repo root:  powershell -ExecutionPolicy Bypass -File scripts/dev.ps1
# Close a window (or press Ctrl+C in it) to stop that service.
$root = Split-Path -Parent $PSScriptRoot

Start-Process powershell -WorkingDirectory "$root/transcriber" -ArgumentList '-NoExit', '-Command',
    "`$Host.UI.RawUI.WindowTitle = 'Hackstage transcriber :5090'; `$env:TRANSCRIBER_KEEP_DIR = 'takes/inbox'; .venv/Scripts/python -m uvicorn app:app --host 127.0.0.1 --port 5090"

Start-Process powershell -WorkingDirectory "$root/api" -ArgumentList '-NoExit', '-Command',
    "`$Host.UI.RawUI.WindowTitle = 'Hackstage API :5080'; dotnet run --project Hackstage.Api"

Start-Process powershell -WorkingDirectory "$root/web" -ArgumentList '-NoExit', '-Command',
    "`$Host.UI.RawUI.WindowTitle = 'Hackstage web :5173'; npm run dev"

Write-Host 'Starting… (the transcriber needs ~5 s to load and warm up)'
Write-Host '  Web:            http://localhost:5173'
Write-Host '  API test page:  http://localhost:5080/scalar'
