"""公网接收 TradingView Webhook 的最小独立服务。

为什么单独启动：
- 主 API 还包含本机服务控制、模拟盘状态和大量研究数据接口；
- 内网穿透/公网反向代理回源时，TCP 对端可能是 127.0.0.1，不能复用主 API 的本机信任逻辑；
- 本进程只挂载 TradingView 信号路由，并强制所有查询和接收请求使用令牌。

本机运行：
    .venv\\Scripts\\python.exe -m stock_research.integrations.webhook_server --port 8010

再用 HTTPS 隧道指向 http://127.0.0.1:8010。
"""

from __future__ import annotations

import argparse
import os

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from ..api.routers.tradingview import router as tradingview_router
from .tradingview import ensure_token

MAX_BODY_BYTES = 1024 * 1024


def create_webhook_app() -> FastAPI:
    # 必须在导入路由后、处理请求前打开公网模式；路由按请求读取该环境变量。
    os.environ["TRADINGVIEW_PUBLIC_MODE"] = "1"

    app = FastAPI(
        title="AlphaScope TradingView Webhook Receiver",
        version="1.0.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    @app.middleware("http")
    async def limit_body_size(request: Request, call_next):
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > MAX_BODY_BYTES:
                    return JSONResponse(status_code=413, content={"detail": "payload too large"})
            except ValueError:
                return JSONResponse(status_code=400, content={"detail": "invalid content-length"})
        elif request.method in ("POST", "PUT", "PATCH"):
            body = await request.body()
            if len(body) > MAX_BODY_BYTES:
                return JSONResponse(status_code=413, content={"detail": "payload too large"})
        return await call_next(request)

    @app.get("/healthz", include_in_schema=False)
    def healthz() -> dict:
        return {"ok": True, "service": "tradingview-webhook", "public_mode": True}

    app.include_router(tradingview_router, prefix="/api/v1")
    return app


app = create_webhook_app()


def main() -> None:
    parser = argparse.ArgumentParser(description="AlphaScope TradingView 公网 Webhook 接收服务")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8011)
    args = parser.parse_args()

    token = ensure_token()
    print("AlphaScope TradingView Webhook 接收服务已启动")
    print(f"本机健康检查：http://{args.host}:{args.port}/healthz")
    print(
        "Webhook 路径："
        f"http://{args.host}:{args.port}/api/v1/integrations/tradingview/webhook?token={token}"
    )
    print("提示：TradingView 云端不能直接访问 127.0.0.1，需要 HTTPS 隧道或公网反向代理。")
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
