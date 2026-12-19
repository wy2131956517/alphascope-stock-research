from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from stock_research.company_data.tencent_snapshot import (  # noqa: E402
    parse_tencent_quote,
    tencent_symbol,
)


class TencentSnapshotTest(unittest.TestCase):
    def test_symbol_prefix(self) -> None:
        self.assertEqual(tencent_symbol("600519"), "sh600519")
        self.assertEqual(tencent_symbol("000001"), "sz000001")
        self.assertEqual(tencent_symbol("830799"), "bj830799")
        self.assertIsNone(tencent_symbol("AAPL"))

    def test_parse_units_and_trade_date(self) -> None:
        # 字段顺序按腾讯 qt.gtimg.cn 真实响应构造，仅保留解析器使用的位置。
        parts = [""] * 49
        parts[1] = "贵州茅台"
        parts[2] = "600519"
        parts[3] = "1516.44"
        parts[4] = "1486.40"
        parts[5] = "1490.00"
        parts[6] = "33470"
        parts[30] = "20261218161453"
        parts[31] = "30.04"
        parts[32] = "2.02"
        parts[33] = "1522.00"
        parts[34] = "1486.60"
        parts[37] = "504443"
        parts[38] = "0.27"
        parts[39] = "23.07"
        parts[44] = "18956.74"
        parts[45] = "18956.74"
        parts[46] = "7.92"

        row = parse_tencent_quote("~".join(parts))
        self.assertIsNotNone(row)
        assert row is not None
        self.assertEqual(row["trade_date"], "2026-12-18")
        self.assertEqual(row["volume"], 3_347_000.0)
        self.assertAlmostEqual(row["turnover"], 5_044_430_000.0, places=2)
        self.assertAlmostEqual(row["market_cap"], 1_895_674_000_000.0, places=2)
        self.assertEqual(row["pe_ttm"], 23.07)
        self.assertEqual(row["pb"], 7.92)
        self.assertAlmostEqual(row["open"], 0.2422, places=3)


if __name__ == "__main__":
    unittest.main()
