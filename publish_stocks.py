#!/usr/bin/env python3
"""AlphaScope 零 Token 本地一键深度调研与自动上线脚本（与主引擎 100% 同源同质）。

用法示例:
  1. 分析指定股票（自动识别 A+H 并内嵌跨市场分栏）并上线 GitHub Pages:
     python publish_stocks.py --stocks 沪电股份 兆易创新 盐湖股份 --no-cache --push
  2. 自动读取本机同花顺自选股前 30 只并全量更新上线:
     python publish_stocks.py --ths-auto --limit 30 --workers 4 --no-cache --push
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from stock_research.analysis import ResearchSynthesizer
from stock_research.config import AppConfig
from stock_research.providers import DataAggregator
from stock_research.providers.fx import fetch_fx_rates_to_cny
from stock_research.reporting import (
    render_comparison_html,
    render_comparison_markdown,
    render_html_report,
    render_markdown_report,
)
from stock_research.reporting.site_builder import build_static_site


def _find_ths_selfstock_json() -> Optional[Path]:
    """自动在常见磁盘目录探测本机同花顺自选股文件（不在代码内写死任何个人账号路径）。"""
    patterns = [
        r"E:\同花顺\*\SelfStockInfo.json",
        r"D:\同花顺\*\SelfStockInfo.json",
        r"C:\同花顺\*\SelfStockInfo.json",
        r"C:\同花顺软件\同花顺\*\SelfStockInfo.json",
        r"D:\同花顺软件\同花顺\*\SelfStockInfo.json",
        r"E:\同花顺软件\同花顺\*\SelfStockInfo.json",
    ]
    candidates: List[Path] = []
    for pat in patterns:
        for hit in glob.glob(pat):
            p = Path(hit)
            if p.is_file():
                candidates.append(p)
    if not candidates:
        return None
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return candidates[0]


def _validate_docs_js(docs_dir: Path) -> int:
    """用 node --check 校验 docs/ 下全部 HTML 内联脚本，确保 0 语法错误。"""
    html_files = [docs_dir / "index.html"] + sorted((docs_dir / "reports").glob("*.html"))
    errors = 0
    for hf in html_files:
        if not hf.exists():
            continue
        txt = hf.read_text(encoding="utf-8")
        for sc in re.findall(r"<script>(.*?)</script>", txt, flags=re.S):
            with tempfile.NamedTemporaryFile(delete=False, suffix=".js", mode="w", encoding="utf-8") as tf:
                tf.write(sc)
                tpath = tf.name
            try:
                r = subprocess.run(["node", "--check", tpath], capture_output=True, text=True)
                if r.returncode != 0:
                    print(f"[JS校验失败] {hf.name}: {r.stderr.strip()[:160]}")
                    errors += 1
            except FileNotFoundError:
                return 0
            finally:
                Path(tpath).unlink(missing_ok=True)
    return errors


def _git_push_site(commit_msg: str) -> int:
    """将更新后的 docs/ 推送到 GitHub Pages（仅提交公共投研产物；reports/ 已加入 .gitignore）。"""
    add = subprocess.run(["git", "add", "-A", "docs/"], cwd=ROOT, check=False)
    if add.returncode != 0:
        print(f"[上线] git add docs/ 失败（退出码 {add.returncode}）。")
        return add.returncode
    diff = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT)
    if diff.returncode == 0:
        print("[上线] 内容无变化，跳过提交。")
        return 0
    c = subprocess.run(["git", "commit", "-m", commit_msg], cwd=ROOT)
    if c.returncode != 0:
        return c.returncode
    p = subprocess.run(["git", "push", "origin", "main"], cwd=ROOT)
    if p.returncode == 0:
        print("\n[上线成功] GitHub Pages 将在 20~40 秒内自动生效：")
        print("  https://wy2131956517.github.io/alphascope-stock-research/")
    return p.returncode


def build_and_sync_nuxt(repo_root: Path, skip_nuxt: bool = False) -> int:
    """Python build_static_site 之后、git 推送之前，构建 Nuxt 产物并同步到 docs/。

    顺序约束：必须在 Python site_builder 重建 docs/ 之后执行，否则 Nuxt 页会被
    site_builder 再次覆盖。
    - 可通过 --skip-nuxt 参数或环境变量 ALPHASCOPE_SKIP_NUXT=1 跳过；
    - 本机缺 node/npm 时仅警告并跳过，不阻断原 Python 流程；
    - 任一步骤失败则返回非零，调用方应中止推送，避免把旧页面发布上线。
    """
    if skip_nuxt or os.environ.get("ALPHASCOPE_SKIP_NUXT") == "1":
        print("[Nuxt] 已按配置跳过 Nuxt 构建与 docs 同步。")
        return 0
    if not shutil.which("node"):
        print("[Nuxt] 警告：未检测到 node，跳过 Nuxt 构建与 docs 同步（Python 流程继续）。")
        return 0
    if not shutil.which("npm"):
        print("[Nuxt] 警告：未检测到 npm，跳过 Nuxt 构建与 docs 同步（Python 流程继续）。")
        return 0

    frontend_dir = repo_root / "frontend"
    try:
        print("[Nuxt] 导出前端所需 JSON 数据 …")
        subprocess.run(
            [sys.executable, "-m", "stock_research.web.export_json", "all"],
            cwd=repo_root,
            check=True,
        )
        print("[Nuxt] 安装前端依赖 …")
        install_cmd = ["npm", "ci"] if (frontend_dir / "package-lock.json").exists() else ["npm", "install"]
        subprocess.run(install_cmd, cwd=frontend_dir, shell=sys.platform == "win32", check=True)
        print("[Nuxt] 构建 Nuxt 静态产物 …")
        subprocess.run(["npm", "run", "generate"], cwd=frontend_dir, shell=sys.platform == "win32", check=True)
        print("[Nuxt] 同步 Nuxt 产物到 docs/ …")
        subprocess.run(["node", "scripts/sync-to-docs.mjs", "--apply"], cwd=frontend_dir, shell=sys.platform == "win32", check=True)
    except subprocess.CalledProcessError as exc:
        print(f"[Nuxt] 失败：{exc}；已中止推送，避免发布旧页面。请排查后重试。")
        return 1
    return 0


def run_specific_stocks(queries: List[str], no_cache: bool, do_push: bool, skip_nuxt: bool = False) -> int:
    cfg = AppConfig.load()
    aggregator = DataAggregator(cfg)
    synthesizer = ResearchSynthesizer(cfg)
    fx = fetch_fx_rates_to_cny()
    print(f"[AlphaScope v4.0] 实时汇率：{fx}")

    groups = []
    queue = []
    seen = set()
    for q in queries:
        try:
            sibs = aggregator.resolver.resolve_with_siblings(q)
            print(f"  [解析] {q} -> {[(t.symbol, t.market, t.name) for t in sibs]}")
            groups.append((q, sibs))
            for t in sibs:
                k = (t.market, t.symbol.upper())
                if k not in seen:
                    seen.add(k)
                    queue.append(t)
        except Exception as exc:
            print(f"  [跳过] 无法解析「{q}」: {exc}")

    if not queue:
        print("[错误] 未解析到有效股票标的。")
        return 1

    date_tag = datetime.now().strftime("%Y%m%d")
    ts_tag = datetime.now().strftime("%Y%m%d_%H%M")
    plotly_source = str(cfg.get("reporting.plotly_source", "cdn"))
    reports_by_key: Dict[tuple, object] = {}
    html_by_key: Dict[str, str] = {}

    for i, tk in enumerate(queue, 1):
        print(f"\n[{i}/{len(queue)}] 正在深度调研 {tk.name} ({tk.symbol}·{tk.market}) ...")
        bundle = aggregator.fetch_bundle_for_ticker(tk, use_cache=not no_cache)
        rep = synthesizer.analyze(bundle)
        safe_sym = re.sub(r"[^A-Za-z0-9_-]", "_", str(tk.symbol))
        stem = f"{safe_sym}_{tk.market}_{date_tag}"
        (cfg.output_dir / f"{stem}.md").write_text(render_markdown_report(rep), encoding="utf-8")
        (cfg.output_dir / f"{stem}.html").write_text(render_html_report(rep, plotly_source=plotly_source), encoding="utf-8")
        (cfg.output_dir / f"{stem}.json").write_text(json.dumps(rep.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        reports_by_key[(tk.market, tk.symbol.upper())] = rep
        html_by_key[f"{tk.market}:{tk.symbol}"] = f"{stem}.html"
        alerts = " | ".join(rep.sentiment_flow.event_alerts) if rep.sentiment_flow.event_alerts else "无重大事件预警"
        cyc = f" | {rep.valuation.cyclical_status}" if rep.valuation.cyclical_status else ""
        print(f"  ✓ 现价 {rep.quote.price} | 评分 {rep.overall_score:.1f}【{rep.rating}】{cyc} | {alerts}")

    for _q, sibs in groups:
        if len(sibs) > 1:
            pair_reps = [reports_by_key[(t.market, t.symbol.upper())] for t in sibs if (t.market, t.symbol.upper()) in reports_by_key]
            if len(pair_reps) > 1:
                psym = sibs[0].symbol
                for old in cfg.output_dir.glob(f"cross_{psym}_{date_tag}_*"):
                    old.unlink(missing_ok=True)
                chtml = cfg.output_dir / f"cross_{psym}_{ts_tag}.html"
                cmd = cfg.output_dir / f"cross_{psym}_{ts_tag}.md"
                chtml.write_text(
                    render_comparison_html(pair_reps, report_links=html_by_key, fx_to_cny=fx, same_company_label=sibs[0].name),
                    encoding="utf-8",
                )
                cmd.write_text(
                    render_comparison_markdown(pair_reps, fx_to_cny=fx, same_company_label=sibs[0].name),
                    encoding="utf-8",
                )
                print(f"[A+H 联合对比已生成] {sibs[0].name}")

    idx = build_static_site(cfg)
    js_errs = _validate_docs_js(idx.parent)
    print(f"\n[门户已重建] {idx} | JS 校验错误数：{js_errs}")
    if js_errs > 0:
        return 1

    if do_push:
        if build_and_sync_nuxt(ROOT, skip_nuxt) != 0:
            return 1
        names = ", ".join(queries[:5]) + ("..." if len(queries) > 5 else "")
        return _git_push_site(f"chore(auto): update research for {names} ({date_tag})")
    return 0


def run_ths_watchlist(ths_json: Optional[str], limit: int, workers: int, no_cache: bool, do_push: bool, skip_nuxt: bool = False) -> int:
    path = Path(ths_json) if ths_json else _find_ths_selfstock_json()
    if not path or not path.exists():
        print("[错误] 未在本机自动找到同花顺自选股文件 SelfStockInfo.json，请使用 --ths-json 指定路径。")
        return 1
    print(f"[AlphaScope v4.0] 已定位本机自选股文件（本地只读，绝不上传路径），准备分析前 {limit} 只正股...")
    cmd = [sys.executable, "-u", str(ROOT / "run_batch_audit.py"), "--ths-json", str(path), "--limit", str(limit), "--workers", str(workers)]
    if no_cache:
        cmd.append("--no-cache")
    res = subprocess.run(cmd, cwd=ROOT)
    if res.returncode != 0:
        return res.returncode
    if do_push:
        if build_and_sync_nuxt(ROOT, skip_nuxt) != 0:
            return 1
        date_tag = datetime.now().strftime("%Y%m%d")
        return _git_push_site(f"chore(auto): refresh Top-{limit} watchlist portal ({date_tag})")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="AlphaScope 零 Token 一键深度调研与上线工具")
    parser.add_argument("--stocks", nargs="+", help="指定股票代码或名称列表")
    parser.add_argument("--ths-auto", action="store_true", help="自动探测本机同花顺自选股并批量分析")
    parser.add_argument("--ths-json", default="", help="手动指定同花顺 SelfStockInfo.json 路径")
    parser.add_argument("--limit", type=int, default=30, help="自选股分析数量上限（默认 30）")
    parser.add_argument("--workers", type=int, default=4, help="并行进程数（默认 4）")
    parser.add_argument("--no-cache", action="store_true", help="强制拉取最新实盘数据（忽略缓存）")
    parser.add_argument("--push", action="store_true", help="分析完成并校验通过后自动推送 GitHub Pages")
    parser.add_argument("--skip-nuxt", action="store_true", help="跳过 Nuxt 构建与 docs 同步（也可用环境变量 ALPHASCOPE_SKIP_NUXT=1）")
    args = parser.parse_args()

    if args.stocks:
        return run_specific_stocks(args.stocks, args.no_cache, args.push, args.skip_nuxt)
    if args.ths_auto or args.ths_json:
        return run_ths_watchlist(args.ths_json or None, args.limit, args.workers, args.no_cache, args.push, args.skip_nuxt)
    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
