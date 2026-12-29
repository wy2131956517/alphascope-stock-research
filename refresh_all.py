#!/usr/bin/env python3
r"""AlphaScope 全池一键刷新：把门户里的全部标的用最新行情重新跑一遍，再重建站点。

为什么需要它：门户之前只在手动跑 run_batch_audit.py / research.py 时更新，
"数据更新于"只是构建时间，K 线、评分、研报都是上一次快照里的，盘中/隔日看就是旧的。
这个脚本给一条最短路径：读 docs/manifest.json 的全池 → 并发重跑研报（含技术面、估值、三视角分）
→ 重建 docs/ → 写当日历史快照（build_static_site 里自动完成）→ 可选推送。

用法：
    .\.venv\Scripts\python.exe refresh_all.py --workers 6 --no-cache
    .\.venv\Scripts\python.exe refresh_all.py --workers 6 --no-cache --push
    .\.venv\Scripts\python.exe refresh_all.py --only HK --limit 5    # 只刷港股（调试/修数据）
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from run_batch_audit import _analyze_one_worker  # noqa: E402
from stock_research.config import AppConfig  # noqa: E402
from stock_research.models import ResolvedTicker  # noqa: E402
from stock_research.providers import DataAggregator  # noqa: E402
from stock_research.reporting.site_builder import build_static_site  # noqa: E402


def build_and_sync_nuxt(repo_root: Path, skip_nuxt: bool = False) -> int:
    """Python build_static_site 之后、git 推送之前，构建 Nuxt 产物并同步到 docs/。

    顺序约束：必须在 Python site_builder 重建 docs/ 之后执行，否则 Nuxt 页会被
    site_builder 再次覆盖。
    - 可通过 --skip-nuxt 参数或环境变量 ALPHASCOPE_SKIP_NUXT=1 跳过；
    - 本机缺 node/npm 时仅警告并跳过，不阻断原 Python 流程；
    - 任一步骤失败则返回非零，调用方应中止推送，避免把旧页面发布上线。
    """
    if skip_nuxt or os.environ.get("ALPHASCOPE_SKIP_NUXT") == "1":
        print("[Nuxt] 已按配置跳过 Nuxt 构建与 docs 同步。", flush=True)
        return 0
    if not shutil.which("node"):
        print("[Nuxt] 警告：未检测到 node，跳过 Nuxt 构建与 docs 同步（Python 流程继续）。", flush=True)
        return 0
    if not shutil.which("npm"):
        print("[Nuxt] 警告：未检测到 npm，跳过 Nuxt 构建与 docs 同步（Python 流程继续）。", flush=True)
        return 0

    frontend_dir = repo_root / "frontend"
    try:
        print("[Nuxt] 导出前端所需 JSON 数据 …", flush=True)
        subprocess.run(
            [sys.executable, "-m", "stock_research.web.export_json", "all"],
            cwd=repo_root,
            check=True,
        )
        print("[Nuxt] 安装前端依赖 …", flush=True)
        install_cmd = ["npm", "ci"] if (frontend_dir / "package-lock.json").exists() else ["npm", "install"]
        subprocess.run(install_cmd, cwd=frontend_dir, shell=sys.platform == "win32", check=True)
        print("[Nuxt] 构建 Nuxt 静态产物 …", flush=True)
        subprocess.run(["npm", "run", "generate"], cwd=frontend_dir, shell=sys.platform == "win32", check=True)
        print("[Nuxt] 同步 Nuxt 产物到 docs/ …", flush=True)
        subprocess.run(["node", "scripts/sync-to-docs.mjs", "--apply"], cwd=frontend_dir, shell=sys.platform == "win32", check=True)
    except subprocess.CalledProcessError as exc:
        print(f"[Nuxt] 失败：{exc}；已中止推送，避免发布旧页面。请排查后重试。", flush=True)
        return 1
    return 0


def _load_pool(root: Path) -> List[Dict[str, str]]:
    manifest = root / "docs" / "manifest.json"
    if not manifest.exists():
        return []
    data = json.loads(manifest.read_text(encoding="utf-8"))
    out: List[Dict[str, str]] = []
    seen = set()
    for s in data.get("stocks") or []:
        sym, mkt = str(s.get("symbol") or ""), str(s.get("market") or "")
        if not sym or not mkt or (mkt, sym) in seen:
            continue
        seen.add((mkt, sym))
        out.append({"symbol": sym, "market": mkt, "name": s.get("name") or ""})
    return out


def _resolve_pool(pool: List[Dict[str, str]], only_market: str, limit: int) -> Tuple[List[Dict[str, Any]], List[str]]:
    cfg = AppConfig.load()
    agg = DataAggregator(cfg)
    tickers: List[Dict[str, Any]] = []
    skipped: List[str] = []
    for row in pool:
        if only_market and row["market"] != only_market:
            continue
        if limit and len(tickers) >= limit:
            break
        try:
            tk = agg.resolver.resolve(row["symbol"])
        except Exception as exc:  # noqa: BLE001
            skipped.append(f"{row['market']}:{row['symbol']}({type(exc).__name__})")
            continue
        if tk.market != row["market"]:
            skipped.append(f"{row['market']}:{row['symbol']}(解析成{tk.market})")
            continue
        if not tk.name and row.get("name"):
            tk.name = row["name"]
        tickers.append(tk.__dict__)
    return tickers, skipped


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    ap = argparse.ArgumentParser(description="AlphaScope 全池刷新 + 重建站点")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--no-cache", action="store_true", help="忽略缓存，强制重新取数")
    ap.add_argument("--only", default="", help="只刷某个市场：A / HK / US")
    ap.add_argument("--symbols", default="", help="只刷指定代码，逗号分隔，如 000063,600519")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--push", action="store_true")
    ap.add_argument("--skip-build", action="store_true", help="只重跑研报，不重建站点")
    ap.add_argument("--skip-nuxt", action="store_true", help="跳过 Nuxt 构建与 docs 同步（也可用环境变量 ALPHASCOPE_SKIP_NUXT=1）")
    args = ap.parse_args()

    pool = _load_pool(ROOT)
    if not pool:
        print("未找到 docs/manifest.json 或其中没有股票池，退出。")
        return 2
    print(f"[刷新] 门户全池 {len(pool)} 只，开始解析标的…", flush=True)
    if args.symbols:
        want = {s.strip() for s in args.symbols.split(",") if s.strip()}
        pool = [r for r in pool if r["symbol"] in want]
    tickers, skipped = _resolve_pool(pool, args.only, args.limit)
    print(f"[刷新] 解析成功 {len(tickers)} 只，跳过 {len(skipped)} 只" + (f"：{skipped[:6]}" if skipped else ""), flush=True)

    cfg = AppConfig.load()
    agg = DataAggregator(cfg)
    print("[刷新] 预拉取大盘温度 / 板块轮动 / 基准指数…", flush=True)
    shared_ctx: Dict[str, Any] = {}
    try:
        shared_ctx["breadth"] = agg._get_market_breadth()
        shared_ctx["sector_rot"] = agg._get_sector_rotation()
        shared_ctx["bench_cache"] = {
            "A": agg._get_benchmark("A"),
            "HK": agg._get_benchmark("HK"),
            "US": agg._get_benchmark("US"),
        }
    except Exception as exc:  # noqa: BLE001
        print(f"  [警告] 共享上下文部分失败：{exc}", flush=True)

    tasks = [(t, args.no_cache, shared_ctx) for t in tickers]
    ok = 0
    failed: List[str] = []
    t0 = datetime.now()
    with ProcessPoolExecutor(max_workers=args.workers) as pool_exec:
        futs = [pool_exec.submit(_analyze_one_worker, item) for item in tasks]
        done = 0
        for fut in as_completed(futs):
            done += 1
            res = fut.result()
            if res.get("ok"):
                ok += 1
                print(
                    f"  [{done:03d}/{len(tasks)}] ✓ {res['name']}({res['symbol']}·{res['market']}) "
                    f"| 现价 {res['price']:.2f} | 综合 {res['overall_score']:.1f}【{res['rating']}】",
                    flush=True,
                )
            else:
                failed.append(f"{res.get('name')}({res.get('symbol')}): {res.get('error')}")
                print(f"  [{done:03d}/{len(tasks)}] ✗ {res.get('name')}({res.get('symbol')}) {res.get('error')}", flush=True)

    print(f"\n[刷新] 完成：成功 {ok}/{len(tasks)}，失败 {len(failed)}，用时 {(datetime.now() - t0).total_seconds():.0f}s", flush=True)
    for f in failed[:12]:
        print("  失败:", f)

    nuxt_ok = 0
    if not args.skip_build:
        print("[刷新] 重建门户站点 docs/ …", flush=True)
        idx = build_static_site(cfg)
        print(f"[刷新] 站点已重建：{idx}", flush=True)
        nuxt_ok = build_and_sync_nuxt(ROOT, args.skip_nuxt)

    if args.push:
        if nuxt_ok != 0:
            print("[推送] Nuxt 构建/同步失败，已中止推送，避免发布旧页面。", flush=True)
            return 1
        stamp = datetime.now().strftime("%Y%m%d_%H%M")
        add = subprocess.run(["git", "add", "-A", "docs/"], cwd=ROOT, check=False)
        if add.returncode != 0:
            print(f"[推送] git add docs/ 失败（退出码 {add.returncode}），已中止推送。", flush=True)
            return add.returncode
        diff = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT)
        if diff.returncode == 0:
            print("[推送] 无变化，跳过提交", flush=True)
        else:
            subprocess.run(
                ["git", "commit", "-m", f"chore(refresh): 全池刷新 {ok}/{len(tasks)} 只 ({stamp})"],
                cwd=ROOT, check=False,
            )
            subprocess.run(["git", "push", "origin", "main"], cwd=ROOT, check=False)
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())