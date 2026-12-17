"""策略榜单（strategies）独立分层契约。

嵌套榜单条目与信号条目复用 :mod:`stock_research.schemas.quant` 中已有的
``StrategiesBlock`` / ``StrategyTopItem`` / ``StrategySignal``；本模块只补顶层
载荷壳，避免在本层重复声明嵌套模型，也不改动 ``quant.py``。

已知字段显式标注类型；``StrategiesBlock`` 自身已对未来扩展字段做 ``extra="allow"``
保留，本层不出现裸 ``Any`` 字典。
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from .quant import StrategiesBlock


class StrategiesPayload(BaseModel):
    """策略榜单独立载荷：顶层元信息 + manifest 中的 strategies 整块。"""

    model_config = ConfigDict(extra="allow")

    schema_version: int = 1
    generated_at: Optional[str] = None
    data_asof: Optional[str] = None
    strategies: StrategiesBlock = Field(default_factory=StrategiesBlock)
