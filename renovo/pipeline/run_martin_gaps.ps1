# Martin 1979-1992 gaps: (1) OCR the first pages of every instrument known only from the handwritten index
# (queue deed_target, schema/052) so its legal description can be read; (2) OCR the 1979-1990 deed-of-trust volumes
# (DT 70-132) and the 1979-1990 deed volumes (DR 184-325) first in the book OCR, for liens and full-text search.
# Both run as Docker jobs alongside the Winkler lease scan; they resume where they stopped.
$ErrorActionPreference = "Continue"
$DB = Split-Path $PSScriptRoot -Parent
$ROOT = Split-Path $DB -Parent
$KIT = Join-Path $ROOT "ocr_pre1993"
$LGS = Join-Path $ROOT "data\raw\LGS"
$OUT = Join-Path $ROOT "data\ocr_pre1993"
$STATUS = Join-Path $PSScriptRoot "logs\run_all_status.txt"
function Note($m) { $line = "{0}  GAPS {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $m; Add-Content $STATUS $line; Write-Host $line -ForegroundColor Cyan }
Note "build OCR image"
& docker build -t lgs-ocr $KIT | Out-Null
& docker rm -f lgs-deed-ocr 2>$null | Out-Null
& docker run -d --name lgs-deed-ocr --restart on-failure -e WORKERS=6 -e COUNTY=48317 -e MAX_PRIORITY=3 `
    -e TARGET_TABLE=deed_target -e TEXT_TABLE=deed_ocr_text -v "${LGS}:/lgs:ro" lgs-ocr python /app/ocr_leases.py | Out-Null
Note "deed-page OCR started (container lgs-deed-ocr, 6 workers): docker logs -f lgs-deed-ocr"
& docker rm -f lgs-ocr 2>$null | Out-Null
& docker run -d --name lgs-ocr --restart unless-stopped -e WORKERS=5 -e "PRIORITY=DT:70-132,DR:184-325" `
    -v "${LGS}:/lgs:ro" -v "${OUT}:/out" lgs-ocr | Out-Null
Note "book OCR restarted with DT 70-132 and DR 184-325 first (container lgs-ocr, 5 workers)"
