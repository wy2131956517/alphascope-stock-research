"""验证门户服务：把 manifest 中的 validation 整块汇总成契约。

该服务是 ``/api/v1/validation`` 动态接口与 ``docs/data/validation.json`` 静态
导出的唯一数据源，避免「页面一套算法、接口另一套算法」。按 manifest / 汇总文件
的版本号（``repo.version_key()``）做进程内缓存，线程安全。
"""

from __future__ import annotations

import threading
from typing import Any, Dict, Optional, Tuple

from ..repositories.portal import PortalRepository
from ..schemas.validation import ValidationPayload


class ValidationService:
    def __init__(self, repository: Optional[PortalRepository] = None) -> None:
        self.repo = repository or PortalRepository()
        self._lock = threading.RLock()
        self._cache: Optional[Tuple[Tuple[float, float], ValidationPayload]] = None

    def _build(self) -> ValidationPayload:
        manifest = self.repo.get_manifest()
        raw: Dict[str, Any] = {
            "generated_at": manifest.get("generated_at"),
            "data_asof": manifest.get("data_asof"),
            "validation": manifest.get("validation") or {},
        }
        return ValidationPayload.model_validate(raw)

    def get_payload(self, force: bool = False) -> ValidationPayload:
        version = self.repo.version_key()
        with self._lock:
            if not force and self._cache is not None and self._cache[0] == version:
                return self._cache[1]
        payload = self._build()
        with self._lock:
            self._cache = (version, payload)
        return payload
