@echo off
rem Re-runs the model comparison for Haiku only (same 100 leases; about $0.10). Result: pipeline\logs\model_eval_summary.txt
cd /d "%~dp0"
python -m pipeline.eval_models --models claude-haiku-5-5
pause
