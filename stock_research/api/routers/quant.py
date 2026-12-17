"""量化中心路由。"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from ...schemas.quant import QuantCenterPayload
from ...services.quant_center import QuantCenterService
from ..deps import get_quant_center_service

router = APIRouter(prefix="/quant-center", tags=["quant-center"])


@router.get("", response_model=QuantCenterPayload, summary="量化中心总览（与静态 JSON 同源）")
def get_quant_center(service: QuantCenterService = Depends(get_quant_center_service)) -> QuantCenterPayload:
    return service.get_payload()
