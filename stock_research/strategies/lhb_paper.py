"""龙虎榜精英席位信号导出（供量化模拟盘使用）。

信号定义与 lhb.html 的「主策略」一致：
- 精英席位：龙虎榜营业部战绩榜近一年「5日买入次数≥30、5日平均涨幅≥3%、1日买入次数≥30」；
- 某交易日收盘后，精英席位出现在当日活跃营业部「买入股票」名单中，即为 T 日收盘信号；
- 剔除 ST 股；T+1 开盘涨幅需在 [0, 5%) 区间且非涨停才可买入（由模拟盘执行层判断）；
- T+2 收盘卖出。

本模块把信号压缩成 JSON（不依赖大体积缓存），让模拟盘在 CI 中也能离线重放。
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

DEFAULT_ROOT = Path(__file__).resolve().parents[2]
SIGNALS_PATH = Path("stock_research") / "data" / "lhb_elite_signals.json"


def _atomic_write(path: Path, obj: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    txt = json.dumps(obj, ensure_ascii=False, indent=2)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(txt, encoding="utf-8")
    tmp.replace(path)


def _load_json(path: Path) -> Any:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def load_lhb_signals(root: Optional[Path] = None) -> Dict[str, Any]:
    root = Path(root) if root else DEFAULT_ROOT
    doc = _load_json(root / SIGNALS_PATH)
    if isinstance(doc, dict) and isinstance(doc.get("days"), dict):
        return doc
    return {"ok": False, "asof": "", "days": {}, "latest": [], "elite_seats": []}


def _signal_row(ev_row: Dict[str, Any], seats: List[str], net_yi: float) -> Dict[str, Any]:
    return {
        "code": str(ev_row.get("code") or "").zfill(6),
        "name": str(ev_row.get("name") or ""),
        "seats": seats[:4],
        "nseat": len(seats),
        "net_ratio": ev_row.get("net_ratio"),
        "pct_chg": ev_row.get("pct_chg"),
        "cat": ev_row.get("cat") or "",
        "is_st": bool(ev_row.get("is_st")),
        "net_amount_yi": round(net_yi, 2) if net_yi is not None else None,
    }


def merge_from_snapshot(root: Optional[Path] = None) -> bool:
    """若 lhb_snapshot.json 的最新日期比信号文件新，只增量合并当天信号。"""
    root = Path(root) if root else DEFAULT_ROOT
    snap = _load_json(root / "stock_research" / "data" / "lhb_snapshot.json") or {}
    latest = str(snap.get("latest_date") or "")[:10]
    today = snap.get("today") or {}
    if not latest or str(today.get("date") or "")[:10] != latest:
        return False
    doc = load_lhb_signals(root)
    days = dict(doc.get("days") or {})
    if latest in days and doc.get("asof", "") >= latest:
        return False
    rows: List[Dict[str, Any]] = []
    for item in today.get("elite_signals") or []:
        if item.get("is_st"):
            continue
        seats = []
        for s in item.get("seats") or []:
            nm = str(s.get("seat") or s.get("short") or "").strip()
            if nm and nm not in seats:
                seats.append(nm)
        rows.append(
            {
                "code": str(item.get("code") or "").zfill(6),
                "name": str(item.get("name") or ""),
                "seats": seats[:4],
                "nseat": len(seats) or 1,
                "net_ratio": item.get("net_ratio"),
                "pct_chg": item.get("chg"),
                "cat": item.get("cat") or "",
                "is_st": False,
                "net_amount_yi": item.get("net_amount_yi"),
            }
        )
    rows.sort(key=lambda x: (-int(x.get("nseat") or 0), -(x.get("net_ratio") or -999)))
    days[latest] = rows
    doc["days"] = days
    doc["asof"] = max(days.keys())
    doc["latest"] = days.get(doc["asof"]) or []
    doc["generated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    doc["ok"] = True
    _atomic_write(root / SIGNALS_PATH, doc)
    return True


def build_lhb_signals_from_cache(root: Optional[Path] = None, refresh: bool = True) -> Dict[str, Any]:
    """从本地龙虎榜缓存重建完整信号文件。首次或 refresh=True 会联网增量更新缓存。"""
    root = Path(root) if root else DEFAULT_ROOT
    from stock_research.strategies import lhb_follow as L

    detail, detail_meta = L.ensure_detail(root, refresh=refresh)
    yybph, _ = L.ensure_yybph(root, refresh=False)
    hy, hy_meta = L.ensure_hyyyb(root, refresh=refresh)
    ev = L._derive_events(detail)
    if ev.empty or hy.empty:
        raise RuntimeError("龙虎榜缓存为空，无法导出精英信号")
    seat_info = L.build_seat_tables(yybph)
    elite_set = set(seat_info.get("elite_seats") or [])
    ev_date = ev.copy()
    ev_date["date"] = ev_date["date"].astype(str).str[:10]
    name_map: Dict[tuple, Dict[str, Any]] = {}
    for r in ev_date.to_dict("records"):
        name_map[(str(r.get("date")), str(r.get("name")))] = r

    by_day: Dict[str, Dict[str, Dict[str, Any]]] = {}
    sub = hy[hy["seat"].isin(elite_set)].copy()
    for r in sub.to_dict("records"):
        d = str(r.get("date") or "")[:10]
        if not d:
            continue
        seat_short = str(r.get("seat_name") or r.get("seat") or "")
        for nm in str(r.get("stocks") or "").split():
            er = name_map.get((d, nm))
            if not er or bool(er.get("is_st")):
                continue
            code = str(er.get("code") or "").zfill(6)
            bucket = by_day.setdefault(d, {})
            item = bucket.setdefault(code, {"ev": er, "seats": [], "net_yi": 0.0})
            if seat_short and seat_short not in item["seats"]:
                item["seats"].append(seat_short)
            try:
                item["net_yi"] += float(r.get("net_amt") or 0.0) / 1e8
            except Exception:
                pass

    days: Dict[str, List[Dict[str, Any]]] = {}
    for d in sorted(by_day.keys()):
        rows = []
        for code, item in by_day[d].items():
            row = _signal_row(item["ev"], item["seats"], item["net_yi"])
            row["code"] = code
            rows.append(row)
        rows.sort(key=lambda x: (-int(x.get("nseat") or 0), -(x.get("net_ratio") or -999), x["code"]))
        days[d] = rows

    asof = max(days.keys()) if days else ""
    doc: Dict[str, Any] = {
        "ok": bool(days),
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "source": "东方财富龙虎榜 + 活跃营业部战绩榜（精英席位定义与 lhb.html 一致）",
        "caveat": "精英席位按近一年战绩筛选，历史上存在后视镜与幸存者偏差；仅作模拟与复盘。",
        "asof": asof,
        "elite_seats": sorted(elite_set),
        "latest": days.get(asof, []),
        "days": days,
        "meta": {
            "detail_latest": detail_meta.get("latest_date"),
            "hyyyb_latest": hy_meta.get("latest_date"),
            "signal_days": len(days),
            "signal_rows": sum(len(v) for v in days.values()),
        },
    }
    _atomic_write(root / SIGNALS_PATH, doc)
    return doc


def sync_lhb_signals(root: Optional[Path] = None, refresh_lhb: bool = False) -> Dict[str, Any]:
    """统一入口：优先重建/增量更新，否则合并快照；任何失败都退回已有信号文件。"""
    root = Path(root) if root else DEFAULT_ROOT
    if refresh_lhb:
        try:
            return build_lhb_signals_from_cache(root, refresh=True)
        except Exception:
            pass
    try:
        merge_from_snapshot(root)
    except Exception:
        pass
    return load_lhb_signals(root)