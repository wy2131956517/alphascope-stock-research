"""资金计划契约：manifest 中的 capital_plan 组合方案汇总。

分层规则：已知字段显式标注类型；未在本层固定的嵌套结构通过 ``extra="allow"``
保留，避免把整段 payload 退化成 ``Any`` 字典。
"""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


# ------------------------------------------------------------------ 汇总指标
class CapitalPlanSummary(BaseModel):
    """capital_plan.summary：组合资金、投入、现金、股息与做T/止损汇总。"""

    model_config = ConfigDict(extra="allow")

    total_capital: Optional[float] = None
    invested: Optional[float] = None
    invested_pct: Optional[float] = None
    cash: Optional[float] = None
    cash_pct: Optional[float] = None
    annual_dividend: Optional[float] = None
    annual_dividend_pct_total: Optional[float] = None
    weighted_div_yield: Optional[float] = None
    cash_income: Optional[float] = None
    target_income: Optional[float] = None
    avg_t_net: Optional[float] = None
    avg_t_amount: Optional[float] = None
    max_stop_loss: Optional[float] = None
    stop_loss_pct_of_total: Optional[float] = None
    target_upside_avg_pct: Optional[float] = None


# ------------------------------------------------------------------ 假设参数
class CapitalPlanAssumptions(BaseModel):
    """capital_plan.assumptions：总资金、仓位上限、做T与成本/现金收益假设。"""

    model_config = ConfigDict(extra="allow")

    total_capital: Optional[float] = None
    max_weight_pct: Optional[float] = None
    target_annual_pct: Optional[float] = None
    t_atr_k: Optional[float] = None
    t_position_frac: Optional[float] = None
    cost_rate_pct: Optional[float] = None
    cash_yield_pct: Optional[float] = None
    div_tax_note: str = ""


# ------------------------------------------------------------------ 分批 / 做T
class CapitalBatchItem(BaseModel):
    """个股分批建仓条目：批次名称、触发价与手数。"""

    model_config = ConfigDict(extra="allow")

    name: str = ""
    price: Optional[float] = None
    lots: Optional[int] = None


class CapitalTPlan(BaseModel):
    """个股做T计划：锚价、ATR 步长、买卖价、单次规模与净收益。"""

    model_config = ConfigDict(extra="allow")

    anchor: Optional[float] = None
    k_atr: Optional[float] = None
    atr14: Optional[float] = None
    tick: Optional[float] = None
    step: Optional[float] = None
    step_pct: Optional[float] = None
    buy_price: Optional[float] = None
    sell_price: Optional[float] = None
    lots: Optional[int] = None
    shares: Optional[int] = None
    amount: Optional[float] = None
    amount_local: Optional[float] = None
    gross: Optional[float] = None
    gross_local: Optional[float] = None
    cost: Optional[float] = None
    net: Optional[float] = None
    net_pct_on_t: Optional[float] = None
    cost_rate_pct: Optional[float] = None


# ------------------------------------------------------------------ 个股条目
class CapitalStockItem(BaseModel):
    """capital_plan.stocks 条目：现价、手数、股息率、止损位、分批与做T明细。"""

    model_config = ConfigDict(extra="allow")

    symbol: str = ""
    name: str = ""
    price: Optional[float] = None
    total_lots: Optional[int] = None
    dividend_yield_pct: Optional[float] = None
    stop_loss: Optional[float] = None
    batches: List[CapitalBatchItem] = Field(default_factory=list)
    t: Optional[CapitalTPlan] = None


# ------------------------------------------------------------------ 情景测算
class CapitalTScenario(BaseModel):
    """capital_plan.t_scenarios 条目：保守/中性/积极三档做T节奏下的防守收益与缺口。"""

    model_config = ConfigDict(extra="allow")

    label: str = ""
    per_month: Optional[int] = None
    t_annual: Optional[float] = None
    defensive: Optional[float] = None
    defensive_pct: Optional[float] = None
    need_price: Optional[float] = None
    need_price_pct_total: Optional[float] = None
    need_price_pct_invested: Optional[float] = None


# ------------------------------------------------------------------ 计划块与载荷
class CapitalPlanBlock(BaseModel):
    """capital_plan 整块：成败标记、汇总、假设、个股计划与情景测算。"""

    model_config = ConfigDict(extra="allow")

    ok: bool = False
    reason: Optional[str] = None
    summary: CapitalPlanSummary = Field(default_factory=CapitalPlanSummary)
    assumptions: CapitalPlanAssumptions = Field(default_factory=CapitalPlanAssumptions)
    stocks: List[CapitalStockItem] = Field(default_factory=list)
    t_scenarios: List[CapitalTScenario] = Field(default_factory=list)


class CapitalPlanPayload(BaseModel):
    """资金计划总览载荷（与静态 capital-plan.json 同源）。"""
    model_config = ConfigDict(extra="allow")


    schema_version: int = 1
    generated_at: Optional[str] = None
    data_asof: Optional[str] = None
    capital_plan: CapitalPlanBlock = Field(default_factory=CapitalPlanBlock)
