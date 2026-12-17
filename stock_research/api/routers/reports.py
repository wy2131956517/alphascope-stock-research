"""研报库索引路由。

服务单例在本模块内用 ``lru_cache`` 本地组装，内部复用 ``deps.get_repository``，
不改动共享的 ``api/deps.py``；主控集成时再把本 router 挂入 /api/v1 聚合。

注意：本路由属于 ``/api/v1`` 聚合下的接口契约；旧站 web_app 另有一个
``/reports`` 静态目录挂载（指向研报产物输出目录），二者路径前缀与用途不同，
互不冲突，这里不做互相代理。
"""

from __future__ import annotations

from functools import lru_cache

from fastapi import APIRouter, Depends

from ...schemas.reports import ReportIndexPayload
from ...services.reports import ReportIndexService
from ..deps import get_repository

router = APIRouter(prefix="/reports", tags=["reports"])


@lru_cache(maxsize=1)
def get_report_index_service() -> ReportIndexService:
    return ReportIndexService(get_repository())


@router.get("", response_model=ReportIndexPayload, summary="研报库索引（与静态 JSON 同源）")
def get_report_index(
    service: ReportIndexService = Depends(get_report_index_service),
) -> ReportIndexPayload:
    return service.get_payload()


# 别名前缀：前端页面 report-index.vue 走 usePortalData('report-index')，
# API 优先模式会请求 /api/v1/report-index；与 /api/v1/reports 返回同一份载荷。
alias_router = APIRouter(prefix="/report-index", tags=["reports"])


@alias_router.get("", response_model=ReportIndexPayload, summary="研报库索引（/reports 的别名路径）")
def get_report_index_alias(
    service: ReportIndexService = Depends(get_report_index_service),
) -> ReportIndexPayload:
    return service.get_payload()
