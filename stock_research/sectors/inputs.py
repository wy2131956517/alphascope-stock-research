"""板块研究的数据补位层：人工录入（Manual Inputs）与同业对比（Peer Compare）。

设计原则：
    1. 没有免费实时源的数据，不编数字，落到 manual_inputs.yaml，页面显示「待录入」+ 取数指引。
    2. 同业对比里「本系统能算的」自动取（市值/净利/PE/股息率），「需要外部口径的」必须人工录入并带
       as_of 与 source，两者在页面上严格分开，避免把人工值当成系统计算结果。
    3. 人工录入的数值可被 commodity_models.yaml 通过 driver: manual:<id> 引用，
       让缺公开行情的关键价格（如动力煤现货）也能驱动敏感性表。
    4. 部分条目已接公开源（manual_inputs.yaml 的 auto 字段），自动抓取成功后页面标「自动」，
       失败则回落「待录入」；人工录入的数字始终优先，不会被自动值覆盖。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml


def _sectors_dir(cfg: Any) -> Path:
    return Path(getattr(cfg, "root_dir", Path("."))) / "sectors"


def _load_yaml(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def load_manual_inputs(cfg: Any) -> Dict[str, Any]:
    """读取 sectors/manual_inputs.yaml。"""
    return _load_yaml(_sectors_dir(cfg) / "manual_inputs.yaml")


def manual_items(
    cfg: Any,
    sector_id: str,
    raw: Optional[Dict[str, Any]] = None,
    auto: Optional[Dict[str, Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """返回某板块的人工录入项（已标注是否已录入）。

    取值优先级：人工录入 > 自动抓取 > 待录入。
    人工录入代表使用者认可的口径，自动源只是兜底，绝不覆盖已录入的数字。
    """
    data = raw if raw is not None else load_manual_inputs(cfg)
    block = (data or {}).get(sector_id) or {}
    auto_map = auto or {}
    out: List[Dict[str, Any]] = []
    for item in block.get("items") or []:
        row = dict(item or {})
        value = row.get("value")
        has_value = False
        try:
            has_value = value is not None and str(value).strip() != ""
            if has_value:
                row["value_num"] = float(value)
        except (TypeError, ValueError):
            has_value = False
        row["from_manual"] = bool(has_value)

        auto_key = str(row.get("auto") or "").strip()
        auto_item = auto_map.get(auto_key) if auto_key else None
        if not has_value and auto_item and auto_item.get("value") is not None:
            row["value_num"] = float(auto_item["value"])
            has_value = True
            row["from_auto"] = True
            row["as_of"] = auto_item.get("as_of") or ""
            row["source"] = auto_item.get("source") or ""
            row["auto_label"] = auto_item.get("label") or ""
            row["unit"] = row.get("unit") or auto_item.get("unit") or ""

        row["has_value"] = bool(has_value)
        if has_value:
            row["display"] = f"{row['value_num']:g}"
        else:
            row["display"] = "待录入"
        out.append(row)
    return out


def manual_value(
    cfg: Any,
    sector_id: str,
    item_id: str,
    raw: Optional[Dict[str, Any]] = None,
    auto: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Optional[float]:
    """按 id 取指标值（人工优先、自动兜底）；都没有返回 None，不返回 0，避免被当成真实数值参与计算。"""
    for item in manual_items(cfg, sector_id, raw, auto):
        if str(item.get("id")) == str(item_id) and item.get("has_value"):
            return float(item["value_num"])
    return None


def missing_manual_count(items: List[Dict[str, Any]]) -> int:
    return sum(1 for it in items if not it.get("has_value"))


def load_auto_sources(cfg: Any) -> Dict[str, Dict[str, Any]]:
    """抓取可公开获取的指标（现货/宏观），失败返回空字典，不影响构建。"""
    try:
        from . import external_sources

        return external_sources.fetch_all(cfg)
    except Exception:
        return {}


def load_peer_compare(cfg: Any) -> Dict[str, Any]:
    """读取 sectors/peer_compare.yaml。"""
    return _load_yaml(_sectors_dir(cfg) / "peer_compare.yaml")


def build_peer_table(
    sector_id: str,
    block: Dict[str, Any],
    members: List[Dict[str, Any]],
    raw: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """拼装同业对比表：自动字段取自板块成分，行业专属字段取人工录入。"""
    if not block:
        return {}
    data = raw if raw is not None else {}
    by_symbol = {str(m.get("symbol") or ""): m for m in members or []}
    manual_all = (block.get("manual") or {})
    symbols = [str(s) for s in (block.get("symbols") or [])]
    rows: List[Dict[str, Any]] = []
    for sym in symbols:
        stk = by_symbol.get(sym)
        m = manual_all.get(sym) or {}
        metrics = []
        for mk in block.get("metrics") or []:
            key = str(mk.get("key") or "")
            val = m.get(key)
            try:
                num = float(val) if val not in (None, "") else None
            except (TypeError, ValueError):
                num = None
            metrics.append(
                {
                    "label": mk.get("label"),
                    "unit": mk.get("unit"),
                    "value": num,
                    "has_value": num is not None,
                    "as_of": m.get("as_of") or "",
                    "source": m.get("source") or "",
                    "source_hint": m.get("source_hint") or "",
                }
            )
        rows.append(
            {
                "symbol": sym,
                "name": (stk or {}).get("name") or m.get("name") or sym,
                "market": (stk or {}).get("market") or "",
                "in_pool": bool(stk),
                "market_cap_yi": (stk or {}).get("market_cap_yi"),
                "net_profit_yi": (stk or {}).get("net_profit_yi"),
                "pe_ttm": (stk or {}).get("pe_ttm"),
                "dividend_yield_pct": (stk or {}).get("dividend_yield_pct"),
                "href": (stk or {}).get("report_href") or "",
                "metrics": metrics,
            }
        )
    return {
        "title": block.get("title") or "同业对比",
        "note": block.get("note") or "",
        "metric_labels": block.get("metrics") or [],
        "rows": rows,
        "external": block.get("external") or [],
    }


def load_fundamentals(cfg: Any) -> Dict[str, Dict[str, Any]]:
    """从 reports/*.json 汇总毛利率与净利率，供敏感性模型标定成本。"""
    root = Path(getattr(cfg, "root_dir", Path(".")))
    reports_dir = root / "reports"
    out: Dict[str, Dict[str, Any]] = {}
    if not reports_dir.exists():
        return out
    for path in reports_dir.glob("*.json"):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        ticker = payload.get("ticker") or {}
        symbol = str(ticker.get("symbol") or "")
        fund = payload.get("fundamental") or {}
        if not symbol:
            continue
        out[symbol] = {
            "gross_margin_pct": fund.get("gross_margin_pct"),
            "net_margin_pct": fund.get("net_margin_pct"),
            "generated_at": payload.get("generated_at") or "",
        }
    return out