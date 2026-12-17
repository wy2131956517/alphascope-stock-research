"""复权模块单元测试：手算验证 qfq/hfq 数值、检测判定与报告结构。

运行：
    .venv\\Scripts\\python.exe -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from stock_research.repositories.market_store import MarketStore  # noqa: E402
from stock_research.research.price_adjust import (  # noqa: E402
    DividendEvent,
    adjust_prices,
    build_adjustment_report,
    detect_adjustment_status,
    load_dividend_history,
)


def _frame(closes: list[float], dates: list[str]) -> pd.DataFrame:
    rows = []
    for d, c in zip(dates, closes):
        rows.append(
            {
                "symbol": "600000",
                "trade_date": d,
                "open": c,
                "high": c + 0.1,
                "low": c - 0.1,
                "close": c,
                "volume": 10_000,
                "amount": c * 10_000,
            }
        )
    return pd.DataFrame(rows)


DATES = ["2026-06-10", "2026-06-11", "2026-06-12"]
DIVIDENDS = {"600000": [DividendEvent("2026-06-11", 0.2)]}


class TestAdjustPrices(unittest.TestCase):
    def test_qfq_hand_computed(self) -> None:
        # prev_close=10.0, dps=0.2 → f=0.98；除权日前一日价格乘 0.98
        df = _frame([10.0, 9.6, 9.8], DATES)
        out = adjust_prices(df, DIVIDENDS, mode="qfq")
        expected = [9.80, 9.60, 9.80]
        for got, exp in zip(out["close"].tolist(), expected):
            self.assertAlmostEqual(got, exp, places=4)
        # volume / amount 不调整
        self.assertAlmostEqual(out["volume"].iloc[0], 10_000)

    def test_hfq_hand_computed(self) -> None:
        df = _frame([10.0, 9.6, 9.8], DATES)
        out = adjust_prices(df, DIVIDENDS, mode="hfq")
        expected = [10.0, 9.6 / 0.98, 9.8 / 0.98]
        for got, exp in zip(out["close"].tolist(), expected):
            self.assertAlmostEqual(got, exp, places=4)

    def test_multiple_events_cumulative(self) -> None:
        # 第二次分红：prev_close=9.6, dps=0.1 → f2=1-0.1/9.6
        dividends = {
            "600000": [
                DividendEvent("2026-06-11", 0.2),
                DividendEvent("2026-06-12", 0.1),
            ]
        }
        df = _frame([10.0, 9.6, 9.8], DATES)
        out = adjust_prices(df, dividends, mode="qfq")
        f1 = 1 - 0.2 / 10.0
        f2 = 1 - 0.1 / 9.6
        expected = [10.0 * f1 * f2, 9.6 * f2, 9.8]
        for got, exp in zip(out["close"].tolist(), expected):
            self.assertAlmostEqual(got, exp, places=4)

    def test_missing_prev_close_skipped(self) -> None:
        # 除权日为第一个交易日：无 prev_close，事件跳过，价格不变
        dividends = {"600000": [DividendEvent("2026-06-10", 0.2)]}
        df = _frame([10.0, 9.6, 9.8], DATES)
        out, meta = adjust_prices(df, dividends, mode="qfq", return_meta=True)
        self.assertEqual(len(meta["skipped"]), 1)
        self.assertAlmostEqual(out["close"].iloc[0], 10.0)

    def test_input_not_mutated(self) -> None:
        df = _frame([10.0, 9.6, 9.8], DATES)
        closes_before = df["close"].tolist()
        adjust_prices(df, DIVIDENDS, mode="qfq")
        self.assertEqual(df["close"].tolist(), closes_before)


class TestDetectStatus(unittest.TestCase):
    def test_unadjusted_heuristic(self) -> None:
        # 无参考序列：除权日收盘 9.8（每股派 0.2 / 前收 10.0），收益 -2% ≈ 理论跌幅，
        # 退回启发式判 unadjusted
        df = _frame([10.0, 9.8, 9.9], DATES)
        result = detect_adjustment_status(df, DIVIDENDS)
        self.assertEqual(result["counts"]["unadjusted"], 1)
        self.assertEqual(result["counts"]["adjusted"], 0)
        detail = result["details"][0]
        self.assertEqual(detail["method"], "heuristic")
        self.assertAlmostEqual(detail["ret"], -0.02, places=4)
        self.assertAlmostEqual(detail["expected_unadjusted"], -0.02, places=4)

    def test_adjusted_heuristic(self) -> None:
        # 无参考：除权日不跌反涨 +1%，跳空已被抹平，判 adjusted
        df = _frame([10.0, 10.1, 10.2], DATES)
        result = detect_adjustment_status(df, DIVIDENDS)
        self.assertEqual(result["counts"]["adjusted"], 1)
        self.assertEqual(result["counts"]["unadjusted"], 0)
        self.assertEqual(result["details"][0]["method"], "heuristic")

    def test_unknown_when_date_missing(self) -> None:
        dividends = {"600000": [DividendEvent("2025-01-01", 0.2)]}
        df = _frame([10.0, 9.6, 9.8], DATES)
        result = detect_adjustment_status(df, dividends)
        self.assertEqual(result["counts"]["unknown"], 1)

    def test_cross_check_adjusted_no_false_positive(self) -> None:
        # 主源收益与新浪参考一致（除权日都跌 2%，前缀无跳空）→ 交叉确认 adjusted，不误报
        df = _frame([10.0, 9.8, 9.9], DATES)
        reference = {
            "600000": {
                "2026-06-10": 10.0,
                "2026-06-11": 9.8,
                "2026-06-12": 9.9,
            }
        }
        result = detect_adjustment_status(
            df, DIVIDENDS, reference_prices=reference
        )
        self.assertEqual(result["counts"]["adjusted"], 1)
        self.assertEqual(result["counts"]["unadjusted"], 0)
        detail = result["details"][0]
        self.assertEqual(detail["method"], "sina_cross_check")
        self.assertAlmostEqual(detail["ref_ret"], -0.02, places=4)

    def test_cross_check_unadjusted(self) -> None:
        # 主源有 ≈-dps/prev 跳空（-5%），参考源无跳空（+1%）→ 交叉校验判 unadjusted
        dividends = {"600000": [DividendEvent("2026-06-11", 0.5)]}
        df = _frame([10.0, 9.5, 9.7], DATES)
        reference = {
            "600000": {
                "2026-06-10": 10.0,
                "2026-06-11": 10.1,
                "2026-06-12": 10.2,
            }
        }
        result = detect_adjustment_status(
            df, dividends, reference_prices=reference
        )
        self.assertEqual(result["counts"]["unadjusted"], 1)
        self.assertEqual(result["counts"]["adjusted"], 0)
        detail = result["details"][0]
        self.assertEqual(detail["method"], "sina_cross_check")
        self.assertAlmostEqual(detail["ret"], -0.05, places=4)
        self.assertAlmostEqual(detail["expected_unadjusted"], -0.05, places=4)

    def test_cross_check_unknown_when_neither_matches(self) -> None:
        # 主源与参考源收益都不符理论跌幅，且彼此不一致 → unknown
        dividends = {"600000": [DividendEvent("2026-06-11", 0.5)]}
        df = _frame([10.0, 9.0, 9.2], DATES)  # -10%
        reference = {
            "600000": {
                "2026-06-10": 10.0,
                "2026-06-11": 10.3,
                "2026-06-12": 10.4,
            }
        }
        result = detect_adjustment_status(
            df, dividends, reference_prices=reference
        )
        self.assertEqual(result["counts"]["unknown"], 1)
        self.assertEqual(result["details"][0]["method"], "sina_cross_check")

    def test_load_dividend_history_filters_prog(self) -> None:
        payload = {
            "updated_at": "2026-12-17",
            "stocks": {
                "600000": {
                    "symbol": "600000",
                    "name": "测试",
                    "items": [
                        {"ex": "2026-06-11", "report": "2025-12-31",
                         "dps": 0.2, "prog": "实施分配"},
                        {"ex": "2026-06-12", "report": "2025-06-30",
                         "dps": 0.1, "prog": "股东大会否决"},
                    ],
                }
            },
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "dividend.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            history = load_dividend_history(path)
        self.assertEqual(len(history["600000"]), 1)
        self.assertAlmostEqual(history["600000"][0].dps, 0.2)


class TestAdjustmentReport(unittest.TestCase):
    def test_report_structure(self) -> None:
        df = _frame([10.0, 9.6, 9.8], DATES)
        payload = {
            "updated_at": "2026-12-17",
            "stocks": {
                "600000": {
                    "symbol": "600000",
                    "name": "测试",
                    "items": [
                        {"ex": "2026-06-11", "report": "2025-12-31",
                         "dps": 0.2, "prog": "实施分配"}
                    ],
                }
            },
        }
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            div_path = tmp_path / "dividend.json"
            div_path.write_text(json.dumps(payload), encoding="utf-8")
            store = MarketStore.bootstrap_from_dataframe(
                df, parquet_dir=tmp_path / "ms",
                duckdb_path=tmp_path / "ms" / "bars.duckdb",
            )
            report = build_adjustment_report(store, div_path, tmp_path / "report.json")

        for key in ("data_sources", "main_warehouse", "unadjusted_slice", "extreme_rows"):
            self.assertIn(key, report)
        main = report["main_warehouse"]
        self.assertIn("detect", main)
        sl = report["unadjusted_slice"]
        self.assertIn("extreme_before", sl)
        self.assertIn("extreme_after_qfq", sl)
        self.assertIsInstance(report["extreme_rows"], list)


if __name__ == "__main__":
    unittest.main()
