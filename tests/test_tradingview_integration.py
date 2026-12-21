from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from stock_research.integrations import signal_eval, tradingview as tv
from stock_research.integrations.webhook_server import create_webhook_app


class TradingViewNormalizeTests(unittest.TestCase):
    def test_alias_symbol_and_price(self):
        payload = tv.parse_alert_body(
            json.dumps(
                {
                    "ticker": "SSE:600519",
                    "action": "strategy.order.action",
                    "strategy": {"order": {"action": "buy", "price": 1516.44}},
                    "close": "1516.44",
                    "time": "2026-12-18T07:00:00Z",
                }
            ).encode("utf-8"),
            "application/json",
        )
        signal = tv.normalize_signal(payload)
        self.assertEqual("600519", signal["code"])
        self.assertEqual("A", signal["market"])
        self.assertEqual("buy", signal["action"])
        self.assertEqual(1516.44, signal["price"])
        self.assertEqual("2026-12-18T07:00:00Z", signal["bar_time"])

    def test_plain_chinese_text(self):
        payload = tv.parse_alert_body("卖出 000001 12.35".encode("utf-8"), "text/plain")
        signal = tv.normalize_signal(payload)
        self.assertEqual("000001", signal["code"])
        self.assertEqual("sell", signal["action"])
        self.assertEqual(12.35, signal["price"])

    def test_unknown_does_not_invent_code(self):
        payload = tv.parse_alert_body("MACD 金叉".encode("utf-8"), "text/plain")
        signal = tv.normalize_signal(payload)
        self.assertEqual("", signal["code"])
        self.assertEqual("unknown", signal["action"])


class TradingViewStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "signals.jsonl"
        self.seen_patch = patch.object(tv, "SIGNALS_PATH", self.path)
        self.seen_patch.start()
        tv._SEEN_KEYS.clear()
        tv._SEEN_LOADED = False

    def tearDown(self):
        self.seen_patch.stop()
        self.tmp.cleanup()

    def test_idempotent_same_bar_signal(self):
        signal = {
            "code": "600519",
            "market": "A",
            "action": "buy",
            "price": 1500.0,
            "bar_time": "2026-12-18",
            "strategy": "test",
            "message": "",
        }
        first, created_first = tv.record_signal(signal)
        second, created_second = tv.record_signal(signal)
        self.assertTrue(created_first)
        self.assertFalse(created_second)
        self.assertEqual(first["dedupe_key"], second["dedupe_key"])
        rows = tv.list_signals()
        self.assertEqual(1, len(rows))

    def test_token_compare(self):
        with patch.object(tv, "ensure_token", return_value="secret-token"):
            self.assertTrue(tv.verify_token("secret-token"))
            self.assertFalse(tv.verify_token("wrong"))
            self.assertFalse(tv.verify_token(""))


class TradingViewEvaluationTests(unittest.TestCase):
    def _bars(self):
        from datetime import date, timedelta

        start = date(2026, 12, 21)
        bars = []
        for i in range(30):
            day = start + timedelta(days=i)
            if day.weekday() >= 5:
                continue
            close = 100 + i
            bars.append(
                {
                    "date": day.isoformat(),
                    "open": close - 0.5,
                    "close": close,
                    "high": close + 1,
                    "low": close - 1,
                }
            )
        return bars

    def test_buy_uses_next_open_and_forward_close(self):
        signal = {
            "id": "tv_test",
            "code": "600519",
            "action": "buy",
            "bar_time": "2026-12-18T07:00:00Z",
        }
        row = signal_eval.evaluate_signal(signal, self._bars())
        self.assertIsNotNone(row)
        self.assertEqual("2026-12-21", row["entry_date"])
        self.assertIn("5", row["horizons"])
        self.assertGreater(row["horizons"]["5"]["net_return_pct"], 0)

    def test_sell_direction_is_timing_not_short(self):
        signal = {"code": "600519", "action": "sell", "received_at": "2026-12-18 15:30:00"}
        row = signal_eval.evaluate_signal(signal, self._bars())
        self.assertIsNotNone(row)
        # 后续上涨时，卖出规避评分应为负；不能解释成做空盈利。
        self.assertLess(row["horizons"]["5"]["net_return_pct"], 0)

    def test_aggregate_marks_small_sample(self):
        row = {
            "action": "buy",
            "strategy": "s",
            "timeframe": "1D",
            "horizons": {"5": {"net_return_pct": 1.0}, "20": {"net_return_pct": 2.0}},
        }
        summary = signal_eval.aggregate([row])
        self.assertEqual(1, summary["groups"][0]["n"])
        self.assertIn("样本不足", summary["groups"][0]["sample_status"])


class TradingViewPublicServerTests(unittest.TestCase):
    def test_public_mode_does_not_trust_loopback_without_token(self):
        with patch.dict(os.environ, {"TRADINGVIEW_PUBLIC_MODE": "1"}, clear=False):
            app = create_webhook_app()
            client = TestClient(app)

            with patch.object(tv, "verify_token", return_value=False):
                denied = client.get("/api/v1/integrations/tradingview/signals")
                setup = client.get("/api/v1/integrations/tradingview/setup")
            self.assertEqual(403, denied.status_code)
            self.assertEqual(404, setup.status_code)

            with patch.object(tv, "verify_token", return_value=True), patch.object(
                tv, "list_signals", return_value=[]
            ), patch.object(tv, "signal_stats", return_value={}):
                allowed = client.get("/api/v1/integrations/tradingview/signals?token=good")
            self.assertEqual(200, allowed.status_code)


if __name__ == "__main__":
    unittest.main()
