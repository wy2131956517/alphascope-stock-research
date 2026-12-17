"""公开前向账本：记录每次选股信号、次日开盘参考价、可买性以及 T+5/T+20 收益。

规则：
- 信号日 T 只能使用 T 日及之前的数据；参考买入价为 T+1 开盘价。
- 若 T+1 开盘涨停/无成交或委托被跳过，记为不可买，不伪造收益。
- T+5 / T+20 收益 = 对应交易日收盘价 / T+1 开盘参考价 - 1；基准同口径。
- 只有已经走完对应交易日才写入收益，否则明确标记为待成熟。
"""
from __future__ import annotations

import json
import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from .paper_trading import BENCHMARK_CODE, _limit_pct, _safe_float

STATE_FILE = "stock_research/data/paper_state.json"
REALTIME_STATE_FILE = "stock_research/data/realtime_paper_state.json"


def _clean_float(v: Any) -> Optional[float]:
    try:
        x = float(v)
    except Exception:
        return None
    if not math.isfinite(x):
        return None
    return x


def _round(v: Optional[float], n: int = 2) -> Optional[float]:
    return None if v is None else round(float(v), n)


def _load_json(path: Path) -> Dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _price_at(df: pd.DataFrame, idx: int, code: str) -> Optional[float]:
    try:
        if idx < 0 or idx >= len(df.index):
            return None
        if code not in df.columns:
            return None
        v = _clean_float(df.iloc[idx].get(code))
        return v if (v is not None and v > 0) else None
    except Exception:
        return None


def _collect_signals(root: Path) -> List[Dict[str, Any]]:
    """从每日模拟盘状态与盘中状态收集所有买入选股信号，并按 策略+信号日+代码 去重。"""
    state = _load_json(root / STATE_FILE)
    rt = _load_json(root / REALTIME_STATE_FILE)
    raw: Dict[Tuple[str, str, str], Dict[str, Any]] = {}

    def put(sid: str, item: Dict[str, Any], executed: bool) -> None:
        code = str(item.get("code") or "").zfill(6)
        sdate = str(item.get("signal_date") or item.get("date") or "")[:10]
        if not sid or not code or not sdate:
            return
        key = (sid, sdate, code)
        cur = raw.get(key)
        if cur is None:
            cur = {
                "strategy_id": sid,
                "signal_date": sdate,
                "code": code,
                "name": str(item.get("name") or code),
                "score": _clean_float(item.get("score")),
                "reason": str(item.get("reason") or ""),
                "source": "",
            }
            raw[key] = cur
        if executed:
            cur["source"] = "已成交买入"
            cur["exec_date_live"] = str(item.get("date") or "")[:10]
            cur["fill_price"] = _clean_float(item.get("price") or item.get("fill_price"))
        elif not cur.get("source"):
            cur["source"] = "待成交委托"
        if cur.get("score") is None:
            cur["score"] = _clean_float(item.get("score"))
        if not cur.get("name") and item.get("name"):
            cur["name"] = str(item.get("name"))

    accounts = state.get("strategies") or {}
    for sid, acc in accounts.items():
        if not isinstance(acc, dict):
            continue
        for t in acc.get("trades") or []:
            if str(t.get("side") or "").upper() == "BUY":
                put(str(sid), t, True)
        for o in acc.get("pending_orders") or []:
            if str(o.get("side") or "").upper() == "BUY":
                put(str(sid), o, False)

    # 盘中模拟盘 12-17 的真实执行/跳过结果，用来补齐最新信号的次日开盘可买性
    rt_orders: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    for o in rt.get("orders") or []:
        if str(o.get("side") or "").upper() != "BUY":
            continue
        sid = str(o.get("strategy_id") or "")
        code = str(o.get("code") or "").zfill(6)
        sdate = str(o.get("signal_date") or "")[:10]
        if sid and code and sdate:
            rt_orders[(sid, sdate, code)] = o
            # 盘中已发委托但日内模拟盘尚未记入成交的，也补成信号
            if (sid, sdate, code) not in raw:
                put(sid, o, False)
    for key, item in raw.items():
        o = rt_orders.get(key)
        if o is not None:
            status = str(o.get("status") or "").upper()
            if status == "FILLED":
                item["source"] = "已成交买入（盘中）"
            elif status in ("SKIPPED", "REJECTED", "FAILED", "CANCELLED"):
                item["source"] = "委托未成交（盘中）"
            item["rt_order"] = {
                "date": str(o.get("date") or "")[:10],
                "status": str(o.get("status") or ""),
                "skip_reason": str(o.get("skip_reason") or ""),
                "fill_price": _clean_float(o.get("fill_price")),
                "price_basis": str(o.get("price_basis") or ""),
            }
    return sorted(raw.values(), key=lambda r: (r["signal_date"], r["strategy_id"], r["code"]), reverse=True)


def _ret_from_open(ctx: Any, signal_date: str, code: str, horizon: int) -> Tuple[Optional[float], Optional[float]]:
    """返回 (股票收益%, 基准收益%)；未成熟返回 (None, None)。"""
    si = ctx.date_to_i.get(signal_date)
    if si is None:
        return None, None
    entry_i = si + 1
    target_i = si + horizon
    if entry_i >= len(ctx.dates) or target_i >= len(ctx.dates):
        return None, None
    entry_open = _price_at(ctx.open, entry_i, code)
    target_close = _price_at(ctx.close, target_i, code)
    if entry_open is None or target_close is None:
        return None, None
    stock_ret = (target_close / entry_open - 1.0) * 100.0
    bench_ret = None
    b_open = _price_at(ctx.open, entry_i, BENCHMARK_CODE)
    b_close = _price_at(ctx.close, target_i, BENCHMARK_CODE)
    if b_open and b_close:
        bench_ret = (b_close / b_open - 1.0) * 100.0
    return stock_ret, bench_ret


def _aggregate(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    def _stats(key: str, excess_key: str) -> Dict[str, Any]:
        vals = [r.get(key) for r in rows if r.get(key) is not None]
        exc = [r.get(excess_key) for r in rows if r.get(excess_key) is not None]
        if not vals:
            return {"n": 0, "win_rate": None, "avg_ret": None, "avg_excess": None}
        return {
            "n": len(vals),
            "win_rate": round(sum(1 for v in vals if v > 0) / len(vals) * 100.0, 1),
            "avg_ret": round(sum(vals) / len(vals), 2),
            "avg_excess": round(sum(exc) / len(exc), 2) if exc else None,
        }

    return {
        "buyable": sum(1 for r in rows if r.get("buyable") is True),
        "unbuyable": sum(1 for r in rows if r.get("buyable") is False),
        "pending_open": sum(1 for r in rows if r.get("buyable") is None),
        "t5": _stats("ret_5", "excess_5"),
        "t20": _stats("ret_20", "excess_20"),
    }


def build_forward_ledger(root: Path, ctx: Any, state: Optional[Dict[str, Any]] = None,
                         strategies: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """生成公开前向账本（只读当前及历史已发生的行情，不造未来数据）。"""
    root = Path(root)
    name_map = {st["id"]: st.get("name") or st["id"] for st in (strategies or [])}
    signals = _collect_signals(root)
    latest_date = ctx.dates[-1] if ctx.dates else ""
    latest_i = len(ctx.dates) - 1
    records: List[Dict[str, Any]] = []

    for sig in signals:
        sdate = sig["signal_date"]
        code = sig["code"]
        si = ctx.date_to_i.get(sdate)
        rt_order = sig.get("rt_order") or {}
        ref_date = ""
        open_price: Optional[float] = None
        open_source = ""
        buyable: Optional[bool] = None
        skip_reason = ""

        # 优先使用盘中模拟账户的真实执行/跳过记录（目前仅最新交易日）
        if rt_order:
            ref_date = rt_order.get("date") or ""
            status = str(rt_order.get("status") or "").upper()
            if status == "FILLED" and rt_order.get("fill_price"):
                open_price = float(rt_order["fill_price"])
                open_source = rt_order.get("price_basis") or "盘中模拟成交价"
                buyable = True
            elif status in ("SKIPPED", "REJECTED", "FAILED", "CANCELLED"):
                buyable = False
                skip_reason = rt_order.get("skip_reason") or f"委托未成交（{status}）"
                open_source = "盘中委托状态"
            else:
                buyable = None
                open_source = "盘中委托待成交"

        if buyable is None and open_price is None:
            if si is not None and si + 1 < len(ctx.dates) and si + 1 <= latest_i:
                ref_date = ctx.dates[si + 1]
                op = _price_at(ctx.open, si + 1, code)
                vol = _price_at(ctx.volume, si + 1, code)
                prev_c = _price_at(ctx.prev_close, si + 1, code)
                if op is None or vol is None or vol <= 0:
                    buyable = False
                    skip_reason = "次日无开盘价或停牌无成交量"
                elif prev_c is not None and op >= prev_c * (1.0 + _limit_pct(code) / 100.0 - 0.002):
                    buyable = False
                    skip_reason = "次日开盘涨停，买不到"
                else:
                    open_price = op
                    open_source = "次日开盘价"
                    buyable = True
            else:
                ref_date = ""
                buyable = None
                open_source = "待次日开盘"
                skip_reason = "下一交易日尚未发生"

        rec: Dict[str, Any] = {
            "strategy_id": sig["strategy_id"],
            "strategy": name_map.get(sig["strategy_id"], sig["strategy_id"]),
            "signal_date": sdate,
            "code": code,
            "name": sig.get("name") or code,
            "score": _round(sig.get("score"), 4),
            "reason": sig.get("reason") or "",
            "source": sig.get("source") or "",
            "entry_date": ref_date,
            "open_ref_price": _round(open_price, 3),
            "open_source": open_source,
            "buyable": buyable,
            "skip_reason": skip_reason,
            "ret_5": None,
            "bench_5": None,
            "excess_5": None,
            "ret_20": None,
            "bench_20": None,
            "excess_20": None,
            "t5_status": "unbuyable" if buyable is False else "pending",
            "t20_status": "unbuyable" if buyable is False else "pending",
        }

        if buyable is True and open_price is not None:
            for hz, ret_k, bench_k, excess_k, st_k in (
                (5, "ret_5", "bench_5", "excess_5", "t5_status"),
                (20, "ret_20", "bench_20", "excess_20", "t20_status"),
            ):
                rr, br = _ret_from_open(ctx, sdate, code, hz)
                if rr is not None:
                    rec[ret_k] = round(rr, 2)
                    rec[bench_k] = _round(br, 2)
                    rec[excess_k] = round(rr - br, 2) if br is not None else None
                    rec[st_k] = "matured"
                else:
                    si2 = ctx.date_to_i.get(sdate)
                    if si2 is not None and si2 + hz <= latest_i and si2 + 1 <= latest_i:
                        rec[st_k] = "missing_price"
                    else:
                        rec[st_k] = "pending"
        elif buyable is False:
            rec["t5_status"] = "unbuyable"
            rec["t20_status"] = "unbuyable"

        records.append(rec)

    by_strategy: Dict[str, Dict[str, Any]] = {}
    for sid in sorted(set(r["strategy_id"] for r in records)):
        rows = [r for r in records if r["strategy_id"] == sid]
        agg = _aggregate(rows)
        agg.update({"strategy_id": sid, "strategy": name_map.get(sid, sid), "signals": len(rows)})
        by_strategy[sid] = agg

    summary = _aggregate(records)
    summary.update({
        "signals": len(records),
        "strategies": len(by_strategy),
        "latest_signal_date": max((r["signal_date"] for r in records), default=""),
        "latest_price_date": latest_date,
        "matured_t5_strategies": sum(1 for v in by_strategy.values() if v["t5"]["n"] > 0),
        "matured_t20_strategies": sum(1 for v in by_strategy.values() if v["t20"]["n"] > 0),
    })

    return {
        "ok": True,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "asof": latest_date,
        "methodology": [
            "T 日收盘后产生选股信号，次日 T+1 开盘为参考买入价；开盘涨停或停牌无成交记作不可买。",
            "T+5 / T+20 收益 = 信号日后第 5 / 第 20 个交易日收盘价 ÷ T+1 开盘参考价 - 1。",
            "超额收益 = 个股收益 - 沪深300ETF（510300）同区间收益。",
            "只记录已经真实走完的交易日；未到期一律显示待成熟，不回填、不预测。",
            "每条信号对应模拟盘实际发出的买入委托/成交；已持有不动或未产生买入委托的持仓不重复记信号。",
        ],
        "summary": summary,
        "by_strategy": list(by_strategy.values()),
        "records": records,
    }