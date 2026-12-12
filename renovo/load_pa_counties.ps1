<#
    Load the Pritchard & Abbott mineral rolls into PostGIS.

    The lease-sheet CSVs are already built (that step needs pdftotext, so it runs
    in the Linux shell). This script does the Windows half: pull the flat text
    file out of each county's zip, run load_minerals.py against it, then delete
    the extract.

    The flat files are 175 MB to 306 MB each and go to a scratch folder OUTSIDE
    OneDrive -- writing them into the synced project folder would push a
    gigabyte through OneDrive for files that are deleted a minute later.

    Usage, from the db folder:
        powershell -ExecutionPolicy Bypass -File load_pa_counties.ps1
        powershell -ExecutionPolicy Bypass -File load_pa_counties.ps1 -Counties dawson
        powershell -ExecutionPolicy Bypass -File load_pa_counties.ps1 -Link
#>
param(
    [string[]]$Counties = @("dawson","reagan","sterling","upton","ward","winkler","loving"),
    [string]$Scratch = "C:\permian_scratch",
    [switch]$Link,          # run 005_link.sql + verify.py when every county is done
    [switch]$KeepFlat       # leave the extracted flat file in place
)

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.IO.Compression.FileSystem

$db   = if ($PSScriptRoot) { $PSScriptRoot } else { (Get-Location).Path }
$root = Split-Path -Parent $db
$raw  = Join-Path $root "data\raw"
$proc = Join-Path $root "data\processed"

# county -> 5-digit FIPS.
# NB: do not name this $FIPS -- PowerShell is case-insensitive, so the loop
# variable $fips would overwrite it on the first iteration.
$FipsMap = @{
  dawson = "48115"; reagan = "48383"; sterling = "48431"; upton = "48461"
  ward   = "48475"; winkler = "48495"; loving  = "48301"
  martin = "48317"; midland = "48329"
}

# powershell -File passes "a,b,c" as ONE string rather than an array, so split
# it here; both -Counties a,b,c and -Counties a -Counties b then behave.
$Counties = $Counties |
    ForEach-Object { $_ -split '[,;]' } |
    ForEach-Object { $_.Trim().ToLower() } |
    Where-Object { $_ }

if (-not (Test-Path $Scratch)) { New-Item -ItemType Directory -Path $Scratch -Force | Out-Null }

function Get-OneFile($dir, $pattern) {
    $f = Get-ChildItem -Path $dir -Filter $pattern -ErrorAction SilentlyContinue |
         Sort-Object Length -Descending | Select-Object -First 1
    if ($f) { return $f.FullName }
    return $null
}

$results = @()
$failed  = @()

foreach ($c in $Counties) {
    $fips = $FipsMap[$c]
    if (-not $fips) { Write-Host "  $c : no FIPS mapping, skipped" ; continue }
    if ($c -eq "upton") {
        Write-Host "  upton : skipped -- its zipped flat text is truncated; load it"
        Write-Host "          from the CSV with scripts\pa_csv_to_flat.py instead"
        continue
    }

    Write-Host ""
    Write-Host ("=== {0} ({1}) ===" -f $c.ToUpper(), $fips)
    $sw = [Diagnostics.Stopwatch]::StartNew()

    try {
        $zip = Get-OneFile (Join-Path $raw "$($c)_cad") "*CERTIFIED*MINERAL*OPEN*RECORDS*.zip"
        if (-not $zip) { throw "no mineral zip in data\raw\$($c)_cad" }

        $leases = Get-OneFile (Join-Path $proc "$($c)_cad") "*_leases.csv"
        $years  = Get-OneFile (Join-Path $proc "$($c)_cad") "*_lease_years.csv"
        if (-not $leases) { throw "no *_leases.csv in data\processed\$($c)_cad" }
        if (-not $years)  { throw "no *_lease_years.csv in data\processed\$($c)_cad" }

        # pull ONLY the flat text file; the CSV beside it is up to 900 MB and
        # carries the same records
        $flat = Join-Path $Scratch "$($c)_mineral_flat.txt"
        if (-not (Test-Path $flat)) {
            Write-Host "  extracting flat text..." -NoNewline
            $z = [System.IO.Compression.ZipFile]::OpenRead($zip)
            try {
                $entry = $z.Entries | Where-Object { $_.FullName -like "*FLAT TEXT FILE.TXT" } |
                         Select-Object -First 1
                if (-not $entry) { throw "no flat text file inside $(Split-Path -Leaf $zip)" }
                [System.IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $flat, $true)
            } finally { $z.Dispose() }
            Write-Host (" {0:N0} MB" -f ((Get-Item $flat).Length / 1MB))
        } else {
            Write-Host ("  flat text already extracted ({0:N0} MB)" -f ((Get-Item $flat).Length / 1MB))
        }

        Write-Host "  loading..."
        & python (Join-Path $db "load\load_minerals.py") $fips --flat $flat --leases $leases --years $years
        if ($LASTEXITCODE -ne 0) { throw "load_minerals.py exited $LASTEXITCODE" }

        if (-not $KeepFlat) { Remove-Item $flat -Force -ErrorAction SilentlyContinue }

        $results += [pscustomobject]@{County=$c; FIPS=$fips; Seconds=[int]$sw.Elapsed.TotalSeconds; Status="loaded"}
        Write-Host ("  done in {0}s" -f [int]$sw.Elapsed.TotalSeconds)
    }
    catch {
        Write-Host ("  FAILED: {0}" -f $_.Exception.Message) -ForegroundColor Yellow
        $failed += "$c : $($_.Exception.Message)"
        $results += [pscustomobject]@{County=$c; FIPS=$fips; Seconds=[int]$sw.Elapsed.TotalSeconds; Status="FAILED"}
    }
}

Write-Host ""
$results | Format-Table -AutoSize
if ($failed.Count) {
    Write-Host "failures:" -ForegroundColor Yellow
    $failed | ForEach-Object { Write-Host "  $_" }
}

if ($Link -and $failed.Count -eq 0) {
    Write-Host ""
    Write-Host "=== linking and rollups ==="
    # docker compose needs the folder holding docker-compose.yml as its cwd,
    # which is db\ -- not wherever this script happened to be invoked from
    Push-Location $db
    try {
        & docker compose exec -T db psql -U permian -d permian -f /schema/015_link_minerals.sql
        if ($LASTEXITCODE -ne 0) { throw "015_link_minerals.sql exited $LASTEXITCODE" }
    } finally { Pop-Location }
    Write-Host ""
    Write-Host "=== verify ==="
    & python (Join-Path $db "verify.py")
} elseif ($Link) {
    Write-Host ""
    Write-Host "skipping 005_link.sql because a county failed -- fix it first, then re-run with -Link"
}
