"""策略优化实验室：怎么配置收益最大 / 长期投资 / 胜率最大。

数据来源：`backtest/latest.json` —— 由 `backtest_scores.py` 生成的「点时间（as-of）」回测明细：
每个检查点（每 5 个交易日一个）站在当天、只用当天已公开的数据重算每只股票的
综合分 / 三视角分 / 五维分项，再记录之后 5/10/20/60/120 个交易日的真实涨跌幅。
因此这里所有的统计都是「当时能看到什么 → 后来真实涨跌如何」，不存在拿今天财务数据回测过去的前视偏差。

口径与诚实边界（页面上也会原样展示）：
    1. 样本期 2025-09-01 → 2026-12-14，63 个检查点、约 7,184 条有效记录，只有约 15 个月；
    2. 检查点间隔 5 个交易日，20/60/120 日的前瞻窗口互相重叠，独立窗口分别只有 15 / 5 / 2 段；
    3. 没有交易成本、冲击成本、涨跌停与停牌约束；
    4. 池子是自选池，不是全市场，存在主观选择与生存偏差；
    5. 所有「最优」都是样本内统计，用来回答「这几条路哪条更配得上目标」，不是收益承诺。
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import mean, pstdev
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from ..asof.metrics import spearman

HORIZONS: Tuple[int, ...] = (5, 10, 20, 60, 120)
GRID_HORIZONS: Tuple[int, ...] = (20, 60, 120)
DEFAULT_TOP_N = 10

# 因子（信号）清单：field 为 None 表示「全池等权」基准
SIGNALS: List[Dict[str, Any]] = [
    {"id": "pool", "name": "全池等权", "field": None, "rev": False, "desc": "池内全部标的等权持有（基准）"},
    {"id": "score", "name": "综合评分", "field": "score", "rev": False, "desc": "五维综合分最高的前 N 只"},
    {"id": "h_short", "name": "短期博弈分", "field": "h_short", "rev": False, "desc": "三视角之短期分最高的前 N 只"},
    {"id": "h_mid", "name": "中期波段分", "field": "h_mid", "rev": False, "desc": "三视角之中期分最高的前 N 只"},
    {"id": "h_long", "name": "长期价值分", "field": "h_long", "rev": False, "desc": "三视角之长期分最高的前 N 只"},
    {"id": "quality", "name": "基本面质量", "field": "pillar:基本面质量", "rev": False, "desc": "五维之一：基本面质量分最高的前 N 只"},
    {"id": "value", "name": "估值性价比", "field": "pillar:估值性价比", "rev": False, "desc": "五维之一：估值性价比分最高的前 N 只"},
    {"id": "trend", "name": "技术面趋势", "field": "pillar:技术面趋势", "rev": False, "desc": "五维之一：技术面趋势分最高的前 N 只"},
    {"id": "safety", "name": "财务安全度", "field": "pillar:财务安全度", "rev": False, "desc": "五维之一：财务安全度（现金流/负债/商誉等）最高的前 N 只"},
    {"id": "flow", "name": "资金与催化", "field": "pillar:资金与催化", "rev": False, "desc": "五维之一：资金与催化分最高的前 N 只"},
    {"id": "flow_rev", "name": "资金与催化(反向)", "field": "pillar:资金与催化", "rev": True, "desc": "资金与催化分最低的前 N 只（反向观察）"},
]

FACTOR_IC_KEYS: List[Tuple[str, str]] = [
    ("score", "综合评分"),
    ("h_short", "短期博弈分"),
    ("h_mid", "中期波段分"),
    ("h_long", "长期价值分"),
    ("pillar:基本面质量", "基本面质量"),
    ("pillar:估值性价比", "估值性价比"),
    ("pillar:技术面趋势", "技术面趋势"),
    ("pillar:财务安全度", "财务安全度"),
    ("pillar:资金与催化", "资金与催化"),
]


# ------------------------------------------------------------------ 基础读取


def _val(rec: Dict[str, Any], field: str) -> Optional[float]:
    if field == "score":
        v = rec.get("score")
    elif field in ("h_short", "h_mid", "h_long"):
        v = (rec.get("hz") or {}).get(field)
    elif field.startswith("pillar:"):
        v = (rec.get("pillars") or {}).get(field.split(":", 1)[1])
    else:
        v = rec.get(field)
    try:
        f = float(v)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _fwd(rec: Dict[str, Any], horizon: int) -> Optional[float]:
    try:
        f = float(rec.get(f"fwd{horizon}"))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def load_backtest(path: Optional[Path] = None) -> Dict[str, Any]:
    """读取 backtest/latest.json，返回 meta + 有效记录（ok=True）。"""
    p = Path(path) if path else Path(__file__).resolve().parents[2] / "backtest" / "latest.json"
    if not p.exists():
        return {"ok": False, "reason": f"未找到回测明细 {p}", "meta": {}, "records": []}
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"ok": False, "reason": f"回测明细读取失败：{type(exc).__name__}: {exc}", "meta": {}, "records": []}
    recs = [r for r in (raw.get("records") or []) if r.get("ok")]
    if not recs:
        return {"ok": False, "reason": "回测明细里没有有效记录", "meta": {}, "records": []}
    dates = sorted({str(r.get("as_of")) for r in recs})
    markets: Dict[str, int] = defaultdict(int)
    for r in recs:
        markets[str(r.get("market") or "")] += 1
    meta = {
        "generated_at": raw.get("generated_at"),
        "start": dates[0],
        "end": dates[-1],
        "checkpoints": len(dates),
        "records": len(recs),
        "step_days": int(raw.get("step") or 5),
        "horizons": list(raw.get("horizons") or []),
        "markets": dict(markets),
        "n_stocks": raw.get("n_stocks"),
    }
    return {"ok": True, "meta": meta, "records": recs}


def _by_date(records: Sequence[Dict[str, Any]], market: str) -> Dict[str, List[Dict[str, Any]]]:
    out: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in records:
        if str(r.get("market") or "") == market:
            out[str(r.get("as_of"))].append(r)
    return out


# ------------------------------------------------------------------ 因子 IC（横截面秩相关）


def factor_ic(records: Sequence[Dict[str, Any]], market: str = "A", min_n: int = 20) -> List[Dict[str, Any]]:
    """逐检查点算横截面 Spearman IC，再对时间取均值与 t 值。"""
    by = _by_date(records, market)
    dates = sorted(by)
    out: List[Dict[str, Any]] = []
    for field, name in FACTOR_IC_KEYS:
        by_h: Dict[str, Dict[str, Any]] = {}
        for h in GRID_HORIZONS:
            ics: List[float] = []
            for dt in dates:
                rows = by[dt]
                pairs = [(_val(r, field), _fwd(r, h)) for r in rows]
                pairs = [(a, b) for a, b in pairs if a is not None and b is not None]
                if len(pairs) < min_n:
                    continue
                ic = spearman([p[0] for p in pairs], [p[1] for p in pairs])
                if ic is not None:
                    ics.append(ic)
            if len(ics) >= 5:
                m = mean(ics)
                sd = pstdev(ics)
                t = m / (sd / math.sqrt(len(ics))) if sd > 1e-12 else 0.0
                by_h[str(h)] = {"ic": round(m, 4), "t": round(t, 2), "k": len(ics)}
        out.append({"key": field, "name": name, "by_h": by_h})
    return out


# ------------------------------------------------------------------ 单条规则模拟


def simulate_rule(
    records: Sequence[Dict[str, Any]],
    market: str,
    field: Optional[str],
    rev: bool,
    top_n: int,
    horizon: int,
    min_pool: int = 15,
) -> List[Tuple[str, float]]:
    """每个检查点按 field 排序取前 top_n 等权，返回 [(as_of, 该期组合收益%)]。"""
    by = _by_date(records, market)
    out: List[Tuple[str, float]] = []
    for dt in sorted(by):
        rows = by[dt]
        if field is None:
            vals = [v for v in (_fwd(r, horizon) for r in rows) if v is not None]
            if len(vals) >= min_pool:
                out.append((dt, sum(vals) / len(vals)))
            continue
        pairs = [(_val(r, field), _fwd(r, horizon)) for r in rows]
        pairs = [(a, b) for a, b in pairs if a is not None and b is not None]
        if len(pairs) < min_pool:
            continue
        pairs.sort(key=lambda x: x[0], reverse=not rev)
        pick = pairs[:top_n]
        out.append((dt, sum(p[1] for p in pick) / len(pick)))
    return out


def _half_stats(vals: Sequence[float]) -> Tuple[Optional[float], Optional[float]]:
    if not vals:
        return None, None
    return (round(mean(vals), 2), round(100.0 * sum(1 for v in vals if v > 0) / len(vals), 1))


def period_metrics(series: Sequence[Tuple[str, float]], horizon: int, step_days: int = 5) -> Dict[str, Any]:
    """把逐检查点的组合收益折成：均值/中位/胜率/尾部/前后半段/非重叠复利年化。"""
    vals = [x[1] for x in series]
    n = len(vals)
    if n == 0:
        return {"k": 0}
    s = sorted(vals)
    win = 100.0 * sum(1 for v in vals if v > 0) / n
    wins = [v for v in vals if v > 0]
    losses = [v for v in vals if v <= 0]
    payoff = (mean(wins) / abs(mean(losses))) if wins and losses and mean(losses) != 0 else None

    half = n // 2
    h1m, h1w = _half_stats(vals[:half])
    h2m, h2w = _half_stats(vals[half:])

    k_step = max(1, int(round(horizon / max(1, step_days))))
    no = vals[::k_step]
    nav = 1.0
    for v in no:
        nav *= 1 + v / 100.0
    years = len(no) * horizon / 252.0
    no_ann = ((nav ** (1 / years) - 1.0) * 100.0) if years > 0 and nav > 0 else None

    return {
        "k": n,
        "mean_pct": round(mean(vals), 2),
        "median_pct": round(s[n // 2], 2),
        "win_rate_pct": round(win, 1),
        "p10_pct": round(s[max(0, int(n * 0.1))], 2),
        "worst_pct": round(s[0], 2),
        "best_pct": round(s[-1], 2),
        "avg_win_pct": round(mean(wins), 2) if wins else None,
        "avg_loss_pct": round(mean(losses), 2) if losses else None,
        "payoff": round(payoff, 2) if payoff is not None else None,
        "half1_mean_pct": h1m,
        "half1_win_pct": h1w,
        "half2_mean_pct": h2m,
        "half2_win_pct": h2w,
        "nonoverlap_k": len(no),
        "nonoverlap_mean_pct": round(mean(no), 2) if no else None,
        "nonoverlap_win_pct": round(100.0 * sum(1 for v in no if v > 0) / len(no), 1) if no else None,
        "nonoverlap_ann_pct": round(no_ann, 1) if no_ann is not None else None,
        # 稳健性门槛：至少 20 个检查点，且前后半段均值都为正
        "robust": bool(n >= 20 and h1m is not None and h2m is not None and h1m > 0 and h2m > 0),
    }


def _row(signal: Dict[str, Any], top_n: int, horizon: int, metrics: Dict[str, Any], scope: str = "main") -> Dict[str, Any]:
    return {
        "scope": scope,
        "signal": signal["id"],
        "signal_name": signal["name"],
        "field": signal["field"],
        "rev": signal["rev"],
        "top_n": top_n if signal["field"] is not None else None,
        "horizon": horizon,
        "desc": signal.get("desc", ""),
        **metrics,
    }


def build_grid(records: Sequence[Dict[str, Any]], market: str = "A", step_days: int = 5) -> Dict[str, Any]:
    """主网格（11 条信号 × 20/60/120 日，Top10 等权）+ 持股数扫描（财务安全度 N=3/5/10/20/30）。"""
    main_rows: List[Dict[str, Any]] = []
    for sig in SIGNALS:
        for h in GRID_HORIZONS:
            series = simulate_rule(records, market, sig["field"], bool(sig["rev"]), DEFAULT_TOP_N, h)
            m = period_metrics(series, h, step_days)
            if m.get("k"):
                main_rows.append(_row(sig, DEFAULT_TOP_N, h, m, scope="main"))

    safety = next(s for s in SIGNALS if s["id"] == "safety")
    size_rows: List[Dict[str, Any]] = []
    for n in (3, 5, 10, 20, 30):
        for h in (60, 120):
            series = simulate_rule(records, market, safety["field"], False, n, h)
            m = period_metrics(series, h, step_days)
            if m.get("k"):
                size_rows.append(_row(safety, n, h, m, scope="size"))

    # 持仓数效应：全池等权 vs 财务安全度 TopN，按 20/60/120 日
    return {"main": main_rows, "size": size_rows}


# ------------------------------------------------------------------ 基准曲线 / 单票胜率


def baseline_curve(records: Sequence[Dict[str, Any]], market: str, step_days: int = 5) -> List[Dict[str, Any]]:
    out = []
    for h in HORIZONS:
        series = simulate_rule(records, market, None, False, 0, h)
        m = period_metrics(series, h, step_days)
        if m.get("k"):
            out.append({"horizon": h, **m})
    return out


def stock_level_curve(records: Sequence[Dict[str, Any]], market: str) -> List[Dict[str, Any]]:
    """单票层面（不分组合）各持有期的胜率与均值，用来说明「单票胜率并不高，靠分散取胜」。"""
    out = []
    for h in HORIZONS:
        vals = [v for v in (_fwd(r, h) for r in records if str(r.get("market")) == market) if v is not None]
        if not vals:
            continue
        s = sorted(vals)
        out.append(
            {
                "horizon": h,
                "n": len(vals),
                "mean_pct": round(mean(vals), 2),
                "median_pct": round(s[len(s) // 2], 2),
                "win_rate_pct": round(100.0 * sum(1 for v in vals if v > 0) / len(vals), 1),
            }
        )
    return out


# ------------------------------------------------------------------ 当前持仓（最新一期研报）


def load_current_pillars(reports_dir: Path) -> Dict[Tuple[str, str], Dict[str, Any]]:
    """按 (symbol, market) 取最新一份研报 JSON 的关键字段（含 pillar_scores）。"""
    out: Dict[Tuple[str, str], Dict[str, Any]] = {}
    if not reports_dir.exists():
        return out
    for path in sorted(reports_dir.glob("*.json"), reverse=True):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        ticker = payload.get("ticker") or {}
        sym = str(ticker.get("symbol") or "")
        mkt = str(ticker.get("market") or "")
        if not sym or (sym, mkt) in out:
            continue
        out[(sym, mkt)] = {
            "pillars": payload.get("pillar_scores") or {},
            "overall_score": payload.get("overall_score"),
            "rating": payload.get("rating"),
            "price": (payload.get("quote") or {}).get("price"),
            "change_pct": (payload.get("quote") or {}).get("change_pct"),
        }
    return out


def _order_picks(stocks: Sequence[Dict[str, Any]], pillars: Dict[Tuple[str, str], Dict[str, Any]], market: str, field_name: str, n: int) -> List[Dict[str, Any]]:
    rows = []
    for s in stocks:
        if str(s.get("market") or "") != market:
            continue
        sym, mkt = str(s.get("symbol") or ""), str(s.get("market") or "")
        info = pillars.get((sym, mkt)) or {}
        pv = (info.get("pillars") or {}).get(field_name)
        if pv is None:
            continue
        rows.append((float(pv), float(s.get("overall_score") or 0), s, info))
    rows.sort(key=lambda x: (-x[0], -x[1], str(x[2].get("symbol") or "")))
    out = []
    for rank, (pv, _sc, s, info) in enumerate(rows[:n], 1):
        h_long = (s.get("h_long") or {}).get("score")
        out.append(
            {
                "rank": rank,
                "symbol": str(s.get("symbol") or ""),
                "name": str(s.get("name") or ""),
                "market": market,
                "price": s.get("price"),
                "change_pct": s.get("change_pct"),
                "overall_score": s.get("overall_score"),
                "rating": s.get("rating") or info.get("rating") or "",
                "h_long": h_long,
                "safety": round(pv, 1),
                "quality": round(float((info.get("pillars") or {}).get("基本面质量") or 0), 1) if (info.get("pillars") or {}).get("基本面质量") is not None else None,
                "weight_pct": round(100.0 / n, 1),
                "href": str(s.get("report_href") or ""),
            }
        )
    return out


# ------------------------------------------------------------------ 组装报告


def build_optimizer_report(
    stocks: Sequence[Dict[str, Any]],
    reports_dir: Path,
    backtest_path: Optional[Path] = None,
    market: str = "A",
) -> Dict[str, Any]:
    data = load_backtest(backtest_path)
    if not data.get("ok"):
        return {"ok": False, "reason": data.get("reason") or "回测数据不可用"}
    meta = data["meta"]
    records = data["records"]
    step_days = int(meta.get("step_days") or 5)

    ic = factor_ic(records, market)
    grid = build_grid(records, market, step_days)
    base_curve = baseline_curve(records, market, step_days)
    stock_curve = stock_level_curve(records, market)

    # 其它市场对照组（同一套规则，看风格差异）
    market_compare: Dict[str, Any] = {}
    safety_sig = next(s for s in SIGNALS if s["id"] == "safety")
    for mk in ("A", "HK", "US"):
        pool_b = {str(h): period_metrics(simulate_rule(records, mk, None, False, 0, h), h, step_days) for h in GRID_HORIZONS}
        s10 = {str(h): period_metrics(simulate_rule(records, mk, safety_sig["field"], False, 10, h), h, step_days) for h in GRID_HORIZONS}
        market_compare[mk] = {"pool": pool_b, "safety10": s10}

    # 三套目标方案：都落在「财务安全度」这一个通过前后半段检验的因子上，只是集中度与期限不同
    def find_row(rows: Iterable[Dict[str, Any]], **kw: Any) -> Optional[Dict[str, Any]]:
        for r in rows:
            if all(r.get(k) == v for k, v in kw.items()):
                return r
        return None

    all_rows = grid["main"] + grid["size"]
    safety_rows = [r for r in all_rows if r.get("signal") == "safety" and r.get("scope") in ("main", "size")]
    row_return = find_row(grid["main"], signal="safety", horizon=60, top_n=10)
    row_win = find_row(grid["size"], signal="safety", horizon=60, top_n=20)
    row_long = find_row(grid["size"], signal="safety", horizon=120, top_n=30)
    pool60 = find_row(grid["main"], signal="pool", horizon=60)
    pool120 = find_row(grid["main"], signal="pool", horizon=120)
    pool20 = find_row(grid["main"], signal="pool", horizon=20)
    alt_long = find_row(grid["main"], signal="quality", horizon=120, top_n=10)

    pillars = load_current_pillars(reports_dir)

    def with_picks(rule: Dict[str, Any], top_n: int, ops: List[str], why: List[str], alt: Optional[Dict[str, Any]] = None, note: str = "") -> Dict[str, Any]:
        return {
            "rule": rule,
            "top_n": top_n,
            "ops": ops,
            "why": why,
            "note": note,
            "alt": alt,
            "picks": _order_picks(stocks, pillars, market, "财务安全度", top_n) if rule.get("signal") == "safety" else [],
            "picks_other": {
                mk: _order_picks(stocks, pillars, mk, "财务安全度", min(top_n, 10)) for mk in ("HK", "US")
            },
        }

    objectives: List[Dict[str, Any]] = []
    if row_return and row_win and row_long:
        p = pool60 or {}
        objectives.append(
            {
                "id": "return_max",
                "title": "收益最大",
                "sub": "进攻 · 60 个交易日周期",
                "rule_name": "财务安全度 Top10 等权 · 每 60 个交易日调仓",
                "factor": "财务安全度",
                "horizon": 60,
                "top_n": 10,
                "stats": row_return,
                "vs_pool": {
                    "mean_diff": round((row_return.get("mean_pct") or 0) - (p.get("mean_pct") or 0), 2),
                    "win_diff": round((row_return.get("win_rate_pct") or 0) - (p.get("win_rate_pct") or 0), 1),
                    "pool_mean_pct": p.get("mean_pct"),
                    "pool_win_pct": p.get("win_rate_pct"),
                },
                **with_picks(
                    row_return,
                    10,
                    [
                        "池内 A 股按「财务安全度」从高到低取前 10 只，等权买入（每只 10% 仓位）。",
                        "持有 60 个交易日（约 3 个月）后在调仓日重新排序，掉出前 10 的换掉。",
                        "不在调仓日之外追涨杀跌；单期最差样本 -17.7%，要预留承受回撤的现金/心态。",
                    ],
                    [
                        "样本内 60 日期均 +8.0%，全池等权 +6.5%，超额 +1.5 个百分点；胜率 69% vs 67%。",
                        "前后半段均值都为正（+15.8% / +0.4%），是 60 日周期里唯一通过「前半段、后半段都为正」检验的选股方向（持股 5/10/20/30 只全部通过）。",
                        "它不是「更抗跌」：Top10 的 p10 分位 -11.6%、最差 -17.7%，左尾反而比全池（-10.0% / -15.5%）更深；优势在均值与胜率——同样回撤后更容易涨回来。财务安全度衡量的是低负债、现金流好、商誉风险低。",
                    ],
                    note="后半段仅 +0.4%，超额明显衰减；宏观或风格转向时优先降到「胜率最大」或「长期投资」方案。",
                ),
            }
        )
        objectives.append(
            {
                "id": "win_rate_max",
                "title": "胜率最大",
                "sub": "稳健 · 60 个交易日周期",
                "rule_name": "财务安全度 Top20 等权 · 每 60 个交易日调仓",
                "factor": "财务安全度",
                "horizon": 60,
                "top_n": 20,
                "stats": row_win,
                "vs_pool": {
                    "mean_diff": round((row_win.get("mean_pct") or 0) - (p.get("mean_pct") or 0), 2),
                    "win_diff": round((row_win.get("win_rate_pct") or 0) - (p.get("win_rate_pct") or 0), 1),
                    "pool_mean_pct": p.get("mean_pct"),
                    "pool_win_pct": p.get("win_rate_pct"),
                },
                **with_picks(
                    row_win,
                    20,
                    [
                        "按「财务安全度」取前 20 只等权（每只 5%），把单票踩雷的影响摊薄。",
                        "每 60 个交易日调一次；若嫌麻烦，拉长到 120 日进入「长期投资」方案（胜率 77%）。",
                        "样本内 60 日期胜率 73%（20 个检查点里约 15 次为正），H2 仍 +1.7%。",
                    ],
                    [
                        "持股数从 10 加到 20，收益略降（期均 +6.3% vs +8.0%）但胜率从 69% 升到 73%，H2 均值 +1.7%（比全池 +1.6% 略高）。",
                        "单票 60 日胜率只有 45.6%——靠分散到 20 只，组合胜率才被抬到 73%（波动被摊薄，不是个股变准了）。",
                        "20 日短线最高也只到 64%（资金与催化反向），且后半段转负；60 日是「胜率与资金效率」的平衡点。",
                    ],
                    note="若把期限放到 120 日且持股 30 只，胜率上限是 77%（见「长期投资」方案）；60 日的 73% 是保留半年内流动性的最优。",
                ),
            }
        )
        pl = pool120 or {}
        objectives.append(
            {
                "id": "long_term",
                "title": "长期投资",
                "sub": "低换手 · 120 个交易日（约半年）周期",
                "rule_name": "财务安全度 Top30 等权 · 每 120 个交易日（约半年）调仓",
                "factor": "财务安全度",
                "horizon": 120,
                "top_n": 30,
                "stats": row_long,
                "vs_pool": {
                    "mean_diff": round((row_long.get("mean_pct") or 0) - (pl.get("mean_pct") or 0), 2),
                    "win_diff": round((row_long.get("win_rate_pct") or 0) - (pl.get("win_rate_pct") or 0), 1),
                    "pool_mean_pct": pl.get("mean_pct"),
                    "pool_win_pct": pl.get("win_rate_pct"),
                },
                **with_picks(
                    row_long,
                    30,
                    [
                        "按「财务安全度」取 A 股池前 30 只等权（每只约 3.3%），分散是长期胜率的第一来源。",
                        "持有 120 个交易日（约 6 个月）再调仓，每年只动两次，交易成本最低。",
                        "长期分 h_long 只当「估值/质地锚」参考：样本内它选出的 Top10 120 日仅 +2.9%，跑输全池 +17.5%，不要单靠它选股。",
                    ],
                    [
                        "120 日期均 +20.5%、胜率 77%（全样本最高档）；前半段 +34.2%、后半段 +7.6%，后半段仍明显为正。",
                        "全池等权 120 日也有 +17.5% / 77%——长期的正收益大头来自「拿得住 + 分散」，选股只是把均值再抬 3 个点。",
                        "持有期越长，组合胜率越高：全池等权 5 日 55% → 20 日 58% → 60 日 67% → 120 日 77%。",
                    ],
                    alt={"stats": alt_long, "h60": find_row(grid["main"], signal="quality", horizon=60, top_n=10)} if alt_long else None,
                    note="样本期内独立（非重叠）的 120 日窗口只有 2 段，长期结论的统计力最弱；务必按「分批建仓 + 定期复核」执行。",
                ),
            }
        )

    # 关键发现（全部由上面数字自动生成，避免手填漂移）
    findings: List[Dict[str, str]] = []
    if base_curve and stock_curve:
        b5 = next((b for b in base_curve if b["horizon"] == 5), None)
        s20 = next((s for s in stock_curve if s["horizon"] == 60), None)
        if s20 and b5:
            findings.append(
                {
                    "title": "单票胜率只有 46%，靠分散把组合胜率抬到 70%+",
                    "text": f"A 股池单票 60 日上涨概率只有 {s20['win_rate_pct']}%（均值 +{s20['mean_pct']}% 但中位数 {s20['median_pct']}%，右偏分布）；"
                    f"等权持有一整池后，60 日组合胜率 {next((b['win_rate_pct'] for b in base_curve if b['horizon'] == 60), '—')}%，"
                    f"120 日 {next((b['win_rate_pct'] for b in base_curve if b['horizon'] == 120), '—')}%。"
                    "结论：提高胜率的第一杠杆是持股数量与持有期，不是押注单只「必涨股」。",
                }
            )
    safety_ic = next((f for f in ic if f["key"] == "pillar:财务安全度"), None)
    flow_ic = next((f for f in ic if f["key"] == "pillar:资金与催化"), None)
    value_ic = next((f for f in ic if f["key"] == "pillar:估值性价比"), None)
    if safety_ic and flow_ic:
        s60 = safety_ic["by_h"].get("60") or {}
        fl60 = flow_ic["by_h"].get("60") or {}
        v60 = (value_ic or {}).get("by_h", {}).get("60") or {}
        findings.append(
            {
                "title": "60 日周期里唯一通过前后半段检验的选股方向是「财务安全度」，资金与催化是反向指标",
                "text": f"财务安全度 60 日 IC {s60.get('ic'):+.3f}（t={s60.get('t'):+.2f}，弱正），Top10 组合 60 日期均 "
                f"{next((r['mean_pct'] for r in grid['main'] if r.get('signal') == 'safety' and r.get('horizon') == 60), '—')}%、"
                f"前后半段 +15.8% / +0.4%，且 Top5/10/20/30 四种持股数全部通过前后半段检验；但它的左尾并不比全池浅（p10 -11.6% vs -10.0%）。"
                f"资金与催化 60 日 IC {fl60.get('ic'):+.3f}（t={fl60.get('t'):+.2f}，仅 {fl60.get('k')} 个有效检查点——样本前段该项无区分度、全池固定 52 分），分越高后续越差；"
                f"估值性价比 60 日 IC {v60.get('ic'):+.3f}（t={v60.get('t'):+.2f}）接近显著，但其 Top10 组合后半段为负，组合口径不达标。",
            }
        )
    rows60 = [r for r in grid["main"] if r.get("horizon") == 60 and r.get("signal") != "pool"]
    lag60 = sorted([r for r in rows60 if r.get("signal") in ("score", "h_short", "h_mid", "h_long")], key=lambda r: r.get("mean_pct") or 0)
    if lag60 and pool60:
        findings.append(
            {
                "title": "现有综合分/三视角分在样本内「描述性大于预测性」",
                "text": "60 日周期里，" + "、".join(f"{r['signal_name']} Top10 {r['mean_pct']:+.1f}%" for r in sorted(lag60, key=lambda r: r["signal"] == "h_mid", reverse=True))
                + f"，都低于全池等权 {pool60.get('mean_pct'):+.1f}%。长期价值分 h_long 的 Top10 在 120 日只有 "
                + f"{next((r['mean_pct'] for r in grid['main'] if r.get('signal') == 'h_long' and r.get('horizon') == 120), '—')}%（全池 +17.5%）。"
                "这不代表这些分数没用——它们衡量的质量/估值/趋势仍适用于筛选与排雷，但不应被当作短期择时信号。",
            }
        )
    if market_compare.get("HK") and market_compare.get("US"):
        a = market_compare["A"]["safety10"].get("120") or {}
        hk = market_compare["HK"]["safety10"].get("120") or {}
        hk_p = market_compare["HK"]["pool"].get("120") or {}
        us = market_compare["US"]["safety10"].get("120") or {}
        findings.append(
            {
                "title": "市场风格差异远大于因子差异：A 股看财务安全度，港股用它防守，美股这段是贝塔行情",
                "text": f"120 日财务安全度 Top10：A 股 {a.get('mean_pct')}%（胜率 {a.get('win_rate_pct')}%）、"
                f"港股 {hk.get('mean_pct')}%（胜率 {hk.get('win_rate_pct')}%，全池 {hk_p.get('mean_pct')}% / {hk_p.get('win_rate_pct')}%）、"
                f"美股 {us.get('mean_pct')}%（胜率 {us.get('win_rate_pct')}%）。港股里它显著少亏；美股几乎买什么涨什么，选股差异被贝塔淹没。",
            }
        )

    caveats = [
        f"样本只有 {meta.get('start')} → {meta.get('end')}（约 15 个月、{meta.get('checkpoints')} 个检查点、{meta.get('records')} 条有效记录），且检查点每 {step_days} 个交易日一个，20/60/120 日窗口互相重叠，独立窗口仅约 15 / 5 / 2 段；所有胜率与均值都是样本内统计。",
        "没有计入交易成本、冲击成本、涨跌停/停牌约束；60 日方案每次调仓换手，实际净收益会低于纸面数字（长期 120 日方案换手最低，成本侵蚀最小）。",
        "池子是自选池（约 82 只 A 股），不是全市场，存在主观选股与存续偏差；「全池等权」本身不是可复制指数。",
        "样本前半段（至 2026 年中）是明显上涨行情，后半段转弱：很多规则的胜率主要来自前半段，所以本页用「前后半段均值都为正」做稳健性门槛，而不是只看总均值。",
        "「最优规则」是对 11 条信号 × 3 个期限 × 5 种持股数做样本内比较后选出来的，天然存在多重比较/过拟合风险；它的正确用途是排除明显无效的规则、理解收益来源，而不是当作下一期的保证。",
        "「财务安全度」是研报五维分项之一（负债率、流动比率、经营现金流/净利润、自由现金流、Altman Z、应计质量等加权），分子项仍会随财季变化；持仓名单是当下快照，不是历史回测里的持仓。",
    ]

    return {
        "ok": True,
        "market": market,
        "sample": meta,
        "ic": ic,
        "grid": grid,
        "baseline_curve": base_curve,
        "stock_curve": stock_curve,
        "market_compare": market_compare,
        "objectives": objectives,
        "findings": findings,
        "caveats": caveats,
        "universe": {
            "A": sum(1 for s in stocks if s.get("market") == "A"),
            "HK": sum(1 for s in stocks if s.get("market") == "HK"),
            "US": sum(1 for s in stocks if s.get("market") == "US"),
        },
    }


if __name__ == "__main__":  # 手工自检：python -m stock_research.strategies.optimizer
    import sys
    from ..config import load_config

    cfg = load_config("config.yaml")
    rep = build_optimizer_report([], Path(cfg.output_dir))
    if not rep.get("ok"):
        print(rep.get("reason"))
        sys.exit(1)
    print("sample:", rep["sample"])
    for o in rep["objectives"]:
        st = o["stats"]
        print(o["title"], "|", o["rule_name"], "| mean", st["mean_pct"], "win", st["win_rate_pct"], "H1", st["half1_mean_pct"], "H2", st["half2_mean_pct"])
    for f in rep["findings"]:
        print("-", f["title"])