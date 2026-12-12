@echo off
rem Sends queued low-confidence leases to the Claude API, then re-scores. Scope comes from pipeline\lease_api_scope.txt (1 = newest per tract, 3 = all).
cd /d "%~dp0"
python -m pipeline.lease_api 48317 --dry-run
python -m pipeline 48317 run --from lease_api
pause
