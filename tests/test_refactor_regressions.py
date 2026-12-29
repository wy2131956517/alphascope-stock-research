"""综合重构回归测试：覆盖本次修复的 P0/P1 后端、策略、评分与交易执行缺陷。"""

from __future__ import annotations

import math
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from stock_research.integrations.tradingview import market_from_symbol  # noqa: E402
from stock_research.research.factor_lab import standardize, winsorize  # noqa: E402
from stock_research.strategies.execution_model import limit_pct_of  # noqa: E402
from stock_research.strategies.realtime_paper import execute_lhb_close_sells, new_state, tencent_code  # noqa: E402
from stock_research.utils.fs import atomic_write_json, sanitize_json_value  # noqa: E402
from stock_research.utils.symbols import (  # noqa: E402
    a_share_exchange,
    eastmoney_secid,
    is_financial_sector,
    safe_file_token,
    tencent_a_code,
    ths_market_code,
)

CN_TZ = ZoneInfo("Asia/Shanghai")


class TestSymbolAndFsUtils(unittest.TestCase):
    def test_bse_920_precedes_sh_900(self) -> None:
        self.assertEqual(a_share_exchange("920001"), "bj")
        self.assertEqual(tencent_a_code("920001"), "bj920001")
        self.assertEqual(tencent_code("920001"), "bj920001")
        self.assertEqual(eastmoney_secid("920001"), "0.920001")
        self.assertEqual(ths_market_code("920001"), "USTM")
        self.assertEqual(limit_pct_of("920001"), 0.30)
        # 沪市 B 股 900xxx 仍归上交所
        self.assertEqual(a_share_exchange("900901"), "sh")
        self.assertEqual(tencent_a_code("900901"), "sh900901")
        # 科创板 689xxx 与主板 ST 涨跌停
        self.assertEqual(limit_pct_of("689009"), 0.20)
        self.assertEqual(limit_pct_of("600001", "*ST测试"), 0.05)

    def test_tradingview_symbol_parsing(self) -> None:
        self.assertEqual(market_from_symbol("600519.SS"), ("600519", "A"))
        self.assertEqual(market_from_symbol("00700.HK"), ("00700", "HK"))
        self.assertEqual(market_from_symbol("BRK.B"), ("BRK.B", "US"))
        self.assertEqual(market_from_symbol("SSE:600938"), ("600938", "A"))

    def test_safe_file_token_and_nan_sanitization(self) -> None:
        self.assertEqual(safe_file_token("BRK.B"), "BRK_B")
        self.assertTrue(is_financial_sector("股份制银行", "金融"))
        self.assertFalse(is_financial_sector("半导体", "电子"))
        cleaned = sanitize_json_value({"a": float("nan"), "b": float("inf"), "c": 1.5})
        self.assertIsNone(cleaned["a"])
        self.assertIsNone(cleaned["b"])
        self.assertEqual(cleaned["c"], 1.5)
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "demo.json"
            self.assertTrue(atomic_write_json(p, {"x": float("nan"), "ok": True}))
            self.assertIn("null", p.read_text(encoding="utf-8"))


class TestFactorLabCrossSectionalIsolation(unittest.TestCase):
    def test_panel_winsorize_and_standardize_per_date_no_leakage(self) -> None:
        idx = pd.MultiIndex.from_arrays(
            [[0, 0, 0, 1, 1, 1], ["a", "b", "c", "a", "b", "c"]],
            names=["date", "symbol"],
        )
        # 第 0 期数值在 [1, 2, 3]，第 1 期整体放大 1000 倍，互不泄露
        s = pd.Series([1.0, 2.0, 3.0, 1000.0, 2000.0, 3000.0], index=idx)
        z = standardize(s)
        self.assertAlmostEqual(float(z.loc[(0, "a")]), -1.0, places=6)
        self.assertAlmostEqual(float(z.loc[(0, "b")]), 0.0, places=6)
        self.assertAlmostEqual(float(z.loc[(1, "c")]), 1.0, places=6)
        w = winsorize(s, method="mad", mad_k=3.0)
        self.assertAlmostEqual(float(w.loc[(0, "c")]), 3.0, places=6)


class TestRealtimeLhbCloseSell(unittest.TestCase):
    def test_lhb_t2_close_sell_executes_and_respects_t1_and_limit_down(self) -> None:
        now = datetime(2026, 12, 25, 14, 58, 0, tzinfo=CN_TZ)
        state = new_state(now)
        acc = state["accounts"]["lhb_elite"]
        acc["cash"] = 600_000.0
        acc["positions"] = {
            "000001": {
                "code": "000001",
                "name": "平安银行",
                "shares": 1000,
                "available_shares": 1000,
                "cost_price": 10.0,
                "entry_date": "2026-12-24",
                "signal_date": "2026-12-23",
            },
            # 今日新买入（T+1 不可卖）
            "000002": {
                "code": "000002",
                "name": "万科A",
                "shares": 1000,
                "available_shares": 0,
                "cost_price": 8.0,
                "entry_date": "2026-12-25",
                "signal_date": "2026-12-24",
            },
            # 昨日买入但今日跌停封死（应顺延）
            "600000": {
                "code": "600000",
                "name": "浦发银行",
                "shares": 1000,
                "available_shares": 1000,
                "cost_price": 10.0,
                "entry_date": "2026-12-24",
                "signal_date": "2026-12-23",
            },
        }
        quotes = {
            "sz000001": {"quote_date": "2026-12-25", "price": 10.50, "volume": 100000, "limit_down": 9.00, "name": "平安银行"},
            "sz000002": {"quote_date": "2026-12-25", "price": 8.20, "volume": 100000, "limit_down": 7.20, "name": "万科A"},
            "sh600000": {"quote_date": "2026-12-25", "price": 9.00, "volume": 100000, "limit_down": 9.00, "name": "浦发银行"},
        }
        sold = execute_lhb_close_sells(state, quotes, "2026-12-25", now)
        self.assertEqual(len(sold), 1)
        self.assertEqual(sold[0]["code"], "000001")
        self.assertNotIn("000001", acc["positions"])
        self.assertIn("000002", acc["positions"])
        self.assertIn("600000", acc["positions"])
        # 幂等：重复调用不会再卖
        self.assertEqual(execute_lhb_close_sells(state, quotes, "2026-12-25", now), [])


if __name__ == "__main__":
    unittest.main()
