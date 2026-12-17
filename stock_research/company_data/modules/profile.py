"""公司画像模块：主营、亮点、最赚钱业务、概念、实控人、地区、人气排名。"""

from __future__ import annotations

from typing import Any, Dict, List

from ..registry import CompanyDataModule, register_module
from ..sources import fetch_profile


@register_module
class ProfileModule(CompanyDataModule):
    name = "profile"
    version = 1
    ttl_hours = 168.0
    description = "同花顺个股亮点、主营业务、概念标签、实控人、地区与人气排名"

    def fetch(self, code: str, ths_code: str) -> Dict[str, Any]:
        return fetch_profile(code)

    def validate(self, data: Any) -> List[str]:
        issues: List[str] = []
        if not isinstance(data, dict):
            return ["profile 数据类型错误"]
        if data.get("unavailable"):
            return ["同花顺未收录该股短线亮点，公司资料由东方财富 F10 模块补齐"]
        if not data.get("company_highlights") and not data.get("main_business"):
            issues.append("亮点与主营业务均为空")
        if not isinstance(data.get("concepts"), list):
            issues.append("concepts 不是列表")
        return issues