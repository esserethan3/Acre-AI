@echo off
rem Martin 1883-1978 handwritten index books (combined books 1, 2-3, 4-5 + direct halves of 6-11, ~3,700 pages) -> Claude batch with the cheaper settings, about $45.
title Index transcription pre-1979 - leave this window open
set IDX_THINKING=off
set IDX_EFFORT=low
set IDX_MAX_TOKENS=16000
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0pipeline\run_index_transcribe.ps1" -Set pre1979
pause
