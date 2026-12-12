@echo off
REM Read the Glasscock clerk XML index (E:\Glasscock, one XML per document) into load files for the app.
REM About 30-60 minutes; the My Passport drive must be plugged in as E:. Writes db\schema\_clerk_load_gc\.
cd /d "%~dp0"
set PY=python
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe
%PY% -m clerk.kofile_xml glasscock --out schema\_clerk_load_gc
echo.
echo Done. Tell Claude it finished.
pause
