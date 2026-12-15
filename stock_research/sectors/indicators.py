"""板块驱动指标抓取：外盘商品（新浪 hf_）+ 国内期货（新浪 nf_）+ 美股指（新浪 gb_）+ 本地缓存与历史序列。

为什么单独做一层：
个股研报只看公司自身财务与 K 线，无法回答「油价在哪」这类外生驱动问题。
本模块把商品价格、板块指数动量等「外生变量」抽出来，供板块页与个股页引用。

三套接口字段布局不同，必须分开解析：
    hf_ 外盘商品：0=最新 4=高 5=低 6=时间 7=昨收 12=日期 13=名称
    nf_ 国内期货：0=名称 1=时间 2=开 3=高 4=低 8=最新 10=昨结算 17=日期
    gb_ 美股指：  0=名称 1=最新 2=涨跌幅% 3=时间 4=涨跌额 5=开 6=高 7=低
国内期货必须用连续合约（代码后缀 0，如 nf_RB0），不带 0 会返回空串；
美股指代码带 `$`（如 gb_$sox 费半），正则必须允许 `$` 通过。

抓取失败一律降级为「无数据」并标注数据状态，绝不猜测数值。
"""

from __future__ import annotations

import csv
import json
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

SINA_ENDPOINT = "https://hq.sinajs.cn/list="
SINA_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
    "Referer": "https://finance.sina.com.cn",
}
DEFAULT_TTL_SECONDS = 300
_LINE_RE = re.compile(r'var hq_str_([\w$]+)="(.*)";')


def _cache_dir(cfg: Any) -> Path:
    base = getattr(cfg, "root_dir", None) or Path(".")
    out = Path(base) / ".cache" / "indicators"
    out.mkdir(parents=True, exist_ok=True)
    return out


def _parse_payload(payload: str) -> Optional[Dict[str, Any]]:
    """解析新浪 hf_ 合约字段：0=最新 4=高 5=低 6=时间 7=昨收 12=日期 13=名称。"""
    fields = payload.split(",")
    if len(fields) < 14 or not fields[0].strip():
        return None
    try:
        last = float(fields[0])
        prev_close = float(fields[7]) if fields[7].strip() else None
    except (TypeError, ValueError):
        return None
    change_pct = None
    if prev_close:
        change_pct = round((last - prev_close) / prev_close * 100.0, 2)
    return {
        "last": last,
        "prev_close": prev_close,
        "change_pct": change_pct,
        "high": _safe_float(fields[4]),
        "low": _safe_float(fields[5]),
        "quote_time": fields[6].strip(),
        "date": fields[12].strip(),
        "name": fields[13].strip(),
    }


def _parse_payload_nf(payload: str) -> Optional[Dict[str, Any]]:
    """解析新浪 nf_ 国内期货字段：0=名称 1=时间 2=开 3=高 4=低 8=最新 10=昨结算 17=日期。

    国内期货涨跌幅按「昨结算价」计算，与股票按昨收计算不同；缺失时退化为昨收。
    """
    fields = payload.split(",")
    if len(fields) < 18 or not fields[0].strip():
        return None
    last = _safe_float(fields[8])
    if not last:
        return None
    prev_close = _safe_float(fields[10]) or _safe_float(fields[6])
    change_pct = None
    if prev_close:
        change_pct = round((last - prev_close) / prev_close * 100.0, 2)
    raw_time = str(fields[1] or "").strip()
    quote_time = f"{raw_time[:2]}:{raw_time[2:4]}" if len(raw_time) >= 4 and raw_time.isdigit() else raw_time
    return {
        "last": last,
        "prev_close": prev_close,
        "change_pct": change_pct,
        "high": _safe_float(fields[3]),
        "low": _safe_float(fields[4]),
        "open": _safe_float(fields[2]),
        "quote_time": quote_time,
        "date": str(fields[17] or "").strip(),
        "name": str(fields[16] or fields[0]).strip(),
        "kind": "domestic_futures",
    }


def _parse_payload_gb(payload: str) -> Optional[Dict[str, Any]]:
    """解析新浪 gb_ 美股指字段：0=名称 1=最新 2=涨跌幅% 3=时间 4=涨跌额 5=开 6=高 7=低。

    与 hf_/nf_ 不同，gb_ 直接给涨跌幅，不需要按昨收换算。
    """
    fields = payload.split(",")
    if len(fields) < 8 or not fields[0].strip():
        return None
    last = _safe_float(fields[1])
    if not last:
        return None
    return {
        "last": last,
        "prev_close": None,
        "change_pct": _safe_float(fields[2]),
        "high": _safe_float(fields[6]),
        "low": _safe_float(fields[7]),
        "open": _safe_float(fields[5]),
        "quote_time": str(fields[3] or "").strip()[11:16],
        "date": str(fields[3] or "").strip()[:10],
        "name": str(fields[0]).strip(),
        "kind": "us_index",
    }


def _parse_payload_cffex(payload: str) -> Optional[Dict[str, Any]]:
    """解析中金所国债期货（nf_T0/nf_TF0/nf_TS0）：字段远超 40 项，布局与商品期货不同。

    实测：0=最新 1=高 2=低 7=结算 9=涨停 10=跌停 36=日期 37=时间 48=昨结算 49=名称。
    """
    fields = payload.split(",")
    if len(fields) < 50:
        return None
    last = _safe_float(fields[0])
    if not last:
        return None
    prev_close = _safe_float(fields[48]) or _safe_float(fields[7])
    change_pct = round((last - prev_close) / prev_close * 100.0, 2) if prev_close else None
    return {
        "last": last,
        "prev_close": prev_close,
        "change_pct": change_pct,
        "high": _safe_float(fields[1]),
        "low": _safe_float(fields[2]),
        "open": None,
        "quote_time": str(fields[37] or "").strip(),
        "date": str(fields[36] or "").strip(),
        "name": str(fields[49] or "").strip(),
        "kind": "cffex_futures",
    }


def _parse_any(symbol: str, payload: str) -> Optional[Dict[str, Any]]:
    """按代码前缀与字段数量选择解析器。"""
    if str(symbol).startswith("nf_"):
        if len(payload.split(",")) >= 50:  # 中金所国债期货字段数远多于商品期货
            return _parse_payload_cffex(payload)
        return _parse_payload_nf(payload)
    if str(symbol).startswith("gb_"):
        return _parse_payload_gb(payload)
    parsed = _parse_payload(payload)
    if parsed:
        parsed["kind"] = "overseas"
    return parsed


def _safe_float(text: str) -> Optional[float]:
    try:
        return float(str(text).strip())
    except (TypeError, ValueError):
        return None


def _read_cache(path: Path, ttl: int) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    ts = float(data.get("cached_at") or 0)
    if ttl > 0 and (time.time() - ts) > ttl:
        return None
    return data.get("quotes") or None


def _append_history(cache_dir: Path, quotes: Dict[str, Dict[str, Any]], max_dates: int = 260) -> None:
    """按 (日期, 代码) 记录收盘快照，形成可算多日变化的本地序列。"""
    path = cache_dir / "history.csv"
    rows: Dict[tuple, float] = {}
    if path.exists():
        try:
            with path.open("r", encoding="utf-8", newline="") as fh:
                for row in csv.DictReader(fh):
                    try:
                        rows[(row["date"], row["symbol"])] = float(row["last"])
                    except Exception:
                        continue
        except Exception:
            rows = {}
    for symbol, info in quotes.items():
        date = str(info.get("date") or "")[:10]
        if date and info.get("last") is not None:
            rows[(date, symbol)] = float(info["last"])
    dates = sorted({d for d, _s in rows})
    keep = set(dates[-max_dates:])
    try:
        with path.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(["date", "symbol", "last"])
            for (date, symbol), last in sorted(rows.items()):
                if date in keep:
                    writer.writerow([date, symbol, f"{last:.6f}"])
    except Exception:
        pass


def _load_history(cache_dir: Path) -> Dict[str, List[tuple]]:
    path = cache_dir / "history.csv"
    series: Dict[str, List[tuple]] = {}
    if not path.exists():
        return series
    try:
        with path.open("r", encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                try:
                    series.setdefault(row["symbol"], []).append((row["date"], float(row["last"])))
                except Exception:
                    continue
    except Exception:
        return {}
    for key in series:
        series[key].sort()
    return series


def fetch_driver_quotes(
    cfg: Any,
    sina_symbols: List[str],
    ttl: int = DEFAULT_TTL_SECONDS,
    timeout: Optional[float] = None,
) -> Dict[str, Dict[str, Any]]:
    """批量抓取驱动行情（外盘 hf_ / 国内期货 nf_ 可混传）；带本地缓存，失败时返回空字典而不是抛错。"""
    symbols = [s for s in dict.fromkeys(str(x).strip() for x in sina_symbols) if s]
    if not symbols:
        return {}

    cache_dir = _cache_dir(cfg)
    cache_file = cache_dir / "sina_latest.json"
    cached = _read_cache(cache_file, ttl)
    if cached and all(s in cached for s in symbols):
        return {s: cached[s] for s in symbols if s in cached}

    to_fetch = symbols if not cached else [s for s in symbols if s not in cached]
    fetched: Dict[str, Dict[str, Any]] = dict(cached or {})
    try:
        resp = requests.get(
            SINA_ENDPOINT + ",".join(to_fetch),
            headers=SINA_HEADERS,
            timeout=timeout or float(getattr(cfg, "timeout", 8) or 8),
        )
        resp.encoding = "gbk"
        if resp.status_code == 200:
            for line in resp.text.strip().splitlines():
                match = _LINE_RE.match(line.strip())
                if not match:
                    continue
                parsed = _parse_any(match.group(1), match.group(2))
                if parsed:
                    fetched[match.group(1)] = parsed
    except Exception:
        pass

    if fetched:
        try:
            cache_file.write_text(
                json.dumps({"cached_at": time.time(), "quotes": fetched}, ensure_ascii=False),
                encoding="utf-8",
            )
            _append_history(cache_dir, fetched)
        except Exception:
            pass

    return {s: fetched[s] for s in symbols if s in fetched}


def merge_drivers(
    drivers: List[Dict[str, Any]],
    quotes: Dict[str, Dict[str, Any]],
    history: Optional[Dict[str, List[tuple]]] = None,
) -> List[Dict[str, Any]]:
    """把板块档案里的驱动定义与实时行情合并成可直接渲染的结构。"""
    out: List[Dict[str, Any]] = []
    for drv in drivers or []:
        item = dict(drv or {})
        sina = str(item.get("sina") or "").strip()
        quote = quotes.get(sina) if sina else None
        if quote:
            item["last"] = quote.get("last")
            item["change_pct"] = quote.get("change_pct")
            item["high"] = quote.get("high")
            item["low"] = quote.get("low")
            item["open"] = quote.get("open")
            item["kind"] = quote.get("kind")
            item["quote_date"] = quote.get("date")
            item["quote_time"] = quote.get("quote_time")
            item["display_name"] = item.get("label") or quote.get("name")
            item["has_data"] = True
            series = (history or {}).get(sina) or []
            if len(series) >= 6:
                try:
                    base = series[-6][1]
                    if base:
                        item["change_5d_pct"] = round((series[-1][1] - base) / base * 100.0, 2)
                except Exception:
                    pass
        else:
            item["has_data"] = False
            item["display_name"] = item.get("label") or sina or "未配置"
        out.append(item)
    return out


def load_indicator_history(cfg: Any) -> Dict[str, List[tuple]]:
    """读取本地历史序列（用于计算多日变化）。"""
    try:
        return _load_history(_cache_dir(cfg))
    except Exception:
        return {}


def today_stamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")