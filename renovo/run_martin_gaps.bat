@echo off
rem Martin 1979-1992: starts the deed-page OCR and puts the 1979-1990 deed-of-trust and deed volumes first in the book OCR.
title Martin gaps
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0pipeline\run_martin_gaps.ps1"
pause
