@echo off
rem Runs every remaining Martin pipeline step unattended (about a day). Progress: pipeline\logs\run_all_status.txt
title Martin pipeline - leave this window open
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0pipeline\run_all.ps1" %*
pause
