"""港股 / 美股 / A 股兜底的历史估值分位：百度股市通估值序列（经 akshare 封装）。

为什么需要：原项目里 PE/PB 历史分位只有 A 股有（baostock 日序列），港股 24 只、美股 15 只
的 `pe_percentile` 长期是空的，长期价值评分的「估值与安全边际」维度因此缺一项。

口径：
    · 百度股市通「市盈率(TTM)」「市净率」近三年日序列（约 700~1100 个点）；
    · 分位 = 序列里 ≤ 当前值的比例；当前值取序列最后一个有效值；
    · 序列点少于 120 个或全为空则返回 None，不猜。
"""

from __future__ import annotations

import time
import warnings
from pathlib import Path
from typing import Any, Dict, Optional

from ..models import ValuationHistory

CACHE_TTL = 12 * 3600


def _cache_path(cfg: Any) -> Path:
    root = Path(getattr(cfg, "root_dir", Path(".")))
    cache = root / ".cache"
    cache.mkdir(parents=True, exist_ok=True)
    return cache / "valuation_baidu.json"


def _load_cache(cfg: Any) -> Dict[str, Any]:
    p = _cache_path(cfg)
    if not p.exists():
        return {}
    try:
        payload = __import__("json").loads(p.read_text(encoding="utf-8"))
        if time.time() - float(payload.get("_ts", 0)) > CACHE_TTL:
            return {}
        return payload
    except Exception:
        return {}


def _save_cache(cfg: Any, payload: Dict[str, Any]) -> None:
    try:
        payload = dict(payload)
        payload["_ts"] = time.time()
        _cache_path(cfg).write_text(__import__("json").dumps(payload, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def _stats(df: Any) -> Optional[Dict[str, float]]:
    if df is None or getattr(df, "empty", True):
        return None
    try:
        vals = [float(v) for v in df["value"].tolist() if v is not None and str(v) not in ("nan", "None", "")]
    except Exception:
        return None
    vals = [v for v in vals if v == v and v > 0]
    if len(vals) < 120:
        return None
    cur = vals[-1]
    pct = sum(1 for x in vals if x <= cur) / len(vals) * 100.0
    srt = sorted(vals)
    med = srt[len(srt) // 2]
    return {
        "current": round(cur, 2),
        "pct": round(pct, 1),
        "min": round(srt[0], 2),
        "median": round(med, 2),
        "max": round(srt[-1], 2),
        "n": len(vals),
    }


def fetch_valuation_history_baidu(
    ticker: Any, cfg: Any = None, years: int = 3
) -> Optional[ValuationHistory]:
    """返回港/美股（或 A 股兜底）的 ValuationHistory；失败返回 None，绝不抛异常。"""
    cache = _load_cache(cfg) if cfg is not None else {}
    ck = f"{getattr(ticker, 'market', '')}:{getattr(ticker, 'symbol', '')}"
    if ck in cache and isinstance(cache[ck], dict):
        hit = cache[ck]
        if hit.get("pe_pct") is not None or hit.get("pb_pct") is not None:
            return ValuationHistory(
                years=years,
                sample_days=int(hit.get("n") or 0),
                pe_current=hit.get("pe_cur"),
                pe_percentile=hit.get("pe_pct"),
                pe_min=hit.get("pe_min"),
                pe_median=hit.get("pe_median"),
                pe_max=hit.get("pe_max"),
                pb_current=hit.get("pb_cur"),
                pb_percentile=hit.get("pb_pct"),
                pb_min=hit.get("pb_min"),
                pb_median=hit.get("pb_median"),
                pb_max=hit.get("pb_max"),
            )

    try:
        import akshare as ak
    except Exception:
        return None

    market = getattr(ticker, "market", "")
    sym = getattr(ticker, "symbol", "")
    fn = {"HK": ak.stock_hk_valuation_baidu, "US": ak.stock_us_valuation_baidu, "A": ak.stock_zh_valuation_baidu}.get(market)
    if fn is None:
        return None

    def _call(ind: str) -> Optional[Dict[str, float]]:
        for attempt in range(2):
            try:
                return _stats(fn(symbol=sym, indicator=ind, period="近三年"))
            except Exception:
                if attempt == 0:
                    time.sleep(0.4)
        return None

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        pe_st = _call("市盈率(TTM)")
        pb_st = _call("市净率")

    if not pe_st and not pb_st:
        return None

    entry = {
        "n": (pe_st or pb_st or {}).get("n", 0),
        "pe_cur": (pe_st or {}).get("current"),
        "pe_pct": (pe_st or {}).get("pct"),
        "pe_min": (pe_st or {}).get("min"),
        "pe_median": (pe_st or {}).get("median"),
        "pe_max": (pe_st or {}).get("max"),
        "pb_cur": (pb_st or {}).get("current"),
        "pb_pct": (pb_st or {}).get("pct"),
        "pb_min": (pb_st or {}).get("min"),
        "pb_median": (pb_st or {}).get("median"),
        "pb_max": (pb_st or {}).get("max"),
    }
    if cfg is not None:
        cache = cache or {}
        cache[ck] = entry
        _save_cache(cfg, cache)

    return ValuationHistory(
        years=years,
        sample_days=int(entry.get("n") or 0),
        pe_current=entry.get("pe_cur"),
        pe_percentile=entry.get("pe_pct"),
        pe_min=entry.get("pe_min"),
        pe_median=entry.get("pe_median"),
        pe_max=entry.get("pe_max"),
        pb_current=entry.get("pb_cur"),
        pb_percentile=entry.get("pb_pct"),
        pb_min=entry.get("pb_min"),
        pb_median=entry.get("pb_median"),
        pb_max=entry.get("pb_max"),
    )