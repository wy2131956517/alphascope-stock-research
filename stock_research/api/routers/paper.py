"""纸面交易路由。"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from ...schemas.paper import PaperTradingPayload
from ...services.paper import PaperTradingService
from ..deps import get_paper_trading_service

router = APIRouter(prefix="/paper-trading", tags=["paper-trading"])


@router.get("", response_model=PaperTradingPayload, summary="纸面交易总览（与静态 JSON 同源）")
def get_paper_trading(service: PaperTradingService = Depends(get_paper_trading_service)) -> PaperTradingPayload:
    return service.get_payload()
