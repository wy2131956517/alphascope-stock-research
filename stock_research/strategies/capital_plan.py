"""大资金建仓与做T策略（3000 万 · 四只高股息标的）。

默认标的：贵州茅台 / 中国海油 / 光大银行 / 邮储银行
约束：总资金 3000 万；单只不超过 20%（600 万）；分红可再投资；目标年化 10%（300 万）；持有期不亏损优先。
所有价格位都来自本地最新研报（reports/*_A_*.json）的 action_plan / technical 与 .cache 日线，
不手工编价位；再由日线历史统计给出做T「有机会触发」的频率与回踩概率（只是历史统计，不是预测）。

诚实边界：任何策略都无法「确保不亏」。本模块把「不发生亏损」翻译成可执行的纪律：
分批低吸不追高 + 保留 20% 现金垫 + 明确止损位 + 用股息/做T/现金收益积累安全垫 + 组合级回撤熔断。
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from statistics import mean, median
from typing import Any, Dict, List, Optional, Sequence, Tuple

TARGETS: List[Dict[str, str]] = [
    {"symbol": "600519", "alias": "茅台", "color": "#b45309"},
    {"symbol": "600938", "alias": "中海油", "color": "#0369a1"},
    {"symbol": "601818", "alias": "光大银行", "color": "#7c3aed"},
    {"symbol": "601658", "alias": "邮储银行", "color": "#059669"},
]

DEFAULT_TOTAL = 30_000_000.0
MAX_WEIGHT_PCT = 20.0
TARGET_ANNUAL_PCT = 10.0
T_ATR_K = 0.4           # 单边做T间距 = 0.4 × ATR14（来回 0.8 × ATR）
T_POSITION_FRAC = 0.10  # 单次做T动用底仓的 10%
COST_RATE = 0.0014      # A 股一次做T来回成本：佣金万2.5×2 + 印花税0.05% + 过户费 + 滑点缓冲 ≈ 0.14%
COST_RATES_BY_MARKET = {
    "A": 0.0014,   # 佣金 + 印花税 0.05% + 过户费 + 滑点缓冲
    "HK": 0.0025,  # 印花税 0.1%×2 + 交易费/征费/结算费 + 滑点缓冲
    "US": 0.0006,  # 佣金/监管费很低，主要留滑点缓冲
}
CASH_YIELD_PCT = 1.5    # 现金池（国债逆回购/货基）按年化 1.5% 估
DIV_TAX_NOTE = "A 股红利税：持股满 1 年免征；1 个月至 1 年按 10%；不满 1 个月按 20%。长期持有按免税估算；港股/美股按当地税费与预扣规则，表中未扣税。"
DEFAULT_FX_TO_CNY: Dict[str, float] = {"CNY": 1.0, "HKD": 0.90, "USD": 7.00}
MARKET_LOT_UNIT = {"A": "手", "HK": "手", "US": "股"}


def _tick_size(price: float, market: str) -> float:
    """最小报价单位：A/US 0.01；HK 按港交所价位表。"""
    if market != "HK":
        return 0.01
    if price < 0.25:
        return 0.001
    if price < 0.5:
        return 0.005
    if price < 10:
        return 0.01
    if price < 20:
        return 0.02
    if price < 100:
        return 0.05
    if price < 200:
        return 0.1
    if price < 500:
        return 0.2
    if price < 1000:
        return 0.5
    if price < 2000:
        return 1.0
    if price < 5000:
        return 2.0
    return 5.0


def _price_nd(market: str) -> int:
    return 3 if market == "HK" else 2


def _round_price(x: float, market: str) -> float:
    return round(float(x), _price_nd(market))


def _load_hk_board_lots() -> Dict[str, int]:
    fp = Path(__file__).resolve().parents[1] / "data" / "hk_board_lot.json"
    if not fp.exists():
        return {}
    try:
        data = json.loads(fp.read_text(encoding="utf-8"))
        return {str(k).zfill(5): int(v) for k, v in data.items() if v}
    except Exception:
        return {}


def _resolve_fx(fx_rates: Optional[Dict[str, float]] = None) -> Dict[str, float]:
    """返回 {currency: cny_per_unit}；未传入时实时拉取，失败则用兜底汇率。"""
    if fx_rates:
        out = dict(DEFAULT_FX_TO_CNY)
        out.update({str(k).upper(): float(v) for k, v in fx_rates.items() if v})
        return out
    try:
        from ..providers.fx import fetch_fx_rates_to_cny

        live = fetch_fx_rates_to_cny(timeout=6)
        out = dict(DEFAULT_FX_TO_CNY)
        out.update({str(k).upper(): float(v) for k, v in (live or {}).items() if v})
        return out
    except Exception:
        return dict(DEFAULT_FX_TO_CNY)


def _f(x: Any, nd: int = 2) -> Optional[float]:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(v):
        return None
    return round(v, nd)


def _parse_zone(text: Any) -> Tuple[Optional[float], Optional[float]]:
    if not text:
        return None, None
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*~\s*([0-9]+(?:\.[0-9]+)?)", str(text))
    if not m:
        return None, None
    return float(m.group(1)), float(m.group(2))


def _load_latest_report(reports_dir: Path, symbol: str, market: str = "A") -> Optional[Dict[str, Any]]:
    files = sorted(reports_dir.glob(f"{symbol}_{market}_*.json"), reverse=True)
    for fp in files:
        try:
            return json.loads(fp.read_text(encoding="utf-8"))
        except Exception:
            continue
    return None


def _load_kline(root: Path, symbol: str, market: str = "A") -> List[Dict[str, Any]]:
    fp = root / ".cache" / f"{market}_{symbol}.json"
    if not fp.exists():
        return []
    try:
        payload = json.loads(fp.read_text(encoding="utf-8"))
        rows = payload.get("kline_records") or []
        return [r for r in rows if r.get("high") and r.get("low") and r.get("close")]
    except Exception:
        return []


# ------------------------------------------------------------------ 日线统计


def _rolling_atr(kl: Sequence[Dict[str, Any]], period: int = 14) -> List[Optional[float]]:
    n = len(kl)
    trs: List[Optional[float]] = [None] * n
    for i in range(1, n):
        h, l, pc = float(kl[i]["high"]), float(kl[i]["low"]), float(kl[i - 1]["close"])
        trs[i] = max(h - l, abs(h - pc), abs(l - pc))
    out: List[Optional[float]] = [None] * n
    for i in range(period, n):
        seg = [t for t in trs[i - period + 1 : i + 1] if t is not None]
        if len(seg) == period:
            out[i] = sum(seg) / period
    return out


def _kline_stats(kl: Sequence[Dict[str, Any]], atr: Optional[float]) -> Dict[str, Any]:
    if len(kl) < 40:
        return {}
    n = len(kl)
    amps = []
    for i in range(1, n):
        pc = float(kl[i - 1]["close"])
        if pc > 0:
            amps.append((float(kl[i]["high"]) - float(kl[i]["low"])) / pc * 100.0)
    amps60, amps120 = amps[-60:], amps[-120:]

    # 滚动 ATR 下的网格触发（k=0.4 双边）：只用前一日已算出的 ATR，不引入未来信息
    atr_series = _rolling_atr(kl, 14)
    k = T_ATR_K
    both = up = dn = valid = 0
    for i in range(max(20, n - 120), n):
        prev = atr_series[i - 1]
        if prev is None or prev <= 0:
            continue
        pc = float(kl[i - 1]["close"])
        hi, lo = float(kl[i]["high"]), float(kl[i]["low"])
        valid += 1
        if hi >= pc + k * prev:
            up += 1
        if lo <= pc - k * prev:
            dn += 1
        if hi >= pc + k * prev and lo <= pc - k * prev:
            both += 1

    # 回踩概率：未来 20 个交易日内最低价是否触及 现价 - pct%
    N = 20
    probs: Dict[str, Optional[float]] = {}
    for pct in (1.0, 2.0, 3.0, 4.5):
        hit = tot = 0
        start = max(0, n - 250 - N)
        for i in range(start, n - N):
            c0 = float(kl[i]["close"])
            mn = min(float(x["low"]) for x in kl[i + 1 : i + 1 + N])
            tot += 1
            if mn <= c0 * (1 - pct / 100.0):
                hit += 1
        probs[str(pct)] = round(hit / tot * 100.0, 1) if tot else None

    # 近 120 日盘中触及 MA20 的天数占比（按实际统计天数作分母）
    closes = [float(x["close"]) for x in kl]
    touch_ma20 = 0
    touch_ma20_days = 0
    for i in range(max(19, n - 120), n):
        ma20 = sum(closes[i - 19 : i + 1]) / 20.0
        touch_ma20_days += 1
        if float(kl[i]["low"]) <= ma20:
            touch_ma20 += 1

    return {
        "n_days": n,
        "start": kl[0].get("date"),
        "end": kl[-1].get("date"),
        "avg_amp_60": round(mean(amps60), 2) if amps60 else None,
        "avg_amp_120": round(mean(amps120), 2) if amps120 else None,
        "median_amp_120": round(median(amps120), 2) if amps120 else None,
        "amp_ge_15_pct": round(sum(1 for a in amps120 if a >= 1.5) / len(amps120) * 100.0, 1) if amps120 else None,
        "amp_ge_20_pct": round(sum(1 for a in amps120 if a >= 2.0) / len(amps120) * 100.0, 1) if amps120 else None,
        "amp_ge_30_pct": round(sum(1 for a in amps120 if a >= 3.0) / len(amps120) * 100.0, 1) if amps120 else None,
        "t_valid_days": valid,
        "t_both_days": both,
        "t_both_pct": round(both / valid * 100.0, 1) if valid else None,
        "t_up_pct": round(up / valid * 100.0, 1) if valid else None,
        "t_down_pct": round(dn / valid * 100.0, 1) if valid else None,
        "t_both_per_month": round(both / valid * 21.0, 1) if valid else None,
        "pullback_probs_20d": probs,
        "ma20_touch_pct": round(touch_ma20 / max(1, touch_ma20_days) * 100.0, 0),
        "atr_used": _f(atr),
    }


def _split_lots(total_lots: int, weights: Sequence[int]) -> List[int]:
    if total_lots <= 0 or sum(weights) <= 0:
        return [0 for _ in weights]
    raw = [total_lots * w / sum(weights) for w in weights]
    base = [int(x) for x in raw]
    rem = total_lots - sum(base)
    order = sorted(range(len(weights)), key=lambda i: raw[i] - base[i], reverse=True)
    for i in order[:rem]:
        base[i] += 1
    return base


# ------------------------------------------------------------------ 单只标的的方案


def _build_stock_plan(
    target: Dict[str, str],
    stocks_by_key: Dict[Tuple[str, str], Dict[str, Any]],
    reports_dir: Path,
    root: Path,
    total_capital: float,
    weight_pct: float = MAX_WEIGHT_PCT,
    market: str = "A",
    lot_size: int = 100,
    fx_to_cny: float = 1.0,
    cost_rate: Optional[float] = None,
    currency: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    sym = target["symbol"]
    rep = _load_latest_report(reports_dir, sym, market)
    if not rep:
        return None
    ticker = rep.get("ticker") or {}
    quote = rep.get("quote") or {}
    tech = rep.get("technical") or {}
    plan = rep.get("action_plan") or {}
    valuation = rep.get("valuation") or {}
    name = str(ticker.get("name") or target.get("alias") or sym)
    nd = _price_nd(market)
    price = _f(quote.get("price"), nd) or 0.0
    if price <= 0:
        return None
    cur = str(currency or ticker.get("currency") or {"A": "CNY", "HK": "HKD", "US": "USD"}.get(market, "CNY")).upper()
    fx = float(fx_to_cny or 1.0)
    if fx <= 0:
        fx = 1.0
    lot = max(1, int(lot_size or 1))
    cr = float(COST_RATES_BY_MARKET.get(market, COST_RATE) if cost_rate is None else cost_rate)
    fmt = lambda v: f"{v:.{nd}f}"  # noqa: E731

    zone_low, zone_high = _parse_zone(plan.get("ideal_buy_zone"))
    if zone_low is None or zone_high is None:
        zone_low, zone_high = round(price * 0.975, nd), round(price * 0.995, nd)
    zone_low, zone_high = _round_price(zone_low, market), _round_price(zone_high, market)
    stop_loss = _f(plan.get("stop_loss_price"), nd) or round(price * 0.955, nd)
    target_price = _f(plan.get("target_price_conservative"), nd) or _f(valuation.get("analyst_target_mean"), nd)
    if target_price is None:
        target_price = _f(valuation.get("fair_value_mid"), nd)
    ma20 = _f(tech.get("ma20"), nd) or price
    ma60 = _f(tech.get("ma60"), nd) or price
    boll_lower = _f(tech.get("boll_lower"), nd) or zone_low
    boll_upper = _f(tech.get("boll_upper"), nd) or zone_high
    atr = _f(tech.get("atr14"), nd) or round(price * 0.02, nd)
    supports = [float(x) for x in (tech.get("support_levels") or []) if isinstance(x, (int, float))]
    resistances = [float(x) for x in (tech.get("resistance_levels") or []) if isinstance(x, (int, float))]

    kl = _load_kline(root, sym, market)
    kstats = _kline_stats(kl, atr)

    from .evolution import build_exit_plan, classify_market_regime

    regime_info = classify_market_regime(kl)
    entry_ref = (zone_low + zone_high) / 2.0 if (zone_low is not None and zone_high is not None and zone_high > 0) else price
    exit_plan = build_exit_plan(entry_ref, stop_loss, atr, target_price=target_price, market=market)

    # 单只预算 = min(总资金 × 仓位%, 总资金 × 单票上限 20%)；按该市场最小交易单位取整
    # A 股 100 股/手；港股按港交所每手股数；美股 1 股。金额统一按人民币口径（汇率折算）。
    weight = max(0.0, min(MAX_WEIGHT_PCT, float(weight_pct)))
    budget = round(total_capital * weight / 100.0, 0)
    lot_cost_cny = price * lot * fx
    total_lots = int(budget // lot_cost_cny) if lot_cost_cny > 0 else 0

    # 批次梯子：B1 买区上沿 / B2 买区下沿 / B3 强支撑（只在止损位之上才设）/ B4 右侧确认
    b1 = min(price, zone_high)
    b1_cond = (
        f"现价 {fmt(price)} 已在买区上沿 {fmt(zone_high)} 下方，可直接下首批"
        if price <= zone_high + 1e-9
        else f"挂条件单：回踩至买入区上沿 {fmt(zone_high)} 成交"
    )
    b2 = zone_low
    b2_cond = f"回踩至买入区下沿 {fmt(zone_low)}（约 {((zone_low / price) - 1) * 100:+.1f}%）挂单；不回到此价不买"

    min_b3_gap = max(0.8 * atr, price * 0.02)
    b3_ceil = zone_low - min_b3_gap
    cands: List[float] = [s for s in supports if stop_loss + 1e-9 < s <= b3_ceil]
    if stop_loss + 1e-9 < boll_lower <= b3_ceil:
        cands.append(boll_lower)
    if stop_loss + 1e-9 < ma60 <= b3_ceil:
        cands.append(ma60)
    b3 = _round_price(max(cands), market) if cands else None
    b3_cond = (
        f"深回踩至强支撑 {fmt(b3)}（仍在止损位 {fmt(stop_loss)} 上方）时触发；跌破止损位则取消"
        if b3 is not None
        else f"本标的不设第三档：买入区下沿 {fmt(zone_low)} 与止损位 {fmt(stop_loss)} 之间没有可用的日线强支撑（布林下轨 {fmt(boll_lower)}），该档并入右侧确认或留作现金；跌破止损位 {fmt(stop_loss)} 执行止损"
    )

    if price >= ma20 - 1e-9:
        res_level = min([r for r in resistances if r > price], default=boll_upper)
        b4 = _round_price(res_level, market)
        b4_cond = f"收盘放量突破 {fmt(b4)}（近端压力位）并站稳 3 个交易日后追加；不追高于触发价 2%"
    else:
        b4 = _round_price(ma20, market)
        b4_cond = f"日收盘重新站上 20 日均线 {fmt(b4)} 且 3 日不破后追加；不追高于触发价 2%"

    weights = [30, 35 if b3 is not None else 40] + ([15] if b3 is not None else [0]) + [20 if b3 is not None else 30]
    levels = [b1, b2, b3 if b3 is not None else None, b4]
    conds = [b1_cond, b2_cond, b3_cond, b4_cond]
    batch_names = ["第 1 批 · 试仓", "第 2 批 · 回踩主仓", "第 3 批 · 深回踩", "第 4 批 · 右侧确认"]
    lots_split = _split_lots(total_lots, weights)
    batches: List[Dict[str, Any]] = []
    planned_cost = 0.0
    for nm, w, lv, cond, lots in zip(batch_names, weights, levels, conds, lots_split):
        if w <= 0 or lv is None:
            batches.append({"name": nm, "weight_pct": 0, "price": None, "lots": 0, "shares": 0, "amount": 0.0, "amount_local": 0.0, "distance_pct": None, "condition": cond, "skipped": True})
            continue
        shares = lots * lot
        amt_local = round(shares * lv, 2)
        amt = round(shares * lv * fx, 0)
        planned_cost += amt
        batches.append(
            {
                "name": nm,
                "weight_pct": w,
                "price": _round_price(lv, market),
                "lots": lots,
                "shares": shares,
                "amount": amt,
                "amount_local": amt_local,
                "distance_pct": round((lv / price - 1) * 100.0, 2),
                "condition": cond,
                "skipped": False,
            }
        )

    # 做T：以最新收盘为锚，单边 0.4×ATR，按该市场最小报价单位取整；至少 3 个最小价位
    step_raw = T_ATR_K * atr
    tick = _tick_size(price, market)
    step = max(round(step_raw / tick) * tick, 3 * tick)
    step = round(step, nd)
    t_buy = round(price - step, nd)
    t_sell = round(price + step, nd)
    if total_lots > 0:
        t_lots = max(1, int(round(total_lots * T_POSITION_FRAC)))
        t_lots = min(t_lots, total_lots)
    else:
        t_lots = 0
    t_shares = t_lots * lot
    t_amount = round(t_shares * price * fx, 0)
    # 与双边触发统计一致：一轮完整做 T（t_buy 买、t_sell 卖）价差为 (t_sell - t_buy) = 2 * step
    gross = round(t_shares * max(t_sell - t_buy, step) * fx, 0)
    cost = round(t_amount * cr, 0)
    net = max(0.0, gross - cost) if t_shares > 0 else 0.0
    t_plan = {
        "anchor": price,
        "k_atr": T_ATR_K,
        "atr14": atr,
        "tick": tick,
        "step": round(step, nd),
        "step_pct": round(step / price * 100.0, 2),
        "buy_price": t_buy,
        "sell_price": t_sell,
        "lots": t_lots,
        "shares": t_shares,
        "amount": t_amount,
        "amount_local": round(t_shares * price, 0),
        "gross": gross,
        "gross_local": round(t_shares * max(t_sell - t_buy, step), 0),
        "cost": cost,
        "net": net,
        "net_pct_on_t": round(net / t_amount * 100.0, 2) if t_amount else None,
        "cost_rate_pct": round(cr * 100.0, 2),
    }

    div_yield = _f(quote.get("dividend_yield_pct")) or 0.0
    div_income = round(budget * div_yield / 100.0, 0)
    hz = stocks_by_key.get((sym, market)) or {}
    safe = rep.get("pillar_scores") or {}
    est_cost_local = total_lots * lot * price

    return {
        "symbol": sym,
        "name": name,
        "alias": target.get("alias") or name,
        "color": target.get("color") or "#2563eb",
        "market": market,
        "currency": cur,
        "lot_size": lot,
        "lot_unit": MARKET_LOT_UNIT.get(market, "股"),
        "fx_to_cny": round(fx, 4),
        "price_nd": nd,
        "cost_rate_pct": round(cr * 100.0, 2),
        "price": price,
        "change_pct": _f(quote.get("change_pct")),
        "rating": rep.get("rating") or "",
        "overall_score": _f(rep.get("overall_score")),
        "pillars": {
            "基本面质量": _f(safe.get("基本面质量")),
            "估值性价比": _f(safe.get("估值性价比")),
            "技术面趋势": _f(safe.get("技术面趋势")),
            "财务安全度": _f(safe.get("财务安全度")),
            "资金与催化": _f(safe.get("资金与催化")),
        },
        "horizons": {
            "h_short": (hz.get("h_short") or {}).get("score"),
            "h_mid": (hz.get("h_mid") or {}).get("score"),
            "h_long": (hz.get("h_long") or {}).get("score"),
        },
        "report_href": hz.get("report_href") or "",
        "pe_ttm": _f(quote.get("pe_ttm")),
        "pb": _f(quote.get("pb")),
        "dividend_yield_pct": div_yield,
        "dividend_income": div_income,
        "budget": round(budget, 0),
        "weight_pct": round(weight, 2),
        "total_capital": round(total_capital, 0),
        "total_lots": total_lots,
        "total_shares": total_lots * lot,
        "est_full_cost": round(est_cost_local * fx, 0),
        "est_full_cost_local": round(est_cost_local, 0),
        "zone_low": round(zone_low, nd),
        "zone_high": round(zone_high, nd),
        "stop_loss": round(stop_loss, nd),
        "stop_loss_pct": round((stop_loss / price - 1) * 100.0, 2),
        "target_price": round(target_price, nd) if target_price else None,
        "target_upside_pct": round((target_price / price - 1) * 100.0, 1) if target_price else None,
        "ma5": _f(tech.get("ma5"), nd), "ma20": ma20, "ma60": ma60,
        "boll_lower": boll_lower, "boll_upper": boll_upper,
        "vwap20": _f(tech.get("vwap20"), nd),
        "supports": supports, "resistances": resistances,
        "atr14": atr,
        "atr_pct": round(atr / price * 100.0, 2),
        "trend_status": tech.get("trend_status") or "",
        "batches": batches,
        "planned_cost": round(planned_cost, 0),
        "t": t_plan,
        "t_stats": kstats,
        "regime": regime_info,
        "exit_plan": exit_plan,
    }


# ------------------------------------------------------------------ 组合层


def build_capital_plan(
    stocks: Sequence[Dict[str, Any]],
    reports_dir: Path,
    root: Optional[Path] = None,
    total_capital: float = DEFAULT_TOTAL,
) -> Dict[str, Any]:
    root = root or reports_dir.parent
    by_key: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for s in stocks:
        by_key[(str(s.get("symbol") or ""), str(s.get("market") or ""))] = s

    plans: List[Dict[str, Any]] = []
    for t in TARGETS:
        sp = _build_stock_plan(t, by_key, reports_dir, root, total_capital)
        if sp:
            plans.append(sp)
    if not plans:
        return {"ok": False, "reason": "四只标的的最新研报缺失，无法生成建仓计划"}

    invested = sum(p["est_full_cost"] for p in plans)
    cash = total_capital - invested
    div_total = sum(p["dividend_income"] for p in plans)
    cash_income = cash * CASH_YIELD_PCT / 100.0
    target_income = total_capital * TARGET_ANNUAL_PCT / 100.0

    # 做T单次净收益按四只平均估算（每只单次动用底仓 10%）
    avg_t_net = sum(p["t"]["net"] for p in plans) / len(plans)
    avg_t_amount = sum(p["t"]["amount"] for p in plans) / len(plans)
    t_scenarios = []
    for label, per_month in (("保守", 2), ("中性", 5), ("积极", 9)):
        t_annual = round(per_month * 12 * avg_t_net, 0)
        defensive = round(div_total + cash_income + t_annual, 0)
        need_price = max(0.0, round(target_income - defensive, 0))
        t_scenarios.append(
            {
                "label": label,
                "per_month": per_month,
                "t_annual": t_annual,
                "defensive": defensive,
                "defensive_pct": round(defensive / total_capital * 100.0, 2),
                "need_price": need_price,
                "need_price_pct_total": round(need_price / total_capital * 100.0, 2),
                "need_price_pct_invested": round(need_price / invested * 100.0, 2) if invested else None,
            }
        )

    max_stop_loss = round(sum(p["est_full_cost"] * abs(p["stop_loss_pct"]) / 100.0 for p in plans), 0)
    stop_loss_pct_of_total = round(max_stop_loss / total_capital * 100.0, 2)
    weighted_div_yield = round(div_total / invested * 100.0, 2) if invested else None
    upsides = [p["target_upside_pct"] for p in plans if p.get("target_upside_pct") is not None]
    target_upside_avg = round(mean(upsides), 1) if upsides else None
    stop_table = [
        {
            "symbol": p["symbol"], "name": p["name"], "price": p["price"],
            "stop_loss": p["stop_loss"], "stop_loss_pct": p["stop_loss_pct"],
            "est_loss_at_full": round(p["est_full_cost"] * abs(p["stop_loss_pct"]) / 100.0, 0),
        }
        for p in plans
    ]
    return {
        "ok": True,
        "generated_from": "reports/*_A_*.json + .cache/A_*.json",
        "assumptions": {
            "total_capital": total_capital,
            "max_weight_pct": MAX_WEIGHT_PCT,
            "target_annual_pct": TARGET_ANNUAL_PCT,
            "t_atr_k": T_ATR_K,
            "t_position_frac": T_POSITION_FRAC,
            "cost_rate_pct": round(COST_RATE * 100.0, 2),
            "cash_yield_pct": CASH_YIELD_PCT,
            "div_tax_note": DIV_TAX_NOTE,
        },
        "summary": {
            "total_capital": total_capital,
            "invested": round(invested, 0),
            "invested_pct": round(invested / total_capital * 100.0, 2),
            "cash": round(cash, 0),
            "cash_pct": round(cash / total_capital * 100.0, 2),
            "annual_dividend": round(div_total, 0),
            "annual_dividend_pct_total": round(div_total / total_capital * 100.0, 2),
            "weighted_div_yield": weighted_div_yield,
            "cash_income": round(cash_income, 0),
            "target_income": round(target_income, 0),
            "avg_t_net": round(avg_t_net, 0),
            "avg_t_amount": round(avg_t_amount, 0),
            "max_stop_loss": max_stop_loss,
            "stop_loss_pct_of_total": stop_loss_pct_of_total,
            "target_upside_avg_pct": target_upside_avg,
        },
        "t_scenarios": t_scenarios,
        "stop_table": stop_table,
        "stocks": plans,
        "rules": {
            "entry_time": [
                "9:30–10:00 不追单：开盘 30 分钟情绪波动最大，除非价格已低于 B1 触发价，否则只看不动。",
                "10:00–11:30 / 13:30–14:30 挂条件单：在分批买入价上挂限价单，让价格来找你。",
                "14:45–14:55 收盘确认：若当天盘中跌破止损位，但收盘拉回，按收盘价判断；收盘仍跌破 → 次日执行减仓。",
                "每周只检查一次是否触发下一批，不因盘中波动临时改变计划。",
            ],
            "t_time": [
                "9:30–10:00 早盘冲高：只做「反T」——高开冲高到 +0.4×ATR 附近，先卖出 T 仓位，回落再买回。",
                "10:00–11:00 回踩低吸：只做「正T」——回踩到 −0.4×ATR 附近，先买入，反弹到中轴或 +0.4×ATR 卖出等量底仓。",
                "13:00–14:00 午后延续：补做早盘未成交的一侧；若上午已做完一次，下午不再动。",
                "14:30–14:55 尾盘清算：未完成的 T 单全部按纪律处理（正T未涨就卖回底仓等量，反T未回落就买回），不把 T 仓位留成隔夜加仓。",
            ],
            "t_discipline": [
                "做T只用底仓的 10%（每只约 60 万），总持仓永远不超过目标底仓，不借 T 加杠杆。",
                "价差必须覆盖来回成本约 0.14%（佣金万 2.5×2 + 卖出印花税 0.05% + 过户费与滑点）；不够就不做。",
                "一天最多做 1 次；连续 2 次做T失败，停手 1 天，检查是否趋势单边（单边下跌不做正T）。",
                "财报披露日、分红除权除息日、重大公告当日不做T（价格跳空、除权会让格子失效）。",
                "涨停/跌停封板附近不挂单；流动性差的时段不挂大单。",
                "每次 T 完成后把该股「底仓成本价」下调，记录在案；成本下移是安全垫，不是加仓理由。",
            ],
            "dividend_reinvest": [
                "分红到账后先看 4 只标的的「市值 vs 600 万上限」：谁因下跌/除权低于 600 万，就用分红把它补回 600 万（优先补股息率高且仍在买区内的）。",
                "若 4 只都已达到 600 万上限，分红不追高，转入现金池（国债逆回购/货基），留给下一轮回踩的买点或做T。",
                "红利税按长期持有（>1 年）免税估算；不要在分红前一个月内为博分红买入。",
            ],
            "risk": [
                "单只投入永不超过 600 万（20%）；总持仓不超过 80%（2400 万），至少保留 20% 现金垫。",
                "收盘价跌破止损位：次日不补仓；已建仓位先减半；3 个交易日内未收回止损位之上则清仓。",
                "组合浮亏达到总资金 3%（90 万）：暂停一切加仓与做T；达到 5%（150 万）：总仓位降到 60% 以下，只保留股息率最高、未破止损的两只。",
                "每年分红 + 做T + 现金利息形成「安全垫」，先按上表情景把防守收益记在账上；安全垫只用来抵御波动，不提前消费。",
            ],
        },
    }


# ------------------------------------------------------------------ 单股通用入口（可复用）


def _default_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _load_manifest_stocks(root: Path) -> List[Dict[str, Any]]:
    fp = root / "docs" / "manifest.json"
    if not fp.exists():
        return []
    try:
        return json.loads(fp.read_text(encoding="utf-8")).get("stocks") or []
    except Exception:
        return []


def _market_for_symbol(symbol: str, stocks: Sequence[Dict[str, Any]], reports_dir: Path, market: Optional[str] = None) -> str:
    if market:
        return str(market).upper()
    sym = str(symbol)
    for s in stocks:
        if str(s.get("symbol") or "") == sym:
            return str(s.get("market") or "A").upper()
    for mk in ("A", "HK", "US"):
        if list(reports_dir.glob(f"{sym}_{mk}_*.json")):
            return mk
    return "A"


def _lot_size_for(symbol: str, market: str) -> int:
    if market == "US":
        return 1
    if market == "HK":
        return int(_load_hk_board_lots().get(str(symbol).zfill(5), 100))
    return 100


def build_single_stock_plan(
    symbol: str,
    stocks: Optional[Sequence[Dict[str, Any]]] = None,
    reports_dir: Optional[Path] = None,
    root: Optional[Path] = None,
    total_capital: float = DEFAULT_TOTAL,
    weight_pct: float = MAX_WEIGHT_PCT,
    market: Optional[str] = None,
    lot_size: Optional[int] = None,
    fx_rates: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """任意单只自选股（A/HK/US）的建仓 + 做T计划（可复用计算入口）。

    参数：
      symbol        股票代码（如 600519 / 00700 / NVDA）
      stocks        manifest 里的股票行（可省略，自动读 docs/manifest.json）
      reports_dir   研报目录（默认 <root>/reports）
      root          项目根目录（默认自动推断）
      total_capital 总资金（人民币元）
      weight_pct    该股占总资金比例（%，自动封顶 20%）
      market        市场 A/HK/US；省略时按 manifest/研报自动识别
      lot_size      最小交易单位（A=100股/手；HK=每手股数；US=1股）；省略自动取
      fx_rates      汇率 {币种: 折人民币}；省略时实时拉取并兜底
    返回 {"ok": True, "plan": {...}} 或 {"ok": False, "reason": "..."}。
    """
    root = Path(root) if root else _default_root()
    reports_dir = Path(reports_dir) if reports_dir else root / "reports"
    if total_capital is None or not math.isfinite(float(total_capital)) or float(total_capital) <= 0:
        return {"ok": False, "reason": "总资金必须大于 0"}
    if stocks is None:
        stocks = _load_manifest_stocks(root)
    mk = _market_for_symbol(str(symbol), stocks, reports_dir, market)
    by_key: Dict[Tuple[str, str], Dict[str, Any]] = {}
    row: Optional[Dict[str, Any]] = None
    for s in stocks:
        by_key[(str(s.get("symbol") or ""), str(s.get("market") or "A"))] = s
        if str(s.get("symbol") or "") == str(symbol) and str(s.get("market") or "A").upper() == mk:
            row = s
    if row is None:
        row = {}
    cur = str(row.get("currency") or {"A": "CNY", "HK": "HKD", "US": "USD"}.get(mk, "CNY")).upper()
    lots = int(lot_size) if lot_size else _lot_size_for(str(symbol), mk)
    fx_map = _resolve_fx(fx_rates)
    fx = float(fx_map.get(cur, 1.0))
    target = {
        "symbol": str(symbol),
        "alias": str(row.get("name") or symbol),
        "color": str(row.get("sector_color") or "#2563eb"),
    }
    plan = _build_stock_plan(target, by_key, reports_dir, root, float(total_capital), float(weight_pct), mk, lots, fx, currency=cur)
    if not plan:
        return {"ok": False, "reason": f"未找到 {symbol}（{mk}）的最新研报或有效价格，无法计算"}
    return {"ok": True, "plan": plan, "assumptions": _assumptions(float(total_capital), fx_map)}


def _assumptions(total_capital: float, fx_rates: Optional[Dict[str, float]] = None) -> Dict[str, Any]:
    return {
        "total_capital": float(total_capital),
        "max_weight_pct": MAX_WEIGHT_PCT,
        "target_annual_pct": TARGET_ANNUAL_PCT,
        "t_atr_k": T_ATR_K,
        "t_position_frac": T_POSITION_FRAC,
        "cost_rate_pct": round(COST_RATE * 100.0, 2),
        "cost_rates_by_market_pct": {k: round(v * 100.0, 2) for k, v in COST_RATES_BY_MARKET.items()},
        "cash_yield_pct": CASH_YIELD_PCT,
        "fx_to_cny": dict(fx_rates or DEFAULT_FX_TO_CNY),
        "div_tax_note": DIV_TAX_NOTE,
    }


def build_all_stock_plans(
    stocks: Sequence[Dict[str, Any]],
    reports_dir: Path,
    root: Optional[Path] = None,
    total_capital: float = DEFAULT_TOTAL,
    weight_pct: float = MAX_WEIGHT_PCT,
    fx_rates: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """对自选股中每一只（A 股 / 港股 / 美股）单独生成计算计划（默认每只按总资金 20% 顶格）。"""
    root = Path(root) if root else Path(reports_dir).parent
    reports_dir = Path(reports_dir)
    fx_map = _resolve_fx(fx_rates)
    hk_lots = _load_hk_board_lots()
    by_key: Dict[Tuple[str, str], Dict[str, Any]] = {
        (str(s.get("symbol") or ""), str(s.get("market") or "A")): s for s in stocks
    }
    plans: List[Dict[str, Any]] = []
    failed: List[Dict[str, str]] = []
    seen = set()
    market_counts: Dict[str, int] = {}
    for s in stocks:
        sym = str(s.get("symbol") or "")
        mkt = str(s.get("market") or "A").upper()
        if not sym or (mkt, sym) in seen:
            continue
        seen.add((mkt, sym))
        if mkt == "US":
            lot = 1
        elif mkt == "HK":
            lot = int(hk_lots.get(sym.zfill(5), 100))
        else:
            lot = 100
        cur = str(s.get("currency") or {"A": "CNY", "HK": "HKD", "US": "USD"}.get(mkt, "CNY")).upper()
        fx = float(fx_map.get(cur, 1.0))
        target = {
            "symbol": sym,
            "alias": str(s.get("name") or sym),
            "color": str(s.get("sector_color") or "#2563eb"),
        }
        try:
            plan = _build_stock_plan(target, by_key, reports_dir, root, float(total_capital), float(weight_pct), mkt, lot, fx, currency=cur)
        except Exception as exc:  # 单只失败不影响其他股票
            failed.append({"symbol": sym, "market": mkt, "name": str(s.get("name") or ""), "reason": f"{type(exc).__name__}: {exc}"})
            continue
        if plan:
            plan["sector_name"] = s.get("sector_name") or ""
            plan["sector_id"] = s.get("sector_id") or ""
            plans.append(plan)
            market_counts[mkt] = market_counts.get(mkt, 0) + 1
        else:
            failed.append({"symbol": sym, "market": mkt, "name": str(s.get("name") or ""), "reason": "缺少最新研报或价格"})
    plans.sort(key=lambda x: (x.get("overall_score") or 0.0), reverse=True)
    return {
        "ok": bool(plans),
        "generated_from": "reports/*_{A,HK,US}_*.json + .cache/{A,HK,US}_*.json",
        "assumptions": _assumptions(float(total_capital), fx_map),
        "plans": plans,
        "failed": failed,
        "count": len(plans),
        "market_counts": market_counts,
    }


if __name__ == "__main__":  # 自检：python -m stock_research.strategies.capital_plan [--symbol 600519 --market A --total 30000000 --weight 20]
    import argparse

    ap = argparse.ArgumentParser(description="大资金建仓与做T策略（单股通用 A/HK/US / 四只组合示例）")
    ap.add_argument("--symbol", help="单股代码；省略则打印四只组合示例")
    ap.add_argument("--market", help="市场 A/HK/US；省略自动识别")
    ap.add_argument("--total", type=float, default=DEFAULT_TOTAL, help="总资金（人民币元），默认 3000 万")
    ap.add_argument("--weight", type=float, default=MAX_WEIGHT_PCT, help="单股仓位 %%（上限 20）")
    ap.add_argument("--json", action="store_true", help="输出完整 JSON")
    args = ap.parse_args()

    rd = _default_root()
    stocks = _load_manifest_stocks(rd)
    if args.symbol:
        res = build_single_stock_plan(args.symbol, stocks, rd / "reports", rd, args.total, args.weight, market=args.market)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2, default=str))
        elif res.get("ok"):
            p = res["plan"]
            print(f"{p['name']} {p['symbol']}（{p['market']} · {p['currency']}）现价 {p['price']} | 预算 {p['budget']:,.0f} 元 → {p['total_lots']} {p['lot_unit']}（{p['total_shares']:,} 股）| 年股息 {p['dividend_income']:,.0f} 元 | 汇率 {p['fx_to_cny']}")
            print("  入场区", p["zone_low"], "~", p["zone_high"], "| 止损", p["stop_loss"], f"({p['stop_loss_pct']:+.2f}%)", "| 目标", p["target_price"], f"({p['target_upside_pct']:+.1f}%)")
            for b in p["batches"]:
                print("  ", b["name"], b["weight_pct"], b["price"], f"{b['lots']} {p['lot_unit']}", b["amount"], "元(CNY)", b["condition"])
            print("  做T:", p["t"])
            print("  日线统计:", {k: p["t_stats"].get(k) for k in ("t_both_pct", "t_both_per_month", "avg_amp_120", "pullback_probs_20d")})
        else:
            print("失败：", res.get("reason"))
    else:
        rep = build_capital_plan(stocks, rd / "reports", rd, args.total)
        print("ok:", rep.get("ok"))
        if rep.get("ok"):
            s = rep["summary"]
            print({k: s[k] for k in ("invested", "cash", "annual_dividend", "annual_dividend_pct_total", "weighted_div_yield", "avg_t_net", "max_stop_loss")})
            for p in rep["stocks"]:
                print(p["name"], p["price"], "lots", p["total_lots"], "batches", [(b["name"], b["price"], b["lots"], b["weight_pct"]) for b in p["batches"]])
                print("  T:", p["t"], "| t_stats:", {k: p["t_stats"].get(k) for k in ("t_both_pct", "t_both_per_month", "avg_amp_120", "pullback_probs_20d")})