# Martin pre-1993 leases (handwritten-index leases on tracts, lease_target priority 4; schema/056_old_lease_target.sql).
# 3,307 already have text from the book OCR; this OCRs the remaining ~1,600 pages ranges, runs the rules engine,
# sends the rest to Claude in one batch (about $45), collects it and re-scores HBP/availability.
# Progress: pipeline\logs\run_all_status.txt (lines tagged [48317 old leases]).
$ErrorActionPreference = "Continue"
$DB = Split-Path $PSScriptRoot -Parent
$ROOT = Split-Path $DB -Parent
$KIT = Join-Path $ROOT "ocr_pre1993"
$LGS = Join-Path $ROOT "data\raw\LGS"
$LOGS = Join-Path $PSScriptRoot "logs"
$STATUS = Join-Path $LOGS "run_all_status.txt"
$LOG = Join-Path $LOGS ("old_leases_48317_{0}.log" -f (Get-Date -Format yyyyMMdd_HHmmss))
function Note($m) { $line = "{0}  [48317 old leases] {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $m; Add-Content $STATUS $line; Write-Host $line -ForegroundColor Cyan }
function Py([string[]]$argv) { & python @argv *>> $LOG; return $LASTEXITCODE }
Set-Location $DB
$LOCK = Join-Path $LOGS "old_leases_48317.lock"
try { $lockFs = [System.IO.File]::Open($LOCK, 'OpenOrCreate', 'ReadWrite', 'None') }
catch { Write-Host "Already running in another window." -ForegroundColor Yellow; exit 0 }

Note "START lease OCR for pre-1993 leases (3 workers, alongside the other jobs)"
docker rm -f lgs-lease-ocr-48317 *>> $LOG
& docker run --rm --name lgs-lease-ocr-48317 -e WORKERS=3 -e COUNTY=48317 -e MAX_PRIORITY=4 -e "ROOTS=48317=/lgs" `
    -v "${LGS}:/lgs:ro" lgs-ocr python /app/ocr_leases.py *>> $LOG
Note "lease OCR finished exit=$LASTEXITCODE"
Note "rules engine"
Py @("-m","pipeline","48317","run","--only","lease_rules") | Out-Null
Note "Claude batch (priority 4 only)"
Py @("-m","pipeline.lease_batch","48317","submit","--min-priority","4","--max-priority","4","--force-scope") | Out-Null
Py @("-m","pipeline.lease_batch","48317","collect","--wait") | Out-Null
Note "re-score"
$rc = Py @("-m","pipeline","48317","run","--from","lease_verdict")
$cov = (& python -m pipeline 48317 coverage) 2>&1 | Select-Object -Last 1
Note "DONE exit=$rc coverage: $cov"
