"""本机 AI 服务控制接口。

仅允许运行 AlphaScope 后端的本机浏览器调用；局域网访问只能使用静态门户，
不能启动或停止本机进程。
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Request

from ...services import local_services

router = APIRouter(prefix="/local-services", tags=["local-services"])


def require_local_control(request: Request) -> None:
    client_host = request.client.host if request.client else None
    origin = request.headers.get("origin")
    if not local_services.is_local_request(client_host=client_host, origin=origin):
        raise HTTPException(
            status_code=403,
            detail="服务控制仅允许在运行 AlphaScope 后端的本机浏览器中操作。",
        )


@router.get("", summary="列出本机 AI 服务状态")
def list_services(request: Request) -> dict:
    require_local_control(request)
    return {
        "services": local_services.list_services(),
        "server_time": local_services._now(),
    }


@router.post("/{service_id}/{action}", summary="启动、停止或重启固定服务")
def action_service(
    service_id: str,
    action: Literal["start", "stop", "restart"],
    request: Request,
) -> dict:
    require_local_control(request)
    if local_services.get_service(service_id) is None:
        raise HTTPException(status_code=404, detail="未知服务")

    try:
        if action == "start":
            service = local_services.start_service(service_id)
        elif action == "stop":
            service = local_services.stop_service(service_id)
        else:
            service = local_services.restart_service(service_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - 前端需要可展示的本机操作错误
        raise HTTPException(status_code=500, detail=f"操作失败：{exc}") from exc

    return {"ok": True, "service": service}


@router.get("/{service_id}/logs", summary="读取服务最近日志")
def service_logs(service_id: str, request: Request, lines: int = 200) -> dict:
    require_local_control(request)
    if local_services.get_service(service_id) is None:
        raise HTTPException(status_code=404, detail="未知服务")
    try:
        return local_services.service_logs(service_id, lines=lines)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
