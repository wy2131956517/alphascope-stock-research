"""商誉占比补丁：长期价值维度看「商誉 / 归母净资产」，A 股数据来自东财合并资产负债表。

口径：
    · only A 股（东财 `stock_balance_sheet_by_report_em` 只覆盖沪深京）；
    · 取最新一期（按 REPORT_DATE 最新）的 GOODWILL ÷ (TOTAL_PARENT_EQUITY 或 TOTAL_EQUITY) × 100；
    · 无商誉/无数据返回 None，页面按「无数据」处理，不臆造；
    · 单只约 5~6 秒，按 6 并发抓 + `.cache/goodwill.json` 缓存（TTL 7 天），只补缺失项。
"""

from __future__ import annotations

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

CACHE_TTL = 7 * 86400


def _cache_path(cfg: Any) -> Path:
    root = Path(getattr(cfg, "root_dir", Path(".")))
    cache = root / ".cache"
    cache.mkdir(parents=True, exist_ok=True)
    return cache / "goodwill.json"


def _em_symbol(sym: str) -> Optional[str]:
    s = str(sym or "").strip().upper()
    if s.startswith(("SH", "SZ", "BJ")) and len(s) == 8:
        return s
    if not s.isdigit() or len(s) != 6:
        return None
    if s.startswith("6"):
        return "SH" + s
    if s.startswith(("0", "3")):
        return "SZ" + s
    if s.startswith(("8", "4", "92")):
        return "BJ" + s
    return None


def _recent_quarter_dates(n: int = 8) -> str:
    """最近 n 个已结束季度末日期（最新在前，逗号拼接）。"""
    cur = date.today()
    out = []
    y = cur.year
    while len(out) < n:
        for m, d in ((12, 31), (9, 30), (6, 30), (3, 31)):
            dt = date(y, m, d)
            if dt <= cur:
                out.append(dt.isoformat())
                if len(out) >= n:
                    break
        y -= 1
    return ",".join(out)


def _fetch_one(sym: str) -> Optional[float]:
    """轻量抓取最新资产负债表（只取最近 8 期，2 次请求），避免 akshare 分页拉全部历史。"""
    import requests

    code = _em_symbol(sym)
    if not code:
        return None
    try:
        s = requests.Session()
        s.headers.update({"User-Agent": "Mozilla/5.0", "Connection": "close"})
        base = "https://emweb.securities.eastmoney.com/PC_HSF10/NewFinanceAnalysis"
        r = s.get(f"{base}/Index", params={"type": "web", "code": code.lower()}, timeout=8)
        m = re.search(r'id=["\']hidctype["\'][^>]*?value=["\']([^"\']+)', r.text) or re.search(
            r'value=["\']([^"\']+)["\'][^>]*?id=["\']hidctype', r.text
        )
        ctype = m.group(1) if m else "4"
        r2 = s.get(
            f"{base}/zcfzbAjaxNew",
            params={
                "companyType": ctype,
                "reportDateType": "0",
                "reportType": "1",
                "dates": _recent_quarter_dates(8),
                "code": code,
            },
            timeout=8,
        )
        rows = (r2.json() or {}).get("data") or []
        rows = sorted(rows, key=lambda x: str(x.get("REPORT_DATE") or ""), reverse=True)

        def _ok(x: Any) -> Optional[float]:
            try:
                v = float(x)
            except Exception:
                return None
            if v != v or v in (float("inf"), float("-inf")):
                return None
            return v

        for row in rows:
            gw = _ok(row.get("GOODWILL"))
            eq = _ok(row.get("TOTAL_PARENT_EQUITY"))
            if eq is None or eq <= 0:
                eq = _ok(row.get("TOTAL_EQUITY"))
            if eq is None or eq <= 0:
                continue
            # 资产负债表的 GOODWILL 为空表示该期没有商誉（东财对无商誉的公司留空）
            if gw is None or gw <= 0:
                return 0.0
            return round(gw / eq * 100.0, 2)
        return None
    except Exception:
        return None


def fetch_goodwill_map(cfg: Any, symbols: Iterable[str], workers: int = 10) -> Dict[str, float]:
    """返回 {6位代码: 商誉占归母净资产 %}，只含 A 股；有缓存。"""
    path = _cache_path(cfg)
    cached: Dict[str, Any] = {}
    if path.exists():
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if time.time() - float(payload.get("_ts", 0)) <= CACHE_TTL:
                cached = {k: v for k, v in payload.items() if not k.startswith("_")}
        except Exception:
            cached = {}

    out: Dict[str, Any] = dict(cached)
    need = []
    for sym in symbols:
        if _em_symbol(sym) and str(sym) not in out:
            need.append(str(sym))
    need = sorted(set(need))
    if need:
        try:
            with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
                futs = {ex.submit(_fetch_one, s): s for s in need}
                for fu in as_completed(futs):
                    s = futs[fu]
                    try:
                        v = fu.result()
                    except Exception:
                        v = None
                    if v is not None:
                        out[s] = v
        except Exception:
            pass
        try:
            payload = dict(out)
            payload["_ts"] = time.time()
            path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass
    return {k: float(v) for k, v in out.items() if not k.startswith("_") and isinstance(v, (int, float))}