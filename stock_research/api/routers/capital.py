"""资金计划路由。"""

from __future__ import annotations

from functools import lru_cache

from fastapi import APIRouter, Depends

from ...schemas.capital import CapitalPlanPayload
from ...services.capital import CapitalService
from ..deps import get_repository

router = APIRouter(prefix="/capital", tags=["capital"])


@lru_cache(maxsize=1)
def get_capital_service() -> CapitalService:
    return CapitalService(get_repository())


@router.get("", response_model=CapitalPlanPayload, summary="资金计划总览（与静态 JSON 同源）")
def get_capital_plan(service: CapitalService = Depends(get_capital_service)) -> CapitalPlanPayload:
    return service.get_payload()
