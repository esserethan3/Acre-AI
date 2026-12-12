@echo off
REM Read the Reagan clerk indexes (E:\Reagan\Reagan County Bulk Data) into load files for the app.
REM A few minutes; the My Passport drive must be plugged in as E:. Writes db\schema\_clerk_load_rg\.
cd /d "%~dp0"
set PY=python
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe
%PY% -m clerk.reagan_idx reagan --out schema\_clerk_load_rg
echo.
echo Done. Tell Claude it finished.
pause
