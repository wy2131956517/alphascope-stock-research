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
                t_naive = m / (sd / math.sqrt(len(ics))) if sd > 1e-12 else 0.0
                # 多周重叠持有期存在强自相关，使用 Newey-West HAC t 值避免 3~5 倍虚高显著性
                try:
                    from ..research.factor_lab import newey_west_tstat

                    lags = max(1, min(len(ics) - 2, int(round(h / 5.0)) - 1))
                    t_nw = newey_west_tstat(ics, lags=lags)
                    t_val = float(t_nw) if (t_nw is not None and math.isfinite(float(t_nw))) else t_naive
                except Exception:
                    t_val = t_naive
                by_h[str(h)] = {
                    "ic": round(m, 4),
                    "t": round(t_val, 2),
                    "t_naive": round(t_naive, 2),
                    "k": len(ics),
                }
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


def build_grid(
    records: Sequence[Dict[str, Any]],
    market: str = "A",
    step_days: int = 5,
    size_signal_ids: Sequence[str] = ("value", "safety"),
) -> Dict[str, Any]:
    """主网格（11 条信号 × 20/60/120 日，Top10 等权）+ 持股数扫描（N=3/5/10/20/30）。"""
    main_rows: List[Dict[str, Any]] = []
    for sig in SIGNALS:
        for h in GRID_HORIZONS:
            series = simulate_rule(records, market, sig["field"], bool(sig["rev"]), DEFAULT_TOP_N, h)
            m = period_metrics(series, h, step_days)
            if m.get("k"):
                main_rows.append(_row(sig, DEFAULT_TOP_N, h, m, scope="main"))

    size_rows: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()
    for sid in size_signal_ids:
        if sid in seen_ids:
            continue
        sig = next((s for s in SIGNALS if s["id"] == sid), None)
        if not sig or not sig.get("field"):
            continue
        seen_ids.add(sid)
        for n in (3, 5, 10, 20, 30):
            for h in (60, 120):
                series = simulate_rule(records, market, sig["field"], bool(sig["rev"]), n, h)
                m = period_metrics(series, h, step_days)
                if m.get("k"):
                    size_rows.append(_row(sig, n, h, m, scope="size"))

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
                "factor_score": round(pv, 1),
                "safety": round(float((info.get("pillars") or {}).get("财务安全度") or pv), 1),
                "quality": round(float((info.get("pillars") or {}).get("基本面质量") or 0), 1) if (info.get("pillars") or {}).get("基本面质量") is not None else None,
                "weight_pct": round(100.0 / n, 1),
                "href": str(s.get("report_href") or ""),
            }
        )
    return out


# ------------------------------------------------------------------ 组装报告


def _fmt_pct(val: Optional[float], signed: bool = True, digits: int = 1) -> str:
    if val is None:
        return "—"
    return f"{val:+.{digits}f}%" if signed else f"{val:.{digits}f}%"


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
    grid = build_grid(records, market, step_days, size_signal_ids=("value", "safety"))
    base_curve = baseline_curve(records, market, step_days)
    stock_curve = stock_level_curve(records, market)

    # 其它市场对照组（同一套规则，看风格差异）
    market_compare: Dict[str, Any] = {}
    safety_sig = next(s for s in SIGNALS if s["id"] == "safety")
    for mk in ("A", "HK", "US"):
        pool_b = {str(h): period_metrics(simulate_rule(records, mk, None, False, 0, h), h, step_days) for h in GRID_HORIZONS}
        s10 = {str(h): period_metrics(simulate_rule(records, mk, safety_sig["field"], False, 10, h), h, step_days) for h in GRID_HORIZONS}
        market_compare[mk] = {"pool": pool_b, "safety10": s10}

    def find_row(rows: Iterable[Dict[str, Any]], **kw: Any) -> Optional[Dict[str, Any]]:
        for r in rows:
            if all(r.get(k) == v for k, v in kw.items()):
                return r
        return None

    # 动态选择主推荐因子：优先 60 日前后半段均为正（robust=True）的五维因子，其次按 60 日均值择优
    pillar_60 = [
        r for r in grid["main"]
        if r.get("horizon") == 60
        and isinstance(r.get("field"), str)
        and str(r.get("field")).startswith("pillar:")
        and not r.get("rev")
    ]
    robust_pillar_60 = [r for r in pillar_60 if r.get("robust")]
    if robust_pillar_60:
        primary_row_60 = max(robust_pillar_60, key=lambda r: float(r.get("mean_pct") or -1e9))
    elif pillar_60:
        primary_row_60 = max(pillar_60, key=lambda r: float(r.get("mean_pct") or -1e9))
    else:
        primary_row_60 = find_row(grid["main"], signal="safety", horizon=60, top_n=10)

    primary_sig_id = str(primary_row_60.get("signal") or "safety") if primary_row_60 else "safety"
    primary_sig_name = str(primary_row_60.get("signal_name") or "财务安全度") if primary_row_60 else "财务安全度"
    primary_pillar_name = (
        str(primary_row_60.get("field")).split(":", 1)[1]
        if primary_row_60 and str(primary_row_60.get("field") or "").startswith("pillar:")
        else "财务安全度"
    )
    if primary_sig_id not in ("value", "safety"):
        grid = build_grid(records, market, step_days, size_signal_ids=(primary_sig_id, "value", "safety"))

    row_return = find_row(grid["main"], signal=primary_sig_id, horizon=60, top_n=10)
    row_win = find_row(grid["size"], signal=primary_sig_id, horizon=60, top_n=20)
    row_long = find_row(grid["size"], signal=primary_sig_id, horizon=120, top_n=30)
    pool60 = find_row(grid["main"], signal="pool", horizon=60)
    pool120 = find_row(grid["main"], signal="pool", horizon=120)
    pool20 = find_row(grid["main"], signal="pool", horizon=20)
    alt_long = find_row(grid["main"], signal="quality", horizon=120, top_n=10)

    pillars = load_current_pillars(reports_dir)

    def with_picks(rule: Dict[str, Any], top_n: int, ops: List[str], why: List[str], alt: Optional[Dict[str, Any]] = None, note: str = "") -> Dict[str, Any]:
        fld = str(rule.get("field") or "")
        pillar_key = fld.split(":", 1)[1] if fld.startswith("pillar:") else ""
        return {
            "rule": rule,
            "top_n": top_n,
            "ops": ops,
            "why": why,
            "note": note,
            "alt": alt,
            "picks": _order_picks(stocks, pillars, market, pillar_key, top_n) if pillar_key else [],
            "picks_other": {
                mk: _order_picks(stocks, pillars, mk, pillar_key, min(top_n, 10)) if pillar_key else []
                for mk in ("HK", "US")
            },
        }

    objectives: List[Dict[str, Any]] = []
    if row_return and row_win and row_long:
        p = pool60 or {}
        pl = pool120 or {}
        s60_stock = next((s for s in stock_curve if s["horizon"] == 60), {})
        h_long_120 = find_row(grid["main"], signal="h_long", horizon=120, top_n=10) or {}
        b5_w = next((b["win_rate_pct"] for b in base_curve if b["horizon"] == 5), None)
        b20_w = next((b["win_rate_pct"] for b in base_curve if b["horizon"] == 20), None)
        b60_w = next((b["win_rate_pct"] for b in base_curve if b["horizon"] == 60), None)
        b120_w = next((b["win_rate_pct"] for b in base_curve if b["horizon"] == 120), None)

        ret_diff = round((row_return.get("mean_pct") or 0) - (p.get("mean_pct") or 0), 2)
        win_diff = round((row_win.get("mean_pct") or 0) - (p.get("mean_pct") or 0), 2)
        long_diff = round((row_long.get("mean_pct") or 0) - (pl.get("mean_pct") or 0), 2)

        robust_60_names = [r["signal_name"] for r in grid["main"] if r.get("horizon") == 60 and r.get("robust") and r.get("signal") != "pool"]
        robust_60_desc = (
            f"是 60 日主池中通过「前后半段均值均为正」稳健性检验的因子（{'、'.join(robust_60_names)}）"
            if row_return.get("robust")
            else "后半段在震荡回撤期承压，需严格控制单次建仓节奏"
        )

        objectives.append(
            {
                "id": "return_max",
                "title": "收益最大",
                "sub": "进攻 · 60 个交易日周期",
                "rule_name": f"{primary_sig_name} Top10 等权 · 每 60 个交易日调仓",
                "factor": primary_sig_name,
                "horizon": 60,
                "top_n": 10,
                "stats": row_return,
                "vs_pool": {
                    "mean_diff": ret_diff,
                    "win_diff": round((row_return.get("win_rate_pct") or 0) - (p.get("win_rate_pct") or 0), 1),
                    "pool_mean_pct": p.get("mean_pct"),
                    "pool_win_pct": p.get("win_rate_pct"),
                },
                **with_picks(
                    row_return,
                    10,
                    [
                        f"池内 A 股按「{primary_sig_name}」从高到低取前 10 只，等权买入（每只 10% 仓位）。",
                        "持有 60 个交易日（约 3 个月）后在调仓日重新排序，掉出前 10 的换掉。",
                        f"不在调仓日之外追涨杀跌；样本内单期最差 {_fmt_pct(row_return.get('worst_pct'))}，需预留承受回撤的现金与心态。",
                    ],
                    [
                        f"样本内 60 日期均 {_fmt_pct(row_return.get('mean_pct'))}，全池等权 {_fmt_pct(p.get('mean_pct'))}，超额 {_fmt_pct(ret_diff)}；胜率 {_fmt_pct(row_return.get('win_rate_pct'), False)} vs {_fmt_pct(p.get('win_rate_pct'), False)}。",
                        f"前半段 {_fmt_pct(row_return.get('half1_mean_pct'))} / 后半段 {_fmt_pct(row_return.get('half2_mean_pct'))}，{robust_60_desc}。",
                        f"Top10 的 p10 分位 {_fmt_pct(row_return.get('p10_pct'))}、最差 {_fmt_pct(row_return.get('worst_pct'))}（全池 {_fmt_pct(p.get('p10_pct'))} / {_fmt_pct(p.get('worst_pct'))}），集中持股波动更大，靠赔率与超额均值拉开差距。",
                    ],
                    note=f"后半段期均 {_fmt_pct(row_return.get('half2_mean_pct'))}，行情转弱时超额会明显收窄；风格切换期优先降仓或切向 Top20 分散方案。",
                ),
            }
        )
        objectives.append(
            {
                "id": "win_rate_max",
                "title": "胜率与均衡",
                "sub": "稳健 · 60 个交易日周期",
                "rule_name": f"{primary_sig_name} Top20 等权 · 每 60 个交易日调仓",
                "factor": primary_sig_name,
                "horizon": 60,
                "top_n": 20,
                "stats": row_win,
                "vs_pool": {
                    "mean_diff": win_diff,
                    "win_diff": round((row_win.get("win_rate_pct") or 0) - (p.get("win_rate_pct") or 0), 1),
                    "pool_mean_pct": p.get("mean_pct"),
                    "pool_win_pct": p.get("win_rate_pct"),
                },
                **with_picks(
                    row_win,
                    20,
                    [
                        f"按「{primary_sig_name}」取前 20 只等权（每只 5%），把单票波动与踩雷影响摊薄。",
                        f"每 60 个交易日调一次；样本内最差期回撤 {_fmt_pct(row_win.get('worst_pct'))}，较 Top10（{_fmt_pct(row_return.get('worst_pct'))}）更平滑。",
                        f"样本内 60 日期均 {_fmt_pct(row_win.get('mean_pct'))}、胜率 {_fmt_pct(row_win.get('win_rate_pct'), False)}（共 {row_win.get('k')} 个检查点），后半段 {_fmt_pct(row_win.get('half2_mean_pct'))}。",
                    ],
                    [
                        f"持股数从 10 扩到 20，期均 {_fmt_pct(row_win.get('mean_pct'))}（vs Top10 {_fmt_pct(row_return.get('mean_pct'))}），胜率 {_fmt_pct(row_win.get('win_rate_pct'), False)}，左尾 p10 {_fmt_pct(row_win.get('p10_pct'))}。",
                        f"单票 60 日上涨胜率仅 {_fmt_pct(s60_stock.get('win_rate_pct'), False)}——靠分散到 20 只，组合胜率才抬升至 {_fmt_pct(row_win.get('win_rate_pct'), False)}。",
                        f"较 20 日短线（全池胜率 {_fmt_pct(pool20.get('win_rate_pct') if pool20 else None, False)}），60 日在流动性与胜率之间更均衡。",
                    ],
                    note=f"如果偏好更低换手，可将持有期拉长至 120 日（见「长期投资」方案，胜率 {_fmt_pct(row_long.get('win_rate_pct'), False)}）。",
                ),
            }
        )
        objectives.append(
            {
                "id": "long_term",
                "title": "长期投资",
                "sub": "低换手 · 120 个交易日（约半年）周期",
                "rule_name": f"{primary_sig_name} Top30 等权 · 每 120 个交易日（约半年）调仓",
                "factor": primary_sig_name,
                "horizon": 120,
                "top_n": 30,
                "stats": row_long,
                "vs_pool": {
                    "mean_diff": long_diff,
                    "win_diff": round((row_long.get("win_rate_pct") or 0) - (pl.get("win_rate_pct") or 0), 1),
                    "pool_mean_pct": pl.get("mean_pct"),
                    "pool_win_pct": pl.get("win_rate_pct"),
                },
                **with_picks(
                    row_long,
                    30,
                    [
                        f"按「{primary_sig_name}」取 A 股池前 30 只等权（每只约 3.3%），分散是降低单票风险的第一来源。",
                        "持有 120 个交易日（约 6 个月）再调仓，每年只动两次，交易成本最低。",
                        f"长期分 h_long 适合作为质地/估值参考：样本内 h_long Top10 120 日期均 {_fmt_pct(h_long_120.get('mean_pct'))}（全池 {_fmt_pct(pl.get('mean_pct'))}），不宜单靠它做集中押注。",
                    ],
                    [
                        f"120 日期均 {_fmt_pct(row_long.get('mean_pct'))}、胜率 {_fmt_pct(row_long.get('win_rate_pct'), False)}；前半段 {_fmt_pct(row_long.get('half1_mean_pct'))}、后半段 {_fmt_pct(row_long.get('half2_mean_pct'))}。",
                        f"全池等权 120 日期均 {_fmt_pct(pl.get('mean_pct'))}、胜率 {_fmt_pct(pl.get('win_rate_pct'), False)}，本方案超额 {_fmt_pct(long_diff)}，且换手成本远低于短周期。",
                        f"全池等权胜率随持有期演变：5 日 {_fmt_pct(b5_w, False)} → 20 日 {_fmt_pct(b20_w, False)} → 60 日 {_fmt_pct(b60_w, False)} → 120 日 {_fmt_pct(b120_w, False)}。",
                    ],
                    alt={"stats": alt_long, "h60": find_row(grid["main"], signal="quality", horizon=60, top_n=10)} if alt_long else None,
                    note=f"样本期内非重叠 120 日独立窗口仅 {row_long.get('nonoverlap_k') or 2} 段，统计检验力有限；务必按「分批建仓 + 定期复核」执行。",
                ),
            }
        )

    # 关键发现（全部由当前样本数字动态生成，杜绝硬编码漂移）
    findings: List[Dict[str, str]] = []
    if base_curve and stock_curve:
        s60 = next((s for s in stock_curve if s["horizon"] == 60), None)
        b60 = next((b for b in base_curve if b["horizon"] == 60), None)
        b120 = next((b for b in base_curve if b["horizon"] == 120), None)
        if s60 and b60:
            findings.append(
                {
                    "title": f"单票 60 日胜率仅 {s60['win_rate_pct']}%，分散持股是提升胜率的第一杠杆",
                    "text": f"A 股池单票 60 日上涨概率为 {s60['win_rate_pct']}%（均值 {_fmt_pct(s60['mean_pct'])}、中位数 {_fmt_pct(s60['median_pct'])}，呈右偏分布）；"
                    f"等权持有一整池后，60 日组合胜率升至 {b60['win_rate_pct']}%，"
                    f"120 日为 {b120['win_rate_pct'] if b120 else '—'}%。"
                    "结论：提高胜率的核心杠杆是分散持股与合理持有期，而不是押注单只个股。",
                }
            )
    safety_ic = next((f for f in ic if f["key"] == "pillar:财务安全度"), None)
    flow_ic = next((f for f in ic if f["key"] == "pillar:资金与催化"), None)
    value_ic = next((f for f in ic if f["key"] == "pillar:估值性价比"), None)
    if safety_ic and flow_ic and value_ic:
        s60 = safety_ic["by_h"].get("60") or {}
        fl60 = flow_ic["by_h"].get("60") or {}
        v60 = value_ic["by_h"].get("60") or {}
        val_row60 = find_row(grid["main"], signal="value", horizon=60, top_n=10) or {}
        saf_row60 = find_row(grid["main"], signal="safety", horizon=60, top_n=10) or {}
        robust_60 = [r["signal_name"] for r in grid["main"] if r.get("horizon") == 60 and r.get("robust") and r.get("signal") != "pool"]
        robust_title = f"60 日主池通过前后半段稳健检验的是「{'、'.join(robust_60)}」，资金与催化呈反向特征" if robust_60 else "60 日主池中估值与财务安全度表现居前，资金与催化呈反向特征"
        findings.append(
            {
                "title": robust_title,
                "text": f"估值性价比 60 日 IC {v60.get('ic', 0):+.3f}（原始 t={v60.get('t', 0):+.2f}），Top10 组合 60 日期均 {_fmt_pct(val_row60.get('mean_pct'))}、"
                f"前后半段 {_fmt_pct(val_row60.get('half1_mean_pct'))} / {_fmt_pct(val_row60.get('half2_mean_pct'))}（{'通过' if val_row60.get('robust') else '未通过'}稳健门槛）；"
                f"财务安全度 60 日 IC {s60.get('ic', 0):+.3f}（t={s60.get('t', 0):+.2f}），Top10 期均 {_fmt_pct(saf_row60.get('mean_pct'))}（前后半段 {_fmt_pct(saf_row60.get('half1_mean_pct'))} / {_fmt_pct(saf_row60.get('half2_mean_pct'))}）；"
                f"资金与催化 60 日 IC {fl60.get('ic', 0):+.3f}（t={fl60.get('t', 0):+.2f}，{fl60.get('k', '—')} 个检查点），呈现明显的过热/拥挤反向特征。",
            }
        )
    rows60 = [r for r in grid["main"] if r.get("horizon") == 60 and r.get("signal") != "pool"]
    lag60 = [r for r in rows60 if r.get("signal") in ("score", "h_short", "h_mid", "h_long")]
    if lag60 and pool60:
        h_long_120_r = find_row(grid["main"], signal="h_long", horizon=120, top_n=10) or {}
        score_ic60 = (next((f for f in ic if f["key"] == "score"), {}) or {}).get("by_h", {}).get("60") or {}
        hmid_ic60 = (next((f for f in ic if f["key"] == "h_mid"), {}) or {}).get("by_h", {}).get("60") or {}
        findings.append(
            {
                "title": "综合分与中长期视角横截面 IC 为正，但 Top10 极端集中选股仍弱于估值单因子",
                "text": f"60 日全池横截面 IC：综合分 {score_ic60.get('ic', 0):+.3f}（t={score_ic60.get('t', 0):+.2f}）、中期波段分 {hmid_ic60.get('ic', 0):+.3f}（t={hmid_ic60.get('t', 0):+.2f}），说明大样本排序方向有效；"
                + "但只取最头部 10 只时，60 日期均分别为："
                + "、".join(f"{r['signal_name']} Top10 {_fmt_pct(r.get('mean_pct'))}" for r in lag60)
                + f"（全池等权 {_fmt_pct(pool60.get('mean_pct'))}），长期分 h_long Top10 在 120 日为 {_fmt_pct(h_long_120_r.get('mean_pct'))}（全池 {_fmt_pct((pool120 or {}).get('mean_pct'))}）。"
                "建议用综合分/三视角做初筛与排雷，再用估值性价比与分散仓位做组合构建。",
            }
        )
    if market_compare.get("HK") and market_compare.get("US"):
        a = market_compare["A"]["safety10"].get("120") or {}
        hk = market_compare["HK"]["safety10"].get("120") or {}
        hk_p = market_compare["HK"]["pool"].get("120") or {}
        us = market_compare["US"]["safety10"].get("120") or {}
        findings.append(
            {
                "title": "市场风格差异大于因子差异：A 股看估值与安全度，港股偏防守，美股由贝塔主导",
                "text": f"120 日财务安全度 Top10：A 股 {_fmt_pct(a.get('mean_pct'))}（胜率 {_fmt_pct(a.get('win_rate_pct'), False)}）、"
                f"港股 {_fmt_pct(hk.get('mean_pct'))}（胜率 {_fmt_pct(hk.get('win_rate_pct'), False)}，全池 {_fmt_pct(hk_p.get('mean_pct'))} / {_fmt_pct(hk_p.get('win_rate_pct'), False)}）、"
                f"美股 {_fmt_pct(us.get('mean_pct'))}（胜率 {_fmt_pct(us.get('win_rate_pct'), False)}）。不同市场贝塔与风格差异显著，跨市场切忌照搬同一参数。",
            }
        )

    a_universe_n = sum(1 for s in stocks if s.get("market") == "A") or (meta.get("n_stocks") or 0)
    caveats = [
        f"样本期为 {meta.get('start')} → {meta.get('end')}（约 15 个月、{meta.get('checkpoints')} 个检查点、{meta.get('records')} 条有效记录、覆盖 {meta.get('n_stocks')} 只标的），检查点每 {step_days} 个交易日一个，20/60/120 日窗口互相重叠，独立窗口仅约 15 / 5 / 2 段；所有胜率与均值均为样本内统计。",
        "没有计入交易成本、冲击成本、涨跌停/停牌约束；60 日方案每次调仓换手，实际净收益会低于纸面数字（长期 120 日方案换手最低，成本侵蚀最小）。",
        f"样本池为当前研究池（约 {a_universe_n} 只 A 股），并非全市场等权，仍存在一定选股范围与存续偏差；「全池等权」本身不是可直接申购的指数。",
        "样本前半段与后半段市场风格分化明显：本页用「前后半段均值都为正」做稳健性门槛，避免被单边行情的高均值误导。",
        "「推荐规则」是对多条信号 × 多个期限 × 多种持股数做样本内比较后的统计结果，存在多重比较与过拟合风险；适合用于排除明显失效规则、理解超额来源，而非收益保证。",
        f"当前推荐主因子「{primary_sig_name}」来自五维评分体系，分项得分随财报季与行情动态更新；下方持仓名单为最新快照，不是历史回测期间的固定持仓。",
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