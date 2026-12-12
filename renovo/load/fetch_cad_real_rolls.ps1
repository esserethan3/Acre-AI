<#
    Pull certified REAL AND PERSONAL property rolls for the Permian counties
    whose StratMap parcel values are blank.

    StratMap supplies parcel geometry and owner names for every Texas county,
    but 75 of 253 districts submit their value columns as zero -- including
    eleven of the twenty-one Permian counties. The CAD's own certified roll
    carries the values and keys on the same Prop_ID the shapefile does.

    Martin and Irion are NOT in this list: their rolls are already in
    data\raw\<county>_cad\ and are loaded.

    Two things worth knowing before you run it:

    * The endpoint is /Forms/ExcelDownload and the label on the CAD site says
      "(Excel)", but the file served is a .csv on every one of these sites.
      Yoakum runs a different platform entirely and ships a .zip.
    * These are the REPORT-STYLE certified roll exports -- the same content as
      the Geo/Alpha PDFs flattened to rows. They are not guaranteed to match the
      108-column layout that Martin's and Irion's "real_personal_roll" files
      use, so check one header against Martin's before assuming
      load_parcel_values.py can read them.

    Everything here is a file the district publishes for public download on its
    own site. Nothing is scraped and no login is used.

    Usage, from the project root:
        powershell -ExecutionPolicy Bypass -File db\load\fetch_cad_real_rolls.ps1
        powershell -ExecutionPolicy Bypass -File db\load\fetch_cad_real_rolls.ps1 -Counties pecos,dawson
#>
param(
    [string[]]$Counties = @(),
    [switch]$Force          # re-download even if the file is already there
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$raw  = Join-Path $root "data\raw"
$UA   = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 " +
        "(KHTML, like Gecko) Chrome/128.0 Safari/537.36"

# county, year, file to save as, URL
$files = @(
  @("crane",    2026, "CRANE_CAD_2026_REAL_PERSONAL_ROLL.csv",
    "https://cranecad.org/Forms/ExcelDownload?subPath=Data%20Records&fileName=1784721768_2026+Crane+CAD+Certified+Appraisal+Roll+-+Real-Personal++-+Excel+-+20260716_204247.csv"),
  @("dawson",   2026, "DAWSON_CAD_2026_REAL_PERSONAL_ROLL.csv",
    "https://dawsoncad.org/Forms/ExcelDownload?subPath=Data%20Records&fileName=1784897165_2026+Dawson+CAD+Certified+Appraisal+Roll+-+Real-Personal++-+Excel+-+20260723_090147.csv"),
  @("loving",   2026, "LOVING_CAD_2026_REAL_PERSONAL_ROLL.csv",
    "https://lovingcad.org/Forms/ExcelDownload?subPath=Data%20Records&fileName=1784635463_2026+Loving+CAD+Certified+Appraisal+Roll+-+Real-Personal++-+Excel+-+20260720_112104.csv"),
  @("pecos",    2026, "PECOS_CAD_2026_REAL_PERSONAL_ROLL.csv",
    "https://pecoscad.org/Forms/ExcelDownload?subPath=Data%20Records&fileName=1784751972_2026+Pecos+CAD+Certified+Appraisal+Roll+-+Real-Personal++-+Excel+-+20260715_120127.csv"),
  @("reagan",   2026, "REAGAN_CAD_2026_REAL_PERSONAL_ROLL.csv",
    "https://reagancad.org/Forms/ExcelDownload?subPath=Data%20Records&fileName=1784550295_2026+Reagan+CAD+Certified+Appraisal+Roll+-+Real-Personal++-+Excel+-+20260717_091505.csv"),
  @("sterling", 2026, "STERLING_CAD_2026_REAL_PERSONAL_ROLL.csv",
    "https://sterlingcad.org/Forms/ExcelDownload?subPath=Data%20Records&fileName=1784127257_2026+Sterling+CAD+Certified+Appraisal+Roll+-+Real-Personal++-+Excel+-+20260714_081707.csv"),
  @("upton",    2026, "UPTON_CAD_2026_REAL_PERSONAL_ROLL.csv",
    "https://uptoncad.org/Forms/ExcelDownload?subPath=Data%20Records&fileName=1784128040_2026+Upton+CAD+CAD+Certified+Appraisal+Roll+-+Real-Personal++-+Excel+-+20260713_165738.csv"),
  @("ward",     2026, "WARD_CAD_2026_REAL_PERSONAL_ROLL.csv",
    "https://wardcad.org/Forms/ExcelDownload?subPath=Data%20Records&fileName=1784550584_2026+Ward+CAD+Certified+Appraisal+Roll+-+Real-Personal++-+Excel+-+20260717_093123.csv"),
  # Yoakum runs WordPress, not the Chambers platform; its non-mineral roll is a zip
  @("yoakum",   2026, "YOAKUM_CAD_2026_CERTIFIED_VALUES.zip",
    "https://yoakumcad.org/wp-content/uploads/2026/07/2026-Certified-Values.zip"),
  # not a roll, but the only CAD-published parcel geometry found in the basin --
  # useful as a cross-check against StratMap's Dawson polygons
  @("dawson",   2023, "DAWSON_CAD_2023_TAX_PARCELS_SHP.zip",
    "https://dawsoncad.org/Forms/ZipFileDownload?subPath=Data%20Records&fileName=1696439619_DawsonCADTaxParcels20231004.zip")
)

if ($Counties.Count) {
    $want = $Counties | ForEach-Object { $_ -split '[,;]' } |
            ForEach-Object { $_.Trim().ToLower() } | Where-Object { $_ }
    $files = $files | Where-Object { $want -contains $_[0] }
}

$ok = 0; $skip = 0; $fail = @()
foreach ($f in $files) {
    $county, $year, $name, $url = $f
    $dir = Join-Path $raw "$($county)_cad"
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    $dest = Join-Path $dir $name

    if ((Test-Path $dest) -and -not $Force) {
        Write-Host ("  {0,-9} {1}  already there, skipped" -f $county, $name)
        $skip++
        continue
    }
    try {
        Write-Host ("  {0,-9} {1} ..." -f $county, $name) -NoNewline
        Invoke-WebRequest -Uri $url -OutFile $dest -UserAgent $UA -TimeoutSec 180
        $kb = [int]((Get-Item $dest).Length / 1KB)
        # an HTML error page comes back small; a real roll does not
        if ($kb -lt 8) {
            Remove-Item $dest -Force -ErrorAction SilentlyContinue
            throw "only ${kb}KB -- probably an error page, not the roll"
        }
        Write-Host (" {0} KB" -f $kb)
        $ok++
    }
    catch {
        Write-Host " FAILED" -ForegroundColor Yellow
        $fail += "$county/$name : $($_.Exception.Message)"
    }
}

Write-Host ""
Write-Host ("downloaded {0}, skipped {1}, failed {2}" -f $ok, $skip, $fail.Count)
if ($fail.Count) { $fail | ForEach-Object { Write-Host "  $_" -ForegroundColor Yellow } }
Write-Host ""
Write-Host "Next: compare one header against Martin's before loading --"
Write-Host "  python -c ""import csv;print(len(next(csv.reader(open(r'data\raw\pecos_cad\PECOS_CAD_2026_REAL_PERSONAL_ROLL.csv',encoding='utf-8-sig')))) """
Write-Host "  Martin's layout is 108 columns keyed on Parcel_ID."
