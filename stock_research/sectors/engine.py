"""板块聚合引擎：把个股报告按板块归并，叠加板块档案与驱动指标，产出板块快照。

只做聚合与展示口径，不回头修改个股评分，保证同一份报告在个股页与板块页数字一致。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .dossier import load_all_dossiers, collect_driver_symbols
from .indicators import fetch_driver_quotes, load_indicator_history, merge_drivers
from .taxonomy import OTHER_SECTOR_ID, all_sector_ids, sector_meta


def _safe_avg(values: List[Optional[float]]) -> Optional[float]:
    nums = [float(v) for v in values if isinstance(v, (int, float)) and v is not None]
    if not nums:
        return None
    return round(sum(nums) / len(nums), 2)


def _sector_grade(avg_score: float) -> Dict[str, str]:
    """板块整体强弱分层（纯阈值规则，便于复算与解释）。"""
    if avg_score >= 68:
        return {"label": "强势配置区", "tone": "strong"}
    if avg_score >= 58:
        return {"label": "中性偏强", "tone": "good"}
    if avg_score >= 48:
        return {"label": "分化观望", "tone": "neutral"}
    if avg_score >= 40:
        return {"label": "偏弱待验证", "tone": "weak"}
    return {"label": "弱势回避区", "tone": "bad"}


def _collect_events(members: List[Dict[str, Any]], limit: int = 8) -> List[Dict[str, str]]:
    """汇总板块内全部个股的事件预警（质押/解禁/减持/拥挤等），去重后按出现频次排序。"""
    counter: Dict[str, List[str]] = {}
    for stk in members:
        for alert in stk.get("event_alerts") or []:
            text = str(alert or "").strip()
            if not text:
                continue
            counter.setdefault(text, [])
            if stk.get("name") not in counter[text]:
                counter[text].append(str(stk.get("name") or ""))
    ranked = sorted(counter.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    return [{"alert": k, "stocks": v[:4], "count": len(v)} for k, v in ranked[:limit]]


def summarize_sectors(stocks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """轻量汇总（不联网）：供门户首页板块面板使用。"""
    buckets: Dict[str, List[Dict[str, Any]]] = {}
    for stk in stocks:
        buckets.setdefault(str(stk.get("sector_id") or OTHER_SECTOR_ID), []).append(stk)

    order = {sid: i for i, sid in enumerate(all_sector_ids())}
    out: List[Dict[str, Any]] = []
    for sid, members in buckets.items():
        meta = sector_meta(sid)
        members = sorted(members, key=lambda s: float(s.get("overall_score") or 0), reverse=True)
        avg_score = _safe_avg([m.get("overall_score") for m in members]) or 0.0
        out.append(
            {
                "id": sid,
                "name": meta["name"],
                "color": meta["color"],
                "count": len(members),
                "avg_score": avg_score,
                "avg_tech": _safe_avg([m.get("tech_score") for m in members]),
                "avg_pe": _safe_avg([m.get("pe_ttm") for m in members if (m.get("pe_ttm") or 0) > 0]),
                "avg_upside": _safe_avg([m.get("upside_pct") for m in members]),
                "buy_cnt": sum(1 for m in members if m.get("rating") in ("强烈推荐", "建议买入")),
                "watch_cnt": sum(1 for m in members if m.get("rating") == "逢低关注"),
                "hold_cnt": sum(1 for m in members if m.get("rating") == "中性观望"),
                "avoid_cnt": sum(1 for m in members if m.get("rating") in ("谨慎减持", "回避")),
                "grade": _sector_grade(avg_score),
                "top": members[:3],
                "members": members,
                "href": f"sectors/{sid}.html",
            }
        )
    out.sort(key=lambda s: (order.get(s["id"], 999), -s["avg_score"]))
    return out


def build_sector_snapshots(
    cfg: Any,
    stocks: List[Dict[str, Any]],
    with_drivers: bool = True,
    ttl: int = 300,
) -> List[Dict[str, Any]]:
    """构建完整板块快照：基础汇总 + 行业研究档案 + 驱动指标实时值。"""
    snapshots = summarize_sectors(stocks)
    dossiers = load_all_dossiers(cfg)

    quotes: Dict[str, Dict[str, Any]] = {}
    history: Dict[str, List[tuple]] = {}
    if with_drivers:
        symbols = collect_driver_symbols(dossiers)
        if symbols:
            quotes = fetch_driver_quotes(cfg, symbols, ttl=ttl)
            history = load_indicator_history(cfg)

    for snap in snapshots:
        dossier = dossiers.get(snap["id"], {}) or {}
        snap["dossier"] = dossier
        snap["tagline"] = dossier.get("tagline") or ""
        snap["dossier_ready"] = bool(dossier)
        snap["drivers"] = merge_drivers(dossier.get("drivers") or [], quotes, history)
        snap["playbook"] = dossier.get("playbook") or []
        snap["key_metrics"] = dossier.get("key_metrics") or []
        snap["risks"] = dossier.get("risks") or []
        snap["tracking"] = dossier.get("tracking") or []
        snap["valuation"] = dossier.get("valuation") or {}
        snap["news_watch"] = dossier.get("news_watch") or []
        snap["events"] = _collect_events(snap["members"])
        snap["avg_fund"] = _safe_avg([m.get("fund_score") for m in snap["members"]])
        snap["avg_val"] = _safe_avg([m.get("val_score") for m in snap["members"]])
        snap["avg_pb"] = _safe_avg([m.get("pb") for m in snap["members"] if (m.get("pb") or 0) > 0])
        snap["red_flag_cnt"] = sum(int(m.get("red_flags_cnt") or 0) for m in snap["members"])
        snap["cyclical_cnt"] = sum(1 for m in snap["members"] if m.get("cyclical_status"))
        snap["driver_symbols"] = [d.get("sina") for d in snap["drivers"] if d.get("sina")]
        snap["driver_ready"] = any(d.get("has_data") for d in snap["drivers"])

    return snapshots