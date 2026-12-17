"""研报库索引（reports）门户契约：manifest 顶层 stocks 列表的研报入口快照。

分层规则与 screener / strategies 契约一致：研报入口用到的字段显式标注类型，
模型层保留 ``extra="allow"`` 以便未来新增字段透传；服务层构建时只搬运索引字段
（不搬运 manifest 整行 ~100 个字段），保证静态 JSON 精简（约百 KB 级）。

本层只做索引（代码 / 名称 / 市场 / 板块 / 评级 / 评分 / 研报入口），不读取、
不复制、不改动任何一份既有研报正文；``exists`` 仅表示 ``docs/reports/<file>``
下的产物文件是否真实存在。
"""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class ReportIndexItem(BaseModel):
    """研报库列表中的单只标的入口。

    字段类型依据 2026-12-17 manifest 快照核对：数值列除缺失外均为 float/int，
    文本列均为 str；快照里出现 None 的字段统一声明为 Optional。
    """

    model_config = ConfigDict(extra="allow")

    # 基础标识
    symbol: str = ""
    name: str = ""
    market: Optional[str] = None
    board: Optional[str] = None
    industry: Optional[str] = None
    sector_id: Optional[str] = None
    sector_name: Optional[str] = None

    # 评分与评级
    rating: Optional[str] = None
    overall_score: Optional[float] = None
    trade_date: Optional[str] = None

    # 研报入口（相对站点根目录的 reports/<file>）
    report_file: Optional[str] = None
    report_href: Optional[str] = None
    # ``docs/reports/<report_file>`` 产物是否真实存在；缺 report_file 时为 False。
    exists: bool = False


class ReportIndexMarketCount(BaseModel):
    """按市场（A / HK / US）聚合的研报条目计数。"""

    model_config = ConfigDict(extra="allow")

    market: str
    count: int = 0


class ReportIndexSectorCount(BaseModel):
    """按板块（sector_id / sector_name）聚合的研报条目计数。"""

    model_config = ConfigDict(extra="allow")

    sector_id: Optional[str] = None
    sector_name: Optional[str] = None
    count: int = 0


class ReportIndexBlock(BaseModel):
    """研报库索引块：总览统计 + 逐条研报入口列表。"""

    model_config = ConfigDict(extra="allow")

    total: int = 0
    by_market: List[ReportIndexMarketCount] = Field(default_factory=list)
    by_sector: List[ReportIndexSectorCount] = Field(default_factory=list)
    items: List[ReportIndexItem] = Field(default_factory=list)


class ReportIndexPayload(BaseModel):
    """研报库索引整体载荷：顶层元信息 + manifest stocks 构建的索引块。"""

    model_config = ConfigDict(extra="allow")

    schema_version: int = 1
    generated_at: Optional[str] = None
    data_asof: Optional[str] = None
    report_index: ReportIndexBlock
