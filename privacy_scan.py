#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""提交前隐私扫描：拦住不该进仓库的个人路径与凭据。

用法：
    python privacy_scan.py                 # 扫描所有 git 已跟踪文件（工作区当前内容）
    python privacy_scan.py --staged        # 只扫描暂存区（pre-commit 钩子用这个）
    python privacy_scan.py --install-hook  # 安装/覆盖 .git/hooks/pre-commit
    python privacy_scan.py --json          # 机器可读输出

检查项：
    1. 同花顺个人账户目录名（形如 同花顺\\<账户名>\\，探测用的通配符 \\*\\ 视为合法）
    2. 本机个人用户目录（C:\\Users\\<名字>、/home/<名字>、/Users/<名字>）
    3. 凭据与密钥（GitHub/Slack/云厂商令牌、私钥块、配置里的明文口令）

退出码：0 无问题，1 发现问题，2 运行出错。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

# 该文件自身包含规则字面量，跳过以免自伤；其余文件一律扫描
SELF_NAME = "privacy_scan.py"

SKIP_SUFFIX = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".bmp", ".pdf",
    ".zip", ".gz", ".7z", ".rar", ".xlsx", ".xls", ".docx", ".pptx",
    ".woff", ".woff2", ".ttf", ".eot", ".mp3", ".mp4", ".wav", ".pyc",
}

# 允许出现的通用/占位目录名
SAFE_USER_NAMES = {
    "public", "default", "default user", "all users", "user", "users",
    "runner", "root", "shared", "yourname", "username", "name", "*",
    "***", "xxx", "<user>", "<name>", "me",
}

# 占位符特征，命中则视为示例而非真实凭据
PLACEHOLDER = re.compile(
    r"^(?:\*+|x{3,}|<[^>]*>|\$\{[^}]*\}|your[_-]?\w*|xxx\w*|example\w*|placeholder|none|null|todo)$",
    re.IGNORECASE,
)

def _not_inside_url(m: re.Match, text: str) -> bool:
    """排除 https://app.moby.co/home/news 这类网址里的 /home/ 片段。"""
    prefix = text[max(0, m.start() - 90): m.start()]
    return not re.search(r"(?:://|[A-Za-z0-9.\-]+\.[A-Za-z]{2,})[^\s\"'<>]*$", prefix)


RULES: list[dict] = [
    {
        "id": "ths-account",
        "level": "error",
        "desc": "同花顺个人账户目录名（绝对路径）",
        "pattern": re.compile(
            r"[A-Za-z]:[\\/]+(?:同花顺软件[\\/]同花顺|同花顺)[\\/]([^\\/\s\"'*<>|]+)"
        ),
        "group": 1,
        "hint": "改用通配探测，例如 E:\\同花顺\\*\\SelfStockInfo.json，或在 config 里留空",
    },
    {
        "id": "ths-account-rel",
        "level": "error",
        "desc": "同花顺个人账户目录名（相对路径）",
        "pattern": re.compile(r"同花顺[\\/]([^\\/\s\"'*<>|]+)[\\/]SelfStockInfo"),
        "group": 1,
        "hint": "改用通配探测，例如 同花顺\\*\\SelfStockInfo.json",
    },
    {
        "id": "win-user-dir",
        "level": "error",
        "desc": "本机个人用户目录",
        "pattern": re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+([^\\/\s\"'*<>|]+)"),
        "group": 1,
        "hint": "改用 %USERPROFILE% / ~ 或相对路径",
    },
    {
        "id": "posix-home",
        "level": "error",
        "desc": "个人主目录路径",
        "pattern": re.compile(r"(?<![\w.:\-])/(?:home|Users)/([^/\s\"'*<>|]+)"),
        "group": 1,
        "accept": _not_inside_url,
        "hint": "改用 ~ 或 $HOME",
    },
    {
        "id": "github-token",
        "level": "error",
        "desc": "GitHub 令牌",
        "pattern": re.compile(r"\bgh" + r"[pousr]_[A-Za-z0-9]{20,}"),
        "group": 0,
        "hint": "立即到 GitHub 撤销该令牌，改用环境变量",
    },
    {
        "id": "openai-token",
        "level": "error",
        "desc": "sk- 型 API 密钥",
        "pattern": re.compile(r"\bsk-(?:proj-|ant-api\d+-)?[A-Za-z0-9_]{20,}"),
        "group": 0,
        "hint": "撤销密钥，改用 .env（已在 .gitignore）",
    },
    {
        "id": "aws-key",
        "level": "error",
        "desc": "AWS Access Key",
        "pattern": re.compile(r"\bAK" + r"IA[0-9A-Z]{16}\b"),
        "group": 0,
        "hint": "撤销密钥，改用环境变量",
    },
    {
        "id": "private-key",
        "level": "error",
        "desc": "私钥文件内容",
        "pattern": re.compile(r"-{5}BEGIN " + r"[A-Z ]*PRIVATE KEY-{5}"),
        "group": 0,
        "hint": "私钥绝不入库，删除后重签证书",
    },
    {
        "id": "lark-secret",
        "level": "error",
        "desc": "飞书/企业应用密钥",
        "pattern": re.compile(r"(?:app_secret|APP_SECRET)\s*[=:]\s*[\"']([^\"']{8,})[\"']"),
        "group": 1,
        "hint": "改为环境变量注入",
    },
]


def _git(root: Path, *args: str) -> str:
    out = subprocess.run(
        ["git", *args], cwd=str(root), capture_output=True, check=False
    )
    if out.returncode != 0:
        raise SystemExit(
            f"git {' '.join(args)} 失败：{out.stderr.decode('utf-8', 'replace').strip()}"
        )
    return out.stdout.decode("utf-8", "replace")


def _repo_root() -> Path:
    here = Path(__file__).resolve().parent
    try:
        return Path(_git(here, "rev-parse", "--show-toplevel").strip())
    except SystemExit:
        return here


def _tracked_files(root: Path) -> list[str]:
    return [p for p in _git(root, "ls-files").splitlines() if p.strip()]


def _staged_files(root: Path) -> list[str]:
    return [p for p in _git(root, "diff", "--cached", "--name-only", "--diff-filter=ACM").splitlines() if p.strip()]


def _staged_content(root: Path, path: str) -> str | None:
    data = subprocess.run(
        ["git", "show", f":{path}"], cwd=str(root), capture_output=True, check=False
    )
    if data.returncode != 0:
        return None
    return data.stdout.decode("utf-8", "replace")


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except (OSError, UnicodeError):
        return None


def _mask(value: str) -> str:
    value = value.strip()
    if len(value) <= 2:
        return "*" * len(value)
    if len(value) <= 6:
        return value[0] + "*" * (len(value) - 2) + value[-1]
    return value[:2] + "*" * (len(value) - 4) + value[-2:]


def scan_text(path: str, text: str) -> list[dict]:
    findings: list[dict] = []
    if Path(path).name == SELF_NAME:
        return findings
    lines = text.splitlines()
    for rule in RULES:
        pat: re.Pattern = rule["pattern"]
        accept = rule.get("accept")
        for m in pat.finditer(text):
            if accept is not None and not accept(m, text):
                continue
            value = m.group(rule["group"]) if rule["group"] else m.group(0)
            if value is None:
                continue
            key = value.strip().strip("\\/")
            if rule["id"] in {"win-user-dir", "posix-home", "ths-account", "ths-account-rel"}:
                if key.lower() in SAFE_USER_NAMES or not key:
                    continue
                if set(key) <= {"*"}:
                    continue
            if PLACEHOLDER.match(key):
                continue
            line_no = text.count("\n", 0, m.start()) + 1
            line_text = lines[line_no - 1].strip() if line_no - 1 < len(lines) else ""
            findings.append(
                {
                    "file": path,
                    "line": line_no,
                    "rule": rule["id"],
                    "level": rule["level"],
                    "desc": rule["desc"],
                    "value": _mask(value),
                    "hint": rule["hint"],
                    "context": _mask_line(line_text, value),
                }
            )
    return findings


def _mask_line(line: str, value: str) -> str:
    if not value or value not in line:
        return line[:160]
    return line.replace(value, _mask(value))[:160]


def run(staged: bool, root: Path, as_json: bool) -> int:
    files = _staged_files(root) if staged else _tracked_files(root)
    findings: list[dict] = []
    for rel in files:
        if Path(rel).suffix.lower() in SKIP_SUFFIX:
            continue
        text = _staged_content(root, rel) if staged else _read(root / rel)
        if not text:
            continue
        findings.extend(scan_text(rel, text))

    if as_json:
        print(json.dumps({"scanned": len(files), "findings": findings}, ensure_ascii=False, indent=2))
    else:
        scope = "暂存区" if staged else "已跟踪文件"
        print(f"[隐私扫描] 范围：{scope}，文件数：{len(files)}")
        if not findings:
            print("[隐私扫描] 通过：未发现个人路径或凭据。")
        else:
            print(f"[隐私扫描] 发现 {len(findings)} 处问题：\n")
            for f in findings:
                print(f"  [{f['level']}] {f['file']}:{f['line']}  {f['desc']} → {f['value']}")
                print(f"          上下文：{f['context']}")
                print(f"          处理建议：{f['hint']}")
            print("\n[隐私扫描] 已阻止提交。确认是误报可临时用 git commit --no-verify 跳过。")

    return 1 if any(f["level"] == "error" for f in findings) else 0


HOOK = """#!/bin/sh
# 由 privacy_scan.py --install-hook 生成：提交前拦截个人路径与凭据
root=$(git rev-parse --show-toplevel)
if [ -x "$root/.venv/Scripts/python.exe" ]; then
  PY="$root/.venv/Scripts/python.exe"
elif [ -x "$root/.venv/bin/python" ]; then
  PY="$root/.venv/bin/python"
elif command -v python >/dev/null 2>&1; then
  PY=python
else
  echo "[privacy_scan] 未找到 python，跳过检查" >&2
  exit 0
fi
"$PY" "$root/privacy_scan.py" --staged || exit 1
"""


def install_hook(root: Path) -> int:
    hooks = root / ".git" / "hooks"
    if not hooks.is_dir():
        print(f"[隐私扫描] 未找到 {hooks}，请确认这是 git 仓库根目录")
        return 2
    target = hooks / "pre-commit"
    with open(target, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(HOOK)
    try:
        os.chmod(target, 0o755)
    except OSError:
        pass
    print(f"[隐私扫描] 已安装 pre-commit 钩子：{target}")
    print("[隐私扫描] 之后每次 git commit 都会先执行 --staged 扫描。")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="AlphaScope 提交前隐私扫描")
    ap.add_argument("--staged", action="store_true", help="只扫描暂存区（pre-commit 用）")
    ap.add_argument("--install-hook", action="store_true", help="安装 pre-commit 钩子")
    ap.add_argument("--json", action="store_true", help="以 JSON 输出")
    args = ap.parse_args()

    root = _repo_root()
    if args.install_hook:
        return install_hook(root)
    return run(args.staged, root, args.json)


if __name__ == "__main__":
    sys.exit(main())