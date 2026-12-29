"""A+H 双口径估值：按 A/H 各自实际成交价与股本还原「公司整体市值」，并计算 A/H 溢价。

解决的问题：
同一家公司 A、H 两地上市，若用「全部股本 × A 股价」算市值，
会把 H 股也按 A 股价格计价，对 H 大幅折价的公司会系统性高估市值与 PE。

方法：
    公司整体市值 = A 股股本 × A 股价(CNY) + H 股股本 × H 股价(HKD) × HKDCNY
    PE(A+H)      = 公司整体市值 / 公司整体净利
    PB(A+H)      = 公司整体市值 / 公司整体净资产
    A/H 溢价     = A 股价 / (H 股价 × HKDCNY) − 1

股本来源：东方财富 F10 股本结构接口（LISTED_A_SHARES / H_FREE_SHARE）。
净利与净资产由个股报告反推：净利 = 市值 / PE，净资产 = 市值 / PB。
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

FX_URL = "https://hq.sinajs.cn/list=fx_susdcny,fx_shkdcny"
FX_HEADERS = {"User-Agent": "Mozilla/5.0", "Referer": "https://finance.sina.com.cn"}
SHARE_URL = "https://emweb.securities.eastmoney.com/PC_HSF10/CapitalStockStructure/PageAjax"
SHARE_HEADERS = {"User-Agent": "Mozilla/5.0", "Referer": "https://emweb.securities.eastmoney.com/"}

_FX_LINE = re.compile(r'var hq_str_fx_(\w+)="(.*)";')


def _cache_dir(cfg: Any) -> Path:
    base = getattr(cfg, "root_dir", None) or Path(".")
    out = Path(base) / ".cache" / "dual"
    out.mkdir(parents=True, exist_ok=True)
    return out


def _read(path: Path, ttl: int) -> Optional[Any]:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    if ttl > 0 and (time.time() - float(data.get("cached_at") or 0)) > ttl:
        return None
    return data.get("payload")


def _write(path: Path, payload: Any) -> None:
    try:
        path.write_text(json.dumps({"cached_at": time.time(), "payload": payload}, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def _to_float(text: Any) -> Optional[float]:
    try:
        return float(str(text).strip())
    except (TypeError, ValueError):
        return None


def fetch_fx(cfg: Any, ttl: int = 3600) -> Dict[str, float]:
    """取美元、港币兑人民币汇率，返回 {'USD': 6.69, 'HKD': 0.855}。"""
    path = _cache_dir(cfg) / "fx.json"
    cached = _read(path, ttl)
    if cached:
        return cached

    out: Dict[str, float] = {}
    try:
        resp = requests.get(FX_URL, headers=FX_HEADERS, timeout=float(getattr(cfg, "timeout", 8) or 8))
        resp.encoding = "gbk"
        for line in resp.text.strip().splitlines():
            match = _FX_LINE.match(line.strip())
            if not match:
                continue
            fields = match.group(2).split(",")
            if len(fields) < 9:
                continue
            last = _to_float(fields[8]) or _to_float(fields[1])
            if not last:
                continue
            if match.group(1).lower() == "susdcny":
                out["USD"] = last
            elif match.group(1).lower() == "shkdcny":
                out["HKD"] = last
    except Exception:
        return {}

    if out:
        _write(path, out)
    return out


def _em_code(market: str, symbol: str) -> str:
    if market == "A":
        s = str(symbol)
        prefix = "BJ" if s.startswith(("92", "8", "4")) else ("SH" if s.startswith(("6", "9")) else "SZ")
        return f"{prefix}{s}"
    return ""


def fetch_share_split(cfg: Any, a_symbols: List[str], ttl: int = 86400) -> Dict[str, Dict[str, float]]:
    """取 A 股上市公司的 A/H 股本结构（亿股）。只查需要的代码，逐只请求并缓存一天。"""
    path = _cache_dir(cfg) / "share_split.json"
    cache: Dict[str, Dict[str, float]] = _read(path, ttl) or {}
    todo = [s for s in dict.fromkeys(a_symbols) if s and s not in cache]
    if not todo:
        return cache

    timeout = float(getattr(cfg, "timeout", 8) or 8)
    for symbol in todo:
        code = _em_code("A", symbol)
        if not code:
            continue
        try:
            resp = requests.get(SHARE_URL, headers=SHARE_HEADERS, params={"code": code}, timeout=timeout)
            rows = ((resp.json() or {}).get("gbjg")) or []
        except Exception:
            continue
        if not rows:
            continue
        # 取总股本最大的一期，避免历史期次干扰
        best = max(rows, key=lambda r: _to_float(r.get("TOTAL_SHARES")) or 0)
        a_shares = _to_float(best.get("LISTED_A_SHARES"))
        h_shares = _to_float(best.get("H_FREE_SHARE"))
        total = _to_float(best.get("TOTAL_SHARES"))
        if not a_shares or not total:
            continue
        cache[str(symbol)] = {
            "a_shares_yi": round(a_shares / 1e8, 4),
            "h_shares_yi": round((h_shares or 0) / 1e8, 4),
            "total_shares_yi": round(total / 1e8, 4),
        }

    if cache:
        _write(path, cache)
    return cache


def enrich_items(items: List[Dict[str, Any]], sibling_key_map: Dict[str, str], cfg: Any) -> Dict[str, Any]:
    """为全部标的补 net_profit_yi；为 A+H 配对标的补双口径市值、PE/PB 与溢价。"""
    info: Dict[str, Any] = {"fx": {}, "pairs": 0, "split_missing": []}

    # 1) 统一补公司整体净利：市值 / PE（PE 由总股本×股价算出，净利因此是公司整体口径）
    for stk in items:
        mcap = _to_float(stk.get("market_cap_yi"))
        pe = _to_float(stk.get("pe_ttm"))
        if mcap and pe and pe > 0:
            stk["net_profit_yi"] = round(mcap / pe, 1)

    # 2) 找出 A+H 配对
    by_key = {s["key"]: s for s in items}
    pairs: List[tuple] = []
    seen = set()
    for key, sib_key in sibling_key_map.items():
        if key in seen or sib_key in seen:
            continue
        a_item = by_key.get(key) if by_key.get(key, {}).get("market") == "A" else by_key.get(sib_key)
        h_item = by_key.get(sib_key) if by_key.get(sib_key, {}).get("market") == "HK" else by_key.get(key)
        if not a_item or not h_item:
            continue
        if a_item.get("market") != "A" or h_item.get("market") != "HK":
            continue
        seen.add(a_item["key"])
        seen.add(h_item["key"])
        pairs.append((a_item, h_item))

    if not pairs:
        return info

    fx = fetch_fx(cfg)
    info["fx"] = fx
    hkd = _to_float(fx.get("HKD"))
    if not hkd:
        return info

    splits = fetch_share_split(cfg, [a["symbol"] for a, _h in pairs])

    for a_item, h_item in pairs:
        split = splits.get(str(a_item["symbol"]))
        price_a = _to_float(a_item.get("price"))
        price_h = _to_float(h_item.get("price"))
        if not price_a or not price_h:
            continue

        premium = round((price_a / (price_h * hkd) - 1.0) * 100.0, 2)
        a_item["ah_premium_pct"] = premium
        h_item["ah_premium_pct"] = premium

        if not split or not split.get("a_shares_yi") or not split.get("h_shares_yi"):
            info["split_missing"].append(a_item["symbol"])
            continue

        mcap_ah = split["a_shares_yi"] * price_a + split["h_shares_yi"] * price_h * hkd
        mcap_ah = round(mcap_ah, 1)
        net_profit = _to_float(a_item.get("net_profit_yi"))
        pe_a = _to_float(a_item.get("pe_ttm"))
        pb_a = _to_float(a_item.get("pb"))
        mcap_a = _to_float(a_item.get("market_cap_yi"))
        net_assets = (mcap_a / pb_a) if (mcap_a and pb_a and pb_a > 0) else None

        for item in (a_item, h_item):
            item["market_cap_ah_yi"] = mcap_ah
            if net_profit and net_profit > 0:
                item["pe_ttm_ah"] = round(mcap_ah / net_profit, 2)
            if net_assets and net_assets > 0:
                item["pb_ah"] = round(mcap_ah / net_assets, 2)

        info["pairs"] += 1

    return info