"""研报库索引服务：把 manifest 中的 stocks 列表汇总成研报入口索引契约。

该服务是 ``/api/v1/reports`` 动态接口（以及后续静态 JSON 导出）的唯一数据源，
缓存口径与其它门户服务一致：按 ``repo.version_key()``（manifest / 回测摘要
mtime）判断是否需要重算。

口径约束：
- 只做索引拼装与产物存在性核对，不读取、不复制、不改动任何一份研报正文；
- 缺 ``report_file`` 的条目不丢弃：``exists=False``、``report_href=None``；
- 存在性核对只看仓库 ``docs/reports/<report_file>`` 是否为文件，不解析内容。
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from typing import Any, Dict, List, Optional, Tuple

from ..repositories.portal import PortalRepository
from ..schemas.reports import (
    ReportIndexItem,
    ReportIndexMarketCount,
    ReportIndexPayload,
    ReportIndexSectorCount,
)

# 市场计数的固定展示顺序；快照里出现的其它市场追加在末尾。
_MARKET_ORDER = ("A", "HK", "US")


class ReportIndexService:
    def __init__(self, repository: Optional[PortalRepository] = None) -> None:
        self.repo = repository or PortalRepository()
        self._lock = threading.RLock()
        self._cache: Optional[Tuple[Tuple[float, float], ReportIndexPayload]] = None

    def _report_path(self, report_file: str):
        return self.repo.docs_dir / "reports" / report_file

    def _build(self) -> ReportIndexPayload:
        manifest = self.repo.get_manifest()
        stocks_raw = manifest.get("stocks") or []
        stocks = [s for s in stocks_raw if isinstance(s, dict)]

        items: List[ReportIndexItem] = []
        market_counts: Dict[str, int] = {}
        sector_groups: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()

        for raw in stocks:
            report_file = raw.get("report_file")
            report_file = report_file if isinstance(report_file, str) and report_file.strip() else None

            if report_file:
                exists = self._report_path(report_file).is_file()
                report_href = f"reports/{report_file}"
            else:
                exists = False
                report_href = None

            # 只携带索引所需字段（不搬运 manifest 整行 ~100 个字段，避免索引 JSON 膨胀到数 MB）；
            # 契约模型仍保留 extra="allow"，未来若显式补充字段可直接透传。
            item = ReportIndexItem.model_validate(
                {
                    "symbol": raw.get("symbol") or "",
                    "name": raw.get("name") or "",
                    "market": raw.get("market"),
                    "board": raw.get("board"),
                    "industry": raw.get("industry"),
                    "sector_id": raw.get("sector_id"),
                    "sector_name": raw.get("sector_name"),
                    "rating": raw.get("rating"),
                    "overall_score": raw.get("overall_score"),
                    "trade_date": raw.get("trade_date"),
                    "report_file": report_file,
                    "report_href": report_href,
                    "exists": exists,
                }
            )
            items.append(item)

            # 市场计数
            market = item.market or "未知"
            market_counts[market] = market_counts.get(market, 0) + 1

            # 板块计数（按 sector_id 聚合，sector_name 取首条非空值）
            sector_id = item.sector_id or ""
            group = sector_groups.setdefault(
                sector_id,
                {"sector_id": item.sector_id, "sector_name": item.sector_name, "count": 0},
            )
            group["count"] += 1
            if not group["sector_name"] and item.sector_name:
                group["sector_name"] = item.sector_name

        # 市场计数：固定顺序在前，其余按出现顺序追加。
        ordered_markets: List[str] = [m for m in _MARKET_ORDER if m in market_counts]
        ordered_markets += [m for m in market_counts if m not in ordered_markets]
        by_market = [
            ReportIndexMarketCount(market=market, count=market_counts[market])
            for market in ordered_markets
        ]

        by_sector = [
            ReportIndexSectorCount(
                sector_id=group["sector_id"],
                sector_name=group["sector_name"],
                count=group["count"],
            )
            for group in sector_groups.values()
        ]

        raw: Dict[str, Any] = {
            "generated_at": manifest.get("generated_at"),
            "data_asof": manifest.get("data_asof"),
            "report_index": {
                "total": len(items),
                "by_market": [m.model_dump() for m in by_market],
                "by_sector": [s.model_dump() for s in by_sector],
                "items": [i.model_dump() for i in items],
            },
        }
        return ReportIndexPayload.model_validate(raw)

    def get_payload(self, force: bool = False) -> ReportIndexPayload:
        version = self.repo.version_key()
        with self._lock:
            if not force and self._cache is not None and self._cache[0] == version:
                return self._cache[1]
        payload = self._build()
        with self._lock:
            self._cache = (version, payload)
        return payload
