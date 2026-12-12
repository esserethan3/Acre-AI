<#
    Back up everything needed to start the Texas Mineral Desk on a new machine.

    What goes to the drive (default D:\MineralDesk_Backup_<date>):
      code\db            the app, loaders, clerk + pipeline code, schema, .env  (no caches)
      code\scripts       converters / builders
      code\ocr_pre1993   Docker OCR kit
      code\project_docs, code\docs, and the small loose files at the project root
      database\permian.dump   full pg_dump of the database (custom format, compressed)
      ONBOARDING.md, RESTORE.txt, backup_log.txt

    NOT copied: data\raw, data\processed, output\ and the county clerk drives. The database
    already holds what was loaded from them; copy them separately if you need to re-run extracts.

    Usage (PowerShell, Docker Desktop running, app may stay up):
        powershell -ExecutionPolicy Bypass -File "C:\Users\<you>\OneDrive\Desktop\Texas GLO Project\db\backup_to_drive.ps1"
        ... -Drive E:        (another drive)
        ... -SkipDatabase    (code only)
#>
param(
    [string]$Drive = "D:",
    [switch]$SkipDatabase
)
# Continue, not Stop: Windows PowerShell turns a native command's stderr into a terminating error under Stop.
# Every step checks $LASTEXITCODE or uses -ErrorAction Stop itself.
$ErrorActionPreference = "Continue"

$db   = if ($PSScriptRoot) { $PSScriptRoot } else { (Get-Location).Path }
$proj = Split-Path -Parent $db
$dest = Join-Path ($Drive.TrimEnd('\') + '\') ("MineralDesk_Backup_" + (Get-Date -Format "yyyyMMdd_HHmm"))
$log  = Join-Path $dest "backup_log.txt"

function Note($m) {
    $line = "{0}  {1}" -f (Get-Date -Format "HH:mm:ss"), $m
    Write-Host $line -ForegroundColor Cyan
    Add-Content -Path $log -Value $line
}
function Fail($m) { Write-Host $m -ForegroundColor Red; Read-Host "Enter to close"; exit 1 }

# ---------------------------------------------------------------- checks
if (-not (Test-Path ($Drive.TrimEnd('\') + '\'))) { Fail "Drive $Drive not found. Plug it in, or pass -Drive X:" }
$free = (Get-PSDrive ($Drive.TrimEnd(':\'))).Free
$needGB = if ($SkipDatabase) { 5 } else { 40 }
if ($free -lt $needGB * 1GB) { Fail ("Only {0:N1} GB free on {1}; need about {2} GB." -f ($free/1GB), $Drive, $needGB) }

if (-not $SkipDatabase) {
    docker info *> $null
    if ($LASTEXITCODE -ne 0) { Fail "Docker Desktop is not running. Start it (or run restart_app.bat), then run this again." }
    docker exec permian-db pg_isready -U permian -d permian *> $null
    if ($LASTEXITCODE -ne 0) { Fail "The database container (permian-db) is not up. Run db\restart_app.bat first." }
}

New-Item -ItemType Directory -Path $dest -Force -ErrorAction Stop | Out-Null
Note ("Backup to {0}  ({1:N1} GB free)" -f $dest, ($free/1GB))

# ---------------------------------------------------------------- 1. code
# robocopy exit codes 0-7 are success; 8+ is a failure.
$xd = @("__pycache__", ".venv", "venv", "node_modules", "_q", "_scratch", ".pytest_cache")
function Copy-Tree($name) {
    $src = Join-Path $proj $name
    if (-not (Test-Path $src)) { Note "skip $name (not found)"; return }
    $dst = Join-Path $dest ("code\" + $name)
    Note "copying $name ..."
    robocopy $src $dst /E /R:2 /W:2 /NP /NFL /NDL /XD $xd /LOG+:$log | Out-Null
    if ($LASTEXITCODE -ge 8) { Fail "robocopy failed on $name (code $LASTEXITCODE); see $log" }
}
foreach ($t in @("db", "scripts", "ocr_pre1993", "project_docs", "docs")) { Copy-Tree $t }

# loose files at the project root (scripts, notes) -- top level only, nothing over 50 MB
Note "copying loose files at the project root ..."
robocopy $proj (Join-Path $dest "code") /LEV:1 /MAX:52428800 /R:2 /W:2 /NP /NFL /NDL /XF desktop.ini /LOG+:$log | Out-Null
if ($LASTEXITCODE -ge 8) { Fail "robocopy failed on the project root (code $LASTEXITCODE); see $log" }

if (Test-Path (Join-Path $db "ONBOARDING.md")) { Copy-Item (Join-Path $db "ONBOARDING.md") $dest }

# ---------------------------------------------------------------- 2. database
if (-not $SkipDatabase) {
    $dbDir = Join-Path $dest "database"
    New-Item -ItemType Directory -Path $dbDir -Force -ErrorAction Stop | Out-Null
    Note "exporting the database (pg_dump, ~20-40 min for ~25 GB) ..."
    docker exec permian-db sh -c "rm -f /tmp/permian.dump && pg_dump -U permian -d permian -Fc -Z 6 -f /tmp/permian.dump"
    if ($LASTEXITCODE -ne 0) { Fail "pg_dump failed." }

    Note "checking the dump is readable ..."
    $entries = docker exec permian-db pg_restore -l /tmp/permian.dump
    if ($LASTEXITCODE -ne 0) { Fail "pg_restore could not read the dump." }
    $tables = ($entries | Select-String " TABLE DATA ").Count
    Note "dump lists $($entries.Count) entries, $tables tables with data"

    Note "copying the dump to the drive ..."
    docker cp permian-db:/tmp/permian.dump (Join-Path $dbDir "permian.dump")
    if ($LASTEXITCODE -ne 0) { Fail "docker cp failed." }
    docker exec permian-db rm -f /tmp/permian.dump | Out-Null

    $size = (Get-Item (Join-Path $dbDir "permian.dump")).Length
    $sizes = docker exec permian-db psql -U permian -d permian -At -c "select pg_size_pretty(pg_database_size('permian')), (select count(*) from information_schema.tables where table_schema='public')"
    Note ("dump is {0:N2} GB; live database: {1}" -f ($size/1GB), $sizes)
    Note "hashing the dump ..."
    $hash = (Get-FileHash (Join-Path $dbDir "permian.dump") -Algorithm SHA256).Hash
    Set-Content (Join-Path $dbDir "permian.dump.sha256") "$hash  permian.dump"
    Note "SHA256 $hash"
}

# ---------------------------------------------------------------- 3. restore notes
@"
Texas Mineral Desk backup  --  $(Get-Date -Format "yyyy-MM-dd HH:mm")  from $env:COMPUTERNAME
Full guide: ONBOARDING.md

ON THE NEW MACHINE
 1. Install Docker Desktop and Python 3.12+.
 2. Copy code\* to the project folder you want, e.g. C:\MineralDesk\  (keep db, scripts, ocr_pre1993 side by side).
 3. Check db\.env (database password, ANTHROPIC_API_KEY). It is the old machine's copy.
 4. In PowerShell, from the db folder:
      python -m pip install -r requirements.txt
      python -m pip install openpyxl reportlab pyyaml
      docker compose up -d db
 5. Restore the database (30-90 min):
      docker cp <drive>\$(Split-Path $dest -Leaf)\database\permian.dump permian-db:/tmp/permian.dump
      docker exec permian-db pg_restore -U permian -d permian -j 4 --no-owner /tmp/permian.dump
      (a few "already exists" errors for the PostGIS extensions are normal and harmless)
      docker exec permian-db psql -U permian -d permian -c "ANALYZE;"
      docker exec permian-db rm /tmp/permian.dump
 6. Start the app: restart_app.bat  ->  http://localhost:8000/app/
 7. Plug in the county clerk drives (E:\Winkler etc.) or set CLERK_ROOT_<fips> in .env.

Check the dump copied cleanly:  Get-FileHash database\permian.dump  (compare with permian.dump.sha256)
"@ | Set-Content (Join-Path $dest "RESTORE.txt")

$total = (Get-ChildItem $dest -Recurse -File | Measure-Object Length -Sum).Sum
Note ("DONE. {0:N2} GB written to {1}" -f ($total/1GB), $dest)
Write-Host ""
Write-Host "Backup complete: $dest" -ForegroundColor Green
Write-Host "NOTE: code\db\.env holds the database password and API key -- keep the drive safe." -ForegroundColor Yellow
Read-Host "Enter to close"
