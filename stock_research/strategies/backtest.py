"""价格类策略的横截面回测：每 N 个交易日调仓，只做多，等权持有。

两条纪律，写死在代码里而不是写在文档里：
    1. 因子只能用「截至当期」的窗口计算，window = px.iloc[:i+1]，绝不把后面的价格喂进去；
    2. 没有足够历史（因子算不出来）就不开仓，而不是用 0 或均值顶替。

代价要认：
    样本只有 138 个交易日、十几个调仓期，统计上远不足以下结论；默认口径（不传
    ``cost_model``）下没有交易成本、没有冲击成本、没有停牌与涨跌停约束。所以页面上的
    表现数字只用来排序观察，不能当作策略有效性的证据。

成本口径：
    传入 ``cost_model`` 时，按 ``paper_trading.py`` 的常量做**逐笔精确成本**
    （佣金万 2.5、单笔最低 5 元、卖出印花税万 5、过户费双边十万分之一、单边滑点万 5、
    100 股整手）：以 ``notional`` 为初始资金逐期复利，等权分配到当期入选标的，
    逐只按买入含滑点价成交、整手取整、扣买入费用，期末按卖出含滑点价成交并扣卖出费用。
    成本参数与执行说明写入返回 dict 的 ``cost_assumptions`` 与 ``execution_note``；
    基准组合始终按旧口径不扣费。不传 ``cost_model``（默认 None）时，行为与输出字段
    与历史版本完全一致，不新增字段。
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

import pandas as pd

from stock_research.strategies.execution_model import (
    CostModel,
    buy_cost,
    round_lot,
    sell_proceeds,
)

TRADING_DAYS = 252


def _finite_price(v: Any) -> bool:
    """价格有效：可转数值、为正、非 NaN/Inf。"""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return False
    return f > 0 and not (math.isnan(f) or math.isinf(f))


def _simulate_period(
    px_i: pd.Series,
    px_j: pd.Series,
    picked: List[str],
    value: float,
    model: CostModel,
) -> float:
    """单期逐笔精确成本模拟，返回期收益（相对期初组合价值）。

    等权分配到当期价格有效的入选标的：买入价 = px[i]*(1+滑点)，按整手取整；
    卖出价 = px[j]*(1-滑点)。若买入总支出（gross + 佣金 + 过户费）超过该只预算，
    逐手减仓（每手 100 股）直到总支出 ≤ 预算；减到 0 则跳过该只、资金留现金。
    每期结束后现金 ≥ 0，不出现负现金或隐含杠杆。价格 NaN/缺失的标的按旧口径剔除，
    不参与等权分配。
    """
    valid = [s for s in picked if _finite_price(px_i.get(s)) and _finite_price(px_j.get(s))]
    if not valid or value <= 0:
        return 0.0
    budget_each = value / len(valid)
    proceeds = 0.0
    spent = 0.0
    for s in valid:
        p_i = float(px_i[s])
        p_j = float(px_j[s])
        exec_buy = p_i * (1.0 + model.slippage)
        shares = round_lot(budget_each / exec_buy, model)
        buy = None
        while shares > 0:
            gross_buy = shares * exec_buy
            candidate = buy_cost(gross_buy, model)
            if candidate.total <= budget_each + 1e-6:
                buy = candidate
                break
            shares -= model.lot_size  # 减一手再试，对齐 paper_trading 的现金约束
        if shares <= 0 or buy is None:
            continue  # 资金留现金
        spent += buy.total
        exec_sell = p_j * (1.0 - model.slippage)
        gross_sell = shares * exec_sell
        sell = sell_proceeds(gross_sell, model)
        proceeds += sell.total
    next_value = proceeds + (value - spent)
    return next_value / value - 1.0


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
    cost_model: Optional[CostModel] = None,
    notional: float = 1_000_000.0,
) -> Dict[str, Any]:
    """单策略回测。返回表现、基准与最近一期持仓。

    min_history 统一预热，保证所有策略在同一段样本、同一基准上比较；
    否则 20 日因子会比 60 日因子多出几个月样本，横向对比就是假的。

    Args:
        cost_model: 成本模型；默认 None 时完全保持旧行为与旧输出（不新增字段）。
            传入后按逐笔精确成本模拟每个调仓期，并写入 ``cost_assumptions`` 与
            ``execution_note``。
        notional: 成本模式下的初始组合资金（逐期复利）；仅在 ``cost_model`` 非 None 时生效。
    """
    fn = strategy["fn"]
    dates = list(px.index)
    returns: List[float] = []
    baseline: List[float] = []
    holdings_history: List[Dict[str, Any]] = []
    last_window_end = None

    # 成本模式下的组合价值，逐期复利；默认 None 时不参与旧口径计算
    portfolio_value = float(notional or 0.0)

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
        base_ret = float(seg.dropna().mean())

        if cost_model is None:
            # 旧口径：等权平均收益，不扣成本
            picked_ret = float(seg[picked].mean())
        else:
            picked_ret = _simulate_period(
                px.iloc[i], px.iloc[j], picked, portfolio_value, cost_model
            )
            portfolio_value *= 1.0 + picked_ret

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

    result: Dict[str, Any] = {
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

    # 仅在显式传入成本模型时追加成本口径字段；默认 None 时返回结构与历史版本一致
    if cost_model is not None:
        result["cost_assumptions"] = {
            **cost_model.to_dict(),
            "notional": float(notional or 0.0),
            "method": "per_trade_exact",
        }
        result["execution_note"] = (
            "T 日收盘出信号、T+1 开盘成交；成本按 paper_trading.py 口径逐笔精确扣除："
            "佣金万 2.5（单笔最低 5 元）、印花税仅卖出万 5、过户费双边十万分之一、"
            "单边滑点万 5、100 股整手；以 notional 初始资金逐期复利。买入总支出超该只预算时"
            "逐手减仓至预算内，减到 0 则跳过、资金留现金，每期现金 ≥ 0、不隐含杠杆。"
            "基准组合未扣费；本回测不构成策略有效性证据。"
        )
        result["cost_period_returns"] = returns
    return result


def run_all_price(
    px: pd.DataFrame,
    strategies: List[Dict[str, Any]],
    top_n: int = 10,
    rebalance: int = 5,
    min_history: int = 61,
    index_ret: Optional[pd.Series] = None,
    cost_model: Optional[CostModel] = None,
    notional: float = 1_000_000.0,
) -> List[Dict[str, Any]]:
    out = []
    for st in strategies:
        try:
            out.append(
                run_price_strategy(
                    px,
                    st,
                    top_n=top_n,
                    rebalance=rebalance,
                    min_history=min_history,
                    cost_model=cost_model,
                    notional=notional,
                )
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