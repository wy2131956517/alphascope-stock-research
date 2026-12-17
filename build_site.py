#!/usr/bin/env python3
"""一键构建 AlphaScope 静态投研门户站点（生成 docs/ 目录，直接用于 GitHub Pages）。

构建顺序约束：Python ``build_static_site`` 重建 docs/ 之后，本脚本会尽量把已迁移
的 Nuxt 页面从 ``frontend/.output/public`` 同步回 docs/，避免 site_builder 旧版覆盖
Nuxt 新版。注意：本脚本只做「同步」，不执行 ``npm run generate``；fresh checkout /
未构建前端时没有 .output 产物，同步会安全跳过（返回码仍为 0）。
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from stock_research.config import AppConfig
from stock_research.reporting.site_builder import build_static_site

ROOT = Path(__file__).resolve().parent


def _stderr_tail(proc: Any, limit: int = 300) -> str:
    """从子进程 stderr 截取末尾摘要，避免日志过长。"""
    err = getattr(proc, "stderr", None)
    if not err:
        return ""
    text = err if isinstance(err, str) else str(err)
    return text.strip()[-limit:]


def sync_nuxt_to_docs(
    root: Path,
    *,
    runner: Callable[..., Any] = subprocess.run,
    which: Callable[[str], Optional[str]] = shutil.which,
    export_runner: Callable[..., Any] = subprocess.run,
    skip_flag: bool = False,
) -> Dict[str, Any]:
    """在 Python 站点重建之后，把 Nuxt 产物同步回 docs/（只同步，不构建前端）。

    返回 ``{"status", "message", "export_returncode", "sync_returncode"}``：
      - ``skipped_flag``：CLI ``--skip-nuxt-sync`` 或环境变量
        ``ALPHASCOPE_SKIP_NUXT_SYNC=1`` 跳过；
      - ``skipped_no_node``：未检测到 node；
      - ``skipped_no_output``：无 ``frontend/.output/public/index.html`` 产物；
      - ``synced``：export_json 与 sync-to-docs 均成功；
      - ``failed``：同步子进程非 0 或发生异常（仅 WARN，不使 Python 构建失败）。

    容错约定：export_json 失败只 WARN 并继续 sync；sync 失败 / 异常只 WARN，
    调用方返回码仍为 0；任何异常都会被吞掉并记录在 message 中。
    """
    frontend_dir = root / "frontend"
    output_index = frontend_dir / ".output" / "public" / "index.html"
    result: Dict[str, Any] = {
        "status": "failed",
        "message": "",
        "export_returncode": None,
        "sync_returncode": None,
    }

    def _finish(status: str, message: str) -> Dict[str, Any]:
        result["status"] = status
        result["message"] = message
        return result

    try:
        if skip_flag or os.environ.get("ALPHASCOPE_SKIP_NUXT_SYNC") == "1":
            return _finish("skipped_flag", "已按参数或环境变量跳过 Nuxt 同步。")

        if not which("node"):
            return _finish("skipped_no_node", "未检测到 node，跳过 Nuxt 同步（Python 流程继续）。")

        if not output_index.exists():
            return _finish(
                "skipped_no_output",
                "未发现 Nuxt 构建产物 frontend/.output/public，跳过 Nuxt 同步；"
                "需要新版门户请先运行 cd frontend && npm ci && npm run generate。",
            )

        # 1) 刷新前端所需 JSON（docs/data -> frontend/public/data）；失败只 WARN，不终止。
        export_proc = export_runner(
            [sys.executable, "-m", "stock_research.web.export_json", "all"],
            cwd=root,
            check=False,
        )
        result["export_returncode"] = getattr(export_proc, "returncode", None)
        if result["export_returncode"] not in (0, None):
            tail = _stderr_tail(export_proc)
            print(f"[WARN] export_json all 失败（returncode={result['export_returncode']}），"
                  f"继续执行 Nuxt 同步。{tail}")

        # 2) 把 Nuxt 产物同步到 docs/；非 0 只 WARN，不使 Python 构建失败。
        sync_proc = runner(
            ["node", "scripts/sync-to-docs.mjs", "--apply"],
            cwd=frontend_dir,
            check=False,
        )
        result["sync_returncode"] = getattr(sync_proc, "returncode", None)
        if result["sync_returncode"] in (0, None):
            return _finish("synced", "Nuxt 产物已同步到 docs/。")
        tail = _stderr_tail(sync_proc)
        print(f"[WARN] sync-to-docs 非 0 退出（returncode={result['sync_returncode']}），"
              f"docs 页面可能未更新；Python 构建仍按成功返回。{tail}")
        return _finish("failed", "sync-to-docs 退出码非 0，详见上方 WARN。")
    except Exception as exc:  # noqa: BLE001 - 容错约定：吞掉异常并 WARN
        print(f"[WARN] Nuxt 同步异常：{exc}")
        return _finish("failed", f"Nuxt 同步异常：{exc}")


def main() -> int:
    parser = argparse.ArgumentParser(description="AlphaScope 静态门户站点构建")
    parser.add_argument(
        "--skip-nuxt-sync",
        action="store_true",
        help="跳过 Nuxt 产物同步到 docs（也可用环境变量 ALPHASCOPE_SKIP_NUXT_SYNC=1）",
    )
    args = parser.parse_args()

    cfg = AppConfig.load()
    index_path = build_static_site(cfg)
    print(f"静态投研门户已生成：{index_path}")

    result = sync_nuxt_to_docs(ROOT, skip_flag=args.skip_nuxt_sync)
    print(f"[Nuxt 同步] {result['status']}：{result['message']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
