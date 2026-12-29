"""Launch run_realtime_daemon.ps1 without ever creating a console window.

Used by the 'AlphaScope 盘中模拟实盘守护' scheduled task. PowerShell's
-WindowStyle Hidden still flashes a console window for ~1s when launched by
Task Scheduler; CREATE_NO_WINDOW prevents the console from being created at all.
"""
import subprocess
from pathlib import Path

PS = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
SCRIPT = str(Path(__file__).resolve().parent / "run_realtime_daemon.ps1")
CREATE_NO_WINDOW = 0x08000000

subprocess.Popen(
    [PS, "-NoProfile", "-WindowStyle", "Hidden",
     "-ExecutionPolicy", "Bypass", "-File", SCRIPT],
    creationflags=CREATE_NO_WINDOW,
    close_fds=True,
)
