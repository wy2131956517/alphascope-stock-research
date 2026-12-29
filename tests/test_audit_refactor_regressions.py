"""全仓深度审阅与重构的关键缺陷回归测试。"""

from __future__ import annotations

import gzip
import json
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from fastapi.testclient import TestClient

from stock_research.analysis.technical import analyze_technical
from stock_research.api.app import create_app as create_api_app
from stock_research.config import AppConfig
from stock_research.models import QuoteData
from stock_research.strategies import evolution, execution_model, paper_trading, portfolio_lab, realtime_paper

ROOT = Path(__file__).resolve().parents[1]


class TestAuditRefactorRegressions(unittest.TestCase):
    def test_execution_model_zero_cost_and_zero_gross(self) -> None:
        m0 = execution_model.CostModel(cost_mult=0.0, extra_cost_bps=0.0)
        bc = execution_model.buy_cost(100_000.0, m0)
        sc = execution_model.sell_proceeds(100_000.0, m0)
        self.assertEqual(bc.fee, 0.0)
        self.assertEqual(sc.fee, 0.0)
        self.assertEqual(bc.total, 100_000.0)
        self.assertEqual(sc.total, 100_000.0)

        # 0 金额委托不得收取 5 元最低佣金
        bc0 = execution_model.buy_cost(0.0)
        sc0 = execution_model.sell_proceeds(0.0)
        self.assertEqual(bc0.fee, 0.0)
        self.assertEqual(sc0.fee, 0.0)

    def test_realtime_open_circuit_breaker_and_limit_down_retry(self) -> None:
        # day_ret_pct 在 start_new_day 被重置为 0.0，但开盘持仓跳空低开 -5%，开盘前熔断应真实拦住新 BUY，不拦 SELL
        state = {
            "accounts": {
                "s1": {
                    "id": "s1",
                    "name": "测试策略",
                    "cash": 200_000.0,
                    "day_start_equity": 1_000_000.0,
                    "day_ret_pct": 0.0,
                    "processed_signal_dates": [],
                    "positions": {
                        "000002": {
                            "code": "000002",
                            "name": "万科A",
                            "shares": 80_000,
                            "available_shares": 80_000,
                            "cost_price": 10.0,
                            "entry_date": "2026-12-20",
                        },
                        "000003": {
                            "code": "000003",
                            "name": "跌停测试",
                            "shares": 1_000,
                            "available_shares": 1_000,
                            "cost_price": 10.0,
                            "entry_date": "2026-12-19",
                        },
                    },
                }
            },
            "orders": [],
            "trades": [],
        }
        signal_orders = {
            "s1": [
                {"side": "BUY", "code": "000001", "name": "平安银行", "amount": 50_000.0, "reason": "buy", "signal_date": "2026-12-28"},
                {"side": "SELL", "code": "000003", "name": "跌停测试", "shares": 1_000, "reason": "stop", "signal_date": "2026-12-28"},
            ]
        }
        # 000002 开盘 9.5 -> 80000*9.5 + 200000 + 1000*9.0 = 969,000 -> -3.1% <= -2.5%
        quotes = {
            "sz000001": {"open": 10.0, "price": 10.0, "prev_close": 10.0, "volume": 10_000, "limit_up": 11.0, "limit_down": 9.0, "quote_date": "2026-12-29", "name": "平安银行"},
            "sz000002": {"open": 9.5, "price": 9.5, "prev_close": 10.0, "volume": 10_000, "limit_up": 11.0, "limit_down": 9.0, "quote_date": "2026-12-29", "name": "万科A"},
            "sz000003": {"open": 9.0, "price": 9.0, "prev_close": 10.0, "volume": 10_000, "limit_up": 11.0, "limit_down": 9.0, "quote_date": "2026-12-29", "name": "跌停测试"},
        }
        executed = realtime_paper.execute_open_orders(state, signal_orders, quotes, "2026-12-29", datetime(2026, 12, 29, 9, 31, 0))
        self.assertEqual(executed, [])
        buy_order = next(o for o in state["orders"] if o["side"] == "BUY")
        self.assertIn("单日回撤熔断", buy_order["skip_reason"])
        # 000003 跌停卖单已入顺延队列
        self.assertEqual(len(state["accounts"]["s1"]["retry_sells"]), 1)
        self.assertEqual(state["accounts"]["s1"]["retry_sells"][0]["code"], "000003")

        # 次日开盘打开跌停 -> 自动顺延成交，且 SELL 成交记录写入 entry_date 与 hold_days
        quotes_d2 = {
            "sz000003": {"open": 9.2, "price": 9.2, "prev_close": 9.0, "volume": 50_000, "limit_up": 9.9, "limit_down": 8.1, "quote_date": "2026-12-30", "name": "跌停测试"},
        }
        exec_d2 = realtime_paper.execute_open_orders(state, {}, quotes_d2, "2026-12-30", datetime(2026, 12, 30, 9, 31, 0))
        self.assertEqual(len(exec_d2), 1)
        self.assertEqual(exec_d2[0]["code"], "000003")
        self.assertEqual(state["accounts"]["s1"]["retry_sells"], [])
        sell_trade = state["trades"][-1]
        self.assertEqual(sell_trade["entry_date"], "2026-12-19")
        self.assertGreaterEqual(sell_trade["hold_days"], 10)

    def test_paper_delayed_queue_merges_existing_position(self) -> None:
        class _DummyCtx:
            dates = ["2026-12-28"]
            date_to_i = {"2026-12-28": 0}
            open = pd.DataFrame({"000001": [12.0]}, index=dates)
            prev_close = pd.DataFrame({"000001": [12.0]}, index=dates)
            volume = pd.DataFrame({"000001": [100_000]}, index=dates)

        account = {
            "cash": 50_000.0,
            "positions": {
                "000001": {"code": "000001", "name": "平安银行", "shares": 1000, "cost_price": 10.0, "entry_date": "2026-12-20"}
            },
            "trades": [],
        }
        orders = [{"side": "BUY", "code": "000001", "name": "平安银行", "amount": 13_000.0, "signal_date": "2026-12-27"}]
        traded = paper_trading.execute_orders(_DummyCtx(), account, orders, 0, {"000001": {"name": "平安银行"}})
        self.assertEqual(len(traded), 1)
        # 应合并股数 (1000 + 1000 = 2000)，而非覆盖原持仓
        self.assertEqual(account["positions"]["000001"]["shares"], 2000)
        self.assertGreater(account["positions"]["000001"]["cost_price"], 10.5)
        self.assertLess(account["positions"]["000001"]["cost_price"], 11.5)

    def test_portfolio_lab_pick_best_uses_insample_no_oos_leak(self) -> None:
        cands = [
            {"id": "a", "inSample": {"cagrPct": 12.0, "sharpe": 1.2}, "full": {"cagrPct": 6.0, "sharpe": 0.6}},
            {"id": "b", "inSample": {"cagrPct": 8.0, "sharpe": 0.8}, "full": {"cagrPct": 15.0, "sharpe": 1.5}},
        ]
        # 必须按样本内择优选择 a，不能偷看 full/outSample 选 b
        self.assertEqual(portfolio_lab.pick_best(cands, "cagr")["id"], "a")
        self.assertEqual(portfolio_lab.pick_best(cands, "sharpe")["id"], "a")

    def test_evolution_uses_exact_entry_date_and_gz_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            hist_dir = root / "docs" / "data" / "portfolio-lab-history"
            hist_dir.mkdir(parents=True)
            rows = []
            for idx in range(30):
                d = int(f"202601{idx + 1:02d}")
                px = 10.0 + idx * 0.1
                rows.append([d, px, px + 0.2, px - 0.2, px])
            (hist_dir / "600519.json.gz").write_bytes(
                gzip.compress(json.dumps({"s": "600519", "rows": rows}).encode("utf-8"))
            )
            bars_map = evolution._load_bars_for_symbols(root, ["600519"])
            self.assertIn("600519", bars_map)
            self.assertEqual(len(bars_map["600519"]), 30)

            trade = {
                "strategy_id": "s1",
                "code": "600519",
                "name": "贵州茅台",
                "entry_date": "2026-01-20",
                "date": "2026-01-26",
                "hold_days": 1,  # 故意传不匹配的 hold_days，验证优先取 entry_date
                "price": 12.5,
                "pnl_pct": 5.0,
            }
            card = evolution.analyze_trade_triple_barrier(trade, bars_map["600519"])
            self.assertIsNotNone(card)
            assert card is not None
            self.assertEqual(card["entry_date"], "2026-01-20")
            self.assertEqual(card["exit_date"], "2026-01-26")

    def test_technical_rsi_all_gains_is_100(self) -> None:
        records = [
            {
                "date": f"2026-01-{i + 1:02d}",
                "open": 10.0 + i * 0.5,
                "high": 10.2 + i * 0.5,
                "low": 9.9 + i * 0.5,
                "close": 10.1 + i * 0.5,
                "volume": 100_000,
            }
            for i in range(25)
        ]
        quote = QuoteData(price=records[-1]["close"])
        res = analyze_technical(records, quote, AppConfig.load())
        self.assertEqual(res.rsi14, 100.0)

    def test_api_app_auth_middleware_and_webhook_bypass(self) -> None:
        with patch.dict(os.environ, {"ALPHASCOPE_AUTH_PASS": "secret123", "ALPHASCOPE_AUTH_SECRET": "test-secret"}):
            app = create_api_app()
            client = TestClient(app)
            # 受保护 API 拦截未登录请求
            r_unauth = client.get("/api/v1/overview")
            self.assertEqual(r_unauth.status_code, 401)
            # TradingView webhook 走自身独立鉴权，不被全站口令中间件提前拦截成 "Authentication required"
            r_hook = client.post("/api/v1/integrations/tradingview/webhook", json={"ticker": "600519", "action": "buy"})
            self.assertNotEqual(r_hook.json().get("detail"), "Authentication required")

    def test_publish_stocks_no_undefined_base_or_ignored_reports_add(self) -> None:
        src = (ROOT / "publish_stocks.py").read_text(encoding="utf-8")
        self.assertNotIn("base.with_suffix", src)
        self.assertNotIn('"reports/", "docs/"', src)
        ra = (ROOT / "refresh_all.py").read_text(encoding="utf-8")
        self.assertNotIn('"reports/", "docs/"', ra)


if __name__ == "__main__":
    unittest.main()
