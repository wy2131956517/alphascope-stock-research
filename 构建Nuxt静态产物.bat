@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY=python"
if exist "%~dp0.venv\Scripts\python.exe" set "PY=%~dp0.venv\Scripts\python.exe"
echo ============================================================
echo   AlphaScope · 导出 JSON 并构建 Nuxt 静态产物
echo ============================================================
"%PY%" -m stock_research.web.export_json all
if errorlevel 1 (
  echo [错误] JSON 导出失败，已中止。
  pause
  exit /b 1
)
cd /d "%~dp0frontend"
call npm run generate
if errorlevel 1 (
  echo [错误] Nuxt 构建失败。
  pause
  exit /b 1
)
echo.
echo 构建完成：frontend\.output\public
echo 正在同步 Nuxt 产物到 docs（覆盖已迁移页面，不影响 reports/data 等目录）…
call node scripts/sync-to-docs.mjs --apply
if errorlevel 1 (
  echo [错误] 同步到 docs 失败，请查看上方日志。
  pause
  exit /b 1
)
echo.
echo 已同步到 docs/，完成。
pause