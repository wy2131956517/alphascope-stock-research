"""本机 AI 服务控制。

只允许操作代码中固定的服务和固定命令，不接受前端传入的可执行文件、命令参数或
Shell 表达式。服务状态来自 Docker、端口、PID 文件和固定日志文件，适合个人本机
门户使用；该模块不提供任意进程执行能力。
"""

from __future__ import annotations

import os
import re
import shutil
import socket
import subprocess
import threading
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from ..config import PROJECT_ROOT

IS_WINDOWS = os.name == "nt"

AI_TOOLS_DIR = Path(os.getenv("ALPHASCOPE_AI_TOOLS_DIR", PROJECT_ROOT / ".cache" / "ai_tools"))
TACN_DIR = Path(os.getenv("TRADINGAGENTS_CN_DIR", AI_TOOLS_DIR / "TradingAgents-CN"))
TACN_PYTHON = TACN_DIR / ".venv" / "Scripts" / "python.exe"
TACN_WEB_DIR = TACN_DIR / "frontend"

ASTOCK_DIR = Path(os.getenv("TRADINGAGENTS_ASTOCK_DIR", AI_TOOLS_DIR / "TradingAgents-astock"))
ASTOCK_PYTHON = AI_TOOLS_DIR / "venvs" / "astock" / "Scripts" / "python.exe"
ASTOCK_APP = ASTOCK_DIR / "web" / "app.py"

VIBE_EXE = AI_TOOLS_DIR / "venvs" / "vibe" / "Scripts" / "vibe-trading.exe"
AIHF_EXE = AI_TOOLS_DIR / "venvs" / "aihf" / "Scripts" / "aihf.exe"
LAUNCHER_DIR = AI_TOOLS_DIR / "launchers"

DOCKER_EXE = os.getenv("DOCKER_EXE") or shutil.which("docker") or (
    r"C:\Program Files\Docker\Docker\resources\bin\docker.exe"
)
DOCKER_DESKTOP_EXE = r"C:\Program Files\Docker\Docker\Docker Desktop.exe"

LOG_DIR = AI_TOOLS_DIR / "service-logs"
PID_DIR = AI_TOOLS_DIR / "run"

# Windows 进程创建参数：不弹黑窗、独立进程组，关闭门户后服务可继续运行。
_CREATE_NO_WINDOW = 0x08000000
_DETACHED_PROCESS = 0x00000008
_CREATE_NEW_PROCESS_GROUP = 0x00000200
_CREATE_NEW_CONSOLE = 0x00000010

_LOCKS: dict[str, threading.Lock] = defaultdict(threading.Lock)

LOCAL_HOSTNAMES = {"localhost", "127.0.0.1", "::1", "testserver"}
LOCAL_CLIENT_HOSTS = {"127.0.0.1", "::1", "testclient"}


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _run(
    args: list[str],
    *,
    timeout: int = 12,
    cwd: Path | None = None,
) -> tuple[int, str, str]:
    """执行固定命令；永不使用 shell=True。"""
    creationflags = _CREATE_NO_WINDOW if IS_WINDOWS else 0
    try:
        proc = subprocess.run(
            args,
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=creationflags,
            check=False,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except FileNotFoundError:
        return 127, "", f"可执行文件不存在：{args[0]}"
    except subprocess.TimeoutExpired:
        return 124, "", "命令执行超时"
    except Exception as exc:  # noqa: BLE001 - 状态接口需要把本机异常转成可读详情
        return 1, "", str(exc)


def _popen_detached(args: list[str], *, cwd: Path, log_path: Path, env: dict[str, str] | None = None) -> int:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("ab") as log_fh:
        log_fh.write(f"\n===== {_now()} 启动 =====\n".encode("utf-8"))
        kwargs: dict[str, Any] = {
            "cwd": str(cwd),
            "stdin": subprocess.DEVNULL,
            "stdout": log_fh,
            "stderr": subprocess.STDOUT,
            "env": env or os.environ.copy(),
            "close_fds": True,
        }
        if IS_WINDOWS:
            kwargs["creationflags"] = (
                _CREATE_NO_WINDOW | _DETACHED_PROCESS | _CREATE_NEW_PROCESS_GROUP
            )
        proc = subprocess.Popen(args, **kwargs)  # noqa: S603 - 参数为代码内固定列表
    return proc.pid


def _write_console_launcher(service_id: str, spec: dict[str, Any]) -> Path:
    """生成固定命令的 .bat，并用独立终端打开；不接受前端传入命令。"""
    LAUNCHER_DIR.mkdir(parents=True, exist_ok=True)
    launcher = LAUNCHER_DIR / f"{service_id}.bat"
    command = subprocess.list2cmdline([str(spec["executable"]), *spec.get("args", [])])
    content = (
        "@echo off\r\n"
        "chcp 65001 >nul\r\n"
        f"title {spec['name']}\r\n"
        f"cd /d \"{spec['cwd']}\"\r\n"
        f"{command}\r\n"
        "echo.\r\n"
        "echo [AlphaScope] 命令已结束，窗口保留；可关闭本窗口。\r\n"
    )
    launcher.write_text(content, encoding="utf-8")
    return launcher


def _open_console(launcher: Path, *, cwd: Path) -> None:
    if not IS_WINDOWS:
        raise RuntimeError("终端快捷启动目前仅支持 Windows")
    comspec = os.environ.get("COMSPEC") or "cmd.exe"
    subprocess.Popen(  # noqa: S603 - 仅执行代码生成的固定 .bat
        [comspec, "/k", str(launcher)],
        cwd=str(cwd),
        stdin=None,
        stdout=None,
        stderr=None,
        close_fds=True,
        creationflags=_CREATE_NEW_CONSOLE,
    )


def _port_open(port: int, host: str = "127.0.0.1", timeout: float = 0.45) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout)
        return sock.connect_ex((host, port)) == 0


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if not IS_WINDOWS:
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    import ctypes

    process_query_limited_information = 0x1000
    still_active = 259
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = kernel32.OpenProcess(process_query_limited_information, False, pid)
    if not handle:
        return False
    try:
        exit_code = ctypes.c_ulong(0)
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
            return False
        return exit_code.value == still_active
    finally:
        kernel32.CloseHandle(handle)


def _process_command_line(pid: int) -> str:
    if not IS_WINDOWS or pid <= 0:
        return ""
    powershell = shutil.which("powershell.exe") or "powershell.exe"
    rc, out, _ = _run(
        [
            powershell,
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            f"(Get-CimInstance Win32_Process -Filter \"ProcessId={pid}\").CommandLine",
        ],
        timeout=6,
    )
    return out if rc == 0 else ""


def _listening_pids(port: int) -> list[int]:
    if not IS_WINDOWS:
        return []
    rc, out, _ = _run(["netstat", "-ano", "-p", "tcp"], timeout=6)
    if rc != 0:
        return []
    pattern = re.compile(rf"TCP\s+[\d.\[\]]+:{port}\s+[\d.\[\]:]+\s+LISTENING\s+(\d+)", re.I)
    pids: list[int] = []
    for line in out.splitlines():
        match = pattern.search(line.strip())
        if match:
            pid = int(match.group(1))
            if pid not in pids:
                pids.append(pid)
    return pids


def _read_pid(pid_file: Path) -> int | None:
    try:
        value = pid_file.read_text(encoding="utf-8").strip()
        pid = int(value)
        return pid if pid > 0 else None
    except (FileNotFoundError, ValueError, OSError):
        return None


def _write_pid(pid_file: Path, pid: int) -> None:
    pid_file.parent.mkdir(parents=True, exist_ok=True)
    pid_file.write_text(str(pid), encoding="utf-8")


def _clear_pid(pid_file: Path) -> None:
    try:
        pid_file.unlink(missing_ok=True)
    except OSError:
        pass


def _tail_text(text: str, max_chars: int = 12_000) -> str:
    if len(text) <= max_chars:
        return text
    return "…（仅显示最后部分）…\n" + text[-max_chars:]


def _tail_file(path: Path, max_bytes: int = 120_000) -> str:
    try:
        size = path.stat().st_size
        with path.open("rb") as fh:
            if size > max_bytes:
                fh.seek(-max_bytes, os.SEEK_END)
            raw = fh.read()
        return _tail_text(raw.decode("utf-8", errors="replace"))
    except FileNotFoundError:
        return "暂无日志。"
    except OSError as exc:
        return f"读取日志失败：{exc}"


def _docker(*args: str, timeout: int = 15) -> tuple[int, str, str]:
    if not Path(str(DOCKER_EXE)).exists() and not shutil.which(str(DOCKER_EXE)):
        return 127, "", "未找到 Docker 可执行文件"
    return _run([str(DOCKER_EXE), *args], timeout=timeout)


def _docker_running() -> tuple[bool, str]:
    rc, out, err = _docker("info", "--format", "{{.ServerVersion}}", timeout=8)
    if rc == 0:
        return True, f"Docker Engine {out}".strip()
    return False, err or "Docker 引擎未启动"


def _container_state(name: str) -> tuple[str, str]:
    fmt = "{{.State.Running}}|{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}"
    rc, out, err = _docker("inspect", "-f", fmt, name, timeout=8)
    if rc != 0:
        if "No such object" in err or "No such container" in err:
            return "missing", "容器尚未创建"
        return "unavailable", err or "无法读取容器状态"
    running_text, _, health = out.partition("|")
    running = running_text.strip().lower() == "true"
    health = health.strip()
    if running and health not in {"", "none", "healthy"}:
        return "starting", f"容器运行中，健康检查：{health}"
    if running:
        return "running", "容器运行中" + ("，健康检查通过" if health == "healthy" else "")
    return "stopped", "容器已停止"


def _process_state(
    *,
    port: int,
    pid_file: Path,
    log_file: Path,
    marker: str,
    start_grace_seconds: int = 240,
) -> tuple[str, str, int | None]:
    pid = _read_pid(pid_file)
    if _port_open(port):
        return "running", f"端口 {port} 正在监听" + (f" · PID {pid}" if pid else ""), pid

    if pid and _pid_alive(pid):
        age = time.time() - pid_file.stat().st_mtime if pid_file.exists() else 9999
        if age < start_grace_seconds:
            return "starting", f"进程启动中，端口 {port} 尚未就绪 · PID {pid}", pid
        return "error", f"进程存在但端口 {port} 未监听 · PID {pid}", pid

    if pid:
        _clear_pid(pid_file)
    # 进程和端口都已退出时按“已停止”展示；历史日志中的定时任务异常不等于当前进程仍启动失败。
    return "stopped", "已停止（可查看日志了解上次运行情况）", None


def _stop_marked_process(
    *,
    port: int,
    pid_file: Path,
    marker: str,
    pid_marker: str | None = None,
) -> str:
    candidate_pids: list[int] = []
    pid = _read_pid(pid_file)
    expected_pid_marker = (pid_marker or marker).lower()
    if pid and _pid_alive(pid):
        cmd = _process_command_line(pid)
        if expected_pid_marker in cmd.lower():
            candidate_pids.append(pid)
        else:
            _clear_pid(pid_file)

    for listener_pid in _listening_pids(port):
        if listener_pid in candidate_pids:
            continue
        cmd = _process_command_line(listener_pid)
        if marker.lower() in cmd.lower():
            candidate_pids.append(listener_pid)

    if not candidate_pids:
        if _port_open(port):
            raise RuntimeError(f"端口 {port} 被其他程序占用，为避免误杀未执行停止")
        _clear_pid(pid_file)
        return "进程未运行"

    for stop_pid in candidate_pids:
        rc, _, err = _run(["taskkill", "/PID", str(stop_pid), "/T", "/F"], timeout=12)
        if rc != 0 and _pid_alive(stop_pid):
            raise RuntimeError(err or f"停止进程 {stop_pid} 失败")

    deadline = time.time() + 35
    while time.time() < deadline and _port_open(port):
        time.sleep(0.5)

    still_listeners = _listening_pids(port)
    if _port_open(port) and still_listeners:
        raise RuntimeError(f"停止命令已执行，但端口 {port} 仍被进程 {still_listeners} 占用")

    _clear_pid(pid_file)
    return "已停止"


def _service_base(
    service_id: str,
    name: str,
    group: str,
    description: str,
    *,
    port: int | None = None,
    url: str | None = None,
    log_available: bool = False,
    can_stop: bool = True,
    can_restart: bool = True,
    kind: str = "service",
    link_label: str | None = None,
) -> dict[str, Any]:
    return {
        "id": service_id,
        "name": name,
        "group": group,
        "description": description,
        "kind": kind,
        "status": "stopped",
        "status_text": "已停止",
        "running": False,
        "starting": False,
        "can_start": True,
        "can_stop": can_stop,
        "can_restart": can_restart,
        "url": url,
        "link_label": link_label,
        "port": port,
        "detail": "",
        "log_available": log_available,
    }


def _process_specs() -> dict[str, dict[str, Any]]:
    """固定的本机常驻进程服务；不接受前端覆盖启动参数。"""
    tacn_env = {
        "PYTHONUNBUFFERED": "1",
        "PYTHONIOENCODING": "utf-8",
        "TRADINGAGENTS_API_PORT": "8010",
    }
    return {
        "tradingagents-api": {
            "name": "TradingAgents-CN API",
            "group": "TradingAgents-CN",
            "description": "AI 投研团队后端；首次启动需要加载较多依赖，可能等待 1–3 分钟。",
            "port": 8010,
            "url": "http://127.0.0.1:8010/docs",
            "pid_file": PID_DIR / "tradingagents-cn-api.pid",
            "log_file": LOG_DIR / "tradingagents-cn-api.log",
            "marker": "app.main:app",
            "executable": TACN_PYTHON,
            "cwd": TACN_DIR,
            "args": [
                str(TACN_PYTHON), "-m", "uvicorn", "app.main:app",
                "--host", "127.0.0.1", "--port", "8010",
            ],
            "env": tacn_env,
            "required_paths": [TACN_PYTHON],
        },
        "astock-web": {
            "name": "TradingAgents-Astock",
            "group": "A 股 Agent 工具",
            "description": "面向 A 股数据的 TradingAgents Streamlit 网页。",
            "port": 8501,
            "url": "http://127.0.0.1:8501",
            "pid_file": PID_DIR / "astock-web.pid",
            "log_file": LOG_DIR / "astock-web.log",
            "marker": "streamlit run",
            "executable": ASTOCK_PYTHON,
            "cwd": ASTOCK_DIR,
            "args": [
                str(ASTOCK_PYTHON), "-m", "streamlit", "run", str(ASTOCK_APP),
                "--server.address", "127.0.0.1",
                "--server.port", "8501",
                "--server.headless", "true",
                "--browser.gatherUsageStats", "false",
            ],
            "env": {"PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"},
            "required_paths": [ASTOCK_PYTHON, ASTOCK_APP],
        },
        "tacn-web": {
            "name": "TradingAgents-CN 网页",
            "group": "TradingAgents-CN",
            "description": "TradingAgents-CN 官方可视化控制台，自动代理到本机 8010 API。",
            "port": 3010,
            "url": "http://127.0.0.1:3010",
            "pid_file": PID_DIR / "tacn-web.pid",
            "log_file": LOG_DIR / "tacn-web.log",
            "marker": "vite",
            "pid_marker": "npm.cmd",
            "executable": os.environ.get("COMSPEC") or "cmd.exe",
            "cwd": TACN_WEB_DIR,
            "args": [
                os.environ.get("COMSPEC") or "cmd.exe", "/c", "npm.cmd",
                "run", "dev", "--", "--host", "127.0.0.1", "--port", "3010",
            ],
            "env": {
                "VITE_API_TARGET": "http://127.0.0.1:8010",
                "VITE_PORT": "3010",
                "BROWSER": "none",
            },
            "required_paths": [TACN_WEB_DIR / "package.json", TACN_WEB_DIR / "node_modules"],
        },
    }


def _terminal_specs() -> dict[str, dict[str, Any]]:
    """打开独立终端使用的固定 CLI 工具；不是常驻 HTTP 服务。"""
    return {
        "vibe-cli": {
            "name": "Vibe-Trading CLI",
            "group": "命令行 Agent",
            "description": "开源交易研究命令行工具；点击后在独立终端窗口启动。",
            "executable": VIBE_EXE,
            "cwd": AI_TOOLS_DIR,
            "args": [],
            "required_paths": [VIBE_EXE],
        },
        "aihf-cli": {
            "name": "AI Hedge Fund CLI",
            "group": "命令行 Agent",
            "description": "多 Agent 投资研究命令行工具；点击后在独立终端窗口启动。",
            "executable": AIHF_EXE,
            "cwd": AI_TOOLS_DIR,
            "args": [],
            "required_paths": [AIHF_EXE],
        },
    }


def list_services() -> list[dict[str, Any]]:
    docker_ok, docker_detail = _docker_running()

    docker_item = _service_base(
        "docker",
        "Docker 引擎",
        "基础环境",
        "MongoDB、Redis 等容器的运行基础。",
        can_stop=False,
        can_restart=False,
    )
    docker_item.update(
        status="running" if docker_ok else "stopped",
        status_text="运行中" if docker_ok else "未启动",
        running=docker_ok,
        detail=docker_detail,
        can_start=IS_WINDOWS and Path(DOCKER_DESKTOP_EXE).exists() and not docker_ok,
    )

    mongo_item = _service_base(
        "mongo",
        "MongoDB",
        "TradingAgents-CN",
        "交易 Agent 的账户、配置和分析记录数据库。",
        port=27017,
        log_available=True,
    )
    redis_item = _service_base(
        "redis",
        "Redis",
        "TradingAgents-CN",
        "任务队列、缓存和实时状态存储。",
        port=6379,
        log_available=True,
    )

    if not docker_ok:
        for item in (mongo_item, redis_item):
            item.update(
                status="unavailable",
                status_text="等待 Docker",
                detail="请先启动 Docker 引擎",
                running=False,
                can_start=False,
                can_stop=False,
                can_restart=False,
            )
    else:
        for item, container, port in (
            (mongo_item, "ta-mongo", 27017),
            (redis_item, "ta-redis", 6379),
        ):
            status, detail = _container_state(container)
            port_ok = _port_open(port)
            running = status == "running" or port_ok
            if port_ok and status != "missing":
                status = "running"
                detail = f"{detail} · 端口 {port} 可连接"
            item.update(
                status=status,
                status_text={
                    "running": "运行中",
                    "starting": "启动中",
                    "stopped": "已停止",
                    "missing": "未创建",
                    "unavailable": "不可用",
                }.get(status, status),
                running=running,
                starting=status == "starting",
                detail=detail,
                can_start=status in {"stopped", "starting"} and status != "starting",
                can_stop=running,
                can_restart=running,
            )

    process_items: list[dict[str, Any]] = []
    for service_id, spec in _process_specs().items():
        link_label = "API 文档" if str(spec.get("url", "")).endswith("/docs") else "打开页面"
        item = _service_base(
            service_id,
            spec["name"],
            spec["group"],
            spec["description"],
            port=spec["port"],
            url=spec["url"],
            log_available=True,
            link_label=link_label,
        )
        missing = [str(p) for p in spec["required_paths"] if not Path(p).exists()]
        if missing:
            item.update(
                status="unsupported",
                status_text="未安装",
                detail=f"缺少运行文件：{missing[0]}",
                can_start=False,
                can_stop=False,
                can_restart=False,
            )
        else:
            status, detail, _ = _process_state(
                port=spec["port"],
                pid_file=spec["pid_file"],
                log_file=spec["log_file"],
                marker=spec["marker"],
            )
            item.update(
                status=status,
                status_text={
                    "running": "运行中",
                    "starting": "启动中",
                    "stopped": "已停止",
                    "error": "启动失败",
                }.get(status, status),
                running=status == "running",
                starting=status == "starting",
                detail=detail,
                can_start=status in {"stopped", "error"},
                can_stop=status in {"running", "starting", "error"},
                can_restart=status in {"running", "error"},
            )
        process_items.append(item)

    terminal_items: list[dict[str, Any]] = []
    for service_id, spec in _terminal_specs().items():
        item = _service_base(
            service_id,
            spec["name"],
            spec["group"],
            spec["description"],
            kind="terminal",
            can_stop=False,
            can_restart=False,
        )
        missing = [str(p) for p in spec["required_paths"] if not Path(p).exists()]
        if missing:
            item.update(
                status="unsupported",
                status_text="未安装",
                detail=f"缺少运行文件：{missing[0]}",
                can_start=False,
            )
        else:
            item.update(
                status="ready",
                status_text="终端工具",
                running=False,
                detail="点击“打开终端”，会在独立命令行窗口中运行；该窗口不占用后台端口。",
                can_start=IS_WINDOWS,
            )
        terminal_items.append(item)

    return [docker_item, mongo_item, redis_item, *process_items, *terminal_items]


def get_service(service_id: str) -> dict[str, Any] | None:
    return next((item for item in list_services() if item["id"] == service_id), None)


def start_service(service_id: str) -> dict[str, Any]:
    with _LOCKS[service_id]:
        if service_id == "docker":
            if not IS_WINDOWS or not Path(DOCKER_DESKTOP_EXE).exists():
                raise RuntimeError("当前系统未找到 Docker Desktop")
            ok, detail = _docker_running()
            if not ok:
                _popen_detached(
                    [DOCKER_DESKTOP_EXE],
                    cwd=Path(r"C:\Program Files\Docker\Docker"),
                    log_path=LOG_DIR / "docker-desktop.log",
                )
            return get_service(service_id) or {"id": service_id, "status": "starting"}

        if service_id in {"mongo", "redis"}:
            container = "ta-mongo" if service_id == "mongo" else "ta-redis"
            status, _ = _container_state(container)
            if status == "missing":
                raise RuntimeError(f"容器 {container} 尚未创建，请先完成数据库初始化")
            if status != "running":
                rc, _, err = _docker("start", container, timeout=30)
                if rc != 0:
                    raise RuntimeError(err or f"启动 {container} 失败")
            time.sleep(1.2)
            return get_service(service_id) or {"id": service_id}

        specs = _process_specs()
        if service_id in specs:
            spec = specs[service_id]
            if _port_open(spec["port"]):
                return get_service(service_id) or {"id": service_id, "status": "running"}
            missing = [p for p in spec["required_paths"] if not Path(p).exists()]
            if missing:
                raise RuntimeError(f"缺少运行文件：{missing[0]}")

            env = os.environ.copy()
            env.update(spec.get("env", {}))
            pid = _popen_detached(
                spec["args"],
                cwd=spec["cwd"],
                log_path=spec["log_file"],
                env=env,
            )
            _write_pid(spec["pid_file"], pid)
            time.sleep(0.8)
            return get_service(service_id) or {"id": service_id, "status": "starting", "pid": pid}

        terminal_specs = _terminal_specs()
        if service_id in terminal_specs:
            if not IS_WINDOWS:
                raise RuntimeError("终端快捷启动目前仅支持 Windows")
            spec = terminal_specs[service_id]
            missing = [p for p in spec["required_paths"] if not Path(p).exists()]
            if missing:
                raise RuntimeError(f"缺少运行文件：{missing[0]}")
            launcher = _write_console_launcher(service_id, spec)
            _open_console(launcher, cwd=spec["cwd"])
            return get_service(service_id) or {"id": service_id, "status": "ready"}

        raise KeyError(f"未知服务：{service_id}")


def stop_service(service_id: str) -> dict[str, Any]:
    with _LOCKS[service_id]:
        if service_id in {"mongo", "redis"}:
            container = "ta-mongo" if service_id == "mongo" else "ta-redis"
            rc, _, err = _docker("stop", container, timeout=30)
            if rc != 0:
                raise RuntimeError(err or f"停止 {container} 失败")
            return get_service(service_id) or {"id": service_id, "status": "stopped"}

        specs = _process_specs()
        if service_id in specs:
            spec = specs[service_id]
            _stop_marked_process(
                port=spec["port"],
                pid_file=spec["pid_file"],
                marker=spec["marker"],
                pid_marker=spec.get("pid_marker"),
            )
            return get_service(service_id) or {"id": service_id, "status": "stopped"}

        if service_id in _terminal_specs():
            raise RuntimeError("命令行工具运行在独立终端窗口中，请直接关闭对应窗口")

        raise RuntimeError("该服务不支持从网页停止，避免影响其他容器或本机 Docker")


def restart_service(service_id: str) -> dict[str, Any]:
    if service_id in _terminal_specs():
        return start_service(service_id)
    stop_service(service_id)
    time.sleep(1.0)
    return start_service(service_id)


def service_logs(service_id: str, lines: int = 200) -> dict[str, str]:
    lines = max(20, min(int(lines or 200), 1000))
    if service_id in {"mongo", "redis"}:
        container = "ta-mongo" if service_id == "mongo" else "ta-redis"
        rc, out, err = _docker("logs", "--tail", str(lines), container, timeout=12)
        text = out or err if rc == 0 else err or out
        return {"id": service_id, "logs": _tail_text(text or "暂无日志。")}

    specs = _process_specs()
    if service_id in specs:
        return {
            "id": service_id,
            "logs": _tail_file(specs[service_id]["log_file"]),
        }

    if service_id == "docker":
        docker_log = Path(os.getenv("LOCALAPPDATA", "")) / "Docker" / "log" / "host" / "com.docker.backend.exe.log"
        return {"id": service_id, "logs": _tail_file(docker_log) if docker_log.exists() else "Docker 引擎暂无固定日志。"}

    raise KeyError(f"该服务不支持日志：{service_id}")


def is_local_request(*, client_host: str | None, origin: str | None) -> bool:
    if client_host not in LOCAL_CLIENT_HOSTS:
        return False
    if origin:
        hostname = urlparse(origin).hostname or ""
        if hostname not in LOCAL_HOSTNAMES:
            return False
    return True
