from __future__ import annotations

import json
import math
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from stock_research.strategies.portfolio_lab import (
    PreparedMarket,
    PortfolioConfig,
    Series,
    StrategySpec,
    _max_lots_for_budget,
    buy_fee,
    candidate_specs,
    pick_best,
    run_optimization,
    simulate,
    write_portfolio_lab_export,
)


def _business_dates(n: int, start: date = date(2022, 1, 4)) -> list[str]:
    out: list[str] = []
    d = start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def _constant_market(n_symbols: int = 4, n_days: int = 260, price: float = 10.0) -> PreparedMarket:
    dates = _business_dates(n_days)
    symbols = [f"60000{i}" for i in range(n_symbols)]
    series = {}
    for sym in symbols:
        open_ = [price] * n_days
        high = [price * 1.01] * n_days
        low = [price * 0.99] * n_days
        close = [price] * n_days
        prev = [float("nan")] + [price] * (n_days - 1)
        atr = [float("nan")] * 14 + [2.0] * (n_days - 14)
        ma = {m: [float("nan")] * 199 + [price] * (n_days - 199) for m in (60, 120, 200)}
        series[sym] = Series(dates, open_, high, low, close, prev, atr, ma, list(range(n_days)))
    return PreparedMarket(symbols=symbols, calendar=dates, series=series, default_start=200, end=n_days, names={s: s for s in symbols})


def _sawtooth_market(n_days: int = 42) -> PreparedMarket:
    """单标的先涨后跌再涨的日线，用于验证做T触发、现金不为负与无同日先高后低假设。"""
    dates = _business_dates(n_days)
    open_: list[float] = []
    high: list[float] = []
    low: list[float] = []
    close: list[float] = []
    # day5 建仓后：day6 冲高卖、day8 回落买、day10 再冲高卖、day12 再买回
    path = [10.0] * n_days
    overrides = {
        6: (10.10, 10.30, 10.05, 10.20),
        7: (10.20, 10.22, 10.15, 10.18),
        8: (10.00, 10.02, 9.80, 9.85),
        9: (9.85, 9.95, 9.80, 9.90),
        10: (9.95, 10.20, 9.90, 10.10),
        11: (10.10, 10.12, 9.95, 10.00),
        12: (9.90, 9.95, 9.60, 9.65),
    }
    for i in range(n_days):
        if i in overrides:
            o, h, l, c = overrides[i]
        else:
            px = path[i]
            o, h, l, c = px, px * 1.005, px * 0.995, px
        open_.append(o)
        high.append(h)
        low.append(l)
        close.append(c)
    prev = [float("nan")] + close[:-1]
    atr = [2.0] * n_days
    ma = {m: [float("nan")] * n_days for m in (60, 120, 200)}
    s = Series(dates, open_, high, low, close, prev, atr, ma, list(range(n_days)))
    return PreparedMarket(symbols=["600519"], calendar=dates, series={"600519": s}, default_start=5, end=n_days, names={"600519": "贵州茅台"})


class PortfolioLabEngineTests(unittest.TestCase):
    def test_max_lots_includes_fees(self) -> None:
        price = 100.0
        lots = _max_lots_for_budget(1_000_000.0, price, "buy")
        amount = lots * 100 * price
        self.assertLessEqual(amount + buy_fee(amount), 1_000_000.0 + 1e-6)
        self.assertGreater((lots + 1) * 100 * price + buy_fee((lots + 1) * 100 * price), 1_000_000.0)

    def test_buyhold_cap_and_cash(self) -> None:
        market = _constant_market(4, 260)
        cfg = PortfolioConfig(["600000", "600001", "600002", "600003"], 30_000_000, 20)
        out = simulate(market, cfg, StrategySpec(kind="buyhold"))
        buys = [t for t in out["trades"] if t["side"] == "buy"]
        self.assertEqual(len(buys), 4)
        for t in buys:
            self.assertLessEqual(t["amount"] + t["fee"], 6_000_000.0 + 0.01)
            self.assertLessEqual(t["price"], 10.01)
        self.assertAlmostEqual(out["metrics"]["trades"], 4)
        self.assertGreater(out["cash"], 6_000_000)
        self.assertLess(out["cash"], 6_010_000)
        self.assertLess(out["metrics"]["totalReturnPct"], 0)
        self.assertEqual(out["metrics"]["roundTrips"], 0)

    def test_dca_four_tranches_spaced_twenty_days(self) -> None:
        market = _constant_market(4, 300)
        cfg = PortfolioConfig(["600000", "600001", "600002", "600003"], 30_000_000, 20)
        out = simulate(market, cfg, StrategySpec(kind="dca", tranches=4))
        buys = [t for t in out["trades"] if t["side"] == "buy"]
        self.assertEqual(len(buys), 16)
        first = [t for t in buys if t["symbol"] == "600000"]
        self.assertEqual([t["d"] for t in first], [market.calendar[200 + i * 20] for i in range(4)])
        for t in buys:
            self.assertLessEqual(t["amount"] + t["fee"], 1_500_000.0 + 0.01)

    def test_grid_t_roundtrip_and_no_negative_cash(self) -> None:
        market = _sawtooth_market()
        cfg = PortfolioConfig(["600519"], 30_000_000, 20)
        spec = StrategySpec(kind="grid_t", trend_ma=0, core_ratio=0.7, grid_k=0.8, min_gap_pct=0.5)
        out = simulate(market, cfg, spec)
        self.assertGreaterEqual(out["metrics"]["roundTrips"], 1)
        self.assertGreater(out["metrics"]["tPnl"], 0)
        self.assertGreaterEqual(out["cash"], 0)
        sells = [t for t in out["trades"] if t["side"] == "sell"]
        buys = [t for t in out["trades"] if t["side"] == "buy"]
        self.assertEqual(sells[0]["qty"] % 100, 0)
        self.assertEqual(sells[0]["reason"], "做T卖出（卫星仓）")
        self.assertIn("做T买回", buys[-1]["reason"])
        self.assertEqual(sells[0]["qty"], buys[-1]["qty"])
        entry_qty = buys[0]["qty"]
        sat_qty = sells[0]["qty"]
        core_qty = entry_qty - sat_qty
        self.assertGreater(sat_qty, 0)
        self.assertGreater(core_qty, 0)
        # 每轮做T只买卖卫星仓，底仓始终保留，最终持仓只能是底仓或底仓+卫星仓
        self.assertTrue(all(t["qty"] == sat_qty for t in sells))
        self.assertTrue(all(t["qty"] == sat_qty for t in buys[1:]))
        self.assertIn(out["shares"]["600519"], (core_qty, entry_qty))
        # 卖出后未回落到目标价时不会买回（day7 低价不足）
        first_buyback = next(t for t in buys[1:] if "做T买回" in t["reason"])
        self.assertEqual(first_buyback["d"], market.calendar[8])
        # 只做核心仓位（100%）时不做T
        core_only = simulate(market, cfg, StrategySpec(kind="grid_t", trend_ma=0, core_ratio=1.0, grid_k=0.8, min_gap_pct=0.5))
        self.assertEqual(core_only["metrics"]["roundTrips"], 0)
        self.assertEqual(len([t for t in core_only["trades"] if t["side"] == "sell"]), 0)

    def test_trend_filter_blocks_entry_when_below_ma(self) -> None:
        market = _sawtooth_market()
        # MA60 全为 NaN -> trend_on 返回 False，不会建仓也不会交易
        cfg = PortfolioConfig(["600519"], 30_000_000, 20)
        out = simulate(market, cfg, StrategySpec(kind="grid_t", trend_ma=60, core_ratio=0.7))
        self.assertEqual(out["metrics"]["trades"], 0)
        self.assertAlmostEqual(out["cash"], 30_000_000.0)
        self.assertEqual(out["shares"]["600519"], 0)

    def test_candidate_grid_and_objective(self) -> None:
        specs = candidate_specs()
        self.assertEqual(len(specs), 50)
        self.assertEqual(len({s.id for s in specs}), 50)
        cands = [
            {"id": "a", "full": {"cagrPct": 5, "sharpe": 1.0, "calmar": 0.5, "maxDrawdownPct": -10}},
            {"id": "b", "full": {"cagrPct": 8, "sharpe": 0.4, "calmar": 0.9, "maxDrawdownPct": -8}},
        ]
        self.assertEqual(pick_best(cands, "cagr")["id"], "b")
        self.assertEqual(pick_best(cands, "sharpe")["id"], "a")
        self.assertEqual(pick_best(cands, "calmar")["id"], "b")
        self.assertEqual(pick_best(cands, "mdd")["id"], "b")

    def test_run_optimization_shape(self) -> None:
        market = _constant_market(2, 260)
        cfg = PortfolioConfig(["600000", "600001"], 10_000_000, 50)
        res = run_optimization(market, cfg, objective="cagr")
        self.assertEqual(len(res["candidates"]), 50)
        for key in ("start", "end", "split"):
            self.assertTrue(res["dates"][key])
        self.assertEqual(res["best"]["id"], pick_best(res["candidates"], "cagr")["id"])
        self.assertIn("baseline", res)
        self.assertLessEqual(len(res["equity"]), 180)
        self.assertLessEqual(len(res["trades"]), 120)
        for item in res["allocation"]:
            self.assertAlmostEqual(item["targetWeightPct"], 50.0)
            self.assertEqual(item["targetAmount"], 5_000_000.0)

    def test_export_fallback_without_bars(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "docs" / "data" / "portfolio-lab.json"
            out.parent.mkdir(parents=True)
            existing = {"schemaVersion": 1, "universe": [{"symbol": "600519"}], "universeCount": 1}
            out.write_text(json.dumps(existing), encoding="utf-8")
            result = write_portfolio_lab_export(root)
            self.assertEqual(result, out)
            self.assertEqual(json.loads(out.read_text(encoding="utf-8")), existing)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = write_portfolio_lab_export(root)
            payload = json.loads(result.read_text(encoding="utf-8"))
            self.assertEqual(payload["universeCount"], 0)
            self.assertEqual(payload["defaults"]["totalCapital"], 30_000_000.0)

    def test_export_rejects_missing_adjust_basis_and_source(self) -> None:
        import pandas as pd

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ms_dir = root / "backtest" / "market_store"
            ms_dir.mkdir(parents=True)
            df = pd.DataFrame(
                [
                    {
                        "symbol": "600104",
                        "trade_date": "2024-12-31",
                        "open": 14.0,
                        "high": 14.2,
                        "low": 13.9,
                        "close": 14.14,
                    }
                ]
            )
            df.to_parquet(ms_dir / "bars.parquet", index=False)
            with self.assertRaises(ValueError):
                write_portfolio_lab_export(root)

            df_null = df.copy()
            df_null["source"] = None
            df_null["adjust_basis"] = None
            df_null.to_parquet(ms_dir / "bars.parquet", index=False)
            with self.assertRaises(ValueError):
                write_portfolio_lab_export(root)

    def test_exported_600104_cross_year_continuity(self) -> None:
        import gzip

        repo_root = Path(__file__).resolve().parents[1]
        shard = repo_root / "docs" / "data" / "portfolio-lab-history" / "600104.json.gz"
        if not shard.exists():
            self.skipTest("600104 shard not present")
        data = json.loads(gzip.decompress(shard.read_bytes()).decode("utf-8"))
        self.assertIn(data.get("adjustBasis"), ("qfq", "dual"))
        self.assertTrue(data.get("source"))
        self.assertTrue(data.get("adjustRefDate"))
        rows = data["rows"]
        dates = [r[0] for r in rows]
        self.assertEqual(dates, sorted(set(dates)))
        by_d = {r[0]: r for r in rows}
        ret_pct = (by_d[20250102][4] / by_d[20241231][4] - 1.0) * 100.0
        self.assertAlmostEqual(ret_pct, -8.33, delta=0.15)
        if data.get("fmt") == "gz-json-v3":
            self.assertTrue(data.get("hasRaw"))
            self.assertEqual(len(rows[0]), 11)
            self.assertAlmostEqual(by_d[20241231][9], 20.76, delta=0.02)
            self.assertAlmostEqual(by_d[20250102][9], 19.03, delta=0.02)
            self.assertGreater(by_d[20250102][5], 0)


if __name__ == "__main__":
    unittest.main()