<#
    Load the counties whose rolls need a converter first.

    load_pa_counties.ps1 handles the Pritchard & Abbott counties that ship a
    usable flat text file. This one covers the rest: the P&A counties whose flat
    text is missing or truncated, the Pickett PDF counties, and the PACS
    counties. It picks the right converter per county, writes the flat file to
    scratch, loads it, and deletes the extract.

    Every path resolves from this script's own location, so it runs correctly
    from any working directory.

    Usage:
        powershell -ExecutionPolicy Bypass -File db\load_converted_counties.ps1
        powershell -ExecutionPolicy Bypass -File db\load_converted_counties.ps1 -Counties glasscock,borden
        powershell -ExecutionPolicy Bypass -File db\load_converted_counties.ps1 -Link
#>
param(
    [string[]]$Counties = @("borden","glasscock","crane","irion"),
    [string]$Scratch = "C:\permian_scratch",
    [switch]$Link,
    [switch]$KeepFlat
)

$ErrorActionPreference = "Stop"

$db      = if ($PSScriptRoot) { $PSScriptRoot } else { (Get-Location).Path }
$root    = Split-Path -Parent $db
$scripts = Join-Path $root "scripts"
$raw     = Join-Path $root "data\raw"
$proc    = Join-Path $root "data\processed"

# kind: pa_csv  -> pa_csv_to_flat.py  (P&A CSV; flat text missing or truncated)
#       pickett -> pickett_rows_to_flat.py (from pickett_pdf_to_rows.py output)
#       pacs    -> pacs_to_flat.py    (True Automation export)
#       xlsx    -> xlsx_rows_to_flat.py (named-column spreadsheet or CSV)
#       mitchell-> mitchell_csv_to_flat.py (everything packed in one string)
# NB: not $SPEC -- PowerShell variable names are case-insensitive, so the loop
# variable $spec would overwrite this table on the first iteration. Same trap
# that $fips/$FIPS set in load_pa_counties.ps1.
$COUNTY_SPEC = @{
  borden    = @{ fips="48033"; rrc="33";  kind="pa_csv"  }
  upton     = @{ fips="48461"; rrc="461"; kind="pa_csv"  }
  crane     = @{ fips="48103"; rrc="103"; kind="pickett" }
  irion     = @{ fips="48235"; rrc="235"; kind="pickett" }
  glasscock = @{ fips="48173"; rrc="173"; kind="pickett" }
  howard    = @{ fips="48227"; rrc="227"; kind="xlsx"    }
  ector     = @{ fips="48135"; rrc="135"; kind="xlsx"    }
  mitchell  = @{ fips="48335"; rrc="335"; kind="mitchell" }
  andrews   = @{ fips="48003"; rrc="3";   kind="pacs"    }
  gaines    = @{ fips="48165"; rrc="165"; kind="pacs"    }
  yoakum    = @{ fips="48501"; rrc="501"; kind="pacs"    }
  reeves    = @{ fips="48389"; rrc="389"; kind="pacs"    }
}

$Counties = $Counties |
    ForEach-Object { $_ -split '[,;]' } |
    ForEach-Object { $_.Trim().ToLower() } |
    Where-Object { $_ }

if (-not (Test-Path $Scratch)) { New-Item -ItemType Directory -Path $Scratch -Force | Out-Null }

function Pick($dir, $pattern) {
    $f = Get-ChildItem -Path $dir -Filter $pattern -ErrorAction SilentlyContinue |
         Sort-Object Length -Descending | Select-Object -First 1
    if ($f) { $f.FullName } else { $null }
}

$results = @(); $failed = @()

foreach ($c in $Counties) {
    $spec = $COUNTY_SPEC[$c]
    if (-not $spec) { Write-Host "  $c : not in the spec table, skipped"; continue }

    Write-Host ""
    Write-Host ("=== {0} ({1}) [{2}] ===" -f $c.ToUpper(), $spec.fips, $spec.kind)
    $sw = [Diagnostics.Stopwatch]::StartNew()

    try {
        $rawDir  = Join-Path $raw  "$($c)_cad"
        $procDir = Join-Path $proc "$($c)_cad"
        if (-not (Test-Path $procDir)) { New-Item -ItemType Directory -Path $procDir -Force | Out-Null }

        $flat   = Join-Path $Scratch "$($c)_flat.txt"
        $leases = Join-Path $procDir "$($c)_leases.csv"

        switch ($spec.kind) {
            "pa_csv" {
                $src = Pick $rawDir "*MINERAL*OPEN*RECORDS*.zip"
                if (-not $src) { throw "no mineral zip in data\raw\$($c)_cad" }
                & python (Join-Path $scripts "pa_csv_to_flat.py") $src -o $flat `
                    --out-leases $leases --rrc-county $spec.rrc
            }
            "pickett" {
                $rows = Pick $procDir "*_interests.csv"
                if (-not $rows) { $rows = Pick (Join-Path $proc "minerals") "$($c)_*_interests.csv" }
                if (-not $rows) { throw "no *_interests.csv -- run pickett_pdf_to_rows.py first" }
                & python (Join-Path $scripts "pickett_rows_to_flat.py") $spec.fips $rows `
                    --out-flat $flat --out-leases $leases
            }
            "xlsx" {
                $src = Pick $rawDir "*.xlsx"
                if (-not $src) { $src = Pick $rawDir "*.csv" }
                if (-not $src) {
                    # Ector ships its CSV inside a zip; extract it to scratch
                    $zip = Pick $rawDir "*.zip"
                    if ($zip) {
                        $src = Join-Path $Scratch "$($c)_roll.csv"
                        Add-Type -AssemblyName System.IO.Compression.FileSystem
                        $z = [System.IO.Compression.ZipFile]::OpenRead($zip)
                        try {
                            $e = $z.Entries | Where-Object { $_.FullName -like "*.csv" } |
                                 Select-Object -First 1
                            if (-not $e) { throw "no .csv inside $(Split-Path -Leaf $zip)" }
                            [System.IO.Compression.ZipFileExtensions]::ExtractToFile($e, $src, $true)
                        } finally { $z.Dispose() }
                    }
                }
                if (-not $src) { throw "no .xlsx, .csv or zipped .csv in data\raw\$($c)_cad" }
                & python (Join-Path $scripts "xlsx_rows_to_flat.py") $spec.fips $src `
                    --layout $c --out-flat $flat --out-leases $leases
            }
            "mitchell" {
                $src = Pick $rawDir "*.csv"
                if (-not $src) { throw "no .csv in data\raw\$($c)_cad" }
                & python (Join-Path $scripts "mitchell_csv_to_flat.py") $spec.fips $src `
                    --out-flat $flat --out-leases $leases
            }
            "pacs" {
                $src = Pick $rawDir "*.zip"
                if (-not $src) { $src = Pick $rawDir "*APPRAISAL_INFO.TXT" }
                if (-not $src) { throw "no PACS zip or APPRAISAL_INFO.TXT in data\raw\$($c)_cad" }
                & python (Join-Path $scripts "pacs_to_flat.py") $spec.fips $src `
                    --out-flat $flat --out-leases $leases --rrc-county $spec.rrc
            }
        }
        if ($LASTEXITCODE -ne 0) { throw "converter exited $LASTEXITCODE" }

        Write-Host "  loading..."
        & python (Join-Path $db "load\load_minerals.py") $spec.fips --flat $flat --leases $leases
        if ($LASTEXITCODE -ne 0) { throw "load_minerals.py exited $LASTEXITCODE" }

        if (-not $KeepFlat) { Remove-Item $flat -Force -ErrorAction SilentlyContinue }

        $results += [pscustomobject]@{County=$c; FIPS=$spec.fips; Kind=$spec.kind;
                                      Seconds=[int]$sw.Elapsed.TotalSeconds; Status="loaded"}
        Write-Host ("  done in {0}s" -f [int]$sw.Elapsed.TotalSeconds)
    }
    catch {
        Write-Host ("  FAILED: {0}" -f $_.Exception.Message) -ForegroundColor Yellow
        $failed += "$c : $($_.Exception.Message)"
        $results += [pscustomobject]@{County=$c; FIPS=$spec.fips; Kind=$spec.kind;
                                      Seconds=[int]$sw.Elapsed.TotalSeconds; Status="FAILED"}
    }
}

Write-Host ""
$results | Format-Table -AutoSize
if ($failed.Count) { Write-Host "failures:"; $failed | ForEach-Object { Write-Host "  $_" } }

if ($Link -and $failed.Count -eq 0) {
    Write-Host ""
    Write-Host "=== linking and rollups ==="
    Push-Location $db      # docker compose needs the folder holding the compose file
    try {
        # 015, not 005: a mineral load does not move wells or parcels, so the
        # two spatial passes in 005 would redo minutes of work for the same
        # answer. Run 005 after loading wells, parcels or tracts.
        & docker compose exec -T db psql -U permian -d permian -f /schema/015_link_minerals.sql
        if ($LASTEXITCODE -ne 0) { throw "015_link_minerals.sql exited $LASTEXITCODE" }
        Write-Host ""
        & python (Join-Path $db "verify.py")
    } finally { Pop-Location }
} elseif ($Link) {
    Write-Host ""
    Write-Host "skipping the link because a county failed -- fix it, then re-run with -Link"
}
