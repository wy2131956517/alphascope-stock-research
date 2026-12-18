"""盘中模拟实盘（量化交易台）数据契约与账户历史回归测试。"""

from __future__ import annotations

import sys
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from stock_research.reporting.realtime_paper_site import _aggregate_positions, _boot_payload  # noqa: E402
from stock_research.strategies.realtime_paper import (  # noqa: E402
    _close_day_record,
    _record_account_history,
    _strategy_meta,
    new_state,
)

CN_TZ = ZoneInfo("Asia/Shanghai")


class TestRealtimePaperContract(unittest.TestCase):
    def test_strategy_meta_carries_group_and_rules(self) -> None:
        metas = _strategy_meta()
        self.assertEqual(len(metas), 34)
        for meta in metas:
            self.assertTrue(meta.get("name"))
            self.assertTrue(meta.get("group"), meta["id"])
            self.assertIn("rule", meta)
        groups = {m["group"] for m in metas}
        self.assertGreaterEqual(len(groups), 4)
        self.assertIn("核心量化策略", groups)

    def test_new_state_accounts_have_meta_and_history(self) -> None:
        state = new_state(datetime(2026, 12, 18, 9, 0, tzinfo=CN_TZ))
        self.assertEqual(len(state["accounts"]), 34)
        for sid, acc in state["accounts"].items():
            self.assertTrue(acc.get("group"), sid)
            self.assertIsInstance(acc.get("equity_history"), list)
            self.assertEqual(acc.get("initial"), 1_000_000.0)

    def test_account_history_recorded_on_close(self) -> None:
        state = new_state(datetime(2026, 12, 18, 15, 5, tzinfo=CN_TZ))
        state["session_date"] = "2026-12-18"
        state["day"] = {"date": "2026-12-18", "day_start_equity": 34_000_000.0, "intraday": []}
        for acc in state["accounts"].values():
            acc["cash"] = 900_000.0
            acc["market_value"] = 120_000.0
            acc["equity"] = 1_020_000.0
        _close_day_record(state, "2026-12-18", 34_680_000.0, [])
        for sid, acc in state["accounts"].items():
            hist = acc["equity_history"]
            self.assertTrue(any(h["date"] == "2026-12-18" for h in hist), sid)
            rec = next(h for h in hist if h["date"] == "2026-12-18")
            self.assertEqual(rec["equity"], 1_020_000.0)
            self.assertEqual(rec["cash"], 900_000.0)
            self.assertEqual(rec["market_value"], 120_000.0)
        self.assertTrue(state["day"]["closed"])
        self.assertEqual(len(state["daily_history"]), 1)
        # 幂等：同一日期重复记录不产生重复点
        _record_account_history(state, "2026-12-18")
        for acc in state["accounts"].values():
            dates = [h["date"] for h in acc["equity_history"]]
            self.assertEqual(dates.count("2026-12-18"), 1)

    def test_boot_payload_exposes_account_meta_history_trades_and_orders(self) -> None:
        state = new_state(datetime(2026, 12, 18, 10, 0, tzinfo=CN_TZ))
        sid = "short_momentum"
        acc = state["accounts"][sid]
        acc["cash"] = 750_000.0
        acc["positions"] = {
            "600519": {
                "code": "600519",
                "tencent_code": "sh600519",
                "name": "贵州茅台",
                "shares": 100,
                "available_shares": 0,
                "cost_price": 1500.0,
                "last_price": 1510.0,
                "prev_close": 1490.0,
            }
        }
        acc["equity"] = 901_000.0
        acc["market_value"] = 151_000.0
        acc["equity_history"] = [
            {"date": "2026-12-17", "equity": 900_000.0, "cash": 750_000.0, "market_value": 150_000.0, "positions": 1}
        ]
        state["session_date"] = "2026-12-18"
        state["day"] = {"date": "2026-12-18", "day_start_equity": 30_600_000.0, "intraday": [], "closed": False}
        state["orders"] = [
            {
                "order_id": "x1",
                "date": "2026-12-18",
                "time": "09:35:00",
                "signal_date": "2026-12-17",
                "strategy_id": sid,
                "strategy_name": "短线动量",
                "side": "BUY",
                "code": "600519",
                "name": "贵州茅台",
                "status": "FILLED",
                "fill_price": 1510.0,
                "fill_shares": 100,
                "amount": 151_000.0,
                "fee": 38.0,
                "order_amount": 151_000.0,
                "price_basis": "今日开盘价",
                "reason": "调仓买入",
            }
        ]
        state["trades"] = [
            {
                "trade_id": "x1",
                "date": "2026-12-18",
                "time": "09:35:00",
                "signal_date": "2026-12-17",
                "strategy_id": sid,
                "strategy_name": "短线动量",
                "side": "BUY",
                "code": "600519",
                "name": "贵州茅台",
                "price": 1510.0,
                "shares": 100,
                "amount": 151_000.0,
                "fee": 38.0,
                "reason": "调仓买入",
            }
        ]
        payload = _boot_payload(state, _aggregate_positions(state))
        self.assertEqual(payload["schema_version"], 2)
        out = payload["accounts"][sid]
        self.assertEqual(out["group"], acc["group"])
        self.assertTrue(out["rule"])
        self.assertEqual(out["history"][0]["date"], "2026-12-17")
        self.assertEqual(out["orders_today"], 1)
        self.assertEqual(out["trades_today"], 1)
        self.assertEqual(len(payload["orders"]), 1)
        self.assertEqual(payload["orders"][0]["signal_date"], "2026-12-17")
        self.assertEqual(payload["orders"][0]["price_basis"], "今日开盘价")
        self.assertEqual(len(payload["trades"]), 1)
        self.assertEqual(payload["trades"][0]["sid"], sid)
        self.assertIn("config", payload)
        self.assertEqual(len(payload["aggregate"]), 1)
        self.assertEqual(payload["aggregate"][0]["tencent_code"], "sh600519")

    def test_boot_payload_exposes_per_strategy_backtest_and_benchmark(self) -> None:
        state = new_state(datetime(2026, 12, 18, 10, 0, tzinfo=CN_TZ))
        payload = _boot_payload(state, _aggregate_positions(state))
        # 有历史回测的策略：带独立指标与净值曲线，不与其它策略合并
        with_bt = [a for a in payload["accounts"].values() if a["backtest"].get("available")]
        self.assertGreater(len(with_bt), 0)
        for acc in with_bt:
            bt = acc["backtest"]
            for key in ("total_ret", "ann_ret", "max_dd", "sharpe", "win_rate", "curve"):
                self.assertIn(key, bt)
            self.assertGreater(len(bt["curve"]), 10)
            self.assertEqual(len(bt["curve"][0]), 2)
            self.assertRegex(bt["curve"][0][0], r"^\d{4}-\d{2}-\d{2}$")
            self.assertGreater(bt["curve"][0][1], 0)
        # 无历史回测的策略明确标记 unavailable 且曲线为空
        no_bt = [a for a in payload["accounts"].values() if not a["backtest"].get("available")]
        self.assertGreater(len(no_bt), 0)
        for acc in no_bt:
            self.assertEqual(acc["backtest"]["curve"], [])
        # 基准与窗口信息供前端做超额对比
        self.assertIn("benchmark_backtest", payload)
        self.assertIn("metrics", payload["benchmark_backtest"])
        self.assertIn("curve", payload["benchmark_backtest"])
        self.assertIn("start", payload.get("backtest_window") or {})
        self.assertTrue(payload.get("backtest_asof"))


if __name__ == "__main__":
    unittest.main()