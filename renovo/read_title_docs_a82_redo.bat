@echo off
REM Re-reads the A-82 documents (the first run told the reader the wrong township) and reads the one new A-776 target (DR 85/423).
REM About $3. Needs the app running. Log: title\report\v3_read_log.txt
cd /d "%~dp0"
python -m pipeline.title_doc_read title\report\v3_targets.json --only A-82 --redo >> title\report\v3_read_log.txt 2>&1
python -m pipeline.title_doc_read title\report\v3_targets.json --only A-776 >> title\report\v3_read_log.txt 2>&1
type title\report\v3_read_log.txt
pause
