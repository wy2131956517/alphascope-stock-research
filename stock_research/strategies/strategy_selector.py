"""基于历史净值的滚动样本外（Walk-Forward）策略优选。

设计目标：
- 只用每个决策日收盘前已经产生的净值，选出下一阶段持有的策略，避免“拿全期冠军倒推”的未来函数；
- 默认只在没有后视镜/幸存者偏差的策略池里选（有 bias_note 的策略剔除）；
- 固定规则（过去 60 日综合排名选前 3、每 20 个交易日调仓、换仓扣 5bp 成本），
  不用全期收益反向调参；另外做一个参数敏感性网格说明结论对参数的依赖。

输入为 paper_trading.build_paper_report 里的 strategies[].history.equity 和 benchmark.curve，
只依赖标准库 + pandas/numpy，不发起任何网络请求。
"""
from __future__ import annotations

import math
from typing import Any, Dict, List

import pandas as pd

LOOKBACK = 60
TOP_K = 3
REBALANCE_DAYS = 20
SWITCH_COST_BPS = 5.0
SCORE_WEIGHTS = {"ret": 0.40, "sharpe": 0.35, "mdd": 0.25}


def _metrics(ret: pd.Series) -> Dict[str, Any]:
    r = pd.Series(ret).dropna().astype(float)
    if len(r) == 0:
        return {"total_ret": 0.0, "ann_ret": 0.0, "max_dd": 0.0, "vol": 0.0, "sharpe": 0.0, "days": 0}
    nav = (1.0 + r).cumprod()
    total = float(nav.iloc[-1] - 1.0)
    days = int(len(r))
    ann = (1.0 + total) ** (252.0 / max(days, 1)) - 1.0 if total > -1.0 else -1.0
    std = float(r.std(ddof=0))
    vol = std * math.sqrt(252.0)
    sharpe = float(r.mean() / std * math.sqrt(252.0)) if std > 1e-12 else 0.0
    peak = nav.cummax()
    mdd = float((nav / peak - 1.0).min())
    return {
        "total_ret": round(total * 100.0, 2),
        "ann_ret": round(ann * 100.0, 2),
        "max_dd": round(mdd * 100.0, 2),
        "vol": round(vol * 100.0, 2),
        "sharpe": round(sharpe, 2),
        "days": days,
    }


def _score_candidates(navs: Dict[str, pd.Series], rets: Dict[str, pd.Series],
                      names: Dict[str, str], ids: List[str], t: int, lookback: int) -> pd.DataFrame:
    """只用 0..t 的历史数据给候选策略打分；返回按 score 降序的 DataFrame。"""
    rows = []
    for sid in ids:
        series = navs[sid].iloc[: t + 1]
        if len(series) <= lookback:
            continue
        ret_w = float(series.iloc[-1] / series.iloc[-1 - lookback] - 1.0)
        r = rets[sid].iloc[t - lookback + 1 : t + 1]
        std = float(r.std(ddof=0))
        vol = std * math.sqrt(252.0)
        sharpe = float(r.mean() / std * math.sqrt(252.0)) if std > 1e-12 else 0.0
        seg = series.iloc[-lookback - 1 :]
        mdd = float((seg / seg.cummax() - 1.0).min())
        rows.append({
            "id": sid,
            "name": names[sid],
            "ret": ret_w,
            "vol": vol,
            "sharpe": sharpe,
            "mdd": mdd,
        })
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    # 截面排名：收益 40% + 夏普 35% + 回撤控制 25%，排名越高分越高
    df["r_ret"] = df["ret"].rank(ascending=True)
    df["r_sharpe"] = df["sharpe"].rank(ascending=True)
    df["r_mdd"] = df["mdd"].rank(ascending=True)
    df["score"] = (
        SCORE_WEIGHTS["ret"] * df["r_ret"]
        + SCORE_WEIGHTS["sharpe"] * df["r_sharpe"]
        + SCORE_WEIGHTS["mdd"] * df["r_mdd"]
    )
    return df.sort_values(["score", "ret"], ascending=False)


def _pick_view(df: pd.DataFrame, k: int) -> List[Dict[str, Any]]:
    out = []
    for _, row in df.head(k).iterrows():
        out.append({
            "id": str(row["id"]),
            "name": str(row["name"]),
            "ret": round(float(row["ret"]) * 100.0, 2),
            "sharpe": round(float(row["sharpe"]), 2),
            "mdd": round(float(row["mdd"]) * 100.0, 2),
            "score": round(float(row["score"]), 2),
        })
    return out


def _run_selector(dates: List[str], rets: Dict[str, pd.Series], navs: Dict[str, pd.Series],
                  names: Dict[str, str], ids: List[str], k: int = TOP_K,
                  lookback: int = LOOKBACK, step: int = REBALANCE_DAYS,
                  cost_bps: float = SWITCH_COST_BPS):
    n = len(dates)
    weights = {sid: 0.0 for sid in ids}
    port_r = pd.Series(0.0, index=range(n), dtype=float)
    trades: List[Dict[str, Any]] = []
    for t in range(lookback, n - 1, step):
        df = _score_candidates(navs, rets, names, ids, t, lookback)
        chosen = [str(x) for x in df.head(k)["id"].tolist()]
        new_w = {sid: (1.0 / len(chosen) if sid in chosen else 0.0) for sid in ids}
        turnover = sum(abs(new_w[sid] - weights[sid]) for sid in ids)
        # turnover 为双边换手之和（卖 100% + 买 100% = 2.0），按单边切换成本折算避免双倍扣费
        cost = 0.5 * turnover * cost_bps / 10000.0
        # T 日收盘出切换信号 → T+1 开盘完成切换，切换当日承受换手摩擦，自 T+2 起享有新组合完整日收益（消除隔夜前视偏差）
        end = min(t + step, n - 1)
        if t + 1 <= end:
            port_r.iloc[t + 1] = sum(weights[sid] * float(rets[sid].iloc[t + 1]) for sid in ids) - cost
        for d in range(t + 2, end + 1):
            port_r.iloc[d] = sum(new_w[sid] * float(rets[sid].iloc[d]) for sid in ids)
        picks = _pick_view(df, k)
        trades.append({
            "date": dates[t],
            "picks": picks,
            "names": [p["name"] for p in picks],
            "turnover": round(float(turnover), 3),
            "cost_pct": round(cost * 100.0, 4),
            "hold_from": dates[t + 1],
            "hold_to": dates[end],
        })
        weights = new_w
    return port_r, trades


def _equal_returns(rets: Dict[str, pd.Series], ids: List[str]) -> pd.Series:
    return sum(rets[sid] for sid in ids) / max(len(ids), 1)


def _nav_curve(dates: List[str], ret: pd.Series, t0: int) -> List[Dict[str, float]]:
    nav = 1.0
    curve = [{"date": dates[t0], "nav": 1.0}]
    for d in range(t0 + 1, len(dates)):
        nav *= 1.0 + float(ret.iloc[d])
        curve.append({"date": dates[d], "nav": round(nav, 4)})
    return curve


def _portfolio_entry(pid: str, name: str, role: str, ret: pd.Series, dates: List[str],
                     t0: int, note: str = "", curve: bool = True) -> Dict[str, Any]:
    m = _metrics(ret.iloc[t0 + 1 :])
    out: Dict[str, Any] = {"id": pid, "name": name, "role": role, "note": note, **m}
    if curve:
        out["curve"] = _nav_curve(dates, ret, t0)
    return out


def build_selector_report(rep: Dict[str, Any]) -> Dict[str, Any]:
    """由 paper_trading 报告生成滚动样本外策略优选结果；失败时返回 ok=False 而不抛异常。"""
    try:
        strategies = rep.get("strategies") or []
        if len(strategies) < 4:
            return {"ok": False, "reason": "可用策略不足，无法做滚动优选"}

        # 用全部非空净值策略的共同交集日期作为公共日历，不再盲信 strategies[0]
        curve_date_sets = []
        for s in strategies:
            eq = (s.get("history") or {}).get("equity") or []
            ds = {str(x.get("date")) for x in eq if x.get("date") and float(x.get("nav") or 0) > 0}
            if len(ds) >= LOOKBACK + REBALANCE_DAYS and not s.get("bias_note"):
                curve_date_sets.append(ds)
        if curve_date_sets:
            dates = sorted(set.intersection(*curve_date_sets))
        else:
            first_curve = (strategies[0].get("history") or {}).get("equity") or []
            dates = [str(x.get("date")) for x in first_curve if x.get("date")]
        n = len(dates)
        if n < LOOKBACK + REBALANCE_DAYS:
            return {"ok": False, "reason": f"历史交易日仅 {n} 天，不足以做滚动样本外优选"}

        navs: Dict[str, pd.Series] = {}
        names: Dict[str, str] = {}
        excluded: List[Dict[str, str]] = []
        trusted: List[str] = []
        for s in strategies:
            sid = str(s.get("id") or "")
            eq = (s.get("history") or {}).get("equity") or []
            mp = {str(e.get("date")): float(e.get("nav") or 0.0) for e in eq}
            series = pd.Series([mp.get(d, float("nan")) for d in dates], index=dates, dtype=float)
            if series.isna().any() or (series <= 0).any():
                # 净值缺失的策略不参与择优
                excluded.append({"id": sid, "name": str(s.get("name") or sid), "reason": "历史净值不完整"})
                continue
            navs[sid] = series
            names[sid] = str(s.get("name") or sid)
            if s.get("bias_note"):
                excluded.append({"id": sid, "name": str(s.get("name") or sid), "reason": "含后视镜/幸存者偏差"})
            else:
                trusted.append(sid)

        all_ids = list(navs.keys())
        if len(trusted) < TOP_K:
            return {"ok": False, "reason": "无偏差策略不足 3 套，无法做可信池优选"}

        rets = {sid: navs[sid].pct_change().fillna(0.0) for sid in all_ids}
        bench_curve = (rep.get("benchmark") or {}).get("curve") or []
        bench_map = {str(e.get("date")): float(e.get("nav") or 0.0) for e in bench_curve}
        bench_nav = pd.Series([bench_map.get(d, float("nan")) for d in dates], index=dates, dtype=float)
        if bench_nav.isna().all() or (bench_nav <= 0).any():
            bench_rets = pd.Series(0.0, index=range(n), dtype=float)
        else:
            bench_rets = bench_nav.ffill().bfill().pct_change().fillna(0.0).reset_index(drop=True)

        t0 = LOOKBACK
        # 主方案：可信池 Top3，60日回看，20日调仓
        trusted_top3_r, trades = _run_selector(dates, rets, navs, names, trusted, TOP_K, LOOKBACK, REBALANCE_DAYS)
        trusted_top1_r, _ = _run_selector(dates, rets, navs, names, trusted, 1, LOOKBACK, REBALANCE_DAYS)
        all_top3_r, _ = _run_selector(dates, rets, navs, names, all_ids, TOP_K, LOOKBACK, REBALANCE_DAYS)
        equal_trusted_r = _equal_returns(rets, trusted).reset_index(drop=True)
        equal_all_r = _equal_returns(rets, all_ids).reset_index(drop=True)
        bench_r = pd.Series(bench_rets).reset_index(drop=True)

        # 事后冠军：用全期收益选出的单套策略（不可复制，只做反面对照）
        full_totals = {sid: float(navs[sid].iloc[-1] / navs[sid].iloc[0] - 1.0) for sid in all_ids}
        champ_id = max(full_totals, key=lambda x: full_totals[x])
        champ_ret = rets[champ_id].reset_index(drop=True)

        n_all, n_trusted = len(all_ids), len(trusted)
        n_biased = n_all - n_trusted
        portfolios: List[Dict[str, Any]] = [
            _portfolio_entry("trusted_top3", "滚动优选 · 可信池 Top3", "主方案", trusted_top3_r, dates, t0,
                             f"只用当时可见的过去{LOOKBACK}日净值排名，选前{TOP_K}等权，每{REBALANCE_DAYS}交易日调仓，换仓扣{SWITCH_COST_BPS}bp成本"),
            _portfolio_entry("trusted_top1", "滚动优选 · 可信池 Top1", "对照", trusted_top1_r, dates, t0,
                             "只买排名第1的策略；集中度高、波动更大"),
            _portfolio_entry("all_top3", f"滚动优选 · 全部 {n_all} 套中 Top3", "对照（偏乐观）", all_top3_r, dates, t0,
                             f"把 {n_biased} 套含后视镜/幸存者偏差的策略也放进候选，收益偏乐观，只展示不作为主方案"),
            _portfolio_entry("equal_trusted", f"等权持有 · 可信池 {n_trusted} 套", "对照", equal_trusted_r, dates, t0,
                             f"每天等权持有 {n_trusted} 套无偏差策略，不择时、不淘汰；作为滚动优选是否有效的基准"),
            _portfolio_entry("equal_all", f"等权持有 · 全部 {n_all} 套", "对照", equal_all_r, dates, t0,
                             f"每天等权持有全部 {n_all} 套有历史净值的策略（未扣再平衡费用）", False),
            _portfolio_entry("benchmark", "沪深300ETF", "基准", bench_r, dates, t0,
                             "持有沪深300ETF（510300），同期市场基准"),
            _portfolio_entry("hindsight_best", f"事后冠军 · {names.get(champ_id, champ_id)}", "不可复制",
                             champ_ret, dates, t0,
                             "用完整一年收益倒推出来的冠军，事先无法知道；其历史收益还受偏差影响，只用来提醒不要看后视镜", False),
        ]

        # 最新一次信号：用截至最新收盘的数据重新打分，给出下一周期候选
        fresh_trusted = _score_candidates(navs, rets, names, trusted, n - 1, LOOKBACK)
        fresh_all = _score_candidates(navs, rets, names, all_ids, n - 1, LOOKBACK)
        latest = {
            "signal_date": dates[-1],
            "lookback": LOOKBACK,
            "trusted_picks": _pick_view(fresh_trusted, TOP_K),
            "all_picks": _pick_view(fresh_all, TOP_K),
            "active_date": trades[-1]["date"] if trades else dates[0],
            "active_picks": trades[-1]["picks"] if trades else [],
            "next_rebalance_hint": f"按每 {REBALANCE_DAYS} 个交易日调仓，下一次检查约在 {REBALANCE_DAYS} 个交易日后",
        }

        # 参数敏感性：18 组常见组合，看看结论是不是只靠某一组幸运参数
        sens_rows = []
        for lb in (40, 60, 90):
            for k in (2, 3, 4):
                for step in (10, 20):
                    if lb + step >= n:
                        continue
                    pr, _ = _run_selector(dates, rets, navs, names, trusted, k, lb, step)
                    m = _metrics(pr.iloc[lb + 1 :])
                    eq_m = _metrics(equal_trusted_r.iloc[lb + 1 :])
                    sens_rows.append({
                        "lookback": lb, "topk": k, "step": step,
                        "total_ret": m["total_ret"], "max_dd": m["max_dd"], "sharpe": m["sharpe"],
                        "beat_equal": bool(m["total_ret"] > eq_m["total_ret"]),
                    })
        if sens_rows:
            sdf = pd.DataFrame(sens_rows)
            sensitivity = {
                "count": int(len(sdf)),
                "positive": int((sdf["total_ret"] > 0).sum()),
                "beat_equal": int(sdf["beat_equal"].sum()),
                "median_ret": round(float(sdf["total_ret"].median()), 2),
                "median_mdd": round(float(sdf["max_dd"].median()), 2),
                "rows": sens_rows,
            }
        else:
            sensitivity = {"count": 0, "positive": 0, "beat_equal": 0, "median_ret": 0.0, "median_mdd": 0.0, "rows": []}

        oos_days = int(n - 1 - t0)
        oos_months = round(oos_days / 21.0, 1)
        sens_positive = int(sensitivity.get("positive") or 0)
        sens_beat_equal = int(sensitivity.get("beat_equal") or 0)
        sens_count = int(sensitivity.get("count") or 0)
        main = next(p for p in portfolios if p["id"] == "trusted_top3")
        notes = [
            f"规则固定：过去{LOOKBACK}个交易日按“收益40% + 夏普35% + 回撤控制25%”的截面排名，选前{TOP_K}等权持有，每{REBALANCE_DAYS}个交易日调仓；不使用未来数据，也不拿全期收益反推参数。",
            f"主方案只在 {n_trusted} 套没有后视镜/幸存者偏差且有完整历史净值的策略里选；其余 {len(excluded)} 套（含仅前向、历史净值不完整或含快照偏差）被剔除出可信池，避免偏差策略靠虚高历史曲线长期占据第一名。",
            f"换仓按单边{SWITCH_COST_BPS}bp扣成本；各策略内部买卖已各自扣过佣金、印花税、过户费和滑点，这里只额外计策略之间的切换成本。",
            f"样本外区间只有 {oos_days} 个交易日（约 {oos_months} 个月），且只覆盖一段市场行情；滚动优选本质是跟随近期强势风格，风格切换时可能连续跑输等权。",
            f"{sens_count}组参数敏感性中有 {sens_positive} 组为正、{sens_beat_equal} 组跑赢等权；敏感性网格也提示参数有影响，不能把主方案当成必然最优。",
            "页面上的“最新信号”是截至最新收盘用同一套规则算出的下一周期候选，不是保证赚钱的推荐；历史回测和模拟结果均不构成投资建议。",
        ]

        return {
            "ok": True,
            "asof": dates[-1],
            "oos_start": dates[t0],
            "oos_end": dates[-1],
            "oos_days": int(n - 1 - t0),
            "method": {
                "lookback": LOOKBACK, "top_k": TOP_K, "rebalance_days": REBALANCE_DAYS,
                "switch_cost_bps": SWITCH_COST_BPS, "score_weights": dict(SCORE_WEIGHTS),
            },
            "pool_trusted": [{"id": sid, "name": names[sid]} for sid in trusted],
            "pool_excluded": excluded,
            "portfolios": portfolios,
            "main_id": "trusted_top3",
            "rebalances": trades,
            "latest": latest,
            "sensitivity": sensitivity,
            "notes": notes,
        }
    except Exception as exc:
        return {"ok": False, "reason": f"{type(exc).__name__}: {exc}"}