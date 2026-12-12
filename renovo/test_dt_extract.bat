@echo off
rem Spot check: read 8 four-page chunks of Deed of Trust vol 85 (pages 9-40) with Claude (about $0.10) and estimate the full cost.
title DT reader test
cd /d "%~dp0"
python -m pipeline.dt_extract test --vol 85 --start 9 --chunks 8 > pipeline\logs\dt_extract_test.txt 2>&1
type pipeline\logs\dt_extract_test.txt
echo DT test done>> pipeline\logs\run_all_status.txt
pause
