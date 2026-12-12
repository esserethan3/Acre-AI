@echo off
rem Martin 1979-1992 handwritten index books (grantor half) -> Claude batch transcription, about $60. Leave this window open.
title Index transcription - leave this window open
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0pipeline\run_index_transcribe.ps1"
pause
