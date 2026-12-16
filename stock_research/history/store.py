"""历史分析快照存档与事后对账。

为什么要存：一次评分只说「今天怎么看」，不存下来就永远无法回答
「上周那个 A 档后来涨了没有」。每次构建把每只标的的
综合分 + 三视角分（短期/中期/长期）按天写进 docs/history/YYYY-MM-DD.json，
同一天多次构建只保留最后一次（相当于收盘快照）。

对账逻辑（build_history_summary）：
  - 以最早一天的价格为基准，按当天的分档（A/B/C/D）分组，看之后到最新一天的真实涨跌；
  - 同时给出每个视角的「A−D 组收益差」，这就是「这套分有没有用」的最直接答卷。
样本会随天数累积而变多，现在只能算「起步样本」，别拿一两天的数据当结论。
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

_ROW_KEYS = (
    "key", "symbol", "name", "market", "price", "change_pct",
    "overall_score", "rating", "action_label", "buy_low", "buy_high",
    "stop_loss_price", "target_price_cons", "target_price_base",
    "h_short", "h_mid", "h_long",
    "g_short", "g_mid", "g_long",
    "l_short", "l_mid", "l_long",
    "report_href",
)

_HORIZON_KEYS = ("short", "mid", "long")
_GRADES = ("A", "B", "C", "D")


def row_from_item(s: Dict[str, Any]) -> Dict[str, Any]:
    """把 manifest 里的单只标压成一行快照记录。"""
    hs, hm, hl = s.get("h_short") or {}, s.get("h_mid") or {}, s.get("h_long") or {}
    row = {
        "key": s.get("key"),
        "symbol": s.get("symbol"),
        "name": s.get("name"),
        "market": s.get("market"),
        "price": s.get("price"),
        "change_pct": s.get("change_pct"),
        "overall_score": s.get("overall_score"),
        "rating": s.get("rating"),
        "action_label": s.get("action_label"),
        "buy_low": s.get("buy_low"),
        "buy_high": s.get("buy_high"),
        "stop_loss_price": s.get("stop_loss_price"),
        "target_price_cons": s.get("target_price_cons"),
        "target_price_base": s.get("target_price_base"),
        "h_short": hs.get("score"),
        "h_mid": hm.get("score"),
        "h_long": hl.get("score"),
        "g_short": hs.get("grade"),
        "g_mid": hm.get("grade"),
        "g_long": hl.get("grade"),
        "l_short": hs.get("label"),
        "l_mid": hm.get("label"),
        "l_long": hl.get("label"),
        "report_href": s.get("report_href"),
    }
    return {k: row.get(k) for k in _ROW_KEYS}


def _num(v: Any) -> Optional[float]:
    if isinstance(v, bool) or v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if f != f else f


def save_snapshot(
    history_dir: Path,
    rows: List[Dict[str, Any]],
    date_str: Optional[str] = None,
    updated_at: Optional[str] = None,
) -> Path:
    """写入/覆盖某一天的快照（同一天多次构建只保留最后一次）。"""
    history_dir = Path(history_dir)
    history_dir.mkdir(parents=True, exist_ok=True)
    day = date_str or datetime.now().strftime("%Y-%m-%d")
    payload = {
        "date": day,
        "updated_at": updated_at or datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "n": len(rows),
        "rows": rows,
    }
    path = history_dir / f"{day}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def load_history(history_dir: Path) -> Dict[str, Dict[str, Any]]:
    """读取全部历史快照：{date: payload}，按日期升序。"""
    history_dir = Path(history_dir)
    out: Dict[str, Dict[str, Any]] = {}
    if not history_dir.exists():
        return out
    for p in sorted(history_dir.glob("????-??-??.json")):
        try:
            payload = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        day = payload.get("date") or p.stem
        out[day] = payload
    return dict(sorted(out.items()))


def backfill_from_reports(
    reports_dir: Path,
    history_dir: Path,
    compute_from_report,
    row_from_item_fn=row_from_item,
    overwrite: bool = False,
) -> Dict[str, int]:
    """从 reports/*.json 文件名的日期后缀回填历史快照（仅补缺失的日期）。"""
    reports_dir = Path(reports_dir)
    history_dir = Path(history_dir)
    history_dir.mkdir(parents=True, exist_ok=True)
    by_date: Dict[str, Dict[str, tuple]] = {}
    for jp in reports_dir.glob("*.json"):
        if jp.name.endswith("_audit.json"):
            continue
        m = re.search(r"_(\d{8})\.json$", jp.name)
        if not m or not jp.with_suffix(".html").exists():
            continue
        day = f"{m.group(1)[:4]}-{m.group(1)[4:6]}-{m.group(1)[6:8]}"
        target = history_dir / f"{day}.json"
        if target.exists() and not overwrite:
            continue
        try:
            d = json.loads(jp.read_text(encoding="utf-8"))
        except Exception:
            continue
        tk = d.get("ticker") or {}
        if not tk.get("symbol") or not tk.get("market"):
            continue
        key = f"{tk['market']}:{tk['symbol']}"
        gen = str(d.get("generated_at") or "")
        bucket = by_date.setdefault(day, {})
        if key not in bucket or gen >= bucket[key][0]:
            bucket[key] = (gen, d)

    filled: Dict[str, int] = {}
    for day, bucket in sorted(by_date.items()):
        rows: List[Dict[str, Any]] = []
        for key, (_gen, d) in sorted(bucket.items()):
            try:
                from ..analysis.horizons import item_from_report

                item = item_from_report(d)
                hz = compute_from_report(d)
                merged = {**item, **hz}
                rows.append(row_from_item_fn(merged))
            except Exception:
                continue
        if rows:
            save_snapshot(history_dir, rows, date_str=day, updated_at=f"{day} 回填")
            filled[day] = len(rows)
    return filled


def _avg(xs: List[float]) -> Optional[float]:
    return round(sum(xs) / len(xs), 1) if xs else None


def build_history_summary(history: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """汇总时间线 + 按档位的后续收益对账 + 评分变迁。"""
    dates = sorted(history.keys())
    out: Dict[str, Any] = {"ok": True, "dates": [], "reconcile": [], "movers": {}, "latest": None}
    if not dates:
        return out

    timeline = []
    for d in dates:
        rows = history[d].get("rows") or []
        timeline.append(
            {
                "date": d,
                "n": len(rows),
                "updated_at": history[d].get("updated_at", ""),
                "avg_overall": _avg([_num(r.get("overall_score")) for r in rows if _num(r.get("overall_score")) is not None] or []),
                "avg_short": _avg([_num(r.get("h_short")) for r in rows if _num(r.get("h_short")) is not None] or []),
                "avg_mid": _avg([_num(r.get("h_mid")) for r in rows if _num(r.get("h_mid")) is not None] or []),
                "avg_long": _avg([_num(r.get("h_long")) for r in rows if _num(r.get("h_long")) is not None] or []),
            }
        )
    out["dates"] = timeline

    latest_day = dates[-1]
    latest_rows = {r.get("key"): r for r in (history[latest_day].get("rows") or []) if r.get("key")}
    out["latest"] = {"date": latest_day, "n": len(latest_rows)}

    # 对账：每个历史日（非最新）→ 最新日 的收益，按当天档位分组
    reconcile: List[Dict[str, Any]] = []
    for d in dates[:-1]:
        snap_rows = history[d].get("rows") or []
        detail: Dict[str, Any] = {"date": d, "to": latest_day, "horizons": {}}
        n_pairs = 0
        for hk in _HORIZON_KEYS:
            buckets: Dict[str, List[float]] = {g: [] for g in _GRADES}
            for r in snap_rows:
                cur = latest_rows.get(r.get("key"))
                if not cur:
                    continue
                p0, p1 = _num(r.get("price")), _num(cur.get("price"))
                if not p0 or not p1 or p0 <= 0:
                    continue
                g = r.get(f"g_{hk}") or ""
                if g not in buckets:
                    continue
                buckets[g].append((p1 / p0 - 1.0) * 100.0)
                n_pairs += 1
            stats = []
            for g in _GRADES:
                xs = buckets[g]
                stats.append(
                    {
                        "grade": g,
                        "n": len(xs),
                        "avg_ret": round(sum(xs) / len(xs), 2) if xs else None,
                    }
                )
            a = next(s for s in stats if s["grade"] == "A")["avg_ret"]
            dd = next(s for s in stats if s["grade"] == "D")["avg_ret"]
            detail["horizons"][hk] = {
                "buckets": stats,
                "spread_ad": round(a - dd, 2) if (a is not None and dd is not None) else None,
            }
        detail["n_pairs"] = n_pairs
        reconcile.append(detail)
    out["reconcile"] = reconcile

    # 评分变迁：最新 vs 上一日
    if len(dates) >= 2:
        prev_rows = {r.get("key"): r for r in (history[dates[-2]].get("rows") or []) if r.get("key")}
        deltas = []
        for k, cur in latest_rows.items():
            pv = prev_rows.get(k)
            if not pv:
                continue
            d_overall = _num(cur.get("overall_score")) - _num(pv.get("overall_score")) if (_num(cur.get("overall_score")) is not None and _num(pv.get("overall_score")) is not None) else None
            d_short = _num(cur.get("h_short")) - _num(pv.get("h_short")) if (_num(cur.get("h_short")) is not None and _num(pv.get("h_short")) is not None) else None
            d_mid = _num(cur.get("h_mid")) - _num(pv.get("h_mid")) if (_num(cur.get("h_mid")) is not None and _num(pv.get("h_mid")) is not None) else None
            d_long = _num(cur.get("h_long")) - _num(pv.get("h_long")) if (_num(cur.get("h_long")) is not None and _num(pv.get("h_long")) is not None) else None
            deltas.append(
                {
                    "key": k,
                    "name": cur.get("name"),
                    "symbol": cur.get("symbol"),
                    "market": cur.get("market"),
                    "price": cur.get("price"),
                    "h_short": cur.get("h_short"),
                    "h_mid": cur.get("h_mid"),
                    "h_long": cur.get("h_long"),
                    "g_short": cur.get("g_short"),
                    "g_mid": cur.get("g_mid"),
                    "g_long": cur.get("g_long"),
                    "d_overall": round(d_overall, 1) if d_overall is not None else None,
                    "d_short": round(d_short, 1) if d_short is not None else None,
                    "d_mid": round(d_mid, 1) if d_mid is not None else None,
                    "d_long": round(d_long, 1) if d_long is not None else None,
                    "report_href": cur.get("report_href") or "",
                }
            )
        out["movers"] = {
            "date": dates[-1],
            "prev": dates[-2],
            "deltas": deltas,
            "up": sorted([x for x in deltas if x["d_short"] is not None], key=lambda x: x["d_short"], reverse=True)[:10],
            "down": sorted([x for x in deltas if x["d_short"] is not None], key=lambda x: x["d_short"])[:10],
        }
    return out