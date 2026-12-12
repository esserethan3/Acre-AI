# Refresh RRC drilling permits, pending applications and drilling pads.
# 1. Download into Downloads: the RRC "Drilling Permit Master and Trailer, Daily File" and
#    "Drilling Permits Pending Approval" zips (mft.rrc.texas.gov). The monthly zip
#    RRC_drilling_permits_daf420_*.zip stays as the base.
# 2. Run this from the db folder:  powershell -ExecutionPolicy Bypass -File refresh_permits.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$py = if (Test-Path ".venv\Scripts\python.exe") { ".venv\Scripts\python.exe" } else { "python" }
& $py load\permit_extract.py --auto-daily
& $py load\permit_pending_extract.py
docker exec permian-db psql -U permian -d permian -f /schema/_permit_load/_load.sql
docker exec permian-db psql -U permian -d permian -f /schema/038_permit_pending.sql
docker exec permian-db psql -U permian -d permian -f /schema/036_permit_pad.sql
Write-Host "Permits, pending applications and pads refreshed. No app restart needed."
