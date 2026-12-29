"""FastAPI 应用工厂：/api/v1/* 为对外稳定契约。"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .. import __version__
from ..web.auth import PrivateAccessMiddleware, is_auth_configured
from .routers import api_router

API_PREFIX = "/api/v1"


def create_app() -> FastAPI:
    app = FastAPI(
        title="AlphaScope API",
        version=__version__,
        description="AlphaScope 股票调研数据接口；与 docs/data/*.json 静态契约同源。",
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url=f"{API_PREFIX}/openapi.json",
    )
    if is_auth_configured():
        app.add_middleware(PrivateAccessMiddleware)
    # 本地/局域网开发：允许 Nuxt dev server 跨域调用；生产由同源反向代理收敛。
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(api_router, prefix=API_PREFIX)
    return app


app = create_app()