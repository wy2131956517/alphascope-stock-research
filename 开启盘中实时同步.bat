@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================================
echo   AlphaScope · 盘中 0-Token 自动实时同步守护 (默认每10分钟)
echo ============================================================
echo.
echo 说明：
echo   1. 网页看板打开后已自带【15秒自动刷新】实时股价/涨跌幅/PE/空间
echo   2. 本窗口在交易时段每 10 分钟后台全量重算 K线/MACD/板块轮动/主力资金 并上线
echo   3. 全程 0 Token 消耗，不占用任何 AI 额度，最小化挂在后台即可
echo.
python -u live_sync.py --interval 10 --limit 30
pause
