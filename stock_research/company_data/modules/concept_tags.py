"""概念词云模块（默认关闭，开启后自动为全部公司抓取并按 TTL 更新）。"""

from __future__ import annotations

from typing import Any, Dict, List

from ..registry import CompanyDataModule, register_module
from ..sources import fetch_concept_tags


@register_module
class ConceptTagsModule(CompanyDataModule):
    name = "concept_tags"
    version = 1
    ttl_hours = 168.0
    description = "个股概念词云标签及关联强度（可选增强模块）"

    def fetch(self, code: str, ths_code: str) -> Dict[str, Any]:
        return fetch_concept_tags(code)

    def validate(self, data: Any) -> List[str]:
        issues: List[str] = []
        if not isinstance(data, dict):
            return ["concept_tags 数据类型错误"]
        if not isinstance(data.get("tags"), list):
            issues.append("tags 不是列表")
        return issues