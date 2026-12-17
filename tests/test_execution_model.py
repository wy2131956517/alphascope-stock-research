"""execution_model 统一成本 / 执行模型测试（标准库 unittest，无网络、无随机性）。

运行：
    .venv\\Scripts\\python.exe -m unittest tests.test_execution_model -v
    .venv\\Scripts\\python.exe -m unittest discover -s tests -v
"""

from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path
from typing import Dict, List

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from stock_research.strategies.backtest import run_all_price, run_price_strategy  # noqa: E402
from stock_research.strategies.execution_model import (  # noqa: E402
    CostModel,
    buy_cost,
    limit_pct_of,
    round_lot,
    sell_proceeds,
    tradable_at_open,
)


# ---------------------------------------------------------------------------
# 费用明细：与 paper_trading.py 常量逐一锁定
# ---------------------------------------------------------------------------


class TestTradeCost(unittest.TestCase):
    def test_buy_cost_fee_breakdown(self) -> None:
        # gross = 10000：原始佣金 2.5 被最低 5 元抬高
        cost = buy_cost(10000.0)
        self.assertEqual(cost.commission, 5.0)
        self.assertEqual(cost.stamp, 0.0)  # 买入无印花税
        self.assertAlmostEqual(cost.transfer, 10000.0 * 0.00001, places=10)
        self.assertAlmostEqual(cost.fee, 5.0 + 10000.0 * 0.00001, places=10)
        self.assertAlmostEqual(cost.total, 10000.0 + cost.fee, places=10)
        # 明细字段齐全
        for field in ("commission", "stamp", "transfer", "slippage", "total"):
            self.assertIn(field, cost.to_dict())

    def test_sell_proceeds_fee_breakdown(self) -> None:
        cost = sell_proceeds(10000.0)
        self.assertEqual(cost.commission, 5.0)
        self.assertAlmostEqual(cost.stamp, 10000.0 * 0.0005, places=10)
        self.assertAlmostEqual(cost.transfer, 10000.0 * 0.00001, places=10)
        self.assertAlmostEqual(
            cost.fee,
            5.0 + 10000.0 * 0.0005 + 10000.0 * 0.00001,
            places=10,
        )
        self.assertAlmostEqual(cost.total, 10000.0 - cost.fee, places=10)

    def test_min_commission_boundary(self) -> None:
        # gross = 20000：原始佣金正好 5 元，不被抬高
        c20k = buy_cost(20000.0)
        self.assertEqual(c20k.commission, 5.0)
        # gross = 40000：原始佣金 10 元，超过最低门槛
        c40k = buy_cost(40000.0)
        self.assertEqual(c40k.commission, 10.0)
        # 小单：佣金被抬到 5 元
        c_small = buy_cost(1000.0)
        self.assertEqual(c_small.commission, 5.0)

    def test_fee_matches_paper_trading_formula(self) -> None:
        # 直接按 paper_trading.execute_orders 的公式复算，锁定口径一致
        for gross in (1000.0, 10000.0, 40000.0, 123456.78):
            buy = buy_cost(gross)
            paper_buy_fee = max(gross * 0.00025, 5.0) + gross * 0.00001
            self.assertAlmostEqual(buy.fee, paper_buy_fee, places=6)

            sell = sell_proceeds(gross)
            paper_sell_fee = max(gross * 0.00025, 5.0) + gross * 0.0005 + gross * 0.00001
            self.assertAlmostEqual(sell.fee, paper_sell_fee, places=6)

    def test_custom_model_rates(self) -> None:
        model = CostModel(commission_rate=0.0003, min_commission=8.0, stamp_duty=0.001)
        cost = buy_cost(10000.0, model)
        self.assertEqual(cost.commission, 8.0)  # 原始 3 元被抬到 8 元
        sell = sell_proceeds(10000.0, model)
        self.assertEqual(sell.commission, 8.0)
        self.assertAlmostEqual(sell.stamp, 10.0, places=10)

    def test_non_positive_gross(self) -> None:
        for amount in (0.0, -100.0, None):
            buy = buy_cost(amount)
            sell = sell_proceeds(amount)
            self.assertEqual(buy.gross, 0.0)
            self.assertEqual(sell.gross, 0.0)


# ---------------------------------------------------------------------------
# 整手取整
# ---------------------------------------------------------------------------


class TestRoundLot(unittest.TestCase):
    def test_round_lot(self) -> None:
        self.assertEqual(round_lot(1234), 1200)
        self.assertEqual(round_lot(1299), 1200)
        self.assertEqual(round_lot(100), 100)
        self.assertEqual(round_lot(99), 0)
        self.assertEqual(round_lot(0), 0)
        self.assertEqual(round_lot(-50), 0)
        self.assertEqual(round_lot(1250), 1200)

    def test_custom_lot_size(self) -> None:
        model = CostModel(lot_size=50)
        self.assertEqual(round_lot(123, model), 100)


# ---------------------------------------------------------------------------
# 涨跌停幅度推断
# ---------------------------------------------------------------------------


class TestLimitPct(unittest.TestCase):
    def test_limit_pct_inference(self) -> None:
        self.assertEqual(limit_pct_of("600000"), 0.10)
        self.assertEqual(limit_pct_of("000001"), 0.10)
        self.assertEqual(limit_pct_of("002001"), 0.10)
        self.assertEqual(limit_pct_of("300001"), 0.20)
        self.assertEqual(limit_pct_of("301001"), 0.20)
        self.assertEqual(limit_pct_of("302001"), 0.20)
        self.assertEqual(limit_pct_of("688001"), 0.20)
        self.assertEqual(limit_pct_of("830001"), 0.30)
        self.assertEqual(limit_pct_of("430001"), 0.30)
        self.assertEqual(limit_pct_of("920001"), 0.30)


# ---------------------------------------------------------------------------
# T+1 开盘可成交性判定
# ---------------------------------------------------------------------------


class TestTradableAtOpen(unittest.TestCase):
    # 10% 涨跌停，前收盘 10 元（成交量 >0 才进入涨跌停判定）
    def test_10pct_buy_limit_up(self) -> None:
        self.assertFalse(tradable_at_open(10.0, 11.0, "BUY", limit_pct=0.10, volume=1000))
        self.assertTrue(tradable_at_open(10.0, 10.9, "BUY", limit_pct=0.10, volume=1000))

    def test_10pct_sell_limit_down(self) -> None:
        self.assertFalse(tradable_at_open(10.0, 9.0, "SELL", limit_pct=0.10, volume=1000))
        self.assertTrue(tradable_at_open(10.0, 9.1, "SELL", limit_pct=0.10, volume=1000))

    def test_limit_tolerance_boundary(self) -> None:
        # 容差 0.002：涨停阈值 = 10*(1+0.10-0.002) = 10.98
        self.assertFalse(tradable_at_open(10.0, 10.98, "BUY", limit_pct=0.10, volume=1000))
        self.assertTrue(tradable_at_open(10.0, 10.979, "BUY", limit_pct=0.10, volume=1000))
        # 跌停阈值 = 10*(1-0.10+0.002) = 9.02
        self.assertFalse(tradable_at_open(10.0, 9.02, "SELL", limit_pct=0.10, volume=1000))
        self.assertTrue(tradable_at_open(10.0, 9.021, "SELL", limit_pct=0.10, volume=1000))

    def test_20pct_and_30pct(self) -> None:
        # 20%：前收盘 20 元，买入阈值 = 20*1.198 = 23.96
        self.assertFalse(tradable_at_open(20.0, 24.0, "BUY", limit_pct=0.20, volume=1000))
        self.assertTrue(tradable_at_open(20.0, 23.9, "BUY", limit_pct=0.20, volume=1000))
        # 30%：前收盘 10 元，买入阈值 = 10*1.298 = 12.98
        self.assertFalse(tradable_at_open(10.0, 13.0, "BUY", limit_pct=0.30, volume=1000))
        self.assertTrue(tradable_at_open(10.0, 12.9, "BUY", limit_pct=0.30, volume=1000))

    def test_infer_limit_from_code(self) -> None:
        # 300 开头 → 20%：前收盘 10，阈值 11.98
        self.assertFalse(tradable_at_open(10.0, 12.99, "BUY", code="300001", volume=1000))
        self.assertTrue(tradable_at_open(10.0, 11.5, "BUY", code="300001", volume=1000))
        # 688 开头 → 20%
        self.assertFalse(tradable_at_open(10.0, 12.0, "BUY", code="688001", volume=1000))

    def test_missing_fields_are_indeterminate(self) -> None:
        self.assertIsNone(tradable_at_open(10.0, None, "BUY", volume=1000))
        self.assertIsNone(tradable_at_open(None, 10.0, "BUY", volume=1000))
        self.assertIsNone(tradable_at_open(10.0, 0.0, "BUY", volume=1000))
        self.assertIsNone(tradable_at_open(10.0, math.nan, "BUY", volume=1000))
        self.assertIsNone(tradable_at_open(math.nan, 10.0, "BUY", volume=1000))
        # 未给涨跌停幅度且无代码 → 不可判定
        self.assertIsNone(tradable_at_open(10.0, 10.5, "BUY", volume=1000))
        # 未提供成交量 → 不可判定，不再静默放行
        self.assertIsNone(tradable_at_open(10.0, 10.5, "BUY", limit_pct=0.10))

    def test_volume_halt(self) -> None:
        # 成交量 0 视为停牌，不可成交
        self.assertFalse(tradable_at_open(10.0, 10.5, "BUY", limit_pct=0.10, volume=0))
        # 成交量缺失 → 不可判定，不假设可成交
        self.assertIsNone(tradable_at_open(10.0, 10.5, "BUY", limit_pct=0.10, volume=None))
        self.assertIsNone(
            tradable_at_open(10.0, 10.5, "BUY", limit_pct=0.10, volume=math.nan)
        )
        # 成交量正常 → 可判定
        self.assertTrue(tradable_at_open(10.0, 10.5, "BUY", limit_pct=0.10, volume=1000))

    def test_unknown_side(self) -> None:
        self.assertIsNone(tradable_at_open(10.0, 10.5, "HOLD", volume=1000))
        self.assertIsNone(tradable_at_open(10.0, 10.5, "", volume=1000))


# ---------------------------------------------------------------------------
# 回测回归：cost_model=None 与旧输出完全一致
# ---------------------------------------------------------------------------


def _make_px(n_days: int = 80, n_symbols: int = 5) -> pd.DataFrame:
    """构造确定性价格面板（无随机数），用于回测回归。"""
    dates = pd.date_range("2025-01-01", periods=n_days, freq="B")
    symbols = [f"S{i:03d}" for i in range(n_symbols)]
    matrix = []
    for t in range(n_days):
        row = []
        for k in range(n_symbols):
            price = 100.0 * (1.001 ** t) * (1.0 + 0.002 * ((k + t) % 3 - 1))
            row.append(price)
        matrix.append(row)
    return pd.DataFrame(matrix, index=dates, columns=symbols)


def _momentum_strategy() -> dict:
    def fn(window: pd.DataFrame) -> pd.Series:
        last = window.iloc[-1]
        mean = window.mean()
        return last / mean

    return {"id": "mom", "name": "动量", "fn": fn, "ascending": False}


class TestBacktestRegression(unittest.TestCase):
    def setUp(self) -> None:
        self.px = _make_px()
        self.strategy = _momentum_strategy()

    def test_none_cost_model_matches_legacy_call(self) -> None:
        legacy = run_price_strategy(self.px, self.strategy)
        explicit_none = run_price_strategy(self.px, self.strategy, cost_model=None)
        self.assertEqual(legacy, explicit_none)
        # 默认旧输出不含成本口径字段
        self.assertNotIn("cost_assumptions", legacy)
        self.assertNotIn("execution_note", legacy)

    def test_result_shape_unchanged_when_none(self) -> None:
        res = run_price_strategy(self.px, self.strategy)
        expected_keys = {
            "ok", "id", "name", "source", "rule", "horizon", "start", "end",
            "eval_start", "eval_end", "strategy", "baseline", "excess_pct",
            "holdings", "history",
        }
        self.assertEqual(set(res.keys()), expected_keys)

    def test_cost_model_deducts_round_trip_cost(self) -> None:
        raw = run_price_strategy(self.px, self.strategy)
        cost = run_price_strategy(self.px, self.strategy, cost_model=CostModel())
        # 传入成本模型后写入成本口径字段
        assumptions = cost["cost_assumptions"]
        self.assertEqual(assumptions["method"], "per_trade_exact")
        self.assertEqual(assumptions["notional"], 1_000_000.0)
        for key, value in CostModel().to_dict().items():
            self.assertEqual(assumptions[key], value)
        self.assertIn("execution_note", cost)
        self.assertIn("cost_period_returns", cost)
        # 逐笔扣费后策略总收益应低于无成本口径
        self.assertLess(
            cost["strategy"]["total_return_pct"],
            raw["strategy"]["total_return_pct"],
        )
        # 基准组合未扣费，保持一致
        self.assertEqual(cost["baseline"], raw["baseline"])

    def test_run_all_price_passthrough(self) -> None:
        strategies = [self.strategy]
        raw = run_all_price(self.px, strategies)
        cost = run_all_price(self.px, strategies, cost_model=CostModel())
        self.assertEqual(len(raw), len(cost))
        self.assertNotIn("cost_assumptions", raw[0])
        self.assertIn("cost_assumptions", cost[0])
        self.assertEqual(cost[0]["cost_assumptions"]["method"], "per_trade_exact")


# ---------------------------------------------------------------------------
# 逐笔精确成本：2 只股票、2 个调仓期手算样例
# ---------------------------------------------------------------------------


def _hand_sample_px() -> pd.DataFrame:
    dates = pd.date_range("2025-01-01", periods=3, freq="B")
    return pd.DataFrame(
        {"A": [10.0, 11.0, 12.1], "B": [20.0, 20.0, 19.0]},
        index=dates,
    )


def _constant_strategy() -> dict:
    def fn(window: pd.DataFrame) -> pd.Series:
        return pd.Series({"A": 1.0, "B": 1.0})

    return {"id": "hand", "name": "手算样例", "fn": fn, "ascending": False}


def _reference_trade(pi: float, pj: float, budget: float, model: CostModel) -> dict:
    """独立参考实现：复算单只标的的整手股数、买卖 gross 与费用。"""
    exec_buy = pi * (1 + model.slippage)
    shares = round_lot(budget / exec_buy, model)
    gross_buy = shares * exec_buy
    buy = buy_cost(gross_buy, model)
    exec_sell = pj * (1 - model.slippage)
    gross_sell = shares * exec_sell
    sell = sell_proceeds(gross_sell, model)
    return {
        "exec_buy": exec_buy,
        "shares": shares,
        "gross_buy": gross_buy,
        "buy": buy,
        "exec_sell": exec_sell,
        "gross_sell": gross_sell,
        "sell": sell,
        "proceeds": sell.total,
    }


class TestPerTradeExactCost(unittest.TestCase):
    def setUp(self) -> None:
        self.px = _hand_sample_px()
        self.strategy = _constant_strategy()
        self.model = CostModel()
        # 手工核验过的逐期明细（notional = 10000，预算每只 5000）
        self.expected = [
            {  # 期 0：A 10→11，B 20→20
                "A": {"shares": 400, "gross_buy": 4002.0, "buy_fee": 5.040020,
                      "gross_sell": 4397.8, "sell_fee": 7.242878, "proceeds": 4390.557122},
                "B": {"shares": 200, "gross_buy": 4002.0, "buy_fee": 5.040020,
                      "gross_sell": 3998.0, "sell_fee": 7.038980, "proceeds": 3990.961020},
                "v_next": 10367.438102,
                "ret": 0.0367438102,
            },
            {  # 期 1：A 11→12.1，B 20→19
                "A": {"shares": 400, "gross_buy": 4402.2, "buy_fee": 5.044022,
                      "gross_sell": 4837.58, "sell_fee": 7.467166, "proceeds": 4830.112834},
                "B": {"shares": 200, "gross_buy": 4002.0, "buy_fee": 5.040020,
                      "gross_sell": 3798.1, "sell_fee": 6.937031, "proceeds": 3791.162969},
                "v_next": 10574.429863,
                "ret": 0.0199655652,
            },
        ]

    def test_period_returns_match_hand_calc(self) -> None:
        res = run_price_strategy(
            self.px, self.strategy, top_n=2, rebalance=1, min_history=0,
            cost_model=self.model, notional=10000.0,
        )
        rets = res["cost_period_returns"]
        self.assertEqual(len(rets), 2)
        self.assertAlmostEqual(rets[0], self.expected[0]["ret"], places=6)
        self.assertAlmostEqual(rets[1], self.expected[1]["ret"], places=6)

    def test_reference_trade_details(self) -> None:
        # 独立参考实现复算，逐只核对股数 / gross / 费用与手算值一致（容差 1e-6）
        prices = {"A": [10.0, 11.0, 12.1], "B": [20.0, 20.0, 19.0]}
        for k, period in enumerate(self.expected):
            budget = 10000.0 / 2 if k == 0 else period["v_next"] / 2
            for s in ("A", "B"):
                ref = _reference_trade(prices[s][k], prices[s][k + 1], budget, self.model)
                exp = period[s]
                self.assertEqual(ref["shares"], exp["shares"])
                self.assertAlmostEqual(ref["gross_buy"], exp["gross_buy"], places=6)
                self.assertAlmostEqual(ref["buy"].fee, exp["buy_fee"], places=6)
                self.assertAlmostEqual(ref["gross_sell"], exp["gross_sell"], places=6)
                self.assertAlmostEqual(ref["sell"].fee, exp["sell_fee"], places=6)
                self.assertAlmostEqual(ref["proceeds"], exp["proceeds"], places=6)

    def test_cost_components_actually_applied(self) -> None:
        pi, pj = 10.0, 11.0
        ref = _reference_trade(pi, pj, 5000.0, self.model)
        buy, sell = ref["buy"], ref["sell"]
        # 最低 5 元佣金生效：gross 4002 的原始佣金 1.0005 被抬高到 5 元
        self.assertEqual(buy.commission, 5.0)
        self.assertEqual(sell.commission, 5.0)
        # 印花税仅卖出：买入为 0，卖出大于 0
        self.assertEqual(buy.stamp, 0.0)
        self.assertGreater(sell.stamp, 0.0)
        # 过户费双边：买卖都大于 0
        self.assertGreater(buy.transfer, 0.0)
        self.assertGreater(sell.transfer, 0.0)
        # 滑点方向：买价高于参考价，卖价低于参考价
        self.assertGreater(ref["exec_buy"], pi)
        self.assertLess(ref["exec_sell"], pj)
        # 整手取整：股数为 100 的整数倍
        self.assertEqual(ref["shares"] % 100, 0)

    def test_final_nav_matches_reference(self) -> None:
        res = run_price_strategy(
            self.px, self.strategy, top_n=2, rebalance=1, min_history=0,
            cost_model=self.model, notional=10000.0,
        )
        # 期末组合价值 10574.429863 → NAV 1.057443（输出四舍五入到 4 位）
        self.assertEqual(res["strategy"]["nav"][-1], 1.0574)

    def test_lot_down_when_budget_binding(self) -> None:
        """预算卡在两手边界：费用使买入总额超预算 → 逐手减仓，现金不为负。"""
        dates = pd.date_range("2025-01-01", periods=3, freq="B")
        px = pd.DataFrame(
            {"A": [5.0, 5.5, 6.0], "B": [10.0, 10.5, 11.0]},
            index=dates,
        )
        strategy = {
            "id": "bound",
            "name": "预算边界",
            "fn": lambda w: pd.Series({"A": 1.0, "B": 1.0}),
            "ascending": False,
        }
        res = run_price_strategy(
            px, strategy, top_n=2, rebalance=1, min_history=0,
            cost_model=self.model, notional=4006.0,
        )

        # 独立参考循环（含「减一手直到总额 ≤ 预算」规则）
        value = 4006.0
        reference_rets: List[float] = []
        for k in range(2):
            px_i, px_j = px.iloc[k], px.iloc[k + 1]
            budget = value / 2
            proceeds = 0.0
            spent = 0.0
            held: Dict[str, int] = {}
            for s in ("A", "B"):
                exec_buy = float(px_i[s]) * (1 + self.model.slippage)
                shares = round_lot(budget / exec_buy, self.model)
                buy = None
                while shares > 0:
                    gross_buy = shares * exec_buy
                    candidate = buy_cost(gross_buy, self.model)
                    if candidate.total <= budget + 1e-6:
                        buy = candidate
                        break
                    shares -= self.model.lot_size
                if shares <= 0 or buy is None:
                    held[s] = 0
                    continue
                # 买入总支出必须 ≤ 该只预算
                self.assertLessEqual(buy.total, budget + 1e-6)
                spent += buy.total
                exec_sell = float(px_j[s]) * (1 - self.model.slippage)
                gross_sell = shares * exec_sell
                sell = sell_proceeds(gross_sell, self.model)
                proceeds += sell.total
                held[s] = shares
            # 每期现金 ≥ 0，不出现负现金 / 隐含杠杆
            cash = value - spent
            self.assertGreaterEqual(cash, -1e-6)
            value_next = proceeds + cash
            reference_rets.append(value_next / value - 1.0)
            value = value_next
            # 减仓生效：A 由 4 手降到 3 手（300 股），B 由 2 手降到 1 手（100 股）
            if k == 0:
                self.assertEqual(held["A"], 300)
                self.assertEqual(held["B"], 100)

        self.assertEqual(len(res["cost_period_returns"]), 2)
        for got, exp in zip(res["cost_period_returns"], reference_rets):
            self.assertAlmostEqual(got, exp, places=6)


if __name__ == "__main__":
    unittest.main()
