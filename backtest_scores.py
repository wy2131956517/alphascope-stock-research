#!/usr/bin/env python3
r"""评分可验证性回测（点时间重建 + 前瞻收益检验）。

把整套五维评分放回过去某段真实历史：站在每个锚点当日，只用当时已经公开的数据重算分数，
再看之后 10 / 20 个交易日的真实涨跌，检验分数到底有没有区分度。

用法示例：
    # 先在中海油单票上验证机制（推荐第一步）
    .\.venv\Scripts\python.exe backtest_scores.py --stocks 600938 --start 2026-09-25 --step 5

    # 全量自选股（默认读门户 manifest 的 120 只）
    .\.venv\Scripts\python.exe backtest_scores.py --start 2026-09-25 --step 5 --workers 4

输出：backtest/scores_raw.json（逐票逐锚点明细）+ backtest/report.html（IC 与分层表）
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from stock_research.analysis import ResearchSynthesizer
from stock_research.analysis.horizons import compute_from_report
from stock_research.asof import (
    checkpoint_dates,
    forward_return,
    slice_bundle,
    spearman,
    summarize_checkpoint,
    verify_audit,
)
from stock_research.config import AppConfig
from stock_research.models import ResolvedTicker
from stock_research.providers import DataAggregator


def _load_watchlist(root: Path) -> List[Dict[str, str]]:
    """从门户 manifest 读自选股清单（symbol + market + name）。"""
    manifest = root / "docs" / "manifest.json"
    if not manifest.exists():
        return []
    data = json.loads(manifest.read_text(encoding="utf-8"))
    out = []
    for s in data.get("stocks") or []:
        sym, mkt = s.get("symbol"), s.get("market")
        if sym and mkt:
            out.append({"symbol": str(sym), "market": str(mkt), "name": s.get("name", "")})
    return out


def _ticker_dicts(root: Path, stocks_arg: str, limit: int) -> List[Dict[str, Any]]:
    """把 stock 参数/清单解析成 ResolvedTicker 的字段字典（在主进程算好，子进程只负责跑）。"""
    cfg = AppConfig.load()
    agg = DataAggregator(cfg)
    out: List[Dict[str, Any]] = []
    skipped: List[str] = []

    if stocks_arg:
        for raw in [s for s in stocks_arg.replace(",", " ").split() if s]:
            try:
                out.append(agg.resolver.resolve(raw).__dict__)
            except Exception as exc:  # noqa: BLE001
                skipped.append(f"{raw}({type(exc).__name__})")
    else:
        for row in _load_watchlist(root):
            sym, want = row["symbol"], row["market"]
            try:
                tk = agg.resolver.resolve(sym)
            except Exception as exc:  # noqa: BLE001
                skipped.append(f"{sym}.{want}({type(exc).__name__})")
                continue
            if want and tk.market != want:
                skipped.append(f"{sym}.{want}(解析为{tk.market})")
                continue
            out.append(tk.__dict__)

    if limit:
        out = out[:limit]
    if skipped:
        print(f"[跳过 {len(skipped)} 只] {', '.join(skipped[:8])}{' …' if len(skipped) > 8 else ''}")
    return out


def _load_offline_tickers(root: Path, stocks_arg: str, limit: int) -> List[Dict[str, Any]]:
    """从 .cache/<MARKET>_<SYMBOL>.json 直接读取已缓存标的元信息（零网络，毫秒级）。"""
    cache_dir = root / ".cache"
    want_set = {s.strip().upper() for s in stocks_arg.replace(",", " ").split() if s.strip()} if stocks_arg else set()
    manifest_rows = _load_watchlist(root)
    out: List[Dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for row in manifest_rows:
        sym, mkt = str(row["symbol"]), str(row["market"])
        if want_set and sym.upper() not in want_set:
            continue
        safe = f"{mkt}_{sym}".replace("/", "_").replace(".", "_")
        fp = cache_dir / f"{safe}.json"
        if not fp.exists():
            continue
        try:
            tk = json.loads(fp.read_text(encoding="utf-8")).get("ticker")
            if isinstance(tk, dict) and tk.get("symbol"):
                k = (str(tk.get("market")), str(tk.get("symbol")))
                if k not in seen:
                    seen.add(k)
                    out.append(tk)
        except Exception:
            continue
    if limit:
        out = out[:limit]
    return out


def _worker(payload: Tuple[Dict[str, Any], List[str], List[int], bool, bool]) -> List[Dict[str, Any]]:
    """子进程：拉一次全量数据包，然后在多个锚点上切片重算分数。"""
    tk_dict, checkpoints, horizons, no_cache, offline_cache = payload
    cfg = AppConfig.load()
    agg = DataAggregator(cfg)
    synth = ResearchSynthesizer(cfg)
    tk = ResolvedTicker(**tk_dict)

    try:
        if offline_cache:
            cpath = agg._cache_path(tk)
            if not cpath.exists():
                raise FileNotFoundError(f"缺少本地缓存 {cpath.name}")
            bundle = agg._bundle_from_dict(json.loads(cpath.read_text(encoding="utf-8")))
            agg._backfill_quote_from_financials(bundle.quote, bundle.financials, bundle.ticker.market)
        else:
            bundle = agg.fetch_bundle_for_ticker(tk, use_cache=not no_cache)
    except Exception as exc:  # noqa: BLE001
        return [
            {
                "symbol": tk.symbol,
                "market": tk.market,
                "name": tk.name,
                "as_of": cp,
                "ok": False,
                "error": f"抓取失败 {type(exc).__name__}: {exc}",
            }
            for cp in checkpoints
        ]

    records: List[Dict[str, Any]] = []
    for cp in checkpoints:
        base = {"symbol": tk.symbol, "market": tk.market, "name": tk.name, "as_of": cp}
        try:
            sliced, audit = slice_bundle(bundle, cp)
            violations, warnings = verify_audit(audit)
            rep = synth.analyze(sliced)
            rec = {
                **base,
                "ok": True,
                "score": rep.overall_score,
                "rating": rep.rating,
                "pillars": {k: round(float(v), 1) for k, v in (rep.pillar_scores or {}).items()},
                "hz": _horizon_scores(rep),
                "audit": audit,
                "violations": violations,
                "warnings": warnings,
                "data_audit": {
                    "passed": (rep.data_audit or {}).get("passed"),
                    "total": (rep.data_audit or {}).get("total"),
                },
            }
            for h in horizons:
                rec[f"fwd{h}"] = forward_return(bundle.kline_records, cp, h)
            records.append(rec)
        except Exception as exc:  # noqa: BLE001
            records.append({**base, "ok": False, "error": f"{type(exc).__name__}: {exc}"})
    return records


def _horizon_scores(rep) -> Dict[str, Optional[float]]:
    """点时间重建出的研报 → 三视角分（短期/中期/长期），用于检验三套分的预测力。"""
    try:
        hz = compute_from_report(rep.to_dict())
        return {
            "h_short": (hz.get("h_short") or {}).get("score"),
            "h_mid": (hz.get("h_mid") or {}).get("score"),
            "h_long": (hz.get("h_long") or {}).get("score"),
        }
    except Exception:
        return {"h_short": None, "h_mid": None, "h_long": None}


def _horizon_validation(records: List[Dict[str, Any]], horizons: List[int]) -> Dict[str, Any]:
    """三视角分 × 前瞻窗口 的 IC 均值 / t 值（按锚点做横截面秩相关，再对锚点取平均）。"""
    out: Dict[str, Any] = {}
    for hk in ("h_short", "h_mid", "h_long"):
        out[hk] = {}
        for h in horizons:
            fk = f"fwd{h}"
            per_cp: Dict[str, List[Tuple[float, float]]] = {}
            for r in records:
                sc = (r.get("hz") or {}).get(hk)
                fv = r.get(fk)
                if sc is None or fv is None:
                    continue
                per_cp.setdefault(r["as_of"], []).append((float(sc), float(fv)))
            ics: List[float] = []
            for _cp, pairs in per_cp.items():
                if len(pairs) < 5:
                    continue
                ic = spearman([p[0] for p in pairs], [p[1] for p in pairs])
                if ic is not None:
                    ics.append(ic)
            n = len(ics)
            if n:
                mean = sum(ics) / n
                sd = (sum((x - mean) ** 2 for x in ics) / n) ** 0.5 if n > 1 else 0.0
                se = sd / (n ** 0.5) if n > 1 else 0.0
                t = (mean / se) if se > 0 else None
                out[hk][str(h)] = {
                    "n_checkpoints": n,
                    "ic_mean": round(mean, 4),
                    "ic_std": round(sd, 4),
                    "t": round(t, 2) if t is not None else None,
                }
            else:
                out[hk][str(h)] = {"n_checkpoints": 0, "ic_mean": None, "ic_std": None, "t": None}
    return out


def _table(cps: Dict[str, Any]) -> str:
    rows = []
    for cp in sorted(cps.keys()):
        s = cps[cp]
        cells = [f"<td><b>{cp}</b></td>", f"<td class='num'>{s['n_stocks']}</td>"]
        for h in ("10", "20"):
            hd = s["horizons"].get(h, {})
            ic = hd.get("ic")
            q = hd.get("quintile", {}) or {}
            spread = q.get("top_minus_bottom")
            mono = q.get("monotonic")
            cells.append(
                f"<td class='num'>{ic if ic is not None else '—'}</td>"
                f"<td class='num'>{hd.get('coverage', '—')}</td>"
                f"<td class='num'>{spread if spread is not None else '—'}</td>"
                f"<td class='num'>{mono if mono is not None else '—'}</td>"
            )
        rows.append("<tr>" + "".join(cells) + "</tr>")
    head = (
        "<table><thead><tr><th>锚点</th><th class='num'>标的数</th>"
        "<th class='num'>10日IC</th><th class='num'>覆盖</th><th class='num'>Q1-Q5(%)</th><th class='num'>单调性</th>"
        "<th class='num'>20日IC</th><th class='num'>覆盖</th><th class='num'>Q1-Q5(%)</th><th class='num'>单调性</th>"
        "</tr></thead><tbody>"
    )
    return head + "".join(rows) + "</tbody></table>"


def _render_html(payload: Dict[str, Any], out_path: Path) -> None:
    cps = payload["checkpoints_summary"]
    cps_a = payload.get("checkpoints_summary_a") or {}
    html = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>评分可验证性回测</title>
<style>
body{{font-family:-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;margin:0;padding:26px;background:#f7f8fa;color:#111827}}
.wrap{{max-width:1240px;margin:0 auto}}
h1{{font-size:22px;margin:0 0 6px}} .sub{{color:#6b7280;font-size:13px;margin-bottom:18px}}
.card{{background:#fff;border:1px solid #e5e7eb;border-radius:12px;padding:18px;margin-bottom:16px}}
table{{width:100%;border-collapse:collapse;font-size:13px}}
th,td{{padding:7px 9px;border-bottom:1px solid #f0f1f4;text-align:left}}
th{{color:#6b7280;font-weight:600;font-size:12px}}
.num{{text-align:right;font-variant-numeric:tabular-nums}}
.warn{{background:#fff7ed;border-color:#fed7aa}}
h3{{margin:0 0 10px;font-size:15px}}
</style></head><body><div class="wrap">
<h1>评分可验证性回测</h1>
<div class="sub">区间 {payload['start']} → {payload['end']}，锚点间隔 {payload['step']} 个交易日，
共 {len(cps)} 个锚点，覆盖 {payload['n_stocks']} 只标的（成功记录 {payload['n_records_ok']} 条，
前视违规 {payload['n_violations']} 条，数据缺口提示 {payload.get('n_warnings', 0)} 条），
生成于 {payload['generated_at']}</div>

<div class="card">
<h3>A股口径（主口径 · 有完整历史估值序列）</h3>
{_table(cps_a) if cps_a else '<div class="sub">无A股记录</div>'}
</div>

<div class="card">
<h3>全市场口径（含港股/美股，估值序列缺失时该维度权重已重新归一）</h3>
{_table(cps)}
</div>

<div class="card warn">
<h3>必须一起看的三条限制</h3>
<div style="font-size:13px;line-height:1.75;color:#374151">
1. <b>区间短</b>：锚点数量少、窗口高度重叠，IC 标准误很大，只能看方向，不能据此反解权重。<br>
2. <b>幸存者偏差</b>：样本取自「今天仍在门户上的自选股」，过去两个月未经历退市/剔除，结果系统性偏乐观。<br>
3. <b>维度缺失</b>：两融、主力资金全历史、机构目标价等当日快照已剔除，权重重新归一，与线上实盘评分不完全等价。
</div></div>
</div></body></html>"""
    out_path.write_text(html, encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description="评分可验证性回测（点时间重建）")
    ap.add_argument("--stocks", default="", help="指定股票（空格/逗号分隔），留空则用门户 manifest 全量")
    ap.add_argument("--start", default="2026-09-25", help="锚点起始日期 YYYY-MM-DD")
    ap.add_argument("--end", default=datetime.now().strftime("%Y-%m-%d"), help="锚点结束日期")
    ap.add_argument("--step", type=int, default=5, help="锚点间隔（交易日），默认 5 即周频")
    ap.add_argument("--horizons", default="10,20", help="前瞻收益天数，逗号分隔")
    ap.add_argument("--limit", type=int, default=0, help="只跑前 N 只（调试用）")
    ap.add_argument("--workers", type=int, default=4, help="并行进程数")
    ap.add_argument("--no-cache", action="store_true", help="忽略缓存重新抓取")
    ap.add_argument("--offline-cache", action="store_true", help="强制离线复算：直接读取 .cache 下已有数据包，忽略 30 分钟 TTL 零网络重跑")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent
    horizons = [int(x) for x in args.horizons.split(",") if x.strip()]
    tickers = _load_offline_tickers(root, args.stocks, args.limit) if args.offline_cache else _ticker_dicts(root, args.stocks, args.limit)
    if not tickers:
        print("没有可用标的，退出")
        return 2
    print(f"标的数：{len(tickers)}，准备取锚点…", flush=True)

    # 用第一只标的的交易日历生成锚点（优先选 A 股标的）
    cfg = AppConfig.load()
    agg = DataAggregator(cfg)
    ref_tk = next((t for t in tickers if t.get("market") == "A"), tickers[0])
    if args.offline_cache:
        ref = agg._bundle_from_dict(json.loads(agg._cache_path(ResolvedTicker(**ref_tk)).read_text(encoding="utf-8")))
    else:
        ref = agg.fetch_bundle_for_ticker(ResolvedTicker(**ref_tk), use_cache=True)
    cal = [str(b.get("date")) for b in ref.kline_records]
    cps = checkpoint_dates(cal, args.start, args.end, args.step)
    if not cps:
        print(f"区间 {args.start}~{args.end} 内无交易日锚点")
        return 2
    print(f"锚点 {len(cps)} 个：{', '.join(cps)}", flush=True)
    print(f"前瞻窗口：{horizons} 个交易日\n开始计算（{args.workers} 个进程）…", flush=True)

    all_records: List[Dict[str, Any]] = []
    payloads = [(t, cps, horizons, args.no_cache, args.offline_cache) for t in tickers]
    t0 = datetime.now()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(_worker, p): p[0]["symbol"] for p in payloads}
        done = 0
        for fut in as_completed(futures):
            sym = futures[fut]
            done += 1
            try:
                recs = fut.result()
            except Exception as exc:  # noqa: BLE001
                print(f"[{done}/{len(payloads)}] {sym} 子进程异常: {exc}")
                continue
            all_records.extend(recs)
            ok = sum(1 for r in recs if r.get("ok"))
            print(f"[{done}/{len(payloads)}] {sym}: {ok}/{len(recs)} 个锚点成功")
    print(f"\n计算完成，用时 {(datetime.now() - t0).total_seconds():.1f}s")

    ok_records = [r for r in all_records if r.get("ok")]
    viol = [r for r in ok_records if r.get("violations")]
    warn = [r for r in ok_records if r.get("warnings")]
    if viol:
        print(f"⚠ {len(viol)} 条记录存在前视风险（数据越过锚点），该部分结果不可用，明细见 scores_raw.json")
    else:
        print("✓ 全部记录通过点时间校验：K线末日与财报公告日均未越过锚点")
    if warn:
        kinds: Dict[str, int] = {}
        for r in warn:
            for w in r["warnings"]:
                kinds[w.split("：")[0]] = kinds.get(w.split("：")[0], 0) + 1
        print(f"ℹ {len(warn)} 条记录带数据缺口提示：" + "，".join(f"{k}×{v}" for k, v in kinds.items()))

    def _by_cp(records: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
        b: Dict[str, List[Dict[str, Any]]] = {}
        for r in records:
            b.setdefault(r["as_of"], []).append(r)
        return b

    by_cp = _by_cp(ok_records)
    by_cp_a = _by_cp([r for r in ok_records if r.get("market") == "A"])
    summary = {cp: summarize_checkpoint(rs, horizons) for cp, rs in by_cp.items()}
    summary_a = {cp: summarize_checkpoint(rs, horizons) for cp, rs in by_cp_a.items()}
    hz_val = _horizon_validation(ok_records, horizons)
    hz_val_a = _horizon_validation([r for r in ok_records if r.get("market") == "A"], horizons)

    out_dir = root / "backtest"
    out_dir.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    payload = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "start": args.start,
        "end": args.end,
        "step": args.step,
        "horizons": horizons,
        "n_stocks": len(tickers),
        "n_records_ok": len(ok_records),
        "n_violations": len(viol),
        "n_warnings": len(warn),
        "checkpoints_summary": summary,
        "checkpoints_summary_a": summary_a,
        "horizon_validation": hz_val,
        "horizon_validation_a": hz_val_a,
        "records": all_records,
    }
    raw_path = out_dir / f"scores_raw_{stamp}.json"
    raw_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "latest.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    slim = {k: v for k, v in payload.items() if k != "records"}
    (out_dir / "summary.json").write_text(json.dumps(slim, ensure_ascii=False, indent=2), encoding="utf-8")
    _render_html(payload, out_dir / "report.html")

    def _print_summary(title: str, cps: Dict[str, Any]) -> None:
        print(f"\n=== {title} ===")
        for cp in sorted(cps):
            s = cps[cp]
            h10, h20 = s["horizons"].get("10", {}), s["horizons"].get("20", {})
            print(
                f"{cp}  n={s['n_stocks']:3d}  "
                f"IC10={h10.get('ic')}  Q1-Q5_10={h10.get('quintile', {}).get('top_minus_bottom')}  "
                f"IC20={h20.get('ic')}  Q1-Q5_20={h20.get('quintile', {}).get('top_minus_bottom')}"
            )
        for h in horizons:
            vals = [
                v["horizons"][str(h)]["ic"]
                for v in cps.values()
                if v["horizons"].get(str(h), {}).get("ic") is not None
            ]
            if vals:
                n = len(vals)
                mean = sum(vals) / n
                sd = (sum((x - mean) ** 2 for x in vals) / n) ** 0.5 if n > 1 else 0.0
                se = sd / max(n ** 0.5, 1)
                print(f"平均 IC{h} = {mean:+.3f}（{n} 个锚点，标准差 {sd:.3f}，标准误约 {se:.3f}）")

    _print_summary("A股口径（主）", summary_a)
    _print_summary("全市场口径", summary)
    for label, hv in (("A股", hz_val_a), ("全市场", hz_val)):
        print(f"\n=== 三视角分验证（{label}）===")
        for hk in ("h_short", "h_mid", "h_long"):
            parts = []
            for h, st in (hv.get(hk) or {}).items():
                parts.append(f"fwd{h}: IC={st['ic_mean']} t={st['t']} (n={st['n_checkpoints']})")
            print(f"{hk:8s} " + " | ".join(parts))
    print(f"\n明细：{raw_path}")
    print(f"报告：{out_dir / 'report.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())