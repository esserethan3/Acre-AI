@echo off
rem Test: transcribe 20 handwritten index pages (Downloads\idx_test) with Claude, about $1. Results in Downloads\idx_test\out
cd /d "%~dp0"
python -m pipeline.idx_transcribe test "%USERPROFILE%\Downloads\idx_test"
pause
