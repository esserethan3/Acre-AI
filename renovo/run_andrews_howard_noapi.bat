@echo off
REM Lease OCR + rules + re-score for Andrews (48003), then Howard (48227). No Claude API calls (-NoApi).
REM Needs the My Passport drive plugged in as E: (E:\Andrews, E:\Howard). Progress: db\pipeline\logs\run_all_status.txt
REM Each county: OCR priority-1 leases, rules, re-score, then OCR the rest, rules, re-score. Safe to stop and rerun.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File pipeline\run_county.ps1 -Fips 48003 -ImageRoot "E:\Andrews" -NoApi
powershell -NoProfile -ExecutionPolicy Bypass -File pipeline\run_county.ps1 -Fips 48227 -ImageRoot "E:\Howard" -NoApi
echo.
echo Done. See db\pipeline\logs\run_all_status.txt
pause
