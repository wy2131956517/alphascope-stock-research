"""实时汇率查询模块（用于 A/H 溢价率与跨市场折算价对比）。"""

from __future__ import annotations

from typing import Dict

import requests


# 合理兜底参考汇率（仅在实时外汇接口短暂不可用时启用）
DEFAULT_RATES_TO_CNY: Dict[str, float] = {
    "CNY": 1.0,
    "HKD": 0.90,
    "USD": 7.00,
}


def fetch_fx_rates_to_cny(timeout: int = 6) -> Dict[str, float]:
    """从东方财富拉取实时 HKD→CNY 与 USD→CNY 汇率。"""
    rates = dict(DEFAULT_RATES_TO_CNY)
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": "https://quote.eastmoney.com/",
        "Connection": "close",
    }
    for cur, secid in (("USD", "133.USDCNH"), ("HKD", "133.HKDCNH")):
        try:
            resp = requests.get(
                "https://push2.eastmoney.com/api/qt/stock/get",
                params={"secid": secid, "fields": "f57,f43,f59"},
                headers=headers,
                timeout=timeout,
            )
            data = (resp.json() or {}).get("data") or {}
            raw = data.get("f43")
            dec = int(data.get("f59") or 4)
            if raw is not None and raw != "-":
                val = float(raw) / (10 ** dec)
                if 0.4 <= val <= 15.0:
                    rates[cur] = round(val, 4)
        except Exception:
            continue
    return rates


def to_cny(price: float, currency: str, fx_to_cny: Dict[str, float]) -> float:
    return price * fx_to_cny.get(currency.upper(), 1.0)
