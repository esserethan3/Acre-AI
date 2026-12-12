# Martin 1979-1992 handwritten Direct (grantor) index books -> Claude batch transcription.
#   Renders every page of books 12, 13, 14, 15 and 1A (direct view) to Downloads\idx_pages (75 dpi JPEG: the size the
#   model reads at), sends them as Message Batches (half price), and waits for the results (Downloads\idx_pages\out).
# Progress: pipeline\logs\run_all_status.txt (lines tagged INDEX).
param([string]$Set = "1979")
$ErrorActionPreference = "Continue"
$DB = Split-Path $PSScriptRoot -Parent
$ROOT = Split-Path $DB -Parent
$KIT = Join-Path $ROOT "ocr_pre1993"
$LGS = Join-Path $ROOT "data\raw\LGS"
$OUT = Join-Path $env:USERPROFILE ($(if ($Set -eq "pre1979") { "Downloads\idx_pages_pre1979" } else { "Downloads\idx_pages" }))
$LOGS = Join-Path $PSScriptRoot "logs"
$STATUS = Join-Path $LOGS "run_all_status.txt"
$LOG = Join-Path $LOGS ("index_transcribe_{0}.log" -f (Get-Date -Format yyyyMMdd_HHmmss))
function Note($m) { $line = "{0}  INDEX {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $m; Add-Content $STATUS $line; Write-Host $line -ForegroundColor Cyan }
Set-Location $DB
New-Item -ItemType Directory -Force $OUT | Out-Null
$books = [ordered]@{ "12D" = "12 DIRECT (1979-1981).pdf"; "13D" = "13 DIRECT (1982-1984).pdf"; "14D" = "14 DIRECT (1985-1987).pdf";
                     "15D" = "15 DIRECT (1988-1990).pdf"; "1AD" = "(1A) DIRECT (1991-1992).pdf" }
if ($Set -eq "pre1979") {
  # combined direct/reverse books 1, 2&3, 4&5 (view read from each page's title: prefix without D/R), then the direct halves of 6-11
  $books = [ordered]@{ "B01" = "1 DIRECT-REVERSE (1883-1907).pdf"; "B023" = "2&3 DIRECT-REVERSE (1907-1921).pdf";
                       "B045" = "4&5 DIRECT-REVERSE (1921-1935).pdf"; "6D" = "6 DIRECT (1935-1948).pdf"; "7D" = "7 DIRECT (1948-1951).pdf";
                       "8D" = "8 DIRECT (1952-1961).pdf"; "9D" = "9 DIRECT (1962-1969).pdf"; "10D" = "10 DIRECT (1969-1974).pdf";
                       "11D" = "11 DIRECT (1974-1978).pdf" }
}
Note "START render + transcribe ($Set)"
foreach ($k in $books.Keys) {
  if (Get-ChildItem $OUT -Filter "$k-*.jpg" -ErrorAction SilentlyContinue | Select-Object -First 1) { Note "$k already rendered"; continue }
  Note "render $k"
  & docker run --rm -v "${LGS}:/lgs:ro" -v "${OUT}:/out" lgs-ocr pdftoppm -r 75 -gray -jpeg -jpegopt quality=80 "/lgs/Index Books/$($books[$k])" "/out/$k" *>> $LOG
}
$n = (Get-ChildItem $OUT -Filter "*.jpg").Count
Note "rendered $n pages; submitting batches"
& python -m pipeline.idx_transcribe submit $OUT *>> $LOG
Note "submitted; waiting for results"
& python -m pipeline.idx_transcribe collect $OUT --wait *>> $LOG
$got = (Get-ChildItem (Join-Path $OUT "out") -Filter "*.json").Count
Note "DONE $got pages transcribed (results in $OUT\out)"
