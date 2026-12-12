@echo off
REM Estimate first: fetches the pages for every v3 target and prints the page count and cost. No API call.
REM Needs the app running (db\restart_app.bat) and Docker up.
cd /d "%~dp0"
python -m pipeline.title_doc_read title\report\v3_targets.json --dry-run > title\report\v3_dryrun.txt 2>&1
type title\report\v3_dryrun.txt
pause
