@echo off
rem Compares Claude models on 100 hand-read leases (about $1-2). Result: pipeline\logs\model_eval_summary.txt
cd /d "%~dp0"
python -m pipeline.eval_models
pause
