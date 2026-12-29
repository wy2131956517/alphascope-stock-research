"""同花顺免费只读数据接入（基于 GitHub 公开项目 ``thsdk``）。

说明：
- 该通道使用 ``thsdk`` 自带的只读查询与临时账号，不需要付费接口密钥；
- 临时账号存在频率限制，也可能随上游策略调整而失效，因此所有接口都做了失败降级；
- 仅用于研究参考，不冒充同花顺官方授权接口，也不包含交易所 Level-2 全量行情。

主要能力：同花顺五档盘口、逐笔成交、个股研报、7×24 快讯、问财选股。
"""

from __future__ import annotations

import os
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
SESSION_DIR = ROOT / ".cache" / "thsdk"
CN_TZ = ZoneInfo("Asia/Shanghai")

_AUTH_LOCK = threading.Lock()
_AUTH_DONE = False
_AUTH_FAILED_AT = 0.0
_AUTH_RETRY_SEC = 30.0


def _thsdk():
    try:
        import thsdk  # type: ignore

        return thsdk
    except Exception:
        return None


def to_ths_code(code: str) -> str:
    """把 A 股代码转换为同花顺完整代码：沪市 USHA，深市 USZA。"""
    c = str(code or "").strip()
    low = c.lower()
    if low.startswith(("usha", "usza", "usta", "ustm")):
        return c.upper()
    digits = low.replace("sh", "").replace("sz", "").replace("bj", "").split(".")[0]
    if len(digits) != 6 or not digits.isdigit():
        return ""
    if digits.startswith("92"):
        return "USTM" + digits
    if digits.startswith(("4", "8")):
        return "USTA" + digits
    if low.startswith("sh") or digits.startswith(("6", "9", "5")):
        return "USHA" + digits
    return "USZA" + digits


def to_plain_code(code: str) -> str:
    """从同花顺完整代码或普通代码中提取 6 位数字代码。"""
    s = str(code or "").strip().upper()
    if s.startswith(("USHA", "USZA", "USTA", "USTM")):
        s = s[4:]
    s = s.lower().replace("sh", "").replace("sz", "").replace("bj", "").split(".")[0]
    return s if len(s) == 6 and s.isdigit() else str(code or "").strip()


def ensure_auth(force: bool = False) -> bool:
    """登录同花顺只读会话。优先使用环境变量账号，否则使用库自带临时账号。"""
    global _AUTH_DONE, _AUTH_FAILED_AT
    if _AUTH_DONE and not force:
        return True
    if not force and time.time() - _AUTH_FAILED_AT < _AUTH_RETRY_SEC:
        return False
    thsdk = _thsdk()
    if thsdk is None:
        _AUTH_FAILED_AT = time.time()
        return False
    SESSION_DIR.mkdir(parents=True, exist_ok=True)
    with _AUTH_LOCK:
        old_cwd = os.getcwd()
        try:
            os.chdir(SESSION_DIR)
            username = (os.getenv("THS_USERNAME") or "").strip()
            password = os.getenv("THS_PASSWORD") or ""
            ok = bool(thsdk.auth(username, password) if username and password else thsdk.auth())
            _AUTH_DONE = ok
            if not ok:
                _AUTH_FAILED_AT = time.time()
            return ok
        except Exception:
            _AUTH_FAILED_AT = time.time()
            return False
        finally:
            try:
                os.chdir(old_cwd)
            except Exception:
                pass


def _retry(fn, attempts: int = 3, delay: float = 0.45):
    """对同花顺免费接口做轻量重试；临时账号偶发 query_failed 时尤其有用。"""
    for i in range(max(1, attempts)):
        try:
            return fn()
        except Exception:
            if i + 1 < attempts:
                time.sleep(delay * (i + 1))
    return None


def _as_dict(obj: Any) -> Dict[str, Any]:
    if isinstance(obj, dict):
        return obj
    if hasattr(obj, "to_dict"):
        try:
            data = obj.to_dict()
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}
    return {}


def _clean_text(value: Any) -> str:
    return str(value or "").replace("\u3000", " ").strip()


def fetch_quotes(codes: Iterable[str]) -> Dict[str, Dict[str, Any]]:
    """查询同花顺实时快照，返回 {6位代码: 行情字典}。"""
    thsdk = _thsdk()
    if thsdk is None or not ensure_auth():
        return {}
    tcs = [to_ths_code(c) for c in codes]
    tcs = [x for x in tcs if x]
    out: Dict[str, Dict[str, Any]] = {}
    for i in range(0, len(tcs), 30):
        batch = tcs[i : i + 30]
        try:
            rows = _retry(lambda b=batch: thsdk.quote_snapshots(b)) or []
        except Exception:
            rows = []
        for row in rows:
            d = _as_dict(row)
            code = to_plain_code(d.get("ths_code") or "")
            if not code:
                continue
            out[code] = {
                "code": code,
                "name": str(d.get("name") or "").strip(),
                "price": float(d.get("price") or 0),
                "prev_close": float(d.get("previous_close") or 0),
                "open": float(d.get("open") or 0),
                "high": float(d.get("high") or 0),
                "low": float(d.get("low") or 0),
                "volume": float(d.get("volume") or 0),
                "turnover": float(d.get("turnover") or 0),
                "pct": float(d.get("change_percent") or 0),
            }
    return out


def fetch_order_books(codes: Iterable[str]) -> Dict[str, Dict[str, Any]]:
    """查询同花顺五档盘口，返回 {6位代码: {bids, asks}}。"""
    thsdk = _thsdk()
    if thsdk is None or not ensure_auth():
        return {}
    tcs = [to_ths_code(c) for c in codes]
    tcs = [x for x in tcs if x]
    out: Dict[str, Dict[str, Any]] = {}
    for i in range(0, len(tcs), 30):
        batch = tcs[i : i + 30]
        try:
            rows = _retry(lambda b=batch: thsdk.depth(b)) or []
        except Exception:
            rows = []
        for row in rows:
            d = _as_dict(row)
            code = to_plain_code(d.get("ths_code") or "")
            if not code:
                continue
            bids = [
                {"price": float(x.get("price") or 0), "volume": float(x.get("volume") or 0)}
                for x in (d.get("bids") or [])
                if isinstance(x, dict)
            ]
            asks = [
                {"price": float(x.get("price") or 0), "volume": float(x.get("volume") or 0)}
                for x in (d.get("asks") or [])
                if isinstance(x, dict)
            ]
            out[code] = {"bids": bids, "asks": asks}
    return out


def fetch_ticks(code: str, count: int = 30) -> List[Dict[str, Any]]:
    """查询同花顺最近普通逐笔成交。"""
    thsdk = _thsdk()
    if thsdk is None or not ensure_auth():
        return []
    tc = to_ths_code(code)
    if not tc:
        return []
    try:
        rows = _retry(lambda: thsdk.tick_level1(tc, count=max(1, min(100, int(count))))) or []
    except Exception:
        return []
    out: List[Dict[str, Any]] = []
    for row in rows:
        d = _as_dict(row)
        ts = d.get("time")
        try:
            t_text = datetime.fromtimestamp(int(ts), CN_TZ).strftime("%H:%M:%S")
        except Exception:
            t_text = str(ts or "")
        out.append(
            {
                "time": t_text,
                "price": float(d.get("price") or 0),
                "volume": float(d.get("volume") or 0),
                "deal_type": d.get("deal_type"),
                "transaction_count": d.get("transaction_count"),
            }
        )
    return out


def fetch_research_reports(code: str, limit: int = 6) -> List[Dict[str, Any]]:
    """查询个股最新券商研报列表（标题、机构、分析师、评级、摘要、链接）。"""
    thsdk = _thsdk()
    if thsdk is None or not ensure_auth():
        return []
    tc = to_ths_code(code)
    if not tc:
        return []
    try:
        result = _retry(
            lambda: thsdk.list_security_research_reports(security=tc, traversal={"mode": "page"}),
            attempts=3,
        )
    except Exception:
        return []
    if result is None:
        return []
    items = getattr(result, "items", None) or []
    out: List[Dict[str, Any]] = []
    for item in items[: max(1, int(limit))]:
        d = _as_dict(item)
        out.append(
            {
                "item_id": str(d.get("item_id") or ""),
                "date": str(d.get("time") or ""),
                "title": _clean_text(d.get("title")),
                "url": str(d.get("url") or ""),
                "abstract": _clean_text(d.get("abstract")),
                "org": _clean_text(d.get("org")),
                "researcher": _clean_text(d.get("researcher")),
                "rating": _clean_text(d.get("rating")),
                "rating_change": _clean_text(d.get("rating_change")),
                "eps": _clean_text(d.get("eps")),
                "price": _clean_text(d.get("price")),
            }
        )
    return out


def fetch_news(limit: int = 40) -> List[Dict[str, Any]]:
    """查询同花顺 7×24 快讯。"""
    thsdk = _thsdk()
    if thsdk is None or not ensure_auth():
        return []
    try:
        result = _retry(lambda: thsdk.news(page=1, page_size=max(1, min(50, int(limit)))), attempts=3)
    except Exception:
        return []
    if result is None:
        return []
    items = getattr(result, "items", None) or []
    out: List[Dict[str, Any]] = []
    for item in items[: max(1, int(limit))]:
        d = _as_dict(item)
        ctime = d.get("ctime") or d.get("rtime") or 0
        time_text = ""
        try:
            dt = datetime.fromtimestamp(int(ctime), CN_TZ)
            now = datetime.now(CN_TZ)
            time_text = dt.strftime("%H:%M") if dt.date() == now.date() else dt.strftime("%m-%d %H:%M")
        except Exception:
            time_text = ""
        out.append(
            {
                "id": str(d.get("id") or ""),
                "time": time_text,
                "title": _clean_text(d.get("title")),
                "digest": _clean_text(d.get("digest") or d.get("short")),
                "url": str(d.get("url") or ""),
            }
        )
    return out


def fetch_wencai(query: str, limit: int = 15) -> Dict[str, Any]:
    """执行一次简单问财条件选股，返回 {query, fields, rows}。"""
    thsdk = _thsdk()
    empty = {"query": query, "fields": [], "rows": []}
    if thsdk is None or not ensure_auth():
        return empty
    try:
        result = _retry(
            lambda: thsdk.wencai_nlp(query, markets=["USHA", "USZA"], limit=max(1, min(50, int(limit)))),
            attempts=2,
        )
    except Exception:
        return empty
    if result is None:
        return empty
    data = _as_dict(result)
    fields = [_clean_text(f.get("display_name")) for f in (data.get("fields") or []) if _clean_text(f.get("display_name"))]
    rows: List[Dict[str, Any]] = []
    for row in data.get("rows") or []:
        if not isinstance(row, dict):
            continue
        cells = row.get("cells") or []
        values: List[Any] = []
        for cell in cells:
            if not isinstance(cell, dict):
                continue
            name = str(cell.get("name") or "")
            if name == "code":
                continue
            values.append(cell.get("value"))
        rows.append(
            {
                "code": str(row.get("code") or ""),
                "market": str(row.get("market") or ""),
                "values": values,
            }
        )
    return {"query": query, "fields": fields, "rows": rows}