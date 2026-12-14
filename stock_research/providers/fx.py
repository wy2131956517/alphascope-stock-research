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
    """拉取实时 HKD→CNY 与 USD→CNY 汇率（优先腾讯外汇接口，东方财富作备选兜底）。"""
    rates = dict(DEFAULT_RATES_TO_CNY)
    filled = set()
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": "https://gu.qq.com/",
        "Connection": "close",
    }
    # 1. 首选腾讯实时外汇接口（单次请求，稳定极快）
    try:
        resp = requests.get(
            "https://qt.gtimg.cn/q=whHKDCNY,whUSDCNY",
            headers=headers,
            timeout=timeout,
        )
        if resp.status_code == 200 and resp.text:
            for line in resp.text.splitlines():
                if "whHKDCNY=" in line:
                    parts = line.split("~")
                    if len(parts) > 3:
                        val = float(parts[3])
                        if 0.5 <= val <= 1.5:
                            rates["HKD"] = round(val, 4)
                            filled.add("HKD")
                elif "whUSDCNY=" in line:
                    parts = line.split("~")
                    if len(parts) > 3:
                        val = float(parts[3])
                        if 4.0 <= val <= 12.0:
                            rates["USD"] = round(val, 4)
                            filled.add("USD")
    except Exception:
        pass

    if len(filled) == 2:
        return rates

    # 2. 东方财富离岸人民币汇率兜底
    em_headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": "https://quote.eastmoney.com/",
        "Connection": "close",
    }
    for cur, secid in (("USD", "133.USDCNH"), ("HKD", "133.HKDCNH")):
        if cur in filled:
            continue
        try:
            resp = requests.get(
                "https://push2.eastmoney.com/api/qt/stock/get",
                params={"secid": secid, "fields": "f57,f43,f59"},
                headers=em_headers,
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
