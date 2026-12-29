"""Self-Evolving 核心进化引擎确定性回归测试（借鉴 dummy_decider 基线锁定理念）。"""

from __future__ import annotations

import os
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

import numpy as np
import pandas as pd

from stock_research.strategies import evolution, paper_trading, realtime_paper


def _make_bars(closes: list[float], spread: float = 0.015, start: str = "2026-01-01") -> pd.DataFrame:
    dt0 = datetime.strptime(start, "%Y-%m-%d")
    rows = []
    for i, c in enumerate(closes):
        d = (dt0 + timedelta(days=i)).strftime("%Y-%m-%d")
        rows.append(
            {
                "trade_date": d,
                "open": round(c * (1.0 - spread * 0.2), 3),
                "high": round(c * (1.0 + spread), 3),
                "low": round(c * (1.0 - spread), 3),
                "close": round(c, 3),
            }
        )
    return pd.DataFrame(rows)


class TestEvolutionEngine(unittest.TestCase):
    def test_five_regimes_and_barbwire(self) -> None:
        # 极速上涨
        up_fast = _make_bars([10.0 * (1.012 ** i) for i in range(40)], spread=0.008)
        r_up = evolution.classify_market_regime(up_fast)
        self.assertEqual(r_up["cycle"], "极速上涨")
        self.assertFalse(r_up["is_barbwire"])

        # 极速下跌
        dn_fast = _make_bars([20.0 * (0.988 ** i) for i in range(40)], spread=0.008)
        r_dn = evolution.classify_market_regime(dn_fast)
        self.assertEqual(r_dn["cycle"], "极速下跌")
        self.assertFalse(r_dn["is_barbwire"])

        # 上涨通道（涨幅温和或波动略大）
        up_ch = _make_bars([10.0 * (1.004 ** i) for i in range(40)], spread=0.015)
        self.assertEqual(evolution.classify_market_regime(up_ch)["cycle"], "上涨通道")

        # 下跌通道
        dn_ch = _make_bars([10.0 * (0.996 ** i) for i in range(40)], spread=0.015)
        self.assertEqual(evolution.classify_market_regime(dn_ch)["cycle"], "下跌通道")

        # 震荡 + 铁丝网（极窄振幅）
        flat = _make_bars([10.0 + (0.04 if i % 2 == 0 else -0.04) for i in range(40)], spread=0.008)
        r_bw = evolution.classify_market_regime(flat)
        self.assertEqual(r_bw["cycle"], "震荡区间")
        self.assertTrue(r_bw["is_barbwire"])
        self.assertTrue(r_bw["skip_recommended"])

    def test_zero_lookahead_leakage(self) -> None:
        base_closes = [10.0 + 0.1 * i for i in range(30)]
        df_clean = _make_bars(base_closes)
        df_tampered = _make_bars(base_closes + [99.0, 1.0, 200.0, 0.5, 50.0])

        res_a = evolution.classify_market_regime(df_clean.iloc[:25])
        res_b = evolution.classify_market_regime(df_tampered.iloc[:25])
        self.assertEqual(res_a, res_b)

    def test_exit_plan_guardrails_and_tp_ordering(self) -> None:
        ep_ok = evolution.build_exit_plan(entry=10.0, stop_loss=9.2, atr14=0.4, target_price=13.5, market="A")
        self.assertTrue(ep_ok["ok"])
        self.assertTrue(ep_ok["gate_ok"])
        self.assertGreaterEqual(ep_ok["tp1_atr_mult"], 2.5)
        self.assertLess(ep_ok["tp1_price"], ep_ok["tp2_price"])
        self.assertEqual(ep_ok["tp1_sell_ratio"], 0.5)

        # 目标空间过窄（<2.5×ATR）应触发黄灯警示
        ep_narrow = evolution.build_exit_plan(entry=10.0, stop_loss=9.5, atr14=0.4, target_price=10.5, market="A")
        self.assertFalse(ep_narrow["gate_ok"])
        self.assertIn("不足", ep_narrow["gate_reason"])

        # 止损 >= 入场价时程序兜底为 entry - 2*ATR
        ep_fb = evolution.build_exit_plan(entry=10.0, stop_loss=10.5, atr14=0.4, market="A")
        self.assertAlmostEqual(ep_fb["stop_loss"], 9.2, places=2)

    def test_triple_barrier_metrics_and_tp1_sim(self) -> None:
        # 前 25 日稳步横盘，入场后先冲高触及 TP1(+1.2R) 再触及 TP2(+2.5R)
        closes = [10.0] * 25 + [10.4, 11.3, 12.6, 12.8, 12.5, 12.2, 12.0, 12.1, 12.3, 12.4]
        df = _make_bars(closes, spread=0.01)
        trade = {
            "strategy_id": "dummy",
            "strategy_name": "Dummy",
            "code": "000001",
            "name": "测试股",
            "date": df.iloc[27]["trade_date"],
            "hold_days": 3,
            "price": 12.6,
            "pnl_pct": 26.0,
        }
        card = evolution.analyze_trade_triple_barrier(trade, df, stop_ratio=0.09, post_window=5)
        self.assertIsNotNone(card)
        assert card is not None
        self.assertAlmostEqual(card["realized_R"], 0.26 / 0.09, delta=0.1)
        self.assertGreaterEqual(card["mfe_R"], card["realized_R"])
        self.assertLessEqual(card["mae_R"], 0.2)
        self.assertGreaterEqual(card["mfe_bar"], 0)
        # TP1(+1.2R) 50% + TP2(+2.5R) 50% = +1.85R
        self.assertAlmostEqual(card["tp1_half_exit_R"], 1.85, places=3)

    def test_cards_compression_and_overlap_retrieval(self) -> None:
        cards = []
        for i in range(50):
            d = (datetime(2026, 1, 1) + timedelta(days=i)).strftime("%Y-%m-%d")
            cards.append(
                {
                    "regime": "上涨通道",
                    "side": "win",
                    "code": f"{i:06d}",
                    "exit_date": d,
                    "realized_R": float(i) * 0.1,
                    "mfe_R": float(i) * 0.12,
                    "features": {"bias20_pct": 3.0, "ret20_pct": 8.0, "atr_pct": 2.5, "range20_atr": 4.0},
                }
            )
        kept, archived = evolution.compress_cards(cards, trigger=45, keep=30)
        self.assertEqual(len(kept), 30)
        self.assertEqual(len(archived), 20)
        # 高信息量卡片应优先保留
        self.assertGreater(kept[0]["realized_R"], archived[-1]["realized_R"])

        # 排除目标日前后 ±3 自然日重叠
        res = evolution.retrieve_similar_cards(
            "上涨通道",
            {"bias20_pct": 3.0, "ret20_pct": 8.0, "atr_pct": 2.5, "range20_atr": 4.0},
            kept,
            as_of="2026-02-19",
            exclude_overlap_days=3,
            k_win=5,
            k_loss=2,
        )
        for c in res["wins"]:
            diff = abs((datetime.strptime(c["exit_date"], "%Y-%m-%d") - datetime(2026, 2, 19)).days)
            self.assertGreater(diff, 3)

    def test_realtime_kill_switch_blocks_buy_allows_sell(self) -> None:
        class _DummyCtx:
            dates = ["2026-12-28"]
            open = pd.DataFrame({"000001": [10.0], "000002": [10.0]}, index=dates)
            close = pd.DataFrame({"000001": [10.0], "000002": [10.0]}, index=dates)
            high = close.copy()
            low = close.copy()

            @staticmethod
            def close_at(_i, _c):
                return 10.0

        signal_orders = {
            "s1": [
                {"side": "BUY", "code": "000001", "name": "平安银行", "amount": 20000.0, "reason": "test", "signal_date": "2026-12-27"},
                {"side": "SELL", "code": "000002", "name": "万科A", "shares": 1000, "reason": "stop", "signal_date": "2026-12-27"},
            ]
        }
        state = {
            "accounts": {
                "s1": {
                    "id": "s1",
                    "name": "测试策略",
                    "cash": 100000.0,
                    "day_ret_pct": 0.0,
                    "processed_signal_dates": [],
                    "positions": {
                        "000002": {
                            "code": "000002",
                            "name": "万科A",
                            "shares": 1000,
                            "available_shares": 1000,
                            "cost_price": 11.0,
                            "buy_date": "2026-12-20",
                        }
                    },
                }
            },
            "orders": [],
            "trades": [],
        }
        quotes = {
            "sz000001": {"open": 10.0, "price": 10.0, "prev_close": 10.0, "volume": 10000, "quote_date": "2026-12-28", "name": "平安银行"},
            "sz000002": {"open": 10.0, "price": 10.0, "prev_close": 10.0, "volume": 10000, "quote_date": "2026-12-28", "name": "万科A"},
        }
        with patch.dict(os.environ, {"ALPHASCOPE_KILL_SWITCH": "1"}):
            executed = realtime_paper.execute_open_orders(state, signal_orders, quotes, "2026-12-28", datetime(2026, 12, 28, 9, 31, 0))
        # 仅 SELL 成交，BUY 被 Kill Switch 拦截
        self.assertEqual([e["side"] for e in executed], ["SELL"])
        buy_order = next(o for o in state["orders"] if o["side"] == "BUY")
        self.assertIn("Kill Switch", buy_order.get("skip_reason") or "")

    def test_paper_trading_tp1_half_exit(self) -> None:
        class _DummyCtx:
            dates = ["2026-12-28", "2026-12-29"]
            date_to_i = {"2026-12-28": 0, "2026-12-29": 1}
            codes = ["000001"]
            close = pd.DataFrame({"000001": [11.3, 11.4]}, index=dates)
            open = pd.DataFrame({"000001": [11.2, 11.35]}, index=dates)
            prev_close = pd.DataFrame({"000001": [11.0, 11.3]}, index=dates)
            volume = pd.DataFrame({"000001": [100000, 100000]}, index=dates)
            close_raw = close.copy()
            bar_count = pd.DataFrame({"000001": [100, 101]}, index=dates)
            has_bench = False

            def close_at(self, idx, _c):
                return float(self.close.iloc[idx]["000001"])

        strategy = {
            "id": "tp1_test",
            "name": "TP1测试",
            "rebalance_days": 10,
            "stop_loss": 0.10,
            "tp1_half_exit": True,
            "slots_normal": 1,
            "slots_weak": 1,
        }
        account = {
            "cash": 50000.0,
            "positions": {
                "000001": {"code": "000001", "name": "平安银行", "shares": 1000, "cost_price": 10.0, "entry_date": "2026-12-20"}
            },
            "trades": [],
        }
        # 成本 10.0，止损 10%，TP1 = 11.2；收盘 11.3 应发出卖 500 股（50%）且下单前不提前置位 tp1_done
        orders = paper_trading.make_orders(_DummyCtx(), account, strategy, 0, {"000001": {"name": "平安银行"}}, rebalance=False)
        self.assertEqual(len(orders), 1)
        self.assertEqual(orders[0]["side"], "SELL")
        self.assertEqual(orders[0]["shares"], 500)
        self.assertTrue(orders[0].get("tp1_partial"))
        self.assertIn("TP1 半仓锁利", orders[0]["reason"])
        self.assertFalse(account["positions"]["000001"].get("tp1_done"))

        # 次日开盘执行：只卖 500 股，剩余 500 股留存，并且真实成交后才标记 tp1_done=True
        traded = paper_trading.execute_orders(_DummyCtx(), account, orders, 1, {"000001": {"name": "平安银行"}})
        self.assertEqual(len(traded), 1)
        self.assertEqual(traded[0]["shares"], 500)
        self.assertEqual(traded[0]["entry_date"], "2026-12-20")
        self.assertIn("000001", account["positions"])
        self.assertEqual(account["positions"]["000001"]["shares"], 500)
        self.assertTrue(account["positions"]["000001"]["tp1_done"])


if __name__ == "__main__":
    unittest.main()
