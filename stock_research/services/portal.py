"""门户概览服务。"""

from __future__ import annotations

from collections import Counter
from typing import Optional

from ..repositories.portal import PortalRepository
from ..schemas.horizons import PortalOverview


class PortalService:
    def __init__(self, repository: Optional[PortalRepository] = None) -> None:
        self.repo = repository or PortalRepository()

    def get_overview(self) -> PortalOverview:
        manifest = self.repo.get_manifest()
        stocks = self.repo.get_stocks()
        markets = Counter(str(s.get("market") or "未知") for s in stocks)
        return PortalOverview(
            schema_version=1,
            total=len(stocks),
            generated_at=manifest.get("generated_at"),
            data_asof=manifest.get("data_asof"),
            markets=dict(sorted(markets.items())),
        )