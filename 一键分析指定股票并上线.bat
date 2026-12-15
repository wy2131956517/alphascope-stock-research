@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem 优先使用项目内虚拟环境，缺失时回退到系统 python
set "PY=python"
if exist "%~dp0.venv\Scripts\python.exe" set "PY=%~dp0.venv\Scripts\python.exe"
echo ============================================================
echo   AlphaScope v4.0 · 一键分析指定股票并上线 (0 Token)
echo ============================================================
echo.
set /p STOCKS=请输入股票名称或代码（空格分隔，例如：沪电股份 兆易创新 00700）：
if "%STOCKS%"=="" (
    echo 未输入任何股票，已退出。
    pause
    exit /b 1
)
echo.
echo 正在调用本地完整引擎深度分析：%STOCKS% ...
echo.
"%PY%" -u publish_stocks.py --stocks %STOCKS% --no-cache --push
echo.
if %ERRORLEVEL% EQU 0 (
    echo [完成] 指定股票研报已生成并同步上线！
    echo 门户地址：https://wy2131956517.github.io/alphascope-stock-research/
) else (
    echo [提示] 运行过程出现异常，请检查上方输出信息。
)
pause
