"""价格类策略的横截面回测：每 N 个交易日调仓，只做多，等权持有。

两条纪律，写死在代码里而不是写在文档里：
    1. 因子只能用「截至当期」的窗口计算，window = px.iloc[:i+1]，绝不把后面的价格喂进去；
    2. 没有足够历史（因子算不出来）就不开仓，而不是用 0 或均值顶替。

代价要认：
    样本只有 138 个交易日、十几个调仓期，统计上远不足以下结论；没有交易成本、没有冲击成本、
    没有停牌与涨跌停约束。所以页面上的表现数字只用来排序观察，不能当作策略有效性的证据。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import pandas as pd

TRADING_DAYS = 252


def _period_stats(series: List[float], periods_per_year: float) -> Dict[str, Any]:
    if not series:
        return {}
    nav = 1.0
    curve = [1.0]
    peak = 1.0
    mdd = 0.0
    for r in series:
        nav *= 1 + r
        curve.append(nav)
        peak = max(peak, nav)
        mdd = min(mdd, nav / peak - 1)
    arr = pd.Series(series)
    vol = float(arr.std() * (periods_per_year ** 0.5)) if len(arr) > 1 else 0.0
    years = len(series) / periods_per_year if periods_per_year else 0
    ann = float(nav ** (1 / years) - 1) if years > 0 and nav > 0 else 0.0
    return {
        "total_return_pct": round((nav - 1) * 100, 2),
        "ann_return_pct": round(ann * 100, 2),
        "ann_vol_pct": round(vol * 100, 2),
        "max_drawdown_pct": round(mdd * 100, 2),
        "win_rate_pct": round(float((arr > 0).mean()) * 100, 1),
        "periods": len(series),
        "nav": [round(x, 4) for x in curve],
    }


def run_price_strategy(
    px: pd.DataFrame,
    strategy: Dict[str, Any],
    top_n: int = 10,
    rebalance: int = 5,
    min_history: int = 61,
) -> Dict[str, Any]:
    """单策略回测。返回表现、基准与最近一期持仓。

    min_history 统一预热，保证所有策略在同一段样本、同一基准上比较；
    否则 20 日因子会比 60 日因子多出几个月样本，横向对比就是假的。
    """
    fn = strategy["fn"]
    dates = list(px.index)
    returns: List[float] = []
    baseline: List[float] = []
    holdings_history: List[Dict[str, Any]] = []
    last_window_end = None

    i = max(0, min_history)
    while i < len(px) - 1:
        window = px.iloc[: i + 1]
        try:
            scores = fn(window)
        except Exception:
            scores = pd.Series(dtype=float)
        if isinstance(scores, pd.Series) and not scores.empty:
            scores = scores.dropna()
        if not isinstance(scores, pd.Series) or scores.empty:
            i += 1
            continue  # 历史不足，跳过而不是用均值填充
        picked = list(scores.sort_values(ascending=bool(strategy.get("ascending", False))).index[:top_n])
        j = min(i + rebalance, len(px) - 1)
        if j <= i:
            break
        seg = px.iloc[j] / px.iloc[i] - 1
        picked_ret = float(seg[picked].mean())
        base_ret = float(seg.dropna().mean())
        returns.append(picked_ret)
        baseline.append(base_ret)
        holdings_history.append(
            {
                "date": str(dates[i].date()),
                "next_date": str(dates[j].date()),
                "symbols": picked,
                "period_return_pct": round(picked_ret * 100, 2),
                "baseline_return_pct": round(base_ret * 100, 2),
            }
        )
        last_window_end = i
        i = j

    periods_per_year = TRADING_DAYS / max(1, rebalance)
    stat = _period_stats(returns, periods_per_year)
    base_stat = _period_stats(baseline, periods_per_year)
    if not stat:
        return {"ok": False, "reason": "样本不足，无法回测"}

    latest = None
    if last_window_end is not None:
        window = px.iloc[: last_window_end + 1]
        try:
            scores = fn(window).dropna()
            if not scores.empty:
                picked = list(scores.sort_values(ascending=bool(strategy.get("ascending", False))).index[:top_n])
                latest = {"as_of": str(dates[last_window_end].date()), "symbols": picked}
        except Exception:
            latest = None

    return {
        "ok": True,
        "id": strategy["id"],
        "name": strategy["name"],
        "source": strategy.get("source") or "",
        "rule": strategy.get("rule") or "",
        "horizon": strategy.get("horizon") or "",
        "start": str(dates[0].date()),
        "end": str(dates[-1].date()),
        "eval_start": holdings_history[0]["date"] if holdings_history else str(dates[0].date()),
        "eval_end": holdings_history[-1]["next_date"] if holdings_history else str(dates[-1].date()),
        "strategy": stat,
        "baseline": base_stat,
        "excess_pct": round(stat["total_return_pct"] - base_stat["total_return_pct"], 2) if base_stat else None,
        "holdings": latest,
        "history": holdings_history[-3:],
    }


def run_all_price(
    px: pd.DataFrame,
    strategies: List[Dict[str, Any]],
    top_n: int = 10,
    rebalance: int = 5,
    min_history: int = 61,
    index_ret: Optional[pd.Series] = None,
) -> List[Dict[str, Any]]:
    out = []
    for st in strategies:
        try:
            out.append(
                run_price_strategy(px, st, top_n=top_n, rebalance=rebalance, min_history=min_history)
            )
        except Exception as exc:
            out.append({"ok": False, "id": st.get("id"), "name": st.get("name"), "reason": f"{type(exc).__name__}: {exc}"})

    # 再叠一层大盘对照：同池等权只说明「池内相对强弱」，指数才说明「绝对水平」
    if index_ret is not None and not index_ret.empty:
        for r in out:
            if not r.get("ok"):
                continue
            try:
                seg = index_ret.loc[str(r.get("eval_start")): str(r.get("eval_end"))]
            except Exception:
                seg = index_ret.iloc[0:0]
            if seg is None or len(seg) == 0:
                continue
            idx_total = float((1 + seg).prod() - 1) * 100
            r["index_total_pct"] = round(idx_total, 2)
            r["vs_index_pct"] = round(float((r.get("strategy") or {}).get("total_return_pct", 0.0)) - idx_total, 2)
            r["index_days"] = int(len(seg))
    return out