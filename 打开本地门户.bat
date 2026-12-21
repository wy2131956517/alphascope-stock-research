@echo off
chcp 65001 >nul
title AlphaScope 本地门户
cd /d "%~dp0"
set "PY=python"
if exist "%~dp0.venv\Scripts\python.exe" set "PY=%~dp0.venv\Scripts\python.exe"
echo ============================================================
echo   AlphaScope 本地门户预览（静态产物 + 本地 API）
echo   地址：http://127.0.0.1:8000/portal/
echo   提示：不要直接双击 docs\index.html；浏览器 file:// 限制无法加载模块脚本
echo   关闭本窗口即可停止服务
echo ============================================================
powershell -NoProfile -Command "try{$r=Invoke-WebRequest 'http://127.0.0.1:8000/portal/' -UseBasicParsing -TimeoutSec 2; if($r.StatusCode -eq 200){exit 0}}catch{}; exit 1"
if not errorlevel 1 (
  echo 本地门户已经在运行，直接打开浏览器。
  start "" "http://127.0.0.1:8000/portal/"
  timeout /t 2 >nul
  exit /b 0
)
echo.
echo 正在启动本地服务，首次可能需要 30~60 秒，请勿关闭本窗口...
echo 服务就绪后会自动打开浏览器；如果浏览器先提示无法连接，稍等后刷新即可。
rem 后台轮询端口，服务就绪后再打开浏览器（最多等 180 秒）
start "" powershell -NoProfile -WindowStyle Hidden -Command "$u='http://127.0.0.1:8000/portal/'; for($i=0;$i -lt 180;$i++){ try { $r=Invoke-WebRequest -Uri $u -UseBasicParsing -TimeoutSec 2; if($r.StatusCode -eq 200){ break } } catch {}; Start-Sleep -Seconds 1 }; Start-Process $u"
"%PY%" web_app.py --no-build --port 8000
echo.
echo 本地服务已停止。
pause