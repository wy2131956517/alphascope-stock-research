"""商品价格敏感性引擎：把「原料价格」翻译成「盈利 / PE / 股息率 / 临界价格」。

为什么必须做这一层：
板块页能显示布伦特 83 美元，但回答不了「如果回到 70，这家公司还便宜吗」。
本模块用当期财务校准一个线性弹性，再把不同价格情景下的盈利、PE、股息率算出来，
让「越跌越便宜」和「越跌越贵」这两种相反结论可以被同一个公式检验。

两种角色，方向相反，不能混用：
    upstream   商品是收入项 → 价格涨，利润涨（煤炭、油气、金矿、硅料）
    downstream 商品是成本项 → 价格涨，利润跌（电池厂对锂价、电厂对煤价、航空对油价）

两种成本标定方式：
    fixed_cost              人工录入 cost_per_unit（公司披露口径，最准）
    derive_gross_margin     用当期毛利率反推成本：cost = 售价 × (1 − 毛利率)
                            不需要外部数字，但隐含「售价≈驱动指标价格」与「成本不随价格变」

未提供足够参数的公司不进表格，而是进入 missing 清单，页面显示「待补参数」，
绝不填猜测值。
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


def _resolve_cost(
    params: Dict[str, Any],
    price_eff: float,
    gross_margin_pct: Optional[float],
) -> tuple[Optional[float], Optional[str]]:
    """返回 (单位成本, 成本来源说明)。参数不足时成本为 None。"""
    mode = str(params.get("cost_mode") or "fixed_cost").strip()
    if mode == "derive_gross_margin":
        gm = _num(gross_margin_pct)
        if gm is None or gm <= 0 or gm >= 100:
            return None, None
        return price_eff * (1.0 - gm / 100.0), f"由当期毛利率 {gm:.1f}% 反推"
    cost = _num(params.get("cost_per_unit"))
    note = str(params.get("cost_note") or "公司披露口径")
    return cost, (note if cost is not None else None)


def build_sensitivity(
    params: Dict[str, Any],
    current_price: Optional[float],
    market_cap_yi: Optional[float],
    net_profit_yi: Optional[float],
    gross_margin_pct: Optional[float] = None,
    net_margin_pct: Optional[float] = None,
) -> Dict[str, Any]:
    """生成价格情景表与临界价；参数不足时返回 {"missing": [...]} 而不是硬算。"""
    role = str(params.get("role") or "upstream").strip()
    factor = _num(params.get("unit_factor")) or 1.0
    scenarios = params.get("scenarios") or []
    payout = _num(params.get("payout_ratio"))
    p0 = _num(current_price)
    mcap = _num(market_cap_yi)
    np0 = _num(net_profit_yi)

    missing: List[str] = []
    if p0 is None:
        missing.append("驱动指标实时值")
    if mcap is None or mcap <= 0:
        missing.append("总市值")
    if np0 is None or np0 <= 0:
        missing.append("当期净利")
    if not scenarios:
        missing.append("价格情景 scenarios")

    if missing:
        return {"missing": missing}

    assert p0 is not None and mcap is not None and np0 is not None
    price_eff = p0 * factor  # 换算到「公司收入口径」的价格

    if role == "downstream":
        # 成本项：净利 = np0 − 传导弹性 × (价格 − 基准价)
        share = _num(params.get("cost_share_pct"))
        if share is None:
            return {"missing": ["cost_share_pct（该商品占营业成本比重）"]}
        if net_margin_pct is None or net_margin_pct <= 0:
            return {"missing": ["净利率（用于反推营收基数）"]}
        revenue_yi = np0 / (net_margin_pct / 100.0)
        k = revenue_yi * (share / 100.0) / price_eff  # 亿元净利 / 单位价格（负向）
        profit_fn = lambda price: np0 - k * (price * factor - price_eff)  # noqa: E731
        cost_label = f"成本项（占营业成本 {share:.0f}%）"
        cost_value = None
    else:
        cost, cost_note = _resolve_cost(params, price_eff, gross_margin_pct)
        if cost is None:
            return {"missing": ["cost_per_unit（单位成本）或可用毛利率"]}
        if price_eff <= cost:
            return {"missing": [f"当前价格 {price_eff:.2f} 低于成本 {cost:.2f}，无法校准弹性"]}
        k = np0 / (price_eff - cost)
        profit_fn = lambda price: k * (price * factor - cost)  # noqa: E731
        cost_label = f"单位成本 {cost:.2f}（{cost_note or '披露口径'}）"
        cost_value = cost

    rows: List[Dict[str, Any]] = []
    for raw in scenarios:
        price = _num(raw)
        if price is None:
            continue
        profit = profit_fn(price)
        pe = mcap / profit if profit > 0 else None
        div = profit * payout if (payout and profit > 0) else None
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
    if target_div and payout and payout > 0 and role != "downstream":
        need_profit = target_div / payout
        price = (cost_value + need_profit / k) / factor if cost_value is not None else None
        if price:
            breakevens.append(
                {
                    "label": f"支撑分红 {target_div:.0f} 亿元",
                    "price": round(price, 2),
                    "detail": f"需要净利 ≥ {need_profit:.0f} 亿元（派息率 {payout*100:.0f}%）",
                }
            )
    yield_target = _num(params.get("yield_target_pct"))
    if yield_target and payout and payout > 0 and role != "downstream":
        need_div = mcap * yield_target / 100.0
        need_profit = need_div / payout
        price = (cost_value + need_profit / k) / factor if cost_value is not None else None
        if price:
            breakevens.append(
                {
                    "label": f"股息率 {yield_target:.0f}%",
                    "price": round(price, 2),
                    "detail": f"需要分红 {need_div:.0f} 亿元、净利 {need_profit:.0f} 亿元",
                }
            )
    if role != "downstream" and cost_value is not None:
        breakevens.append(
            {
                "label": "盈亏平衡",
                "price": round(cost_value / factor, 2),
                "detail": "净利为零的价格，即单位成本线",
            }
        )
    else:
        # 下游：净利归零的价格
        zero_price = p0 + (np0 / k) / factor if k else None
        if zero_price:
            breakevens.append(
                {
                    "label": "净利归零",
                    "price": round(zero_price, 2),
                    "detail": f"按当前净利 {np0:.0f} 亿元与传导比例反推",
                }
            )

    base_assumption = (
        f"净利 = {np0:.0f} + {k:.3f} × (价格 − {p0:.2f}) 亿元，按当期净利与实时价格校准"
        if role == "downstream"
        else f"净利 = {k:.3f} × (价格 − {cost_value:.2f}) 亿元，按当期净利与实时价格校准"
    )
    return {
        "k": round(k, 3),
        "base_price": p0,
        "role": role,
        "rows": rows,
        "breakevens": breakevens,
        "assumptions": [
            base_assumption,
            f"成本口径：{cost_label}" if role != "downstream" else f"成本口径：{cost_label}",
            "假设产量、单位成本、税率与其他业务盈利不变",
            "PE 使用当期总市值，不随价格情景调整",
            "这是弹性估算，不是盈利预测",
        ],
    }


def build_for_sector(
    cfg: Any,
    sector_id: str,
    stocks: List[Dict[str, Any]],
    driver_value: Optional[float],
    fundamentals: Optional[Dict[str, Dict[str, Any]]] = None,
    driver_label: str = "",
) -> Dict[str, Any]:
    """为一个板块内的公司批量生成敏感性表；缺参数的公司进入 missing 清单。"""
    models = load_models(cfg)
    block = models.get(sector_id) or {}
    companies = block.get("companies") or {}
    out: Dict[str, Any] = {
        "items": [],
        "missing": [],
        "label": str(block.get("label") or ""),
        "unit": str(block.get("unit") or ""),
        "caveat": str(block.get("caveat") or ""),
    }
    if not companies:
        return out

    fundamentals = fundamentals or {}
    by_symbol: Dict[str, Dict[str, Any]] = {}
    for stk in stocks:
        by_symbol.setdefault(str(stk.get("symbol") or ""), stk)

    for symbol, params in companies.items():
        symbol = str(symbol)
        stk = by_symbol.get(symbol)
        name = str(params.get("name") or (stk or {}).get("name") or symbol)
        if not stk:
            out["missing"].append({"symbol": symbol, "name": name, "missing": ["该标的当前不在自选池，无法取市值与净利"]})
            continue
        fund = fundamentals.get(symbol) or {}
        result = build_sensitivity(
            params,
            current_price=driver_value,
            market_cap_yi=stk.get("market_cap_yi"),
            net_profit_yi=stk.get("net_profit_yi"),
            gross_margin_pct=fund.get("gross_margin_pct"),
            net_margin_pct=fund.get("net_margin_pct"),
        )
        if not result.get("rows"):
            miss = list(result.get("missing") or ["参数不足"])
            if driver_value is None and miss and miss[0].startswith("驱动指标实时值"):
                miss[0] = f"驱动指标实时值（{driver_label or '驱动'} 待录入/无行情）"
            out["missing"].append({"symbol": symbol, "name": name, "missing": miss})
            continue
        result["name"] = name
        result["symbol"] = symbol
        result["market"] = stk.get("market")
        result["market_cap_yi"] = stk.get("market_cap_yi")
        result["net_profit_yi"] = stk.get("net_profit_yi")
        result["unit"] = str(block.get("unit") or "")
        result["label"] = str(block.get("label") or "")
        out["items"].append(result)
    return out