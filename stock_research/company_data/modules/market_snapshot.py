"""全市场实时快照模块：提供活跃公司池、价格、市值、估值与行业。"""

from __future__ import annotations

from typing import Any, Dict, List

from ..registry import BatchModule, register_module
from ..sources import fetch_all_a_share_quotes


@register_module
class MarketSnapshotModule(BatchModule):
    name = "market_snapshot"
    version = 2
    ttl_hours = 0.25
    description = "同花顺全部活跃 A 股实时快照（价格/涨跌/成交/市值/PE/行业）"

    def fetch_all(self) -> Dict[str, Dict[str, Any]]:
        rows = fetch_all_a_share_quotes()
        out: Dict[str, Dict[str, Any]] = {}
        for d in rows:
            code = str(d.get("code") or "")
            if not code:
                continue
            out[code] = {
                "code": code,
                "ths_code": str(d.get("ths_code") or ""),
                "name": str(d.get("name") or "").strip(),
                "industry": str(d.get("industry") or "").strip(),
                "price": _num(d.get("price")),
                "change_percent": _num(d.get("change_percent")),
                "change": _num(d.get("change")),
                "previous_close": _num(d.get("previous_close")),
                "open": _num(d.get("opening_change_percent")),
                "high": _num(d.get("high")),
                "low": _num(d.get("low")),
                "volume": _num(d.get("volume")),
                "turnover": _num(d.get("turnover")),
                "turnover_rate": _num(d.get("turnover_rate")),
                "volume_ratio": _num(d.get("volume_ratio")),
                "amplitude": _num(d.get("amplitude")),
                "five_day_change_percent": _num(d.get("five_day_change_percent")),
                "market_cap": _num(d.get("market_capitalization")),
                "float_market_cap": _num(d.get("float_market_capitalization")),
                "total_shares": _num(d.get("total_shares")),
                "float_shares": _num(d.get("float_shares")),
                "pe_ttm": _num(d.get("price_earnings_ttm")),
                "main_force_net_inflow": _num(d.get("main_force_net_inflow")),
                "order_ratio": _num(d.get("order_ratio")),
            }
        return out

    def validate(self, data: Any) -> List[str]:
        issues: List[str] = []
        if not isinstance(data, dict):
            return ["market_snapshot 数据类型错误"]
        if not data.get("name"):
            issues.append("缺少公司名称")
        return issues


import math


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        num = float(value)
        return num if math.isfinite(num) else None
    except (TypeError, ValueError):
        return None