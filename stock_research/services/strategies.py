"""策略榜单服务：把 manifest 中的 strategies 块汇总成独立数据契约。

该服务是 ``/api/v1/strategies`` 动态接口（以及后续静态 JSON 导出）的唯一数据源，
避免「页面一套算法、接口另一套算法」。缓存口径与其它门户服务一致：按
``repo.version_key()``（manifest / 回测摘要 mtime）判断是否需要重算。
"""

from __future__ import annotations

import threading
from typing import Any, Dict, Optional, Tuple

from ..repositories.portal import PortalRepository
from ..schemas.strategies import StrategiesPayload


class StrategiesService:
    def __init__(self, repository: Optional[PortalRepository] = None) -> None:
        self.repo = repository or PortalRepository()
        self._lock = threading.RLock()
        self._cache: Optional[Tuple[Tuple[float, float], StrategiesPayload]] = None

    def _enrich_signal_symbols(
        self, strategies_block: Dict[str, Any], stocks: list[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """用 library.run_signal_strategies 实时补齐每条信号策略的精确命中 symbols 与规则说明，
        确保前端「策略信号池」卡片命中数与下方股票清单 100% 一致。
        """
        out = dict(strategies_block or {})
        raw_signals = out.get("signals")
        if not isinstance(raw_signals, list) or not raw_signals or not stocks:
            return out
        # 若 manifest 里每条信号已经携带非空 symbols，无需重算
        if all(isinstance(s, dict) and isinstance(s.get("symbols"), list) for s in raw_signals):
            return out
        try:
            import gzip
            import json
            import pandas as pd
            from ..strategies.library import run_signal_strategies

            hist_dir = self.repo.docs_dir / "data" / "portfolio-lab-history"
            ret_cache: Dict[str, Tuple[Optional[float], Optional[float]]] = {}
            if hist_dir.exists():
                for s in stocks:
                    sym = str(s.get("symbol") or "")
                    if not sym or sym in ret_cache:
                        continue
                    gz = hist_dir / f"{sym}.json.gz"
                    if not gz.exists():
                        continue
                    try:
                        raw_h = json.loads(gzip.decompress(gz.read_bytes()).decode("utf-8"))
                        hrows = raw_h.get("rows") or []
                        if len(hrows) >= 21:
                            c_now = float(hrows[-1][4])
                            c_20 = float(hrows[-21][4])
                            r20 = (c_now / c_20 - 1.0) * 100.0 if c_20 > 0 else None
                            r60 = None
                            if len(hrows) >= 61:
                                c_60 = float(hrows[-61][4])
                                r60 = (c_now / c_60 - 1.0) * 100.0 if c_60 > 0 else None
                            ret_cache[sym] = (r20, r60)
                    except Exception:
                        continue

            rows = []
            for s in stocks:
                if not isinstance(s, dict) or not s.get("symbol"):
                    continue
                sym = str(s.get("symbol"))
                row = dict(s)
                row.setdefault("score", s.get("overall_score"))
                row.setdefault("sector", s.get("sector_name") or s.get("industry") or "其他")
                if sym in ret_cache:
                    r20, r60 = ret_cache[sym]
                    if row.get("ret_20d_pct") is None and r20 is not None:
                        row["ret_20d_pct"] = round(r20, 2)
                    if row.get("ret_60d_pct") is None and r60 is not None:
                        row["ret_60d_pct"] = round(r60, 2)
                rows.append(row)
            if not rows:
                return out
            df = pd.DataFrame(rows).set_index("symbol", drop=False)
            computed = {str(b.get("id")): b for b in run_signal_strategies(df) if isinstance(b, dict)}
            merged_signals = []
            for sig in raw_signals:
                if not isinstance(sig, dict):
                    continue
                sid = str(sig.get("id") or "")
                item = dict(sig)
                comp = computed.get(sid)
                if comp is not None:
                    syms = comp.get("symbols") or []
                    if not item.get("symbols"):
                        item["symbols"] = syms
                        item["total"] = len(syms)
                    if not item.get("rule") and comp.get("rule"):
                        item["rule"] = comp["rule"]
                    if not item.get("source") and comp.get("source"):
                        item["source"] = comp["source"]
                    if not item.get("hits") and comp.get("hits"):
                        item["hits"] = comp["hits"]
                merged_signals.append(item)
            out["signals"] = merged_signals
        except Exception:
            return out
        return out

    def _build(self) -> StrategiesPayload:
        manifest = self.repo.get_manifest()
        stocks = self.repo.get_stocks()
        strategies_block = self._enrich_signal_symbols(manifest.get("strategies") or {}, stocks)
        raw: Dict[str, Any] = {
            "generated_at": manifest.get("generated_at"),
            "data_asof": manifest.get("data_asof"),
            "strategies": strategies_block,
        }
        return StrategiesPayload.model_validate(raw)

    def get_payload(self, force: bool = False) -> StrategiesPayload:
        version = self.repo.version_key()
        with self._lock:
            if not force and self._cache is not None and self._cache[0] == version:
                return self._cache[1]
        payload = self._build()
        with self._lock:
            self._cache = (version, payload)
        return payload
