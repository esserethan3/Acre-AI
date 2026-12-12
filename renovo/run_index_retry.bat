@echo off
rem Re-sends only the index pages whose first answer was cut off or unreadable (bigger answer allowance), then collects. A few dollars.
title Index transcription retry
cd /d "%~dp0"
set IDX_MAX_TOKENS=24000
python -m pipeline.idx_transcribe submit "%USERPROFILE%\Downloads\idx_pages"
python -m pipeline.idx_transcribe collect "%USERPROFILE%\Downloads\idx_pages" --wait
echo INDEX retry done>> pipeline\logs\run_all_status.txt
pause
