"""公开实时盘口与分笔成交数据接入。

数据层级说明（务必如实标注，不能冒充 Level-2）：
- 腾讯行情 ``qt.gtimg.cn``：实时快照 + 五档买卖盘（买一~买五、卖一~卖五）；
- 东方财富 ``push2.eastmoney.com/api/qt/stock/details/get``：公开分笔成交明细（最近若干笔）。

这些属于公开 Level-1 增强行情，不包含交易所 Level-2 全量逐笔委托、撤单与排队位置。
"""

from __future__ import annotations

import time
from typing import Any, Dict, Iterable, List, Optional

import requests

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Referer": "https://quote.eastmoney.com/",
}

_TENCENT_HEADERS = {
    "User-Agent": _HEADERS["User-Agent"],
    "Referer": "https://gu.qq.com/",
}


def tencent_code(code: str) -> str:
    """把 6 位代码或带市场前缀的代码统一成腾讯代码（92/8/4 优先归北交所）。"""
    c = str(code or "").strip().lower()
    if c.startswith(("sh", "sz", "bj")):
        return c
    c = c.split(".")[0]
    if c.startswith(("92", "8", "4")):
        return "bj" + c
    if c.startswith(("6", "9", "5")):
        return "sh" + c
    return "sz" + c


def eastmoney_secid(code: str) -> str:
    """把代码转换为东方财富 secid：沪市 1.xxxxxx，深市/北交所 0.xxxxxx。"""
    tc = tencent_code(code)
    return ("1." if tc.startswith("sh") else "0.") + tc[2:]


def _f(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except Exception:
        return default


def parse_five_levels(fields: List[str]) -> Dict[str, Any]:
    """从腾讯行情字段中解析五档买卖盘。

    字段索引：9~18 为买一~买五（价、量交替），19~28 为卖一~卖五。
    返回的量为「手」。
    """
    bids: List[Dict[str, float]] = []
    asks: List[Dict[str, float]] = []
    for i in range(5):
        bp = _f(fields[9 + i * 2]) if len(fields) > 9 + i * 2 else 0.0
        bv = _f(fields[10 + i * 2]) if len(fields) > 10 + i * 2 else 0.0
        ap = _f(fields[19 + i * 2]) if len(fields) > 19 + i * 2 else 0.0
        av = _f(fields[20 + i * 2]) if len(fields) > 20 + i * 2 else 0.0
        if bp > 0:
            bids.append({"price": bp, "volume": bv})
        if ap > 0:
            asks.append({"price": ap, "volume": av})
    return {
        "bids": bids,
        "asks": asks,
        "bid1": bids[0]["price"] if bids else 0.0,
        "ask1": asks[0]["price"] if asks else 0.0,
        "outer_vol": _f(fields[7]) if len(fields) > 7 else 0.0,
        "inner_vol": _f(fields[8]) if len(fields) > 8 else 0.0,
    }


def parse_tencent_quote_line(line: str) -> Optional[Dict[str, Any]]:
    """解析腾讯行情单行文本，附带五档盘口与内外盘。"""
    if '="' not in line:
        return None
    key, rest = line.split('="', 1)
    key = key.strip()
    if not key.startswith("v_"):
        return None
    tc = key[2:].strip()
    raw = rest.rsplit('"', 1)[0]
    p = raw.split("~")
    if len(p) < 35:
        return None
    book = parse_five_levels(p)
    price = _f(p[3])
    prev_close = _f(p[4])
    pct = _f(p[32]) if len(p) > 32 else 0.0
    if pct == 0.0 and prev_close > 0 and price > 0:
        pct = (price / prev_close - 1.0) * 100.0
    ts = str(p[30] if len(p) > 30 else "").strip()
    quote_date = quote_time = ""
    if len(ts) >= 14 and ts[:14].isdigit():
        quote_date = f"{ts[0:4]}-{ts[4:6]}-{ts[6:8]}"
        quote_time = f"{ts[8:10]}:{ts[10:12]}:{ts[12:14]}"
    return {
        "tencent_code": tc,
        "code": str(p[2] or tc[2:]).strip(),
        "name": str(p[1] or tc[2:]).strip(),
        "price": price,
        "prev_close": prev_close,
        "open": _f(p[5]),
        "high": _f(p[33]) if len(p) > 33 else 0.0,
        "low": _f(p[34]) if len(p) > 34 else 0.0,
        "volume": _f(p[6]),
        "amount": _f(p[37]) if len(p) > 37 else 0.0,  # 万元
        "turnover": _f(p[38]) if len(p) > 38 else 0.0,
        "amplitude": _f(p[43]) if len(p) > 43 else 0.0,
        "vol_ratio": _f(p[49]) if len(p) > 49 else 0.0,
        "avg": _f(p[51]) if len(p) > 51 else 0.0,
        "pct": pct,
        "quote_date": quote_date,
        "quote_time": quote_time,
        "quote_ts": ts,
        **book,
    }


def fetch_quotes_with_book(codes: Iterable[str], timeout: float = 8.0) -> Dict[str, Dict[str, Any]]:
    """批量抓取腾讯实时行情（含五档盘口），返回 {腾讯代码: 行情}。"""
    tcs: List[str] = []
    seen = set()
    for c in codes:
        tc = tencent_code(c)
        if tc and tc not in seen:
            seen.add(tc)
            tcs.append(tc)
    out: Dict[str, Dict[str, Any]] = {}
    for i in range(0, len(tcs), 50):
        batch = tcs[i : i + 50]
        text = ""
        for attempt in range(2):
            try:
                resp = requests.get(
                    "https://qt.gtimg.cn/q=" + ",".join(batch),
                    headers=_TENCENT_HEADERS,
                    timeout=timeout,
                )
                if resp.status_code == 200 and "~" in resp.content.decode("gbk", "ignore"):
                    resp.encoding = "gbk"
                    text = resp.text
                    break
            except Exception:
                time.sleep(0.3 if attempt == 0 else 0.8)
        for line in text.splitlines():
            q = parse_tencent_quote_line(line)
            if q and q.get("tencent_code"):
                out[q["tencent_code"]] = q
    return out


def fetch_tick_details(code: str, limit: int = 30, timeout: float = 8.0) -> List[Dict[str, Any]]:
    """抓取东方财富公开分笔成交明细。

    返回列表（按接口返回顺序，通常为时间由早到晚）：
    {time, price, volume_lots, amount, side}。side: B=主动买，S=主动卖，M=未知/中性。
    """
    try:
        n = max(1, min(100, int(limit)))
    except Exception:
        n = 30
    url = "https://push2.eastmoney.com/api/qt/stock/details/get"
    params = {
        "secid": eastmoney_secid(code),
        "fields1": "f1,f2,f3,f4",
        "fields2": "f51,f52,f53,f54,f55",
        "pos": -n,
        "_": int(time.time() * 1000),
    }
    last_err: Optional[Exception] = None
    for attempt in range(2):
        try:
            resp = requests.get(url, params=params, headers=_HEADERS, timeout=timeout)
            data = (resp.json() or {}).get("data") or {}
            details = data.get("details") or []
            out: List[Dict[str, Any]] = []
            for line in details:
                parts = str(line).split(",")
                if len(parts) < 4:
                    continue
                try:
                    ts = parts[0].strip()
                    price = float(parts[1])
                    vol = float(parts[2] or 0)
                except Exception:
                    continue
                side_flag = str(parts[4]).strip() if len(parts) > 4 else ""
                side = "B" if side_flag == "2" else ("S" if side_flag == "1" else "M")
                out.append(
                    {
                        "time": ts,
                        "price": price,
                        "volume_lots": vol,
                        "amount": round(price * vol * 100.0, 2),
                        "side": side,
                    }
                )
            return out
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            time.sleep(0.3 if attempt == 0 else 0.8)
    if last_err:
        return []
    return []