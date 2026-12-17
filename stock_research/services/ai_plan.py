"""AI 建仓测算门户服务。

唯一数据源与旧站 ``ai_plan.html`` 一致：``build_plan_universe`` 汇总研报快照、长
历史日线与历史分红；可选的单股资金 / 做 T 计划（``build_all_stock_plans``）作为
可注入项，便于测试替换。

实测全量口径（2026-12-17 快照，644 只自选股）：
- 资金 / 做 T 计划 ``build_all_stock_plans`` 约 19.4 秒（≤30 秒），默认传入以与旧页
  完全一致；若该步抛错或被注入为 ``None``，则 ``long`` 回退 manifest 的 ``h_long``，
  ``t`` 块中做 T 统计（``tpm`` / ``amp120``）缺失、``cost_rate`` 取缺省值，其余
  字段口径不变。
- 测算包 ``build_plan_universe`` 约 15–19 秒；缓存口径与其它门户服务一致，按
  ``repo.version_key()``（manifest / 回测摘要 mtime）判断是否重算，``force=True``
  强制重建。
"""

from __future__ import annotations

import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from ..repositories.portal import PortalRepository
from ..schemas.ai_plan import AiPlanPayload

#: 可选资金 / 做 T 计划加载器：(stocks, reports_dir, root) -> build_all_stock_plans 结果
CalcReportLoader = Callable[[List[Dict[str, Any]], Path, Path], Dict[str, Any]]


class AiPlanService:
    def __init__(
        self,
        repository: Optional[PortalRepository] = None,
        root: Optional[Path] = None,
        reports_dir: Optional[Path] = None,
        calc_report_loader: Optional[CalcReportLoader] = None,
    ) -> None:
        self.repo = repository or PortalRepository()
        self.root = Path(root) if root is not None else self.repo.root_dir
        self.reports_dir = Path(reports_dir) if reports_dir is not None else self.root / "reports"
        self._calc_loader = calc_report_loader
        self._lock = threading.RLock()
        self._cache: Optional[Tuple[Tuple[float, float], AiPlanPayload]] = None

    def _load_calc_report(self, stocks: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """返回单股资金 / 做 T 计划；失败或未启用时返回 ``None``。"""
        if self._calc_loader is not None:
            return self._calc_loader(stocks, self.reports_dir, self.root)
        try:
            from ..strategies.capital_plan import build_all_stock_plans

            return build_all_stock_plans(stocks, self.reports_dir, self.root)
        except Exception:
            return None

    def _build(self) -> AiPlanPayload:
        from ..strategies.build_plan import build_plan_universe

        manifest = self.repo.get_manifest()
        stocks = self.repo.get_stocks()
        calc = self._load_calc_report(stocks)
        calc_report = calc if (isinstance(calc, dict) and calc.get("ok")) else None

        plan_payload = build_plan_universe(stocks, self.reports_dir, self.root, calc_report)
        meta: Dict[str, Any] = plan_payload.get("meta") or {}
        raw: Dict[str, Any] = {
            "generated_at": meta.get("updated_at") or datetime.now().strftime("%Y-%m-%d %H:%M"),
            "data_asof": manifest.get("data_asof"),
            "ai_plan": {
                "meta": meta,
                "plans": plan_payload.get("plans") or [],
            },
        }
        return AiPlanPayload.model_validate(raw)

    def get_payload(self, force: bool = False) -> AiPlanPayload:
        version = self.repo.version_key()
        with self._lock:
            if not force and self._cache is not None and self._cache[0] == version:
                return self._cache[1]
        payload = self._build()
        with self._lock:
            self._cache = (version, payload)
        return payload
