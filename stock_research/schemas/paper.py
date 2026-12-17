"""纸面交易（paper trading）契约：manifest 中的 paper_trading 整块。

分层规则：已知字段显式标注类型；未在本层固定的嵌套结构通过 ``extra="allow"``
保留，避免把整段 payload 退化成 ``Any`` 字典。
"""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class PaperWindow(BaseModel):
    model_config = ConfigDict(extra="allow")

    start: str = ""
    end: str = ""
    trading_days: Optional[int] = None


class PaperLiveSummary(BaseModel):
    """实盘纸面账户摘要：初始/当前权益、策略计数与挂单。"""

    model_config = ConfigDict(extra="allow")

    initial_total: Optional[float] = None
    equity: Optional[float] = None
    total_ret: Optional[float] = None
    strategy_count: Optional[int] = None
    history_backtest_count: Optional[int] = None
    forward_only_count: Optional[int] = None
    created_date: str = ""
    last_update_date: str = ""
    pending_orders: Optional[int] = None


class PaperBenchmarkMetrics(BaseModel):
    """纸面基准指标：返回/回撤/波动/夏普/期末权益/天数及代码名称。"""

    model_config = ConfigDict(extra="allow")

    total_ret: Optional[float] = None
    ann_ret: Optional[float] = None
    max_dd: Optional[float] = None
    vol: Optional[float] = None
    sharpe: Optional[float] = None
    final_equity: Optional[float] = None
    days: Optional[int] = None
    code: str = ""
    name: str = ""


class PaperBenchmark(BaseModel):
    model_config = ConfigDict(extra="allow")

    code: str = ""
    name: str = ""
    metrics: PaperBenchmarkMetrics = Field(default_factory=PaperBenchmarkMetrics)


class PaperStrategyHistory(BaseModel):
    """历史回测统计；保留未来新增的成交/胜率字段。"""

    model_config = ConfigDict(extra="allow")

    total_ret: Optional[float] = None
    ann_ret: Optional[float] = None
    max_dd: Optional[float] = None
    vol: Optional[float] = None
    sharpe: Optional[float] = None
    final_equity: Optional[float] = None
    days: Optional[int] = None
    trades: Optional[int] = None
    trade_records: Optional[int] = None
    win_rate: Optional[float] = None
    profit_factor: Optional[float] = None
    avg_pnl_pct: Optional[float] = None
    avg_hold: Optional[float] = None


class PaperStrategyLive(BaseModel):
    """实盘纸面持仓；保留未来新增的挂单/持仓字段。"""

    model_config = ConfigDict(extra="allow")

    equity: Optional[float] = None
    pending_orders: Optional[int] = None
    positions: Optional[int] = None
    total_ret: Optional[float] = None


class PaperStrategyItem(BaseModel):
    """纸面交易策略条目：基础信息 + 历史回测 + 实盘纸面。"""

    model_config = ConfigDict(extra="allow")

    id: str = ""
    name: str = ""
    tag: str = ""
    group: str = ""
    horizon: str = ""
    history_available: bool = False
    forward_only: bool = False
    history: PaperStrategyHistory = Field(default_factory=PaperStrategyHistory)
    live: PaperStrategyLive = Field(default_factory=PaperStrategyLive)


class PaperTradingPayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    schema_version: int = 1
    ok: bool = False
    degraded: bool = False
    asof: Optional[str] = None
    generated_at: Optional[str] = None
    window: PaperWindow = Field(default_factory=PaperWindow)
    live_summary: PaperLiveSummary = Field(default_factory=PaperLiveSummary)
    benchmark: PaperBenchmark = Field(default_factory=PaperBenchmark)
    strategies: List[PaperStrategyItem] = Field(default_factory=list)
