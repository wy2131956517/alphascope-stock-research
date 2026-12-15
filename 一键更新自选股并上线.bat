@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem 优先使用项目内虚拟环境，缺失时回退到系统 python
set "PY=python"
if exist "%~dp0.venv\Scripts\python.exe" set "PY=%~dp0.venv\Scripts\python.exe"
echo ============================================================
echo   AlphaScope v4.0 · 一键更新同花顺自选股并上线 (0 Token)
echo ============================================================
echo.
set /p LIMIT=请输入要分析的自选股前 N 只（直接回车默认 30）：
if "%LIMIT%"=="" set LIMIT=30
echo.
echo 正在调用本地完整引擎分析前 %LIMIT% 只自选股（含 A+H 联动、情绪/质押/两融/周期排雷）...
echo.
"%PY%" -u publish_stocks.py --ths-auto --limit %LIMIT% --workers 4 --no-cache --push
echo.
if %ERRORLEVEL% EQU 0 (
    echo [完成] 全部研报已更新并推送上线！
    echo 门户地址：https://wy2131956517.github.io/alphascope-stock-research/
) else (
    echo [提示] 运行过程出现异常，请检查上方输出信息。
)
pause
