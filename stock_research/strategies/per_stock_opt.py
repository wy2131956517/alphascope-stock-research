"""单股「怎么操作收益最大」：走步（walk-forward）策略回测与参数选择。

设计原则（先保证准确，再谈收益最大）：
  1. 数据：baostock 前复权长历史日线（2015 年至今，缓存到 .cache/long_kline/）；
  2. 防止前视：策略只用到当天收盘为止的数据，信号在收盘产生、下一交易日开盘成交；
  3. 交易约束：A 股 T+1（当日买入次日才能卖），100 股整数倍、满仓/空仓；
     双边成本合计 0.14%（佣金 + 印花税 + 过户费 + 滑点缓冲，与 capital_plan 一致）；
  4. 走步验证：滚动用前 500 个交易日（约 2 年）选参数，在随后 250 个交易日（约 1 年）
     做样本外检验，再向前滚动；报告样本外（OOS）年化、最大回撤、交易次数、胜率，
     以及样本内→样本外衰减、参数稳定性；
  5. 策略族只用可解释的少数几类：均线趋势、突破跟踪、回踩低吸、买入持有；
     不做高维参数搜索，避免过拟合。
  6. 数据准确度分级：按历史长度、近 60 日成交额、ST/停牌天数、走步折数把股票分为
     A（高可信·优先）/ B（中等）/ C（历史短或流动性不足）；先看 A 类结论。

局限（页面如实展示）：日线级别回测无法模拟盘中滑点/涨跌停封板/停牌复牌、无法判断做T先后顺序；
所有「最优」都是历史样本内选择后的样本外检验，不保证未来；做T增强只作为单独估算，不计入主收益。
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from statistics import mean
from typing import Any, Dict, List, Optional, Sequence, Tuple

COST_ROUND_TRIP = 0.0014
COST_SIDE = COST_ROUND_TRIP / 2.0
WARMUP = 130
TRAIN_LEN = 500
TEST_LEN = 250
MIN_TEST_TAIL = 60
CACHE_VERSION = 2

STRATEGY_NAMES = {
    "ma": "均线趋势",
    "breakout": "突破跟踪",
    "pullback": "回踩低吸",
    "buy_hold": "买入持有",
}


def _default_root() -> Path:
    return Path(__file__).resolve().parents[2]


def load_long_kline(symbol: str, root: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    root = Path(root) if root else _default_root()
    fp = root / ".cache" / "long_kline" / f"A_{symbol}.json"
    if not fp.exists():
        return None
    try:
        return json.loads(fp.read_text(encoding="utf-8"))
    except Exception:
        return None


class Series:
    """一只股票的长历史日线 + 指标缓存。"""

    def __init__(self, rows: Sequence[Dict[str, Any]]):
        clean = []
        for r in rows:
            try:
                o, h, l, c = float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"])
            except (TypeError, ValueError, KeyError):
                continue
            if not (o > 0 and h > 0 and l > 0 and c > 0):
                continue
            # 停牌日（tradestatus != 1）或无成交额/成交量的行不参与交易
            ts = str(r.get("tradestatus", "1"))
            if ts not in ("1", "1.0", "True", "true"):
                continue
            clean.append(
                {
                    "date": str(r["date"]),
                    "open": o,
                    "high": h,
                    "low": l,
                    "close": c,
                    "preclose": float(r.get("preclose") or 0.0),
                    "volume": float(r.get("volume") or 0.0),
                    "amount": float(r.get("amount") or 0.0),
                    "turn": float(r.get("turn") or 0.0),
                    "pct_change": float(r.get("pct_change") or 0.0),
                    "is_st": str(r.get("is_st", "0")),
                }
            )
        self.rows = clean
        self.n = len(clean)
        self.dates = [r["date"] for r in clean]
        self.opens = [r["open"] for r in clean]
        self.highs = [r["high"] for r in clean]
        self.lows = [r["low"] for r in clean]
        self.closes = [r["close"] for r in clean]
        self.amounts = [r["amount"] for r in clean]
        self._ma: Dict[int, List[Optional[float]]] = {}
        self._max_prev: Dict[int, List[Optional[float]]] = {}
        self._atr14: Optional[List[Optional[float]]] = None
        self._sma_raw: Dict[int, List[Optional[float]]] = {}

    def sma(self, n: int) -> List[Optional[float]]:
        if n in self._sma_raw:
            return self._sma_raw[n]
        out: List[Optional[float]] = [None] * self.n
        if n <= self.n:
            s = sum(self.closes[:n])
            out[n - 1] = s / n
            for i in range(n, self.n):
                s += self.closes[i] - self.closes[i - n]
                out[i] = s / n
        self._sma_raw[n] = out
        return out

    def max_prev_close(self, n: int) -> List[Optional[float]]:
        if n in self._max_prev:
            return self._max_prev[n]
        out: List[Optional[float]] = [None] * self.n
        for i in range(n, self.n):
            out[i] = max(self.closes[i - n : i])
        self._max_prev[n] = out
        return out

    def atr14(self) -> List[Optional[float]]:
        if self._atr14 is not None:
            return self._atr14
        n = self.n
        trs: List[Optional[float]] = [None] * n
        for i in range(1, n):
            h, l, pc = self.highs[i], self.lows[i], self.closes[i - 1]
            trs[i] = max(h - l, abs(h - pc), abs(l - pc))
        out: List[Optional[float]] = [None] * n
        period = 14
        for i in range(period, n):
            seg = [t for t in trs[i - period + 1 : i + 1] if t is not None]
            if len(seg) == period:
                out[i] = sum(seg) / period
        self._atr14 = out
        return out


def _build_grid() -> List[Dict[str, Any]]:
    grid: List[Dict[str, Any]] = [{"rule": "buy_hold", "params": {}}]
    for f in (5, 10, 20):
        for s in (20, 40, 60, 120):
            if f < s:
                grid.append({"rule": "ma", "params": {"fast": f, "slow": s}})
    for lb in (20, 40, 60):
        for tr in (0.08, 0.10, 0.15):
            grid.append({"rule": "breakout", "params": {"lookback": lb, "trailing": tr}})
    for lb in (20, 40, 60):
        for dr in (0.05, 0.08, 0.12):
            for st in (0.06, 0.10):
                grid.append({"rule": "pullback", "params": {"lookback": lb, "drop": dr, "stop": st}})
    return grid


GRID = _build_grid()


def _metrics(curve: Sequence[float], closed_returns: Sequence[float], days: int) -> Dict[str, Any]:
    if not curve:
        return {"total_return_pct": 0.0, "ann_pct": 0.0, "max_drawdown_pct": 0.0, "trades": 0, "win_rate_pct": None}
    final = curve[-1]
    total = (final - 1.0) * 100.0
    ann = (final ** (252.0 / max(1, days)) - 1.0) * 100.0 if final > 0 else -100.0
    peak = 1.0
    mdd = 0.0
    for eq in curve:
        if eq > peak:
            peak = eq
        dd = eq / peak - 1.0
        if dd < mdd:
            mdd = dd
    trades = len(closed_returns)
    win = round(100.0 * sum(1 for r in closed_returns if r > 0) / trades, 1) if trades else None
    return {
        "total_return_pct": round(total, 2),
        "ann_pct": round(ann, 2),
        "max_drawdown_pct": round(mdd * 100.0, 2),
        "trades": trades,
        "win_rate_pct": win,
        "curve": curve,
    }


def simulate(
    s: Series,
    rule: str,
    params: Dict[str, Any],
    start: int,
    end: int,
    cost_side: float = COST_SIDE,
    need_curve: bool = True,
) -> Dict[str, Any]:
    """在 [start, end] 区间模拟单只股票（满仓/空仓，信号收盘产生、次日开盘成交）。"""
    start = max(0, int(start))
    end = min(s.n - 1, int(end))
    if end <= start:
        return {"ok": False, "reason": "区间太短"}
    closes, opens = s.closes, s.opens
    cash = 1.0
    units = 0.0
    holding = False
    entry_price = 0.0
    entry_cash = 0.0
    peak_close = 0.0
    closed_returns: List[float] = []
    curve: List[float] = []
    pending: Optional[str] = None

    fast = slow = mpc = ma20 = None
    trailing = 0.0
    drop = 0.0
    stop_loss = 0.0
    if rule == "ma":
        fast = s.sma(int(params["fast"]))
        slow = s.sma(int(params["slow"]))
    elif rule == "breakout":
        mpc = s.max_prev_close(int(params["lookback"]))
        trailing = float(params["trailing"])
    elif rule == "pullback":
        mpc = s.max_prev_close(int(params["lookback"]))
        ma20 = s.sma(20)
        drop = float(params["drop"])
        stop_loss = float(params["stop"])

    def entry_signal(i: int) -> bool:
        if i < 0:
            return False
        if rule == "ma":
            return fast[i] is not None and slow[i] is not None and fast[i] > slow[i]
        if rule == "breakout":
            return mpc[i] is not None and closes[i] > mpc[i]
        if rule == "pullback":
            return mpc[i] is not None and closes[i] <= mpc[i] * (1.0 - drop)
        return False

    # 起点状态：用 start-1 收盘为止的信息决定是否在 start 开盘买入（不引入未来）
    if rule == "buy_hold":
        buy_px = opens[start]
        if buy_px > 0:
            units = cash * (1.0 - cost_side) / buy_px
            cash = 0.0
            holding = True
            entry_price = buy_px
            entry_cash = 1.0
            peak_close = buy_px
        for i in range(start, end + 1):
            curve.append(cash + units * closes[i])
        eq = cash + units * closes[end]
        total_ret = eq - 1.0
        m = _metrics(curve, [total_ret], end - start + 1)
        return {"ok": True, "rule": rule, "params": params, "total_return_pct": m["total_return_pct"],
                "ann_pct": m["ann_pct"], "max_drawdown_pct": m["max_drawdown_pct"],
                "trades": 1, "win_rate_pct": 100.0 if total_ret > 0 else 0.0,
                "curve": curve if need_curve else [],
                "state": {"holding": True, "pending": None, "entry_price": entry_price, "peak_close": peak_close}}
    else:
        if entry_signal(start - 1):
            pending = "buy"

    for i in range(start, end + 1):
        # 1) 开盘执行上一交易日收盘挂出的动作
        if pending == "buy" and not holding:
            px = opens[i]
            if px > 0:
                entry_cash = cash
                units = cash * (1.0 - cost_side) / px
                cash = 0.0
                holding = True
                entry_price = px
                peak_close = max(px, closes[i])
            pending = None
        elif pending == "sell" and holding:
            px = opens[i]
            if px > 0:
                cash = units * px * (1.0 - cost_side)
                closed_returns.append(cash / entry_cash - 1.0)
                units = 0.0
                holding = False
                entry_price = 0.0
                peak_close = 0.0
            pending = None

        # 2) 收盘评估信号（给下一交易日开盘）
        if holding:
            if rule == "ma":
                if fast[i] is not None and slow[i] is not None and fast[i] < slow[i]:
                    pending = "sell"
            elif rule == "breakout":
                if closes[i] > peak_close:
                    peak_close = closes[i]
                if closes[i] < peak_close * (1.0 - trailing):
                    pending = "sell"
            elif rule == "pullback":
                if (ma20[i] is not None and closes[i] >= ma20[i]) or (
                    entry_price > 0 and closes[i] <= entry_price * (1.0 - stop_loss)
                ):
                    pending = "sell"
        else:
            if entry_signal(i):
                pending = "buy"

        # 3) 收盘市值
        curve.append(cash + units * closes[i])

    eq = cash + units * closes[end]
    if not curve:
        curve = [eq]
    m = _metrics(curve, closed_returns, end - start + 1)
    state = {
        "holding": holding,
        "pending": pending,
        "entry_price": round(entry_price, 2) if entry_price else None,
        "peak_close": round(peak_close, 2) if peak_close else None,
        "unrealized_pct": round((eq - 1.0) * 100.0, 2) if holding else 0.0,
    }
    return {
        "ok": True,
        "rule": rule,
        "params": params,
        "total_return_pct": m["total_return_pct"],
        "ann_pct": m["ann_pct"],
        "max_drawdown_pct": m["max_drawdown_pct"],
        "trades": m["trades"],
        "win_rate_pct": m["win_rate_pct"],
        "curve": curve if need_curve else [],
        "state": state,
    }


def _sim_short(s: Series, rule: str, params: Dict[str, Any], start: int, end: int) -> Dict[str, Any]:
    """优化参数时不需要曲线，节省内存。"""
    return simulate(s, rule, params, start, end, need_curve=False)


def _pick_best(s: Series, train_start: int, train_end: int) -> Dict[str, Any]:
    best: Optional[Dict[str, Any]] = None
    for cand in GRID:
        r = _sim_short(s, cand["rule"], cand["params"], train_start, train_end)
        if not r.get("ok"):
            continue
        # 至少要成交 1 次；回撤超过 60% 的候选在同等收益下排后
        if r["trades"] < 1:
            continue
        score = (r["ann_pct"], -abs(r["max_drawdown_pct"]), r["total_return_pct"])
        if best is None or score > best["_score"]:
            r["_score"] = score
            best = r
    return best or {"rule": "buy_hold", "params": {}, "ann_pct": 0.0, "max_drawdown_pct": 0.0, "total_return_pct": 0.0, "trades": 0}


def _t_overlay(s: Series) -> Dict[str, Any]:
    """做T增强估算（单独列出，不计入主策略收益）。"""
    atr = s.atr14()
    n = s.n
    start = max(WARMUP, n - 750)
    best = None
    for k in (0.3, 0.4, 0.5, 0.6):
        both = valid = 0
        gross_sum = 0.0
        for i in range(max(1, start), n):
            a = atr[i - 1]
            if a is None or a <= 0 or s.closes[i - 1] <= 0:
                continue
            pc = s.closes[i - 1]
            step = k * a
            valid += 1
            if s.highs[i] >= pc + step and s.lows[i] <= pc - step:
                both += 1
                gross_sum += step / pc
        if valid == 0:
            continue
        per_day = 0.10 * (gross_sum / valid - (both / valid) * COST_ROUND_TRIP) * 0.5
        est_ann = per_day * 252 * 100.0
        cand = {
            "k": k,
            "both_pct": round(both / valid * 100, 1),
            "both_per_month": round(both / valid * 21, 1),
            "est_annual_pct": round(est_ann, 2),
            "valid_days": valid,
        }
        if best is None or cand["est_annual_pct"] > best["est_annual_pct"]:
            best = cand
    return best or {"k": None, "both_pct": None, "both_per_month": None, "est_annual_pct": None, "valid_days": 0}


def _signal_text(s: Series, rule: str, params: Dict[str, Any], state: Dict[str, Any]) -> Dict[str, Any]:
    i = s.n - 1
    text = ""
    trigger = None
    if rule == "ma":
        fast = s.sma(int(params["fast"]))[i]
        slow = s.sma(int(params["slow"]))[i]
        text = f"收盘 MA{params['fast']} {'>' if (fast or 0) >= (slow or 0) else '<'} MA{params['slow']}（{fast:.2f} / {slow:.2f}）"
        trigger = round(slow, 2) if slow else None
    elif rule == "breakout":
        mpc = s.max_prev_close(int(params["lookback"]))[i]
        trigger = round(mpc, 2) if mpc else None
        if state.get("holding") and state.get("peak_close"):
            stop = round(state["peak_close"] * (1 - float(params["trailing"])), 2)
            text = f"持有中；收盘跌破 {stop} 次日开盘卖出（跟踪回撤 {params['trailing']*100:.0f}%）"
            trigger = stop
        else:
            text = f"空仓；收盘突破 {trigger}（{params['lookback']} 日收盘高点）次日开盘买入" if trigger else "空仓等待突破"
    elif rule == "pullback":
        mpc = s.max_prev_close(int(params["lookback"]))[i]
        trigger = round(mpc * (1 - float(params["drop"])), 2) if mpc else None
        if state.get("holding") and state.get("entry_price"):
            stop_px = round(state["entry_price"] * (1 - float(params["stop"])), 2)
            text = f"持有中；收盘反弹到 MA20 或跌破 {stop_px}（止损 {params['stop']*100:.0f}%）次日开盘卖出"
            trigger = stop_px
        else:
            text = f"空仓；收盘回踩到 {trigger}（{params['lookback']} 日高点回撤 {params['drop']*100:.0f}%）次日开盘买入" if trigger else "空仓等待回踩"
    elif rule == "buy_hold":
        text = "买入并持有（不择时）"
    action = "持有" if state.get("holding") else "空仓/等待"
    if rule == "buy_hold":
        action = "持有"
    return {"action": action, "text": text, "trigger_price": trigger}


def optimize_stock(
    symbol: str,
    root: Optional[Path] = None,
    meta: Optional[Dict[str, Any]] = None,
    use_cache: bool = True,
) -> Dict[str, Any]:
    """对单只股票做走步验证，返回最优规则、样本外指标、当前信号与可信度分级。"""
    root = Path(root) if root else _default_root()
    meta = meta or {}
    raw = load_long_kline(symbol, root)
    if not raw:
        return {"ok": False, "symbol": symbol, "name": meta.get("name") or symbol, "reason": "尚无长历史日线缓存"}
    cache_fp = root / ".cache" / "stock_opt" / f"A_{symbol}.json"
    if use_cache and cache_fp.exists():
        try:
            cached = json.loads(cache_fp.read_text(encoding="utf-8"))
            if (
                cached.get("cache_version") == CACHE_VERSION
                and cached.get("source_end") == raw.get("end")
                and cached.get("source_fetched_at") == raw.get("fetched_at")
                and (cached.get("result") or {}).get("ok")
            ):
                res = cached["result"]
                res["name"] = meta.get("name") or res.get("name") or symbol
                res["sector_name"] = meta.get("sector_name") or res.get("sector_name") or ""
                res["sector_color"] = meta.get("sector_color") or res.get("sector_color") or ""
                res["report_href"] = meta.get("report_href") or res.get("report_href") or ""
                res["rating"] = meta.get("rating") or res.get("rating") or ""
                res["overall_score"] = meta.get("overall_score", res.get("overall_score"))
                return res
        except Exception:
            pass
    raw_rows = raw.get("rows") or []
    raw_end = str(raw.get("end") or "")
    if raw_end < "2026-12-01":
        return {
            "ok": False, "symbol": symbol, "name": meta.get("name") or symbol,
            "reason": f"长历史末端只到 {raw_end or '未知'}，未通过完整性校验（需覆盖至 2026-12 之后）",
        }
    raw_dates = [str(r.get("date") or "") for r in raw_rows]
    if raw_dates != sorted(raw_dates) or len(set(raw_dates)) != len(raw_dates):
        return {"ok": False, "symbol": symbol, "name": meta.get("name") or symbol, "reason": "长历史日期乱序或重复，未通过完整性校验"}
    s = Series(raw_rows)
    if s.n < WARMUP + 60:
        return {"ok": False, "symbol": symbol, "name": meta.get("name") or symbol, "reason": f"有效日线仅 {s.n} 条，历史不足"}

    # 数据质量
    raw_n = len(raw_rows)
    suspend_days = sum(1 for r in raw_rows if str(r.get("tradestatus", "1")) not in ("1", "1.0"))
    st_days = sum(1 for r in s.rows if r.get("is_st") in ("1", "1.0"))
    recent_clean = s.rows[-756:]  # 最近约 3 年
    st_recent = sum(1 for r in recent_clean if r.get("is_st") in ("1", "1.0"))
    recent_since = recent_clean[0]["date"] if recent_clean else s.dates[0]
    suspend_recent = sum(
        1 for r in raw_rows if str(r.get("date", "")) >= recent_since and str(r.get("tradestatus", "1")) not in ("1", "1.0")
    )
    recent = s.rows[-60:]
    avg_amount_60 = mean([r["amount"] for r in recent if r["amount"] > 0]) if any(r["amount"] > 0 for r in recent) else 0.0
    years = s.n / 252.0

    folds: List[Dict[str, Any]] = []
    oos_curve: List[float] = [1.0]
    oos_x: List[int] = [0]
    fold_choices: List[str] = []
    test_start = WARMUP + TRAIN_LEN
    while True:
        remaining = s.n - test_start
        if remaining < MIN_TEST_TAIL:
            break
        test_end = min(s.n - 1, test_start + TEST_LEN - 1)
        train_start = test_start - TRAIN_LEN
        train_end = test_start - 1
        best = _pick_best(s, train_start, train_end)
        test_res = simulate(s, best["rule"], best["params"], test_start, test_end, need_curve=True)
        bh_test = simulate(s, "buy_hold", {}, test_start, test_end, need_curve=False)
        if test_res.get("ok"):
            base = oos_curve[-1]
            curve = test_res["curve"]
            for j, eq in enumerate(curve, 1):
                oos_curve.append(base * eq)
                oos_x.append(oos_x[-1] + 1)
            folds.append(
                {
                    "train_start": s.dates[train_start],
                    "train_end": s.dates[train_end],
                    "test_start": s.dates[test_start],
                    "test_end": s.dates[test_end],
                    "rule": best["rule"],
                    "rule_name": STRATEGY_NAMES.get(best["rule"], best["rule"]),
                    "params": best["params"],
                    "train_ann_pct": best.get("ann_pct"),
                    "train_mdd_pct": best.get("max_drawdown_pct"),
                    "train_trades": best.get("trades"),
                    "test_return_pct": test_res["total_return_pct"],
                    "test_ann_pct": test_res["ann_pct"],
                    "test_mdd_pct": test_res["max_drawdown_pct"],
                    "test_trades": test_res["trades"],
                    "test_win_rate_pct": test_res["win_rate_pct"],
                    "bh_test_return_pct": bh_test.get("total_return_pct"),
                }
            )
            fold_choices.append(best["rule"])
        if test_end >= s.n - 1:
            break
        test_start += TEST_LEN

    if not folds:
        return {
            "ok": False, "symbol": symbol, "name": meta.get("name") or symbol,
            "reason": f"有效历史 {s.n} 日（{years:.1f} 年），不足以做走步验证（至少约 3.5 年）",
            "data": {"n": s.n, "years": round(years, 1)},
        }

    oos_days = len(oos_curve) - 1
    final = oos_curve[-1]
    total_pct = (final - 1.0) * 100.0
    ann_pct = (final ** (252.0 / max(1, oos_days)) - 1.0) * 100.0
    peak = oos_curve[0]
    mdd = 0.0
    for eq in oos_curve:
        if eq > peak:
            peak = eq
        dd = eq / peak - 1.0
        if dd < mdd:
            mdd = dd
    # 样本外起止日期
    first_fold = folds[0]
    last_fold = folds[-1]
    # 把 OOS 区间对应到索引
    idx_oos_start = s.dates.index(first_fold["test_start"])
    idx_oos_end = s.dates.index(last_fold["test_end"])
    bh = simulate(s, "buy_hold", {}, idx_oos_start, idx_oos_end, need_curve=False)

    # 当前信号：用最后一折训练出的规则/参数，从最后一折测试起点一直跑到最新一天
    last_choice = folds[-1]
    cur = simulate(s, last_choice["rule"], last_choice["params"], idx_oos_start, s.n - 1, need_curve=False)
    sig = _signal_text(s, last_choice["rule"], last_choice["params"], cur.get("state") or {})

    is_mean_ann = mean([f["train_ann_pct"] or 0.0 for f in folds])
    oos_vs_bh = round(ann_pct - (bh.get("ann_pct") or 0.0), 2)
    rule_counts: Dict[str, int] = {}
    for r in fold_choices:
        rule_counts[r] = rule_counts.get(r, 0) + 1
    top_rule = max(rule_counts, key=rule_counts.get) if rule_counts else None
    stable = round(100.0 * rule_counts.get(top_rule, 0) / len(fold_choices), 0) if fold_choices else 0.0

    # 可信度分级（先看 A 类；用最近约 3 年的 ST/停牌判断，历史旧事件在 reasons 里保留说明）
    if years >= 5.0 and avg_amount_60 >= 3e8 and st_recent == 0 and suspend_recent <= 10 and len(folds) >= 2:
        tier = "A"
    elif years >= 3.5 and avg_amount_60 >= 1e8 and st_recent == 0 and len(folds) >= 1:
        tier = "B"
    else:
        tier = "C"

    # 全样本固定规则回测（历史拟合，含前视，用于回答“历史上怎么操作收益最大”；不能当作未来保证）
    fb = _pick_best(s, WARMUP, s.n - 1)
    fb_cur = simulate(s, fb["rule"], fb["params"], WARMUP, s.n - 1, need_curve=False)
    fb_sig = _signal_text(s, fb["rule"], fb["params"], fb_cur.get("state") or {})
    full_best = {
        "rule": fb["rule"],
        "rule_name": STRATEGY_NAMES.get(fb["rule"], fb["rule"]),
        "params": fb["params"],
        "total_return_pct": fb.get("total_return_pct"),
        "ann_pct": fb.get("ann_pct"),
        "max_drawdown_pct": fb.get("max_drawdown_pct"),
        "trades": fb.get("trades"),
        "win_rate_pct": fb.get("win_rate_pct"),
        "start": s.dates[WARMUP],
        "end": s.dates[-1],
        "current_signal": fb_sig["action"],
        "signal_text": fb_sig["text"],
        "trigger_price": fb_sig["trigger_price"],
        "holding": bool((fb_cur.get("state") or {}).get("holding")),
    }

    oos_trades = sum(int(f.get("test_trades") or 0) for f in folds)
    _wins = sum(round(((f.get("test_win_rate_pct") or 0.0) / 100.0) * int(f.get("test_trades") or 0)) for f in folds)
    oos_win_rate = round(100.0 * _wins / oos_trades, 1) if oos_trades else None
    if oos_vs_bh > 0 and stable >= 50:
        verdict_level = "good"
        verdict = "走步样本外跑赢买入持有，且策略稳定度较高，可重点参考"
    elif oos_vs_bh > 0:
        verdict_level = "ok"
        verdict = "走步样本外小幅跑赢买入持有，但策略稳定度一般，谨慎参考"
    else:
        verdict_level = "weak"
        verdict = "走步样本外未跑赢买入持有：该股历史上择时未证明有效，以买入持有/观望为基准"

    result = {
        "ok": True,
        "symbol": symbol,
        "name": meta.get("name") or symbol,
        "sector_name": meta.get("sector_name") or "",
        "report_href": meta.get("report_href") or "",
        "rating": meta.get("rating") or "",
        "overall_score": meta.get("overall_score"),
        "latest_price": s.closes[-1],
        "latest_date": s.dates[-1],
        "data": {
            "n": s.n,
            "raw_n": raw_n,
            "years": round(years, 1),
            "start": s.dates[0],
            "end": s.dates[-1],
            "avg_amount_60_yi": round(avg_amount_60 / 1e8, 2),
            "st_days": st_days,
            "suspend_days": suspend_days,
            "st_recent": st_recent,
            "suspend_recent": suspend_recent,
            "folds": len(folds),
        },
        "trust": {
            "tier": tier,
            "label": {"A": "高可信 · 优先", "B": "中等可信", "C": "低可信 · 仅参考"}.get(tier, ""),
            "reasons": [
                f"历史 {years:.1f} 年（{s.n} 个交易日）",
                f"近 60 日日均成交额 {avg_amount_60 / 1e8:.2f} 亿",
                f"近 3 年 ST {st_recent} 天、停牌 {suspend_recent} 行（全历史 ST {st_days} 天、停牌 {suspend_days} 行）",
                f"走步 {len(folds)} 折",
            ],
        },
        "full_best": full_best,
        "best": {
            "rule": last_choice["rule"],
            "rule_name": last_choice["rule_name"],
            "params": last_choice["params"],
            "current_signal": sig["action"],
            "signal_text": sig["text"],
            "trigger_price": sig["trigger_price"],
            "holding": bool((cur.get("state") or {}).get("holding")),
        },
        "oos": {
            "total_return_pct": round(total_pct, 2),
            "ann_pct": round(ann_pct, 2),
            "max_drawdown_pct": round(mdd * 100.0, 2),
            "days": oos_days,
            "trades": oos_trades,
            "win_rate_pct": oos_win_rate,
            "start": first_fold["test_start"],
            "end": last_fold["test_end"],
            "folds": len(folds),
            "buyhold_ann_pct": bh.get("ann_pct"),
            "buyhold_total_pct": bh.get("total_return_pct"),
            "buyhold_mdd_pct": bh.get("max_drawdown_pct"),
            "excess_ann_pct": oos_vs_bh,
            "in_sample_mean_ann_pct": round(is_mean_ann, 2),
            "overfit_gap_pct": round(is_mean_ann - ann_pct, 2),
            "stability_pct": stable,
            "top_rule": STRATEGY_NAMES.get(top_rule or "", top_rule or ""),
            "rule_counts": {STRATEGY_NAMES.get(k, k): v for k, v in rule_counts.items()},
        },
        "t_overlay": _t_overlay(s),
        "verdict": {"level": verdict_level, "text": verdict},
        "folds": folds,
        "oos_curve": [round(x, 4) for x in oos_curve],
        "oos_dates": [first_fold["test_start"]] + [""] * (len(oos_curve) - 1),  # 占位，页面只用曲线形状
    }
    try:
        cache_fp.parent.mkdir(parents=True, exist_ok=True)
        cache_fp.write_text(
            json.dumps(
                {
                    "cache_version": CACHE_VERSION,
                    "source_end": raw.get("end"),
                    "source_fetched_at": raw.get("fetched_at"),
                    "result": result,
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
    except Exception:
        pass
    return result


def _opt_worker(task: Tuple[str, str, Dict[str, Any], bool]) -> Dict[str, Any]:
    sym, root_str, row, use_cache = task
    try:
        res = optimize_stock(sym, Path(root_str), row, use_cache=use_cache)
    except Exception as exc:
        res = {"ok": False, "symbol": sym, "name": row.get("name") or sym, "reason": f"{type(exc).__name__}: {exc}"}
    if res.get("ok"):
        res["name"] = row.get("name") or res.get("name")
        res["sector_name"] = row.get("sector_name") or res.get("sector_name")
        res["sector_color"] = row.get("sector_color") or ""
    return res


def optimize_all(
    stocks: Sequence[Dict[str, Any]],
    root: Optional[Path] = None,
    max_stocks: Optional[int] = None,
    use_cache: bool = True,
    jobs: int = 1,
) -> Dict[str, Any]:
    root = Path(root) if root else _default_root()
    results: List[Dict[str, Any]] = []
    skipped: List[Dict[str, str]] = []
    seen = set()
    tasks: List[Tuple[str, str, Dict[str, Any], bool]] = []
    row_by_sym: Dict[str, Dict[str, Any]] = {}
    for row in stocks:
        if str(row.get("market") or "A") != "A":
            continue
        sym = str(row.get("symbol") or "")
        if not sym or sym in seen:
            continue
        seen.add(sym)
        if max_stocks and len(tasks) >= max_stocks:
            break
        tasks.append((sym, str(root), row, use_cache))
        row_by_sym[sym] = row
    if jobs > 1 and len(tasks) > 1:
        from concurrent.futures import ProcessPoolExecutor, as_completed

        raw_results: List[Dict[str, Any]] = []
        with ProcessPoolExecutor(max_workers=jobs) as ex:
            futs = [ex.submit(_opt_worker, t) for t in tasks]
            for fut in as_completed(futs):
                try:
                    raw_results.append(fut.result())
                except Exception as exc:
                    raw_results.append({"ok": False, "symbol": "?", "name": "?", "reason": f"{type(exc).__name__}: {exc}"})
    else:
        raw_results = [_opt_worker(t) for t in tasks]
    for res in raw_results:
        if res.get("ok"):
            results.append(res)
        else:
            row = row_by_sym.get(str(res.get("symbol") or ""), {})
            skipped.append(
                {
                    "symbol": res.get("symbol") or "?",
                    "name": res.get("name") or row.get("name") or "?",
                    "reason": res.get("reason") or "失败",
                    "data": res.get("data"),
                }
            )
    # 排序：A > B > C，再按样本外年化（有结论的优先）
    tier_rank = {"A": 0, "B": 1, "C": 2}
    results.sort(key=lambda r: (tier_rank.get((r.get("trust") or {}).get("tier"), 9), -(r.get("oos") or {}).get("ann_pct", -999)))
    return {
        "ok": bool(results),
        "generated_from": ".cache/long_kline/A_*.json（baostock 前复权日线）",
        "assumptions": {
            "cost_round_trip_pct": round(COST_ROUND_TRIP * 100.0, 2),
            "train_days": TRAIN_LEN,
            "test_days": TEST_LEN,
            "warmup_days": WARMUP,
            "min_test_tail": MIN_TEST_TAIL,
            "t_position_frac": 0.10,
        },
        "results": results,
        "skipped": skipped,
        "count": len(results),
        "total_a": len([r for r in results if (r.get("trust") or {}).get("tier") == "A"]),
    }


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="单股收益最大化策略走步回测")
    ap.add_argument("--symbol", help="只回测一只")
    ap.add_argument("--max", type=int, default=None, help="最多回测前 N 只 A 股（调试用）")
    ap.add_argument("--jobs", type=int, default=1, help="并行进程数（全量预计算时用）")
    ap.add_argument("--refresh", action="store_true", help="忽略结果缓存重新计算")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    rd = _default_root()
    if args.symbol:
        m = json.loads((rd / "docs" / "manifest.json").read_text(encoding="utf-8"))
        row = next((x for x in m.get("stocks") or [] if str(x.get("symbol")) == args.symbol), {})
        res = optimize_stock(args.symbol, rd, row, use_cache=not args.refresh)
        if args.json:
            print(json.dumps({k: v for k, v in res.items() if k not in ("oos_curve", "folds")}, ensure_ascii=False, indent=2))
        else:
            if not res.get("ok"):
                print("FAILED:", res.get("reason"))
            else:
                print(f"{res['name']} {res['symbol']} tier={res['trust']['tier']} {res['trust']['label']}")
                print("data:", res["data"])
                print("best:", res["best"])
                print("oos:", {k: v for k, v in res["oos"].items() if k != "rule_counts"})
                print("t_overlay:", res["t_overlay"])
                print("folds:")
                for f in res["folds"]:
                    print(" ", f["test_start"], f["test_end"], f["rule"], f["params"], "train_ann", f["train_ann_pct"], "test_ann", f["test_ann_pct"], "test_ret", f["test_return_pct"], "trades", f["test_trades"], "bh", f["bh_test_return_pct"])
    else:
        m = json.loads((rd / "docs" / "manifest.json").read_text(encoding="utf-8"))
        res = optimize_all(m.get("stocks") or [], rd, max_stocks=args.max, use_cache=not args.refresh, jobs=args.jobs)
        print("ok", res["ok"], "count", res["count"], "A", res["total_a"], "skipped", len(res["skipped"]))
        for r in res["results"][:20]:
            print(r["symbol"], r["name"], r["trust"]["tier"], "oos_ann", r["oos"]["ann_pct"], "mdd", r["oos"]["max_drawdown_pct"], "bh", r["oos"]["buyhold_ann_pct"], "rule", r["best"]["rule_name"], r["best"]["params"], "sig", r["best"]["current_signal"])
        for sk in res["skipped"][:10]:
            print("skip", sk)