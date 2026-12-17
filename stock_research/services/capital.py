"""资金计划服务：把 manifest 中的 capital_plan 组合方案汇总成契约。

该服务是 `/api/v1/capital` 动态接口与静态导出 JSON 的唯一数据源，
避免「页面一套算法、接口另一套算法」。
"""

from __future__ import annotations

import threading
from typing import Any, Dict, Optional, Tuple

from ..repositories.portal import PortalRepository
from ..schemas.capital import CapitalPlanPayload


class CapitalService:
    def __init__(self, repository: Optional[PortalRepository] = None) -> None:
        self.repo = repository or PortalRepository()
        self._lock = threading.RLock()
        self._cache: Optional[Tuple[Tuple[float, float], CapitalPlanPayload]] = None

    def _build(self) -> CapitalPlanPayload:
        manifest = self.repo.get_manifest()
        raw: Dict[str, Any] = {
            "generated_at": manifest.get("generated_at"),
            "data_asof": manifest.get("data_asof"),
            "capital_plan": manifest.get("capital_plan") or {},
        }
        return CapitalPlanPayload.model_validate(raw)

    def get_payload(self, force: bool = False) -> CapitalPlanPayload:
        version = self.repo.version_key()
        with self._lock:
            if not force and self._cache is not None and self._cache[0] == version:
                return self._cache[1]
        payload = self._build()
        with self._lock:
            self._cache = (version, payload)
        return payload
