@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在启动 AlphaScope 盘中模拟实盘（交易时段每 5 秒刷新，按 Ctrl+C 停止）...
".venv\Scripts\python.exe" realtime_paper.py --loop --interval 5 --record-quotes
pause