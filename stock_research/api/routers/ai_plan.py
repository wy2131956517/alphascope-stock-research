"""AI 建仓测算路由。

服务单例在本模块内用 ``lru_cache`` 本地组装，内部复用 ``deps.get_repository``，
不改动共享的 ``api/deps.py``；主控集成时再把本 router 挂入 api_router。
"""

from __future__ import annotations

from functools import lru_cache

from fastapi import APIRouter, Depends

from ...schemas.ai_plan import AiPlanPayload
from ...services.ai_plan import AiPlanService
from ..deps import get_repository

router = APIRouter(prefix="/ai-plan", tags=["ai-plan"])


@lru_cache(maxsize=1)
def get_ai_plan_service() -> AiPlanService:
    return AiPlanService(get_repository())


@router.get("", response_model=AiPlanPayload, summary="AI 建仓测算（与静态 JSON 同源）")
def get_ai_plan(
    service: AiPlanService = Depends(get_ai_plan_service),
) -> AiPlanPayload:
    return service.get_payload()
