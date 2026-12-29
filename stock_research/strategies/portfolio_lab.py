"""组合约束回测引擎（静态门户 /portfolio-lab 与本地导出共用口径）。

核心约束与口径：
- 任意股票池，等权配置且单票权重 = min(单票上限, 1/标的数)，未用资金保留为现金（不计息）；
- 总资金按手（100 股）取整，买入/卖出手续费、印花税、过户费与 0.05% 滑点全部计入；
- 前复权日线（分红自动再投的总回报口径）；
- 建仓策略：一次买入持有、4 个月分批买入、核心仓位 + 卫星仓位做 T（ATR 网格，
  可选均线趋势过滤），卖出后的资金在后续交易日回落达到价差才买回，不假设同日先高后低；
- 自动寻优在 50 个候选参数上按全样本指标排序，同时给出前 65% / 后 35% 样本外指标。
"""

from __future__ import annotations

import gzip
import json
import math
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

COMMISSION_RATE = 0.00025
TRANSFER_RATE = 0.00001
STAMP_RATE = 0.0005
SLIPPAGE = 0.0005
MIN_FEE = 5.0
LOT_SIZE = 100
WARMUP_BARS = 200
MIN_BARS = 260
GRID_MIN_SPACING_PCT = 0.6
GRID_MAX_SPACING_PCT = 6.0

DEFAULT_SYMBOLS = ["600519", "600938", "601818", "601658"]
DEFAULT_TOTAL_CAPITAL = 30_000_000.0
DEFAULT_CAP_PCT = 20.0
DEFAULT_TARGET_CAGR_PCT = 10.0

TREND_OPTIONS = (0, 60, 120, 200)
CORE_OPTIONS = (0.5, 0.7, 0.85)
GRID_K_OPTIONS = (0.5, 0.7, 0.9, 1.2)


# ---------------------------------------------------------------------------
# 数据结构
# ---------------------------------------------------------------------------


@dataclass
class StrategySpec:
    kind: str = "grid_t"  # buyhold | dca | grid_t
    trend_ma: int = 0
    core_ratio: float = 0.7
    grid_k: float = 0.8
    min_gap_pct: float = 0.5
    tranches: int = 4

    @property
    def id(self) -> str:
        if self.kind == "buyhold":
            return "buyhold"
        if self.kind == "dca":
            return f"dca{self.tranches}"
        return f"t-ma{self.trend_ma}-c{int(round(self.core_ratio * 100))}-k{self.grid_k:.1f}-g{self.min_gap_pct:.1f}"

    @property
    def label(self) -> str:
        if self.kind == "buyhold":
            return "买入持有（等权上限仓位）"
        if self.kind == "dca":
            return f"{self.tranches} 个月分批买入（每 20 个交易日一批）"
        ma = "无均线过滤" if not self.trend_ma else f"MA{self.trend_ma} 趋势过滤"
        return f"核心 {int(round(self.core_ratio * 100))}% + 卫星做T · ATR系数 {self.grid_k:.1f} · {ma}"

    def to_camel(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "label": self.label,
            "trendMa": self.trend_ma,
            "coreRatio": self.core_ratio,
            "gridK": self.grid_k,
            "minGapPct": self.min_gap_pct,
            "tranches": self.tranches,
        }


@dataclass
class Series:
    dates: List[str]
    open: List[float]
    high: List[float]
    low: List[float]
    close: List[float]
    prev_close: List[float]
    atr_pct: List[float]
    ma: Dict[int, List[float]]
    # 与公共交易日历对齐后，每行对应的原始行号（用于判断预热是否完成）
    orig_pos: List[int]


@dataclass
class PreparedMarket:
    symbols: List[str]
    calendar: List[str]
    series: Dict[str, Series]
    default_start: int
    end: int  # exclusive
    names: Dict[str, str] = field(default_factory=dict)


@dataclass
class PortfolioConfig:
    symbols: List[str]
    total_capital: float = DEFAULT_TOTAL_CAPITAL
    cap_pct: float = DEFAULT_CAP_PCT
    target_cagr_pct: float = DEFAULT_TARGET_CAGR_PCT

    def normalized(self) -> "PortfolioConfig":
        syms: List[str] = []
        for s in self.symbols:
            code = str(s).strip()
            if code and code not in syms:
                syms.append(code)
        return PortfolioConfig(
            symbols=syms,
            total_capital=float(self.total_capital),
            cap_pct=float(self.cap_pct),
            target_cagr_pct=float(self.target_cagr_pct),
        )


# ---------------------------------------------------------------------------
# 费用与基础计算
# ---------------------------------------------------------------------------


def buy_fee(amount: float) -> float:
    if amount <= 0:
        return 0.0
    return max(MIN_FEE, amount * COMMISSION_RATE) + amount * TRANSFER_RATE


def sell_fee(amount: float) -> float:
    if amount <= 0:
        return 0.0
    return max(MIN_FEE, amount * COMMISSION_RATE) + amount * (TRANSFER_RATE + STAMP_RATE)


def _round_price(x: float) -> float:
    return round(float(x) + 1e-12, 2)


def _target_weight(symbol_count: int, cap_pct: float) -> float:
    if symbol_count <= 0:
        return 0.0
    return max(0.0, min(cap_pct / 100.0, 1.0 / symbol_count))


def _max_lots_for_budget(budget: float, price: float, side: str) -> int:
    if budget <= 0 or price <= 0:
        return 0
    lots = int(budget // (price * LOT_SIZE))
    while lots > 0:
        amount = price * LOT_SIZE * lots
        fee = buy_fee(amount) if side == "buy" else sell_fee(amount)
        if amount + fee <= budget + 1e-6:
            break
        lots -= 1
    return max(0, lots)


def _date_span_years(start: str, end: str) -> float:
    d0 = date.fromisoformat(start)
    d1 = date.fromisoformat(end)
    return max((d1 - d0).days / 365.25, 1.0 / 365.25)


def _metrics(equity: Sequence[float], dates: Sequence[str], total_capital: float, round_trips: int, trades: int, t_pnl: float) -> Dict[str, Any]:
    n = len(equity)
    if n == 0:
        return {
            "totalReturnPct": 0.0,
            "cagrPct": 0.0,
            "maxDrawdownPct": 0.0,
            "sharpe": 0.0,
            "calmar": 0.0,
            "annVolPct": 0.0,
            "finalEquity": total_capital,
            "roundTrips": round_trips,
            "trades": trades,
            "tPnl": round(t_pnl, 2),
            "start": "",
            "end": "",
            "days": 0,
        }
    final_eq = float(equity[-1])
    total_ret = final_eq / total_capital - 1.0 if total_capital > 0 else 0.0
    years = _date_span_years(dates[0], dates[-1])
    cagr = (final_eq / total_capital) ** (1.0 / years) - 1.0 if final_eq > 0 and total_capital > 0 else -1.0
    peak = equity[0]
    mdd = 0.0
    rets: List[float] = []
    prev = None
    for v in equity:
        if v > peak:
            peak = v
        dd = v / peak - 1.0 if peak > 0 else 0.0
        if dd < mdd:
            mdd = dd
        if prev is not None and prev > 0:
            rets.append(v / prev - 1.0)
        prev = v
    if len(rets) > 1:
        mean_r = sum(rets) / len(rets)
        var = sum((r - mean_r) ** 2 for r in rets) / (len(rets) - 1)
        std_r = math.sqrt(var)
    else:
        mean_r, std_r = 0.0, 0.0
    ann_vol = std_r * math.sqrt(252) if std_r > 0 else 0.0
    sharpe = (mean_r / std_r * math.sqrt(252)) if std_r > 1e-12 else 0.0
    calmar = (cagr / abs(mdd)) if mdd < -1e-12 else 0.0
    return {
        "totalReturnPct": round(total_ret * 100, 2),
        "cagrPct": round(cagr * 100, 2),
        "maxDrawdownPct": round(mdd * 100, 2),
        "sharpe": round(sharpe, 2),
        "calmar": round(calmar, 2),
        "annVolPct": round(ann_vol * 100, 2),
        "finalEquity": round(final_eq, 2),
        "roundTrips": int(round_trips),
        "trades": int(trades),
        "tPnl": round(t_pnl, 2),
        "start": dates[0],
        "end": dates[-1],
        "days": n,
    }


# ---------------------------------------------------------------------------
# 行情对齐与指标（无未来函数：第 i 日开盘执行，只使用 i-1 日及以前的收盘数据）
# ---------------------------------------------------------------------------


def prepare_market_from_frames(frames: Dict[str, Any], names: Optional[Dict[str, str]] = None) -> PreparedMarket:
    """从 {symbol: DataFrame[date/open/high/low/close]} 构建对齐后的回测行情。"""
    symbols = list(frames.keys())
    if not symbols:
        raise ValueError("股票池为空")
    normalized: Dict[str, Dict[str, Any]] = {}
    for sym in symbols:
        df = frames[sym].copy()
        df["date"] = df["date"].astype(str).str.slice(0, 10)
        df = df.dropna(subset=["open", "high", "low", "close"]).drop_duplicates("date").sort_values("date")
        if len(df) < WARMUP_BARS + 5:
            raise ValueError(f"{sym} 历史日线不足 {WARMUP_BARS + 5} 条")
        closes = [float(x) for x in df["close"].tolist()]
        highs = [float(x) for x in df["high"].tolist()]
        lows = [float(x) for x in df["low"].tolist()]
        opens = [float(x) for x in df["open"].tolist()]
        dates = [str(x) for x in df["date"].tolist()]
        n = len(dates)
        prev_close = [float("nan")] + closes[:-1]
        atr_pct = [float("nan")] * n
        for i in range(14, n):
            tr_sum = 0.0
            for j in range(i - 14, i):
                overnight_high = abs(highs[j] - prev_close[j]) if not math.isnan(prev_close[j]) else 0.0
                overnight_low = abs(lows[j] - prev_close[j]) if not math.isnan(prev_close[j]) else 0.0
                tr_sum += max(highs[j] - lows[j], overnight_high, overnight_low)
            tr = tr_sum / 14.0
            pd = prev_close[i]
            atr_pct[i] = (tr / pd * 100.0) if pd and not math.isnan(pd) else float("nan")
        ma: Dict[int, List[float]] = {}
        for m in TREND_OPTIONS:
            if m <= 0:
                continue
            rolling_arr = [float("nan")] * n
            rolling = 0.0
            for i, c in enumerate(closes):
                rolling += c
                if i >= m:
                    rolling -= closes[i - m]
                if i >= m - 1:
                    rolling_arr[i] = rolling / m
            # 第 i 日开盘执行只能用 i-1 日及以前的数据，因此把均线整体右移一日
            ma[m] = [float("nan")] + rolling_arr[:-1]
        normalized[sym] = {
            "dates": dates,
            "open": opens,
            "high": highs,
            "low": lows,
            "close": closes,
            "prev_close": prev_close,
            "atr_pct": atr_pct,
            "ma": ma,
        }

    common = set(normalized[symbols[0]]["dates"])
    for sym in symbols[1:]:
        common &= set(normalized[sym]["dates"])
    calendar = sorted(common)
    if len(calendar) < WARMUP_BARS + 20:
        raise ValueError("所选标的的共同交易日期不足，无法完成 200 日均线预热")

    series: Dict[str, Series] = {}
    default_start = 0
    for sym in symbols:
        raw = normalized[sym]
        idx_map = {d: i for i, d in enumerate(raw["dates"])}
        orig_pos = [idx_map[d] for d in calendar]
        aligned = Series(
            dates=list(calendar),
            open=[raw["open"][i] for i in orig_pos],
            high=[raw["high"][i] for i in orig_pos],
            low=[raw["low"][i] for i in orig_pos],
            close=[raw["close"][i] for i in orig_pos],
            prev_close=[raw["prev_close"][i] for i in orig_pos],
            atr_pct=[raw["atr_pct"][i] for i in orig_pos],
            ma={m: [arr[i] for i in orig_pos] for m, arr in raw["ma"].items()},
            orig_pos=orig_pos,
        )
        series[sym] = aligned
        first_valid = 0
        for j, op in enumerate(orig_pos):
            if op < WARMUP_BARS:
                continue
            if math.isnan(aligned.prev_close[j]) or math.isnan(aligned.atr_pct[j]):
                continue
            if any(math.isnan(aligned.ma[m][j]) for m in aligned.ma):
                continue
            first_valid = j
            break
        default_start = max(default_start, first_valid)

    if default_start >= len(calendar) - 20:
        raise ValueError("所选标的预热后剩余交易日不足 20 天")
    return PreparedMarket(
        symbols=symbols,
        calendar=calendar,
        series=series,
        default_start=default_start,
        end=len(calendar),
        names=names or {s: s for s in symbols},
    )


def load_market_from_parquet(
    symbols: Sequence[str],
    bars_path: Optional[Path] = None,
    names: Optional[Dict[str, str]] = None,
    start_date: str = "2022-01-01",
) -> PreparedMarket:
    import pandas as pd

    path = Path(bars_path) if bars_path else Path(__file__).resolve().parents[2] / "backtest" / "market_store" / "bars.parquet"
    df = pd.read_parquet(path)
    df["symbol"] = df["symbol"].astype(str)
    if "adjust_basis" in df.columns:
        df = df[df["adjust_basis"].astype(str) == "qfq"]
    df = df[df["symbol"].isin(set(symbols))]
    if df.empty:
        raise ValueError("所选标的在本地行情库中无数据")
    df["date"] = pd.to_datetime(df["trade_date"]).dt.strftime("%Y-%m-%d")
    df = df[df["date"] >= start_date]
    frames = {sym: g[["date", "open", "high", "low", "close"]].reset_index(drop=True) for sym, g in df.groupby("symbol")}
    missing = [s for s in symbols if s not in frames]
    if missing:
        raise ValueError(f"以下标的不在本地行情库：{', '.join(missing)}")
    return prepare_market_from_frames(frames, names=names)


# ---------------------------------------------------------------------------
# 单策略模拟
# ---------------------------------------------------------------------------


def _trend_on(series: Series, pos: int, trend_ma: int) -> bool:
    if trend_ma <= 0:
        return True
    ma = series.ma.get(trend_ma)
    if ma is None:
        return True
    pc = series.prev_close[pos]
    mv = ma[pos]
    if math.isnan(pc) or math.isnan(mv):
        return False
    return pc > mv


def simulate(
    market: PreparedMarket,
    config: PortfolioConfig,
    spec: StrategySpec,
    start_pos: Optional[int] = None,
    end_pos: Optional[int] = None,
    collect_trades: bool = True,
) -> Dict[str, Any]:
    """在 [start_pos, end_pos) 区间上以初始总资金重新运行单个策略。"""
    cfg = config.normalized()
    n = len(cfg.symbols)
    if n == 0:
        raise ValueError("股票池为空")
    for s in cfg.symbols:
        if s not in market.series:
            raise ValueError(f"缺少 {s} 的行情序列")
    start = market.default_start if start_pos is None else max(0, int(start_pos))
    end = market.end if end_pos is None else min(market.end, int(end_pos))
    if end - start < 5:
        raise ValueError("回测区间过短（不足 5 个交易日）")

    weight = _target_weight(n, cfg.cap_pct)
    target_amount = cfg.total_capital * weight
    tranches = max(2, min(6, int(spec.tranches or 4))) if spec.kind == "dca" else 1

    cash = float(cfg.total_capital)
    shares: Dict[str, int] = {s: 0 for s in cfg.symbols}
    # 做T状态：每个标的独立底仓/卫星仓
    core_lots: Dict[str, int] = {s: 0 for s in cfg.symbols}
    sat_lots: Dict[str, int] = {s: 0 for s in cfg.symbols}
    sat_held: Dict[str, int] = {s: 0 for s in cfg.symbols}
    last_sell: Dict[str, Optional[float]] = {s: None for s in cfg.symbols}
    entered: Dict[str, bool] = {s: False for s in cfg.symbols}
    dca_done: Dict[str, int] = {s: 0 for s in cfg.symbols}
    dca_next: Dict[str, int] = {s: start for s in cfg.symbols}

    trades: List[Dict[str, Any]] = []
    equity_curve: List[Tuple[str, float]] = []
    round_trips = 0
    t_pnl_total = 0.0
    trades_count = 0

    def log_trade(day: str, sym: str, side: str, price: float, qty: int, amount: float, fee: float, reason: str, pnl: Optional[float] = None) -> None:
        nonlocal trades_count
        trades_count += 1
        if not collect_trades:
            return
        row: Dict[str, Any] = {
            "d": day,
            "symbol": sym,
            "name": market.names.get(sym, sym),
            "side": side,
            "price": round(price, 2),
            "qty": int(qty),
            "amount": round(amount, 2),
            "fee": round(fee, 2),
            "reason": reason,
        }
        if pnl is not None:
            row["pnl"] = round(pnl, 2)
        trades.append(row)

    def buy_lots(sym: str, pos: int, lots: int, reason: str, limit_price: Optional[float] = None) -> Tuple[int, float]:
        nonlocal cash
        if lots <= 0:
            return 0, 0.0
        day = market.calendar[pos]
        raw_px = float(limit_price) if (limit_price is not None and limit_price > 0) else market.series[sym].open[pos]
        px = _round_price(raw_px * (1.0 + SLIPPAGE))
        qty = lots * LOT_SIZE
        amount = px * qty
        fee = buy_fee(amount)
        total = amount + fee
        if total > cash + 1e-6:
            # 现金不足时逐手下调，保证不出现负现金
            while lots > 0:
                qty = lots * LOT_SIZE
                amount = px * qty
                fee = buy_fee(amount)
                total = amount + fee
                if total <= cash + 1e-6:
                    break
                lots -= 1
            if lots <= 0:
                return 0, 0.0
        cash -= total
        shares[sym] += qty
        log_trade(day, sym, "buy", px, qty, amount, fee, reason)
        return lots, total

    def sell_lots(sym: str, pos: int, price: float, lots: int, reason: str) -> Tuple[float, float]:
        nonlocal cash
        qty = lots * LOT_SIZE
        px = _round_price(price * (1.0 - SLIPPAGE))
        amount = px * qty
        fee = sell_fee(amount)
        cash += amount - fee
        shares[sym] -= qty
        log_trade(market.calendar[pos], sym, "sell", px, qty, amount, fee, reason)
        return px, fee

    for pos in range(start, end):
        day = market.calendar[pos]

        # 1) 建仓 / 分批 / 做T信号（在当日开盘执行）
        for sym in cfg.symbols:
            ser = market.series[sym]
            if spec.kind == "buyhold":
                if not entered[sym]:
                    px = _round_price(ser.open[pos] * (1.0 + SLIPPAGE))
                    lots = _max_lots_for_budget(target_amount, px, "buy")
                    if lots > 0:
                        got, _ = buy_lots(sym, pos, lots, "首次建仓（上限仓位）")
                        if got > 0:
                            entered[sym] = True
            elif spec.kind == "dca":
                if dca_done[sym] < tranches and pos >= dca_next[sym]:
                    budget = target_amount / tranches
                    px = _round_price(ser.open[pos] * (1.0 + SLIPPAGE))
                    lots = _max_lots_for_budget(budget, px, "buy")
                    if lots > 0:
                        buy_lots(sym, pos, lots, f"分批买入 {dca_done[sym] + 1}/{tranches}")
                    dca_done[sym] += 1
                    dca_next[sym] = pos + 20
            else:  # grid_t
                if not entered[sym]:
                    if _trend_on(ser, pos, spec.trend_ma):
                        px_entry = _round_price(ser.open[pos] * (1.0 + SLIPPAGE))
                        lots = _max_lots_for_budget(target_amount, px_entry, "buy")
                        if lots > 0:
                            got, _ = buy_lots(sym, pos, lots, "底仓建仓（策略目标仓位）")
                            if got > 0:
                                entered[sym] = True
                                core = int(math.floor(got * max(0.0, min(1.0, spec.core_ratio)) + 1e-9))
                                core = min(got, max(0, core))
                                core_lots[sym] = core
                                sat_lots[sym] = got - core
                                sat_held[sym] = got - core
                    continue
                if sat_lots[sym] <= 0 or not _trend_on(ser, pos, spec.trend_ma):
                    continue
                pc = ser.prev_close[pos]
                atr = ser.atr_pct[pos]
                if math.isnan(pc) or math.isnan(atr) or pc <= 0:
                    continue
                spacing_pct = min(GRID_MAX_SPACING_PCT, max(GRID_MIN_SPACING_PCT, spec.grid_k * atr))
                spacing = spacing_pct / 100.0
                if sat_held[sym] > 0:
                    sell_trigger = pc * (1.0 + spacing)
                    if ser.high[pos] >= sell_trigger:
                        fill = _round_price(max(ser.open[pos], sell_trigger))
                        lots_to_sell = sat_held[sym]
                        exec_sell_px, _ = sell_lots(sym, pos, fill, lots_to_sell, "做T卖出（卫星仓）")
                        sat_held[sym] = 0
                        last_sell[sym] = exec_sell_px
                elif last_sell[sym] is not None and sat_held[sym] == 0:
                    limit_buy = pc * (1.0 - spacing)
                    gap = max(spec.min_gap_pct / 100.0, spacing * 0.5)
                    target_buy = min(limit_buy, last_sell[sym] * (1.0 - gap))
                    if ser.low[pos] <= target_buy:
                        fill = _round_price(min(ser.open[pos], target_buy))
                        lots_to_buy = sat_lots[sym]
                        qty = lots_to_buy * LOT_SIZE
                        exec_buy_px = _round_price(fill * (1.0 + SLIPPAGE))
                        amount = exec_buy_px * qty
                        fee = buy_fee(amount)
                        if amount + fee <= cash + 1e-6:
                            before_cash = cash
                            got, _ = buy_lots(sym, pos, lots_to_buy, "做T买回（卫星仓）", limit_price=fill)
                            if got > 0:
                                # 用实际成交金额和双边费用计算本轮做T已实现盈亏
                                sell_amount = last_sell[sym] * (got * LOT_SIZE)
                                pnl = sell_amount - sell_fee(sell_amount) - (before_cash - cash)
                                sat_held[sym] += got
                                round_trips += 1
                                t_pnl_total += pnl
                                if trades:
                                    trades[-1]["pnl"] = round(pnl, 2)
                                    trades[-1]["reason"] = f"做T买回（第 {round_trips} 轮）"
                                last_sell[sym] = None

        # 2) 按收盘价盯市
        equity = cash
        for sym in cfg.symbols:
            equity += shares[sym] * market.series[sym].close[pos]
        equity_curve.append((day, equity))

    metrics = _metrics(
        [v for _, v in equity_curve],
        [d for d, _ in equity_curve],
        cfg.total_capital,
        round_trips,
        trades_count,
        t_pnl_total,
    )
    return {
        "spec": spec.to_camel(),
        "metrics": metrics,
        "equity": equity_curve,
        "trades": trades,
        "cash": round(cash, 2),
        "shares": shares,
    }


# ---------------------------------------------------------------------------
# 自动寻优与预设结果
# ---------------------------------------------------------------------------


def candidate_specs() -> List[StrategySpec]:
    specs: List[StrategySpec] = [
        StrategySpec(kind="buyhold"),
        StrategySpec(kind="dca", tranches=4),
    ]
    for ma in TREND_OPTIONS:
        for core in CORE_OPTIONS:
            for k in GRID_K_OPTIONS:
                specs.append(
                    StrategySpec(
                        kind="grid_t",
                        trend_ma=ma,
                        core_ratio=core,
                        grid_k=k,
                        min_gap_pct=0.5,
                    )
                )
    return specs


def objective_sort_key(metrics: Dict[str, Any], objective: str = "cagr") -> Tuple[Any, ...]:
    if objective == "sharpe":
        return (metrics.get("sharpe", 0), metrics.get("cagrPct", 0))
    if objective == "calmar":
        return (metrics.get("calmar", 0), metrics.get("cagrPct", 0))
    if objective == "mdd":
        return (metrics.get("maxDrawdownPct", -999), metrics.get("sharpe", 0))
    return (metrics.get("cagrPct", 0), metrics.get("sharpe", 0))


def pick_best(candidates: Sequence[Dict[str, Any]], objective: str = "cagr") -> Dict[str, Any]:
    # 存在样本内指标时仅按样本内择优，杜绝用全样本/样本外指标选参造成的前视泄漏
    return max(
        candidates,
        key=lambda c: objective_sort_key(c.get("inSample") or c["full"], objective),
    )


def _downsample_curve(curve: Sequence[Tuple[str, float]], limit: int = 180) -> List[List[Any]]:
    if len(curve) <= limit:
        return [[d, round(v, 2)] for d, v in curve]
    step = (len(curve) - 1) / (limit - 1)
    seen = set()
    out: List[List[Any]] = []
    for i in range(limit):
        idx = int(round(i * step))
        if idx in seen:
            continue
        seen.add(idx)
        d, v = curve[idx]
        out.append([d, round(v, 2)])
    return out


def _latest_allocation(market: PreparedMarket, config: PortfolioConfig, spec: StrategySpec) -> List[Dict[str, Any]]:
    cfg = config.normalized()
    weight = _target_weight(len(cfg.symbols), cfg.cap_pct)
    target_amount = cfg.total_capital * weight
    end = market.end - 1
    rows: List[Dict[str, Any]] = []
    for sym in cfg.symbols:
        ser = market.series[sym]
        close = ser.close[end]
        ma20 = sum(ser.close[max(0, end - 19): end + 1]) / min(20, end + 1)
        ma60 = sum(ser.close[max(0, end - 59): end + 1]) / min(60, end + 1)
        ma200 = sum(ser.close[max(0, end - 199): end + 1]) / min(200, end + 1)
        atr = ser.atr_pct[end]
        atr_val = 2.0 if math.isnan(atr) else atr
        px = _round_price(close)
        lots = _max_lots_for_budget(target_amount, px, "buy")
        first_lots = max(1, int(round(lots * 0.5))) if lots else 0
        if spec.kind == "grid_t":
            spacing_pct = min(GRID_MAX_SPACING_PCT, max(GRID_MIN_SPACING_PCT, spec.grid_k * atr_val))
            t_sell = _round_price(px * (1.0 + spacing_pct / 100.0))
            t_buy = _round_price(px * (1.0 - spacing_pct / 100.0))
        else:
            spacing_pct = min(GRID_MAX_SPACING_PCT, max(GRID_MIN_SPACING_PCT, 0.8 * atr_val))
            t_sell = _round_price(px * (1.0 + spacing_pct / 100.0))
            t_buy = _round_price(px * (1.0 - spacing_pct / 100.0))
        rows.append(
            {
                "symbol": sym,
                "name": market.names.get(sym, sym),
                "price": px,
                "targetWeightPct": round(weight * 100, 2),
                "targetAmount": round(target_amount, 2),
                "targetLots": lots,
                "firstBatchLots": first_lots,
                "ma20": round(ma20, 2) if end >= 19 else None,
                "ma60": round(ma60, 2) if end >= 59 else None,
                "ma200": round(ma200, 2) if end >= 199 else None,
                "atrPct": round(atr_val, 2),
                "tSellRef": t_sell,
                "tBuyRef": t_buy,
            }
        )
    return rows


def run_optimization(market: PreparedMarket, config: PortfolioConfig, objective: str = "cagr", collect_trades_for_best: bool = True) -> Dict[str, Any]:
    """全量 50 个候选参数回测（全样本 + 样本内 + 样本外）。"""
    cfg = config.normalized()
    total_days = market.end - market.default_start
    split_pos = market.default_start + max(10, int(total_days * 0.65))
    split_pos = min(split_pos, market.end - 10)
    candidates: List[Dict[str, Any]] = []
    for spec in candidate_specs():
        full = simulate(market, cfg, spec, collect_trades=False)
        ins = simulate(market, cfg, spec, start_pos=market.default_start, end_pos=split_pos, collect_trades=False)
        oos = simulate(market, cfg, spec, start_pos=split_pos, end_pos=market.end, collect_trades=False)
        cand = spec.to_camel()
        cand.update(
            {
                "full": full["metrics"],
                "inSample": ins["metrics"],
                "outSample": oos["metrics"],
            }
        )
        candidates.append(cand)
    best = pick_best(candidates, objective)
    best_spec = next(s for s in candidate_specs() if s.id == best["id"])
    best_run = simulate(market, cfg, best_spec, collect_trades=collect_trades_for_best)
    baseline = next(c for c in candidates if c["id"] == "buyhold")
    return {
        "config": {
            "symbols": cfg.symbols,
            "totalCapital": cfg.total_capital,
            "capPct": cfg.cap_pct,
            "targetCagrPct": cfg.target_cagr_pct,
        },
        "dates": {
            "start": market.calendar[market.default_start],
            "end": market.calendar[market.end - 1],
            "split": market.calendar[split_pos],
        },
        "best": best,
        "baseline": baseline,
        "candidates": candidates,
        "equity": _downsample_curve(best_run["equity"]),
        "trades": best_run["trades"][-120:],
        "allocation": _latest_allocation(market, cfg, best_spec),
        "notes": [
            "前复权日线，等价于现金分红自动再投资；未使用资金按现金处理、不计利息。",
            "已计入佣金（万 2.5，最低 5 元）、过户费、卖出印花税（0.05%）与 0.05% 滑点。",
            "单票权重 = min(单票上限, 1/标的数)，按整手成交；做T只使用卫星仓，不假设同日先高后低。",
            "样本内/样本外按交易日 65% / 35% 切分，切分点重新以初始资金起算。",
        ],
    }


def run_single(market: PreparedMarket, config: PortfolioConfig, spec: StrategySpec, run_baseline: bool = False) -> Dict[str, Any]:
    cfg = config.normalized()
    total_days = market.end - market.default_start
    split_pos = market.default_start + max(10, int(total_days * 0.65))
    split_pos = min(split_pos, market.end - 10)
    full = simulate(market, cfg, spec, collect_trades=True)
    ins = simulate(market, cfg, spec, start_pos=market.default_start, end_pos=split_pos, collect_trades=False)
    oos = simulate(market, cfg, spec, start_pos=split_pos, end_pos=market.end, collect_trades=False)
    cand = spec.to_camel()
    cand.update({"full": full["metrics"], "inSample": ins["metrics"], "outSample": oos["metrics"]})
    result: Dict[str, Any] = {
        "config": {
            "symbols": cfg.symbols,
            "totalCapital": cfg.total_capital,
            "capPct": cfg.cap_pct,
            "targetCagrPct": cfg.target_cagr_pct,
        },
        "dates": {
            "start": market.calendar[market.default_start],
            "end": market.calendar[market.end - 1],
            "split": market.calendar[split_pos],
        },
        "best": cand,
        "candidates": [cand],
        "equity": _downsample_curve(full["equity"]),
        "trades": full["trades"][-120:],
        "allocation": _latest_allocation(market, cfg, spec),
    }
    if run_baseline:
        base_spec = StrategySpec(kind="buyhold")
        base_full = simulate(market, cfg, base_spec, collect_trades=False)
        base_ins = simulate(market, cfg, base_spec, start_pos=market.default_start, end_pos=split_pos, collect_trades=False)
        base_oos = simulate(market, cfg, base_spec, start_pos=split_pos, end_pos=market.end, collect_trades=False)
        base = base_spec.to_camel()
        base.update({"full": base_full["metrics"], "inSample": base_ins["metrics"], "outSample": base_oos["metrics"]})
        result["baseline"] = base
    return result


# ---------------------------------------------------------------------------
# 静态数据导出（docs/data/portfolio-lab.json + 按股票 gzip 历史分片）
# ---------------------------------------------------------------------------


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def build_portfolio_lab_export(repo_root: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    """生成静态门户数据契约。行情库缺失（如 CI 无本地缓存）时返回 None 表示保留现状。"""
    import pandas as pd

    root = Path(repo_root) if repo_root else Path(__file__).resolve().parents[2]
    docs_data = root / "docs" / "data"
    bars_path = root / "backtest" / "market_store" / "bars.parquet"
    if not bars_path.exists():
        return None

    screener_path = docs_data / "screener.json"
    meta_rows: Dict[str, Dict[str, Any]] = {}
    if screener_path.exists():
        try:
            for row in _read_json(screener_path).get("stocks") or []:
                if isinstance(row, dict) and row.get("symbol"):
                    meta_rows[str(row["symbol"])] = row
        except Exception:
            meta_rows = {}

    try:
        df = pd.read_parquet(bars_path, columns=["symbol", "trade_date", "open", "high", "low", "close", "adjust_basis"])
        if "adjust_basis" in df.columns:
            qfq_df = df[df["adjust_basis"].astype(str) == "qfq"]
            if not qfq_df.empty:
                df = qfq_df
    except Exception:
        df = pd.read_parquet(bars_path, columns=["symbol", "trade_date", "open", "high", "low", "close"])
    df["symbol"] = df["symbol"].astype(str)
    df["date"] = pd.to_datetime(df["trade_date"]).dt.strftime("%Y-%m-%d")
    df = df[df["date"] >= "2015-01-01"].copy()
    df = df.dropna(subset=["open", "high", "low", "close"]).sort_values(["symbol", "date"])

    # 只导出研究池（screener 644 只）中本地有行情且满足预热条件的标的，控制总数据体积
    pool = set(meta_rows.keys()) if meta_rows else set(df["symbol"].unique())
    counts = df[df["symbol"].isin(pool)].groupby("symbol").size()
    valid_symbols = sorted([s for s, c in counts.items() if int(c) >= MIN_BARS])

    hist_dir = docs_data / "portfolio-lab-history"
    hist_dir.mkdir(parents=True, exist_ok=True)
    # 清理旧分片（避免残留已不在池内的文件）
    for old in hist_dir.glob("*.json.gz"):
        try:
            old.unlink()
        except OSError:
            pass

    universe: List[Dict[str, Any]] = []
    names: Dict[str, str] = {}
    latest_date = ""
    total_gz = 0
    for sym, g in df[df["symbol"].isin(valid_symbols)].groupby("symbol", sort=True):
        g = g.sort_values("date").reset_index(drop=True)
        meta = meta_rows.get(sym, {})
        name = str(meta.get("name") or sym)
        names[sym] = name
        rows = []
        for d, o, h, l, c in zip(g["date"], g["open"], g["high"], g["low"], g["close"]):
            rows.append([int(str(d).replace("-", "")), round(float(o), 2), round(float(h), 2), round(float(l), 2), round(float(c), 2)])
        payload = {"s": sym, "fmt": "gz-json-v1", "rows": rows}
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        blob = gzip.compress(raw, compresslevel=9, mtime=0)
        (hist_dir / f"{sym}.json.gz").write_bytes(blob)
        total_gz += len(blob)
        last_close = float(g["close"].iloc[-1])
        last_date = str(g["date"].iloc[-1])
        latest_date = max(latest_date, last_date)
        universe.append(
            {
                "symbol": sym,
                "name": name,
                "market": str(meta.get("market") or "A"),
                "sector": str(meta.get("sector_name") or meta.get("sector") or ""),
                "industry": str(meta.get("industry") or ""),
                "price": round(last_close, 2),
                "rows": int(len(rows)),
                "start": str(g["date"].iloc[0]),
                "end": last_date,
            }
        )

    # 分红除权日历：供前端「除权日尾盘买入」策略使用（按符号注入 2015 年以来的除权除息日与每股派现）
    dividend_items: Dict[str, List[List[Any]]] = {}
    dividend_updated = ""
    div_path = root / "stock_research" / "data" / "dividend_history.json"
    if div_path.exists():
        try:
            dh = _read_json(div_path)
            dividend_updated = str(dh.get("updated_at") or "")
            div_stocks = dh.get("stocks") or {}
            for u in universe:
                sym = u["symbol"]
                rows: List[List[Any]] = []
                for it in (div_stocks.get(sym) or {}).get("items", []):
                    prog = str(it.get("prog") or "")
                    if prog and "实施" not in prog:
                        continue
                    ex = str(it.get("ex") or "").strip()
                    if len(ex) == 10 and ex[4] == "-" and ex[7] == "-" and ex >= "2015-01-01":
                        try:
                            dps = round(float(it.get("dps") or 0), 4)
                        except (TypeError, ValueError):
                            continue
                        rows.append([ex, dps])
                if rows:
                    rows.sort(key=lambda r: r[0])
                    dividend_items[sym] = rows
        except Exception:
            dividend_items = {}

    defaults = {
        "symbols": [s for s in DEFAULT_SYMBOLS if s in names],
        "totalCapital": DEFAULT_TOTAL_CAPITAL,
        "capPct": DEFAULT_CAP_PCT,
        "targetCagrPct": DEFAULT_TARGET_CAGR_PCT,
        "objective": "cagr",
    }

    # 说明：页面交互结果统一由前端 TS 引擎在浏览器内按需计算（与后端模拟口径一致），
    # 静态 JSON 只携带标的清单与默认参数，避免导出重复的 50 组预设结果撑大首屏体积。
    payload = {
        "schemaVersion": 1,
        "generatedAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "dataStart": min((u["start"] for u in universe), default=""),
        "dataEnd": latest_date,
        "historyFormat": "gz-json-v1",
        "historyDir": "portfolio-lab-history",
        "universeCount": len(universe),
        "historyBytes": int(total_gz),
        "defaults": defaults,
        "universe": universe,
        "dividends": {
            "updatedAt": dividend_updated,
            "source": "东方财富分红送配（stock_research/data/dividend_history.json）",
            "items": dividend_items,
        },
        "notes": [
            "前复权日线，等价于现金分红自动再投资；未使用资金按现金处理、不计利息。",
            "已计入佣金（万 2.5，最低 5 元）、过户费、卖出印花税（0.05%）与 0.05% 滑点。",
            "单票权重 = min(单票上限, 1/标的数)，按整手成交；做T只使用卫星仓，不假设同日先高后低。",
            "样本内/样本外按交易日 65% / 35% 切分，切分点重新以初始资金起算。",
            "除权日尾盘策略按东方财富「除权除息日」触发，用当日收盘价±0.05%滑点近似尾盘竞价；除权日买入不享有本次分红。可选买入后不卖（长期持有）或持有 N 个交易日后卖出（填权波段）；前复权价格已把后续现金分红视为再投资。",
        ],
        "disclaimer": "历史回测只用于比较算法与参数，不构成投资建议，也不承诺未来收益或保本。",
    }
    return payload


def write_portfolio_lab_export(repo_root: Optional[Path] = None) -> Path:
    """写出 docs/data/portfolio-lab.json（行情库缺失时保留已有文件）。"""
    root = Path(repo_root) if repo_root else Path(__file__).resolve().parents[2]
    out = root / "docs" / "data" / "portfolio-lab.json"
    payload = build_portfolio_lab_export(root)
    if payload is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    elif not out.exists():
        # 极端情况：CI 无行情库且没有历史导出文件时，写一个空壳占位，保证静态页面不报错
        out.parent.mkdir(parents=True, exist_ok=True)
        empty = {
            "schemaVersion": 1,
            "generatedAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "dataStart": "",
            "dataEnd": "",
            "historyFormat": "gz-json-v1",
            "historyDir": "portfolio-lab-history",
            "universeCount": 0,
            "universe": [],
            "defaults": {
                "symbols": [],
                "totalCapital": DEFAULT_TOTAL_CAPITAL,
                "capPct": DEFAULT_CAP_PCT,
                "targetCagrPct": DEFAULT_TARGET_CAGR_PCT,
                "objective": "cagr",
            },
            "notes": [],
            "disclaimer": "历史回测只用于比较算法与参数，不构成投资建议，也不承诺未来收益或保本。",
        }
        out.write_text(json.dumps(empty, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return out