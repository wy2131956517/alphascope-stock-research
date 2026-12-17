"""条件选股筛选器服务：把 manifest 顶层 stocks 列表汇总成筛选器契约。

与 QuantCenterService 同一套缓存约定：按仓库版本键（manifest / 回测摘要 mtime）
做进程内缓存，``force=True`` 强制重建；是 `/api/v1/screener` 动态接口与
静态导出 JSON 的唯一数据源，避免页面一套规则、接口另一套规则。
"""

from __future__ import annotations

import threading
from typing import Any, Dict, Optional, Tuple

from ..repositories.portal import PortalRepository
from ..schemas.screener import ScreenerPayload


class ScreenerService:
    def __init__(self, repository: Optional[PortalRepository] = None) -> None:
        self.repo = repository or PortalRepository()
        self._lock = threading.RLock()
        self._cache: Optional[Tuple[Tuple[float, float], ScreenerPayload]] = None

    def _build(self) -> ScreenerPayload:
        manifest = self.repo.get_manifest()
        stocks_raw = manifest.get("stocks") or []
        stocks = [s for s in stocks_raw if isinstance(s, dict)]
        raw: Dict[str, Any] = {
            "generated_at": manifest.get("generated_at"),
            "data_asof": manifest.get("data_asof"),
            "total": len(stocks),
            "stocks": stocks,
        }
        return ScreenerPayload.model_validate(raw)

    def get_payload(self, force: bool = False) -> ScreenerPayload:
        version = self.repo.version_key()
        with self._lock:
            if not force and self._cache is not None and self._cache[0] == version:
                return self._cache[1]
        payload = self._build()
        with self._lock:
            self._cache = (version, payload)
        return payload
