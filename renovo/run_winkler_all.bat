@echo off
rem Winkler: lease OCR from E:\Winkler (plug in the drive), rules, Claude batch reading, re-score. Waits for the Martin run first.
rem Leave this window open. Progress: pipeline\logs\run_all_status.txt
title Winkler pipeline - leave this window open
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0pipeline\run_county.ps1" -Fips 48495 -ImageRoot "E:\Winkler" -WaitForMartin %*
pause
