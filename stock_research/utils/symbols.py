"""Canonical A/HK/US symbol normalization, exchange prefixes, and price-limit rules.

Centralizes prefix checks so Beijing Stock Exchange (BSE ``920xxx`` / ``8xxxxx`` / ``4xxxxx``)
is always matched *before* Shanghai ``900xxx`` B-share prefixes.
"""

from __future__ import annotations

import re
from typing import Optional

_FINANCIAL_KWS = (
    "银行",
    "保险",
    "证券",
    "多元金融",
    "金融",
    "bank",
    "insurance",
    "broker",
    "financial",
)


def a_share_exchange(code: str) -> str:
    """Return canonical exchange prefix ``'bj'``, ``'sh'``, or ``'sz'`` for a 6-digit A-share code."""
    c = str(code or "").strip().zfill(6)
    # Must check BSE 92/8/4 BEFORE SH 9!
    if c.startswith(("92", "8", "4")):
        return "bj"
    if c.startswith(("6", "9", "5", "7")):
        return "sh"
    return "sz"


def tencent_a_code(code: str) -> str:
    """Return Tencent quote/kline symbol (``sh600519`` / ``sz000001`` / ``bj920001``)."""
    c = str(code or "").strip()
    if len(c) >= 8 and c[:2].lower() in ("sh", "sz", "bj") and c[2:].isdigit():
        return c[:2].lower() + c[2:]
    c6 = c.zfill(6)
    return f"{a_share_exchange(c6)}{c6}"


def eastmoney_secid(code: str) -> str:
    """Return Eastmoney secid (``1.600519`` for SH, ``0.000001`` / ``0.920001`` for SZ/BJ)."""
    c6 = str(code or "").strip().zfill(6)
    ex = a_share_exchange(c6)
    return f"1.{c6}" if ex == "sh" else f"0.{c6}"


def ths_market_code(code: str) -> str:
    """Return THS market prefix (``USHA`` / ``USZA`` / ``USTM``) for a 6-digit A-share code."""
    ex = a_share_exchange(code)
    if ex == "bj":
        return "USTM"
    if ex == "sh":
        return "USHA"
    return "USZA"


def limit_pct_of(code: str, name: Optional[str] = None) -> float:
    """Return daily price limit ratio (0.05 / 0.10 / 0.20 / 0.30) for an A-share security."""
    c = str(code or "").strip().zfill(6)
    if name:
        n_up = str(name).upper()
        if "ST" in n_up:
            # ChiNext/STAR ST stocks still have 20% limit; main board ST has 5%.
            if c.startswith(("300", "301", "302", "688", "689")):
                return 0.20
            if c.startswith(("92", "8", "4")):
                return 0.30
            return 0.05
    if c.startswith(("92", "8", "4")):
        return 0.30
    if c.startswith(("300", "301", "302", "688", "689")):
        return 0.20
    return 0.10


def safe_file_token(symbol: str) -> str:
    """Sanitize a ticker symbol (e.g., ``BRK.B``) so it is safe in filenames without breaking suffixes."""
    return re.sub(r"[^A-Za-z0-9_-]", "_", str(symbol or "").strip())


def is_financial_sector(industry: Optional[str] = None, sector: Optional[str] = None) -> bool:
    """Return True if industry/sector belongs to banking, insurance, or brokerage (high structural leverage)."""
    text = f"{industry or ''} {sector or ''}".lower()
    return any(k in text for k in _FINANCIAL_KWS)
