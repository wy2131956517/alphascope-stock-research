@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0.."

set "PYTHON_EXE=.cache\ai_tools\TradingAgents-CN\.venv\Scripts\python.exe"
if not exist "%PYTHON_EXE%" (
  echo 未找到 TradingAgents-CN 独立环境：%PYTHON_EXE%
  echo 请先完成本地 AI 工具安装。
  pause
  exit /b 1
)

echo 正在通过腾讯免费快照刷新本机 TradingAgents-CN 估值数据...
"%PYTHON_EXE%" "scripts\sync_tacn_tencent_valuation.py" %*
set "EXIT_CODE=%ERRORLEVEL%"

echo.
if "%EXIT_CODE%"=="0" (
  echo 刷新完成。
) else (
  echo 刷新结束，退出码：%EXIT_CODE%
)
pause
exit /b %EXIT_CODE%
