"""三视角评分路由。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ...schemas.horizons import HorizonRow, HorizonsPayload
from ...services.horizons import HorizonsService
from ..deps import get_horizons_service

router = APIRouter(prefix="/horizons", tags=["horizons"])


@router.get("", response_model=HorizonsPayload, summary="三视角评分总览（与静态 JSON 同源）")
def get_horizons(service: HorizonsService = Depends(get_horizons_service)) -> HorizonsPayload:
    return service.get_payload()


@router.get("/{symbol}", response_model=HorizonRow, summary="按代码查询单只标的的三视角行")
def get_horizon_row(
    symbol: str,
    service: HorizonsService = Depends(get_horizons_service),
) -> HorizonRow:
    row = service.get_row(symbol)
    if row is None:
        raise HTTPException(status_code=404, detail=f"未找到标的：{symbol}")
    return row