"""factor_lab 因子实验室：纯函数式因子预处理、IC、分层收益、衰减与换手工具。

口径约定（全部函数通用）
- 仅依赖 pandas / numpy；不联网、无随机性。
- 所有函数均不修改入参：内部先复制再计算，返回新的 Series / DataFrame / dict。
- NaN 显式处理：因子或收益为 NaN 的行在对齐、回归、相关性、分组时被剔除；
  结果中原本缺失的位置在返回 Series 中保留 NaN。

支持两种输入形态
- 单期截面（1 级索引）：``pd.Series``，索引为证券代码 symbol，值为因子值 / 收益。
- 多期面板（2 级 MultiIndex，顺序固定为 ``(date, symbol)``）：``pd.Series``，
  两级索引分别为日期与证券代码；因子与收益按索引对齐。

返回结构固定（可直接 JSON 化；DataFrame 可通过 ``.to_dict()`` 序列化）：
- 统计量 dict 内浮点数为 Python ``float``（NaN 时为 ``float('nan')``）；
- 每期 / 分层明细放在 DataFrame 中，索引与列名见各函数 docstring。
"""

from __future__ import annotations

import warnings
from typing import Dict, Optional

import numpy as np
import pandas as pd

__all__ = [
    "winsorize",
    "standardize",
    "neutralize",
    "rank_ic",
    "quantile_returns",
    "factor_decay",
    "turnover",
    "newey_west_se",
    "newey_west_tstat",
]

_DATE_COL = "date"
_SYMBOL_COL = "symbol"
_FACTOR_COL = "factor"
_RETURN_COL = "forward_return"


# --------------------------------------------------------------------------- #
# 内部辅助
# --------------------------------------------------------------------------- #
def _corr(x: pd.Series, y: pd.Series, method: str) -> float:
    """计算两列的相关系数；样本不足 2 对或任一列为常数时返回 NaN。"""
    mask = x.notna() & y.notna()
    xv, yv = x[mask], y[mask]
    if len(xv) < 2:
        return float("nan")
    if method == "spearman":
        xr = xv.rank(method="average")
        yr = yv.rank(method="average")
        if xr.std(ddof=1) == 0 or yr.std(ddof=1) == 0:
            return float("nan")
        return float(np.corrcoef(xr.values, yr.values)[0, 1])
    # pearson
    if xv.std(ddof=1) == 0 or yv.std(ddof=1) == 0:
        return float("nan")
    return float(np.corrcoef(xv.values, yv.values)[0, 1])


def _clean_numeric(values) -> np.ndarray:
    """把入参转为去 NaN 的一维 float numpy 数组。"""
    arr = np.asarray(values, dtype=float)
    return arr[~np.isnan(arr)]


def _auto_nw_lag(n: int) -> int:
    """Newey-West 自动滞后阶数：floor(4*(n/100)^(2/9))，截断到 n-1。"""
    if n <= 1:
        return 0
    return min(n - 1, int(np.floor(4.0 * (n / 100.0) ** (2.0 / 9.0))))


def newey_west_se(values, lags: Optional[int] = None) -> Dict[str, float]:
    """Bartlett 核 Newey-West 均值标准误。

    口径（与 statsmodels 默认一致）：
    - 自协方差 ``γ_l`` 用有偏估计，分母为 ``n``（不是 n-l）；
    - 长期方差 ``V = γ0 + 2 * Σ_{l=1..L} (1 - l/(L+1)) * γ_l``；
    - 均值标准误 ``SE = sqrt(V / n)``。

    Parameters
    ----------
    values:
        一维时间序列（如各期 IC），pandas Series / 列表 / numpy 数组均可，
        NaN 先剔除。
    lags:
        滞后阶数 L；None 时用自动公式 ``floor(4*(n/100)^(2/9))``，并截断到
        ``n-1``。

    Returns
    -------
    dict
        - ``"se"``：NW 均值标准误；``n<3`` 或方差 <= 0 时为 NaN。
        - ``"variance"``：长期方差 V（未除 n）。
        - ``"lags"``：实际使用的滞后阶数。
    """
    arr = _clean_numeric(values)
    n = len(arr)

    if lags is None:
        lag = _auto_nw_lag(n)
    else:
        lag = int(lags)
        lag = max(0, min(lag, n - 1))

    if n < 3:
        return {"se": float("nan"), "variance": float("nan"), "lags": float(lag)}

    mean = float(arr.mean())
    d = arr - mean
    gamma0 = float(np.dot(d, d) / n)
    long_var = gamma0
    for l in range(1, lag + 1):
        gamma_l = float(np.dot(d[l:], d[:-l]) / n)
        weight = 1.0 - l / (lag + 1)
        long_var += 2.0 * weight * gamma_l

    if long_var <= 0 or np.isnan(long_var):
        return {"se": float("nan"), "variance": float(long_var), "lags": float(lag)}

    se = float(np.sqrt(long_var / n))
    return {"se": se, "variance": float(long_var), "lags": float(lag)}


def newey_west_tstat(values, lags: Optional[int] = None) -> float:
    """Newey-West 稳健 t 值：``均值 / NW 标准误``；SE 为 NaN 或 0 时返回 NaN。"""
    arr = _clean_numeric(values)
    nw = newey_west_se(arr, lags=lags)
    if len(arr) == 0 or np.isnan(nw["se"]) or nw["se"] == 0:
        return float("nan")
    return float(arr.mean() / nw["se"])


def _panel_to_frame(factor, forward_return) -> pd.DataFrame:
    """把因子 / 收益对齐为统一面板 DataFrame。

    支持两种入参组合：
    - ``factor`` / ``forward_return`` 均为 Series：按索引对齐，1 级索引为单期
      截面，2 级 MultiIndex 为多期面板；
    - ``factor`` 为 DataFrame：需含 ``date``、``symbol``、``factor``、
      ``forward_return`` 四列，``forward_return`` 入参被忽略。

    返回列：``date``、``symbol``、``factor``、``forward_return``；
    因子或收益为 NaN 的行已被剔除，索引重置为 0..n-1。
    """
    required = [_DATE_COL, _SYMBOL_COL, _FACTOR_COL, _RETURN_COL]
    if isinstance(factor, pd.DataFrame):
        missing = [c for c in required if c not in factor.columns]
        if missing:
            raise ValueError(f"DataFrame 缺少列: {missing}")
        panel = factor[required].copy()
    else:
        if not isinstance(factor, pd.Series):
            raise TypeError("factor 必须是 pandas Series 或 DataFrame")
        if not isinstance(forward_return, pd.Series):
            raise TypeError("forward_return 必须是 pandas Series")
        joined = pd.concat(
            [factor.rename(_FACTOR_COL), forward_return.rename(_RETURN_COL)], axis=1
        )
        if joined.index.nlevels == 2:
            joined.index.names = [_DATE_COL, _SYMBOL_COL]
            panel = joined.reset_index()
        elif joined.index.nlevels == 1:
            panel = joined.copy()
            panel[_DATE_COL] = 0
            panel[_SYMBOL_COL] = panel.index
            panel = panel.reset_index(drop=True)
        else:
            raise ValueError("索引层级只能为 1（单期）或 2（多期面板 date, symbol）")

    panel = panel.dropna(subset=[_FACTOR_COL, _RETURN_COL]).reset_index(drop=True)
    return panel


def _panel_from_series(s, value_col: str) -> pd.DataFrame:
    """把持仓 / 因子面板解析为带 date、symbol、value 列的 DataFrame。

    支持 1 级索引 Series（单期）、2 级 MultiIndex Series（多期面板），
    或含 ``date``、``symbol``、``value`` 三列的 DataFrame。
    """
    if isinstance(s, pd.DataFrame):
        required = [_DATE_COL, _SYMBOL_COL, value_col]
        missing = [c for c in required if c not in s.columns]
        if missing:
            raise ValueError(f"DataFrame 缺少列: {missing}")
        panel = s[required].copy()
    else:
        if not isinstance(s, pd.Series):
            raise TypeError("输入必须是 pandas Series 或 DataFrame")
        if s.index.nlevels == 2:
            s.index.names = [_DATE_COL, _SYMBOL_COL]
            panel = s.rename(value_col).reset_index()
        elif s.index.nlevels == 1:
            panel = s.rename(value_col).to_frame()
            panel[_DATE_COL] = 0
            panel[_SYMBOL_COL] = panel.index
            panel = panel.reset_index(drop=True)
        else:
            raise ValueError("索引层级只能为 1（单期）或 2（多期面板 date, symbol）")
    return panel


# --------------------------------------------------------------------------- #
# 预处理
# --------------------------------------------------------------------------- #
def _winsorize_1d(
    s: pd.Series,
    method: str,
    mad_k: float,
    quantile_low: float,
    quantile_high: float,
) -> pd.Series:
    out = s.copy()
    valid = out.dropna()
    if valid.empty:
        return out

    if method == "mad":
        med = float(valid.median())
        mad = float((valid - med).abs().median())
        scale = 1.4826 * mad
        if scale == 0:
            scale = float(valid.std(ddof=1))
        if scale > 0 and not np.isnan(scale):
            lower = med - mad_k * scale
            upper = med + mad_k * scale
            out = out.clip(lower=lower, upper=upper)
    else:
        lower = float(valid.quantile(quantile_low))
        upper = float(valid.quantile(quantile_high))
        if lower > upper:
            lower, upper = upper, lower
        out = out.clip(lower=lower, upper=upper)

    return out


def winsorize(
    s: pd.Series,
    method: str = "mad",
    mad_k: float = 5.0,
    quantile_low: float = 0.01,
    quantile_high: float = 0.99,
) -> pd.Series:
    """缩尾（截尾）处理，将极端值压到上下界内，NaN 原样保留。

    若输入为二维 MultiIndex ``(date, symbol)`` 面板，则严格按 ``date`` 分组做截面缩尾，
    避免跨日期前视泄露。
    """
    if not isinstance(s, pd.Series):
        raise TypeError("s 必须是 pandas Series")
    if method not in ("mad", "quantile"):
        raise ValueError('method 只能是 "mad" 或 "quantile"')
    if method == "quantile" and (not 0 <= quantile_low <= 1 or not 0 <= quantile_high <= 1):
        raise ValueError("分位数边界必须落在 [0, 1]")

    if isinstance(s.index, pd.MultiIndex) and s.index.nlevels == 2:
        return s.groupby(level=0, group_keys=False).apply(
            lambda g: _winsorize_1d(g, method, mad_k, quantile_low, quantile_high)
        )
    return _winsorize_1d(s, method, mad_k, quantile_low, quantile_high)


def _standardize_1d(s: pd.Series) -> pd.Series:
    out = s.copy()
    valid = out.dropna()
    if valid.empty:
        return out
    mu = float(valid.mean())
    sd = float(valid.std(ddof=1))
    if sd == 0 or np.isnan(sd):
        out.loc[out.notna()] = 0.0
        return out
    return (out - mu) / sd


def standardize(s: pd.Series) -> pd.Series:
    """Z-score 标准化：``(x - mean) / std``，样本标准差 ddof=1；NaN 原样保留。

    若输入为二维 MultiIndex ``(date, symbol)`` 面板，则严格按 ``date`` 分组做截面标准化，
    避免跨日期前视泄露；常数列（标准差为 0）有效位置置 0.0。
    """
    if not isinstance(s, pd.Series):
        raise TypeError("s 必须是 pandas Series")
    if isinstance(s.index, pd.MultiIndex) and s.index.nlevels == 2:
        return s.groupby(level=0, group_keys=False).apply(_standardize_1d)
    return _standardize_1d(s)


def neutralize(
    factor: pd.Series,
    industry: Optional[pd.Series] = None,
    market_cap: Optional[pd.Series] = None,
    warn_collinear: bool = True,
) -> pd.Series:
    """行业 + 市值中性化：对因子做线性回归，返回残差。

    回归设计矩阵：截距项 + 行业哑变量（``get_dummies`` 去首类避免共线性）
    + ``log(market_cap)``。残差 = 因子 - 拟合值。

    Parameters
    ----------
    factor:
        待中性化因子 Series，索引为证券代码（单期截面）。
    industry:
        与 factor 同索引的行业标签 Series（字符串 / 类别）。缺失行业的行，
        残差置 NaN。
    market_cap:
        与 factor 同索引的原始市值 Series。仅对 ``> 0`` 的市值取自然对数；
        市值为 NaN、0 或非正数的行，残差置 NaN。
    warn_collinear:
        为 True（默认）时，构造设计矩阵后检查列秩与条件数：若
        ``numpy.linalg.matrix_rank(X) < 列数`` 或条件数 > 1e10，抛出
        ``RuntimeWarning`` 提示秩亏 / 共线；数值结果仍按 ``lstsq`` 最小二乘
        给出，不发生改变。

    Returns
    -------
    pd.Series
        与 factor 同索引的残差 Series；因子缺失、行业缺失、市值缺失 / 非正
        的行均为 NaN。回归使用普通最小二乘（``np.linalg.lstsq``）。
    """
    if not isinstance(factor, pd.Series):
        raise TypeError("factor 必须是 pandas Series")

    out = factor.copy().astype(float)
    mask = factor.notna()

    if industry is not None:
        if not isinstance(industry, pd.Series):
            raise TypeError("industry 必须是 pandas Series")
        industry = industry.reindex(factor.index)
        mask &= industry.notna()

    if market_cap is not None:
        if not isinstance(market_cap, pd.Series):
            raise TypeError("market_cap 必须是 pandas Series")
        cap = market_cap.reindex(factor.index)
        mask &= cap.notna() & (cap > 0)

    result = pd.Series(np.nan, index=factor.index, dtype=float)
    keep_idx = factor.index[mask]
    if len(keep_idx) == 0:
        return result

    y = factor[mask].astype(float).values
    columns = [np.ones(len(keep_idx))]
    column_names = ["intercept"]

    if industry is not None:
        ind = industry[mask].astype(str)
        dummies = pd.get_dummies(ind, prefix="ind", drop_first=True).astype(float)
        columns.append(dummies.values)
        column_names.extend(dummies.columns)

    if market_cap is not None:
        log_cap = np.log(cap[mask].astype(float).values)
        columns.append(log_cap)
        column_names.append("log_market_cap")

    X = np.column_stack(columns)

    if warn_collinear:
        matrix_rank = int(np.linalg.matrix_rank(X))
        cond = float(np.linalg.cond(X))
        if matrix_rank < X.shape[1] or cond > 1e10:
            warnings.warn(
                "设计矩阵秩亏/共线（秩 {}/{} 列，条件数 {:.2e}），"
                "残差仍按 lstsq 最小二乘给出".format(
                    matrix_rank, X.shape[1], cond
                ),
                RuntimeWarning,
                stacklevel=2,
            )

    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    residual = y - X @ beta
    result.loc[keep_idx] = residual
    return result


# --------------------------------------------------------------------------- #
# 绩效评估
# --------------------------------------------------------------------------- #
def rank_ic(
    factor: pd.Series,
    forward_return: pd.Series,
    method: str = "spearman",
    periods_per_year: Optional[int] = 252,
) -> Dict[str, object]:
    """按日期分组计算因子 IC（信息系数）。

    支持单期截面（1 级索引）与多期面板（MultiIndex ``(date, symbol)``）；
    因子与收益按索引对齐，任一为 NaN 的行在每期内剔除。

    Parameters
    ----------
    factor:
        因子值 Series。
    forward_return:
        与 factor 对齐的远期收益 Series。
    method:
        ``"spearman"``（默认，秩相关）或 ``"pearson"``（皮尔逊相关）。
    periods_per_year:
        年化期数（默认 252 个交易日）；``ir_annualized`` =
        ``ic_ir * sqrt(periods_per_year)``。传 None 表示不年化，返回 NaN。

    Returns
    -------
    dict
        - ``"method"``：相关方法名。
        - ``"ic_by_date"``：DataFrame，索引为 date（单期时为 0），
          列 ``ic``（每期 IC）、``n``（本期有效样本数）。
        - ``"ic_mean"``：各期 IC 均值（仅对非 NaN IC 求平均）。
        - ``"ic_std"``：各期 IC 样本标准差（ddof=1）；少于 2 期为 NaN。
        - ``"ic_ir"``：IC 信息比率 = ``ic_mean / ic_std``（样本标准差，
          不做年化、不乘 ``sqrt(n)``）；少于 2 期或标准差为 0 时为 NaN。
        - ``"ir_annualized"``：年化 IR = ``ic_ir * sqrt(periods_per_year)``；
          ``periods_per_year=None`` 或 ``ic_ir`` 为 NaN 时为 NaN。
        - ``"n_periods"``：参与均值 / IR 计算的非 NaN IC 期数。
        - ``"t_stat"``：普通 t 值 = ``ic_mean / (ic_std / sqrt(n_periods))``；
          少于 2 期或标准差为 0 时为 NaN。
        - ``"t_stat_nw"``：Newey-West 稳健 t 值（Bartlett 核，自动滞后）；
          ``n<3`` 或 NW 方差 <= 0 时为 NaN。
        - ``"nw_lags"``：NW 实际使用的滞后阶数；无有效样本时为 NaN。
    """
    if method not in ("spearman", "pearson"):
        raise ValueError('method 只能是 "spearman" 或 "pearson"')

    panel = _panel_to_frame(factor, forward_return)
    rows = []
    for date, grp in panel.groupby(_DATE_COL, sort=True):
        ic = _corr(grp[_FACTOR_COL], grp[_RETURN_COL], method)
        rows.append({_DATE_COL: date, "ic": ic, "n": int(len(grp))})

    ic_by_date = pd.DataFrame(rows, columns=[_DATE_COL, "ic", "n"]).set_index(
        _DATE_COL
    )
    valid = ic_by_date["ic"].dropna()
    n_periods = int(len(valid))

    ic_mean = float(valid.mean()) if n_periods > 0 else float("nan")
    if n_periods >= 2:
        ic_std = float(valid.std(ddof=1))
        ic_ir = float(ic_mean / ic_std) if ic_std > 0 else float("nan")
        t_stat = (
            float(ic_mean / (ic_std / np.sqrt(n_periods)))
            if ic_std > 0
            else float("nan")
        )
    else:
        ic_std = float("nan")
        ic_ir = float("nan")
        t_stat = float("nan")

    if periods_per_year is None or np.isnan(ic_ir):
        ir_annualized = float("nan")
    else:
        ir_annualized = float(ic_ir * np.sqrt(periods_per_year))

    nw = newey_west_se(valid.values)
    t_stat_nw: float
    if np.isnan(nw["se"]) or nw["se"] == 0:
        t_stat_nw = float("nan")
    else:
        t_stat_nw = float(ic_mean / nw["se"])

    return {
        "method": method,
        "ic_by_date": ic_by_date,
        "ic_mean": ic_mean,
        "ic_std": ic_std,
        "ic_ir": ic_ir,
        "ir_annualized": ir_annualized,
        "n_periods": n_periods,
        "t_stat": t_stat,
        "t_stat_nw": t_stat_nw,
        "nw_lags": nw["lags"],
    }


def quantile_returns(
    factor: pd.Series,
    forward_return: pd.Series,
    n_quantiles: int = 5,
) -> Dict[str, object]:
    """按因子分层计算各组远期收益与多空收益。

    分组口径：每期内对因子做升序排名（``rank`` 平均秩），再按秩用
    ``qcut`` 切成 ``n_quantiles`` 组；**Q1 为因子最低组，Qn 为因子最高组**。
    某期样本不足以均匀切分某组时，``duplicates="drop"`` 允许组边界合并；
    该组在该期无样本时收益记为 NaN，不补零。

    Parameters
    ----------
    factor:
        因子值 Series（单期或面板）。
    forward_return:
        对齐的远期收益 Series。
    n_quantiles:
        分层数，默认 5，必须 ≥ 2。

    Returns
    -------
    dict
        - ``"n_quantiles"``：分层数。
        - ``"quantile_returns"``：DataFrame，索引为分层号 1..n，
          列 ``mean_return``（每期组内均值再跨期平均）、``n``（该组总样本数）。
        - ``"by_period"``：DataFrame，索引 date，列 q1..qn 为每期各组均值收益。
        - ``"long_short"``：dict，``bottom``=1、``top``=n、
          ``long_short_mean`` = 最高组 mean_return - 最低组 mean_return；
          任一为空时为 NaN。
    """
    if n_quantiles < 2:
        raise ValueError("n_quantiles 必须 ≥ 2")

    panel = _panel_to_frame(factor, forward_return)
    pieces = []
    for _, grp in panel.groupby(_DATE_COL, sort=True):
        grp = grp.copy()
        ranks = grp[_FACTOR_COL].rank(method="average")
        labels = pd.qcut(
            ranks, n_quantiles, labels=False, duplicates="drop"
        ).astype("Int64") + 1
        grp["quantile"] = labels
        pieces.append(grp)

    if pieces:
        by_period_all = pd.concat(pieces, ignore_index=True)
    else:
        by_period_all = pd.DataFrame(
            columns=[_DATE_COL, _SYMBOL_COL, _FACTOR_COL, _RETURN_COL, "quantile"]
        )

    # 每期组内均值，再跨期平均
    period_group_mean = by_period_all.groupby([_DATE_COL, "quantile"])[
        _RETURN_COL
    ].mean()
    by_period = period_group_mean.unstack("quantile")
    quantile_mean = by_period.mean(axis=0)
    counts = by_period_all.groupby("quantile").size()

    quantile_returns_df = pd.DataFrame(
        {
            "mean_return": quantile_mean.reindex(
                range(1, n_quantiles + 1)
            ),
            "n": counts.reindex(range(1, n_quantiles + 1), fill_value=0),
        }
    )

    bottom = 1
    top = n_quantiles
    bottom_mean = quantile_mean.get(bottom, float("nan"))
    top_mean = quantile_mean.get(top, float("nan"))
    if pd.isna(bottom_mean) or pd.isna(top_mean):
        long_short = float("nan")
    else:
        long_short = float(top_mean - bottom_mean)

    return {
        "n_quantiles": int(n_quantiles),
        "quantile_returns": quantile_returns_df,
        "by_period": by_period,
        "long_short": {
            "bottom": bottom,
            "top": top,
            "long_short_mean": long_short,
        },
    }


def factor_decay(
    factor: pd.Series,
    returns_by_horizon: Dict[int, pd.Series],
    periods_per_year: Optional[int] = 252,
) -> Dict[str, object]:
    """因子衰减：分别计算因子在不同远期 horizon 下的 IC。

    Parameters
    ----------
    factor:
        因子值 Series（单期或面板）。
    returns_by_horizon:
        映射 ``horizon（整数，如 5/10/20 个交易日） -> 对齐的远期收益 Series``。
        每个 horizon 内部复用 :func:`rank_ic`（默认 spearman）。
    periods_per_year:
        年化期数，透传给 :func:`rank_ic` 的 ``periods_per_year``；None 不年化。

    Returns
    -------
    dict
        - ``"by_horizon"``：DataFrame，索引 horizon，列 ``ic_mean``、
          ``ic_std``、``ic_ir``、``ir_annualized``、``n_periods``、
          ``n_pairs``（该 horizon 有效样本总数）、``t_stat``、
          ``t_stat_nw``、``nw_lags``。
    """
    if not isinstance(returns_by_horizon, dict):
        raise TypeError("returns_by_horizon 必须是 dict[int, Series]")

    rows = []
    for horizon in sorted(returns_by_horizon.keys()):
        ret = returns_by_horizon[horizon]
        res = rank_ic(
            factor, ret, method="spearman", periods_per_year=periods_per_year
        )
        n_pairs = int(res["ic_by_date"]["n"].sum())
        rows.append(
            {
                "horizon": int(horizon),
                "ic_mean": res["ic_mean"],
                "ic_std": res["ic_std"],
                "ic_ir": res["ic_ir"],
                "ir_annualized": res["ir_annualized"],
                "n_periods": res["n_periods"],
                "n_pairs": n_pairs,
                "t_stat": res["t_stat"],
                "t_stat_nw": res["t_stat_nw"],
                "nw_lags": res["nw_lags"],
            }
        )

    by_horizon = pd.DataFrame(rows).set_index("horizon")
    return {"by_horizon": by_horizon}


def turnover(
    top_series: pd.Series,
    top_n: Optional[int] = None,
) -> Dict[str, object]:
    """组合换手：按日期比较相邻两期持仓集合的进出。

    Parameters
    ----------
    top_series:
        面板 Series（MultiIndex ``(date, symbol)`` 或单期 1 级索引）。
        - 若 ``top_n`` 为 None：持仓 = 值非 NaN 且非 0 的标的。
        - 若 ``top_n`` 给定：每期按值从大到小取前 ``top_n`` 只作为持仓。
    top_n:
        每期持仓数量上限；None 时按非零 / 非空 membership 判定。

    Returns
    -------
    dict
        - ``"turnover_by_period"``：DataFrame，索引 date，列 ``holdings``
          （本期持仓数）、``added``（本期新进，上期不在）、``removed``
          （本期退出，上期持有）、``one_way_turnover``（单边 =
          ``added / |上期持仓|``，上期为空时 NaN）、``two_way_turnover``
          （双边 = ``(added + removed) / (|上期持仓| + |本期持仓|)``，
          分母为 0 时 NaN）。首期无上期，进出与换手均为 NaN。
        - ``"mean_one_way"``：有上期对照的各期单边换手均值。
        - ``"mean_two_way"``：有上期对照的各期双边换手均值。
    """
    panel = _panel_from_series(top_series, "value")
    rows = []
    prev: Optional[set] = None

    for date, grp in panel.groupby(_DATE_COL, sort=True):
        if top_n is not None:
            if top_n < 1:
                raise ValueError("top_n 必须 ≥ 1")
            holdings = set(grp.nlargest(top_n, "value")[_SYMBOL_COL])
        else:
            mask = grp["value"].notna() & (grp["value"] != 0)
            holdings = set(grp.loc[mask, _SYMBOL_COL])

        if prev is None:
            rows.append(
                {
                    _DATE_COL: date,
                    "holdings": int(len(holdings)),
                    "added": float("nan"),
                    "removed": float("nan"),
                    "one_way_turnover": float("nan"),
                    "two_way_turnover": float("nan"),
                }
            )
            prev = holdings
            continue

        added = holdings - prev
        removed = prev - holdings
        one_way = (
            len(added) / len(prev) if len(prev) > 0 else float("nan")
        )
        denom = len(prev) + len(holdings)
        two_way = (
            (len(added) + len(removed)) / denom if denom > 0 else float("nan")
        )
        rows.append(
            {
                _DATE_COL: date,
                "holdings": int(len(holdings)),
                "added": int(len(added)),
                "removed": int(len(removed)),
                "one_way_turnover": float(one_way),
                "two_way_turnover": float(two_way),
            }
        )
        prev = holdings

    turnover_by_period = pd.DataFrame(rows).set_index(_DATE_COL)
    valid = turnover_by_period.dropna(subset=["one_way_turnover"])
    mean_one = (
        float(valid["one_way_turnover"].mean()) if len(valid) > 0 else float("nan")
    )
    mean_two = (
        float(valid["two_way_turnover"].mean()) if len(valid) > 0 else float("nan")
    )

    return {
        "turnover_by_period": turnover_by_period,
        "mean_one_way": mean_one,
        "mean_two_way": mean_two,
    }
