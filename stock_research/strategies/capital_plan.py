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
COST_RATE = 0.0014      # 一次做T来回成本：佣金万2.5×2 + 印花税0.05% + 过户费 + 滑点缓冲 ≈ 0.14%
CASH_YIELD_PCT = 1.5    # 现金池（国债逆回购/货基）按年化 1.5% 估
DIV_TAX_NOTE = "A 股红利税：持股满 1 年免征；1 个月至 1 年按 10%；不满 1 个月按 20%。长期持有按免税估算。"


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

    # 近 120 日盘中触及 MA20 的天数占比
    closes = [float(x["close"]) for x in kl]
    touch_ma20 = 0
    for i in range(max(19, n - 120), n):
        ma20 = sum(closes[i - 19 : i + 1]) / 20.0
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
        "ma20_touch_pct": round(touch_ma20 / 120.0 * 100.0, 0),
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
    price = _f(quote.get("price")) or 0.0
    if price <= 0:
        return None

    zone_low, zone_high = _parse_zone(plan.get("ideal_buy_zone"))
    if zone_low is None or zone_high is None:
        zone_low, zone_high = round(price * 0.975, 2), round(price * 0.995, 2)
    stop_loss = _f(plan.get("stop_loss_price")) or round(price * 0.955, 2)
    target_price = _f(plan.get("target_price_conservative")) or _f(valuation.get("analyst_target_mean"))
    if target_price is None:
        target_price = _f(valuation.get("fair_value_mid"))
    ma20 = _f(tech.get("ma20")) or price
    ma60 = _f(tech.get("ma60")) or price
    boll_lower = _f(tech.get("boll_lower")) or zone_low
    boll_upper = _f(tech.get("boll_upper")) or zone_high
    atr = _f(tech.get("atr14")) or round(price * 0.02, 2)
    supports = [float(x) for x in (tech.get("support_levels") or []) if isinstance(x, (int, float))]
    resistances = [float(x) for x in (tech.get("resistance_levels") or []) if isinstance(x, (int, float))]

    kl = _load_kline(root, sym, market)
    kstats = _kline_stats(kl, atr)

    # 单只预算 = min(总资金 × 仓位%, 总资金 × 单票上限 20%)；按 100 股（1 手）整数倍取整
    weight = max(0.0, min(MAX_WEIGHT_PCT, float(weight_pct)))
    budget = round(total_capital * weight / 100.0, 0)
    lot_cost = price * 100.0
    total_lots = int(budget // lot_cost) if lot_cost > 0 else 0

    # 批次梯子：B1 买区上沿 / B2 买区下沿 / B3 强支撑（只在止损位之上才设）/ B4 右侧确认
    b1 = min(price, zone_high)
    b1_cond = (
        f"现价 {price:.2f} 已在买区上沿 {zone_high:.2f} 下方，可直接下首批"
        if price <= zone_high + 1e-9
        else f"挂条件单：回踩至买入区上沿 {zone_high:.2f} 成交"
    )
    b2 = zone_low
    b2_cond = f"回踩至买入区下沿 {zone_low:.2f}（约 {((zone_low / price) - 1) * 100:+.1f}%）挂单；不回到此价不买"

    cands: List[float] = [s for s in supports if stop_loss + 1e-9 < s < zone_low - 1e-9]
    if stop_loss + 1e-9 < boll_lower < zone_low - 1e-9:
        cands.append(boll_lower)
    if stop_loss + 1e-9 < ma60 < zone_low - 1e-9:
        cands.append(ma60)
    b3 = round(max(cands), 2) if cands else None
    b3_cond = (
        f"深回踩至强支撑 {b3:.2f}（仍在止损位 {stop_loss:.2f} 上方）时触发；跌破止损位则取消"
        if b3 is not None
        else f"本标的不设第三档：布林下轨/次级支撑（{min([boll_lower] + supports):.2f} 附近）低于止损位 {stop_loss:.2f}，留给止损纪律；这一档并入右侧确认或留作现金"
    )

    if price >= ma20 - 1e-9:
        res_level = min([r for r in resistances if r > price], default=boll_upper)
        b4 = round(res_level, 2)
        b4_cond = f"收盘放量突破 {b4:.2f}（近端压力位）并站稳 3 个交易日后追加；不追高于触发价 2%"
    else:
        b4 = round(ma20, 2)
        b4_cond = f"日收盘重新站上 20 日均线 {b4:.2f} 且 3 日不破后追加；不追高于触发价 2%"

    weights = [30, 35 if b3 is not None else 40] + ([15] if b3 is not None else [0]) + [20 if b3 is not None else 30]
    levels = [b1, b2, b3 if b3 is not None else None, b4]
    conds = [b1_cond, b2_cond, b3_cond, b4_cond]
    batch_names = ["第 1 批 · 试仓", "第 2 批 · 回踩主仓", "第 3 批 · 深回踩", "第 4 批 · 右侧确认"]
    lots_split = _split_lots(total_lots, weights)
    batches: List[Dict[str, Any]] = []
    planned_cost = 0.0
    for nm, w, lv, cond, lots in zip(batch_names, weights, levels, conds, lots_split):
        if w <= 0 or lv is None:
            batches.append({"name": nm, "weight_pct": 0, "price": None, "lots": 0, "amount": 0.0, "distance_pct": None, "condition": cond, "skipped": True})
            continue
        amt = round(lots * 100.0 * lv, 0)
        planned_cost += amt
        batches.append(
            {
                "name": nm,
                "weight_pct": w,
                "price": round(lv, 2),
                "lots": lots,
                "shares": lots * 100,
                "amount": amt,
                "distance_pct": round((lv / price - 1) * 100.0, 2),
                "condition": cond,
                "skipped": False,
            }
        )

    # 做T：以最新收盘为锚，单边 0.4×ATR（按 0.01 取整，银行股至少 0.03 元保证覆盖成本）
    step_raw = T_ATR_K * atr
    tick = 0.01
    step = max(round(step_raw / tick) * tick, 3 * tick)
    t_buy = round(price - step, 2)
    t_sell = round(price + step, 2)
    if total_lots > 0:
        t_lots = max(1, int(round(total_lots * T_POSITION_FRAC)))
        t_lots = min(t_lots, total_lots)
    else:
        t_lots = 0
    t_shares = t_lots * 100
    t_amount = round(t_shares * price, 0)
    gross = round(t_shares * step, 0)
    cost = round(t_amount * COST_RATE, 0)
    net = max(0.0, gross - cost) if t_shares > 0 else 0.0
    t_plan = {
        "anchor": price,
        "k_atr": T_ATR_K,
        "atr14": atr,
        "step": round(step, 2),
        "step_pct": round(step / price * 100.0, 2),
        "buy_price": t_buy,
        "sell_price": t_sell,
        "lots": t_lots,
        "shares": t_shares,
        "amount": t_amount,
        "gross": gross,
        "cost": cost,
        "net": net,
        "net_pct_on_t": round(net / t_amount * 100.0, 2) if t_amount else None,
        "cost_rate_pct": round(COST_RATE * 100.0, 2),
    }

    div_yield = _f(quote.get("dividend_yield_pct")) or 0.0
    div_income = round(budget * div_yield / 100.0, 0)
    hz = stocks_by_key.get((sym, market)) or {}
    safe = rep.get("pillar_scores") or {}

    return {
        "symbol": sym,
        "name": name,
        "alias": target.get("alias") or name,
        "color": target.get("color") or "#2563eb",
        "market": "A",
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
        "total_shares": total_lots * 100,
        "est_full_cost": round(total_lots * 100 * price, 0),
        "zone_low": round(zone_low, 2),
        "zone_high": round(zone_high, 2),
        "stop_loss": round(stop_loss, 2),
        "stop_loss_pct": round((stop_loss / price - 1) * 100.0, 2),
        "target_price": round(target_price, 2) if target_price else None,
        "target_upside_pct": round((target_price / price - 1) * 100.0, 1) if target_price else None,
        "ma5": _f(tech.get("ma5")), "ma20": ma20, "ma60": ma60,
        "boll_lower": boll_lower, "boll_upper": boll_upper,
        "vwap20": _f(tech.get("vwap20")),
        "supports": supports, "resistances": resistances,
        "atr14": atr,
        "atr_pct": round(atr / price * 100.0, 2),
        "trend_status": tech.get("trend_status") or "",
        "batches": batches,
        "planned_cost": round(planned_cost, 0),
        "t": t_plan,
        "t_stats": kstats,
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
    target_upside_avg = round(mean([p["target_upside_pct"] for p in plans if p.get("target_upside_pct") is not None]), 1) if plans else None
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


def build_single_stock_plan(
    symbol: str,
    stocks: Optional[Sequence[Dict[str, Any]]] = None,
    reports_dir: Optional[Path] = None,
    root: Optional[Path] = None,
    total_capital: float = DEFAULT_TOTAL,
    weight_pct: float = MAX_WEIGHT_PCT,
    market: str = "A",
) -> Dict[str, Any]:
    """任意单只 A 股的建仓 + 做T计划（可复用计算入口）。

    参数：
      symbol        股票代码（如 600519）
      stocks        manifest 里的股票行（可省略，自动读 docs/manifest.json）
      reports_dir   研报目录（默认 <root>/reports）
      root          项目根目录（默认自动推断）
      total_capital 总资金（元）
      weight_pct    该股占总资金比例（%，自动封顶 20%）
    返回 {"ok": True, "plan": {...}} 或 {"ok": False, "reason": "..."}。
    与四只组合示例使用完全相同的一套计算逻辑（研报 action_plan + 日线滚动统计）。
    """
    root = Path(root) if root else _default_root()
    reports_dir = Path(reports_dir) if reports_dir else root / "reports"
    if total_capital is None or not math.isfinite(float(total_capital)) or float(total_capital) <= 0:
        return {"ok": False, "reason": "总资金必须大于 0"}
    if stocks is None:
        stocks = _load_manifest_stocks(root)
    by_key: Dict[Tuple[str, str], Dict[str, Any]] = {}
    row: Optional[Dict[str, Any]] = None
    for s in stocks:
        by_key[(str(s.get("symbol") or ""), str(s.get("market") or "A"))] = s
        if str(s.get("symbol") or "") == str(symbol) and str(s.get("market") or "A") == market:
            row = s
    if row is None:
        row = {}
    target = {
        "symbol": str(symbol),
        "alias": str(row.get("name") or symbol),
        "color": str(row.get("sector_color") or "#2563eb"),
    }
    plan = _build_stock_plan(target, by_key, reports_dir, root, float(total_capital), float(weight_pct), market)
    if not plan:
        return {"ok": False, "reason": f"未找到 {symbol} 的最新研报或有效价格，无法计算"}
    return {"ok": True, "plan": plan, "assumptions": _assumptions(float(total_capital))}


def _assumptions(total_capital: float) -> Dict[str, Any]:
    return {
        "total_capital": float(total_capital),
        "max_weight_pct": MAX_WEIGHT_PCT,
        "target_annual_pct": TARGET_ANNUAL_PCT,
        "t_atr_k": T_ATR_K,
        "t_position_frac": T_POSITION_FRAC,
        "cost_rate_pct": round(COST_RATE * 100.0, 2),
        "cash_yield_pct": CASH_YIELD_PCT,
        "div_tax_note": DIV_TAX_NOTE,
    }


def build_all_stock_plans(
    stocks: Sequence[Dict[str, Any]],
    reports_dir: Path,
    root: Optional[Path] = None,
    total_capital: float = DEFAULT_TOTAL,
    weight_pct: float = MAX_WEIGHT_PCT,
) -> Dict[str, Any]:
    """对股票池中每一只 A 股单独生成计算计划（默认每只按总资金 20% 顶格）。"""
    root = Path(root) if root else Path(reports_dir).parent
    reports_dir = Path(reports_dir)
    by_key: Dict[Tuple[str, str], Dict[str, Any]] = {
        (str(s.get("symbol") or ""), str(s.get("market") or "A")): s for s in stocks
    }
    plans: List[Dict[str, Any]] = []
    failed: List[Dict[str, str]] = []
    seen = set()
    for s in stocks:
        if str(s.get("market") or "A") != "A":
            continue
        sym = str(s.get("symbol") or "")
        if not sym or sym in seen:
            continue
        seen.add(sym)
        target = {
            "symbol": sym,
            "alias": str(s.get("name") or sym),
            "color": str(s.get("sector_color") or "#2563eb"),
        }
        try:
            plan = _build_stock_plan(target, by_key, reports_dir, root, float(total_capital), float(weight_pct), "A")
        except Exception as exc:  # 单只失败不影响其他股票
            failed.append({"symbol": sym, "name": str(s.get("name") or ""), "reason": f"{type(exc).__name__}: {exc}"})
            continue
        if plan:
            plan["sector_name"] = s.get("sector_name") or ""
            plan["sector_id"] = s.get("sector_id") or ""
            plans.append(plan)
        else:
            failed.append({"symbol": sym, "name": str(s.get("name") or ""), "reason": "缺少最新研报或价格"})
    plans.sort(key=lambda x: (x.get("overall_score") or 0.0), reverse=True)
    return {
        "ok": bool(plans),
        "generated_from": "reports/*_A_*.json + .cache/A_*.json",
        "assumptions": _assumptions(float(total_capital)),
        "plans": plans,
        "failed": failed,
        "count": len(plans),
    }


if __name__ == "__main__":  # 自检：python -m stock_research.strategies.capital_plan [--symbol 600519 --total 30000000 --weight 20]
    import argparse

    ap = argparse.ArgumentParser(description="大资金建仓与做T策略（单股通用 / 四只组合）")
    ap.add_argument("--symbol", help="单股代码；省略则打印四只组合示例")
    ap.add_argument("--total", type=float, default=DEFAULT_TOTAL, help="总资金（元），默认 3000 万")
    ap.add_argument("--weight", type=float, default=MAX_WEIGHT_PCT, help="单股仓位 %%（上限 20）")
    ap.add_argument("--json", action="store_true", help="输出完整 JSON")
    args = ap.parse_args()

    rd = _default_root()
    stocks = _load_manifest_stocks(rd)
    if args.symbol:
        res = build_single_stock_plan(args.symbol, stocks, rd / "reports", rd, args.total, args.weight)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2, default=str))
        elif res.get("ok"):
            p = res["plan"]
            print(f"{p['name']} {p['symbol']} 现价 {p['price']} | 预算 {p['budget']:,.0f} 元 → {p['total_lots']} 手 | 年股息 {p['dividend_income']:,.0f} 元")
            print("  入场区", p["zone_low"], "~", p["zone_high"], "| 止损", p["stop_loss"], f"({p['stop_loss_pct']:+.2f}%)", "| 目标", p["target_price"], f"({p['target_upside_pct']:+.1f}%)")
            for b in p["batches"]:
                print("  ", b["name"], b["weight_pct"], b["price"], b["lots"], "手", b["amount"], "元", b["condition"] if not b.get("skipped") else b["condition"])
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