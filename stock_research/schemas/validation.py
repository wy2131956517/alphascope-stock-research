"""验证门户（validation）契约：manifest 中的 validation 整块。

复用 ``schemas.quant`` 中并行已定稿的 ``ValidationBlock`` / ``ValidationSummary``
等模型；本模块只在其上叠加 ``extra="allow"`` 扩展层（顶层块、基准、未来函数审计、
短名单条目），确保 manifest 后续新增字段不会被模型吃掉，同时不把载荷退化成裸
``Any`` / ``Dict[str, Any]``。
"""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

from ..schemas.quant import (
    BenchmarkStats,
    FutureLeak,
    ValidationBenchmark,
    ValidationBlock,
    ValidationShortlistItem,
    ValidationSummary,
)


class ValidationFutureLeakExt(FutureLeak):
    """未来函数审计：复用 quant 字段，额外允许未来扩展字段。"""

    model_config = ConfigDict(extra="allow")


class ValidationBenchmarkExt(ValidationBenchmark):
    """基准摘要：复用 quant 字段，统计项允许未来扩展字段。"""

    model_config = ConfigDict(extra="allow")

    stats: BenchmarkStats = Field(default_factory=BenchmarkStats)


class ValidationShortlistItemExt(ValidationShortlistItem):
    """短名单条目：复用 quant 字段，额外允许未来扩展字段。"""

    model_config = ConfigDict(extra="allow")


class ValidationBlockExt(ValidationBlock):
    """validation 整块：复用 quant 字段，顶层键允许扩展保留。"""

    model_config = ConfigDict(extra="allow")

    summary: ValidationSummary = Field(default_factory=ValidationSummary)
    shortlist: List[ValidationShortlistItemExt] = Field(default_factory=list)
    benchmark: Optional[ValidationBenchmarkExt] = None
    future_leak: Optional[ValidationFutureLeakExt] = None


class ValidationPayload(BaseModel):
    """验证门户载荷：与 ``/api/v1/validation`` 动态接口、静态 ``validation.json`` 同源。"""
    model_config = ConfigDict(extra="allow")


    schema_version: int = 1
    generated_at: Optional[str] = None
    data_asof: Optional[str] = None
    validation: ValidationBlockExt = Field(default_factory=ValidationBlockExt)
