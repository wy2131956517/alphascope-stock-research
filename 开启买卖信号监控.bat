@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem 优先使用项目内虚拟环境，缺失时回退到系统 python
set "PY=python"
if exist "%~dp0.venv\Scripts\python.exe" set "PY=%~dp0.venv\Scripts\python.exe"
"%PY%" -u monitor_signals.py --interval 30
pause
