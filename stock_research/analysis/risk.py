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
) -> RiskAnalysisResult:
    """量化波动率、最大回撤、夏普比率、日VaR(95%)、动态止损位与单股仓位上限。"""
    warnings: List[str] = []
    ann_vol = max_dd = sharpe = var_95 = None

    if kline_records and len(kline_records) >= 30:
        closes = pd.Series([float(r["close"]) for r in kline_records if r.get("close")]).dropna()
        recent = closes.tail(252)
        rets = recent.pct_change().dropna()
        if len(rets) >= 20:
            ann_vol = round(float(rets.std() * np.sqrt(252) * 100.0), 1)
            cum_max = recent.cummax()
            dd_series = (recent - cum_max) / cum_max * 100.0
            max_dd = round(float(dd_series.min()), 1)
            rf = float(cfg.get("valuation.dcf.risk_free_rate", 0.035))
            ann_ret = float((recent.iloc[-1] / recent.iloc[0]) ** (252.0 / max(len(recent), 1)) - 1.0)
            if ann_vol > 0:
                sharpe = round((ann_ret - rf) / (ann_vol / 100.0), 2)
            var_95 = round(float(np.percentile(rets, 5) * 100.0), 2)

    price = float(quote.price)
    atr_mult = float(cfg.get("risk.atr_stop_multiplier", 2.0))
    # 动态止损：优先取 max(现价 - 2*ATR, 最近强支撑位*0.97)，但控制在 [-4%, -15%] 合理风控带内
    stop_candidates: List[float] = []
    if tech.atr14 and tech.atr14 > 0:
        stop_candidates.append(price - atr_mult * tech.atr14)
    if tech.support_levels:
        stop_candidates.append(tech.support_levels[0] * 0.97)
    if stop_candidates:
        raw_stop = max(stop_candidates)
        stop_price = round(float(np.clip(raw_stop, price * 0.85, price * 0.955)), 2)
    else:
        stop_price = round(price * 0.92, 2)
    stop_pct = round((stop_price - price) / price * 100.0, 1)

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
        var_95_daily_pct=var_95,
        beta=round(quote.beta, 2) if quote.beta is not None else None,
        recommended_max_position_pct=rec_max_pos,
        stop_loss_price=stop_price,
        stop_loss_pct=stop_pct,
        warnings=warnings,
    )
