"""TradingView Webhook 接入路由。"""

from __future__ import annotations

import csv
import io
import os

from fastapi import APIRouter, Request, Response

from ...integrations import signal_eval, tradingview as tv
from ...services.local_services import is_local_request

router = APIRouter(prefix="/integrations/tradingview", tags=["integrations"])


def public_mode() -> bool:
    return os.getenv("TRADINGVIEW_PUBLIC_MODE", "").strip().lower() in {"1", "true", "yes", "on"}


def _authorized(request: Request, token: str = "") -> bool:
    # 公网独立进程经过隧道回源时，TCP 对端也可能是 127.0.0.1；
    # 因此公网模式不能使用“本机来源免令牌”。
    if not public_mode():
        client_host = request.client.host if request.client else None
        if is_local_request(client_host=client_host, origin=request.headers.get("origin")):
            return True
    candidate = token or request.headers.get("x-webhook-token") or ""
    return tv.verify_token(candidate)


@router.post("/webhook", summary="接收 TradingView 警报并写入本机信号账本")
async def receive_webhook(request: Request, token: str = "") -> dict:
    candidate = token or request.headers.get("x-webhook-token") or ""
    if not tv.verify_token(candidate):
        return Response(status_code=401, content='{"detail":"invalid webhook token"}', media_type="application/json")

    body = await request.body()
    content_type = request.headers.get("content-type", "")
    payload = tv.parse_alert_body(body, content_type)
    signal = tv.normalize_signal(payload)

    if not signal.get("code") or signal.get("action") == "unknown":
        # TradingView 会对非 2xx 响应重试；无法识别的消息保留原文，但不制造伪交易信号。
        return {
            "ok": True,
            "stored": False,
            "reason": "unrecognized_symbol_or_action",
            "parse_status": signal.get("parse_status"),
        }

    record, created = tv.record_signal(signal)
    return {
        "ok": True,
        "stored": created,
        "duplicate": not created,
        "id": record.get("id"),
        "code": record.get("code"),
        "action": record.get("action"),
        "paper_executed": False,
    }


@router.get("/signals", summary="查询最近接收的 TradingView 信号")
def get_signals(
    request: Request,
    token: str = "",
    limit: int = 100,
    action: str = "",
    code: str = "",
) -> dict:
    if not _authorized(request, token):
        return Response(status_code=403, content='{"detail":"forbidden"}', media_type="application/json")
    return {
        "signals": tv.list_signals(limit=limit, action=action, code=code),
        "stats": tv.signal_stats(),
    }


@router.get("/evaluation", summary="评估信号后续收益（默认读取缓存）")
def get_evaluation(request: Request, token: str = "", refresh: bool = False, limit: int = 1000) -> dict:
    if not _authorized(request, token):
        return Response(status_code=403, content='{"detail":"forbidden"}', media_type="application/json")
    if refresh:
        return signal_eval.evaluate_all(limit=limit)
    return signal_eval.load_cached_evaluation()


@router.get("/export.csv", summary="导出当前筛选信号为 CSV")
def export_csv(request: Request, token: str = "", limit: int = 1000, action: str = "", code: str = "") -> Response:
    if not _authorized(request, token):
        return Response(status_code=403, content="forbidden", media_type="text/plain")

    rows = tv.list_signals(limit=limit, action=action, code=code)
    fields = [
        "received_at", "code", "market", "action", "price", "quantity",
        "position_percent", "strategy", "timeframe", "bar_time", "message", "id",
    ]
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow(row)

    return Response(
        content="\ufeff" + buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=tradingview-signals.csv"},
    )


@router.get("/setup", summary="获取本机 Webhook 配置提示")
def setup_info(request: Request) -> dict:
    if public_mode():
        return Response(status_code=404, content='{"detail":"not found"}', media_type="application/json")
    client_host = request.client.host if request.client else None
    if not is_local_request(client_host=client_host, origin=request.headers.get("origin")):
        return Response(status_code=403, content='{"detail":"local only"}', media_type="application/json")

    token = tv.ensure_token()
    return {
        "webhook_path": "/api/v1/integrations/tradingview/webhook",
        "token_query_param": "token",
        "example_local_url": f"http://127.0.0.1:8000/api/v1/integrations/tradingview/webhook?token={token}",
        "public_url_note": "TradingView 云端不能直接访问 127.0.0.1；需要 HTTPS 内网穿透地址后替换域名。",
        "paper_execution_enabled": False,
    }
