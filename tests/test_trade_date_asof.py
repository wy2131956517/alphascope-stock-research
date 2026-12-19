from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from stock_research.reporting.site_builder import (  # noqa: E402
    _market_data_trade_date,
    _report_trade_date,
)


class TradeDateTest(unittest.TestCase):
    def test_report_date_prefers_kline_audit(self) -> None:
        data = {
            "generated_at": "2026-12-19 16:00:00",
            "data_audit": {"checks": [{"detail": "日线 250 条，最新至 2026-12-18"}]},
        }
        self.assertEqual(_report_trade_date(data), "2026-12-18")

    def test_market_date_ignores_generated_fallback(self) -> None:
        stocks = [
            {
                "trade_date": "2026-12-18",
                "trade_date_source": "kline_audit",
            },
            {
                # 周末生成但没有 K 线审计日期的异常报告，不能把全局日期顶到周六。
                "trade_date": "2026-12-19",
                "trade_date_source": "generated_at_fallback",
            },
        ]
        self.assertEqual(_market_data_trade_date(stocks), "2026-12-18")


if __name__ == "__main__":
    unittest.main()
