#!/usr/bin/env python3
"""AlphaScope 动态网页版工作台（FastAPI + Uvicorn）。

支持在浏览器中直接输入 A股/港股/美股 名称或代码，一键实时深度调研、
自动联动 A+H/港美多地上市。旧版 ``/api/manifest``、``/api/search``、
``/api/research``、``/view/{filename}`` 路径保持兼容；``/view/{filename}``
在安全校验后 200 直出磁盘原始 HTML（不做正则改写、不注入返回栏/脚本）；
门户首页由 ``/portal`` 静态挂载（Nuxt 静态产物 ``docs/index.html``），``/`` 跳转过去。

启动命令：
    python web_app.py                # 启动时确保 docs/ 静态站点已构建
    python web_app.py --no-build     # 跳过整站重建（冒烟 / 测试用）
    python web_app.py --port 8019
环境变量 ``ALPHASCOPE_WEBAPP_NO_BUILD=1`` 与 ``--no-build`` 等效。

注意：导入本模块（``import web_app``）不会再触发整站重建；整站重建只在
``create_app(build_on_start=True)`` 或调研流程内由服务层显式调用。
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Optional

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from stock_research.analysis import ResearchSynthesizer
from stock_research.api.routers import api_router
from stock_research.api.routers.research import build_research_router
from stock_research.config import AppConfig
from stock_research.providers import DataAggregator
from stock_research.reporting.site_builder import build_static_site
from stock_research.services.research import ResearchService
from stock_research.web.auth import PrivateAccessMiddleware, is_auth_configured


class CleanRouteStaticFiles(StaticFiles):
    """静态目录挂载：兼容 ``/screener`` 这类无扩展名路由到 ``screener.html``。

    GitHub Pages 会把 ``/horizons`` 映射到 ``horizons.html``，但本地
    ``web_app.py`` 使用的 Starlette StaticFiles 只支持目录 index.html；
    若不做此映射，本地点击导航（/alphascope-stock-research/screener）会 404。
    """

    async def get_response(self, path: str, scope):  # type: ignore[override]
        clean = path.rstrip("/")
        if clean and "." not in Path(clean).name:
            candidate = Path(self.directory) / f"{clean}.html"
            if candidate.is_file():
                path = f"{clean}.html"
        return await super().get_response(path, scope)


def create_app(
    config: Optional[AppConfig] = None,
    aggregator: Optional[DataAggregator] = None,
    synthesizer: Optional[ResearchSynthesizer] = None,
    service: Optional[ResearchService] = None,
    build_on_start: bool = False,
) -> FastAPI:
    """构造 FastAPI 应用；依赖均可注入，便于测试与冒烟。

    :param build_on_start: 是否在工厂内立即重建 docs/ 整站（默认 False，
        导入与测试不触发真实整站重建）。
    """
    cfg = config or AppConfig.load()
    agg = aggregator or DataAggregator(cfg)
    syn = synthesizer or ResearchSynthesizer(cfg)
    svc = service or ResearchService(aggregator=agg, synthesizer=syn, config=cfg)

    app = FastAPI(title="AlphaScope 股票深度调研工作台", version="1.2.0")
    # 本地门户资源（_nuxt JS/CSS、data JSON）体积明显大于 1KB，启用 gzip 显著降低本地预览延迟。
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    if is_auth_configured():
        app.add_middleware(PrivateAccessMiddleware)

    # 新版分层 API（/api/v1/*）：与静态 JSON 契约同源，旧路由保留兼容。
    app.include_router(api_router, prefix="/api/v1")

    # 研报产物静态目录（旧契约：/reports 指向输出目录）。
    app.mount("/reports", StaticFiles(directory=str(cfg.output_dir)), name="reports")

    # 静态门户（Nuxt 静态产物目录 docs/）；目录不存在时不挂载，避免启动报错。
    # 说明：Nuxt 产物内资源路径带 app.baseURL 前缀（/alphascope-stock-research/），
    # 与 GitHub Pages 项目站点一致；本地经 web_app 访问时用同名挂载别名提供 _nuxt 与 data，
    # 避免 /portal/ 页面下的脚本、样式、静态 JSON 404。
    docs_dir = cfg.root_dir / "docs"
    if docs_dir.exists():
        app.mount("/portal", CleanRouteStaticFiles(directory=str(docs_dir), html=True), name="portal")
        app.mount(
            "/alphascope-stock-research",
            CleanRouteStaticFiles(directory=str(docs_dir), html=True),
            name="portal_base",
        )

    @app.get("/", include_in_schema=False)
    def workbench_home() -> RedirectResponse:
        """根路径跳转静态门户首页，不再做 HTML 字符串替换与表单注入。"""
        return RedirectResponse("/portal/", status_code=307)

    @app.get("/view/{filename}", include_in_schema=False)
    def view_report(filename: str) -> FileResponse:
        """旧研报查看路径：安全校验后 200 直出磁盘原始 HTML（本地 reports/ 缺失时回退 docs/reports/）。"""
        safe_name = Path(filename).name
        if not safe_name.lower().endswith(".html"):
            raise HTTPException(status_code=404, detail="研报文件不存在")
        target = cfg.output_dir / safe_name
        if not target.is_file():
            fallback = cfg.root_dir / "docs" / "reports" / safe_name
            if fallback.is_file():
                target = fallback
            else:
                raise HTTPException(status_code=404, detail="研报文件不存在")
        return FileResponse(target, media_type="text/html; charset=utf-8")

    # 旧动态兼容路由（路径带完整 /api 前缀，不进 /api/v1 聚合）。
    app.include_router(build_research_router(svc, agg))

    if build_on_start:
        build_static_site(cfg)

    return app


# 兼容 uvicorn web_app:app 与旧代码 ``import web_app`` 的模块级实例；
# 工厂默认 build_on_start=False，导入不触发整站重建。
app = create_app()


def main() -> None:
    parser = argparse.ArgumentParser(description="AlphaScope 动态投研网页工作台")
    parser.add_argument("--no-build", action="store_true", help="启动时跳过 docs/ 整站重建")
    parser.add_argument("--port", type=int, default=8000, help="监听端口（默认 8000）")
    args = parser.parse_args()

    no_build = args.no_build or os.environ.get("ALPHASCOPE_WEBAPP_NO_BUILD") == "1"
    application = create_app(build_on_start=not no_build)
    print(f"AlphaScope 动态投研网页已启动：http://localhost:{args.port}")
    uvicorn.run(application, host="0.0.0.0", port=args.port)


if __name__ == "__main__":
    main()
