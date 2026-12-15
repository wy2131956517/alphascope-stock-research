@echo off
chcp 65001 >nul
cd /d "%~dp0"
python -u monitor_signals.py --interval 30
pause
