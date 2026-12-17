"""验证门户路由。

服务单例在本模块内通过 ``lru_cache`` 持有，复用 ``deps.get_repository()`` 的
仓库单例；不在共享的 ``api/deps.py`` 中登记新依赖，由主控集成时统一接入。
"""

from __future__ import annotations

from functools import lru_cache

from fastapi import APIRouter, Depends

from ...schemas.validation import ValidationPayload
from ...services.validation import ValidationService
from ..deps import get_repository

router = APIRouter(prefix="/validation", tags=["validation"])


@lru_cache(maxsize=1)
def get_validation_service() -> ValidationService:
    return ValidationService(get_repository())


@router.get("", response_model=ValidationPayload, summary="历史验证门户（与静态 JSON 同源）")
def get_validation(
    service: ValidationService = Depends(get_validation_service),
) -> ValidationPayload:
    return service.get_payload()
