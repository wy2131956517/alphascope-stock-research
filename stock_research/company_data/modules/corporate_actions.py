"""公司行动模块：全市场批量抓取最近分红、送转、配股记录。"""

from __future__ import annotations

from typing import Any, Dict, List

from ..registry import BatchModule, register_module
from ..sources import fetch_eastmoney_dividends


@register_module
class CorporateActionsModule(BatchModule):
    name = "corporate_actions"
    version = 2
    ttl_hours = 168.0
    description = "最近分红、送转、配股等公司行动记录（全市场批量）"
    fill_missing = True
    empty_value: List[dict] = []

    def fetch_all(self) -> Dict[str, List[dict]]:
        days = int(self.params.get("days") or 730)
        limit = int(self.params.get("limit") or 8)
        return fetch_eastmoney_dividends(days=days, per_stock=limit)

    def validate(self, data: Any) -> List[str]:
        issues: List[str] = []
        if not isinstance(data, list):
            return ["corporate_actions 数据类型错误"]
        for i, item in enumerate(data):
            if not isinstance(item, dict) or not item.get("date"):
                issues.append(f"第 {i+1} 条公司行动缺少日期")
        return issues