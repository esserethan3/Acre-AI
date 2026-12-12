@echo off
REM Re-run the Andrews (48003) steps that stopped on 7 Nov at lease_rule (text-encoding crash, now fixed):
REM depth and royalty terms -> holders -> value -> opportunity -> availability -> coverage -> lease gaps.
REM Safe while the lease OCR run is going; takes a few minutes.
cd /d "%~dp0"
python -m pipeline 48003 run --from lease_rule
echo.
echo Done.
pause
