"""条件选股筛选器路由。

依赖在本模块内以 ``lru_cache`` 单例装配；仓库复用 ``api.deps.get_repository``，
未改动 deps.py，主控集成时可按需把别名上提到 deps 层。
"""

from __future__ import annotations

from functools import lru_cache

from fastapi import APIRouter, Depends

from ...schemas.screener import ScreenerPayload
from ...services.screener import ScreenerService
from ..deps import get_repository

router = APIRouter(prefix="/screener", tags=["screener"])


@lru_cache(maxsize=1)
def get_screener_service() -> ScreenerService:
    return ScreenerService(get_repository())


@router.get("", response_model=ScreenerPayload, summary="条件选股筛选器（与静态 JSON 同源）")
def get_screener(service: ScreenerService = Depends(get_screener_service)) -> ScreenerPayload:
    return service.get_payload()
