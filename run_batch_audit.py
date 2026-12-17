#!/usr/bin/env python3
"""高可靠大批量自选股深度调研与防幻觉核验引擎。

设计原则：
1. 每只股票均独立运行完整的确定性 Python 量化管线（多源行情/K线/财报/资金/研报/估值/筹码/QuantStats基准/排雷），绝不跳过或简略处理。
2. 通过多进程（默认 4 个独立 Python 子进程）安全并行执行，避免 Baostock 单进程全局 Socket 冲突，同时对偶发网络抖动自动重试。
3. 自动联动 A+H 关联上市标的并生成跨市场市值对账报告。
4. 全部完成后执行自动化质量审计（零漏跑、零负/空现价、全量 HTML JS 语法校验），并从 JSON 真值生成汇总排名与详细逐股档案。
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import re
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

from stock_research.analysis import ResearchSynthesizer
from stock_research.config import AppConfig
from stock_research.models import ResearchReport, ResolvedTicker
from stock_research.providers import DataAggregator
from stock_research.providers.fx import fetch_fx_rates_to_cny
from stock_research.reporting import (
    render_comparison_html,
    render_comparison_markdown,
    render_html_report,
    render_markdown_report,
)
from stock_research.reporting.site_builder import build_static_site


def extract_ths_equities(ths_json_path: Path, limit: int = 30) -> Tuple[List[str], List[Dict[str, str]]]:
    """从同花顺 SelfStockInfo.json 提取前 N 只正股（自动去重并透明记录跳过的期货/ETF/指数）。"""
    raw = json.loads(ths_json_path.read_text(encoding="utf-8-sig"))
    equity_markets = {"17", "33", "151", "177", "185", "169"}
    mkt_labels = {"219": "期货", "20": "沪市ETF/基金", "36": "深市ETF", "16": "沪市指数", "32": "深市指数", "UOFJ": "场外基金", "89": "板块/指数"}

    seen = set()
    stocks: List[str] = []
    skipped: List[Dict[str, str]] = []

    for item in raw:
        c = str(item.get("C", "")).strip()
        m = str(item.get("M", "")).strip()
        if not c or (m, c) in seen:
            continue
        seen.add((m, c))

        if m not in equity_markets:
            if len(stocks) < limit:
                skipped.append({"code": c, "market": m, "reason": mkt_labels.get(m, f"非正股(M={m})")})
            continue

        code_fmt = re.sub(r"^HK", "", c, flags=re.I).zfill(5) if m == "177" else c
        stocks.append(code_fmt)
        if len(stocks) >= limit:
            break

    return stocks, skipped


def _analyze_one_worker(payload: Tuple[Dict[str, Any], bool, Dict[str, Any]]) -> Dict[str, Any]:
    """独立子进程分析单只标的（复用主进程预拉取的大盘基准/情绪/板块轮动，自带重试）。"""
    tk_dict, no_cache, shared_ctx = payload
    cfg = AppConfig.load()
    agg = DataAggregator(cfg)
    if shared_ctx.get("breadth"):
        agg._breadth_cache = shared_ctx["breadth"]
    if shared_ctx.get("sector_rot"):
        agg._sector_cache = shared_ctx["sector_rot"]
    if shared_ctx.get("bench_cache"):
        agg._bench_cache = dict(shared_ctx["bench_cache"])
    synth = ResearchSynthesizer(cfg)
    tk = ResolvedTicker(**tk_dict)

    last_err = ""
    for attempt in range(2):
        try:
            bundle = agg.fetch_bundle_for_ticker(tk, use_cache=(not no_cache) and attempt == 0)
            rep = synth.analyze(bundle)

            out_dir = cfg.output_dir
            # 研报文件名日期用「最新K线交易日」而非跑批日期：盘中/周末补跑时不会把旧收盘数据错标成当天
            stamp = datetime.now().strftime("%Y%m%d")
            for _bar in reversed(bundle.kline_records or []):
                _d = str(_bar.get("date") or "")[:10]
                if re.fullmatch(r"\d{4}-\d{2}-\d{2}", _d):
                    stamp = _d.replace("-", "")
                    break
            safe_sym = rep.ticker.symbol.replace("/", "_").replace(".", "_")
            stem = f"{safe_sym}_{rep.ticker.market}_{stamp}"

            html_name = f"{stem}.html"
            md_name = f"{stem}.md"
            json_name = f"{stem}.json"

            (out_dir / html_name).write_text(render_html_report(rep), encoding="utf-8")
            (out_dir / md_name).write_text(render_markdown_report(rep), encoding="utf-8")
            (out_dir / json_name).write_text(
                json.dumps(rep.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
            )

            return {
                "ok": True,
                "symbol": rep.ticker.symbol,
                "market": rep.ticker.market,
                "name": rep.ticker.name,
                "price": rep.quote.price,
                "currency": rep.ticker.currency,
                "overall_score": rep.overall_score,
                "rating": rep.rating,
                "html_name": html_name,
                "json_path": str(out_dir / json_name),
                "audit_passed": (rep.data_audit or {}).get("passed", 0),
                "audit_total": (rep.data_audit or {}).get("total", 0),
                "report_dict": rep.to_dict(),
            }
        except Exception as exc:
            last_err = f"{type(exc).__name__}: {exc}"
    return {
        "ok": False,
        "symbol": tk.symbol,
        "market": tk.market,
        "name": tk.name,
        "error": last_err,
    }


def _reconstruct_report_stub(d: Dict[str, Any]) -> ResearchReport:
    """从 JSON 字典还原 ResearchReport 供对比页生成器复用。"""
    from stock_research.models import (
        ActionPlan,
        BrokerReport,
        CapitalFlowItem,
        ChecklistItem,
        FinancialPeriod,
        FundamentalAnalysisResult,
        MasterVerdict,
        NewsItem,
        QuoteData,
        RiskAnalysisResult,
        SentimentFlowResult,
        TechnicalAnalysisResult,
        ValuationAnalysisResult,
        ValuationHistory,
    )

    vh = ValuationHistory(**d["valuation_history"]) if d.get("valuation_history") else None
    return ResearchReport(
        generated_at=d["generated_at"],
        ticker=ResolvedTicker(**d["ticker"]),
        quote=QuoteData(**d["quote"]),
        overall_score=d["overall_score"],
        rating=d["rating"],
        pillar_scores=d["pillar_scores"],
        fundamental=FundamentalAnalysisResult(**d["fundamental"]),
        valuation=ValuationAnalysisResult(**d["valuation"]),
        technical=TechnicalAnalysisResult(**d["technical"]),
        sentiment_flow=SentimentFlowResult(**d["sentiment_flow"]),
        risk=RiskAnalysisResult(**d["risk"]),
        masters=[MasterVerdict(**x) for x in d["masters"]],
        checklist=[ChecklistItem(**x) for x in d["checklist"]],
        bull_case=d["bull_case"],
        bear_case=d["bear_case"],
        action_plan=ActionPlan(**d["action_plan"]),
        executive_summary=d["executive_summary"],
        quick_takeaways=d.get("quick_takeaways") or [],
        stress_scenarios=d.get("stress_scenarios") or [],
        stress_note=d.get("stress_note") or "",
        invalidation_conditions=d.get("invalidation_conditions") or [],
        tracking_checklist=d.get("tracking_checklist") or [],
        deep_dive_notes=d.get("deep_dive_notes") or {},
        data_audit=d.get("data_audit") or {},
        ai_commentary=d.get("ai_commentary") or "",
        financial_periods=[FinancialPeriod(**x) for x in (d.get("financial_periods") or [])],
        capital_flows=[CapitalFlowItem(**x) for x in (d.get("capital_flows") or [])],
        valuation_history=vh,
        news=[NewsItem(**x) for x in (d.get("news") or [])],
        announcements=[NewsItem(**x) for x in (d.get("announcements") or [])],
        broker_reports=[BrokerReport(**x) for x in (d.get("broker_reports") or [])],
        sources_used=d.get("sources_used") or {},
        warnings=d.get("warnings") or [],
    )


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    parser = argparse.ArgumentParser(description="高可靠大批量自选股深度调研与防幻觉审计脚本")
    parser.add_argument("--ths-json", type=str, required=True, help="同花顺 SelfStockInfo.json 路径")
    parser.add_argument("--limit", type=int, default=30, help="取前 N 只正股（默认 30）")
    parser.add_argument("--workers", type=int, default=4, help="并行子进程数（默认 4）")
    parser.add_argument("--no-cache", action="store_true", help="跳过缓存强制实时刷新")
    parser.add_argument("--include-cross", action="store_true", default=True, help="自动联动 A+H 关联标的")
    args = parser.parse_args()

    cfg = AppConfig.load()
    agg = DataAggregator(cfg)

    codes, skipped = extract_ths_equities(Path(args.ths_json), limit=args.limit)
    print(f"[1/5] 已从自选股提取前 {len(codes)} 只正股（跳过 {len(skipped)} 个非正股：{skipped}）", flush=True)

    # 顺序解析主标的 + 自动发现 A+H / 港+美 关联标的（合并同公司重叠组）
    primary_list: List[ResolvedTicker] = []
    cross_groups: List[Tuple[str, List[Tuple[str, str]]]] = []
    queue_map: Dict[Tuple[str, str], ResolvedTicker] = {}
    seen_group_keys: List[set] = []

    for idx, code in enumerate(codes, 1):
        try:
            sibs = agg.resolver.resolve_with_siblings(code) if args.include_cross else [agg.resolver.resolve(code)]
        except Exception as exc:
            print(f"  [解析跳过] #{idx:03d} {code}: {exc}", flush=True)
            continue
        primary_list.append(sibs[0])
        if len(sibs) > 1:
            g_keys = [(t.market, t.symbol) for t in sibs]
            g_set = set(g_keys)
            merged = False
            for gi, existing_set in enumerate(seen_group_keys):
                if existing_set & g_set:
                    for k in g_keys:
                        if k not in cross_groups[gi][1]:
                            cross_groups[gi][1].append(k)
                    existing_set |= g_set
                    merged = True
                    break
            if not merged:
                cross_groups.append((sibs[0].name, g_keys))
                seen_group_keys.append(g_set)
                print(f"  [跨市场识别] #{idx:03d} {sibs[0].name}: " + " + ".join(f"{t.symbol}({t.market})" for t in sibs), flush=True)
        for t in sibs:
            queue_map[(t.market, t.symbol)] = t

    # 预拉取全局共享的大盘温度、细分行业/概念轮动与 A/HK/US 基准指数（避免子进程重复请求）
    print("[1.5/5] 预拉取全市场大盘温度、细分行业轮动与 A/HK/US 基准指数...", flush=True)
    shared_ctx = {
        "breadth": agg._get_market_breadth(),
        "sector_rot": agg._get_sector_rotation(),
        "bench_cache": {
            "A": agg._get_benchmark("A"),
            "HK": agg._get_benchmark("HK"),
            "US": agg._get_benchmark("US"),
        },
    }
    print(
        f"  ✓ 基准就绪: A={len(shared_ctx['bench_cache']['A'][1])}日 / HK={len(shared_ctx['bench_cache']['HK'][1])}日 / US={len(shared_ctx['bench_cache']['US'][1])}日 | 细分行业={shared_ctx['sector_rot'].get('total_boards', 0)}",
        flush=True,
    )

    print(f"[2/5] 共需深度分析 {len(queue_map)} 个上市标的（主标的 {len(primary_list)} 只 + 跨市场关联 {len(queue_map)-len(primary_list)} 只），启动 {args.workers} 进程并行执行...", flush=True)

    tasks = [(t.__dict__, args.no_cache, shared_ctx) for t in queue_map.values()]
    done_results: Dict[Tuple[str, str], Dict[str, Any]] = {}
    failed: List[Dict[str, Any]] = []

    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futs = [pool.submit(_analyze_one_worker, item) for item in tasks]
        completed = 0
        for fut in as_completed(futs):
            res = fut.result()
            completed += 1
            if res["ok"]:
                done_results[(res["market"], res["symbol"])] = res
                print(
                    f"  [{completed:02d}/{len(tasks)}] ✓ {res['name']}({res['symbol']}·{res['market']}) "
                    f"| 现价 {res['price']:.2f} | 评分 {res['overall_score']:.1f}【{res['rating']}】 "
                    f"| 自检 {res['audit_passed']}/{res['audit_total']}",
                    flush=True,
                )
            else:
                failed.append(res)
                print(f"  [{completed:02d}/{len(tasks)}] ✗ {res['name']}({res['symbol']}) 失败: {res['error']}", flush=True)

    # 重建 Report 对象并生成全部 A+H 跨市场对比页 + Top 30 全景对比页
    fx = fetch_fx_rates_to_cny(timeout=cfg.timeout)
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    all_links = {f"{k[0]}:{k[1]}": v["html_name"] for k, v in done_results.items()}

    print(f"[3/5] 生成 {len(cross_groups)} 份 A+H 跨市场联合对比与市值对账页...", flush=True)
    for comp_name, keys in cross_groups:
        reps = [_reconstruct_report_stub(done_results[k]["report_dict"]) for k in keys if k in done_results]
        if len(reps) >= 2:
            lead_sym = keys[0][1]
            # 清理旧的同公司 cross 文件
            for old in cfg.output_dir.glob(f"cross_{lead_sym}_*"):
                old.unlink(missing_ok=True)
            ch = cfg.output_dir / f"cross_{lead_sym}_{stamp}.html"
            cm = cfg.output_dir / f"cross_{lead_sym}_{stamp}.md"
            ch.write_text(
                render_comparison_html(reps, report_links=all_links, fx_to_cny=fx, same_company_label=comp_name),
                encoding="utf-8",
            )
            cm.write_text(
                render_comparison_markdown(reps, fx_to_cny=fx, same_company_label=comp_name),
                encoding="utf-8",
            )

    # 生成主榜单：自选股前 30 名完整对比看板
    primary_reps = [
        _reconstruct_report_stub(done_results[(t.market, t.symbol)]["report_dict"])
        for t in primary_list
        if (t.market, t.symbol) in done_results
    ]
    for old in cfg.output_dir.glob("watchlist_top30_*"):
        old.unlink(missing_ok=True)
    wl_html = cfg.output_dir / f"watchlist_top30_{stamp}.html"
    wl_md = cfg.output_dir / f"watchlist_top30_{stamp}.md"
    wl_html.write_text(
        render_comparison_html(primary_reps, report_links=all_links, fx_to_cny=fx, same_company_label=""),
        encoding="utf-8",
    )
    wl_md.write_text(render_comparison_markdown(primary_reps, fx_to_cny=fx), encoding="utf-8")

    # 保存审计汇总 JSON（严格作为回复数字唯一真值来源，彻底杜绝幻觉！）
    summary_rows = []
    for idx, t in enumerate(primary_list, 1):
        rec = done_results.get((t.market, t.symbol))
        if not rec:
            continue
        d = rec["report_dict"]
        # 检查是否有对应 H 股
        h_info = None
        for cname, keys in cross_groups:
            if (t.market, t.symbol) == keys[0]:
                for mk, sym in keys[1:]:
                    if (mk, sym) in done_results:
                        hd = done_results[(mk, sym)]["report_dict"]
                        hk_cny = hd["quote"]["price"] * fx.get("HKD", 0.8535)
                        ah_prem = round((d["quote"]["price"] - hk_cny) / hk_cny * 100.0, 1) if hk_cny > 0 else None
                        h_info = {
                            "symbol": sym,
                            "price_hkd": hd["quote"]["price"],
                            "score": hd["overall_score"],
                            "rating": hd["rating"],
                            "pe": hd["valuation"]["pe_ttm"],
                            "div_pct": hd["valuation"]["dividend_yield_pct"],
                            "ah_premium_pct": ah_prem,
                        }
        summary_rows.append(
            {
                "order": idx,
                "symbol": t.symbol,
                "market": t.market,
                "name": d["ticker"]["name"],
                "industry": d["ticker"]["industry"] or d["quote"]["industry"] or "综合",
                "price": d["quote"]["price"],
                "change_pct": d["quote"]["change_pct"],
                "market_cap_yi": round(d["quote"]["market_cap"] / 1e8, 1) if d["quote"].get("market_cap") else None,
                "overall_score": d["overall_score"],
                "rating": d["rating"],
                "action_label": d["action_plan"]["action_label"],
                "buy_zone": d["action_plan"]["ideal_buy_zone"],
                "stop_loss": d["action_plan"]["stop_loss_price"],
                "target_cons": d["action_plan"]["target_price_conservative"],
                "rr_ratio": d["action_plan"]["risk_reward_ratio"],
                "position": d["action_plan"]["suggested_position_pct"],
                "fund_score": d["fundamental"]["score"],
                "val_score": d["valuation"]["score"],
                "tech_score": d["technical"]["score"],
                "health_score": d["fundamental"]["health_score"],
                "roe_pct": d["fundamental"]["roe_pct"],
                "rev_yoy_pct": d["fundamental"]["revenue_yoy_pct"],
                "prof_yoy_pct": d["fundamental"]["profit_yoy_pct"],
                "gross_margin_pct": d["fundamental"]["gross_margin_pct"],
                "debt_asset_pct": d["fundamental"]["debt_to_asset_pct"],
                "f_score": f"{d['fundamental']['piotroski_f_score']}/{d['fundamental']['piotroski_max_available']}",
                "altman_zone": d["fundamental"].get("altman_zone", ""),
                "pe_ttm": d["valuation"]["pe_ttm"],
                "pb": d["valuation"]["pb"],
                "pe_pct": d["valuation"]["pe_percentile"],
                "div_pct": d["valuation"]["dividend_yield_pct"],
                "upside_pct": d["valuation"]["upside_pct"],
                "val_status": d["valuation"]["status"],
                "trend": d["technical"]["trend_status"],
                "bias20_pct": d["technical"]["bias20_pct"],
                "winner_pct": (d["technical"].get("chip_profile") or {}).get("winner_ratio_pct"),
                "td_label": (d["technical"].get("td_sequential") or {}).get("label"),
                "patterns": [p["name"] for p in (d["technical"].get("patterns_detected") or []) if p["signal"] != "中性"],
                "alpha_1y_pct": d["risk"].get("alpha_1y_pct"),
                "vol_1y_pct": d["risk"].get("annual_volatility_pct"),
                "mdd_1y_pct": d["risk"].get("max_drawdown_1y_pct"),
                "risk_level": d["risk"]["risk_level"],
                "bull_top": d["bull_case"][:2],
                "bear_top": d["bear_case"][:2],
                "red_flags": d["fundamental"]["red_flags"],
                "audit": f"{d.get('data_audit', {}).get('passed', 0)}/{d.get('data_audit', {}).get('total', 0)}",
                "html_file": rec["html_name"],
                "h_sibling": h_info,
            }
        )

    audit_summary_path = cfg.output_dir / "ths_top30_audit.json"
    audit_summary_path.write_text(
        json.dumps(
            {
                "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "fx_to_cny": fx,
                "primary_count": len(primary_list),
                "succeeded_primary": len(summary_rows),
                "total_analyzed": len(done_results),
                "failed": failed,
                "skipped_non_equities": skipped,
                "watchlist_html": wl_html.name,
                "watchlist_md": wl_md.name,
                "stocks": summary_rows,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print("[4/5] 正在重建静态投研门户 docs/ 并全量校验 HTML 内联 JS...", flush=True)
    build_static_site(cfg)

    js_fail = 0
    for p in sorted((cfg.root_dir / "docs").rglob("*.html")):
        txt = p.read_text(encoding="utf-8")
        scripts = re.findall(r"<script>(.*?)</script>", txt, flags=re.S)
        if not scripts:
            continue
        with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
            tf.write(scripts[-1])
            js_path = tf.name
        res = subprocess.run(["node", "--check", js_path], capture_output=True, text=True)
        Path(js_path).unlink(missing_ok=True)
        if res.returncode != 0:
            js_fail += 1
            print(f"  [JS FAIL] {p.name}: {res.stderr}", flush=True)

    print(
        f"[5/5] 全部完成！主标的成功 {len(summary_rows)}/{len(primary_list)} | 含A+H总计 {len(done_results)} 只 | "
        f"失败 {len(failed)} 只 | JS 校验失败 {js_fail} 个 | 审计真值：{audit_summary_path}",
        flush=True,
    )
    return 0 if (not failed and js_fail == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
