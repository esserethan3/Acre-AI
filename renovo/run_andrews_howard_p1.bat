@echo off
REM One-night run (about 9 hours): priority-1 leases only (newest leases per tract), Andrews (48003) then Howard (48227).
REM Lease OCR -> rules -> re-score (verdicts, availability, coverage, lease gaps). No Claude API calls.
REM Needs E:\Andrews and E:\Howard. Progress: db\pipeline\logs\run_all_status.txt. Safe to stop and rerun.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File pipeline\run_county.ps1 -Fips 48003 -ImageRoot "E:\Andrews" -NoApi -MaxPriority 1
powershell -NoProfile -ExecutionPolicy Bypass -File pipeline\run_county.ps1 -Fips 48227 -ImageRoot "E:\Howard" -NoApi -MaxPriority 1
echo.
echo Done. See db\pipeline\logs\run_all_status.txt
pause
