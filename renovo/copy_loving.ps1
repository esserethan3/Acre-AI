# Copy Loving County clerk delivery from D:\ to E:\Loving
# Restartable: skips files already copied. Never deletes anything.
$ErrorActionPreference = 'Continue'
$Src    = 'D:\'
$Dst    = 'E:\Loving'
$LogDir = 'E:\_copy_logs'
$Log    = Join-Path $LogDir 'loving_copy.log'
$Fails  = Join-Path $LogDir 'loving_failed_files.txt'
$Skip   = 'System Volume Information|\$RECYCLE\.BIN'

if (-not (Test-Path $Src))   { Write-Host 'D: drive not found. Plug in the source drive and rerun.'; exit 1 }
if (-not (Test-Path 'E:\'))  { Write-Host 'E: drive not found. Plug in the My Passport drive and rerun.'; exit 1 }
New-Item -ItemType Directory -Force -Path $Dst, $LogDir | Out-Null

function Get-SrcFiles { Get-ChildItem -LiteralPath $Src -Recurse -File -Force -ErrorAction SilentlyContinue |
                        Where-Object { $_.FullName -notmatch $Skip } }

Write-Host "`nChecking space..."
$srcFiles = @(Get-SrcFiles)
$needGB = [math]::Round((($srcFiles | Measure-Object Length -Sum).Sum) / 1GB, 1)
$freeGB = [math]::Round((Get-PSDrive E).Free / 1GB, 1)
Write-Host ("  Source      : {0} files, {1} GB" -f $srcFiles.Count, $needGB)
Write-Host ("  Free on E:  : {0} GB" -f $freeGB)
if ($srcFiles.Count -eq 0) { Write-Host 'No files found on D:. Check the drive letter and rerun.'; exit 1 }
if ($needGB -gt $freeGB)   { Write-Host 'Not enough free space on E:. Clear space and rerun.'; exit 1 }

Write-Host "`nCopying $Src to $Dst ...  (log: $Log)"
Write-Host "Started  $(Get-Date)"
robocopy $Src $Dst /E /COPY:DAT /DCOPY:T /MT:8 /R:2 /W:2 /XJ `
  /XD 'System Volume Information' '$RECYCLE.BIN' `
  /NP /TEE "/UNILOG+:$Log"
$rc = $LASTEXITCODE
Write-Host "Finished $(Get-Date)  (robocopy code $rc)"

# Copying a drive root can mark the destination folder hidden/system; undo that.
attrib -h -s $Dst

Write-Host "`nComparing file counts..."
$nSrc = @(Get-SrcFiles).Count
$nDst = @(Get-ChildItem -LiteralPath $Dst -Recurse -File -Force -ErrorAction SilentlyContinue).Count
Write-Host "  Files on D:        : $nSrc"
Write-Host "  Files in E:\Loving : $nDst"

# Files robocopy could not copy (CRC / read errors)
$errLines = @()
if (Test-Path $Log) {
  $errLines = @(Select-String -LiteralPath $Log -Pattern 'ERROR \d+ \(0x' -Encoding Unicode |
                ForEach-Object { $_.Line } | Sort-Object -Unique)
}
$errLines | Set-Content -LiteralPath $Fails

Write-Host ''
if ($rc -ge 8) {
  Write-Host "Some files failed to copy: $($errLines.Count) error line(s). See $Fails"
  Write-Host 'Keep D: until these are re-copied or re-requested from the county.'
} elseif ($nSrc -ne $nDst) {
  Write-Host "Counts differ. Rerun this script once; if they still differ, check $Log"
} else {
  Write-Host 'Copy complete and file counts match.'
}
