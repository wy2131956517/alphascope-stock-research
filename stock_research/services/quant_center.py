"""量化中心服务：把 manifest 中的量化中心摘要、验证结果与策略榜单汇总成契约。

该服务是 `/api/v1/quant-center` 动态接口与 `docs/data/quant-center.json` 静态
导出的唯一数据源，避免「页面一套算法、接口另一套算法」。
"""

from __future__ import annotations

import threading
from typing import Any, Dict, Optional, Tuple

from ..repositories.portal import PortalRepository
from ..schemas.quant import QuantCenterPayload


class QuantCenterService:
    def __init__(self, repository: Optional[PortalRepository] = None) -> None:
        self.repo = repository or PortalRepository()
        self._lock = threading.RLock()
        self._cache: Optional[Tuple[Tuple[float, float], QuantCenterPayload]] = None

    def _build(self) -> QuantCenterPayload:
        manifest = self.repo.get_manifest()
        raw: Dict[str, Any] = {
            "generated_at": manifest.get("generated_at"),
            "data_asof": manifest.get("data_asof"),
            "quant_center": manifest.get("quant_center") or {},
            "validation": manifest.get("validation") or {},
            "strategies": manifest.get("strategies") or {},
            "stock_opt": manifest.get("stock_opt"),
        }
        return QuantCenterPayload.model_validate(raw)

    def get_payload(self, force: bool = False) -> QuantCenterPayload:
        version = self.repo.version_key()
        with self._lock:
            if not force and self._cache is not None and self._cache[0] == version:
                return self._cache[1]
        payload = self._build()
        with self._lock:
            self._cache = (version, payload)
        return payload
