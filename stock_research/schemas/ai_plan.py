"""AI 建仓测算（ai_plan）门户契约。

数据来源与旧站 ``ai_plan.html`` 完全一致：``strategies.build_plan.build_plan_universe``
对 manifest 自选股池逐只汇总研报快照、长历史日线与历史分红。本层只做显式类型
标注与未知字段保留，不改写金额 / 比例的原始数值与单位；快照中可能为 ``None`` 的
字段统一声明为 ``Optional``，未在本层固定的伴随字段经 ``extra="allow"`` 原样保留。
"""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class AiPlanNextUnex(BaseModel):
    """尚未除息的下一期待分红记录（``next_unex``）。"""

    model_config = ConfigDict(extra="allow")

    ex: Optional[str] = None
    dps: Optional[float] = None


class AiPlanTDynamics(BaseModel):
    """做 T 节奏嵌套块（``t``）：步进、步幅、月均次数、120 日振幅、成本率。"""

    model_config = ConfigDict(extra="allow")

    step: Optional[float] = None
    step_pct: Optional[float] = None
    tpm: Optional[float] = None
    amp120: Optional[float] = None
    cost_rate: Optional[float] = None


class AiPlanHistStats(BaseModel):
    """长历史统计嵌套块（``stats``）：分年 CAGR、回撤、波动率与红线通过率。"""

    model_config = ConfigDict(extra="allow")

    cagr1: Optional[float] = None
    cagr3: Optional[float] = None
    cagr5: Optional[float] = None
    mdd1y: Optional[float] = None
    vol1y: Optional[float] = None
    rl_pass: Optional[float] = None
    rl_n: Optional[int] = None


class AiPlanItem(BaseModel):
    """测算包内单只标的（``ai_plan.plans`` 条目，紧凑键与旧站内联快照一致）。

    字段类型依据 2026-12-17 快照核对：数值列除缺失外均为 float / int，文本列为
    str；``div_years`` 为 ``[年份, 每股分红, 年度股息率]`` 三元组列表。
    """

    model_config = ConfigDict(extra="allow")

    # 基础标识
    s: str = ""
    n: str = ""
    industry: str = ""
    sector: str = ""
    rating: str = ""

    # 行情与估值
    price: Optional[float] = None
    chg: Optional[float] = None
    dy: Optional[float] = None
    dps: Optional[float] = None
    lot: int = 100
    pe: Optional[float] = None
    pb: Optional[float] = None
    score: Optional[float] = None
    long: Optional[float] = None

    # 买卖位与均线
    zl: Optional[float] = None
    zh: Optional[float] = None
    stop: Optional[float] = None
    ma5: Optional[float] = None
    ma20: Optional[float] = None
    ma60: Optional[float] = None
    atr: Optional[float] = None
    atr_pct: Optional[float] = None
    target: Optional[float] = None
    start_def: Optional[float] = None
    cost_def: Optional[float] = None

    # 分红与标签
    div_years: List[List[Optional[float]]] = Field(default_factory=list)
    div5_ok: bool = False
    div5_n: int = 0
    div_growth5: Optional[float] = None
    next_unex: Optional[AiPlanNextUnex] = None
    soe: bool = False
    soe_label: str = ""
    tech: bool = False
    np_yoy: Optional[float] = None
    roe: Optional[float] = None

    # 嵌套块与历史序列
    t: AiPlanTDynamics = Field(default_factory=AiPlanTDynamics)
    stats: AiPlanHistStats = Field(default_factory=AiPlanHistStats)
    hist: List[float] = Field(default_factory=list)
    hist_start: str = ""


class AiPlanMeta(BaseModel):
    """测算包元信息（``ai_plan.meta``）。"""

    model_config = ConfigDict(extra="allow")

    updated_at: Optional[str] = None
    count: int = 0
    data_note: Optional[str] = None


class AiPlanBlock(BaseModel):
    """AI 建仓测算块：元信息 + 计划条目列表。"""

    model_config = ConfigDict(extra="allow")

    meta: AiPlanMeta = Field(default_factory=AiPlanMeta)
    plans: List[AiPlanItem] = Field(default_factory=list)


class AiPlanPayload(BaseModel):
    """测算页整体载荷（``ai-plan.json`` / ``GET /api/v1/ai-plan``）。"""

    model_config = ConfigDict(extra="allow")

    schema_version: int = 1
    generated_at: Optional[str] = None
    data_asof: Optional[str] = None
    ai_plan: AiPlanBlock = Field(default_factory=AiPlanBlock)
