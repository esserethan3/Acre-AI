@echo off
rem Sends Winkler leases already scanned and waiting for Claude (the 1,228 that failed on credit) as a batch now, then re-scores Winkler.
title Winkler lease batch
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0pipeline\run_lease_batch.ps1" -Fips 48495 -NoWait
pause
