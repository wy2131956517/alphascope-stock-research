# AlphaScope paper-trading background daemon entry (called by the logon scheduled task).
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root

$cache = Join-Path $root ".cache"
if (-not (Test-Path -LiteralPath $cache)) { New-Item -ItemType Directory -Path $cache | Out-Null }

$existing = Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" |
    Where-Object { $_.CommandLine -and $_.CommandLine -match "realtime_paper\.py" -and $_.CommandLine -match "--loop" }
if ($existing) { exit 0 }

$py = Join-Path $root ".venv\Scripts\python.exe"
$outLog = Join-Path $cache "realtime_paper_loop.log"
$errLog = Join-Path $cache "realtime_paper_loop.err.log"

if ((Test-Path -LiteralPath $outLog) -and ((Get-Item -LiteralPath $outLog).Length -gt 5MB)) {
    Move-Item -LiteralPath $outLog -Destination "$outLog.old" -Force
}

Start-Process -FilePath $py `
    -ArgumentList "-u", "realtime_paper.py", "--loop", "--interval", "5", "--record-quotes", "--sync-remote" `
    -WorkingDirectory $root `
    -WindowStyle Hidden `
    -RedirectStandardOutput $outLog `
    -RedirectStandardError $errLog