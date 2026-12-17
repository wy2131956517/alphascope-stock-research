"""MarketStore 与数据质量报告单元测试（标准库 unittest，无网络、无随机性）。

运行：
    .venv\\Scripts\\python.exe -m unittest discover -s tests -v
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from stock_research.repositories.market_store import (  # noqa: E402
    BARS_COLUMNS,
    MarketStore,
    merge_sources,
    normalize_bars,
    infer_market,
)
from stock_research.research.data_quality import build_report, format_summary  # noqa: E402


def _make_frame() -> pd.DataFrame:
    """构造 2 只标的 × 10 个交易日 + 1 条重复行的内存行情。"""
    dates = pd.bdate_range("2026-01-05", periods=10).strftime("%Y-%m-%d")
    rows: list[dict] = []
    for sym in ("600000", "000001"):
        for i, d in enumerate(dates):
            close = round(10.0 + i * 0.1, 3)
            rows.append(
                {
                    "symbol": sym,
                    "date": d,
                    "open": round(close - 0.05, 3),
                    "high": round(close + 0.1, 3),
                    "low": round(close - 0.1, 3),
                    "close": close,
                    "volume": 0 if (sym == "000001" and i == 3) else 100_000,
                    "amount": round(close * 100_000, 2),
                }
            )
    # 追加一条同代码同日期的重复行，用于校验重复行统计
    rows.append(dict(rows[-1]))
    return pd.DataFrame(rows)


def _source_frames() -> dict[str, pd.DataFrame]:
    """构造多源帧：长历史（主）/ 短历史 / 龙虎榜 / 新浪前复权。"""
    kline_long = normalize_bars(
        pd.DataFrame(
            [
                {"symbol": "600000", "date": "2026-01-05", "close": 10.0,
                 "open": 10.0, "high": 10.1, "low": 9.9, "volume": 100_000},
                {"symbol": "600000", "date": "2026-01-06", "close": 10.1,
                 "open": 10.1, "high": 10.2, "low": 10.0, "volume": 100_000},
                {"symbol": "600000", "date": "2026-01-07", "close": 10.2,
                 "open": 10.2, "high": 10.3, "low": 10.1, "volume": 100_000},
            ]
        ),
        source="kline_long",
        adjust_basis="qfq",
    )
    paper_kline = normalize_bars(
        pd.DataFrame(
            [
                {"symbol": "600000", "date": "2026-01-06", "close": 10.99,
                 "open": 10.9, "high": 11.0, "low": 10.8, "volume": 90_000},
                {"symbol": "000001", "date": "2026-01-05", "close": 9.0,
                 "open": 9.0, "high": 9.1, "low": 8.9, "volume": 50_000},
            ]
        ),
        source="paper_kline",
        adjust_basis="qfq",
    )
    lhb_kline = normalize_bars(
        pd.DataFrame(
            [
                {"symbol": "600000", "date": "2026-01-07", "close": 10.2,
                 "open": 10.2, "high": 10.3, "low": 10.1, "amount": 1_020_000},
                {"symbol": "000002", "date": "2026-01-05", "close": 8.0,
                 "open": 8.0, "high": 8.1, "low": 7.9, "amount": 800_000},
            ]
        ),
        source="lhb_kline",
        adjust_basis="none",
    )
    sina = normalize_bars(
        pd.DataFrame(
            [
                {"symbol": "600000", "date": "2026-01-05", "close": 10.0,
                 "open": 10.0, "high": 10.1, "low": 9.9,
                 "volume": 200_000, "amount": 1_000_000},
                {"symbol": "000001", "date": "2026-01-05", "close": 9.0,
                 "open": 9.0, "high": 9.1, "low": 8.9,
                 "volume": 100_000, "amount": 900_000},
                {"symbol": "000002", "date": "2026-01-05", "close": 8.0,
                 "open": 8.0, "high": 8.1, "low": 7.9,
                 "volume": 300_000, "amount": 810_000},
            ]
        ),
        source="sina_long_kline",
        adjust_basis="qfq",
    )
    return {
        "kline_long": kline_long,
        "paper_kline": paper_kline,
        "lhb_kline": lhb_kline,
        "sina_long_kline": sina,
    }


class TestMarketStore(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        self.store = MarketStore.bootstrap_from_dataframe(
            _make_frame(),
            parquet_dir=self.tmp_dir / "market_store",
            duckdb_path=self.tmp_dir / "market_store" / "bars.duckdb",
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_schema_columns(self) -> None:
        bars = self.store.load_bars()
        self.assertEqual(list(bars.columns), BARS_COLUMNS)
        # 20 条正常记录 + 1 条重复行
        self.assertEqual(len(bars), 21)

    def test_market_inference(self) -> None:
        self.assertEqual(infer_market("600000"), "sh")
        self.assertEqual(infer_market("000001"), "sz")
        self.assertEqual(infer_market("300012"), "sz")
        self.assertEqual(infer_market("920002"), "bj")
        self.assertEqual(infer_market("830799"), "bj")
        bars = self.store.load_bars()
        self.assertEqual(set(bars["market"].unique()), {"sh", "sz"})

    def test_filter_by_symbol(self) -> None:
        bars = self.store.load_bars(symbols=["600000"])
        self.assertTrue((bars["symbol"] == "600000").all())
        self.assertEqual(bars["symbol"].nunique(), 1)

    def test_filter_by_date_range(self) -> None:
        bars = self.store.load_bars(start="2026-01-09", end="2026-01-13")
        self.assertTrue((bars["trade_date"] >= "2026-01-09").all())
        self.assertTrue((bars["trade_date"] <= "2026-01-13").all())
        self.assertIn("2026-01-09", set(bars["trade_date"]))

    def test_latest_date(self) -> None:
        latest = self.store.latest_date()
        self.assertEqual(latest, "2026-01-16")

    def test_normalize_accepts_dict(self) -> None:
        raw = {
            "600000": [
                {"date": "2026-01-05", "open": 10.0, "close": 10.2,
                 "high": 10.3, "low": 9.9, "volume": 5000}
            ]
        }
        df = normalize_bars(raw)
        self.assertEqual(list(df.columns), BARS_COLUMNS)
        self.assertEqual(df.loc[0, "symbol"], "600000")
        self.assertTrue(pd.isna(df.loc[0, "amount"]))

    def test_empty_warehouse(self) -> None:
        empty_store = MarketStore(parquet_dir=self.tmp_dir / "empty")
        self.assertEqual(empty_store.load_bars().shape[0], 0)
        self.assertIsNone(empty_store.latest_date())


class TestMultiSourceMerge(unittest.TestCase):
    def setUp(self) -> None:
        self.frames = _source_frames()
        self.merged = merge_sources(self.frames)

    def test_priority_keeps_main_row(self) -> None:
        # 600000 2026-01-06：短历史 10.99 被丢弃，保留长历史 10.10
        row = self.merged[
            (self.merged["symbol"] == "600000")
            & (self.merged["trade_date"] == "2026-01-06")
        ].iloc[0]
        self.assertEqual(row["source"], "kline_long")
        self.assertAlmostEqual(row["close"], 10.10)
        self.assertEqual(row["adjust_basis"], "qfq")

    def test_volume_amount_fill_and_null(self) -> None:
        by_key = {
            (r["symbol"], r["trade_date"]): r for _, r in self.merged.iterrows()
        }
        # 主行有 amount：600000 d1 由新浪补 amount
        r1 = by_key[("600000", "2026-01-05")]
        self.assertAlmostEqual(r1["amount"], 1_000_000)
        self.assertEqual(r1["amount_source"], "sina_long_kline")
        # 补不到 amount：保持 NULL，amount_source 为 None
        r2 = by_key[("600000", "2026-01-06")]
        self.assertTrue(pd.isna(r2["amount"]))
        self.assertIsNone(r2["amount_source"])
        # lhb 主行 amount 保留；volume 从新浪补全
        r3 = by_key[("000002", "2026-01-05")]
        self.assertAlmostEqual(r3["amount"], 800_000)
        self.assertEqual(r3["amount_source"], "lhb_kline")
        self.assertAlmostEqual(r3["volume"], 300_000)
        self.assertEqual(r3["adjust_basis"], "none")

    def test_load_bars_filter_basis_and_source(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = MarketStore.bootstrap_from_dataframe(
                self.merged, parquet_dir=Path(tmp) / "ms",
                duckdb_path=Path(tmp) / "ms" / "bars.duckdb",
            )
            none_bars = store.load_bars(adjust_basis=["none"])
            self.assertEqual(set(none_bars["symbol"]), {"000002"})
            lhb_bars = store.load_bars(source=["lhb_kline"])
            self.assertEqual(set(lhb_bars["symbol"]), {"000002"})

    def test_merge_empty(self) -> None:
        out = merge_sources({})
        self.assertEqual(list(out.columns), BARS_COLUMNS)
        self.assertEqual(len(out), 0)


class TestDataQualityReport(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        self.store = MarketStore.bootstrap_from_dataframe(
            _make_frame(),
            parquet_dir=self.tmp_dir / "market_store",
            duckdb_path=self.tmp_dir / "market_store" / "bars.duckdb",
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_report_fields(self) -> None:
        report = build_report(self.store)
        required = {
            "symbol_count", "date_min", "date_max", "total_rows",
            "duplicate_rows", "missing_trading_dates", "volume",
            "amount", "sources", "extreme_returns", "annual_coverage",
        }
        self.assertTrue(required.issubset(report.keys()))
        self.assertEqual(report["symbol_count"], 2)
        self.assertEqual(report["total_rows"], 21)
        self.assertEqual(report["duplicate_rows"], 1)
        # 一只标的的第 4 个交易日成交量为 0
        self.assertEqual(report["volume"]["zero_rows"], 1)
        self.assertIsNotNone(report["volume"]["zero_ratio"])
        # 成交额覆盖与分源统计
        self.assertIn("coverage", report["amount"])
        self.assertIn("source_distribution", report["amount"])
        self.assertGreaterEqual(len(report["sources"]), 1)
        # 极端收益分层与明细
        self.assertIn("by_basis", report["extreme_returns"])
        self.assertIn("other_extreme", report["extreme_returns"])
        self.assertGreaterEqual(len(report["annual_coverage"]), 1)
        annual = report["annual_coverage"][0]
        for key in ("year", "rows", "symbols", "trading_days", "coverage"):
            self.assertIn(key, annual)

    def test_summary_text(self) -> None:
        report = build_report(self.store)
        summary = format_summary(report)
        self.assertIn("标的数", summary)
        self.assertIn("缺失交易日估算", summary)
        self.assertIn("极端涨跌幅", summary)
        self.assertIn("成交额覆盖", summary)


if __name__ == "__main__":
    unittest.main()
