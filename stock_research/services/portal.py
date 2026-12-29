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
        ms = manifest.get("market_snapshot") if isinstance(manifest.get("market_snapshot"), dict) else {}
        breadth = ms.get("breadth") if isinstance(ms.get("breadth"), dict) else None
        sent = manifest.get("sentiment") if isinstance(manifest.get("sentiment"), dict) else {}
        limit_up = sent.get("limit_up") if isinstance(sent.get("limit_up"), dict) else None
        return PortalOverview(
            schema_version=1,
            total=len(stocks),
            generated_at=manifest.get("generated_at"),
            data_asof=manifest.get("data_asof"),
            markets=dict(sorted(markets.items())),
            market_breadth=breadth,
            limit_up=limit_up,
        )