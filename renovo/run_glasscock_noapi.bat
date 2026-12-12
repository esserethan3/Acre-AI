@echo off
REM Lease OCR + rules + re-score for Glasscock (48173). No Claude API calls (-NoApi).
REM Needs the My Passport drive plugged in as E: (E:\Glasscock). Progress: db\pipeline\logs\run_all_status.txt
REM OCR priority-1 leases, rules, re-score, then the rest. Safe to stop and rerun.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File pipeline\run_county.ps1 -Fips 48173 -ImageRoot "E:\Glasscock" -NoApi
echo.
echo Done. See db\pipeline\logs\run_all_status.txt
pause
