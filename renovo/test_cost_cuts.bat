@echo off
rem Accuracy check of the cheaper settings (excerpts, no thinking, low effort): 100 hand-read leases + 20 index pages. Under $1.
title Cost-cut test
cd /d "%~dp0"
set LEASE_API_EXCERPT=1
set LEASE_API_EFFORT=low
set LEASE_API_THINKING=off
python -m pipeline.eval_models --models claude-sonnet-5-5 --tag excerpt-low
set IDX_THINKING=off
set IDX_EFFORT=low
python -m pipeline.idx_transcribe test "%USERPROFILE%\Downloads\idx_test"
echo COSTTEST done>> pipeline\logs\run_all_status.txt
pause
