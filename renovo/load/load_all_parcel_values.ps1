<#
    Load surface values from every CAD real-property roll on disk.

    Pairs with fetch_cad_real_rolls.ps1. Run the migration once first:
        docker compose exec -T db psql -U permian -d permian -f /schema/017_parcel_values.sql

    Usage, from anywhere:
        powershell -ExecutionPolicy Bypass -File db\load\load_all_parcel_values.ps1
        powershell -ExecutionPolicy Bypass -File db\load\load_all_parcel_values.ps1 -Counties pecos,ward
        powershell -ExecutionPolicy Bypass -File db\load\load_all_parcel_values.ps1 -DryRun
#>
param(
    [string[]]$Counties = @(),
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$db   = Split-Path -Parent $PSScriptRoot
$root = Split-Path -Parent $db
$raw  = Join-Path $root "data\raw"

# NB: not $FIPS -- PowerShell variable names are case-insensitive, so the loop
# variable $fips would overwrite the table on the first iteration.
$FipsMap = @{
  crane="48103"; dawson="48115"; irion="48235"; loving="48301"; martin="48317"
  pecos="48371"; reagan="48383"; sterling="48431"; upton="48461"; ward="48475"
  yoakum="48501"
}

$order = @("martin","irion","crane","dawson","loving","pecos","reagan","sterling",
           "upton","ward","yoakum")
if ($Counties.Count) {
    $want = $Counties | ForEach-Object { $_ -split '[,;]' } |
            ForEach-Object { $_.Trim().ToLower() } | Where-Object { $_ }
    $order = $order | Where-Object { $want -contains $_ }
}

$done = @(); $failed = @()
foreach ($c in $order) {
    $fips = $FipsMap[$c]
    $dir = Join-Path $raw "$($c)_cad"
    # the fetched files are *_REAL_PERSONAL_ROLL.csv; Martin's and Irion's
    # predate that naming, so match either
    $roll = Get-ChildItem -Path $dir -Filter "*.csv" -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -match "(?i)real.*(personal|property).*roll" } |
            Sort-Object Length -Descending | Select-Object -First 1
    if (-not $roll) {
        # Yoakum publishes a full PACS export instead of the P&A csv; the loader
        # picks its reader from the extension
        $roll = Get-ChildItem -Path $dir -Filter "*CERTIFIED_VALUES.zip" -ErrorAction SilentlyContinue |
                Sort-Object Length -Descending | Select-Object -First 1
    }
    if (-not $roll) { Write-Host ("  {0,-9} no real-property roll on disk, skipped" -f $c); continue }

    Write-Host ""
    Write-Host ("=== {0} ({1}) ===" -f $c.ToUpper(), $fips)
    $args = @((Join-Path $db "load\load_parcel_values.py"), $fips, "--roll", $roll.FullName)
    if ($DryRun) { $args += "--dry-run" }
    & python @args
    if ($LASTEXITCODE -ne 0) { $failed += $c } else { $done += $c }
}

Write-Host ""
Write-Host ("loaded {0}: {1}" -f $done.Count, ($done -join ", "))
if ($failed.Count) { Write-Host ("FAILED {0}: {1}" -f $failed.Count, ($failed -join ", ")) -ForegroundColor Yellow }
Write-Host ""
Write-Host "Coverage check:"
Write-Host '  docker compose exec -T db psql -U permian -d permian -c "SELECT name, parcels_valued, parcel_val_total FROM county WHERE parcels_valued > 0 ORDER BY parcel_val_total DESC;"'
