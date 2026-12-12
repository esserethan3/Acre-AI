@echo off
REM Launcher for copy_glasscock.ps1 (all logic lives there). Safe to stop and rerun.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0copy_glasscock.ps1"
echo.
pause
