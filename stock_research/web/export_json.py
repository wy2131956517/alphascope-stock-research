"""把门户数据导出为 Nuxt / 静态站消费的 JSON 契约。

说明：本模块只是「应用服务层」的静态适配器，数据计算与 schema 校验统一在
`stock_research.services` + `stock_research.schemas` 中完成，与 `/api/v1/*`
动态接口同源，避免两套口径。

用法：
    python -m stock_research.web.export_json horizons
    python -m stock_research.web.export_json all
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

SCHEMA_VERSION = 1
ROOT = Path(__file__).resolve().parents[2]


def _write_json(path: Path, payload: Any, pretty: bool = False) -> None:
    from ..utils.fs import atomic_write_json

    atomic_write_json(path, payload, indent=2 if pretty else None)


def _mirror_to_frontend(rel_path: str) -> None:
    """开发期：同步一份到 frontend/public，供 Nuxt SSG/开发服务器读取。"""
    src = ROOT / "docs" / rel_path
    dst = ROOT / "frontend" / "public" / rel_path
    if src.exists() and (ROOT / "frontend").exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)


def _build_repo(docs_dir: Optional[Path]) -> "PortalRepository":
    from ..repositories.portal import PortalRepository

    return PortalRepository(docs_dir=Path(docs_dir)) if docs_dir else PortalRepository()


def build_horizons_payload(docs_dir: Optional[Path] = None) -> Dict[str, Any]:
    """经应用服务构建并校验后的三视角 payload（dict）。"""
    from ..services.horizons import HorizonsService

    payload = HorizonsService(_build_repo(docs_dir)).get_payload(force=True)
    return payload.model_dump(mode="json")


def export_horizons(docs_dir: Optional[Path] = None) -> Path:
    docs_dir = Path(docs_dir) if docs_dir else ROOT / "docs"
    payload = build_horizons_payload(docs_dir)
    out = docs_dir / "data" / "horizons.json"
    _write_json(out, payload)
    _mirror_to_frontend("data/horizons.json")
    return out


def build_quant_center_payload(docs_dir: Optional[Path] = None) -> Dict[str, Any]:
    """经应用服务构建并校验后的量化中心 payload（dict）。"""
    from ..services.quant_center import QuantCenterService

    payload = QuantCenterService(_build_repo(docs_dir)).get_payload(force=True)
    return payload.model_dump(mode="json", by_alias=True)


def export_quant_center(docs_dir: Optional[Path] = None) -> Path:
    docs_dir = Path(docs_dir) if docs_dir else ROOT / "docs"
    payload = build_quant_center_payload(docs_dir)
    out = docs_dir / "data" / "quant-center.json"
    _write_json(out, payload)
    _mirror_to_frontend("data/quant-center.json")
    return out


def build_paper_trading_payload(docs_dir: Optional[Path] = None) -> Dict[str, Any]:
    """经应用服务构建并校验后的纸面交易 payload（dict）。"""
    from ..services.paper import PaperTradingService

    payload = PaperTradingService(_build_repo(docs_dir)).get_payload(force=True)
    return payload.model_dump(mode="json", by_alias=True)


def export_paper_trading(docs_dir: Optional[Path] = None) -> Path:
    docs_dir = Path(docs_dir) if docs_dir else ROOT / "docs"
    payload = build_paper_trading_payload(docs_dir)
    out = docs_dir / "data" / "paper-trading.json"
    _write_json(out, payload)
    _mirror_to_frontend("data/paper-trading.json")
    return out


def build_overview_payload(docs_dir: Optional[Path] = None) -> Dict[str, Any]:
    """经应用服务构建并校验后的门户概览 payload（dict），与 /api/v1/overview 同源。"""
    from ..services.portal import PortalService

    payload = PortalService(_build_repo(docs_dir)).get_overview()
    return payload.model_dump(mode="json")


def export_overview(docs_dir: Optional[Path] = None) -> Path:
    docs_dir = Path(docs_dir) if docs_dir else ROOT / "docs"
    payload = build_overview_payload(docs_dir)
    out = docs_dir / "data" / "overview.json"
    _write_json(out, payload)
    _mirror_to_frontend("data/overview.json")
    return out


def _export_service_payload(
    service_cls_name: str,
    module: str,
    json_name: str,
    docs_dir: Optional[Path] = None,
    by_alias: bool = True,
) -> Dict[str, Any]:
    """通用：经指定应用服务构建并校验后的 payload（dict）。"""
    import importlib

    mod = importlib.import_module(f"..services.{module}", __package__)
    service_cls = getattr(mod, service_cls_name)
    payload = service_cls(_build_repo(docs_dir)).get_payload(force=True)
    return payload.model_dump(mode="json", by_alias=by_alias)


def build_screener_payload(docs_dir: Optional[Path] = None) -> Dict[str, Any]:
    """条件选股筛选器 payload（dict），与 /api/v1/screener 同源（完整字段契约）。"""
    return _export_service_payload("ScreenerService", "screener", "screener", docs_dir)


# 静态门户页面实际消费的字段（完整 110 字段仍由 /api/v1/screener 提供）。
# 原静态导出 2.7MB：其中三个 h_* 嵌套块占了绝大部分体积，页面实际只用到 score/grade。
_SCREENER_STATIC_FIELDS = (
    "symbol",
    "name",
    "market",
    "industry",
    "sector_name",
    "price",
    "change_pct",
    "overall_score",
    "rating",
    "trend_status",
    "tech_signal",
    "action_label",
    "risk_level",
    "pe_ttm",
    "pb",
    "dividend_yield_pct",
    "roe_pct",
    "report_href",
    "lhb_times_15d",
    "lhb_net_buy_yi",
)
_HORIZON_STATIC_FIELDS = ("score", "grade")


def _slim_screener_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    """把选股静态 JSON 投影为页面所需字段，避免 2.7MB 大包拖慢首屏与筛选交互。"""
    out: Dict[str, Any] = dict(payload)
    slim_rows: List[Dict[str, Any]] = []
    for row in payload.get("stocks") or []:
        if not isinstance(row, dict):
            continue
        item: Dict[str, Any] = {}
        for key in _SCREENER_STATIC_FIELDS:
            val = row.get(key)
            if val is not None:
                item[key] = val
        for hkey in ("h_short", "h_mid", "h_long"):
            block = row.get(hkey)
            if isinstance(block, dict):
                compact = {k: block[k] for k in _HORIZON_STATIC_FIELDS if block.get(k) is not None}
                item[hkey] = compact or None
            else:
                item[hkey] = None
        slim_rows.append(item)
    out["stocks"] = slim_rows
    out["total"] = len(slim_rows)
    return out


def export_screener(docs_dir: Optional[Path] = None) -> Path:
    docs_dir = Path(docs_dir) if docs_dir else ROOT / "docs"
    payload = _slim_screener_payload(build_screener_payload(docs_dir))
    out = docs_dir / "data" / "screener.json"
    _write_json(out, payload)
    _mirror_to_frontend("data/screener.json")
    return out


def build_capital_payload(docs_dir: Optional[Path] = None) -> Dict[str, Any]:
    """资金计划 payload（dict），与 /api/v1/capital 同源。"""
    return _export_service_payload("CapitalService", "capital", "capital", docs_dir)


def export_capital(docs_dir: Optional[Path] = None) -> Path:
    docs_dir = Path(docs_dir) if docs_dir else ROOT / "docs"
    payload = build_capital_payload(docs_dir)
    out = docs_dir / "data" / "capital.json"
    _write_json(out, payload)
    _mirror_to_frontend("data/capital.json")
    return out


def build_validation_payload(docs_dir: Optional[Path] = None) -> Dict[str, Any]:
    """历史验证门户 payload（dict），与 /api/v1/validation 同源。"""
    return _export_service_payload("ValidationService", "validation", "validation", docs_dir)


def export_validation(docs_dir: Optional[Path] = None) -> Path:
    docs_dir = Path(docs_dir) if docs_dir else ROOT / "docs"
    payload = build_validation_payload(docs_dir)
    out = docs_dir / "data" / "validation.json"
    _write_json(out, payload)
    _mirror_to_frontend("data/validation.json")
    return out


def build_strategies_payload(docs_dir: Optional[Path] = None) -> Dict[str, Any]:
    """策略榜单 payload（dict），与 /api/v1/strategies 同源。"""
    return _export_service_payload("StrategiesService", "strategies", "strategies", docs_dir)


def export_strategies(docs_dir: Optional[Path] = None) -> Path:
    docs_dir = Path(docs_dir) if docs_dir else ROOT / "docs"
    payload = build_strategies_payload(docs_dir)
    out = docs_dir / "data" / "strategies.json"
    _write_json(out, payload)
    _mirror_to_frontend("data/strategies.json")
    return out


def build_ai_plan_payload(docs_dir: Optional[Path] = None) -> Dict[str, Any]:
    """AI 建仓测算 payload（dict），与 /api/v1/ai-plan 同源（真实调用 build_plan_universe，首次约 30s）。"""
    return _export_service_payload("AiPlanService", "ai_plan", "ai-plan", docs_dir)


# 静态门户 AI 建仓页实际消费的字段（完整 37 字段仍由 /api/v1/ai_plan 提供）。
# 原静态导出 719KB：每行 hist（约 412 字节）等长历史序列在列表页完全未用。
_AIPLAN_STATIC_FIELDS = (
    "s",
    "n",
    "industry",
    "sector",
    "rating",
    "price",
    "chg",
    "dy",
    "pe",
    "pb",
    "score",
    "zl",
    "zh",
    "stop",
    "target",
    "div5_ok",
)


def _slim_ai_plan_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    """把 AI 建仓静态 JSON 投影为页面所需字段，避免 719KB JSON 阻塞首屏。"""
    out: Dict[str, Any] = dict(payload)
    block = payload.get("ai_plan") if isinstance(payload.get("ai_plan"), dict) else {}
    slim_plans: List[Dict[str, Any]] = []
    for row in block.get("plans") or []:
        if not isinstance(row, dict):
            continue
        item: Dict[str, Any] = {}
        for key in _AIPLAN_STATIC_FIELDS:
            val = row.get(key)
            if val is not None:
                item[key] = val
        stats = row.get("stats")
        if isinstance(stats, dict) and stats.get("cagr5") is not None:
            item["stats"] = {"cagr5": stats.get("cagr5")}
        slim_plans.append(item)
    new_block = dict(block)
    new_block["plans"] = slim_plans
    out["ai_plan"] = new_block
    return out


def _ai_plan_count(payload: Dict[str, Any]) -> int:
    block = payload.get("ai_plan")
    if not isinstance(block, dict):
        return 0
    plans = block.get("plans")
    return len(plans) if isinstance(plans, list) else 0


def export_ai_plan(docs_dir: Optional[Path] = None) -> Path:
    docs_dir = Path(docs_dir) if docs_dir else ROOT / "docs"
    out = docs_dir / "data" / "ai-plan.json"
    payload = _slim_ai_plan_payload(build_ai_plan_payload(docs_dir))
    new_count = _ai_plan_count(payload)

    # GitHub Actions 不提交本机 reports/ 研报原文，CI 全量导出可能得到 0 个方案。
    # 此时保留仓库中最后一份有效静态数据，避免自动任务把线上页面清空。
    if new_count == 0 and out.exists():
        try:
            old_payload = json.loads(out.read_text(encoding="utf-8"))
            old_count = _ai_plan_count(old_payload)
        except Exception:
            old_count = 0
        if old_count > 0:
            print(f"[ai-plan] 新导出方案为 0，保留已有 {old_count} 个方案：{out}")
            _mirror_to_frontend("data/ai-plan.json")
            return out

    _write_json(out, payload)
    _mirror_to_frontend("data/ai-plan.json")
    return out


def build_report_index_payload(docs_dir: Optional[Path] = None) -> Dict[str, Any]:
    """研报库索引 payload（dict），与 /api/v1/reports（别名 /api/v1/report-index）同源。"""
    return _export_service_payload("ReportIndexService", "reports", "report-index", docs_dir)


def export_report_index(docs_dir: Optional[Path] = None) -> Path:
    docs_dir = Path(docs_dir) if docs_dir else ROOT / "docs"
    payload = build_report_index_payload(docs_dir)
    out = docs_dir / "data" / "report-index.json"
    _write_json(out, payload)
    _mirror_to_frontend("data/report-index.json")
    return out


def export_portfolio_lab(docs_dir: Optional[Path] = None) -> Path:
    """组合约束回测：元数据 + 预设结果 + 按股票 gzip 历史分片。

    本地行情库 `backtest/market_store/bars.parquet` 不入库；CI 上若缺失则保留已提交的
    docs/data 导出文件，避免把线上可用数据清空。
    """
    from ..strategies.portfolio_lab import write_portfolio_lab_export

    docs_dir = Path(docs_dir) if docs_dir else ROOT / "docs"
    repo_root = docs_dir.parent if docs_dir.name == "docs" else ROOT
    out = write_portfolio_lab_export(repo_root)
    history_dir = docs_dir / "data" / "portfolio-lab-history"
    frontend_data = ROOT / "frontend" / "public" / "data"
    if docs_dir == ROOT / "docs" and (ROOT / "frontend").exists():
        if out.exists():
            dst = frontend_data / "portfolio-lab.json"
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(out, dst)
        if history_dir.exists():
            dst_dir = frontend_data / "portfolio-lab-history"
            if dst_dir.exists():
                shutil.rmtree(dst_dir, ignore_errors=True)
            shutil.copytree(history_dir, dst_dir)
    return out


def export_evolution(docs_dir: Optional[Path] = None) -> Path:
    """进化复盘与经验卡报告（含 CI 空值保护）。"""
    from .export_tools import export_evolution as _export_evolution

    return _export_evolution(docs_dir)


def export_buy_now(docs_dir: Optional[Path] = None) -> Path:
    """今日精选立即买（Buy-Now Action Radar）决策报告。"""
    from .export_tools import export_buy_now as _export_buy_now

    return _export_buy_now(docs_dir)


_EXPORTERS: Dict[str, Callable[[Optional[Path]], Path]] = {
    "horizons": export_horizons,
    "quant-center": export_quant_center,
    "paper-trading": export_paper_trading,
    "overview": export_overview,
    "screener": export_screener,
    "capital": export_capital,
    "validation": export_validation,
    "strategies": export_strategies,
    "ai-plan": export_ai_plan,
    "report-index": export_report_index,
    "portfolio-lab": export_portfolio_lab,
    "evolution": export_evolution,
    "buy-now": export_buy_now,
}


def export_all(docs_dir: Optional[Path] = None) -> List[Path]:
    return [fn(docs_dir) for fn in _EXPORTERS.values()]


def main(argv: Optional[List[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    targets = args or ["all"]
    outs: List[Path] = []
    for name in targets:
        if name == "all":
            outs.extend(export_all())
        elif name in _EXPORTERS:
            outs.append(_EXPORTERS[name]())
        else:
            print(f"未知导出目标：{name}（可选：all, {', '.join(_EXPORTERS)}）")
            return 2
    for p in outs:
        print(f"已导出 JSON：{p} ({p.stat().st_size / 1024:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())