@echo off
rem Double-click to inspect a county clerk's records drive (read-only) and build the sample pack.
rem Keep this file next to inspect_drive.py.
setlocal
cd /d "%~dp0"

set "PY="
where py >nul 2>nul && set "PY=py"
if not defined PY (where python >nul 2>nul && set "PY=python")
if not defined PY (
  echo Python is not installed on this computer.
  echo Open PowerShell and run:   winget install -e --id Python.Python.3.12
  echo then close this window and double-click this file again.
  pause
  exit /b 1
)

set /p COUNTY=County name (for example Martin):
set /p DRIVE=Drive letter of the county's stick (for example E):
%PY% inspect_drive.py "%COUNTY%" "%DRIVE%"
echo.
pause
