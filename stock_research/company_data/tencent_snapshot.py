"""腾讯批量行情快照到全 A 公司库结构的转换。

同花顺免费会话不可用时，用腾讯公开行情接口补齐最新价、涨跌幅、成交额、
换手率、PE/PB 和市值。腾讯金额单位与公司库不同，必须在转换层统一：
- 成交量：手 -> 股（×100）
- 成交额：万元 -> 元（×1e4）
- 市值：亿元 -> 元（×1e8）
"""

from __future__ import annotations

import re
import time
from typing import Any, Dict, Iterable, Optional

import requests

SNAPSHOT_RE = re.compile(r'v_([a-z]{2}\d+)="([^"]*)"')


def tencent_symbol(code: str) -> Optional[str]:
    code = str(code or "").zfill(6)
    if not re.fullmatch(r"\d{6}", code):
        return None
    if code.startswith(("60", "68", "90", "11", "50", "51", "52", "56", "58")):
        return f"sh{code}"
    if code.startswith(("00", "30", "20", "12", "15", "16", "18")):
        return f"sz{code}"
    if code.startswith(("4", "8", "92")):
        return f"bj{code}"
    return None


def _num(value: Any) -> Optional[float]:
    try:
        if value in (None, "", "-"):
            return None
        number = float(value)
        return number if number == number else None
    except (TypeError, ValueError):
        return None


def _trade_date(raw_time: str) -> str:
    raw_time = str(raw_time or "")
    if len(raw_time) >= 8 and raw_time[:8].isdigit():
        return f"{raw_time[:4]}-{raw_time[4:6]}-{raw_time[6:8]}"
    return ""


def parse_tencent_quote(payload: str) -> Optional[Dict[str, Any]]:
    parts = str(payload or "").split("~")
    if len(parts) < 47:
        return None

    code = str(parts[2] or "").zfill(6)
    name = str(parts[1] or "").strip()
    price = _num(parts[3])
    total_mv_yi = _num(parts[45]) if len(parts) > 45 else None
    if not code or not name or (price is None and total_mv_yi is None):
        return None

    previous_close = _num(parts[4])
    open_price = _num(parts[5])
    high = _num(parts[33]) if len(parts) > 33 else None
    low = _num(parts[34]) if len(parts) > 34 else None
    volume_lots = _num(parts[6])
    amount_wan = _num(parts[37]) if len(parts) > 37 else None
    turnover_rate = _num(parts[38]) if len(parts) > 38 else None
    pe_ttm = _num(parts[39]) if len(parts) > 39 else None
    circ_mv_yi = _num(parts[44]) if len(parts) > 44 else None
    pb = _num(parts[46]) if len(parts) > 46 else None
    quote_time = str(parts[30] or "") if len(parts) > 30 else ""

    open_change_percent = None
    if open_price is not None and previous_close and previous_close > 0:
        open_change_percent = round((open_price - previous_close) / previous_close * 100.0, 4)

    amplitude = None
    if high is not None and low is not None and previous_close and previous_close > 0:
        amplitude = round((high - low) / previous_close * 100.0, 4)

    total_mv = total_mv_yi * 1e8 if total_mv_yi and total_mv_yi > 0 else None
    float_mv = circ_mv_yi * 1e8 if circ_mv_yi and circ_mv_yi > 0 else None
    total_shares = total_mv / price if total_mv and price and price > 0 else None
    float_shares = float_mv / price if float_mv and price and price > 0 else None

    return {
        "code": code,
        "ths_code": "",
        "name": name,
        "industry": "",
        "price": price,
        "change_percent": _num(parts[32]) if len(parts) > 32 else None,
        "change": _num(parts[31]) if len(parts) > 31 else None,
        "previous_close": previous_close,
        # 兼容公司库 v2：该字段历史上存的是开盘涨跌幅，不是开盘价。
        "open": open_change_percent,
        "open_price": open_price,
        "high": high,
        "low": low,
        "volume": volume_lots * 100.0 if volume_lots is not None else None,
        "turnover": amount_wan * 1e4 if amount_wan is not None else None,
        "turnover_rate": turnover_rate,
        "volume_ratio": None,
        "amplitude": amplitude,
        "five_day_change_percent": None,
        "market_cap": total_mv,
        "float_market_cap": float_mv,
        "total_shares": total_shares,
        "float_shares": float_shares,
        "pe_ttm": pe_ttm if pe_ttm is not None and pe_ttm > 0 else None,
        "pb": pb if pb is not None and pb > 0 else None,
        "main_force_net_inflow": None,
        "order_ratio": None,
        "source": "tencent",
        "trade_date": _trade_date(quote_time),
        "quote_time": quote_time,
    }


def fetch_tencent_market_snapshots(
    codes: Iterable[str],
    *,
    batch_size: int = 80,
    timeout: int = 12,
    sleep_seconds: float = 0.12,
) -> Dict[str, Dict[str, Any]]:
    """批量抓取腾讯快照；单批失败不影响其他批次。"""
    normalized = sorted({str(code).zfill(6) for code in codes if tencent_symbol(code)})
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Connection": "close",
        "Referer": "https://gu.qq.com/",
    }
    result: Dict[str, Dict[str, Any]] = {}

    for start in range(0, len(normalized), batch_size):
        batch = normalized[start : start + batch_size]
        symbols = [symbol for code in batch if (symbol := tencent_symbol(code))]
        if not symbols:
            continue
        try:
            response = requests.get(
                "https://qt.gtimg.cn/q=" + ",".join(symbols),
                headers=headers,
                timeout=timeout,
            )
            response.raise_for_status()
            response.encoding = "gbk"
            for match in SNAPSHOT_RE.finditer(response.text):
                row = parse_tencent_quote(match.group(2))
                if row and row.get("code"):
                    result[row["code"]] = row
        except Exception:
            pass
        if sleep_seconds > 0 and start + batch_size < len(normalized):
            time.sleep(sleep_seconds)

    return result
