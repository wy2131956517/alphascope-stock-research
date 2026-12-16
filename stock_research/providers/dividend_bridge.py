"""股息率补丁：A 股研报快照里 `dividend_yield_pct` 基本为空，高股息类策略因此失效。

这里用 akshare 的东财分红送配表（`stock_fhps_em`）重建：取近两个报告期的「每 10 股派现」，
累加成过去 12 个月的每股派现，再除以当前收盘价得到股息率。

口径要说清楚（页面也会写）：
    · 分母是当前股价，分子是最近两个报告期的方案派现，不是严格的 TTM 分红；
    · 只统计已披露的现金分红，不含特别分红与回购；
    · 接口按报告期一次性拿全市场，带缓存，失败则整体降级为「无数据」，不阻塞主流程。
"""

from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

CACHE_TTL = 6 * 3600
# 最近两个已披露报告期：2025 年报 + 2026 中报（随年份滚动更新）
PERIODS = ("20251231", "20260630")


def _cache_path(cfg: Any) -> Path:
    root = Path(getattr(cfg, "root_dir", Path(".")))
    cache = root / ".cache"
    cache.mkdir(parents=True, exist_ok=True)
    return cache / "dividend_yield.json"


def _load_cache(path: Path, ttl: int = CACHE_TTL) -> Optional[Dict[str, float]]:
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if time.time() - float(payload.get("_ts", 0)) > ttl:
            return None
        return {k: v for k, v in payload.items() if not k.startswith("_")}
    except Exception:
        return None


def _quiet() -> None:
    try:
        import warnings

        warnings.filterwarnings("ignore")
    except Exception:
        pass


def _per_share_map(periods: Iterable[str]) -> Dict[str, float]:
    """返回 {代码: 累计每股派现（元）}，跨报告期相加。"""
    import akshare as ak

    total: Dict[str, float] = {}
    for period in periods:
        try:
            df = ak.stock_fhps_em(date=period)
        except Exception:
            continue
        if df is None or df.empty or "代码" not in df.columns:
            continue
        col = "现金分红-现金分红比例"
        if col not in df.columns:
            continue
        for code, ratio in zip(df["代码"].astype(str).str.zfill(6), df[col]):
            try:
                val = float(ratio)
            except (TypeError, ValueError):
                continue
            if val <= 0:
                continue
            total[code] = total.get(code, 0.0) + val / 10.0  # 每 10 股派现 → 每股
    return total


def fetch_dividend_yield(
    cfg: Any,
    prices: Dict[str, float],
    periods: Iterable[str] = PERIODS,
    ttl: int = CACHE_TTL,
) -> Dict[str, float]:
    """返回 {代码: 股息率 %}；无数据时返回空字典，不抛异常。"""
    if not prices:
        return {}
    path = _cache_path(cfg)
    cached = _load_cache(path, ttl)
    if cached is not None:
        return {k: v for k, v in cached.items() if k in prices}
    _quiet()
    shots: Dict[str, float] = {}
    try:
        per_share = _per_share_map(periods)
    except Exception:
        per_share = {}
    if not per_share:
        return {}
    for code, price in prices.items():
        div = per_share.get(code)
        if not div or not price or price <= 0:
            continue
        pct = div / price * 100
        if 0 < pct < 30:  # 剔除异常值（拆股、数据错位）
            shots[code] = round(pct, 2)
    if shots:
        payload = dict(shots)
        payload["_ts"] = time.time()
        payload["_built"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass
    return shots