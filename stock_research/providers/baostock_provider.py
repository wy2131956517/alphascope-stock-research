"""Baostock 历史估值分位点接口（专用于 A股 3-5 年日度 PE-TTM / PB-MRQ 分位统计）。"""

from __future__ import annotations

import contextlib
import io
import socket
from datetime import datetime, timedelta
from typing import List, Optional

import numpy as np

from ..models import ResolvedTicker, ValuationHistory


class BaostockProvider:
    """静默封装 Baostock 历史估值查询（免密钥、带严格 Socket 超时保护防卡死）。"""

    def fetch_valuation_history(
        self, ticker: ResolvedTicker, years: int = 3, timeout: float = 10.0
    ) -> Optional[ValuationHistory]:
        if ticker.market != "A" or not ticker.baostock_code:
            return None
        try:
            import baostock as bs
        except ImportError:
            return None

        end_date = datetime.now().strftime("%Y-%m-%d")
        start_date = (datetime.now() - timedelta(days=years * 365 + 15)).strftime("%Y-%m-%d")

        dates: List[str] = []
        pe_vals: List[Optional[float]] = []
        pb_vals: List[Optional[float]] = []

        # 屏蔽 baostock 自带的 login/logout 标准输出，并强制 socket 超时防服务端偶发无响应
        buf = io.StringIO()
        prev_timeout = socket.getdefaulttimeout()
        socket.setdefaulttimeout(timeout)
        try:
            with contextlib.redirect_stdout(buf):
                lg = bs.login()
                if lg.error_code != "0":
                    return None
                try:
                    rs = bs.query_history_k_data_plus(
                        ticker.baostock_code,
                        "date,peTTM,pbMRQ",
                        start_date=start_date,
                        end_date=end_date,
                        frequency="d",
                        adjustflag="2",
                    )
                    while rs.error_code == "0" and rs.next():
                        row = rs.get_row_data()
                        if len(row) < 3:
                            continue
                        dt = row[0]
                        pe = self._parse_pos(row[1])
                        pb = self._parse_pos(row[2])
                        if pe is not None or pb is not None:
                            dates.append(dt)
                            pe_vals.append(pe)
                            pb_vals.append(pb)
                finally:
                    try:
                        bs.logout()
                    except Exception:
                        pass
        except Exception:
            return None
        finally:
            socket.setdefaulttimeout(prev_timeout)

        if len(dates) < 30:
            return None

        valid_pe = [v for v in pe_vals if v is not None and 0 < v < 500]
        valid_pb = [v for v in pb_vals if v is not None and 0 < v < 100]

        pe_cur = valid_pe[-1] if valid_pe else None
        pb_cur = valid_pb[-1] if valid_pb else None

        pe_pct = float(np.mean([1.0 if x <= pe_cur else 0.0 for x in valid_pe]) * 100.0) if (pe_cur and valid_pe) else None
        pb_pct = float(np.mean([1.0 if x <= pb_cur else 0.0 for x in valid_pb]) * 100.0) if (pb_cur and valid_pb) else None

        # 下采样用于前端图表展示（约每周一个点，减少 JSON 体积）
        step = max(1, len(dates) // 160)
        ds_dates = dates[::step]
        ds_pe = pe_vals[::step]
        ds_pb = pb_vals[::step]
        if ds_dates[-1] != dates[-1]:
            ds_dates.append(dates[-1])
            ds_pe.append(pe_vals[-1])
            ds_pb.append(pb_vals[-1])

        return ValuationHistory(
            years=years,
            sample_days=len(dates),
            pe_current=round(pe_cur, 2) if pe_cur is not None else None,
            pe_percentile=round(pe_pct, 1) if pe_pct is not None else None,
            pe_min=round(float(np.min(valid_pe)), 2) if valid_pe else None,
            pe_median=round(float(np.median(valid_pe)), 2) if valid_pe else None,
            pe_max=round(float(np.max(valid_pe)), 2) if valid_pe else None,
            pb_current=round(pb_cur, 2) if pb_cur is not None else None,
            pb_percentile=round(pb_pct, 1) if pb_pct is not None else None,
            pb_min=round(float(np.min(valid_pb)), 2) if valid_pb else None,
            pb_median=round(float(np.median(valid_pb)), 2) if valid_pb else None,
            pb_max=round(float(np.max(valid_pb)), 2) if valid_pb else None,
            dates=ds_dates,
            pe_series=[round(x, 2) if x is not None else None for x in ds_pe],
            pb_series=[round(x, 2) if x is not None else None for x in ds_pb],
        )

    @staticmethod
    def _parse_pos(raw: str) -> Optional[float]:
        try:
            v = float(raw)
            return v if (v == v and v > 0) else None
        except (TypeError, ValueError):
            return None
