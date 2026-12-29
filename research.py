#!/usr/bin/env python3
"""AlphaScope 通用股票调研助手 CLI 主入口。

用法示例:
    python research.py 贵州茅台
    python research.py 600519 00700 AAPL
    python research.py --watchlist core
    python research.py --check
    python research.py --search 宁德
"""

from __future__ import annotations

import argparse
import json
import sys
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Dict, List

from stock_research.analysis import ResearchSynthesizer
from stock_research.config import AppConfig
from stock_research.models import ResearchReport, ResolvedTicker
from stock_research.providers import DataAggregator
from stock_research.providers.fx import fetch_fx_rates_to_cny
from stock_research.providers.optional_apis import generate_llm_commentary
from stock_research.reporting import (
    print_comparison_dashboard,
    print_health_table,
    print_terminal_dashboard,
    render_comparison_html,
    render_comparison_markdown,
    render_html_report,
    render_markdown_report,
)
from stock_research.reporting.site_builder import build_static_site


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def _save_single_report(
    report: ResearchReport, cfg: AppConfig, plotly_source: str
) -> Dict[str, str]:
    out_dir = cfg.output_dir
    stamp = datetime.now().strftime("%Y%m%d")
    safe_sym = report.ticker.symbol.replace("/", "_").replace(".", "_")
    stem = f"{safe_sym}_{report.ticker.market}_{stamp}"
    saved: Dict[str, str] = {}

    if cfg.get("reporting.generate_html", True):
        html_path = out_dir / f"{stem}.html"
        html_path.write_text(
            render_html_report(report, plotly_source=plotly_source), encoding="utf-8"
        )
        saved["html"] = str(html_path)

    if cfg.get("reporting.generate_markdown", True):
        md_path = out_dir / f"{stem}.md"
        md_path.write_text(render_markdown_report(report), encoding="utf-8")
        saved["markdown"] = str(md_path)

    if cfg.get("reporting.generate_json", True):
        json_path = out_dir / f"{stem}.json"
        json_path.write_text(
            json.dumps(report.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
        )
        saved["json"] = str(json_path)

    return saved


def _save_comparison(
    reports: List[ResearchReport],
    html_links: Dict[str, str],
    cfg: AppConfig,
    plotly_source: str,
    tag: str = "compare",
    fx_to_cny: Dict[str, float] | None = None,
    same_company_label: str = "",
) -> Dict[str, str]:
    out_dir = cfg.output_dir
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    saved: Dict[str, str] = {}

    html_path = out_dir / f"{tag}_{stamp}.html"
    html_path.write_text(
        render_comparison_html(
            reports,
            report_links=html_links,
            plotly_source=plotly_source,
            fx_to_cny=fx_to_cny,
            same_company_label=same_company_label,
        ),
        encoding="utf-8",
    )
    saved["html"] = str(html_path)

    md_path = out_dir / f"{tag}_{stamp}.md"
    md_path.write_text(
        render_comparison_markdown(
            reports, fx_to_cny=fx_to_cny, same_company_label=same_company_label
        ),
        encoding="utf-8",
    )
    saved["markdown"] = str(md_path)
    return saved


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="research.py",
        description="AlphaScope 通用跨市场股票调研助手（支持 A股 / 港股 / 美股）",
    )
    parser.add_argument(
        "targets",
        nargs="*",
        help="股票代码或中文名称，可传多个自动横向对比（如: 600519 00700 AAPL 或 茅台 腾讯 苹果）",
    )
    parser.add_argument(
        "-w", "--watchlist",
        type=str,
        default="",
        help="从 config.yaml 读取预设自选股池批量调研（如: core / china_leaders / us_ai）",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="检测所有免费与可选外部数据接口连通性与延迟",
    )
    parser.add_argument(
        "--search",
        type=str,
        default="",
        help="检索股票代码与跨市场候选项（如: --search 宁德）",
    )
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="忽略本地缓存，强制拉取最新实时数据",
    )
    parser.add_argument(
        "--ai",
        action="store_true",
        help="启用 OpenAI 兼容大模型追加投委会文字点评（需在 .env 配置 LLM_API_KEY）",
    )
    parser.add_argument(
        "--offline-html",
        action="store_true",
        help="将 Plotly.js 内联进 HTML，生成完全可离线查看的单文件报告",
    )
    parser.add_argument(
        "--open",
        action="store_true",
        help="生成完成后自动在默认浏览器打开 HTML 可视化研报",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="静默模式：不打印终端大看板，仅输出生成文件路径与核心摘要",
    )
    parser.add_argument(
        "--no-build",
        action="store_true",
        help="仅生成个股研报文件，不自动触发 build_static_site（适合由上层脚本统一构建门户）",
    )
    parser.add_argument(
        "--single-only",
        action="store_true",
        help="仅分析用户指定的单一上市市场，不自动联动同公司港股/美股/A股关联标的",
    )
    parser.add_argument(
        "--config",
        type=str,
        default="",
        help="指定自定义 YAML 配置文件路径（默认读取 config.yaml）",
    )
    return parser


def main() -> int:
    _configure_stdio()
    args = build_parser().parse_args()
    cfg = AppConfig.load(Path(args.config) if args.config else None)
    aggregator = DataAggregator(cfg)
    synthesizer = ResearchSynthesizer(cfg)

    if args.check:
        checks = aggregator.check_health()
        print_health_table(checks)
        return 0

    if args.search:
        cands = aggregator.resolver.search_candidates(args.search, limit=8)
        if not cands:
            print(f"未找到与「{args.search}」匹配的标的。")
            return 1
        print(f"搜索「{args.search}」匹配结果：")
        for idx, c in enumerate(cands, 1):
            print(f"  {idx}. [{c.market}] {c.symbol:<8} {c.name}  (Yahoo: {c.yahoo_symbol} | EM: {c.eastmoney_secid})")
        return 0

    targets: List[str] = list(args.targets)
    tag = "compare"
    if args.watchlist:
        wl = cfg.get(f"watchlists.{args.watchlist}")
        if not wl:
            avail = list((cfg.get("watchlists") or {}).keys())
            print(f"未找到自选股池「{args.watchlist}」，可用列表：{avail}")
            return 1
        targets.extend(wl)
        tag = f"watchlist_{args.watchlist}"

    if not targets:
        print("请指定至少一只股票代码或名称，例如：python research.py 600519 或 python research.py --watchlist core")
        print("查看接口健康状态请运行：python research.py --check")
        return 1

    plotly_source = "inline" if args.offline_html else str(cfg.get("reporting.plotly_source", "cdn"))
    auto_cross = bool(cfg.get("app.auto_include_cross_listings", True)) and (not args.single_only)

    # 解析目标并自动展开同公司的跨市场关联上市标的（如 A+H / 港+美）
    resolved_queue: List[ResolvedTicker] = []
    seen_keys = set()
    same_company_label = ""
    for raw_target in targets:
        try:
            sibs = (
                aggregator.resolver.resolve_with_siblings(raw_target)
                if auto_cross
                else [aggregator.resolver.resolve(raw_target)]
            )
            if len(sibs) > 1:
                sib_desc = " + ".join(f"{t.name}({t.symbol}·{t.market})" for t in sibs)
                print(f"[跨市场识别] 发现「{raw_target}」存在多地上市，将联合分析：{sib_desc}")
                if len(targets) == 1:
                    same_company_label = sibs[0].name
                    tag = f"cross_{sibs[0].symbol}"
            for tk in sibs:
                key = (tk.market, tk.symbol.upper())
                if key not in seen_keys:
                    seen_keys.add(key)
                    resolved_queue.append(tk)
        except Exception as exc:
            print(f"[错误] 标的「{raw_target}」解析失败：{exc}", file=sys.stderr)

    reports: List[ResearchReport] = []
    html_links: Dict[str, str] = {}
    last_html_to_open: str = ""

    for tk in resolved_queue:
        try:
            print(f"\n>>> 正在调研标的：{tk.name} ({tk.symbol} · {tk.market}股) ...")
            bundle = aggregator.fetch_bundle_for_ticker(tk, use_cache=not args.no_cache)
            report = synthesizer.analyze(bundle)

            if args.ai:
                if cfg.llm_api_key:
                    print("    正在调用 LLM 生成投委会深度点评...")
                    report.ai_commentary = generate_llm_commentary(cfg, report)
                else:
                    print("    [提示] 未在 .env 中配置 LLM_API_KEY，跳过 AI 点评。")

            saved = _save_single_report(report, cfg, plotly_source)
            reports.append(report)
            if "html" in saved:
                html_links[f"{report.ticker.market}:{report.ticker.symbol}"] = Path(saved["html"]).name
                last_html_to_open = saved["html"]

            if not args.quiet and cfg.get("reporting.show_terminal_dashboard", True):
                print_terminal_dashboard(report, saved_paths=saved)
            else:
                print(
                    f"    完成: {report.ticker.name}({report.ticker.symbol}·{report.ticker.market}) | "
                    f"综合评分 {report.overall_score:.1f} | 评级【{report.rating}】 | HTML: {saved.get('html', '-')}"
                )
        except Exception as exc:
            print(f"[错误] 标的「{tk.name}({tk.symbol})」调研失败：{exc}", file=sys.stderr)

    if not reports:
        return 1

    if len(reports) >= 2:
        fx_rates = fetch_fx_rates_to_cny(timeout=cfg.timeout)
        cmp_saved = _save_comparison(
            reports,
            html_links,
            cfg,
            plotly_source,
            tag=tag,
            fx_to_cny=fx_rates,
            same_company_label=same_company_label,
        )
        if not args.quiet:
            print_comparison_dashboard(reports, saved_paths=cmp_saved)
        else:
            print(f"\n>>> 已生成跨市场对比看板：{cmp_saved.get('html')} | {cmp_saved.get('markdown')}")
        last_html_to_open = cmp_saved.get("html", last_html_to_open)

    if args.open and last_html_to_open:
        webbrowser.open(Path(last_html_to_open).resolve().as_uri())

    # 自动同步更新静态门户站点 docs/（便于直接推送 GitHub Pages）
    if not getattr(args, "no_build", False):
        try:
            build_static_site(cfg)
        except Exception:
            pass

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
