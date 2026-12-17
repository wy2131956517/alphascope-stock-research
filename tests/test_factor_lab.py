"""factor_lab 因子实验室单元测试（标准库 unittest，无网络、无随机性）。

运行：
    .venv\\Scripts\\python.exe -m unittest discover -s tests -v
"""

from __future__ import annotations

import sys
import unittest
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from stock_research.research import (  # noqa: E402
    factor_decay,
    neutralize,
    newey_west_se,
    newey_west_tstat,
    quantile_returns,
    rank_ic,
    standardize,
    turnover,
    winsorize,
)


def _panel(factor: list, ret: list, dates: list, symbols: list) -> pd.Series:
    index = pd.MultiIndex.from_arrays([dates, symbols], names=["date", "symbol"])
    return pd.Series(factor, index=index, name="factor"), pd.Series(
        ret, index=index, name="ret"
    )


class TestWinsorize(unittest.TestCase):
    def test_mad_clips_outlier(self) -> None:
        s = pd.Series([1.0, 2.0, 3.0, 4.0, 100.0])
        out = winsorize(s, method="mad", mad_k=5.0)
        # 中位数 3，MAD=1，scale=1.4826，上界 3+5*1.4826
        expected_upper = 3.0 + 5.0 * 1.4826
        self.assertAlmostEqual(out.iloc[-1], expected_upper, places=6)
        # 未越界的样本保持原值
        self.assertAlmostEqual(out.iloc[0], 1.0)
        self.assertAlmostEqual(out.iloc[2], 3.0)

    def test_quantile_clips_both_sides(self) -> None:
        s = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0])
        out = winsorize(s, method="quantile", quantile_low=0.2, quantile_high=0.8)
        # 20% 分位 1.8，80% 分位 4.2
        self.assertAlmostEqual(out.iloc[0], 1.8)
        self.assertAlmostEqual(out.iloc[-1], 4.2)
        self.assertAlmostEqual(out.iloc[1], 2.0)

    def test_all_nan_preserved(self) -> None:
        s = pd.Series([np.nan, np.nan])
        out = winsorize(s)
        self.assertTrue(out.isna().all())

    def test_constant_column_not_modified_values(self) -> None:
        s = pd.Series([5.0, 5.0, 5.0])
        out = winsorize(s, method="mad")
        pd.testing.assert_series_equal(out, s)

    def test_input_not_mutated(self) -> None:
        s = pd.Series([1.0, 2.0, 3.0, 100.0])
        snapshot = s.copy()
        winsorize(s)
        pd.testing.assert_series_equal(s, snapshot)


class TestStandardize(unittest.TestCase):
    def test_zscore_hand_computed(self) -> None:
        s = pd.Series([0.0, 1.0, 2.0])
        out = standardize(s)
        expected = pd.Series([-1.0, 0.0, 1.0])
        pd.testing.assert_series_equal(out, expected, atol=1e-12)

    def test_constant_column_becomes_zero(self) -> None:
        s = pd.Series([5.0, 5.0, 5.0])
        out = standardize(s)
        self.assertTrue((out.dropna() == 0.0).all())

    def test_all_nan(self) -> None:
        s = pd.Series([np.nan, np.nan])
        out = standardize(s)
        self.assertTrue(out.isna().all())

    def test_input_not_mutated(self) -> None:
        s = pd.Series([1.0, 2.0, 3.0])
        snapshot = s.copy()
        standardize(s)
        pd.testing.assert_series_equal(s, snapshot)


class TestNeutralize(unittest.TestCase):
    def test_industry_dummy_residuals(self) -> None:
        # A 组 1,2；B 组 3,4；组内均值 1.5 / 3.5，残差 ±0.5
        factor = pd.Series([1.0, 2.0, 3.0, 4.0])
        industry = pd.Series(["A", "A", "B", "B"])
        out = neutralize(factor, industry=industry)
        expected = pd.Series([-0.5, 0.5, -0.5, 0.5])
        pd.testing.assert_series_equal(out, expected, atol=1e-10)

    def test_market_cap_residuals_near_zero(self) -> None:
        cap = pd.Series([np.exp(1.0), np.exp(2.0), np.exp(3.0), np.exp(4.0)])
        factor = np.log(cap)
        out = neutralize(factor, market_cap=cap)
        self.assertTrue(np.nanmax(np.abs(out)) < 1e-10)

    def test_missing_rows_keep_nan(self) -> None:
        factor = pd.Series([1.0, np.nan, 3.0, 4.0])
        industry = pd.Series(["A", "A", None, "B"])
        out = neutralize(factor, industry=industry)
        self.assertTrue(np.isnan(out.iloc[1]))
        self.assertTrue(np.isnan(out.iloc[2]))
        self.assertFalse(np.isnan(out.iloc[0]))
        self.assertFalse(np.isnan(out.iloc[3]))

    def test_non_positive_cap_keeps_nan(self) -> None:
        factor = pd.Series([1.0, 2.0, 3.0])
        cap = pd.Series([100.0, 0.0, -5.0])
        out = neutralize(factor, market_cap=cap)
        self.assertFalse(np.isnan(out.iloc[0]))
        self.assertTrue(np.isnan(out.iloc[1]))
        self.assertTrue(np.isnan(out.iloc[2]))

    def test_input_not_mutated(self) -> None:
        factor = pd.Series([1.0, 2.0, 3.0])
        industry = pd.Series(["A", "B", "B"])
        cap = pd.Series([10.0, 20.0, 30.0])
        f_snap, i_snap, c_snap = factor.copy(), industry.copy(), cap.copy()
        neutralize(factor, industry=industry, market_cap=cap)
        pd.testing.assert_series_equal(factor, f_snap)
        pd.testing.assert_series_equal(industry, i_snap)
        pd.testing.assert_series_equal(cap, c_snap)


class TestRankIC(unittest.TestCase):
    def test_perfect_positive_spearman(self) -> None:
        factor = pd.Series([1.0, 2.0, 3.0, 4.0])
        ret = pd.Series([2.0, 4.0, 6.0, 8.0])
        res = rank_ic(factor, ret)
        self.assertAlmostEqual(res["ic_mean"], 1.0)
        self.assertEqual(res["n_periods"], 1)
        self.assertTrue(np.isnan(res["ic_ir"]))

    def test_perfect_negative_spearman(self) -> None:
        factor = pd.Series([4.0, 3.0, 2.0, 1.0])
        ret = pd.Series([1.0, 2.0, 3.0, 4.0])
        res = rank_ic(factor, ret)
        self.assertAlmostEqual(res["ic_mean"], -1.0)

    def test_panel_two_periods(self) -> None:
        factor, ret = _panel(
            [1.0, 2.0, 3.0, 1.0, 2.0, 3.0],
            [3.0, 2.0, 1.0, 1.0, 2.0, 3.0],
            [0, 0, 0, 1, 1, 1],
            ["a", "b", "c", "a", "b", "c"],
        )
        res = rank_ic(factor, ret)
        ic_by_date = res["ic_by_date"]
        self.assertAlmostEqual(ic_by_date.loc[0, "ic"], -1.0)
        self.assertAlmostEqual(ic_by_date.loc[1, "ic"], 1.0)
        self.assertEqual(res["n_periods"], 2)
        self.assertAlmostEqual(res["ic_mean"], 0.0)
        # [-1, 1] 的样本标准差（ddof=1）为 sqrt(2)
        self.assertAlmostEqual(res["ic_std"], np.sqrt(2.0))
        self.assertAlmostEqual(res["ic_ir"], 0.0)

    def test_insufficient_pairs_returns_nan(self) -> None:
        factor = pd.Series([1.0])
        ret = pd.Series([2.0])
        res = rank_ic(factor, ret)
        self.assertTrue(np.isnan(res["ic_mean"]))
        self.assertEqual(res["n_periods"], 0)

    def test_constant_factor_ic_nan(self) -> None:
        factor = pd.Series([3.0, 3.0, 3.0])
        ret = pd.Series([1.0, 2.0, 3.0])
        res = rank_ic(factor, ret)
        self.assertTrue(np.isnan(res["ic_by_date"]["ic"].iloc[0]))

    def test_nan_rows_dropped(self) -> None:
        factor = pd.Series([1.0, np.nan, 3.0, 4.0])
        ret = pd.Series([2.0, 4.0, np.nan, 8.0])
        res = rank_ic(factor, ret)
        # 仅第 1、4 对有效
        self.assertEqual(res["ic_by_date"]["n"].iloc[0], 2)

    def test_input_not_mutated(self) -> None:
        factor = pd.Series([1.0, 2.0, 3.0])
        ret = pd.Series([3.0, 2.0, 1.0])
        f_snap, r_snap = factor.copy(), ret.copy()
        rank_ic(factor, ret)
        pd.testing.assert_series_equal(factor, f_snap)
        pd.testing.assert_series_equal(ret, r_snap)


class TestQuantileReturns(unittest.TestCase):
    def test_five_quantiles_hand_computed(self) -> None:
        factor = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0])
        ret = pd.Series([0.01, 0.02, 0.03, 0.04, 0.05])
        res = quantile_returns(factor, ret, n_quantiles=5)
        q = res["quantile_returns"]
        self.assertEqual(res["n_quantiles"], 5)
        self.assertAlmostEqual(q.loc[1, "mean_return"], 0.01)
        self.assertAlmostEqual(q.loc[5, "mean_return"], 0.05)
        self.assertEqual(q.loc[1, "n"], 1)
        self.assertEqual(q.loc[5, "n"], 1)
        self.assertAlmostEqual(res["long_short"]["long_short_mean"], 0.04)
        self.assertEqual(res["long_short"]["bottom"], 1)
        self.assertEqual(res["long_short"]["top"], 5)

    def test_panel_quantile_returns(self) -> None:
        factor, ret = _panel(
            [1.0, 2.0, 3.0, 1.0, 2.0, 3.0],
            [0.01, 0.02, 0.03, 0.03, 0.02, 0.01],
            [0, 0, 0, 1, 1, 1],
            ["a", "b", "c", "a", "b", "c"],
        )
        res = quantile_returns(factor, ret, n_quantiles=3)
        q = res["quantile_returns"]
        # Q1 每期因子最低：d0 0.01，d1 0.03 → 跨期平均 0.02
        self.assertAlmostEqual(q.loc[1, "mean_return"], 0.02)
        # Q3：d0 0.03，d1 0.01 → 0.02
        self.assertAlmostEqual(q.loc[3, "mean_return"], 0.02)
        self.assertAlmostEqual(res["long_short"]["long_short_mean"], 0.0)

    def test_all_nan_factor(self) -> None:
        factor = pd.Series([np.nan, np.nan, np.nan])
        ret = pd.Series([1.0, 2.0, 3.0])
        res = quantile_returns(factor, ret, n_quantiles=3)
        self.assertTrue(res["quantile_returns"]["mean_return"].isna().all())
        self.assertTrue(np.isnan(res["long_short"]["long_short_mean"]))

    def test_input_not_mutated(self) -> None:
        factor = pd.Series([1.0, 2.0, 3.0, 4.0])
        ret = pd.Series([4.0, 3.0, 2.0, 1.0])
        f_snap, r_snap = factor.copy(), ret.copy()
        quantile_returns(factor, ret, n_quantiles=2)
        pd.testing.assert_series_equal(factor, f_snap)
        pd.testing.assert_series_equal(ret, r_snap)


class TestFactorDecay(unittest.TestCase):
    def test_two_horizons_ic(self) -> None:
        factor = pd.Series([1.0, 2.0, 3.0, 4.0])
        ret5 = pd.Series([2.0, 4.0, 6.0, 8.0])  # 完全正相关
        ret10 = pd.Series([8.0, 6.0, 4.0, 2.0])  # 完全负相关
        res = factor_decay(factor, {5: ret5, 10: ret10})
        df = res["by_horizon"]
        self.assertAlmostEqual(df.loc[5, "ic_mean"], 1.0)
        self.assertAlmostEqual(df.loc[10, "ic_mean"], -1.0)
        self.assertEqual(df.loc[5, "n_pairs"], 4)

    def test_empty_horizon(self) -> None:
        factor = pd.Series([np.nan, np.nan])
        res = factor_decay(factor, {5: pd.Series([np.nan, np.nan])})
        self.assertTrue(np.isnan(res["by_horizon"].loc[5, "ic_mean"]))


class TestTurnover(unittest.TestCase):
    def test_two_periods_hand_computed(self) -> None:
        index = pd.MultiIndex.from_arrays(
            [[0, 0, 0, 1, 1, 1], ["a", "b", "c", "b", "c", "d"]],
            names=["date", "symbol"],
        )
        series = pd.Series([3.0, 2.0, 1.0, 3.0, 2.0, 1.0], index=index)
        res = turnover(series, top_n=3)
        tp = res["turnover_by_period"]
        # 首期无上期
        self.assertTrue(np.isnan(tp.loc[0, "added"]))
        # 第二期：持仓 {b,c,d}，上期 {a,b,c}
        self.assertEqual(tp.loc[1, "added"], 1)
        self.assertEqual(tp.loc[1, "removed"], 1)
        self.assertAlmostEqual(tp.loc[1, "one_way_turnover"], 1.0 / 3.0)
        self.assertAlmostEqual(tp.loc[1, "two_way_turnover"], 2.0 / 6.0)
        self.assertAlmostEqual(res["mean_one_way"], 1.0 / 3.0)
        self.assertAlmostEqual(res["mean_two_way"], 2.0 / 6.0)

    def test_membership_nonzero(self) -> None:
        index = pd.MultiIndex.from_arrays(
            [[0, 0, 1, 1], ["a", "b", "b", "c"]], names=["date", "symbol"]
        )
        series = pd.Series([1.0, 0.0, 1.0, 1.0], index=index)
        res = turnover(series)
        tp = res["turnover_by_period"]
        # 上期 {a}，本期 {b, c}：新进 2，退出 1
        self.assertEqual(tp.loc[1, "added"], 2)
        self.assertEqual(tp.loc[1, "removed"], 1)

    def test_single_period_turnover_nan(self) -> None:
        series = pd.Series([1.0, 2.0, 3.0])
        res = turnover(series)
        self.assertTrue(np.isnan(res["mean_one_way"]))
        self.assertTrue(np.isnan(res["mean_two_way"]))

    def test_input_not_mutated(self) -> None:
        index = pd.MultiIndex.from_arrays(
            [[0, 0, 1, 1], ["a", "b", "b", "c"]], names=["date", "symbol"]
        )
        series = pd.Series([1.0, 2.0, 3.0, 4.0], index=index)
        snap = series.copy()
        turnover(series, top_n=2)
        pd.testing.assert_series_equal(series, snap)


class TestDataFrameInput(unittest.TestCase):
    """带 date/symbol 列的 DataFrame 面板形态。"""

    def _frame(self) -> pd.DataFrame:
        return pd.DataFrame(
            {
                "date": [0, 0, 0, 1, 1, 1],
                "symbol": ["a", "b", "c", "a", "b", "c"],
                "factor": [1.0, 2.0, 3.0, 1.0, 2.0, 3.0],
                "forward_return": [3.0, 2.0, 1.0, 1.0, 2.0, 3.0],
            }
        )

    def test_rank_ic_dataframe_form(self) -> None:
        res = rank_ic(self._frame(), None)
        self.assertAlmostEqual(res["ic_by_date"].loc[0, "ic"], -1.0)
        self.assertAlmostEqual(res["ic_by_date"].loc[1, "ic"], 1.0)
        self.assertEqual(res["n_periods"], 2)

    def test_quantile_returns_dataframe_form(self) -> None:
        res = quantile_returns(self._frame(), None, n_quantiles=3)
        q = res["quantile_returns"]
        # Q1：d0 ret 3、d1 ret 1 → 均值 2.0；Q3：d0 ret 1、d1 ret 3 → 2.0
        self.assertAlmostEqual(q.loc[1, "mean_return"], 2.0)
        self.assertAlmostEqual(q.loc[3, "mean_return"], 2.0)

    def test_turnover_dataframe_form(self) -> None:
        frame = pd.DataFrame(
            {
                "date": [0, 0, 0, 1, 1, 1],
                "symbol": ["a", "b", "c", "b", "c", "d"],
                "value": [3.0, 2.0, 1.0, 3.0, 2.0, 1.0],
            }
        )
        res = turnover(frame, top_n=3)
        tp = res["turnover_by_period"]
        self.assertEqual(tp.loc[1, "added"], 1)
        self.assertEqual(tp.loc[1, "removed"], 1)

    def test_dataframe_missing_column_raises(self) -> None:
        frame = pd.DataFrame(
            {"date": [0], "symbol": ["a"], "factor": [1.0]}
        )
        with self.assertRaises(ValueError):
            rank_ic(frame, None)


class TestNeweyWest(unittest.TestCase):
    def test_lag1_hand_computed(self) -> None:
        # x = [0, 1, 0, 1, 0]，n=5，均值 m=0.4
        # 偏差 d = [-0.4, 0.6, -0.4, 0.6, -0.4]
        # γ0 = Σd²/n = 1.2/5 = 0.24
        # γ1 = Σ_{t=1..4} d_t·d_{t-1}/n = (-0.24*4)/5 = -0.192
        # L=1，Bartlett 权重 1-1/(1+1)=0.5
        # V = γ0 + 2*0.5*γ1 = 0.24 - 0.192 = 0.048
        # SE = sqrt(V/n) = sqrt(0.048/5) = sqrt(0.0096)
        x = [0.0, 1.0, 0.0, 1.0, 0.0]
        nw = newey_west_se(x, lags=1)
        expected_se = float(np.sqrt(0.048 / 5.0))
        self.assertEqual(nw["lags"], 1.0)
        self.assertAlmostEqual(nw["variance"], 0.048, places=12)
        self.assertAlmostEqual(nw["se"], expected_se, places=12)
        self.assertAlmostEqual(
            newey_west_tstat(x, lags=1), 0.4 / expected_se, places=12
        )

    def test_ordinary_t_hand_computed(self) -> None:
        # 普通 t = m / (sd(ddof=1)/sqrt(n))
        # 同上样本：sd = sqrt(1.2/4) = sqrt(0.3)，SE = sd/sqrt(5)
        x = [0.0, 1.0, 0.0, 1.0, 0.0]
        arr = np.asarray(x, dtype=float)
        sd = arr.std(ddof=1)
        expected_t = arr.mean() / (sd / np.sqrt(len(arr)))
        # rank_ic 口径下普通 t 与手算一致
        factor, ret = _panel(
            [1.0, 2.0, 3.0] * 2 + [1.0, 2.0, 3.0],
            [1.0, 2.0, 3.0] * 2 + [3.0, 2.0, 1.0],
            [0, 0, 0, 1, 1, 1, 2, 2, 2],
            ["a", "b", "c"] * 3,
        )
        res = rank_ic(factor, ret)
        # ICs = [1, 1, -1]：均值 1/3；样本标准差 sd = sqrt(8/3 / 2) = 2/sqrt(3)
        # t = mean / (sd/sqrt(3)) = (1/3) / (2/3) = 0.5
        self.assertAlmostEqual(res["ic_std"], 2.0 / np.sqrt(3.0))
        self.assertAlmostEqual(res["t_stat"], 0.5)

    def test_auto_lag_formula(self) -> None:
        # L = floor(4*(n/100)^(2/9))，截断到 n-1
        self.assertEqual(newey_west_se([0.1] * 100)["lags"], 4.0)
        # n=50：4*(0.5)^(2/9) ≈ 3.428 → 3
        self.assertEqual(newey_west_se([0.1] * 50)["lags"], 3.0)
        # n=2：截断到 1，NW 方差因 n<3 返回 NaN
        nw = newey_west_se([0.1, 0.2])
        self.assertEqual(nw["lags"], 1.0)
        self.assertTrue(np.isnan(nw["se"]))
        self.assertTrue(np.isnan(newey_west_tstat([0.1, 0.2])))

    def test_constant_series_nan(self) -> None:
        x = [0.2, 0.2, 0.2, 0.2]
        nw = newey_west_se(x)
        self.assertTrue(np.isnan(nw["se"]))
        self.assertTrue(np.isnan(newey_west_tstat(x)))

    def test_all_nan(self) -> None:
        x = [np.nan, np.nan, np.nan]
        nw = newey_west_se(x)
        self.assertTrue(np.isnan(nw["se"]))
        self.assertTrue(np.isnan(newey_west_tstat(x)))


class TestRankICAnnualized(unittest.TestCase):
    def test_annualized_ir_and_t_stats(self) -> None:
        # 三期 IC：前两期完全正相关，第三期完全负相关 → ICs [1, 1, -1]
        factor, ret = _panel(
            [1.0, 2.0, 3.0] * 3,
            [1.0, 2.0, 3.0, 1.0, 2.0, 3.0, 3.0, 2.0, 1.0],
            [0, 0, 0, 1, 1, 1, 2, 2, 2],
            ["a", "b", "c"] * 3,
        )
        res = rank_ic(factor, ret)
        self.assertAlmostEqual(res["ic_mean"], 1.0 / 3.0)
        # ICs [1, 1, -1]：样本标准差 sd = 2/sqrt(3)
        self.assertAlmostEqual(res["ic_std"], 2.0 / np.sqrt(3.0))
        expected_ir = (1.0 / 3.0) / (2.0 / np.sqrt(3.0))
        self.assertAlmostEqual(res["ic_ir"], expected_ir)
        # 年化 IR = IR * sqrt(252)
        self.assertAlmostEqual(
            res["ir_annualized"], expected_ir * np.sqrt(252.0)
        )
        self.assertIn("t_stat", res)
        self.assertIn("t_stat_nw", res)
        self.assertIn("nw_lags", res)
        # NW t 值与独立函数一致
        ics = res["ic_by_date"]["ic"].tolist()
        self.assertAlmostEqual(res["t_stat_nw"], newey_west_tstat(ics))

    def test_no_annualization_when_none(self) -> None:
        factor, ret = _panel(
            [1.0, 2.0, 3.0] * 2,
            [1.0, 2.0, 3.0, 3.0, 2.0, 1.0],
            [0, 0, 0, 1, 1, 1],
            ["a", "b", "c"] * 2,
        )
        res = rank_ic(factor, ret, periods_per_year=None)
        self.assertTrue(np.isnan(res["ir_annualized"]))

    def test_factor_decay_carries_new_columns(self) -> None:
        factor = pd.Series([1.0, 2.0, 3.0, 4.0])
        ret5 = pd.Series([2.0, 4.0, 6.0, 8.0])
        ret10 = pd.Series([8.0, 6.0, 4.0, 2.0])
        res = factor_decay(factor, {5: ret5, 10: ret10})
        df = res["by_horizon"]
        for col in ("ir_annualized", "t_stat", "t_stat_nw", "nw_lags"):
            self.assertIn(col, df.columns)


class TestNeutralizeCollinearity(unittest.TestCase):
    def test_industry_cap_perfectly_collinear_warns(self) -> None:
        # 同一行业内市值相同 → log 市值是截距与行业哑变量的线性组合，秩亏
        factor = pd.Series([1.0, 2.0, 3.0, 4.0])
        industry = pd.Series(["A", "A", "B", "B"])
        cap = pd.Series([100.0, 100.0, 200.0, 200.0])
        with self.assertWarns(RuntimeWarning):
            out = neutralize(factor, industry=industry, market_cap=cap)
        # 告警不改变数值结果：与关闭告警时一致
        out_ref = neutralize(
            factor, industry=industry, market_cap=cap, warn_collinear=False
        )
        pd.testing.assert_series_equal(out, out_ref, atol=1e-10)

    def test_constant_market_cap_warns(self) -> None:
        # 市值全相同 → log 市值与截距共线
        factor = pd.Series([1.0, 2.0, 3.0, 4.0])
        cap = pd.Series([100.0, 100.0, 100.0, 100.0])
        with self.assertWarns(RuntimeWarning):
            neutralize(factor, market_cap=cap)

    def test_full_rank_no_warning(self) -> None:
        factor = pd.Series([1.0, 2.0, 3.0, 4.0])
        industry = pd.Series(["A", "A", "B", "B"])
        cap = pd.Series([100.0, 150.0, 200.0, 250.0])
        with warnings.catch_warnings(record=True) as record:
            warnings.simplefilter("always")
            neutralize(factor, industry=industry, market_cap=cap)
        self.assertFalse(
            any(issubclass(w.category, RuntimeWarning) for w in record)
        )

    def test_single_industry_no_dummy_no_warning(self) -> None:
        # 单一行业时 get_dummies(drop_first=True) 不产生哑变量列，
        # 设计矩阵仅截距 + log 市值，不构成秩亏，不触发告警。
        factor = pd.Series([1.0, 2.0, 3.0, 4.0])
        industry = pd.Series(["A", "A", "A", "A"])
        cap = pd.Series([100.0, 150.0, 200.0, 250.0])
        with warnings.catch_warnings(record=True) as record:
            warnings.simplefilter("always")
            neutralize(factor, industry=industry, market_cap=cap)
        self.assertFalse(
            any(issubclass(w.category, RuntimeWarning) for w in record)
        )


if __name__ == "__main__":
    unittest.main()
