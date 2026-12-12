# Runs every remaining Martin step unattended. Progress: pipeline\logs\run_all_status.txt
#   Phase 1  restart DB + API
#   Phase 2  OCR priority-1 leases (newest two per tract), then read + score everything
#   Phase 3  OCR the rest of the lease queue, then read + score again
#   Phase 4  resume the pre-1993 book OCR
# The Claude API step runs only when ANTHROPIC_API_KEY is set; otherwise it is skipped and logged.
param([string]$Fips = "48317", [switch]$SkipRestart)
$ErrorActionPreference = "Continue"
$DB   = Split-Path $PSScriptRoot -Parent
$ROOT = Split-Path $DB -Parent
$KIT  = Join-Path $ROOT "ocr_pre1993"
$LGS  = Join-Path $ROOT "data\raw\LGS"
$LOGS = Join-Path $PSScriptRoot "logs"
New-Item -ItemType Directory -Force $LOGS | Out-Null
$STATUS = Join-Path $LOGS "run_all_status.txt"
$LOG    = Join-Path $LOGS ("run_all_{0}.log" -f (Get-Date -Format yyyyMMdd_HHmmss))
function Note($m) { $line = "{0}  {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $m; Add-Content $STATUS $line; Write-Host $line -ForegroundColor Cyan }
function Run($exe, [string[]]$argv) { & $exe @argv *>> $LOG; return $LASTEXITCODE }
$workers = [Math]::Max(1, [Environment]::ProcessorCount - 1)
$keySet = [bool]($env:ANTHROPIC_API_KEY -or [Environment]::GetEnvironmentVariable("ANTHROPIC_API_KEY","User"))
if (-not $env:ANTHROPIC_API_KEY -and $keySet) { $env:ANTHROPIC_API_KEY = [Environment]::GetEnvironmentVariable("ANTHROPIC_API_KEY","User") }
Set-Location $DB
# one copy at a time: a second launch while one is running exits at once
$LOCK = Join-Path $LOGS "run_all.lock"
try { $lockFs = [System.IO.File]::Open($LOCK, 'OpenOrCreate', 'ReadWrite', 'None') }
catch { Write-Host "run_martin_all is already running in another window; this copy will exit." -ForegroundColor Yellow; exit 0 }
Note "START run_all county=$Fips workers=$workers api_key_set=$keySet log=$LOG"

$apiFresh = $false   # skip the restart when the running API is newer than every api\*.py file
try { $c = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction Stop | Select-Object -First 1
      $newest = (Get-ChildItem (Join-Path $DB "api\*.py") | Sort-Object LastWriteTime -Descending | Select-Object -First 1).LastWriteTime
      $apiFresh = (Get-Process -Id $c.OwningProcess).StartTime -gt $newest } catch {}
if ($apiFresh) { Note "PHASE 1 skipped: API already running the latest code" }
if (-not $SkipRestart -and -not $apiFresh) {
  Note "PHASE 1 restart app"
  docker info *> $null
  if ($LASTEXITCODE -ne 0) { Note "FAILED Docker Desktop is not running"; exit 1 }
  # separate process: restart_app.ps1 uses ErrorActionPreference=Stop, which breaks when docker's stderr is redirected
  $rp = Start-Process powershell -PassThru -ArgumentList "-NoProfile","-ExecutionPolicy","Bypass","-File",('"' + (Join-Path $DB "restart_app.ps1") + '"')
  $rp.WaitForExit()
  try { Invoke-RestMethod "http://localhost:8000/healthz" -TimeoutSec 5 | Out-Null; Note "API answering on :8000" } catch { Note "WARNING API not answering on :8000" }
  Note "PHASE 1 done"
}

function LeaseOcr($maxp) {
  Note "lease OCR start (priority <= $maxp)"
  docker stop lgs-ocr *>> $LOG
  Run docker @("build","-t","lgs-ocr",$KIT) | Out-Null
  docker rm -f lgs-lease-ocr *>> $LOG
  $rc = Run docker @("run","--rm","--name","lgs-lease-ocr","-e","WORKERS=$workers","-e","COUNTY=$Fips","-e","MAX_PRIORITY=$maxp","-v","${LGS}:/lgs:ro","lgs-ocr","python","/app/ocr_leases.py")
  Note "lease OCR finished (priority <= $maxp) exit=$rc"
}
function Score($tag) {
  Note "$tag pipeline --from lease_rules"
  & python -m pipeline.lease_api $Fips --dry-run *>> $LOG
  $rc = Run python @("-m","pipeline",$Fips,"run","--from","lease_rules")
  $cov = (& python -m pipeline $Fips coverage) 2>&1 | Select-Object -Last 1
  Note "$tag pipeline exit=$rc coverage: $cov"
}

Note "PHASE 2 priority-1 leases"
LeaseOcr 1
Score "PHASE 2"
Note "PHASE 3 remaining lease queue"
LeaseOcr 3
Score "PHASE 3"

Note "PHASE 4 resume pre-1993 book OCR"
$OUT = Join-Path $ROOT "data\ocr_pre1993"
docker rm -f lgs-ocr *>> $LOG
Run docker @("run","-d","--name","lgs-ocr","--restart","unless-stopped","-e","WORKERS=$workers","-v","${LGS}:/lgs:ro","-v","${OUT}:/out","lgs-ocr") | Out-Null
Note "DONE book OCR resumed; rerun 'python -m pipeline $Fips run --only pre93_text' then '--from value' as volumes finish"
