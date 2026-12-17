"""策略榜单路由。

服务单例在本模块内用 ``lru_cache`` 本地组装，内部复用 ``deps.get_repository``，
不改动共享的 ``api/deps.py``；主控集成时再把本 router 挂入 api_router。
"""

from __future__ import annotations

from functools import lru_cache

from fastapi import APIRouter, Depends

from ...schemas.strategies import StrategiesPayload
from ...services.strategies import StrategiesService
from ..deps import get_repository

router = APIRouter(prefix="/strategies", tags=["strategies"])


@lru_cache(maxsize=1)
def get_strategies_service() -> StrategiesService:
    return StrategiesService(get_repository())


@router.get("", response_model=StrategiesPayload, summary="策略榜单（与静态 JSON 同源）")
def get_strategies(
    service: StrategiesService = Depends(get_strategies_service),
) -> StrategiesPayload:
    return service.get_payload()
