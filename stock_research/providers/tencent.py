"""腾讯财经公开接口（高速实时行情与前复权K线，作为高可用备用源）。"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

import requests

from ..models import QuoteData, ResolvedTicker


def _f(val: str) -> Optional[float]:
    try:
        v = float(val)
        return v if v == v else None
    except (TypeError, ValueError):
        return None


class TencentProvider:
    """腾讯财经免费接口封装（覆盖 A股 / 港股 / 美股）。"""

    def __init__(self, timeout: int = 8) -> None:
        self.timeout = timeout
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Connection": "close",
        }

    def fetch_quote(self, ticker: ResolvedTicker) -> Optional[QuoteData]:
        code = ticker.tencent_code
        try:
            resp = requests.get(
                f"https://qt.gtimg.cn/q={code}", headers=self.headers, timeout=self.timeout
            )
            resp.encoding = "gbk"
            if resp.status_code != 200 or "~" not in resp.text:
                return None
            raw = resp.text.split('="', 1)[1].rsplit('"', 1)[0]
            parts = raw.split("~")
            if len(parts) < 40:
                return None
        except Exception:
            return None

        price = _f(parts[3])
        if price is None or price <= 0:
            return None

        if parts[1] and (not ticker.name or ticker.name == ticker.symbol):
            ticker.name = parts[1].strip()

        pe = _f(parts[39]) if len(parts) > 39 else None
        pb = _f(parts[46]) if len(parts) > 46 else None
        mkt_cap_yi = _f(parts[45]) if len(parts) > 45 else None
        float_cap_yi = _f(parts[44]) if len(parts) > 44 else None

        return QuoteData(
            price=price,
            prev_close=_f(parts[4]),
            open_price=_f(parts[5]),
            high=_f(parts[33]) if len(parts) > 33 else None,
            low=_f(parts[34]) if len(parts) > 34 else None,
            change=_f(parts[31]) if len(parts) > 31 else None,
            change_pct=_f(parts[32]) if len(parts) > 32 else None,
            volume=_f(parts[6]),
            turnover_rate=_f(parts[38]) if len(parts) > 38 else None,
            pe_ttm=pe if (pe is not None and pe > 0) else None,
            pb=pb if (pb is not None and pb > 0) else None,
            market_cap=mkt_cap_yi * 1e8 if (mkt_cap_yi is not None and mkt_cap_yi > 0) else None,
            float_market_cap=float_cap_yi * 1e8 if (float_cap_yi is not None and float_cap_yi > 0) else None,
            quote_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            source="tencent",
        )

    def fetch_kline(self, ticker: ResolvedTicker, limit: int = 380) -> List[Dict[str, Any]]:
        code = ticker.tencent_code
        rows: List[Any] = []
        if ticker.market == "US":
            # 腾讯美股前复权 K 线需使用 usfqkline 接口及交易所后缀 (.OQ / .N / .AM)
            sym = ticker.symbol.upper()
            cands: List[str] = []
            try:
                rq = requests.get(f"https://qt.gtimg.cn/q=us{sym}", headers=self.headers, timeout=min(self.timeout, 6))
                if rq.status_code == 200 and "~" in rq.text:
                    ps = rq.text.split('="', 1)[1].rsplit('"', 1)[0].split("~")
                    if len(ps) > 2 and "." in ps[2]:
                        cands.append("us" + ps[2].strip())
            except Exception:
                pass
            for suf in (".OQ", ".N", ".AM"):
                c = f"us{sym}{suf}"
                if c not in cands:
                    cands.append(c)
            for tc in cands:
                for k_host in (
                    "https://proxy.finance.qq.com/ifzqgtimg/appstock/app/usfqkline/get",
                    "https://ifzq.gtimg.cn/appstock/app/usfqkline/get",
                ):
                    try:
                        resp = requests.get(
                            k_host,
                            params={"param": f"{tc},day,,,{limit},qfq"},
                            headers=self.headers,
                            timeout=self.timeout,
                        )
                        if resp.status_code != 200:
                            continue
                        payload = resp.json()
                        stock_node = (payload.get("data") or {}).get(tc) or {}
                        got = stock_node.get("qfqday") or stock_node.get("day") or []
                        if len(got) >= 5:
                            rows = got
                            break
                    except Exception:
                        continue
                if rows:
                    break
        else:
            # 主站 fqkline 会间歇返回 501，多镜像 + 每个镜像重试一次（港股/美股 K 线一旦全空，技术面整块缺失）
            import time as _time

            for attempt in range(2):
                for k_host in (
                    "https://proxy.finance.qq.com/ifzqgtimg/appstock/app/fqkline/get",
                    "https://ifzq.gtimg.cn/appstock/app/fqkline/get",
                    "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get",
                ):
                    try:
                        resp = requests.get(
                            k_host,
                            params={"param": f"{code},day,,,{limit},qfq"},
                            headers=self.headers,
                            timeout=self.timeout,
                        )
                        if resp.status_code == 200:
                            payload = resp.json()
                            stock_node = (payload.get("data") or {}).get(code) or {}
                            got = stock_node.get("qfqday") or stock_node.get("day") or []
                            if got:
                                rows = got
                    except Exception:
                        continue
                    if rows:
                        break
                if rows:
                    break
                _time.sleep(0.6 + attempt * 0.6)

        if not rows:
            return []

        records: List[Dict[str, Any]] = []
        prev_close = None
        for row in rows:
            if len(row) < 6:
                continue
            try:
                o, c, h, l, v = float(row[1]), float(row[2]), float(row[3]), float(row[4]), float(row[5])
                pct = ((c - prev_close) / prev_close * 100.0) if (prev_close and prev_close > 0) else 0.0
                records.append(
                    {
                        "date": str(row[0]),
                        "open": o,
                        "close": c,
                        "high": h,
                        "low": l,
                        "volume": v,
                        "amount": 0.0,
                        "pct_change": round(pct, 2),
                        "turnover": 0.0,
                    }
                )
                prev_close = c
            except (TypeError, ValueError):
                continue
        return records
