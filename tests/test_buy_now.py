"""今日精选立即买（buy_now.py）契约与 5 重排雷单测。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from stock_research.strategies.buy_now import build_buy_now_report


def _base_stock(sym: str, name: str, **overrides) -> dict:
    row = {
        "symbol": sym,
        "name": name,
        "market": "A",
        "sector_name": "基础化工",
        "industry": "化学制品",
        "rating": "推荐",
        "risk_level": "中等风险",
        "action_label": "逢低关注",
        "red_flags_cnt": 0,
        "event_alerts": [],
        "price": 10.0,
        "change_pct": 0.5,
        "overall_score": 82.0,
        "val_score": 88.0,
        "fund_score": 78.0,
        "pe_ttm": 10.5,
        "pb": 1.4,
        "pe_percentile": 15.0,
        "roe_pct": 18.0,
        "dividend_yield_pct": 3.8,
        "profit_yoy_pct": 16.0,
        "bias20_pct": 1.2,
        "rsi14": 50.0,
        "trend_status": "多头排列",
        "target_price_cons": 13.5,
        "fair_value_mid": 13.8,
        "h_short": {"score": 72, "grade": "B"},
        "h_mid": {"score": 78, "grade": "A"},
        "h_long": {"score": 84, "grade": "A"},
        "report_href": f"reports/{sym}_A_20261218.html",
    }
    row.update(overrides)
    return row


def _base_plan(sym: str, **overrides) -> dict:
    row = {
        "symbol": sym,
        "price": 10.0,
        "price_nd": 2,
        "currency": "CNY",
        "fx_to_cny": 1.0,
        "lot_size": 100,
        "lot_unit": "手",
        "zone_low": 9.8,
        "zone_high": 10.1,
        "stop_loss": 9.4,
        "target_price": 13.5,
        "atr14": 0.25,
        "atr_pct": 2.5,
        "ma20": 9.9,
        "regime": {"cycle": "上涨通道", "is_barbwire": False},
    }
    row.update(overrides)
    return row


class TestBuyNowRadar(unittest.TestCase):
    def _build_fixture(self, stocks: list[dict], plans: list[dict], signals: list[dict] | None = None) -> dict:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            docs = root / "docs"
            (docs / "data").mkdir(parents=True, exist_ok=True)
            (root / "stock_research" / "data").mkdir(parents=True, exist_ok=True)

            (docs / "manifest.json").write_text(
                json.dumps(
                    {
                        "data_asof": "2026-12-18 收盘",
                        "market_snapshot": {"breadth": {"up_ratio_pct": 48.0, "regime_label": "震荡"}},
                        "stocks": stocks,
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            (docs / "data" / "stock-calc.json").write_text(
                json.dumps({"plans": plans}, ensure_ascii=False),
                encoding="utf-8",
            )
            (docs / "data" / "strategies.json").write_text(
                json.dumps({"strategies": {"signals": signals or []}}, ensure_ascii=False),
                encoding="utf-8",
            )
            return build_buy_now_report(root=root, docs_dir=docs, refresh_quotes=False)

    def test_five_hard_gates_and_risk_cap(self) -> None:
        stocks = [
            _base_stock("600001", "稳健龙头", sector_name="基础化工", risk_level="中等风险"),
            _base_stock("600002", "中高风险优质", sector_name="医药生物", risk_level="中高风险"),
            _base_stock("600003", "严格高风险", risk_level="高风险"),
            _base_stock("600004", "*ST雷股"),
            _base_stock("600005", "解禁巨雷", event_alerts=["90日内解禁(2027-01-07 · 占流通盘 57.5%)"]),
            _base_stock("600006", "股东暴减", event_alerts=["近半年股东净减持 -13.5%"]),
            _base_stock("600007", "破止损股", price=9.5),
            _base_stock("600008", "过热追高", bias20_pct=15.0, rsi14=76.0),
            _base_stock("600009", "铁丝网震荡"),
            _base_stock("600010", "空头待企稳", trend_status="空头排列"),
            _base_stock("600011", "低赔率股", target_price_cons=10.5, fair_value_mid=10.5),
        ]
        plans = [
            _base_plan("600001"),
            _base_plan("600002"),
            _base_plan("600003"),
            _base_plan("600004"),
            _base_plan("600005"),
            _base_plan("600006"),
            _base_plan("600007", price=9.5, stop_loss=9.4),  # 9.5 <= 9.4 * 1.022 -> rejected
            _base_plan("600008", ma20=8.6),                  # live bias20 = +16.3% -> rejected
            _base_plan("600009", regime={"cycle": "震荡区间", "is_barbwire": True}),
            _base_plan("600010"),                            # 空头排列 -> demoted to limit_wait
            _base_plan("600011", target_price=10.5),         # upside 5% < 8% -> rejected
        ]
        signals = [
            {"id": "quality_value", "symbols": ["600001", "600002"]},
            {"id": "dividend", "symbols": ["600001"]},
        ]

        report = self._build_fixture(stocks, plans, signals)
        balanced_syms = [x["symbol"] for x in report["picks"]["balanced"]]
        wait_syms = [x["symbol"] for x in report["picks"]["limit_wait"]]

        # 只有稳健龙头与中高风险优质进入立即建仓
        self.assertEqual(balanced_syms, ["600001", "600002"])
        # 空头排列自动降级到等待企稳，而不是立即建仓
        self.assertEqual(wait_syms, ["600010"])
        self.assertEqual(report["picks"]["limit_wait"][0]["action_badge"], "待趋势企稳")

        # 仓位上限校验：中等风险上限 <=15%，中高风险上限 <=10%
        by_sym = {x["symbol"]: x for x in report["picks"]["balanced"]}
        self.assertGreater(by_sym["600001"]["execution"]["suggested_weight_pct"], 10.0)
        self.assertLessEqual(by_sym["600002"]["execution"]["suggested_weight_pct"], 10.0)

        # 理由、风险与策略命中完整非空
        self.assertTrue(by_sym["600001"]["headline"])
        self.assertGreaterEqual(len(by_sym["600001"]["reasons"]), 3)
        self.assertGreaterEqual(len(by_sym["600001"]["risks"]), 1)
        self.assertEqual(by_sym["600001"]["strategy_hits"], ["质量+价值", "高股息防御"])

        # 排雷统计准确：11只里 2 立买 + 1 等企稳 + 8 淘汰
        self.assertEqual(report["summary"]["scanned"], 11)
        self.assertEqual(report["summary"]["buy_now_count"], 2)
        self.assertEqual(report["summary"]["limit_wait_count"], 1)
        self.assertEqual(report["summary"]["rejected_count"], 8)

    def test_sector_diversification_caps_at_two(self) -> None:
        # 构造 4 只同板块(化工) + 1 只不同板块(银行)，Top 3 应最多 2 只化工 + 1 只银行
        stocks = [
            _base_stock("600101", "化工1", sector_name="基础化工", val_score=95.0),
            _base_stock("600102", "化工2", sector_name="基础化工", val_score=94.0),
            _base_stock("600103", "化工3", sector_name="基础化工", val_score=93.0),
            _base_stock("600104", "银行1", sector_name="银行", val_score=80.0),
        ]
        plans = [_base_plan(s["symbol"]) for s in stocks]
        report = self._build_fixture(stocks, plans)
        top3 = report["picks"]["balanced"][:3]
        sectors = [x["sector_name"] for x in top3]
        self.assertEqual(sectors.count("基础化工"), 2)
        self.assertIn("银行", sectors)


if __name__ == "__main__":
    unittest.main()
