"""券商研报模块：全市场批量抓取，每家公司保留最新 N 篇研报摘要与原文链接。"""

from __future__ import annotations

from typing import Any, Dict, List

from ..registry import BatchModule, register_module
from ..sources import fetch_eastmoney_reports


@register_module
class ResearchReportsModule(BatchModule):
    name = "research_reports"
    version = 2
    ttl_hours = 24.0
    description = "个股最新券商研报（机构、评级、分析师、原文链接）"
    fill_missing = True
    empty_value: List[dict] = []

    def fetch_all(self) -> Dict[str, List[dict]]:
        days = int(self.params.get("days") or 180)
        limit = int(self.params.get("limit") or 3)
        return fetch_eastmoney_reports(days=days, per_stock=limit)

    def validate(self, data: Any) -> List[str]:
        issues: List[str] = []
        if not isinstance(data, list):
            return ["research_reports 数据类型错误"]
        for i, item in enumerate(data):
            if not isinstance(item, dict):
                issues.append(f"第 {i+1} 条研报格式错误")
                continue
            if not item.get("title"):
                issues.append(f"第 {i+1} 条研报缺少标题")
        return issues