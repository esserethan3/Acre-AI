@echo off
title Martin pre-1993 leases
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File pipeline\run_martin_old_leases.ps1
pause
