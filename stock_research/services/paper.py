"""纸面交易服务：把 manifest 中的 paper_trading 整块汇总成契约。

该服务是 `/api/v1/paper-trading` 动态接口与 `docs/data/paper-trading.json` 静态
导出的唯一数据源，避免「页面一套算法、接口另一套算法」。
"""

from __future__ import annotations

import threading
from typing import Any, Dict, Optional, Tuple

from ..repositories.portal import PortalRepository
from ..schemas.paper import PaperTradingPayload


class PaperTradingService:
    def __init__(self, repository: Optional[PortalRepository] = None) -> None:
        self.repo = repository or PortalRepository()
        self._lock = threading.RLock()
        self._cache: Optional[Tuple[Tuple[float, float], PaperTradingPayload]] = None

    def _build(self) -> PaperTradingPayload:
        manifest = self.repo.get_manifest()
        raw: Dict[str, Any] = {
            "ok": False,
            "degraded": False,
            **(manifest.get("paper_trading") or {}),
        }
        return PaperTradingPayload.model_validate(raw)

    def get_payload(self, force: bool = False) -> PaperTradingPayload:
        version = self.repo.version_key()
        with self._lock:
            if not force and self._cache is not None and self._cache[0] == version:
                return self._cache[1]
        payload = self._build()
        with self._lock:
            self._cache = (version, payload)
        return payload
