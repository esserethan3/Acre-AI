# Unattended lease run for one county whose clerk images live outside data\raw\LGS (e.g. Winkler on the My Passport drive).
#   powershell -File run_county.ps1 -Fips 48495 -ImageRoot "E:\Winkler" [-WaitForMartin]
# Steps: (wait for run_martin_all to finish) -> lease OCR priority 1 -> rules -> Claude batch -> re-score
#        -> lease OCR rest -> rules -> Claude batch -> re-score -> resume the pre-1993 book OCR.
# Progress: pipeline\logs\run_all_status.txt (lines tagged with the county).
param([string]$Fips = "48495", [string]$ImageRoot = "E:\Winkler", [switch]$WaitForMartin, [switch]$NoApi, [int]$MaxPriority = 3)
$ErrorActionPreference = "Continue"
$DB = Split-Path $PSScriptRoot -Parent
$ROOT = Split-Path $DB -Parent
$KIT = Join-Path $ROOT "ocr_pre1993"
$LGS = Join-Path $ROOT "data\raw\LGS"
$LOGS = Join-Path $PSScriptRoot "logs"
$STATUS = Join-Path $LOGS "run_all_status.txt"
$LOG = Join-Path $LOGS ("run_county_{0}_{1}.log" -f $Fips, (Get-Date -Format yyyyMMdd_HHmmss))
function Note($m) { $line = "{0}  [{1}] {2}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Fips, $m; Add-Content $STATUS $line; Write-Host $line -ForegroundColor Cyan }
function Py([string[]]$argv) { & python @argv *>> $LOG; return $LASTEXITCODE }
Set-Location $DB
$LOCK = Join-Path $LOGS "run_county_$Fips.lock"
try { $lockFs = [System.IO.File]::Open($LOCK, 'OpenOrCreate', 'ReadWrite', 'None') }
catch { Write-Host "run_county $Fips is already running in another window." -ForegroundColor Yellow; exit 0 }
if (-not (Test-Path $ImageRoot)) { Note "FAILED image folder $ImageRoot not found (plug in the drive)"; exit 1 }
$workers = [Math]::Max(1, [Environment]::ProcessorCount - 1)

if ($WaitForMartin) {
  Note "waiting for the Martin run (run_martin_all) to finish its lease OCR"
  while ($true) {
    $l = Get-Content $STATUS
    $s = ($l | Select-String "START run_all" | Select-Object -Last 1).LineNumber
    $d = ($l | Select-String "DONE book OCR resumed" | Select-Object -Last 1).LineNumber
    if ($d -and $s -and $d -gt $s) { break }
    Start-Sleep -Seconds 300
  }
}

function LeaseOcr($maxp) {
  Note "lease OCR start (priority <= $maxp)"
  docker stop lgs-ocr *>> $LOG
  & docker build -t lgs-ocr $KIT *>> $LOG
  docker rm -f lgs-lease-ocr *>> $LOG
  & docker run --rm --name lgs-lease-ocr -e WORKERS=$workers -e COUNTY=$Fips -e MAX_PRIORITY=$maxp `
      -e "ROOTS=48317=/lgs,$Fips=/img" -v "${LGS}:/lgs:ro" -v "${ImageRoot}:/img:ro" lgs-ocr python /app/ocr_leases.py *>> $LOG
  Note "lease OCR finished (priority <= $maxp) exit=$LASTEXITCODE"
}
function ReadAndScore($tag, $maxp) {
  Note "$tag rules"
  Py @("-m","pipeline",$Fips,"run","--only","lease_rules") | Out-Null
  if (-not $NoApi) {
    Note "$tag Claude batch (priority <= $maxp)"
    Py @("-m","pipeline.lease_batch",$Fips,"submit","--max-priority","$maxp") | Out-Null
    Py @("-m","pipeline.lease_batch",$Fips,"collect","--wait") | Out-Null
  }
  Note "$tag re-score"
  $rc = Py @("-m","pipeline",$Fips,"run","--from","lease_verdict")
  $cov = (& python -m pipeline $Fips coverage) 2>&1 | Select-Object -Last 1
  Note "$tag done exit=$rc coverage: $cov"
}

Note "START run_county workers=$workers images=$ImageRoot max_priority=$MaxPriority"
LeaseOcr 1
ReadAndScore "PHASE A" 1
if ($MaxPriority -gt 1) {
  LeaseOcr $MaxPriority
  ReadAndScore "PHASE B" $MaxPriority
} else { Note "priority 1 only (-MaxPriority 1): the rest of the queue is left for a later run" }
$OUT = Join-Path $ROOT "data\ocr_pre1993"
docker rm -f lgs-ocr *>> $LOG
# keep the book-OCR volume priority (DT 70-132 first etc.) set in pipeline\book_ocr_priority.txt
$prioFile = Join-Path $PSScriptRoot "book_ocr_priority.txt"
$prio = if (Test-Path $prioFile) { (Get-Content $prioFile -Raw).Trim() } else { "" }
& docker run -d --name lgs-ocr --restart unless-stopped -e WORKERS=$workers -e "PRIORITY=$prio" -v "${LGS}:/lgs:ro" -v "${OUT}:/out" lgs-ocr *>> $LOG
Note "DONE run_county; pre-1993 book OCR resumed (priority: $prio)"
