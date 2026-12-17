"""公司基本资料模块：东方财富 F10 全市场公司工商与上市信息。"""

from __future__ import annotations

from typing import Any, Dict, List

from ..registry import BatchModule, register_module
from ..sources import fetch_eastmoney_company_basic


@register_module
class CompanyBasicModule(BatchModule):
    name = "company_basic"
    version = 1
    ttl_hours = 168.0
    description = "东方财富 F10 公司基本资料（全称、主营、经营范围、简介、实控人、上市日期、员工、联系方式等）"
    fill_missing = True
    empty_value = {}

    def fetch_all(self) -> Dict[str, Any]:
        return fetch_eastmoney_company_basic(workers=int(self.params.get("workers") or 6))

    def validate(self, data: Any) -> List[str]:
        if not isinstance(data, dict) or not data:
            return []
        issues: List[str] = []
        if not data.get("name_full") and not data.get("main_business"):
            issues.append("公司全称与主营业务均为空")
        return issues