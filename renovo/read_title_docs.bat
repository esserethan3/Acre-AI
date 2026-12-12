@echo off
REM Reads the v3 target documents with the Claude API (uses ANTHROPIC_API_KEY on this PC). Safe to rerun: skips what is already read.
REM Needs the app running (db\restart_app.bat) and Docker up. Log: title\report\v3_read_log.txt
cd /d "%~dp0"
python -m pipeline.title_doc_read title\report\v3_targets.json >> title\report\v3_read_log.txt 2>&1
type title\report\v3_read_log.txt
pause
