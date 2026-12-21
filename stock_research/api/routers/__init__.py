"""API v1 路由聚合。"""

from fastapi import APIRouter

from .ai_plan import router as ai_plan_router
from .capital import router as capital_router
from .horizons import router as horizons_router
from .local_services import router as local_services_router
from .paper import router as paper_router
from .quant import router as quant_center_router
from .reports import alias_router as report_index_alias_router
from .reports import router as reports_router
from .screener import router as screener_router
from .strategies import router as strategies_router
from .system import router as system_router
from .tradingview import router as tradingview_router
from .validation import router as validation_router

api_router = APIRouter()
api_router.include_router(system_router)
api_router.include_router(local_services_router)
api_router.include_router(horizons_router)
api_router.include_router(quant_center_router)
api_router.include_router(paper_router)
api_router.include_router(screener_router)
api_router.include_router(capital_router)
api_router.include_router(validation_router)
api_router.include_router(strategies_router)
api_router.include_router(tradingview_router)
api_router.include_router(ai_plan_router)
api_router.include_router(reports_router)
api_router.include_router(report_index_alias_router)

__all__ = ["api_router"]