@echo off
rem Checks the Claude batch path on 10 leases (about $0.10). Progress: pipeline\logs\run_all_status.txt
title Lease batch test
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0pipeline\run_lease_batch.ps1" -Test
pause
