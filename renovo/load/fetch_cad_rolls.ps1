<#
    Pull certified mineral rolls for the Permian counties from each CAD site.

    Everything here is a file the appraisal district publishes for public
    download on its own website. Nothing is scraped and no login is used.

    Files land in data\raw\<county>_cad\ next to the Martin and Midland rolls
    already there. Re-running skips anything already downloaded.

    Usage, from the project root:
        powershell -ExecutionPolicy Bypass -File db\load\fetch_cad_rolls.ps1
#>

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$raw  = Join-Path $root "data\raw"
$UA   = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 " +
        "(KHTML, like Gecko) Chrome/128.0 Safari/537.36"

# county, appraiser, year, file name to save as, URL
$files = @(
  # --- Pritchard & Abbott: same layout as Martin and Midland -----------------
  @("dawson",   "P&A",     2026, "DAWSON_CAD_2026_CERTIFIED_MINERAL_OPEN_RECORDS.zip",
    "https://www.dawsoncad.org/Forms/ZipFileDownload?subPath=Data%20Records&fileName=1785192153_DAWSON+CAD+2026+CERTIFIED+MINERAL+OPEN+RECORDS.zip"),
  @("reagan",   "P&A",     2026, "REAGAN_CAD_2026_CERTIFIED_MINERAL_OPEN_RECORDS.zip",
    "https://www.reagancad.org/Forms/ZipFileDownload?subPath=Data%20Records&fileName=1785189486_REAGAN+CAD+2026+CERTIFIED+MINERAL+OPEN+RECORDS.zip"),
  @("sterling", "P&A",     2026, "STERLING_CAD_2026_CERTIFIED_MINERAL_OPEN_RECORDS.zip",
    "https://www.sterlingcad.org/Forms/ZipFileDownload?subPath=Data%20Records&fileName=1785190055_STERLING+CAD+2026+CERTIFIED+MINERAL+OPEN+RECORDS.zip"),
  @("upton",    "P&A",     2026, "UPTON_CAD_2026_CERTIFIED_MINERAL_OPEN_RECORDS.zip",
    "https://uptoncad.org/Forms/ZipFileDownload?subPath=Data%20Records&fileName=1784839292_UPTON+CAD+2026+CERTIFIED+MINERAL+OPEN+RECORDS.zip"),
  @("ward",     "P&A",     2026, "WARD_CAD_2026_CERTIFIED_MINERAL_OPEN_RECORDS.zip",
    "https://www.wardcad.org/Forms/ZipFileDownload?subPath=Data%20Records&fileName=1785190692_WARD+CAD+2026+CERTIFIED+MINERAL+OPEN+RECORDS.zip"),
  @("winkler",  "P&A",     2026, "WINKLER_CAD_2026_CERTIFIED_MINERAL_OPEN_RECORDS.zip",
    "https://www.winklercad.org/Forms/ZipFileDownload?subPath=Data%20Records&fileName=1785194366_WINKLER+CAD+2026+CERTIFIED+MINERAL+OPEN+RECORDS.zip"),
  @("loving",   "P&A",     2026, "LOVING_CAD_2026_CERTIFIED_MINERAL_OPEN_RECORDS.zip",
    "https://www.lovingcad.org/Forms/ZipFileDownload?subPath=Data%20Records&fileName=1785193258_LOVING+CAD+2026+CERTIFIED+MINERAL+OPEN+RECORDS.zip"),
  # Borden's 2026 certified roll is PDF only; take the 2025 certified data file
  # and the 2026 preliminary text export alongside it.
  @("borden",   "P&A",     2025, "BORDEN_CAD_2025_CERTIFIED_MINERAL_OPEN_RECORDS.zip",
    "https://bordencad.org/wp-content/uploads/2025/08/BORDEN-CAD-2025-CERTIFIED-MINERAL-OPEN-RECORDS.zip"),
  @("borden",   "P&A",     2026, "BORDEN_CAD_2026_PRELIM_MINERAL_ROLL_TXT.zip",
    "https://bordencad.org/wp-content/uploads/2026/06/BORDEN-CAD-2026-PRELIM-MINERAL-APPRAISAL-ROLL-TXT.zip"),
  @("borden",   "P&A",     2026, "BORDEN_CAD_2026_MINERAL_APPRAISAL_ROLL.pdf",
    "https://bordencad.org/wp-content/uploads/2026/07/MINERAL-APPRAISAL-ROLL.pdf"),

  # --- T.Y. Pickett ----------------------------------------------------------
  @("glasscock","Pickett", 2026, "GLASSCOCK_CAD_2026_CERTIFIED_MINERAL_ROLL.zip",
    "https://glasscockcad.org/Forms/ZipFileDownload?subPath=Data%20Records&fileName=1786740333_2026+Certified+Mineral+Roll+Glasscock+CAD.zip"),
  @("glasscock","Pickett", 2024, "GLASSCOCK_CAD_2024_MINERAL_SUPPORTING_DATASETS.zip",
    "https://glasscockcad.org/Forms/ZipFileDownload?subPath=Data%20Records&fileName=1722972780_GLASSCOCK-2024MineralSupportingDatasets.zip"),
  @("howard",   "Pickett", 2026, "HOWARD_CAD_2026_CERTIFIED_MINERAL_ROLL.xlsx",
    "https://howardcad.org/wp-content/uploads/2026/08/HOWARD_July2026_Certified-Mineral_Appraisal_Roll-1.xlsx"),
  @("howard",   "Pickett", 2025, "HOWARD_CAD_2025_CERTIFIED_MINERAL_DATASET.zip",
    "https://howardcad.org/wp-content/uploads/2025/08/HOWARD_2025Certified_Mineral_AppraisalRoll_Dataset-1.zip"),
  # Crane publishes 2024-2026 as PDF; 2023 is the newest machine-readable file.
  @("crane",    "Pickett", 2023, "CRANE_CAD_2023_CERTIFIED_MINERAL_OPEN_RECORDS.zip",
    "https://cranecad.org/Forms/ZipFileDownload?subPath=Data%20Records&fileName=1700162203_CRANE-CAD-2023-CERTIFIED-MINERAL-OPEN-RECORDS.zip"),
  @("crane",    "Pickett", 2026, "CRANE_CAD_2026_MINERAL_APPRAISAL_ROLL.pdf",
    "https://cranecad.org/Forms/GetDocument?subPath=Data%20Records&fileName=1785185191_CRANE_Mineral_AppraisalRoll_CircuitBreakerLimitation_20260720.pdf"),

  # --- Capitol Appraisal Group ----------------------------------------------
  @("andrews",  "Capitol", 2026, "ANDREWS_CAD_2026_CERTIFIED_MINERAL_ROLL.xlsx",
    "https://andrewscad.org/wp-content/uploads/2026/07/2026-Certified-Mineral-Appraisal-Roll.xlsx"),
  @("andrews",  "Capitol", 2026, "ANDREWS_CAD_2026_CERTIFIED_APPRAISAL_ROLL_PACS.zip",
    "https://andrewscad.org/wp-content/uploads/2026/07/2026-Certified-Appraisal-Roll.zip"),
  @("gaines",   "Capitol", 2026, "GAINES_CAD_2026_CERTIFIED_MINERAL_ROLL.zip",
    "https://gainescad.org/wp-content/uploads/2026/07/2026-Certified-Appraisal-Roll-Mineral-Appraisal-data.zip"),
  @("yoakum",   "Capitol", 2026, "YOAKUM_CAD_2026_CERTIFIED_MINERAL_ROLL.zip",
    "https://yoakumcad.org/wp-content/uploads/2026/07/2026-Mineral-Roll.zip"),

  # --- in-house / unconfirmed appraiser --------------------------------------
  @("ector",    "in-house",2026, "ECTOR_CAD_2026_CERTIFIED_MINERAL_APPRAISAL_ROLL.zip",
    "https://www.ectorcad.org/downloads/car/2026_CERTIFIED_MIN_APPRAISAL_ROLL-7222026.ZIP"),
  @("mitchell", "unknown", 2026, "MITCHELL_CAD_2026_MINERAL.csv",
    "https://mitchellcad.org/wp-content/uploads/2026/07/2026-mineral.csv")
)

$ok = 0; $skip = 0; $fail = @()
$results = @()

foreach ($f in $files) {
  $county, $firm, $year, $name, $url = $f
  $dir = Join-Path $raw "$($county)_cad"
  if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
  $dest = Join-Path $dir $name

  if (Test-Path $dest) {
    $mb = "{0:N1}" -f ((Get-Item $dest).Length / 1MB)
    Write-Host ("  {0,-10} {1,-9} {2}  already have it ({3} MB)" -f $county, $firm, $year, $mb)
    $skip++
    $results += [pscustomobject]@{County=$county; Firm=$firm; Year=$year; MB=$mb; Status="had"}
    continue
  }

  Write-Host ("  {0,-10} {1,-9} {2}  downloading..." -f $county, $firm, $year) -NoNewline

  # Several of these districts sit behind a WAF that answers 429 when requests
  # arrive back to back, and one closed the connection outright. Three attempts
  # with a growing pause clears both; the pause between files keeps us from
  # tripping it in the first place.
  $attempt = 0; $done = $false; $lastErr = ""
  while (-not $done -and $attempt -lt 3) {
    $attempt++
    try {
      Invoke-WebRequest -Uri $url -OutFile $dest -UserAgent $UA -TimeoutSec 600 -UseBasicParsing
      $done = $true
    } catch {
      $lastErr = $_.Exception.Message
      if (Test-Path $dest) { Remove-Item $dest -Force }
      if ($attempt -lt 3) {
        $wait = 15 * $attempt
        Write-Host (" retry in {0}s..." -f $wait) -NoNewline
        Start-Sleep -Seconds $wait
      }
    }
  }

  if ($done) {
    $mb = "{0:N1}" -f ((Get-Item $dest).Length / 1MB)
    Write-Host (" {0} MB" -f $mb)
    $ok++
    $results += [pscustomobject]@{County=$county; Firm=$firm; Year=$year; MB=$mb; Status="new"}
  } else {
    Write-Host " FAILED"
    Write-Host ("      {0}" -f $lastErr) -ForegroundColor DarkYellow
    $fail += "$county $year : $lastErr"
    $results += [pscustomobject]@{County=$county; Firm=$firm; Year=$year; MB="-"; Status="FAILED"}
  }

  Start-Sleep -Seconds 4
}

Write-Host ""
Write-Host ("{0} downloaded, {1} already present, {2} failed" -f $ok, $skip, $fail.Count)
if ($fail.Count) { Write-Host ""; $fail | ForEach-Object { Write-Host "  $_" } }
Write-Host ""
$results | Format-Table -AutoSize
