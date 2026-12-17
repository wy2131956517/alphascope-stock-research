"""旧动态端兼容路由：``/api/research``、``/api/manifest``、``/api/search``。

说明：
- 本路由只挂载到 ``web_app.py`` 的根应用，路径保留完整旧前缀（``/api/...``），
  不加入 :mod:`stock_research.api.routers` 的聚合 ``api_router``，因此不会进入
  ``/api/v1/*`` 对外稳定契约。
- 通过工厂函数 :func:`build_research_router` 注入服务实例与聚合器，
  不使用模块级全局依赖。
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ...providers import DataAggregator
from ...services.research import ResearchResolveError, ResearchService


class ResearchRequest(BaseModel):
    """旧版调研请求体（与 ``web_app`` 历史契约保持一致）。"""

    query: str
    include_cross: bool = True
    no_cache: bool = False


def build_research_router(service: ResearchService, aggregator: DataAggregator) -> APIRouter:
    """构造兼容路由；服务与聚合器由调用方（应用工厂）注入。"""
    router = APIRouter()
    resolver = aggregator.resolver

    @router.get("/api/manifest", include_in_schema=False)
    def get_manifest() -> JSONResponse:
        return JSONResponse(service.read_manifest())

    @router.get("/api/search", include_in_schema=False)
    def api_search(q: str = Query(..., min_length=1)) -> JSONResponse:
        cands = resolver.search_candidates(q, limit=8)
        return JSONResponse(
            [
                {
                    "symbol": c.symbol,
                    "name": c.name,
                    "market": c.market,
                    "currency": c.currency,
                }
                for c in cands
            ]
        )

    @router.post("/api/research", include_in_schema=False)
    def api_research(req: ResearchRequest) -> JSONResponse:
        try:
            payload = service.run_research(
                req.query,
                include_cross=req.include_cross,
                no_cache=req.no_cache,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except ResearchResolveError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return JSONResponse(payload)

    return router
