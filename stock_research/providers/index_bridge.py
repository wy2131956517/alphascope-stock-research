"""指数基准：组合与策略一直缺一个「大盘同期涨了多少」的对照。

数据走新浪指数日线（`index_zh_daily_sina`），原因很实际：东财的指数接口在批量请求下会限流，
而新浪这条路径稳定、无需密钥、历史足够长。缓存 6 小时，失败返回空序列，调用方降级处理。

指数代码约定（新浪格式）：
    sh000300 沪深300 / sh000905 中证500 / sz399006 创业板指 / sh000001 上证指数
"""

from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

import pandas as pd

CACHE_TTL = 6 * 3600
DEFAULT_BENCHMARK = "sh000300"
BENCHMARK_LABELS = {
    "sh000300": "沪深300",
    "sh000905": "中证500",
    "sh000001": "上证指数",
    "sz399006": "创业板指",
}


def _cache_path(cfg: Any, symbol: str) -> Path:
    root = Path(getattr(cfg, "root_dir", Path(".")))
    cache = root / ".cache"
    cache.mkdir(parents=True, exist_ok=True)
    return cache / f"index_daily_{symbol}.json"


def _load(path: Path, ttl: int) -> Optional[Dict[str, float]]:
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if time.time() - float(payload.get("_ts", 0)) > ttl:
            return None
        rows = payload.get("rows") or {}
        return {k: float(v) for k, v in rows.items()}
    except Exception:
        return None


def fetch_index_close(
    cfg: Any,
    symbol: str = DEFAULT_BENCHMARK,
    ttl: int = CACHE_TTL,
) -> pd.Series:
    """返回指数字数收盘价序列（DatetimeIndex）。无数据时返回空 Series。"""
    path = _cache_path(cfg, symbol)
    rows = _load(path, ttl)
    if rows is None:
        rows = {}
        try:
            import warnings

            warnings.filterwarnings("ignore")
            import akshare as ak

            df = ak.index_zh_daily_sina(symbol=symbol)
            if df is not None and not df.empty and "close" in df.columns:
                for date, close in zip(df["date"], df["close"]):
                    try:
                        rows[str(date)[:10]] = float(close)
                    except (TypeError, ValueError):
                        continue
        except Exception:
            rows = {}
        if rows:
            try:
                path.write_text(
                    json.dumps({"_ts": time.time(), "_built": datetime.now().strftime("%Y-%m-%d %H:%M"), "rows": rows}, ensure_ascii=False),
                    encoding="utf-8",
                )
            except Exception:
                pass
    if not rows:
        return pd.Series(dtype=float)
    s = pd.Series(rows)
    s.index = pd.to_datetime(s.index)
    return s.sort_index()


def benchmark_stats(
    port_daily: pd.Series,
    index_daily: pd.Series,
    risk_free: float = 0.02,
    trading_days: int = 252,
) -> Dict[str, Any]:
    """组合日收益 vs 指数日收益：超额、beta、alpha、相关系数、跟踪误差、信息比率。"""
    if port_daily.empty or index_daily.empty:
        return {}
    df = pd.concat([port_daily.rename("p"), index_daily.rename("b")], axis=1).dropna()
    if len(df) < 20:
        return {"error": f"重叠交易日仅 {len(df)} 天，不足以计算相对指标"}
    p, b = df["p"], df["b"]
    years = len(df) / trading_days
    p_total = float((1 + p).prod() - 1)
    b_total = float((1 + b).prod() - 1)
    p_ann = float((1 + p_total) ** (1 / years) - 1) if years > 0 else 0.0
    b_ann = float((1 + b_total) ** (1 / years) - 1) if years > 0 else 0.0
    var_b = float(b.var())
    beta = float(p.cov(b) / var_b) if var_b > 0 else None
    alpha = (p_ann - risk_free) - beta * (b_ann - risk_free) if beta is not None else None
    corr = float(p.corr(b))
    diff = p - b
    te = float(diff.std() * (trading_days ** 0.5))
    excess_ann = p_ann - b_ann
    return {
        "days": int(len(df)),
        "start": str(df.index[0].date()),
        "end": str(df.index[-1].date()),
        "portfolio_total_pct": round(p_total * 100, 2),
        "benchmark_total_pct": round(b_total * 100, 2),
        "excess_total_pct": round((p_total - b_total) * 100, 2),
        "portfolio_ann_pct": round(p_ann * 100, 2),
        "benchmark_ann_pct": round(b_ann * 100, 2),
        "excess_ann_pct": round(excess_ann * 100, 2),
        "beta": round(beta, 2) if beta is not None else None,
        "alpha_ann_pct": round(alpha * 100, 2) if alpha is not None else None,
        "corr": round(corr, 2),
        "tracking_error_pct": round(te * 100, 2),
        "information_ratio": round(excess_ann / te, 2) if te > 0 else None,
    }


def benchmark_series(
    port_daily: pd.Series,
    index_close: pd.Series,
    trading_days: int = 252,
) -> Dict[str, Any]:
    """给页面用的净值序列（对齐到重叠交易日，起点都归一为 1）。"""
    if port_daily.empty or index_close.empty:
        return {}
    idx_ret = index_close.pct_change().dropna()
    df = pd.concat([port_daily.rename("p"), idx_ret.rename("b")], axis=1).dropna()
    if len(df) < 20:
        return {}
    p_nav = (1 + df["p"]).cumprod()
    b_nav = (1 + df["b"]).cumprod()
    return {
        "dates": [str(d.date()) for d in df.index],
        "portfolio": [round(float(x), 4) for x in p_nav.tolist()],
        "benchmark": [round(float(x), 4) for x in b_nav.tolist()],
    }