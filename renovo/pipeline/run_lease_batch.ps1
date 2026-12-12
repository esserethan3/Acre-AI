# Whole-queue lease reading with the Claude Batches API, then re-score. Progress: pipeline\logs\run_all_status.txt
#   -Test        send 10 newest leases only, wait for them, collect (about $0.10) - checks the batch path end to end
#   (default)    wait until run_all has finished OCR + rules for the whole queue, submit everything queued,
#                wait for the batches (usually well under 24 h), collect, then: pipeline 48317 run --from lease_verdict
param([string]$Fips = "48317", [switch]$Test, [switch]$NoWait)
$ErrorActionPreference = "Continue"
$DB = Split-Path $PSScriptRoot -Parent
$LOGS = Join-Path $PSScriptRoot "logs"
$STATUS = Join-Path $LOGS "run_all_status.txt"
$LOG = Join-Path $LOGS ("lease_batch_{0}.log" -f (Get-Date -Format yyyyMMdd_HHmmss))
function Note($m) { $line = "{0}  BATCH {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $m; Add-Content $STATUS $line; Write-Host $line -ForegroundColor Cyan }
function Py([string[]]$argv) { & python @argv 2>&1 | Tee-Object -FilePath $LOG -Append | Write-Host; return $LASTEXITCODE }
Set-Location $DB
$LOCK = Join-Path $LOGS ($(if ($Test) { "lease_batch_test.lock" } else { "lease_batch_main.lock" }))
try { $lockFs = [System.IO.File]::Open($LOCK, 'OpenOrCreate', 'ReadWrite', 'None') }
catch { Write-Host "run_lease_batch is already running in another window." -ForegroundColor Yellow; exit 0 }

if ($Test) {
  Note "test: 10 newest leases"
  Py @("-m","pipeline.lease_batch",$Fips,"submit","--max-priority","1","--limit","10") | Out-Null
  Py @("-m","pipeline.lease_batch",$Fips,"collect","--wait") | Out-Null
  Py @("-m","pipeline.lease_batch",$Fips,"status") | Out-Null
  Note "test done; see $LOG"
  exit 0
}

if (-not $NoWait) {
  Note "waiting for run_all to finish lease OCR and rules for the whole queue"
  # done = a "PHASE 3 pipeline exit" line written after the most recent "START run_all" line
  function Phase3Done { $l = Get-Content $STATUS; $s = ($l | Select-String "START run_all" | Select-Object -Last 1).LineNumber
                        $p = ($l | Select-String "PHASE 3 pipeline exit" | Select-Object -Last 1).LineNumber
                        return ($p -and $s -and $p -gt $s) }
  while (-not (Phase3Done)) { Start-Sleep -Seconds 300 }
}
Note "submitting the whole queue"
Py @("-m","pipeline.lease_batch",$Fips,"submit","--max-priority","3") | Out-Null
Note "submitted; waiting for results"
Py @("-m","pipeline.lease_batch",$Fips,"collect","--wait") | Out-Null
Py @("-m","pipeline.lease_batch",$Fips,"status") | Out-Null
Note "results collected; re-scoring"
$rc = Py @("-m","pipeline",$Fips,"run","--from","lease_verdict")
$cov = (& python -m pipeline $Fips coverage) 2>&1 | Select-Object -Last 1
Note "DONE re-score exit=$rc coverage: $cov"
