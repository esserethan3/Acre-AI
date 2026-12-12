@echo off
rem Re-check the 100 hand-read leases with the corrected 16k excerpt with riders (about $1.50).
title Lease excerpt test
cd /d "%~dp0"
set LEASE_API_EXCERPT=1
set LEASE_API_EFFORT=low
set LEASE_API_THINKING=off
python -m pipeline.eval_models --models claude-sonnet-5-5 --tag excerpt16
echo EXCERPT16 test done>> pipeline\logs\run_all_status.txt
pause
