"""风控官与仓位管理引擎（借鉴 TradingAgents Risk Guardian & ai-hedge-fund Risk Manager）。"""

from __future__ import annotations

from typing import Any, Dict, List

import numpy as np
import pandas as pd

from ..config import AppConfig
from ..models import (
    FundamentalAnalysisResult,
    QuoteData,
    RiskAnalysisResult,
    TechnicalAnalysisResult,
)


def analyze_risk(
    kline_records: List[Dict[str, Any]],
    quote: QuoteData,
    fund: FundamentalAnalysisResult,
    tech: TechnicalAnalysisResult,
    cfg: AppConfig,
    benchmark_name: str = "",
    benchmark_records: List[Dict[str, Any]] | None = None,
) -> RiskAnalysisResult:
    """量化波动率、最大回撤、夏普/索提诺/卡玛比率、基准超额Alpha、月度收益热力图与风险预算仓位。"""
    warnings: List[str] = []
    ann_vol = max_dd = sharpe = sortino = calmar = win_rate = var_95 = None
    stock_ret_1y = bench_ret_1y = alpha_1y = corr_1y = None
    calc_beta = None
    monthly_returns: List[Dict[str, Any]] = []
    equity_curve: Dict[str, List[Any]] = {}

    if kline_records and len(kline_records) >= 30:
        kdf = pd.DataFrame(kline_records)[["date", "close"]].copy()
        kdf["close"] = pd.to_numeric(kdf["close"], errors="coerce")
        kdf = kdf.dropna().reset_index(drop=True)
        kdf["dt"] = pd.to_datetime(kdf["date"], errors="coerce")
        kdf = kdf.dropna(subset=["dt"]).reset_index(drop=True)

        recent = kdf.tail(252).copy()
        closes = recent["close"]
        rets = closes.pct_change().dropna()
        if len(rets) >= 20:
            ann_vol = round(float(rets.std() * np.sqrt(252) * 100.0), 1)
            cum_max = closes.cummax()
            dd_series = (closes - cum_max) / cum_max * 100.0
            max_dd = round(float(dd_series.min()), 1)
            rf = float(cfg.get("valuation.dcf.risk_free_rate", 0.035))
            total_ret = float(closes.iloc[-1] / closes.iloc[0] - 1.0)
            stock_ret_1y = round(total_ret * 100.0, 1)
            n_periods = max(len(recent) - 1, 1)
            ann_ret = float((closes.iloc[-1] / closes.iloc[0]) ** (252.0 / n_periods) - 1.0)
            if ann_vol > 0:
                sharpe = round((ann_ret - rf) / (ann_vol / 100.0), 2)
            # 借鉴 QuantStats：标准 Sortino（使用全样本下行半方差 sqrt(mean(min(r - rf_d, 0)^2))）
            rf_daily = rf / 252.0
            downside_diff = np.minimum(rets.to_numpy(dtype=float) - rf_daily, 0.0)
            down_vol = float(np.sqrt(np.mean(downside_diff ** 2)) * np.sqrt(252.0))
            if down_vol > 1e-8 and int((downside_diff < 0).sum()) >= 5:
                sortino = round((ann_ret - rf) / down_vol, 2)
            if max_dd and abs(max_dd) > 0.5:
                calmar = round(ann_ret / (abs(max_dd) / 100.0), 2)
            win_rate = round(float((rets > 0).mean() * 100.0), 1)
            var_95 = round(float(np.percentile(rets, 5) * 100.0), 2)

        # 月度收益矩阵（近 2 年，用于 QuantStats 月度收益热力图）
        m_df = kdf.set_index("dt")["close"].resample("ME").last().pct_change().dropna()
        for dt_idx, m_ret in m_df.tail(24).items():
            monthly_returns.append(
                {
                    "year": int(dt_idx.year),
                    "month": int(dt_idx.month),
                    "ret_pct": round(float(m_ret * 100.0), 2),
                }
            )

        # 基准指数对比（个股 vs 沪深300 / 恒生指数 / 标普500）
        if benchmark_records and len(benchmark_records) >= 30:
            bdf = pd.DataFrame(benchmark_records)[["date", "close"]].rename(columns={"close": "b_close"})
            merged = pd.merge(recent[["date", "close"]], bdf, on="date", how="inner").dropna()
            if len(merged) >= 30:
                s0, b0 = float(merged["close"].iloc[0]), float(merged["b_close"].iloc[0])
                if s0 > 0 and b0 > 0:
                    s_norm = (merged["close"] / s0 * 100.0).round(2).tolist()
                    b_norm = (merged["b_close"] / b0 * 100.0).round(2).tolist()
                    bench_ret_1y = round((b_norm[-1] - 100.0), 1)
                    s_aligned_ret = round((s_norm[-1] - 100.0), 1)
                    alpha_1y = round(s_aligned_ret - bench_ret_1y, 1)
                    sr = merged["close"].pct_change().dropna()
                    br = merged["b_close"].pct_change().dropna()
                    if len(sr) >= 20 and br.std(ddof=1) > 0:
                        corr_1y = round(float(sr.corr(br)), 2)
                        br_var = float(np.var(br, ddof=1))
                        if br_var > 1e-12:
                            calc_beta = round(float(np.cov(sr, br, ddof=1)[0, 1] / br_var), 2)
                    # 下采样控制在 ~120 点保持页面轻量
                    step = max(1, len(merged) // 120)
                    eq_dates = merged["date"].tolist()[::step]
                    eq_s = s_norm[::step]
                    eq_b = b_norm[::step]
                    if eq_dates[-1] != merged["date"].iloc[-1]:
                        eq_dates.append(merged["date"].iloc[-1])
                        eq_s.append(s_norm[-1])
                        eq_b.append(b_norm[-1])
                    equity_curve = {"dates": eq_dates, "stock_norm": eq_s, "bench_norm": eq_b}

    price = float(quote.price)
    atr_mult = float(cfg.get("risk.atr_stop_multiplier", 2.0))
    # 动态止损：优先取 max(现价 - 2*ATR, 最近强支撑位*0.97)，但控制在 [-4%, -15%] 合理风控带内
    stop_candidates: List[float] = []
    if tech.atr14 and tech.atr14 > 0:
        stop_candidates.append(price - atr_mult * tech.atr14)
    if tech.support_levels:
        stop_candidates.append(tech.support_levels[0] * 0.97)
    if stop_candidates and price > 0:
        raw_stop = max(stop_candidates)
        stop_price = round(float(np.clip(raw_stop, price * 0.85, price * 0.955)), 2)
    else:
        stop_price = round(price * 0.92, 2) if price > 0 else 0.0
    stop_pct = round((stop_price - price) / price * 100.0, 1) if price > 0 else 0.0

    # 风险等级与风险预算仓位上限
    risk_points = 0
    high_vol_line = float(cfg.get("risk.high_volatility_pct", 45.0))
    if ann_vol is not None:
        if ann_vol >= high_vol_line:
            risk_points += 3
            warnings.append(f"近一年年化波动率高达 {ann_vol:.1f}%，价格弹性剧烈，务必严控仓位。")
        elif ann_vol >= 32:
            risk_points += 2
        elif ann_vol >= 22:
            risk_points += 1

    if max_dd is not None:
        if max_dd <= -35:
            risk_points += 3
            warnings.append(f"近一年最大回撤达 {max_dd:.1f}%，历史极端回撤幅度较大。")
        elif max_dd <= -20:
            risk_points += 2
        elif max_dd <= -12:
            risk_points += 1

    if fund.red_flags:
        risk_points += min(3, len(fund.red_flags))
        for rf_msg in fund.red_flags[:2]:
            warnings.append(f"财务排雷警示：{rf_msg}")

    if tech.bias20_pct is not None and tech.bias20_pct >= float(cfg.get("risk.bias20_danger_pct", 15.0)):
        risk_points += 2
        warnings.append(f"短线20日乖离率达 +{tech.bias20_pct:.1f}%，存在高位回撤风险。")

    if risk_points >= 7:
        risk_level = "高风险"
    elif risk_points >= 5:
        risk_level = "中高风险"
    elif risk_points >= 3:
        risk_level = "中等风险"
    elif risk_points >= 1:
        risk_level = "中低风险"
    else:
        risk_level = "低风险"

    # 基于波动率目标计算建议单股最大仓位（风险平价思想）
    cap_max = float(cfg.get("risk.max_single_position_pct", 20.0))
    if ann_vol and ann_vol > 0:
        # 波动率越低可承受仓位越高，25%年化波动对应约15%上限，50%波动对应约7.5%上限
        vol_adj = cap_max * (22.0 / max(ann_vol, 18.0))
    else:
        vol_adj = cap_max * 0.7
    if fund.red_flags:
        vol_adj *= max(0.5, 1.0 - 0.15 * len(fund.red_flags))
    rec_max_pos = round(float(np.clip(vol_adj, 3.0, cap_max)), 1)

    return RiskAnalysisResult(
        risk_level=risk_level,
        annual_volatility_pct=ann_vol,
        max_drawdown_1y_pct=max_dd,
        sharpe_ratio_1y=sharpe,
        sortino_ratio_1y=sortino,
        calmar_ratio_1y=calmar,
        win_rate_daily_pct=win_rate,
        var_95_daily_pct=var_95,
        beta=round(quote.beta, 2) if quote.beta is not None else calc_beta,
        benchmark_name=benchmark_name,
        stock_return_1y_pct=stock_ret_1y,
        benchmark_return_1y_pct=bench_ret_1y,
        alpha_1y_pct=alpha_1y,
        correlation_1y=corr_1y,
        monthly_returns=monthly_returns,
        equity_curve=equity_curve,
        recommended_max_position_pct=rec_max_pos,
        stop_loss_price=stop_price,
        stop_loss_pct=stop_pct,
        warnings=warnings,
    )
