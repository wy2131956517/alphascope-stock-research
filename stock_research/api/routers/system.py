"""系统与门户概览路由。"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ... import __version__
from ...schemas.horizons import PortalOverview
from ...services.portal import PortalService
from ..deps import get_portal_service

router = APIRouter(tags=["system"])


class HealthResponse(BaseModel):
    status: str = "ok"
    service: str = "alphascope-api"
    version: str
    server_time: str


@router.get("/health", response_model=HealthResponse, summary="健康检查")
def health() -> HealthResponse:
    return HealthResponse(version=__version__, server_time=datetime.now().isoformat(timespec="seconds"))


@router.get("/overview", response_model=PortalOverview, summary="门户数据概览")
def overview(service: PortalService = Depends(get_portal_service)) -> PortalOverview:
    return service.get_overview()