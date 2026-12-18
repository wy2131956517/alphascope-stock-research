@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY=python"
if exist "%~dp0.venv\Scripts\python.exe" set "PY=%~dp0.venv\Scripts\python.exe"
echo ============================================================
echo   AlphaScope 前端开发（Nuxt 4）· 启动前先导出 JSON 契约
echo ============================================================
"%PY%" -m stock_research.web.export_json all
if errorlevel 1 (
  echo [错误] JSON 导出失败，已中止。
  pause
  exit /b 1
)
cd /d "%~dp0frontend"
if not exist node_modules (
  echo 首次运行，正在安装前端依赖（使用国内镜像）...
  call npm install --registry=https://registry.npmmirror.com --no-audit --no-fund
)
echo.
echo 开发服务器启动后请访问：http://localhost:3000/alphascope-stock-research/
call npm run dev
pause