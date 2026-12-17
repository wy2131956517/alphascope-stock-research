"""三视角评分服务：把 manifest 中的单股评分汇总成三视角数据契约。

该服务是 `/api/v1/horizons` 动态接口与 `docs/data/horizons.json` 静态导出的
唯一数据源，避免「页面一套算法、接口另一套算法」。
"""

from __future__ import annotations

import threading
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from ..repositories.portal import PortalRepository
from ..schemas.horizons import (
    HorizonRow,
    HorizonsBlock,
    HorizonsPayload,
    HorizonSummary,
    HorizonValidationBlock,
)


class HorizonsService:
    def __init__(self, repository: Optional[PortalRepository] = None) -> None:
        self.repo = repository or PortalRepository()
        self._lock = threading.RLock()
        self._cache: Optional[Tuple[Tuple[float, float], HorizonsPayload]] = None

    def _build(self) -> HorizonsPayload:
        from ..analysis.horizons import conflict_note, summarize_horizons

        manifest = self.repo.get_manifest()
        stocks = self.repo.get_stocks()
        summary: Dict[str, Any] = summarize_horizons(stocks) or {}

        rows: List[HorizonRow] = []
        for s in stocks:
            hs = s.get("h_short") or {}
            hm = s.get("h_mid") or {}
            hl = s.get("h_long") or {}
            rows.append(
                HorizonRow(
                    n=s.get("name") or "",
                    sy=str(s.get("symbol") or ""),
                    m=s.get("market") or "",
                    ab=s.get("a_board") or "",
                    a=hs.get("score"),
                    ga=hs.get("grade"),
                    b=hm.get("score"),
                    gb=hm.get("grade"),
                    c=hl.get("score"),
                    gc=hl.get("grade"),
                    t=conflict_note(hs.get("score"), hm.get("score"), hl.get("score")) or "",
                    h=s.get("report_href") or "",
                )
            )

        validation: Optional[HorizonValidationBlock] = None
        vs = self.repo.get_backtest_summary()
        if isinstance(vs, dict):
            validation = HorizonValidationBlock.model_validate(
                {
                    "all": vs.get("horizon_validation") or {},
                    "a": vs.get("horizon_validation_a") or {},
                }
            )

        def _pack(hid: str) -> HorizonSummary:
            s = summary.get(hid) or {}
            return HorizonSummary.model_validate(
                {
                    "name": s.get("name") or "",
                    "window": s.get("window") or "",
                    "count": s.get("count") or 0,
                    "avg": s.get("avg"),
                    "bands": s.get("bands") or [],
                    "top": s.get("top") or [],
                    "all": s.get("all") or [],
                }
            )

        return HorizonsPayload(
            schema_version=1,
            generated_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
            data_asof=manifest.get("data_asof") or manifest.get("generated_at"),
            total=len(stocks),
            horizons=HorizonsBlock(
                short=_pack("short"),
                mid=_pack("mid"),
                long=_pack("long"),
                pairs=summary.get("pairs") or {},
            ),
            rows=rows,
            validation=validation,
        )

    def get_payload(self, force: bool = False) -> HorizonsPayload:
        version = self.repo.version_key()
        with self._lock:
            if not force and self._cache is not None and self._cache[0] == version:
                return self._cache[1]
        payload = self._build()
        with self._lock:
            self._cache = (version, payload)
        return payload

    def get_row(self, symbol: str) -> Optional[HorizonRow]:
        want = str(symbol or "").strip().upper()
        if not want:
            return None
        for row in self.get_payload().rows:
            if row.sy.upper() == want:
                return row
        return None