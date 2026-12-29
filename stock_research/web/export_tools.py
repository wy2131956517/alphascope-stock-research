"""旧工具页迁移后的静态 JSON 导出器。

新门户把原先的独立工具页（建仓做T、单股策略回测、龙虎榜、估值地图、历史复盘、
因子有效性、组合风险、板块、盘中模拟、同花顺、公司资料）统一到 Nuxt 路由，
本模块负责把这些页面的数据投影为轻量 JSON 写入 ``docs/data/`` 并镜像到
``frontend/public/data/``。

用法：
    python -m stock_research.web.export_tools all
    python -m stock_research.web.export_tools stock-calc stock-opt lhb
"""

from __future__ import annotations

import json
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
CN_TZ = ZoneInfo("Asia/Shanghai")


def _write(path: Path, payload: Any) -> None:
    from ..utils.fs import atomic_write_json

    atomic_write_json(path, payload, indent=None)


def _write_and_mirror(docs_dir: Path, name: str, payload: Any) -> Path:
    out = docs_dir / "data" / f"{name}.json"
    _write(out, payload)
    fe = ROOT / "frontend" / "public" / "data" / f"{name}.json"
    if (ROOT / "frontend").exists():
        fe.parent.mkdir(parents=True, exist_ok=True)
        fe.write_bytes(out.read_bytes())
    return out


def write_tool_json(docs_dir: Path, name: str, payload: Any, mirror: bool = True) -> Path:
    """供 site_builder / 刷新脚本写入最终工具 JSON（默认同时镜像到前端 public/data）。"""
    out = Path(docs_dir) / "data" / f"{name}.json"
    _write(out, payload)
    if mirror and (ROOT / "frontend").exists():
        fe = ROOT / "frontend" / "public" / "data" / f"{name}.json"
        fe.parent.mkdir(parents=True, exist_ok=True)
        fe.write_bytes(out.read_bytes())
    return out


def _mirror_rel(rel_path: str, src: Path) -> None:
    if not (ROOT / "frontend").exists() or not src.exists():
        return
    dst = ROOT / "frontend" / "public" / "data" / rel_path
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def _write_shard_dir(
    docs_dir: Path,
    dir_name: str,
    shards: List[Any],
    keep: int,
    mirror: bool = True,
) -> None:
    """写分片到 docs/data/<dir_name>/shard_XXX.json，并清理多余旧分片。"""
    base = Path(docs_dir) / "data" / dir_name
    base.mkdir(parents=True, exist_ok=True)
    for i, rows in enumerate(shards):
        _write(base / f"shard_{i:03d}.json", rows)
        if mirror:
            _mirror_rel(f"{dir_name}/shard_{i:03d}.json", base / f"shard_{i:03d}.json")
    for old in base.glob("shard_*.json"):
        try:
            idx = int(old.stem.split("_")[1])
        except Exception:
            continue
        if idx >= keep:
            try:
                old.unlink()
            except Exception:
                pass
            if mirror:
                fe = ROOT / "frontend" / "public" / "data" / dir_name / old.name
                if fe.exists():
                    try:
                        fe.unlink()
                    except Exception:
                        pass


def _now_text(payload: Dict[str, Any]) -> str:
    return str(payload.get("generated_at") or datetime.now(CN_TZ).strftime("%Y-%m-%d %H:%M:%S"))


# 列表页首屏只加载索引（搜索、筛选、排序、分页所需字段），
# 单只股票的完整计算明细放进按 64 条一组的分片，点选时再取，降低首屏 JSON 体积。
STOCK_CALC_DETAIL_SHARD_SIZE = 64
_STOCK_CALC_INDEX_KEYS = (
    "symbol", "name", "market", "currency", "lot_size", "lot_unit", "fx_to_cny",
    "price_nd", "cost_rate", "sector_name", "report_href", "rating", "overall_score",
    "price", "change_pct", "pe_ttm", "pb", "dividend_yield_pct", "trend_status",
    "zone_low", "zone_high", "stop_loss", "stop_loss_pct", "target_price",
    "target_upside_pct", "ma20", "ma60", "atr14", "atr_pct", "regime",
)


def split_stock_calc(payload: Dict[str, Any], shard_size: int = STOCK_CALC_DETAIL_SHARD_SIZE) -> Tuple[Dict[str, Any], List[List[Dict[str, Any]]]]:
    plans = [p for p in (payload.get("plans") or []) if isinstance(p, dict)]
    index_plans: List[Dict[str, Any]] = []
    shards: List[List[Dict[str, Any]]] = []
    for i, p in enumerate(plans):
        shard = i // shard_size
        idx: Dict[str, Any] = {k: p.get(k) for k in _STOCK_CALC_INDEX_KEYS if p.get(k) is not None}
        idx["symbol"] = p.get("symbol")
        idx["name"] = p.get("name")
        idx["shard"] = shard
        index_plans.append(idx)
        if i % shard_size == 0:
            shards.append([])
        shards[-1].append(p)
    index = {
        k: v for k, v in payload.items() if k != "plans"
    }
    index.update(
        {
            "generated_at": _now_text(payload),
            "count": len(plans),
            "detail_shard_size": shard_size,
            "detail_shard_count": len(shards),
            "plans": index_plans,
        }
    )
    return index, shards


def write_stock_calc_payload(docs_dir: Path, payload: Dict[str, Any], mirror: bool = True) -> Path:
    index, shards = split_stock_calc(payload)
    _write_shard_dir(Path(docs_dir), "stock-calc-details", shards, len(shards), mirror=mirror)
    out = Path(docs_dir) / "data" / "stock-calc.json"
    _write(out, index)
    if mirror and (ROOT / "frontend").exists():
        fe = ROOT / "frontend" / "public" / "data" / "stock-calc.json"
        fe.parent.mkdir(parents=True, exist_ok=True)
        fe.write_bytes(out.read_bytes())
    return out

STOCK_OPT_DETAIL_SHARD_SIZE = 64
_STOCK_OPT_INDEX_KEYS = (
    "symbol", "name", "sector_name", "report_href", "rating",
    "overall_score", "latest_price", "latest_date",
)


def split_stock_opt(payload: Dict[str, Any], shard_size: int = STOCK_OPT_DETAIL_SHARD_SIZE) -> Tuple[Dict[str, Any], List[List[Dict[str, Any]]]]:
    items = [it for it in (payload.get("items") or []) if isinstance(it, dict)]
    index_items: List[Dict[str, Any]] = []
    shards: List[List[Dict[str, Any]]] = []
    for i, it in enumerate(items):
        shard = i // shard_size
        trust = it.get("trust") or {}
        best = it.get("best") or {}
        best_oos = best.get("oos") or {}
        best_cur = best.get("current") or {}
        bh_oos = (it.get("buy_hold") or {}).get("oos") or {}
        idx: Dict[str, Any] = {k: it.get(k) for k in _STOCK_OPT_INDEX_KEYS if it.get(k) is not None}
        idx.update(
            {
                "symbol": it.get("symbol"),
                "name": it.get("name"),
                "trust": {
                    k: trust.get(k)
                    for k in ("tier", "label")
                    if trust.get(k) is not None
                },
                "best": {
                    "label": best.get("label") or best.get("name"),
                    "oos": {
                        k: best_oos.get(k)
                        for k in ("ann_pct", "max_drawdown_pct")
                        if best_oos.get(k) is not None
                    },
                    "current": {
                        k: best_cur.get(k)
                        for k in ("action", "position_weight_pct")
                        if best_cur.get(k) is not None
                    },
                },
                "buy_hold": {"oos": {"ann_pct": bh_oos.get("ann_pct")}},
                "shard": shard,
            }
        )
        index_items.append(idx)
        if i % shard_size == 0:
            shards.append([])
        shards[-1].append(it)
    index = {k: v for k, v in payload.items() if k != "items"}
    index.update(
        {
            "generated_at": _now_text(payload),
            "count": len(items),
            "detail_shard_size": shard_size,
            "detail_shard_count": len(shards),
            "items": index_items,
        }
    )
    return index, shards


def write_stock_opt_payload(docs_dir: Path, payload: Dict[str, Any], mirror: bool = True) -> Path:
    index, shards = split_stock_opt(payload)
    _write_shard_dir(Path(docs_dir), "stock-opt-details", shards, len(shards), mirror=mirror)
    out = Path(docs_dir) / "data" / "stock-opt.json"
    _write(out, index)
    if mirror and (ROOT / "frontend").exists():
        fe = ROOT / "frontend" / "public" / "data" / "stock-opt.json"
        fe.parent.mkdir(parents=True, exist_ok=True)
        fe.write_bytes(out.read_bytes())
    return out




# ---------------------------------------------------------------------------
# 1. 建仓做T
# ---------------------------------------------------------------------------

def slim_stock_calc(sc: Dict[str, Any]) -> Dict[str, Any]:
    fields = (
        "symbol", "name", "market", "currency", "lot_size", "lot_unit", "fx_to_cny",
        "price_nd", "cost_rate", "sector_name", "report_href", "rating", "overall_score",
        "price", "change_pct", "pe_ttm", "pb", "dividend_yield_pct", "trend_status",
        "zone_low", "zone_high", "stop_loss", "stop_loss_pct", "target_price",
        "target_upside_pct", "ma20", "ma60", "atr14", "atr_pct",
        "batches", "t", "regime", "exit_plan",
    )
    batch_fields = ("name", "weight_pct", "price", "lots", "distance_pct", "skipped")
    plans: List[Dict[str, Any]] = []
    for p in sc.get("plans") or []:
        item: Dict[str, Any] = {k: p.get(k) for k in fields if p.get(k) is not None}
        item["symbol"] = p.get("symbol")
        item["name"] = p.get("name")
        item["batches"] = [
            {k: b.get(k) for k in batch_fields if b.get(k) is not None}
            for b in (p.get("batches") or [])
            if isinstance(b, dict)
        ]
        plans.append(item)
    return {
        "assumptions": {
            "total_capital": 30000000,
            "max_weight_pct": sc.get("max_weight_pct", 20.0),
            "target_annual_pct": sc.get("target_annual_pct", 10.0),
            "t_atr_k": sc.get("t_atr_k", 0.4),
            "t_position_frac": 0.1,
            "cost_rate": sc.get("cost_rate", 0.0014),
            "cash_yield_pct": sc.get("cash_yield_pct", 1.5),
            "fx_to_cny": sc.get("fx_to_cny") or {"CNY": 1.0, "HKD": 0.8562, "USD": 6.7105},
        },
        "count": len(plans),
        "plans": plans,
    }


def export_stock_calc(docs_dir: Optional[Path] = None) -> Path:
    docs_dir = Path(docs_dir or ROOT / "docs")
    # 数据只从 manifest 与计算模块构建，不再读取旧 HTML
    manifest = json.loads((docs_dir / "manifest.json").read_text(encoding="utf-8"))
    from ..strategies.capital_plan import build_all_stock_plans
    from ..reporting.stock_calc_site import _payload

    reports_dir = ROOT / "reports" if (ROOT / "reports").exists() else docs_dir / "reports"
    report = build_all_stock_plans(manifest.get("stocks") or [], reports_dir, ROOT)
    return write_stock_calc_payload(docs_dir, slim_stock_calc(_payload(report)))


# ---------------------------------------------------------------------------
# 2. 单股策略回测
# ---------------------------------------------------------------------------

def _slim_oos(oos: Dict[str, Any], keys: tuple) -> Dict[str, Any]:
    return {k: oos.get(k) for k in keys if oos.get(k) is not None}


def slim_stock_opt(so: Dict[str, Any]) -> Dict[str, Any]:
    oos_keys = (
        "total_return_pct", "ann_pct", "max_drawdown_pct", "calmar", "sharpe",
        "trades", "roundtrips", "win_rate_pct", "exposure_pct",
    )

    def _strategy(st: Optional[Dict[str, Any]], compact: bool = False) -> Optional[Dict[str, Any]]:
        if not isinstance(st, dict):
            return st
        cur = st.get("current") or {}
        if compact:
            return {
                "name": st.get("name") or "",
                "label": st.get("label") or st.get("name") or "",
                "oos": _slim_oos(st.get("oos") or {}, ("ann_pct", "total_return_pct", "max_drawdown_pct")),
                "current": {
                    k: cur.get(k)
                    for k in ("action", "position_weight_pct")
                    if cur.get(k) is not None
                },
            }
        return {
            "name": st.get("name") or st.get("label") or "",
            "label": st.get("label") or st.get("name") or "",
            "oos": _slim_oos(st.get("oos") or {}, oos_keys),
            "score": st.get("score"),
            "current": {
                k: cur.get(k)
                for k in ("action", "position_weight_pct", "text", "trigger_price", "stop_price", "next_target_pct")
                if cur.get(k) is not None
            },
        }

    items: List[Dict[str, Any]] = []
    for it in so.get("items") or []:
        if not isinstance(it, dict):
            continue
        data = it.get("data") or {}
        trust = it.get("trust") or {}
        verdict = it.get("verdict") or {}
        items.append(
            {
                "symbol": it.get("symbol"),
                "name": it.get("name"),
                "sector_name": it.get("sector_name"),
                "report_href": it.get("report_href"),
                "rating": it.get("rating"),
                "overall_score": it.get("overall_score"),
                "latest_price": it.get("latest_price"),
                "latest_date": it.get("latest_date"),
                "data": {
                    k: data.get(k)
                    for k in ("n", "years", "start", "end", "avg_amount_60_yi", "st_days", "suspend_days", "folds", "oos_days")
                    if data.get(k) is not None
                },
                "trust": {
                    "tier": trust.get("tier"),
                    "label": trust.get("label"),
                    "reasons": trust.get("reasons") or [],
                },
                "verdict": {"level": verdict.get("level"), "text": verdict.get("text")},
                "best": _strategy(it.get("best"), compact=False),
                "best_return": _strategy(it.get("best_return"), compact=True),
                "buy_hold": _strategy(it.get("buy_hold"), compact=True),
            }
        )
    return {
        "summary": so.get("summary") or {},
        "assumptions": so.get("assumptions") or {},
        "strategy_meta": so.get("strategy_meta") or {},
        "aggregate": so.get("aggregate") or [],
        "skipped": so.get("skipped") or [],
        "count": len(items),
        "items": items,
    }


def export_stock_opt(docs_dir: Optional[Path] = None) -> Path:
    docs_dir = Path(docs_dir or ROOT / "docs")
    manifest = json.loads((docs_dir / "manifest.json").read_text(encoding="utf-8"))
    from ..strategies.per_stock_opt import optimize_all
    from ..reporting.stock_opt_site import _payload

    report = optimize_all(manifest.get("stocks") or [], ROOT, use_cache=True, jobs=1)
    return write_stock_opt_payload(docs_dir, slim_stock_opt(_payload(report)))


# ---------------------------------------------------------------------------
# 3. 估值地图
# ---------------------------------------------------------------------------

def build_valuation_payload(stocks: List[Dict[str, Any]], updated_at: str = "") -> Dict[str, Any]:
    from ..reporting.valuation_map_site import _compact_stock

    rows = [_compact_stock(s) for s in stocks]
    return {"updated_at": updated_at, "count": len(rows), "rows": rows}


def export_valuation_map(docs_dir: Optional[Path] = None) -> Path:
    docs_dir = Path(docs_dir or ROOT / "docs")
    manifest = json.loads((docs_dir / "manifest.json").read_text(encoding="utf-8"))
    return _write_and_mirror(
        docs_dir,
        "valuation-map",
        build_valuation_payload(manifest.get("stocks") or [], manifest.get("data_asof") or ""),
    )


# ---------------------------------------------------------------------------
# 4. 龙虎榜
# ---------------------------------------------------------------------------

def build_lhb_payload(snapshot: Dict[str, Any]) -> Dict[str, Any]:
    today = snapshot.get("today") or {}
    seat_rank = snapshot.get("seat_rank") or []
    return {
        "ok": bool(snapshot.get("ok", True)),
        "generated_at": snapshot.get("generated_at"),
        "latest_date": snapshot.get("latest_date"),
        "window": snapshot.get("window") or {},
        "summary": snapshot.get("summary") or {},
        "seat_summary": snapshot.get("seat_summary") or {},
        "elite_seats": snapshot.get("elite_seats") or [],
        "seat_rank": seat_rank[:40],
        "avoid_seats": snapshot.get("avoid_seats") or [],
        "today": today,
        "portfolio": snapshot.get("portfolio") or {},
        "comparisons": snapshot.get("comparisons") or [],
        "assumptions": snapshot.get("assumptions") or [],
        "data_sources": snapshot.get("data_sources") or {},
    }


def export_lhb(docs_dir: Optional[Path] = None) -> Path:
    docs_dir = Path(docs_dir or ROOT / "docs")
    snap_path = ROOT / "stock_research" / "data" / "lhb_snapshot.json"
    snapshot: Dict[str, Any] = {}
    if snap_path.exists():
        try:
            snapshot = json.loads(snap_path.read_text(encoding="utf-8"))
        except Exception:
            snapshot = {}
    return _write_and_mirror(docs_dir, "lhb", build_lhb_payload(snapshot))


# ---------------------------------------------------------------------------
# 5. 历史复盘
# ---------------------------------------------------------------------------

def build_history_payload(docs_dir: Path, updated_at: str = "") -> Dict[str, Any]:
    from ..history.store import build_history_summary, load_history

    hist_dir = docs_dir / "history"
    history = load_history(hist_dir)
    summary = build_history_summary(history)
    return {"updated_at": updated_at, "summary": summary}


def export_history(docs_dir: Optional[Path] = None) -> Path:
    docs_dir = Path(docs_dir or ROOT / "docs")
    manifest_path = docs_dir / "manifest.json"
    updated = ""
    if manifest_path.exists():
        try:
            updated = json.loads(manifest_path.read_text(encoding="utf-8")).get("generated_at") or ""
        except Exception:
            pass
    return _write_and_mirror(docs_dir, "history", build_history_payload(docs_dir, updated))


# ---------------------------------------------------------------------------
# 6. 组合风险 / 7. 因子优化
# ---------------------------------------------------------------------------

def build_portfolio_payload(report: Dict[str, Any], updated_at: str = "") -> Dict[str, Any]:
    return {"updated_at": updated_at, "report": report}


def export_portfolio(docs_dir: Optional[Path] = None) -> Path:
    docs_dir = Path(docs_dir or ROOT / "docs")
    manifest = json.loads((docs_dir / "manifest.json").read_text(encoding="utf-8"))
    from ..config import AppConfig
    from ..portfolio import build_portfolio

    cfg = AppConfig.load()
    href_map = {str(s.get("symbol")): s.get("report_href") or "" for s in manifest.get("stocks") or []}
    report = build_portfolio(cfg, market="A", href_map=href_map)
    return _write_and_mirror(
        docs_dir,
        "portfolio",
        build_portfolio_payload(report, manifest.get("data_asof") or manifest.get("generated_at") or ""),
    )


def build_optimizer_payload(report: Dict[str, Any], updated_at: str = "") -> Dict[str, Any]:
    return {"updated_at": updated_at, "report": report}


def export_optimizer(docs_dir: Optional[Path] = None) -> Path:
    docs_dir = Path(docs_dir or ROOT / "docs")
    manifest = json.loads((docs_dir / "manifest.json").read_text(encoding="utf-8"))
    from ..strategies.optimizer import build_optimizer_report

    reports_dir = ROOT / "reports" if (ROOT / "reports").exists() else docs_dir / "reports"
    report = build_optimizer_report(manifest.get("stocks") or [], reports_dir)
    return _write_and_mirror(
        docs_dir,
        "optimizer",
        build_optimizer_payload(report, manifest.get("data_asof") or manifest.get("generated_at") or ""),
    )


# ---------------------------------------------------------------------------
# 8. 板块
# ---------------------------------------------------------------------------

def build_sectors_payload(
    stocks: List[Dict[str, Any]], summary: List[Dict[str, Any]], updated_at: str = ""
) -> Dict[str, Any]:
    by_sector: Dict[str, List[Dict[str, Any]]] = {}
    stock_fields = (
        "symbol", "name", "market", "industry", "price", "change_pct", "overall_score",
        "rating", "pe_ttm", "dividend_yield_pct", "roe_pct", "upside_pct", "report_href",
    )
    for s in stocks:
        sid = str(s.get("sector_id") or "")
        if not sid:
            continue
        item = {k: s.get(k) for k in stock_fields if s.get(k) is not None}
        item["symbol"] = s.get("symbol")
        item["name"] = s.get("name")
        by_sector.setdefault(sid, []).append(item)
    for rows in by_sector.values():
        rows.sort(key=lambda r: (r.get("overall_score") is None, -(r.get("overall_score") or 0)))
    sectors: List[Dict[str, Any]] = []
    for row in summary:
        sid = row.get("id")
        meta = {k: row.get(k) for k in ("id", "name", "color", "count", "avg_score", "buy_cnt", "grade", "avg_pe", "avg_upside", "href") if row.get(k) is not None}
        meta["stocks"] = by_sector.get(str(sid), [])
        sectors.append(meta)
    return {"updated_at": updated_at, "count": len(sectors), "sectors": sectors}


def export_sectors(docs_dir: Optional[Path] = None) -> Path:
    docs_dir = Path(docs_dir or ROOT / "docs")
    manifest = json.loads((docs_dir / "manifest.json").read_text(encoding="utf-8"))
    from ..sectors.engine import summarize_sectors

    stocks = manifest.get("stocks") or []
    summary = summarize_sectors(stocks)
    return _write_and_mirror(
        docs_dir,
        "sectors",
        build_sectors_payload(stocks, summary, manifest.get("data_asof") or manifest.get("generated_at") or ""),
    )


# ---------------------------------------------------------------------------
# 9. 盘中模拟实盘
# ---------------------------------------------------------------------------

def build_realtime_payload(state: Dict[str, Any]) -> Dict[str, Any]:
    from ..reporting.realtime_paper_site import _aggregate_positions, _boot_payload

    aggregate = _aggregate_positions(state)
    boot = _boot_payload(state, aggregate)
    boot["_generated_at"] = state.get("updated_at") or ""
    return boot


def export_realtime(docs_dir: Optional[Path] = None) -> Path:
    docs_dir = Path(docs_dir or ROOT / "docs")
    state_path = ROOT / "stock_research" / "data" / "realtime_paper_state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    return _write_and_mirror(docs_dir, "realtime-paper", build_realtime_payload(state))


# ---------------------------------------------------------------------------
# 10. 同花顺数据
# ---------------------------------------------------------------------------

def build_ths_payload(snapshot: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "updated_at": snapshot.get("updated_at") or snapshot.get("generated_at") or "",
        "source": snapshot.get("source") or "",
        "source_note": snapshot.get("source_note") or "",
        "stocks": snapshot.get("stocks") or [],
        "reports": snapshot.get("reports") or [],
        "news": snapshot.get("news") or [],
        "wencai": snapshot.get("wencai") or [],
    }


def export_ths(docs_dir: Optional[Path] = None) -> Path:
    docs_dir = Path(docs_dir or ROOT / "docs")
    snap_path = ROOT / "stock_research" / "data" / "ths_free_snapshot.json"
    if snap_path.exists():
        snapshot = json.loads(snap_path.read_text(encoding="utf-8"))
        return _write_and_mirror(docs_dir, "ths-data", build_ths_payload(snapshot))
    return _write_and_mirror(docs_dir, "ths-data", build_ths_payload({}))


def export_evolution(docs_dir: Optional[Path] = None) -> Path:
    docs_dir = Path(docs_dir or ROOT / "docs")
    from ..strategies.evolution import build_evolution_report

    report = build_evolution_report(ROOT)
    return _write_and_mirror(docs_dir, "evolution", report)


def export_buy_now(docs_dir: Optional[Path] = None, *, refresh_quotes: bool = True) -> Path:
    docs_dir = Path(docs_dir or ROOT / "docs")
    from ..strategies.buy_now import build_buy_now_report

    report = build_buy_now_report(ROOT, docs_dir=docs_dir, refresh_quotes=refresh_quotes)
    return _write_and_mirror(docs_dir, "buy-now", report)


_EXPORTERS = {
    "stock-calc": export_stock_calc,
    "stock-opt": export_stock_opt,
    "valuation-map": export_valuation_map,
    "lhb": export_lhb,
    "history": export_history,
    "portfolio": export_portfolio,
    "optimizer": export_optimizer,
    "sectors": export_sectors,
    "realtime-paper": export_realtime,
    "ths-data": export_ths,
    "evolution": export_evolution,
    "buy-now": export_buy_now,
}


def export_all(docs_dir: Optional[Path] = None) -> List[Path]:
    return [fn(docs_dir) for fn in _EXPORTERS.values()]


def main(argv: Optional[List[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv) or ["all"]
    outs: List[Path] = []
    for name in args:
        if name == "all":
            outs.extend(export_all())
        elif name in _EXPORTERS:
            outs.append(_EXPORTERS[name]())
        else:
            print(f"未知导出目标：{name}（可选：all, {', '.join(_EXPORTERS)}）")
            return 2
    for p in outs:
        print(f"已导出工具 JSON：{p} ({p.stat().st_size / 1024:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())