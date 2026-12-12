@echo off
rem Reads the whole lease queue with the Claude Batches API (about $65), then re-scores.
rem Waits for run_martin_all to finish the lease OCR first. Leave this window open. Progress: pipeline\logs\run_all_status.txt
title Lease batch - leave this window open
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0pipeline\run_lease_batch.ps1" %*
pause
