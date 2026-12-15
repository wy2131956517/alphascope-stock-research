"""akshare 桥接层：把开源库 akshare 的接口包成「可用则用、不可用就降级」的可选依赖。

为什么单独一层：
    akshare 覆盖面极广（两融、龙虎榜、涨停池、资金流、解禁、股东户数……），但接口随版本与
    交易所改版经常变动。这里只挑「一次请求就能拿到全市场数据」的接口，避免逐票抓取被封；
    每个接口独立 try，任何一个失败只丢那一块，不影响整站构建。

已实测可用（akshare 1.20.78）：
    stock_margin_account_info   沪深两融合计（3449 个交易日，最新到 T-1）
    stock_zt_pool_em            当日涨停池（含量、连板数、炸板次数、所属行业）
    stock_lhb_detail_em         龙虎榜区间明细（可一次取 15 天全市场）
    stock_hsgt_fund_flow_summary_em  沪深港通资金（南向有数据）
已确认不可用：
    北向（沪股通/深股通）「成交净买额」自 2024-08 起停止披露，接口恒返回 0，因此不接入，
    避免在页面上把 0 当成「没有资金流入」误导判断。
"""

from __future__ import annotations

import contextlib
import io
import json
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

CACHE_TTL_SECONDS = 6 * 3600


def available() -> bool:
    try:
        import akshare  # noqa: F401

        return True
    except Exception:
        return False


def _cache_file(cfg: Any) -> Path:
    base = Path(getattr(cfg, "root_dir", None) or Path("."))
    out = base / ".cache"
    out.mkdir(parents=True, exist_ok=True)
    return out / "akshare_sentiment.json"


def _read_cache(path: Path, ttl: int) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    if ttl > 0 and (time.time() - float(data.get("cached_at") or 0)) > ttl:
        return None
    payload = data.get("payload")
    return payload if isinstance(payload, dict) and payload else None


def _quiet(fn, *args, **kwargs):
    """akshare 部分接口会往 stderr 打 tqdm 进度条，构建输出会被污染，这里吞掉。"""
    buf = io.StringIO()
    with contextlib.redirect_stderr(buf):
        return fn(*args, **kwargs)


def _num(val: Any) -> Optional[float]:
    try:
        if val is None or val == "" or str(val) in ("-", "--", "nan"):
            return None
        return float(val)
    except (TypeError, ValueError):
        return None


def _margin(ak, errors: List[str]) -> Dict[str, Any]:
    """两融：融资余额与平均维持担保比例是市场杠杆的直接读数。"""
    try:
        df = _quiet(ak.stock_margin_account_info)
        if df is None or df.empty:
            return {}
        df = df.copy()
        df["日期"] = df["日期"].astype(str)
        df = df.sort_values("日期")
        last = df.iloc[-1]
        out = {
            "fin_balance_yi": round(_num(last.get("融资余额")) or 0, 1),
            "short_balance_yi": round(_num(last.get("融券余额")) or 0, 1),
            "maintain_ratio_pct": _num(last.get("平均维持担保比例")),
            "as_of": str(last.get("日期"))[:10],
        }
        if len(df) >= 6:
            prev = _num(df.iloc[-6].get("融资余额"))
            if prev:
                out["fin_balance_5d_chg_pct"] = round((out["fin_balance_yi"] - prev) / prev * 100, 2)
        return out
    except Exception as exc:
        errors.append(f"两融: {type(exc).__name__}")
        return {}


def _limit_up(ak, errors: List[str], trade_date: str) -> Dict[str, Any]:
    """涨停池：涨停家数与最高连板是市场温度，炸板只数反映承接力。"""
    try:
        df = _quiet(ak.stock_zt_pool_em, date=trade_date)
        if df is None or df.empty:
            return {}
        sectors: Dict[str, int] = {}
        if "所属行业" in df.columns:
            for val in df["所属行业"].tolist():
                key = str(val or "未分类")
                sectors[key] = sectors.get(key, 0) + 1
        top = sorted(sectors.items(), key=lambda kv: -kv[1])[:5]
        streak = 0
        if "连板数" in df.columns:
            vals = [_num(x) or 0 for x in df["连板数"].tolist()]
            streak = int(max(vals)) if vals else 0
        broken = 0
        if "炸板次数" in df.columns:
            broken = sum(1 for x in df["炸板次数"].tolist() if (_num(x) or 0) > 0)
        return {
            "count": int(len(df)),
            "max_streak": streak,
            "broken_count": broken,
            "broken_rate_pct": round(broken / len(df) * 100, 1) if len(df) else None,
            "top_sectors": [{"name": k, "count": v} for k, v in top],
            "as_of": trade_date,
        }
    except Exception as exc:
        errors.append(f"涨停池: {type(exc).__name__}")
        return {}


def _lhb(ak, errors: List[str], days: int = 15) -> Dict[str, Any]:
    """龙虎榜：一次取全市场区间明细，再按代码聚合，避免逐票请求。"""
    try:
        end = datetime.now()
        start = end - timedelta(days=days)
        df = _quiet(ak.stock_lhb_detail_em, start_date=start.strftime("%Y%m%d"), end_date=end.strftime("%Y%m%d"))
        if df is None or df.empty:
            return {}
        by_symbol: Dict[str, Dict[str, Any]] = {}
        for _, row in df.iterrows():
            code = str(row.get("代码") or "").strip()
            if not code:
                continue
            item = by_symbol.setdefault(code, {"times": 0, "net_buy_yi": 0.0, "last_date": "", "reason": ""})
            item["times"] += 1
            item["net_buy_yi"] = round(item["net_buy_yi"] + (_num(row.get("龙虎榜净买额")) or 0) / 1e8, 3)
            date = str(row.get("上榜日") or "")[:10]
            if date >= item["last_date"]:
                item["last_date"] = date
                item["reason"] = str(row.get("上榜原因") or "")[:40]
        return {"window_days": days, "total_rows": int(len(df)), "symbols": by_symbol}
    except Exception as exc:
        errors.append(f"龙虎榜: {type(exc).__name__}")
        return {}


def _southbound(ak, errors: List[str]) -> Dict[str, Any]:
    """南向资金：北向自 2024-08 起停止披露每日净买入（接口恒为 0），只有南向还可用。"""
    try:
        df = _quiet(ak.stock_hsgt_fund_flow_summary_em)
        if df is None or df.empty:
            return {}
        south = df[df.get("资金方向") == "南向"] if "资金方向" in df.columns else df.iloc[0:0]
        total = sum(_num(x) or 0 for x in south.get("成交净买额", []))
        return {
            "net_buy_yi": round(total, 2),
            "as_of": str(df.iloc[0].get("交易日"))[:10],
            "note": "北向每日净买入自 2024-08 起停止披露，此处只给南向",
        }
    except Exception as exc:
        errors.append(f"南向: {type(exc).__name__}")
        return {}


def fetch_market_sentiment(cfg: Any, ttl: int = CACHE_TTL_SECONDS, trade_date: Optional[str] = None) -> Dict[str, Any]:
    """返回市场情绪包；任何一块失败只丢那一块，全部失败返回空字典。"""
    path = _cache_file(cfg)
    cached = _read_cache(path, ttl)
    if cached:
        return cached
    if not available():
        return {}

    import akshare as ak

    errors: List[str] = []
    stamp = trade_date or datetime.now().strftime("%Y%m%d")
    payload: Dict[str, Any] = {
        "margin": _margin(ak, errors),
        "limit_up": _limit_up(ak, errors, stamp),
        "lhb": _lhb(ak, errors),
        "south": _southbound(ak, errors),
        "gaps": ["北向每日净买入：交易所自 2024-08 起停止披露，未接入"],
    }
    if errors:
        payload["errors"] = errors
    if any(payload.get(k) for k in ("margin", "limit_up", "lhb", "south")):
        try:
            path.write_text(json.dumps({"cached_at": time.time(), "payload": payload}, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass
    return payload