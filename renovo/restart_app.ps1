# Restart the Permian Mineral Desk: database containers + the API/web server.
#   Right-click > Run with PowerShell, or double-click restart_app.bat
#   Add -Reload to have the API restart itself whenever a .py file changes.
param([switch]$Reload, [int]$Port = 8000)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "1/4  Stopping the API on port $Port ..." -ForegroundColor Cyan
$pids = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
        Select-Object -ExpandProperty OwningProcess -Unique
foreach ($p in $pids) {
    # uvicorn --reload runs a parent and a child; stop the whole tree
    Get-CimInstance Win32_Process -Filter "ParentProcessId=$p" -ErrorAction SilentlyContinue |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Stop-Process -Id $p -Force -ErrorAction SilentlyContinue
}
Start-Sleep -Seconds 1

Write-Host "2/4  Starting the database (permian-db) and query runner (permian-dbq) ..." -ForegroundColor Cyan
docker info *> $null
if ($LASTEXITCODE -ne 0) { Write-Host "Docker Desktop is not running. Start it, then run this again." -ForegroundColor Red; Read-Host "Enter to close"; exit 1 }
docker compose up -d db dbq
if ($LASTEXITCODE -ne 0) { Write-Host "docker compose failed." -ForegroundColor Red; Read-Host "Enter to close"; exit 1 }

Write-Host "3/4  Waiting for the database to be ready ..." -ForegroundColor Cyan
$ok = $false
for ($i = 0; $i -lt 60; $i++) {
    docker exec permian-db pg_isready -U permian -d permian *> $null
    if ($LASTEXITCODE -eq 0) { $ok = $true; break }
    Start-Sleep -Seconds 2
}
if (-not $ok) { Write-Host "Database did not come up in 2 minutes. Check: docker compose logs db" -ForegroundColor Red; Read-Host "Enter to close"; exit 1 }

Write-Host "4/4  Starting the API in a new window ..." -ForegroundColor Cyan
$py = if (Test-Path ".venv\Scripts\python.exe") { ".venv\Scripts\python.exe" } else { "python" }
$uvArgs = "-m uvicorn api.main:app --port $Port"
if ($Reload) { $uvArgs += " --reload --reload-dir api" }
Start-Process powershell -WorkingDirectory $PSScriptRoot -ArgumentList "-NoExit", "-Command",
    "`$host.UI.RawUI.WindowTitle = 'Permian API :$Port'; & '$py' $uvArgs"

# wait for the API to answer, then open the apps
for ($i = 0; $i -lt 30; $i++) {
    try { Invoke-RestMethod "http://localhost:$Port/healthz" -TimeoutSec 2 *> $null; break } catch { Start-Sleep -Seconds 1 }
}
Write-Host ""
Write-Host "Running." -ForegroundColor Green
Write-Host "  Subscriber app : http://localhost:$Port/app/"
Write-Host "  Analyst map    : http://localhost:$Port/"
Write-Host "Press Ctrl+F5 in the browser so it picks up the new page files."
Start-Process "http://localhost:$Port/app/"
