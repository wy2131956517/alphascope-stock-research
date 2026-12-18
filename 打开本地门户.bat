@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY=python"
if exist "%~dp0.venv\Scripts\python.exe" set "PY=%~dp0.venv\Scripts\python.exe"
echo ============================================================
echo   AlphaScope 本地门户预览（静态产物 + 本地 API）
echo   地址：http://127.0.0.1:8000/portal/
echo   提示：不要直接双击 docs\index.html；浏览器 file:// 限制无法加载模块脚本
echo   关闭本窗口即可停止服务
echo ============================================================
start "" powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 2; Start-Process 'http://127.0.0.1:8000/portal/'"
"%PY%" web_app.py --no-build --port 8000
pause