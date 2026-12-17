"""量化中心契约：manifest 中的 quant_center / validation / strategies / stock_opt 汇总。

分层规则：已知字段显式标注类型；未在本层固定的嵌套结构通过 ``extra="allow"``
保留，避免把整段 payload 退化成 ``Any`` 字典。
"""

from __future__ import annotations

from typing import Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


# ------------------------------------------------------------------ 量化中心块
class QuantCenterBlock(BaseModel):
    """quant_center 顶层摘要。"""
    model_config = ConfigDict(extra="allow")


    page: str = ""
    generated_at: Optional[str] = None
    realtime_equity: Optional[float] = None
    realtime_updated_at: Optional[str] = None
    validation_pass: Optional[int] = None
    validation_total: Optional[int] = None
    forward_days: Optional[int] = None
    forward_days_needed: Optional[int] = None
    live_connected: Optional[bool] = None


# ------------------------------------------------------------------ 验证摘要
class ValidationSummary(BaseModel):
    """validation.summary 分档计数；保留未来新增的统计字段。"""

    model_config = ConfigDict(extra="allow")

    total: int = 0
    testable: int = 0
    pass_count: int = Field(default=0, alias="pass")
    watch: int = 0
    weak_watch: int = 0
    drop: int = 0
    untestable: int = 0
    forward_days: Optional[int] = None
    forward_days_needed: Optional[int] = None
    future_leak_ok: bool = True
    future_leak_checks: int = 0
    future_leak_failed: int = 0


class BenchmarkStats(BaseModel):
    """基准指标：返回/回撤/波动/夏普/期末权益/天数。"""

    model_config = ConfigDict(extra="allow")

    total_ret: Optional[float] = None
    ann_ret: Optional[float] = None
    max_dd: Optional[float] = None
    vol: Optional[float] = None
    sharpe: Optional[float] = None
    final_equity: Optional[float] = None
    days: Optional[int] = None


class ValidationBenchmark(BaseModel):
    model_config = ConfigDict(extra="allow")

    code: str = ""
    name: str = ""
    stats: BenchmarkStats = Field(default_factory=BenchmarkStats)


class FutureLeak(BaseModel):
    model_config = ConfigDict(extra="allow")

    ok: bool = True
    total_checks: int = 0
    failed_checks: int = 0


class ValidationShortlistItem(BaseModel):
    """validation.shortlist 条目：入选标的与其评分、分组、周期。"""
    model_config = ConfigDict(extra="allow")


    id: str = ""
    name: str = ""
    score: Optional[float] = None
    group: str = ""
    horizon: str = ""


class ValidationBlock(BaseModel):
    """validation 整块：当前阶段、资金、短名单、基准与未来函数检查。"""
    model_config = ConfigDict(extra="allow")


    ok: bool = False
    asof: Optional[str] = None
    generated_at: Optional[str] = None
    summary: ValidationSummary = Field(default_factory=ValidationSummary)
    current_stage: Optional[int] = None
    current_stage_name: str = ""
    current_capital: Optional[float] = None
    target_capital: Optional[float] = None
    shortlist: List[ValidationShortlistItem] = Field(default_factory=list)
    benchmark: Optional[ValidationBenchmark] = None
    future_leak: Optional[FutureLeak] = None


# ------------------------------------------------------------------ 策略榜单
class StrategyTopItem(BaseModel):
    """策略 Top 榜单条目：保留完整展示字段，同时允许未来扩展。"""

    model_config = ConfigDict(extra="allow")

    name: str = ""
    total_return_pct: Optional[float] = None
    excess_pct: Optional[float] = None
    index_total_pct: Optional[float] = None
    vs_index_pct: Optional[float] = None
    periods: Optional[int] = None
    win_rate_pct: Optional[float] = None
    max_drawdown_pct: Optional[float] = None


class StrategySignal(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str = ""
    name: str = ""
    total: Optional[int] = None


class StrategiesBlock(BaseModel):
    model_config = ConfigDict(extra="allow")

    ok: bool = False
    reason: Optional[str] = None
    price_count: Optional[int] = None
    signal_count: Optional[int] = None
    top: List[StrategyTopItem] = Field(default_factory=list)
    signals: List[StrategySignal] = Field(default_factory=list)


# ------------------------------------------------------------------ 单股优化
class StockOptTopA(BaseModel):
    """单股优化 A 档候选条目。"""

    model_config = ConfigDict(extra="allow")

    symbol: str = ""
    name: str = ""
    tier: str = ""
    best_strategy: str = ""
    best_ann_pct: Optional[float] = None
    best_mdd_pct: Optional[float] = None
    best_exposure_pct: Optional[float] = None
    best_return_strategy: str = ""
    best_return_ann_pct: Optional[float] = None
    buyhold_ann_pct: Optional[float] = None
    current_action: str = ""
    current_weight_pct: Optional[float] = None


class StockOptStrategyMetaItem(BaseModel):
    """strategy_meta 中单个策略的定义：标签、类别、规则、仓位、来源与链接。"""

    model_config = ConfigDict(extra="allow")

    label: str = ""
    category: str = ""
    rules: str = ""
    sizing: str = ""
    source: str = ""
    source_url: str = ""


class StockOptAssumptions(BaseModel):
    """stock_opt.assumptions：优化参数、评分公式、策略元信息与策略顺序。"""

    model_config = ConfigDict(extra="allow")

    cost_round_trip_pct: Optional[float] = None
    cash_annual_pct: Optional[float] = None
    train_days: Optional[int] = None
    test_days: Optional[int] = None
    warmup_days: Optional[int] = None
    min_test_tail: Optional[int] = None
    target_vol_pct: Optional[float] = None
    risk_budget_pct: Optional[float] = None
    stop_atr_mult: Optional[float] = None
    score_formula: str = ""
    strategy_meta: Dict[str, StockOptStrategyMetaItem] = Field(default_factory=dict)
    strategy_order: List[str] = Field(default_factory=list)


class StockOptBlock(BaseModel):
    """stock_opt 整块：分档计数、跳过名单、假设与 A 档榜单。"""

    model_config = ConfigDict(extra="allow")

    ok: bool = False
    reason: Optional[str] = None
    count: Optional[int] = None
    a: Optional[int] = None
    b: Optional[int] = None
    c: Optional[int] = None
    skipped: List[str] = Field(default_factory=list)
    assumptions: StockOptAssumptions = Field(default_factory=StockOptAssumptions)
    top_a: List[StockOptTopA] = Field(default_factory=list)


# ------------------------------------------------------------------ 汇总载荷
class QuantCenterPayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    schema_version: int = 1
    generated_at: Optional[str] = None
    data_asof: Optional[str] = None
    quant_center: QuantCenterBlock
    validation: ValidationBlock
    strategies: StrategiesBlock
    stock_opt: Optional[StockOptBlock] = None
