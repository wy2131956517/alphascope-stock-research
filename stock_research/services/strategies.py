"""策略榜单服务：把 manifest 中的 strategies 块汇总成独立数据契约。

该服务是 ``/api/v1/strategies`` 动态接口（以及后续静态 JSON 导出）的唯一数据源，
避免「页面一套算法、接口另一套算法」。缓存口径与其它门户服务一致：按
``repo.version_key()``（manifest / 回测摘要 mtime）判断是否需要重算。
"""

from __future__ import annotations

import threading
from typing import Any, Dict, Optional, Tuple

from ..repositories.portal import PortalRepository
from ..schemas.strategies import StrategiesPayload


class StrategiesService:
    def __init__(self, repository: Optional[PortalRepository] = None) -> None:
        self.repo = repository or PortalRepository()
        self._lock = threading.RLock()
        self._cache: Optional[Tuple[Tuple[float, float], StrategiesPayload]] = None

    def _build(self) -> StrategiesPayload:
        manifest = self.repo.get_manifest()
        raw: Dict[str, Any] = {
            "generated_at": manifest.get("generated_at"),
            "data_asof": manifest.get("data_asof"),
            "strategies": manifest.get("strategies") or {},
        }
        return StrategiesPayload.model_validate(raw)

    def get_payload(self, force: bool = False) -> StrategiesPayload:
        version = self.repo.version_key()
        with self._lock:
            if not force and self._cache is not None and self._cache[0] == version:
                return self._cache[1]
        payload = self._build()
        with self._lock:
            self._cache = (version, payload)
        return payload
