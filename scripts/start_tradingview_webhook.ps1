$ErrorActionPreference = "Stop"

Set-Location (Resolve-Path (Join-Path $PSScriptRoot ".."))
$env:TRADINGVIEW_PUBLIC_MODE = "1"

& ".\.venv\Scripts\python.exe" -m stock_research.integrations.webhook_server --host 127.0.0.1 --port 8010
