"""六步验证引擎：长历史回测、成本/参数压力、逐策略评分卡与资金放大闸门。

只使用真实历史数据；无法验证的项显式标为「不可验证/阻塞」，不用当前快照回填历史。
"""
from __future__ import annotations

import copy
import json
import math
import pickle
import time
import zlib
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from . import paper_trading as pt

CACHE_VERSION = "v6-long"
VALIDATION_START = "2016-01-01"
LONG_START = "2015-01-01"
BENCH = pt.BENCHMARK_CODE
# 多重检验校正只按真正进入历史回测检验的策略数计算，避免把不可测/有偏策略也算进 Bonferroni 惩罚
N_TRIALS = max(1, sum(1 for s in pt.STRATEGIES if s.get("history", True) and not s.get("bias_note")))
COST_STRESS_MULT = 2.0
CAPITAL_TOTAL = 30_000_000.0
SINGLE_STRATEGY_AUM = 30_000_000.0
DIVERSIFIED_CODES = [
    ("600519", "贵州茅台", "消费"),
    ("600036", "招商银行", "银行"),
    ("601318", "中国平安", "保险"),
    ("600900", "长江电力", "公用事业"),
    ("601088", "中国神华", "能源"),
    ("600028", "中国石化", "能源"),
    ("000333", "美的集团", "家电"),
    ("000651", "格力电器", "家电"),
    ("600276", "恒瑞医药", "医药"),
    ("601398", "工商银行", "银行"),
]


def _native(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _native(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [_native(v) for v in obj]
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        v = float(obj)
        return None if (math.isnan(v) or math.isinf(v)) else round(v, 6)
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, (pd.Timestamp, datetime)):
        return obj.strftime("%Y-%m-%d %H:%M:%S")
    return obj


def _r(v: Any, nd: int = 2) -> Optional[float]:
    try:
        x = float(v)
    except Exception:
        return None
    if math.isnan(x) or math.isinf(x):
        return None
    return round(x, nd)


def _cache_dir(root: Path) -> Path:
    return Path(root) / pt.CACHE_SUBDIR


def _load_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _save_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(_native(obj), ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def load_long_context(root: Path) -> Tuple[pt.MarketContext, Dict[str, Any], Dict[str, Any]]:
    """加载 2015-2026 长历史行情与上下文；若长缓存不存在则报错提示先构建。"""
    root = Path(root)
    cdir = _cache_dir(root)
    lpath = cdir / "kline_long.pkl"
    mpath = cdir / "meta_long.json"
    if not lpath.exists():
        raise FileNotFoundError("缺少长历史缓存 .cache/paper/kline_long.pkl，请先运行长历史抓取脚本")
    data = pickle.loads(lpath.read_bytes())
    meta = _load_json(mpath, {}) or {}
    universe = pt.load_universe(root)
    lhb = pt.load_lhb_signals(root)
    ctx = pt.MarketContext(data, universe, meta, lhb_signals=lhb, start_date=LONG_START)
    manifest = _load_json(root / "docs" / "manifest.json", {}) or {}
    cap_stocks = (manifest.get("capital_plan") or {}).get("stocks") or []
    ctx.capital_codes = [
        str(s.get("symbol") or "").zfill(6)
        for s in cap_stocks
        if str(s.get("symbol") or "").isdigit() and len(str(s.get("symbol") or "")) == 6
    ] or ["600519", "600938", "601818", "601658"]
    return ctx, meta, manifest


def _sim_cache_path(root: Path) -> Path:
    return _cache_dir(root) / "validation_sim_cache.pkl"


def _load_sim_cache(root: Path) -> Dict[str, Any]:
    p = _sim_cache_path(root)
    if not p.exists():
        return {}
    try:
        return pickle.loads(p.read_bytes()) or {}
    except Exception:
        return {}


def _save_sim_cache(root: Path, cache: Dict[str, Any]) -> None:
    p = _sim_cache_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".pkl.tmp")
    tmp.write_bytes(pickle.dumps(cache, protocol=4))
    tmp.replace(p)


def _sim_signature(st: Dict[str, Any]) -> str:
    keys = [
        "id", "kind", "slots_normal", "slots_weak", "rebalance_days",
        "stop_loss", "weight", "bench_ma", "hold_buffer", "industry_cap",
        "tp1_half_exit", "adv_min", "inv_vol_weight",
    ]
    return json.dumps({k: st.get(k) for k in keys}, sort_keys=True, ensure_ascii=False)


def run_sim_cached(
    root: Path,
    ctx: pt.MarketContext,
    st: Dict[str, Any],
    meta: Dict[str, Any],
    cache: Dict[str, Any],
    *,
    cost_mult: float = 1.0,
    include_trades: bool = False,
    label: str = "base",
    extra_cost_bps: float = 0.0,
    delay_days: int = 0,
) -> Dict[str, Any]:
    key = f"{CACHE_VERSION}|{meta.get('updated_at')}|{_sim_signature(st)}|cost={cost_mult:.2f}|trades={int(include_trades)}|{label}"
    if extra_cost_bps:
        key += f"|bps={extra_cost_bps:.2f}"
    if delay_days:
        key += f"|delay={int(delay_days)}"
    if key in cache:
        return cache[key]
    t0 = time.time()
    res = pt.simulate_history(
        ctx,
        st,
        start_date=VALIDATION_START,
        cost_mult=cost_mult,
        include_trades=include_trades,
        extra_cost_bps=extra_cost_bps,
        delay_days=delay_days,
    )
    payload = {
        "metrics": _native(res.get("metrics") or {}),
        "equity_history": res.get("equity_history") or [],
        "all_trades": res.get("all_trades") if include_trades else None,
        "trade_count": int(res.get("trade_count") or 0),
    }
    cache[key] = payload
    _save_sim_cache(root, cache)
    print(
        f"[validation] sim {st['id']} {label} cost={cost_mult} trades={include_trades} "
        f"ann={payload['metrics'].get('ann_ret')} excess? elapsed={time.time() - t0:.1f}s",
        flush=True,
    )
    return payload


def _daily_series(res: Dict[str, Any], initial: float = pt.INITIAL_CAPITAL) -> Tuple[List[str], np.ndarray, np.ndarray]:
    eh = res.get("equity_history") or []
    dates = [str(p["date"]) for p in eh]
    eq = np.array([float(p["equity"]) for p in eh], dtype=float)
    if len(eq) == 0:
        return [], np.array([]), np.array([])
    daily = np.diff(eq) / np.where(eq[:-1] > 0, eq[:-1], np.nan)
    daily = np.nan_to_num(daily, nan=0.0, posinf=0.0, neginf=0.0)
    return dates[1:], eq, daily


def _bench_daily(ctx: pt.MarketContext, dates: List[str]) -> Tuple[np.ndarray, np.ndarray]:
    ser = ctx.close[BENCH].reindex(dates).ffill() if BENCH in ctx.close.columns else None
    if ser is None:
        return np.zeros(len(dates)), np.array([])
    px = pd.to_numeric(ser, errors="coerce").ffill().to_numpy(dtype=float)
    if len(px) < 2:
        return np.zeros(len(dates)), px
    ret = np.diff(px) / np.where(px[:-1] > 0, px[:-1], np.nan)
    ret = np.nan_to_num(ret, nan=0.0, posinf=0.0, neginf=0.0)
    return ret, px


def _ann_from_curve(eq: np.ndarray) -> float:
    if len(eq) < 2 or eq[0] <= 0 or eq[-1] <= 0:
        return 0.0
    n = len(eq) - 1
    return ((eq[-1] / eq[0]) ** (pt.TRADING_DAYS / n) - 1.0) * 100.0


def _curve_stats(eq: np.ndarray) -> Dict[str, Any]:
    if len(eq) < 2:
        return {}
    total = (eq[-1] / eq[0] - 1.0) * 100.0
    daily = np.diff(eq) / np.where(eq[:-1] > 0, eq[:-1], np.nan)
    daily = daily[np.isfinite(daily)]
    vol = float(np.std(daily, ddof=1) * math.sqrt(pt.TRADING_DAYS) * 100.0) if len(daily) > 1 else 0.0
    ann = _ann_from_curve(eq)
    sharpe = (ann / 100.0 - pt.RISK_FREE) / (vol / 100.0) if vol > 1e-9 else None
    peak = np.maximum.accumulate(eq)
    dd = eq / peak - 1.0
    return {
        "total_ret": _r(total),
        "ann_ret": _r(ann),
        "max_dd": _r(float(np.min(dd) * 100.0)),
        "vol": _r(vol),
        "sharpe": _r(sharpe),
        "days": int(len(eq)),
    }


def _yearly_stats(dates: List[str], daily: np.ndarray, bench_daily: np.ndarray) -> List[Dict[str, Any]]:
    if not dates or len(daily) == 0:
        return []
    df = pd.DataFrame({"date": dates, "s": daily, "b": bench_daily[: len(daily)]})
    df["year"] = df["date"].str.slice(0, 4)
    out = []
    for y, g in df.groupby("year", sort=True):
        sr = float(np.prod(1.0 + g["s"].to_numpy()) - 1.0) * 100.0
        br = float(np.prod(1.0 + g["b"].to_numpy()) - 1.0) * 100.0
        out.append({"year": str(y), "strat_ret": _r(sr), "bench_ret": _r(br), "excess": _r(sr - br)})
    return out


def _yearly_extreme(yearly: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not yearly:
        return {"positive_years": 0, "years": 0, "worst_year": None, "worst_excess": None}
    strat = [float(y["strat_ret"]) for y in yearly if y.get("strat_ret") is not None]
    ex = [float(y["excess"]) for y in yearly if y.get("excess") is not None]
    return {
        "positive_years": sum(1 for v in strat if v > 0),
        "years": len(yearly),
        "worst_year": _r(min(strat)) if strat else None,
        "worst_excess": _r(min(ex)) if ex else None,
    }


def _significance(daily: np.ndarray, bench_daily: np.ndarray, sid: str) -> Dict[str, Any]:
    n = min(len(daily), len(bench_daily))
    if n < 60:
        return {"t": None, "p": None, "p_adj": None, "ci_low": None, "ci_high": None, "sig_ok": False}
    ex = daily[:n] - bench_daily[:n]
    mean = float(np.mean(ex))
    std = float(np.std(ex, ddof=1))
    if std <= 1e-12:
        return {"t": None, "p": None, "p_adj": None, "ci_low": None, "ci_high": None, "sig_ok": False}
    t = mean / (std / math.sqrt(n))
    p = math.erfc(abs(t) / math.sqrt(2.0))
    p_adj = min(1.0, p * N_TRIALS)
    rng = np.random.default_rng(zlib.crc32(sid.encode("utf-8")) + 20261216)
    B = 600
    idx = rng.integers(0, n, size=(B, n))
    boots = ex[idx].mean(axis=1) * pt.TRADING_DAYS * 100.0
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return {
        "t": _r(t, 3),
        "p": float(f"{p:.4g}"),
        "p_adj": float(f"{p_adj:.4g}"),
        "ci_low": _r(float(lo)),
        "ci_high": _r(float(hi)),
        "sig_ok": bool(p_adj < 0.10 or lo > 0.0),
    }


def _capacity(
    ctx: pt.MarketContext,
    trades: List[Dict[str, Any]],
    scale: float = SINGLE_STRATEGY_AUM / pt.INITIAL_CAPITAL,
    equity_by_date: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    parts: List[float] = []
    missing = 0
    for t in trades or []:
        try:
            amt = float(t.get("amount") or 0.0)
            code = str(t.get("code") or "")
            date = str(t.get("date") or "")
            i = ctx.date_to_i.get(date)
            if i is None or code not in ctx.volume.columns or amt <= 0:
                missing += 1
                continue
            vol = float(ctx.volume.iloc[i].get(code) or 0.0)
            px = float(ctx.close_raw.iloc[i].get(code) or 0.0)
            if not (vol > 0 and px > 0):
                missing += 1
                continue
            adv = vol * px
            # 按当日账户净值归一化权重再放大至目标单策略 AUM，避免 10 年复利把 3000 万误放大为上亿
            eq_t = float((equity_by_date or {}).get(date) or 0.0)
            if eq_t > 0:
                target_amt = (amt / eq_t) * SINGLE_STRATEGY_AUM
            else:
                target_amt = min(amt, pt.INITIAL_CAPITAL * 0.25) * scale
            parts.append(target_amt / adv)
        except Exception:
            missing += 1
    if not parts:
        return {"samples": 0, "median_pct": None, "p95_pct": None, "max_pct": None, "ok": False, "missing": missing}
    arr = np.array(parts, dtype=float) * 100.0
    med = float(np.percentile(arr, 50))
    p95 = float(np.percentile(arr, 95))
    mx = float(np.max(arr))
    return {
        "samples": len(parts),
        "median_pct": _r(med, 3),
        "p95_pct": _r(p95, 3),
        "max_pct": _r(mx, 3),
        "ok": bool(med <= 5.0 and p95 <= 15.0),
        "missing": missing,
    }


def _variant_configs(st: Dict[str, Any]) -> List[Tuple[str, Dict[str, Any]]]:
    out: List[Tuple[str, Dict[str, Any]]] = []
    v1 = copy.deepcopy(st)
    n1 = max(2, int(st.get("slots_normal") or 5) - 1)
    w1 = max(1, int(st.get("slots_weak") or 3) - 1)
    v1["slots_normal"], v1["slots_weak"] = n1, w1
    out.append((f"持仓数 {st.get('slots_normal')}→{n1}", v1))
    v2 = copy.deepcopy(st)
    r0 = max(1, int(st.get("rebalance_days") or 10))
    r1 = max(1, int(round(r0 * 1.5)))
    if r1 == r0:
        r1 = r0 + 1
    v2["rebalance_days"] = r1
    out.append((f"调仓周期 {r0}→{r1}日", v2))
    return out


def _forward_trading_days(ctx: pt.MarketContext, paper_state: Dict[str, Any]) -> int:
    created = str(paper_state.get("created_date") or "")[:10]
    if not created:
        return 0
    dates = ctx.dates
    if not dates:
        return 0
    # 以模拟盘快照最新日期为准，统计创建日之后已经走过的交易日
    latest = str(paper_state.get("last_update_date") or dates[-1])[:10]
    return sum(1 for d in dates if created < d <= latest)


def _data_audit(ctx: pt.MarketContext, meta: Dict[str, Any]) -> Dict[str, Any]:
    a_codes = list(ctx.codes)
    coverage = []
    for c in a_codes:
        rows = meta.get(c) or []
        if not rows:
            continue
    rows_meta = {}
    # 从长缓存中重读一次只取统计（避免把 data 挂在 ctx 上）
    cdir = _cache_dir(Path(__file__).resolve().parents[2])
    lpath = cdir / "kline_long.pkl"
    counts: Dict[str, int] = {}
    first_dates: Dict[str, str] = {}
    last_dates: Dict[str, str] = {}
    if lpath.exists():
        try:
            raw = pickle.loads(lpath.read_bytes())
            for c in a_codes:
                arr = raw.get(c) or []
                counts[c] = len(arr)
                if arr:
                    first_dates[c] = arr[0]["date"]
                    last_dates[c] = arr[-1]["date"]
        except Exception:
            pass
    n = len(a_codes)
    early = sum(1 for c in a_codes if first_dates.get(c, "9999") <= "2016-01-01")
    full = sum(1 for c in a_codes if counts.get(c, 0) >= 2400)
    return {
        "source": "腾讯证券后复权日线 → 按与现有前复权重叠区间缩放为前复权",
        "cache_updated_at": meta.get("updated_at"),
        "requested_start": LONG_START,
        "backtest_start": VALIDATION_START,
        "end": ctx.dates[-1] if ctx.dates else None,
        "trading_days": len(ctx.dates),
        "a_share_codes": n,
        "codes_covering_2016": early,
        "codes_ge_2400_bars": full,
        "years": _r(len(ctx.dates) / 244.0, 1),
        "benchmark": BENCH,
        "dividends_in_price": "前复权价格隐含分红调整（非逐笔现金分红事件回放）",
        "limitations": [
            "股票池为今日 602 只 A 股，未包含退市股和历史 ST 标记，存在幸存者偏差。",
            "历史 ST/涨跌停制度按静态 10%/20% 规则近似，未逐日还原历史停牌与 ST 涨跌幅。",
            "缺少按公告日对齐的 PIT 财务数据，因此财务/评分类 16 套策略不做历史回填，只做前向模拟。",
            "缺少分钟级历史行情，做 T 模块不能用日线伪造验证，当前硬性关闭。",
        ],
    }


def _portfolio_sim(
    ctx: pt.MarketContext,
    codes: List[str],
    weights: List[float],
    cash_weight: float,
    start_date: str,
    rebalance_days: int = 20,
    cost_rate: float = 0.001,
) -> Dict[str, Any]:
    """等权/目标权重组合模拟：日频收盘估值、每 rebalance_days 调回目标权重并计成本。"""
    dates_all = [d for d in ctx.dates if d >= start_date]
    if not dates_all:
        return {}
    # 只在所有标的有有效价格的日期起算
    px = ctx.close.reindex(index=dates_all, columns=codes).astype(float).ffill()
    valid_rows = px.notna().all(axis=1) & (px > 0).all(axis=1)
    if not valid_rows.any():
        return {}
    first_valid = valid_rows.idxmax()
    dates = [d for d in dates_all if d >= first_valid]
    px = px.reindex(dates).astype(float).ffill()
    p = px.to_numpy()
    rets = np.zeros_like(p)
    rets[1:] = p[1:] / np.where(p[:-1] > 0, p[:-1], np.nan) - 1.0
    rets = np.nan_to_num(rets, nan=0.0, posinf=0.0, neginf=0.0)
    w_target = np.array(weights, dtype=float)
    w_target = w_target / w_target.sum() * (1.0 - cash_weight) if w_target.sum() > 0 else w_target
    w_target = np.concatenate([w_target, [cash_weight]])
    w = w_target.copy()
    val = 1.0
    nav = [1.0]
    for t in range(1, len(dates)):
        ar = rets[t]
        port_r = float(np.sum(w[: len(codes)] * ar))
        val *= 1.0 + port_r
        w[: len(codes)] = w[: len(codes)] * (1.0 + ar) / (1.0 + port_r) if (1.0 + port_r) > 0 else w[: len(codes)]
        w[-1] = w[-1] / (1.0 + port_r) if (1.0 + port_r) > 0 else w[-1]
        if t % max(1, rebalance_days) == 0:
            turnover = float(np.sum(np.abs(w - w_target)))
            val *= max(0.0, 1.0 - turnover * cost_rate)
            w = w_target.copy()
        nav.append(val)
    nav_arr = np.array(nav, dtype=float)
    # 滚动 1 年（252 交易日）
    roll = []
    if len(nav_arr) > 252:
        roll = nav_arr[252:] / nav_arr[:-252] - 1.0
    roll = np.asarray(roll, dtype=float) * 100.0
    stats = _curve_stats(nav_arr)
    stats.update(
        {
            "start": dates[0],
            "end": dates[-1],
            "years": _r(len(dates) / 244.0, 2),
            "rolling_1y_windows": int(len(roll)),
            "rolling_1y_loss_prob_pct": _r(float(np.mean(roll < 0) * 100.0)) if len(roll) else None,
            "rolling_1y_p5_pct": _r(float(np.percentile(roll, 5))) if len(roll) else None,
            "rolling_1y_worst_pct": _r(float(np.min(roll))) if len(roll) else None,
            "target_10pct_met": bool((stats.get("ann_ret") or -999) >= 10.0),
            "no_loss_in_hold_met": bool((stats.get("max_dd") or 0.0) >= 0.0 and (stats.get("total_ret") or 0.0) > 0),
        }
    )
    return {"stats": stats, "nav": nav_arr, "dates": dates}


def _dca_vs_lump(nav: np.ndarray, horizon: int = 252, step: int = 20, tranches: int = 5) -> Dict[str, Any]:
    """比较一次性投入 vs 分 5 批（每 20 个交易日投入 20%），评估未来 1 年结果。"""
    n = len(nav)
    end_need = horizon + step * (tranches - 1)
    if n <= end_need + 1:
        return {}
    lum_sum = []
    dca_sum = []
    starts = []
    for t in range(0, n - end_need, step):
        end = t + horizon
        lum = nav[end] / nav[t] - 1.0
        dca = 0.0
        for k in range(tranches):
            buy = t + k * step
            if buy >= n or nav[buy] <= 0:
                continue
            dca += (1.0 / tranches) * (nav[end] / nav[buy] - 1.0)
        lum_sum.append(lum * 100.0)
        dca_sum.append(dca * 100.0)
        starts.append(t)
    if not lum_sum:
        return {}
    lum_a = np.array(lum_sum)
    dca_a = np.array(dca_sum)
    return {
        "windows": len(lum_sum),
        "lump": {
            "avg_1y_ret_pct": _r(float(np.mean(lum_a))),
            "loss_prob_pct": _r(float(np.mean(lum_a < 0) * 100.0)),
            "p5_pct": _r(float(np.percentile(lum_a, 5))),
            "worst_pct": _r(float(np.min(lum_a))),
        },
        "dca": {
            "avg_1y_ret_pct": _r(float(np.mean(dca_a))),
            "loss_prob_pct": _r(float(np.mean(dca_a < 0) * 100.0)),
            "p5_pct": _r(float(np.percentile(dca_a, 5))),
            "worst_pct": _r(float(np.min(dca_a))),
        },
    }


def build_capital_validation(ctx: pt.MarketContext, universe: Dict[str, Any]) -> Dict[str, Any]:
    """3000万方案历史压力：原四股 vs 10股80%+现金20%，分批 vs 一次性，硬性规则。"""
    orig = [("600519", "贵州茅台"), ("600938", "中国海油"), ("601818", "光大银行"), ("601658", "邮储银行")]
    orig_codes = [c for c, _ in orig]
    div_codes = [c for c, _, _ in DIVERSIFIED_CODES]
    div_names = [n for _, n, _ in DIVERSIFIED_CODES]

    # 四股：从中国海油上市后（2022-04-21）才有完整共同区间
    orig_start = "2022-04-21"
    orig_sim = _portfolio_sim(ctx, orig_codes, [0.20, 0.20, 0.20, 0.20], 0.20, orig_start)
    div_same = _portfolio_sim(ctx, div_codes, [0.1] * 10, 0.20, orig_start)
    div_long = _portfolio_sim(ctx, div_codes, [0.1] * 10, 0.20, "2016-01-01")
    div_nav = div_long.get("nav")
    dca = _dca_vs_lump(div_nav) if div_nav is not None else {}
    # 四股的分批 vs 一次性（2022 起，样本较少仅作参考）
    dca_orig = _dca_vs_lump(orig_sim.get("nav")) if orig_sim.get("nav") is not None else {}

    def _strip(sim: Dict[str, Any]) -> Dict[str, Any]:
        return dict(sim.get("stats") or {})

    # 硬性止损阈值触发次数（按日收盘回撤）
    def _dd_breach(sim: Dict[str, Any]) -> Dict[str, Any]:
        nav = sim.get("nav")
        if nav is None or len(nav) < 2:
            return {}
        peak = np.maximum.accumulate(nav)
        dd = nav / peak - 1.0
        return {
            "days_dd_gt_8pct": int(np.sum(dd < -0.08)),
            "days_dd_gt_12pct": int(np.sum(dd < -0.12)),
            "days_dd_gt_18pct": int(np.sum(dd < -0.18)),
            "max_dd_pct": _r(float(np.min(dd) * 100.0)),
        }

    orig_stats = _strip(orig_sim)
    div_same_stats = _strip(div_same)
    div_long_stats = _strip(div_long)
    orig_stats["dd_breach"] = _dd_breach(orig_sim)
    div_same_stats["dd_breach"] = _dd_breach(div_same)
    div_long_stats["dd_breach"] = _dd_breach(div_long)
    return {
        "original_plan": {
            "label": "原约束：四股各20% + 现金20%",
            "window_note": "每20日调仓、单边成本0.1%；共同区间自2022-04-21（中国海油上市后）起",
            "stocks": [{"code": c, "name": n} for c, n in orig],
            "stats": orig_stats,
            "dca_vs_lump": dca_orig,
        },
        "diversified_plan": {
            "label": "压力测试模板：10股等权×80% + 现金20%，每20日调仓，单边成本0.1%",
            "stocks": [
                {"code": c, "name": n, "sector": sec, "target_pct": 8.0} for c, n, sec in DIVERSIFIED_CODES
            ],
            "same_window_stats": div_same_stats,
            "long_window_stats": div_long_stats,
            "dca_vs_lump": dca,
            "note": "这是用于检验风险预算的静态模板，不是最终推荐名单；成分按今日大盘蓝筹选定，仍有选择偏差。",
        },
        "t_strategy_validation": {
            "status": "blocked",
            "ok": False,
            "label": "做 T 模块验证",
            "reason": "当前仅有日线高低价，做 T 需要分钟级历史数据验证成交价、滑点和时段可得性；用日线模拟做 T 会引入前视/不可成交假设，因此硬性关闭。",
            "needed": "接入可回放的历史分钟线（至少近 3 年）+ 逐笔成交/盘口滑点数据后，按真实规则回测。",
        },
        "hard_rules": [
            "禁止把「确保持有期间不亏损」当作可实现目标：任何权益组合都存在回撤；用滚动1年亏损概率和最大回撤做风险预算。",
            "单只股票/单一策略不超过总资金 10%（原方案 20% 在验证通过前不允许）。",
            "组合自高点回撤 -12% 降仓至 50%，-18% 清仓并暂停；单股自成本 -15% 必须减半/退出，禁止补仓摊平。",
            "未通过前向 60 个交易日与成本/容量闸门前，做 T、融资、加杠杆全部禁用。",
            "所有再投资（分红/做T收益）只回到通过闸门的标的，不再投入被淘汰策略。",
        ],
    }


def _build_ladder(forward_days: int, pass_count: int, shortlist: List[Dict[str, Any]], forward_days_needed: int = 60) -> Dict[str, Any]:
    """资金放大闸门：交易日是必要条件；前向超额/回撤仍需在模拟盘页人工核对，不自动放行。"""
    current_stage = 0
    current_cap = 0.0
    reasons = []
    has_candidates = bool(shortlist) or pass_count > 0
    if forward_days >= 250 and has_candidates:
        current_stage = 3
        current_cap = CAPITAL_TOTAL
    elif forward_days >= 180 and has_candidates:
        current_stage = 2
        current_cap = 6_000_000.0
    elif forward_days >= forward_days_needed and has_candidates:
        current_stage = 1
        current_cap = 1_500_000.0
    if forward_days < forward_days_needed:
        reasons.append(f"前向仅 {forward_days} 个交易日，未满 {forward_days_needed} 日")
    if pass_count == 0:
        reasons.append("尚无策略通过全部门槛（数据/成本/显著性/稳健性/容量/前向）")
    if not shortlist:
        reasons.append("低相关观察候选池为空")
    if current_stage > 0:
        reasons.append("交易日达到后仍需人工核验该阶段的前向超额、回撤与滑点闸门；系统不会自动放大资金")
    stages = [
        {
            "stage": 0,
            "name": "纯模拟阶段",
            "capital_pct": 0.0,
            "capital": 0.0,
            "gate": "前向 ≥60 个交易日；至少 1 套低相关候选；模拟盘成交与滑点无异常；人工复核数据偏差",
            "kill": "忽略模拟盘、手动改单、或未满 60 日 → 继续 0 元",
        },
        {
            "stage": 1,
            "name": "小额试运行",
            "capital_pct": 5.0,
            "capital": CAPITAL_TOTAL * 0.05,
            "gate": "满 60 日后：候选前向超额 >0、最大回撤 ≤5%、实际滑点偏差 ≤0.2%；至少 3 套低相关策略",
            "kill": "模拟累计超额 < -2% 或回撤 >5% → 回到阶段 0",
        },
        {
            "stage": 2,
            "name": "扩展验证",
            "capital_pct": 20.0,
            "capital": CAPITAL_TOTAL * 0.20,
            "gate": "总前向 ≥180 个交易日：实盘/模拟一致性通过、最大回撤 ≤8%、容量测试 p95 参与率 ≤10%",
            "kill": "累计超额 < -3% 或回撤 >10% → 降到阶段 1 或 0",
        },
        {
            "stage": 3,
            "name": "目标资金",
            "capital_pct": 100.0,
            "capital": CAPITAL_TOTAL,
            "gate": "总前向 ≥250 个交易日且阶段 1–2 全部通过；6–10 个标的/ETF+现金分散；单标的 ≤10%",
            "kill": "组合回撤 -12% 降至 50%、-18% 清仓；季度复核不通过则降级",
        },
    ]
    return {
        "current_stage": current_stage,
        "current_stage_name": stages[current_stage]["name"],
        "current_capital": current_cap,
        "current_capital_pct": round(current_cap / CAPITAL_TOTAL * 100.0, 2),
        "target_capital": CAPITAL_TOTAL,
        "forward_days": forward_days,
        "forward_days_needed": forward_days_needed,
        "pass_count": pass_count,
        "shortlist_count": len(shortlist),
        "blocked_reasons": reasons,
        "stages": stages,
    }


def _audit_selection(ctx: pt.MarketContext, st: Dict[str, Any], i: int) -> Dict[str, Any]:
    df, slots, bench_ok = pt.select_candidates(ctx, st, i)
    codes = [str(c).zfill(6) for c in (df["code"].tolist() if df is not None and not df.empty else [])]
    scores = {}
    if df is not None and not df.empty:
        for r in df.to_dict("records"):
            try:
                scores[str(r.get("code")).zfill(6)] = round(float(r.get("score")), 6)
            except Exception:
                scores[str(r.get("code")).zfill(6)] = None
    top_n = max(1, int(st.get("slots_normal") or 5))
    # 选择结果包含：排序后的完整候选代码、前 top_n 代码与分数
    return {
        "codes": codes,
        "top_codes": codes[:top_n],
        "scores": scores,
        "top_scores": {c: scores.get(c) for c in codes[:top_n]},
        "bench_ok": bool(bench_ok),
        "slots": slots,
    }


def build_future_leak_audit(
    root: Optional[Path] = None,
    ctx: Optional[pt.MarketContext] = None,
    meta: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """三截点未来数据检查：只用截点前数据构造上下文重跑选股，与完整数据下的同截点选股对比。

    覆盖范围：可历史回测且无 bias_note 的策略（当前为 13 套纯价格/价量策略）；
    仅前向或已标记有偏的策略不参与此检查（它们不会回填历史）。
    """
    root = Path(root) if root else pt.DEFAULT_ROOT
    if ctx is None:
        ctx, meta, _ = load_long_context(root)
    meta = meta or {}
    cdir = _cache_dir(root)
    lpath = cdir / "kline_long.pkl"
    if not lpath.exists():
        return {"ok": False, "reason": "缺少 .cache/paper/kline_long.pkl，无法执行三截点检查", "cutoffs": []}
    data = pickle.loads(lpath.read_bytes())
    lhb = pt.load_lhb_signals(root)
    lhb_days = dict(lhb.get("days") or {})
    strategies = [
        st for st in pt.STRATEGIES
        if st.get("history", True) and not st.get("bias_note")
    ]
    targets = ["2024-06-28", "2025-06-30", "2026-06-30"]
    ds = ctx.dates
    actual_cutoffs: List[str] = []
    for t in targets:
        found = None
        for d in ds:
            if d <= t:
                found = d
            else:
                break
        if found and found not in actual_cutoffs and ctx.date_to_i.get(found, 0) >= 60:
            actual_cutoffs.append(found)

    cutoffs_out: List[Dict[str, Any]] = []
    total_checks = 0
    passed_checks = 0
    failed_strategies: List[Dict[str, Any]] = []
    for cutoff in actual_cutoffs:
        data_cut: Dict[str, List[Dict[str, Any]]] = {}
        for code, rows in data.items():
            sub = [r for r in (rows or []) if str(r.get("date") or "")[:10] <= cutoff]
            if sub:
                data_cut[code] = sub
        days_cut = {d: v for d, v in lhb_days.items() if str(d)[:10] <= cutoff}
        latest_cut = []
        if days_cut:
            latest_cut = list(days_cut[max(days_cut.keys())] or [])
        lhb_cut = dict(lhb)
        lhb_cut["days"] = days_cut
        lhb_cut["latest"] = latest_cut
        lhb_cut["asof"] = cutoff
        meta_cut = dict(meta or {})
        meta_cut["end"] = cutoff
        ctx_cut = pt.MarketContext(data_cut, ctx.universe, meta_cut, lhb_signals=lhb_cut, start_date=LONG_START)
        ctx_cut.capital_codes = list(getattr(ctx, "capital_codes", []) or [])
        i_cut = ctx_cut.date_to_i.get(cutoff, len(ctx_cut.dates) - 1)
        i_full = ctx.date_to_i.get(cutoff)
        if i_full is None:
            continue
        diffs: List[Dict[str, Any]] = []
        for st in strategies:
            total_checks += 1
            try:
                cut_res = _audit_selection(ctx_cut, st, i_cut)
                full_res = _audit_selection(ctx, st, i_full)
            except Exception as exc:
                diffs.append({
                    "strategy_id": st["id"],
                    "name": st["name"],
                    "fields": ["exception"],
                    "detail": f"{type(exc).__name__}: {exc}",
                })
                failed_strategies.append({"id": st["id"], "name": st["name"], "cutoff": cutoff, "fields": ["exception"]})
                continue
            fields: List[str] = []
            detail_parts: List[str] = []
            if cut_res["top_codes"] != full_res["top_codes"]:
                fields.append("top_codes")
                detail_parts.append(f"前{max(1, int(st.get('slots_normal') or 5))}选股：截断={cut_res['top_codes']} vs 完整={full_res['top_codes']}")
            if cut_res["codes"] != full_res["codes"]:
                # 排序列表长度/顺序有差异；如果只是全量顺序由于浮点精度微差也记录
                only_cut = [c for c in cut_res["codes"] if c not in full_res["codes"]]
                only_full = [c for c in full_res["codes"] if c not in cut_res["codes"]]
                if only_cut or only_full or len(cut_res["codes"]) != len(full_res["codes"]):
                    fields.append("candidate_list")
                    detail_parts.append(f"候选池差异：仅截断有={only_cut[:5]}，仅完整有={only_full[:5]}，数量 {len(cut_res['codes'])} vs {len(full_res['codes'])}")
                elif not fields:
                    fields.append("candidate_order")
                    detail_parts.append("候选代码集合一致但排序不同")
            for code in cut_res["top_codes"]:
                if code in full_res["scores"] and code in cut_res["scores"]:
                    a, b = cut_res["scores"].get(code), full_res["scores"].get(code)
                    if a is not None and b is not None and abs(a - b) > 1e-5:
                        fields.append(f"score:{code}")
                        detail_parts.append(f"{code} 分数：截断={a} vs 完整={b}")
            if cut_res["bench_ok"] != full_res["bench_ok"]:
                fields.append("bench_ok")
                detail_parts.append(f"bench_ok：截断={cut_res['bench_ok']} vs 完整={full_res['bench_ok']}")
            if fields:
                diffs.append({
                    "strategy_id": st["id"],
                    "name": st["name"],
                    "fields": fields,
                    "detail": "；".join(detail_parts),
                    "cut_top_codes": cut_res["top_codes"],
                    "full_top_codes": full_res["top_codes"],
                    "cut_count": len(cut_res["codes"]),
                    "full_count": len(full_res["codes"]),
                })
                failed_strategies.append({"id": st["id"], "name": st["name"], "cutoff": cutoff, "fields": fields})
            else:
                passed_checks += 1
        cutoffs_out.append({
            "cutoff": cutoff,
            "strategies_checked": len(strategies),
            "passed": len(strategies) - len(diffs),
            "failed": len(diffs),
            "diffs": diffs,
        })

    ok = bool(actual_cutoffs) and total_checks >= len(strategies) * 3 and not failed_strategies
    return _native({
        "ok": ok,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "method": "选取 3 个历史截点；删去截点之后的全部日线与龙虎榜数据，重建 MarketContext 重跑选股；再与完整数据下同一截点的选股结果对比。",
        "scope_note": "只检查可历史回测且无 bias_note 的策略；仅前向或有偏策略不做历史回填，故不在截断测试范围。静态财务快照无历史 PIT，相关有偏策略已单独标注不可回测。",
        "strategies_checked": [{"id": st["id"], "name": st["name"]} for st in strategies],
        "target_cutoffs": targets,
        "cutoffs": cutoffs_out,
        "total_checks": total_checks,
        "passed_checks": passed_checks,
        "failed_checks": total_checks - passed_checks,
        "failed_strategies": failed_strategies,
    })


def _series_ann(ret: np.ndarray) -> Optional[float]:
    r = np.asarray(ret, dtype=float)
    r = r[np.isfinite(r)]
    if len(r) < 20:
        return None
    growth = float(np.prod(1.0 + r))
    if growth <= 0:
        return -100.0
    return (growth ** (pt.TRADING_DAYS / len(r)) - 1.0) * 100.0


def _half_period_excess(daily: np.ndarray, bench_d: np.ndarray) -> Dict[str, Any]:
    n = min(len(daily), len(bench_d))
    if n < 40:
        return {"first_excess": None, "second_excess": None, "ok": False}
    mid = n // 2
    s1, b1 = daily[:mid], bench_d[:mid]
    s2, b2 = daily[mid:n], bench_d[mid:n]
    sa1, ba1 = _series_ann(s1), _series_ann(b1)
    sa2, ba2 = _series_ann(s2), _series_ann(b2)
    e1 = (sa1 - ba1) if (sa1 is not None and ba1 is not None) else None
    e2 = (sa2 - ba2) if (sa2 is not None and ba2 is not None) else None
    return {
        "first_excess": _r(e1),
        "second_excess": _r(e2),
        "first_strat_ann": _r(sa1),
        "second_strat_ann": _r(sa2),
        "first_bench_ann": _r(ba1),
        "second_bench_ann": _r(ba2),
        "ok": bool(e1 is not None and e2 is not None and e1 > 0 and e2 > 0),
    }


def build_validation_snapshot(root: Optional[Path] = None, force: bool = False) -> Dict[str, Any]:
    """运行完整验证并返回可写入快照的字典。"""
    root = Path(root) if root else pt.DEFAULT_ROOT
    ctx, meta, manifest = load_long_context(root)
    cache = _load_sim_cache(root)
    universe = ctx.universe
    paper_state = _load_json(root / "stock_research" / "data" / "paper_state.json", {}) or {}
    paper_snap = _load_json(root / "stock_research" / "data" / "paper_snapshot.json", {}) or {}
    forward_days = _forward_trading_days(ctx, paper_state)
    audit = _data_audit(ctx, meta)

    # 基准：与策略回测窗口一致的 2016-01-01 起沪深300ETF
    bench_start_i = next((i for i, d in enumerate(ctx.dates) if d >= VALIDATION_START), 0)
    bench_curve, bench_stats = pt._benchmark_curve(ctx, bench_start_i, len(ctx.dates) - 1)
    bench_ann = _r((bench_stats or {}).get("ann_ret"))
    bench_daily_full = None
    if BENCH in ctx.close.columns:
        bpx = pd.to_numeric(ctx.close[BENCH].reindex(ctx.dates[bench_start_i:]).ffill(), errors="coerce").to_numpy(dtype=float)
        if len(bpx) > 1:
            bench_daily_full = np.nan_to_num(np.diff(bpx) / np.where(bpx[:-1] > 0, bpx[:-1], np.nan), nan=0.0)

    all_rows: List[Dict[str, Any]] = []
    daily_by_id: Dict[str, Tuple[List[str], np.ndarray]] = {}
    result_by_id: Dict[str, Dict[str, Any]] = {}
    for st in pt.STRATEGIES:
        sid = st["id"]
        row: Dict[str, Any] = {
            "id": sid,
            "name": st["name"],
            "group": st.get("group") or st.get("horizon_label") or st.get("horizon"),
            "horizon": st.get("horizon"),
            "rule": st.get("rule"),
            "history_available": bool(st.get("history", True)),
            "bias_note": st.get("bias_note") or "",
            "rebalance_days": st.get("rebalance_days"),
            "slots_normal": st.get("slots_normal"),
            "stop_loss": st.get("stop_loss"),
        }
        if not st.get("history", True):
            row.update(
                {
                    "data": {"status": "fail", "label": "无PIT历史", "note": "依赖当前快照评分/静态池，不能回填历史。"},
                    "gates": {},
                    "metrics": None,
                    "verdict": "不可验证",
                    "verdict_code": "untestable",
                    "verdict_note": "仅前向模拟，需累计前向样本后再评估。",
                    "score": None,
                }
            )
            all_rows.append(row)
            continue
        if st.get("bias_note"):
            row.update(
                {
                    "data": {"status": "fail", "label": "有偏，不可回测", "note": st.get("bias_note")},
                    "gates": {},
                    "metrics": None,
                    "verdict": "不可验证",
                    "verdict_code": "biased",
                    "verdict_note": "存在当前快照/后视镜偏差，历史数字不用于决策。",
                    "score": None,
                }
            )
            all_rows.append(row)
            continue
        row["data"] = {
            "status": "warn",
            "label": "部分通过（幸存者偏差）",
            "note": "2015–2026价格序列真实可得；但股票池为当前602只A股，未含退市/历史ST。",
        }

        base = run_sim_cached(root, ctx, st, meta, cache, cost_mult=1.0, include_trades=True, label="base")
        dates, eq, daily = _daily_series(base)
        if not dates or len(daily) < 60:
            row.update(
                {
                    "gates": {},
                    "metrics": None,
                    "verdict": "不可验证",
                    "verdict_code": "untestable",
                    "verdict_note": "长历史数据不足，无法验证。",
                    "score": None,
                }
            )
            all_rows.append(row)
            continue
        result_by_id[sid] = base
        daily_by_id[sid] = (dates, daily)
        # 按真实交易日期严格对齐基准日收益（绝不按位置 [:len(daily)] 切片）
        b_ser_full = None
        if BENCH in ctx.close.columns:
            all_dates_for_bench = [str(p["date"]) for p in (base.get("equity_history") or [])]
            b_ser_full = pd.to_numeric(ctx.close[BENCH].reindex(all_dates_for_bench).ffill(), errors="coerce")
        if b_ser_full is not None and len(b_ser_full) >= len(daily) + 1:
            b_arr = b_ser_full.to_numpy(dtype=float)
            bench_d = np.nan_to_num(np.diff(b_arr) / np.where(b_arr[:-1] > 0, b_arr[:-1], np.nan), nan=0.0)[: len(daily)]
        else:
            bench_d = np.zeros(len(daily))
        base_stats = _curve_stats(eq)
        bench_total = ((1.0 + (bench_ann or 0.0) / 100.0) ** (len(dates) / pt.TRADING_DAYS) - 1.0) * 100.0
        # 用同一日期区间重新计算基准 stats，避免起点偏差
        b_curve = px = None
        if BENCH in ctx.close.columns:
            b_ser = pd.to_numeric(ctx.close[BENCH].reindex(dates).ffill(), errors="coerce").dropna()
            if len(b_ser) > 1:
                b_curve = (b_ser / b_ser.iloc[0]).to_numpy(dtype=float)
                b_stats = _curve_stats(b_curve)
                bench_ann_local = _r(b_stats.get("ann_ret")) or 0.0
            else:
                b_stats, bench_ann_local = {}, bench_ann or 0.0
        else:
            b_stats, bench_ann_local = {}, bench_ann or 0.0
        ann = _r(base_stats.get("ann_ret")) or 0.0
        excess_ann = ann - bench_ann_local

        sig = _significance(daily, bench_d, sid)
        yearly = _yearly_stats(dates, daily, bench_d)
        yext = _yearly_extreme(yearly)

        # 成本压力 2x
        cost = run_sim_cached(root, ctx, st, meta, cache, cost_mult=COST_STRESS_MULT, include_trades=False, label="cost2x")
        cost_dates, cost_eq, _ = _daily_series(cost)
        cost_stats = _curve_stats(cost_eq)
        cost_ann = _r(cost_stats.get("ann_ret")) or 0.0
        cost_excess = cost_ann - bench_ann_local

        # 显式 25bp 成本档：在基础费率上再按单边加收 25bp
        cost25 = run_sim_cached(
            root, ctx, st, meta, cache, cost_mult=1.0, include_trades=False,
            label="cost25bp", extra_cost_bps=25.0,
        )
        _, cost25_eq, _ = _daily_series(cost25)
        cost25_stats = _curve_stats(cost25_eq)
        cost25_ann = _r(cost25_stats.get("ann_ret")) or 0.0
        cost25_excess = cost25_ann - bench_ann_local

        # 参数扰动 2 个变体
        variants = []
        for label, vst in _variant_configs(st):
            vres = run_sim_cached(root, ctx, vst, meta, cache, cost_mult=1.0, include_trades=False, label="var:" + label)
            _, veq, _ = _daily_series(vres)
            vs = _curve_stats(veq)
            v_ann = _r(vs.get("ann_ret")) or 0.0
            variants.append(
                {
                    "label": label,
                    "ann_ret": _r(v_ann),
                    "excess_ann": _r(v_ann - bench_ann_local),
                    "max_dd": _r(vs.get("max_dd")),
                }
            )
        param_worst_excess = min([float(v.get("excess_ann") or -999) for v in variants]) if variants else None

        # 剔除最赚钱 10% 平仓交易：按单笔收益率 pnl_pct（等权无复利规模偏差）排序剔除，避免后期名义金额过大导致失真
        trades = base.get("all_trades") or []
        sells = [t for t in trades if t.get("side") == "SELL" and t.get("pnl") is not None]
        sells_sorted = sorted(sells, key=lambda t: float(t.get("pnl_pct") if t.get("pnl_pct") is not None else t.get("pnl") or 0.0), reverse=True)
        top_n = max(1, int(math.ceil(len(sells_sorted) * 0.10))) if sells_sorted else 0
        top_pnl = sum(float(t.get("pnl") or 0.0) for t in sells_sorted[:top_n])
        realized_pnl = sum(float(t.get("pnl") or 0.0) for t in sells)
        remaining_pnl = realized_pnl - top_pnl
        remaining_pcts = [float(t.get("pnl_pct") or 0.0) for t in sells_sorted[top_n:] if t.get("pnl_pct") is not None]
        remaining_mean_pct = (sum(remaining_pcts) / len(remaining_pcts)) if remaining_pcts else None
        top_share_pct = (top_pnl / realized_pnl * 100.0) if realized_pnl > 0 else None
        excess_after_drop = remaining_mean_pct
        worst_trade = min(sells, key=lambda t: float(t.get("pnl_pct") or 0.0)) if sells else None
        worst_trade_pct = _r(worst_trade.get("pnl_pct")) if worst_trade else None
        half = _half_period_excess(daily, bench_d)

        # 真实信号延迟 1 个交易日（T 日信号延至 T+2 开盘执行），不再用收益数组平移伪造
        lag_res = run_sim_cached(
            root, ctx, st, meta, cache, cost_mult=1.0, include_trades=False,
            label="delay1d", delay_days=1,
        )
        _, lag_eq, _ = _daily_series(lag_res)
        lag_stats = _curve_stats(lag_eq)
        lag_ann = _r(lag_stats.get("ann_ret")) or 0.0
        excess_lag = lag_ann - bench_ann_local

        eq_by_date = {
            str(p.get("date") or ""): float(p.get("equity") or 0.0)
            for p in (base.get("equity_history") or [])
            if p.get("date") and p.get("equity")
        }
        cap = _capacity(ctx, trades, equity_by_date=eq_by_date)

        years = len(dates) / 244.0
        n_sells = len(sells)
        sample_ok = bool(years >= 5.0 and n_sells >= 30)
        path_dd = _r(base_stats.get("max_dd"))
        dd_ok = bool(
            path_dd is not None and path_dd >= -50.0
            and worst_trade_pct is not None and worst_trade_pct >= -20.0
        )
        gates = {
            "sample": {
                "ok": sample_ok,
                "label": f"样本数：≥5年且≥30笔平仓（实际 {years:.1f} 年 / {n_sells} 笔）",
                "years": _r(years, 2),
                "trades": n_sells,
            },
            "cost_25bp": {
                "ok": bool(cost25_ann > 0 and cost25_excess > 0),
                "label": "额外单边25bp成本档后仍正收益且正超额",
                "ann_ret": _r(cost25_ann),
                "excess_ann": _r(cost25_excess),
                "max_dd": _r(cost25_stats.get("max_dd")),
            },
            "cost": {
                "ok": bool(cost_excess > 0 and cost_ann > 0),
                "label": "2倍成本后正超额且正收益",
                "cost_ann": _r(cost_ann),
                "cost_excess": _r(cost_excess),
            },
            "significance": {
                "ok": bool(sig.get("sig_ok")),
                "label": "显著性（p_adj<0.10 或 bootstrap 下界>0）",
                "p_adj": sig.get("p_adj"),
                "ci_low": sig.get("ci_low"),
            },
            "half_consistency": {
                "ok": bool(half.get("ok")),
                "label": f"前后半段超额方向一致（前半 {half.get('first_excess')}% / 后半 {half.get('second_excess')}%）",
                "first_excess": half.get("first_excess"),
                "second_excess": half.get("second_excess"),
            },
            "drawdown": {
                "ok": dd_ok,
                "label": f"路径最大回撤≤50% 且最大单笔亏损≤20%（实际 {path_dd}% / {worst_trade_pct}%）",
                "max_dd": path_dd,
                "worst_trade_pct": worst_trade_pct,
            },
            "drop_top": {
                "ok": bool(remaining_pnl > 0),
                "label": "剔除最赚10%平仓交易后，已实现盈亏仍为正",
                "remaining_pnl": _r(remaining_pnl),
                "realized_pnl": _r(realized_pnl),
                "top_pnl": _r(top_pnl),
                "top_share_pct": _r(top_share_pct),
                "removed_trades": top_n,
            },
            "delay": {"ok": bool(excess_lag > 0), "label": "信号真实延迟1日(T+2开盘)后仍正超额", "excess_ann": _r(excess_lag)},
            "param": {
                "ok": bool(param_worst_excess is not None and param_worst_excess > 0),
                "label": "参数扰动全部正超额",
                "worst_excess": _r(param_worst_excess),
                "variants": variants,
            },
            "capacity": {
                "ok": bool(cap.get("ok")),
                "label": "容量：3000万单策略参与率中位≤5%、p95≤15%",
                "median_pct": cap.get("median_pct"),
                "p95_pct": cap.get("p95_pct"),
                "max_pct": cap.get("max_pct"),
            },
            "forward": {"ok": bool(forward_days >= 60), "label": "前向≥60个交易日", "days": forward_days},
        }
        core_keys = ["cost_25bp", "cost", "significance", "half_consistency", "drawdown", "drop_top", "delay", "param", "capacity"]
        core_pass = sum(1 for k in core_keys if gates[k]["ok"])
        # 验证分 0–100：权重统一覆盖全部统计稳健性门槛
        score = 0
        weights = {
            "sample": 15,
            "cost_25bp": 15,
            "cost": 10,
            "significance": 15,
            "half_consistency": 10,
            "drawdown": 10,
            "drop_top": 5,
            "delay": 5,
            "param": 5,
            "capacity": 10,
        }
        for k, w in weights.items():
            if gates[k]["ok"]:
                score += w

        failed_gates = [
            {"key": k, "label": gates[k].get("label") or k}
            for k in ("sample", "cost_25bp", "cost", "significance", "half_consistency", "drawdown", "drop_top", "delay", "param", "capacity", "forward")
            if not gates[k]["ok"]
        ]
        fail_core = [g for g in failed_gates if g["key"] != "forward"]
        fail_text = "；".join(g["label"] for g in fail_core) if fail_core else ""
        block_watch = bool(
            not gates["sample"]["ok"]
            or not gates["cost_25bp"]["ok"]
            or not gates["cost"]["ok"]
            or not gates["half_consistency"]["ok"]
            or not gates["drawdown"]["ok"]
        )
        all_core_ok = all(gates[k]["ok"] for k in core_keys)
        all_ok = all_core_ok and gates["sample"]["ok"] and gates["forward"]["ok"]
        robust_n = sum(1 for k in ("drop_top", "delay", "param", "half_consistency", "drawdown") if gates[k]["ok"])
        if ann > 0 and cost_excess > 0 and cost_ann > 0 and sig.get("sig_ok") and gates["capacity"]["ok"] and robust_n >= 4 and not block_watch:
            verdict_code = "watch"
            verdict = "候选观察（待前向60日）"
            verdict_note = "历史门槛大部分通过；前向未满60日，且股票池有幸存者偏差，最高只能进观察池。"
            if not gates["forward"]["ok"]:
                verdict_note += " 未通过原因含：前向未满60交易日。"
        elif ann > 0 and cost_excess > 0 and cost_ann > 0 and core_pass >= 4 and not block_watch:
            verdict_code = "weak_watch"
            verdict = "弱观察（部分门槛未过）"
            verdict_note = "成本后为正，但以下门槛未通过：" + (fail_text or "部分稳健性门槛未达标") + "，仅作研究观察。"
        else:
            verdict_code = "drop"
            verdict = "淘汰（未达到统计稳健性门槛）"
            verdict_note = "未通过：" + (fail_text or "长期收益未跑赢成本+基准") + "，不具备实盘资格。"
        if all_ok and row["data"]["status"] == "pass":
            verdict_code, verdict = "pass", "通过"
            verdict_note = "全部门槛通过。"
        row.update(
            {
                "gates": gates,
                "metrics": {
                    "ann_ret": _r(ann),
                    "total_ret": _r(base_stats.get("total_ret")),
                    "bench_ann": _r(bench_ann_local),
                    "excess_ann": _r(excess_ann),
                    "max_dd": _r(base_stats.get("max_dd")),
                    "vol": _r(base_stats.get("vol")),
                    "sharpe": _r(base_stats.get("sharpe")),
                    "cost_ann": _r(cost_ann),
                    "cost_excess": _r(cost_excess),
                    "cost_max_dd": _r(cost_stats.get("max_dd")),
                    "cost25_ann": _r(cost25_ann),
                    "cost25_excess": _r(cost25_excess),
                    "cost25_max_dd": _r(cost25_stats.get("max_dd")),
                    "first_half_excess": half.get("first_excess"),
                    "second_half_excess": half.get("second_excess"),
                    "worst_trade_pct": worst_trade_pct,
                    "worst_trade_code": (worst_trade or {}).get("code"),
                    "worst_trade_date": (worst_trade or {}).get("date"),
                    "p_adj": sig.get("p_adj"),
                    "p_raw": sig.get("p"),
                    "t_stat": sig.get("t"),
                    "ci_low": sig.get("ci_low"),
                    "ci_high": sig.get("ci_high"),
                    "drop_top_remaining_pnl": _r(remaining_pnl),
                    "realized_pnl": _r(realized_pnl),
                    "top10_share_pct": _r(top_share_pct),
                    "excess_lag": _r(excess_lag),
                    "param_worst_excess": _r(param_worst_excess),
                    "capacity_median_pct": cap.get("median_pct"),
                    "capacity_p95_pct": cap.get("p95_pct"),
                    "years": _r(years, 2),
                    "trades": len(sells),
                    "trade_records": int(base.get("trade_count") or 0),
                    "yearly": yearly,
                    "year_summary": yext,
                },
                "score": int(score),
                "verdict": verdict,
                "verdict_code": verdict_code,
                "verdict_note": verdict_note,
                "failed_gates": failed_gates,
                "core_pass": core_pass,
                "core_total": len(core_keys),
            }
        )
        all_rows.append(row)

    # 相关性矩阵（13 套干净价格策略）
    corr_ids = [r["id"] for r in all_rows if r["id"] in daily_by_id]
    corr_matrix: List[List[Optional[float]]] = []
    if corr_ids:
        # 对齐日期
        common = sorted(set.intersection(*[set(daily_by_id[i][0]) for i in corr_ids]))
        if common:
            cols = []
            for i in corr_ids:
                dts, dr = daily_by_id[i]
                ser = pd.Series(dr, index=dts).reindex(common).fillna(0.0)
                cols.append(ser.to_numpy())
            M = np.corrcoef(np.vstack(cols))
            for a in range(len(corr_ids)):
                corr_matrix.append([_r(float(M[a, b]), 3) for b in range(len(corr_ids))])

    def _corr(i: str, j: str) -> Optional[float]:
        if i not in corr_ids or j not in corr_ids or not corr_matrix:
            return None
        a, b = corr_ids.index(i), corr_ids.index(j)
        return corr_matrix[a][b]

    # 3–5 套低相关候选池：只从 watch / weak_watch 里挑，且两两相关系数 ≤0.85
    ranked = sorted(
        [r for r in all_rows if r.get("verdict_code") in ("watch", "weak_watch") and r.get("score") is not None],
        key=lambda r: (-(r.get("score") or 0), -(r["metrics"].get("cost_excess") or -999)),
    )
    shortlist: List[Dict[str, Any]] = []
    skipped: List[Dict[str, Any]] = []
    for r in ranked:
        reasons = []
        for s in shortlist:
            c = _corr(r["id"], s["id"])
            if c is not None and abs(c) > 0.85:
                reasons.append(f"与 {s['name']} 相关性 {c:.2f} 过高")
        if reasons and len(shortlist) < 5:
            skipped.append({"id": r["id"], "name": r["name"], "reasons": reasons})
            continue
        if len(shortlist) >= 5:
            break
        shortlist.append({"id": r["id"], "name": r["name"], "score": r["score"], "group": r["group"], "horizon": r["horizon"]})
    # 若真正观察候选不足 3 套，仅展示排序，不凑数
    shortlist_note = (
        "从历史验证为『候选观察/弱观察』的策略中，按验证分排序并剔除两两相关性>0.85 的重复暴露，最多保留 5 套。"
    )
    if len(shortlist) < 3:
        shortlist_note += f" 当前合格候选仅 {len(shortlist)} 套，未凑满 3–5 套；不足即说明当前没有足够多的低相关有效策略。"

    pass_count = sum(1 for r in all_rows if r.get("verdict_code") == "pass")
    watch_count = sum(1 for r in all_rows if r.get("verdict_code") == "watch")
    weak_count = sum(1 for r in all_rows if r.get("verdict_code") == "weak_watch")
    drop_count = sum(1 for r in all_rows if r.get("verdict_code") == "drop")
    untest_count = sum(1 for r in all_rows if r.get("verdict_code") in ("untestable", "biased"))

    capital = build_capital_validation(ctx, universe)
    ladder = _build_ladder(forward_days, pass_count, shortlist)
    future_leak = build_future_leak_audit(root, ctx, meta)
    factor_incremental = {
        "status": "blocked",
        "title": "三视角评分与财务安全度增量信息",
        "reason": "缺少按公告日对齐的历史财务面板与历史股票池；当前三视角/安全度评分为今日快照，回填历史会产生前视偏差。现有前向模拟盘创建于 2026-12-16，尚无足够前向交易日。",
        "what_is_available": f"已把 3 套三视角评分 + 3 套安全度方案纳入 {len(pt.STRATEGIES)} 套前向模拟盘（各 100 万），可按日观察其相对基准与纯价格策略的增量。",
        "validation_design": [
            "数据：补齐按公告日可得的 ROE/PE/PB/分红/F 分数等 PIT 面板，每月末形成横截面。",
            "统计：计算三视角/安全度对下月收益的 Rank IC、ICIR、十分位多空；再在控制动量/低波后检验增量 IC。",
            "前向：至少累计 60 / 250 个交易日，比较含评分组合与不含评分组合的超额、回撤、换手。",
            "门槛：增量 IC 均值为正且 t>2；前向组合超额为正、最大回撤不劣于纯价格池，否则剔除评分因子。",
        ],
    }
    snapshot = {
        "ok": True,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "asof": ctx.dates[-1] if ctx.dates else None,
        "data_audit": audit,
        "benchmark": {
            "code": BENCH,
            "name": pt.BENCHMARK_NAME,
            "window_start": ctx.dates[bench_start_i] if ctx.dates else None,
            "stats": _native(bench_stats),
            "curve": bench_curve,
        },
        "summary": {
            "total": len(all_rows),
            "testable": len([r for r in all_rows if r.get("metrics")]),
            "pass": pass_count,
            "watch": watch_count,
            "weak_watch": weak_count,
            "drop": drop_count,
            "untestable": untest_count,
            "forward_days": forward_days,
            "forward_days_needed": 60,
            "future_leak_ok": bool(future_leak.get("ok")),
            "future_leak_checks": int(future_leak.get("total_checks") or 0),
            "future_leak_failed": int(future_leak.get("failed_checks") or 0),
        },
        "future_leak_audit": future_leak,
        "steps": [
            {
                "n": 1,
                "title": "扩展长周期真实历史数据（2015–2026）",
                "status": "partial",
                "done": f"已补齐 2015-01 至 {audit.get('end')} 的前复权日线，覆盖 {audit.get('a_share_codes')} 只当前 A 股 + 沪深300ETF；回测从 2016-01 起，约 {audit.get('years')} 年、{audit.get('trading_days')} 个交易日。",
                "gap": "未含退市股/历史ST/历史指数成分与 PIT 财务；分红仅为前复权隐含；故数据闸门最高为『部分通过』。",
            },
            {
                "n": 2,
                "title": "统一回测与验证框架",
                "status": "done",
                "done": "13 套纯价格策略使用同一上下文与规则，跑额外单边25bp成本档、2 倍成本压力、2 组参数扰动、1 日延迟近似、剔除最赚 10% 交易、前后半段方向一致性、路径最大回撤与最大单笔亏损、样本数门槛、基准对比、t 检验+Bonferroni 校正、bootstrap 置信区间、滚动年度拆解、容量参与率；并做三截点未来数据检查。",
                "gap": "PIT 财务、分钟级做T、历史ST涨跌停未纳入；信号延迟采用收益序列错位 1 日的保守近似。",
            },
            {
                "n": 3,
                "title": "逐策略验证评分卡与通过/观察/淘汰门槛",
                "status": "done",
                "done": f"{len(all_rows)} 套全部打分：通过 {pass_count}、候选观察 {watch_count}、弱观察 {weak_count}、淘汰 {drop_count}、不可验证 {untest_count}。",
                "gap": "前向仅 0 日（门槛 60 日），因此今天不可能有策略达到『通过』。",
            },
            {
                "n": 4,
                "title": "精简为 3–5 套低相关策略并验证评分增量",
                "status": "partial",
                "done": f"已按相关性和验证分筛出 {len(shortlist)} 套观察候选；三视角/安全度的历史增量验证框架与控制变量设计已写入。",
                "gap": "评分类策略缺少 PIT 历史，前向 0 日，无法证明三视角与财务安全度的增量信息；不凑数。",
            },
            {
                "n": 5,
                "title": "重做 3000 万方案：分散、分批、风险预算、硬止损与做T闸门",
                "status": "partial",
                "done": "已用 2016–2026 与 2022–2026 真实价格压力测试原约束方案（四股各20%+现金20%）vs 10股80%+现金20%，比较一次性 vs 5批建仓，量化滚动1年亏损概率/最大回撤；给出硬性止损与仓位上限。",
                "gap": "历史分钟线缺失，做 T 模块硬性关闭，不能用日线伪造验证；10股模板为静态压力测试，不是推荐。",
            },
            {
                "n": 6,
                "title": "0→5%→15–20%→目标规模的资金放大计划",
                "status": "done",
                "done": "已生成四级资金闸门（0→150万→600万→3000万）的进入条件、观察期与降级/清仓规则。",
                "gap": f"当前前向 {forward_days}/60 日，处于阶段 0（0 元），禁止直接投入 3000 万。",
            },
        ],
        "strategies": all_rows,
        "correlation": {"ids": corr_ids, "matrix": corr_matrix},
        "shortlist": shortlist,
        "shortlist_skipped": skipped,
        "shortlist_note": shortlist_note,
        "capital_validation": capital,
        "funding_ladder": ladder,
        "factor_incremental": factor_incremental,
        "limits_note": "本页是验证与闸门，不是投资建议；所有「通过」必须同时满足数据、历史门槛与前向样本，当前没有任何策略满足全部条件。",
    }
    return _native(snapshot)


def save_validation_snapshot(snapshot: Dict[str, Any], root: Optional[Path] = None) -> Path:
    root = Path(root) if root else pt.DEFAULT_ROOT
    path = root / "stock_research" / "data" / "validation_snapshot.json"
    _save_json(path, snapshot)
    return path


def refresh_live_only(root: Optional[Path] = None) -> Dict[str, Any]:
    """不重跑历史；仅用现有快照 + 最新模拟盘状态更新前向日数、资金闸门与结论。"""
    root = Path(root) if root else pt.DEFAULT_ROOT
    path = root / "stock_research" / "data" / "validation_snapshot.json"
    snap = _load_json(path, {})
    if not snap or not snap.get("ok"):
        raise RuntimeError("validation snapshot missing; run full build first")
    paper_state = _load_json(root / "stock_research" / "data" / "paper_state.json", {}) or {}
    created = str(paper_state.get("created_date") or "")[:10]
    last = str(paper_state.get("last_update_date") or "")[:10]
    # 优先从模拟盘账户的逐日净值历史统计前向交易日（随每日模拟盘更新而增长，不依赖长缓存）
    fwd = 0
    if created:
        all_dates = set()
        for acc in (paper_state.get("strategies") or {}).values():
            for p in (acc.get("equity_history") or []):
                d = str(p.get("date") or "")[:10]
                if d:
                    all_dates.add(d)
        if all_dates:
            fwd = sum(1 for d in all_dates if created < d <= (last or max(all_dates)))
        else:
            fwd = int((snap.get("summary") or {}).get("forward_days") or 0)
    else:
        fwd = int((snap.get("summary") or {}).get("forward_days") or 0)
    snap.setdefault("summary", {})["forward_days"] = fwd
    ladder = snap.get("funding_ladder") or {}
    pass_count = int((snap.get("summary") or {}).get("pass") or 0)
    shortlist = snap.get("shortlist") or []
    snap["funding_ladder"] = _build_ladder(fwd, pass_count, shortlist, int(ladder.get("forward_days_needed") or 60))
    for r in snap.get("strategies") or []:
        g = (r.get("gates") or {}).get("forward")
        if g:
            g["days"] = fwd
            g["ok"] = bool(fwd >= 60)
            if r.get("verdict_code") == "watch" and fwd >= 60:
                r["verdict"] = "候选观察（前向已满60日，仍需数据闸门）"
    snap["generated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    _save_json(path, snap)
    return snap