"""FastAPI 依赖注入：仓库与服务均为进程内单例。"""

from __future__ import annotations

from functools import lru_cache

from ..repositories.portal import PortalRepository
from ..services.horizons import HorizonsService
from ..services.paper import PaperTradingService
from ..services.portal import PortalService
from ..services.quant_center import QuantCenterService


@lru_cache(maxsize=1)
def get_repository() -> PortalRepository:
    return PortalRepository()


@lru_cache(maxsize=1)
def get_horizons_service() -> HorizonsService:
    return HorizonsService(get_repository())


@lru_cache(maxsize=1)
def get_portal_service() -> PortalService:
    return PortalService(get_repository())


@lru_cache(maxsize=1)
def get_quant_center_service() -> QuantCenterService:
    return QuantCenterService(get_repository())


@lru_cache(maxsize=1)
def get_paper_trading_service() -> PaperTradingService:
    return PaperTradingService(get_repository())
