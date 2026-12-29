"""三视角评分页（horizons）的数据契约。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class HorizonBand(BaseModel):
    grade: str
    label: str = ""
    n: int = 0


class HorizonTopItem(BaseModel):
    """Top 榜单条目：保留完整展示字段，同时允许未来扩展。"""

    model_config = ConfigDict(extra="allow")

    symbol: str
    name: str
    market: str = ""
    industry: str = ""
    price: Optional[float] = None
    change_pct: Optional[float] = None
    score: Optional[float] = None
    grade: Optional[str] = None
    label: Optional[str] = None
    view: Optional[str] = None
    plan: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    href: str = ""


class HorizonAllItem(BaseModel):
    """全池条目（精简）：供前端列表与散点图使用。"""

    symbol: str
    name: str
    score: Optional[float] = None
    grade: Optional[str] = None
    pct: Optional[int] = None


class HorizonSummary(BaseModel):
    name: str = ""
    window: str = ""
    count: int = 0
    avg: Optional[float] = None
    bands: List[HorizonBand] = Field(default_factory=list)
    top: List[HorizonTopItem] = Field(default_factory=list)
    all: List[HorizonAllItem] = Field(default_factory=list)


class HorizonPairItem(BaseModel):
    symbol: str
    name: str
    market: str = ""
    industry: str = ""
    price: Optional[float] = None
    short: Optional[float] = None
    mid: Optional[float] = None
    long: Optional[float] = None
    gap: Optional[float] = None
    note: str = ""
    href: str = ""


class HorizonPairs(BaseModel):
    long_over_short: List[HorizonPairItem] = Field(default_factory=list)
    short_over_long: List[HorizonPairItem] = Field(default_factory=list)
    patched: int = 0


class HorizonsBlock(BaseModel):
    short: HorizonSummary
    mid: HorizonSummary
    long: HorizonSummary
    pairs: HorizonPairs = Field(default_factory=HorizonPairs)


class HorizonRow(BaseModel):
    """全池 644 行总表的紧凑行（字段名短，减小 JSON 体积）。"""

    n: str = ""
    sy: str = ""
    m: str = ""
    ab: str = ""
    a: Optional[float] = None
    ga: Optional[str] = None
    b: Optional[float] = None
    gb: Optional[str] = None
    c: Optional[float] = None
    gc: Optional[str] = None
    t: str = ""
    h: str = ""


class HorizonValidationCell(BaseModel):
    n_checkpoints: int = 0
    ic_mean: Optional[float] = None
    ic_std: Optional[float] = None
    t: Optional[float] = None


class HorizonValidationBlock(BaseModel):
    """键：all / a；值：h_short/h_mid/h_long -> 窗口 -> 统计量。"""

    all: Dict[str, Dict[str, HorizonValidationCell]] = Field(default_factory=dict)
    a: Dict[str, Dict[str, HorizonValidationCell]] = Field(default_factory=dict)


class HorizonsPayload(BaseModel):
    schema_version: int = 1
    generated_at: str
    data_asof: Optional[str] = None
    total: int = 0
    horizons: HorizonsBlock
    rows: List[HorizonRow] = Field(default_factory=list)
    validation: Optional[HorizonValidationBlock] = None


class PortalOverview(BaseModel):
    """门户首页/健康检查用的轻量概览（内嵌大盘广度与涨停情绪，首页无需再拉取 4MB manifest.json）。"""

    schema_version: int = 1
    total: int = 0
    generated_at: Optional[str] = None
    data_asof: Optional[str] = None
    markets: Dict[str, int] = Field(default_factory=dict)
    market_breadth: Optional[Dict[str, Any]] = None
    limit_up: Optional[Dict[str, Any]] = None
