"""商品价格敏感性引擎：把「原料价格」翻译成「盈利 / PE / 股息率 / 临界价格」。

为什么必须做这一层：
板块页能显示布伦特 83 美元，但回答不了「如果回到 70，这家公司还便宜吗」。
本模块用当期财报校准一个线性弹性，再把不同价格情景下的盈利、PE、股息率算出来，
让「越跌越便宜」和「越跌越贵」这两种相反结论可以被同一个公式检验。

模型假设（必须明确，且全部可在 yaml 里改）：
    净利(P) = k × (P − 单位成本)
    k       = 当期净利 / (当期价格 − 单位成本)
即假设利润全部由上游价差驱动、其余业务与费用视为不变。
这是弹性估算，不是盈利预测；成本或产量发生结构性变化时必须重新校准。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml


def load_models(cfg: Any) -> Dict[str, Any]:
    """加载 sectors/commodity_models.yaml。"""
    path = Path(getattr(cfg, "root_dir", Path("."))) / "sectors" / "commodity_models.yaml"
    if not path.exists():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _num(val: Any) -> Optional[float]:
    try:
        if val is None or val == "":
            return None
        return float(val)
    except (TypeError, ValueError):
        return None


def build_sensitivity(
    params: Dict[str, Any],
    current_price: Optional[float],
    market_cap_yi: Optional[float],
    net_profit_yi: Optional[float],
) -> Optional[Dict[str, Any]]:
    """根据公司参数与当期财务，生成价格情景表与临界价。

    params 需包含：cost_per_unit、payout_ratio、scenarios，可选 dividend_target_yi、yield_target_pct。
    current_price 为驱动指标（如布伦特）的实时值。
    """
    cost = _num(params.get("cost_per_unit"))
    payout = _num(params.get("payout_ratio"))
    scenarios = params.get("scenarios") or []
    p0 = _num(current_price)
    mcap = _num(market_cap_yi)
    np0 = _num(net_profit_yi)

    if cost is None or not scenarios or p0 is None or mcap is None or np0 is None:
        return None
    if p0 <= cost or np0 <= 0 or mcap <= 0:
        return None

    k = np0 / (p0 - cost)  # 亿元净利 / 单位价格
    rows: List[Dict[str, Any]] = []
    for raw in scenarios:
        price = _num(raw)
        if price is None:
            continue
        profit = k * (price - cost)
        pe = mcap / profit if profit > 0 else None
        div = profit * payout if payout else None
        dy = (div / mcap * 100.0) if (div is not None and mcap) else None
        rows.append(
            {
                "price": price,
                "profit_yi": round(profit, 1),
                "pe": round(pe, 1) if pe else None,
                "dividend_yi": round(div, 1) if div is not None else None,
                "dividend_yield_pct": round(dy, 2) if dy is not None else None,
                "is_current": abs(price - p0) < 1e-6,
            }
        )

    breakevens: List[Dict[str, Any]] = []
    target_div = _num(params.get("dividend_target_yi"))
    if target_div and payout and payout > 0:
        need_profit = target_div / payout
        price = cost + need_profit / k
        breakevens.append(
            {
                "label": f"支撑分红 {target_div:.0f} 亿元",
                "price": round(price, 2),
                "detail": f"需要净利 ≥ {need_profit:.0f} 亿元（派息率 {payout*100:.0f}%）",
            }
        )
    yield_target = _num(params.get("yield_target_pct"))
    if yield_target and payout and payout > 0:
        need_div = mcap * yield_target / 100.0
        need_profit = need_div / payout
        price = cost + need_profit / k
        breakevens.append(
            {
                "label": f"股息率 {yield_target:.0f}%",
                "price": round(price, 2),
                "detail": f"需要分红 {need_div:.0f} 亿元、净利 {need_profit:.0f} 亿元",
            }
        )
    be = cost
    breakevens.append(
        {
            "label": "盈亏平衡",
            "price": round(be, 2),
            "detail": "净利为零的价格，即桶油成本线",
        }
    )

    return {
        "k": round(k, 3),
        "base_price": p0,
        "cost": cost,
        "rows": rows,
        "breakevens": breakevens,
        "assumptions": [
            f"净利 = {k:.2f} × (价格 − {cost:.2f}) 亿元，按当期净利与实时价格校准",
            "假设产量、单位成本、税率与其他业务盈利不变",
            "PE 使用当期总市值，不随价格情景调整",
        ],
    }


def build_for_sector(
    cfg: Any,
    sector_id: str,
    stocks: List[Dict[str, Any]],
    driver_value: Optional[float],
) -> List[Dict[str, Any]]:
    """为一个板块内的公司批量生成敏感性表（仅对配置了参数的公司）。"""
    models = load_models(cfg)
    block = models.get(sector_id) or {}
    companies = block.get("companies") or {}
    if not companies:
        return []

    by_symbol = {}
    for stk in stocks:
        by_symbol.setdefault(str(stk.get("symbol") or ""), stk)

    out: List[Dict[str, Any]] = []
    for symbol, params in companies.items():
        stk = by_symbol.get(str(symbol))
        if not stk:
            continue
        result = build_sensitivity(
            params,
            current_price=driver_value,
            market_cap_yi=stk.get("market_cap_yi"),
            net_profit_yi=stk.get("net_profit_yi"),
        )
        if not result:
            continue
        result["name"] = str(params.get("name") or stk.get("name") or symbol)
        result["symbol"] = str(symbol)
        result["market"] = stk.get("market")
        result["market_cap_yi"] = stk.get("market_cap_yi")
        result["net_profit_yi"] = stk.get("net_profit_yi")
        result["unit"] = str(block.get("unit") or "")
        result["label"] = str(block.get("label") or "")
        out.append(result)
    return out