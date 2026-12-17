"""条件选股（screener）门户契约：manifest 顶层 stocks 列表的横截面快照。

分层规则与 quant 契约一致：旧站筛选器用到的字段显式标注类型；未在本层固定的
其余字段通过 ``extra="allow"`` 原样保留，既不把整行退化成 ``Any`` 字典，也不会
在模型序列化时丢掉 manifest 已有的键。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict


class HorizonView(BaseModel):
    """三视角评分嵌套块（h_short / h_mid / h_long）。

    旧站渲染时只取了 ``score`` 与 ``grade``，这里把视图、计划、标签等伴随字段
    一并保留，前端可按需展开；维度明细结构随快照演进，用宽松字典容纳。
    """

    model_config = ConfigDict(extra="allow")

    score: Optional[float] = None
    grade: Optional[str] = None
    label: Optional[str] = None
    plan: Optional[str] = None
    view: Optional[str] = None
    tags: Optional[List[str]] = None
    missing: Optional[List[str]] = None
    dims: Optional[List[Dict[str, Any]]] = None


class ScreenerStockItem(BaseModel):
    """筛选器列表中的单只标的。

    字段类型依据 2026-12-17 manifest 快照核对：数值列除缺失外均为 float/int，
    文本列均为 str；快照里出现 None 的字段统一声明为 Optional。
    """

    model_config = ConfigDict(extra="allow")

    # 基础标识
    symbol: str = ""
    name: str = ""
    market: Optional[str] = None
    board: Optional[str] = None
    a_board: Optional[str] = None
    currency: Optional[str] = None
    industry: Optional[str] = None
    sector_name: Optional[str] = None

    # 行情与评分
    price: Optional[float] = None
    change_pct: Optional[float] = None
    overall_score: Optional[float] = None
    tech_score: Optional[float] = None
    fund_score: Optional[float] = None
    val_score: Optional[float] = None
    rating: Optional[str] = None
    tech_signal: Optional[str] = None
    trend_status: Optional[str] = None
    risk_level: Optional[str] = None
    action_label: Optional[str] = None

    # 估值与财务
    pe_ttm: Optional[float] = None
    pb: Optional[float] = None
    dividend_yield_pct: Optional[float] = None
    roe_pct: Optional[float] = None
    profit_yoy_pct: Optional[float] = None
    market_cap_yi: Optional[float] = None
    pledge_ratio_pct: Optional[float] = None

    # 技术面指标
    rsi14: Optional[float] = None
    boll_pos_pct: Optional[float] = None
    bias20_pct: Optional[float] = None
    volume_ratio_5d: Optional[float] = None
    macd_signal: Optional[str] = None
    kdj_signal: Optional[str] = None
    boll_status: Optional[str] = None
    adx_status: Optional[str] = None
    obv_status: Optional[str] = None
    turnover_rate: Optional[float] = None

    # 策略位与提示
    st_signal: Optional[str] = None
    st_entry: Optional[str] = None
    ideal_buy_zone: Optional[str] = None
    buy_low: Optional[float] = None
    buy_high: Optional[float] = None
    target_price_base: Optional[float] = None
    support_1: Optional[float] = None
    resistance_1: Optional[float] = None
    st_stop: Optional[float] = None
    st_tp: Optional[float] = None
    upside_pct: Optional[float] = None

    # 风险与龙虎榜
    red_flags_cnt: Optional[int] = None
    lhb_times_15d: Optional[int] = None
    lhb_net_buy_yi: Optional[float] = None
    lhb_last_date: Optional[str] = None

    # 链接与摘要
    report_href: Optional[str] = None
    report_file: Optional[str] = None
    summary: Optional[str] = None

    # 三视角嵌套评分
    h_short: Optional[HorizonView] = None
    h_mid: Optional[HorizonView] = None
    h_long: Optional[HorizonView] = None


class ScreenerPayload(BaseModel):
    """筛选器页整体载荷：与旧站内联快照同源，total 与 stocks 条数一致。"""

    model_config = ConfigDict(extra="allow")

    schema_version: int = 1
    generated_at: Optional[str] = None
    data_asof: Optional[str] = None
    total: int = 0
    stocks: List[ScreenerStockItem]
