"""多模型交叉估值引擎（DCF自由现金流折现 + 格雷厄姆数 + 相对PE估值 + 机构一致预期 + 历史分位点）。"""

from __future__ import annotations

import math
from typing import Dict, List, Optional

import numpy as np

from ..config import AppConfig
from ..models import (
    BrokerReport,
    FinancialPeriod,
    FundamentalAnalysisResult,
    QuoteData,
    ResolvedTicker,
    ValuationAnalysisResult,
    ValuationHistory,
)


def _compute_dcf_per_share(
    quote: QuoteData,
    fundamental: FundamentalAnalysisResult,
    ticker: ResolvedTicker,
    cfg: AppConfig,
    financials: Optional[List[FinancialPeriod]] = None,
) -> Optional[float]:
    """两阶段保守 DCF 自由现金流折现模型（借鉴 FinRobot / ai-hedge-fund）。"""
    fcf = quote.free_cashflow
    if fcf is None and financials:
        annual_f = next((fp for fp in financials if fp.report_type == "annual" and fp.free_cashflow is not None), None)
        if annual_f and annual_f.free_cashflow is not None:
            fcf = annual_f.free_cashflow
    if fcf is None and quote.operating_cashflow is not None and quote.operating_cashflow > 0:
        fcf = quote.operating_cashflow * 0.75  # 保守扣除约25%维持性资本开支
    if fcf is None and financials:
        annual_ocf = next((fp for fp in financials if fp.report_type == "annual" and fp.operating_cashflow and fp.operating_cashflow > 0), None)
        if annual_ocf and annual_ocf.operating_cashflow:
            fcf = annual_ocf.operating_cashflow * 0.75
    if fcf is None or fcf <= 0:
        return None

    shares = quote.total_shares
    if (not shares or shares <= 0) and quote.market_cap and quote.price > 0:
        shares = quote.market_cap / quote.price
    if not shares or shares <= 0:
        return None

    fcf_ps = fcf / shares
    # 防异常单位错配（如市场币种与财报币种不一致，如港股人民币财报 vs 港币股价，通过简单倍数过滤）
    if fcf_ps <= 0:
        return None

    wacc_key = f"valuation.dcf.discount_rate_{ticker.market.lower()}"
    wacc = float(cfg.get(wacc_key, 0.095))
    g_term = float(cfg.get("valuation.dcf.terminal_growth_rate", 0.025))
    years = int(cfg.get("valuation.dcf.projection_years", 5))
    max_g = float(cfg.get("valuation.dcf.max_growth_cap", 0.22))
    min_g = float(cfg.get("valuation.dcf.min_growth_floor", -0.05))

    # 基于营收/利润增速与ROE估算未来5年保守复合增速
    g_cands = []
    if fundamental.revenue_yoy_pct is not None:
        g_cands.append(fundamental.revenue_yoy_pct / 100.0)
    if fundamental.profit_yoy_pct is not None:
        g_cands.append(fundamental.profit_yoy_pct / 100.0 * 0.8)
    if g_cands:
        g_est = float(np.mean(g_cands))
    elif fundamental.roe_pct and fundamental.roe_pct > 15:
        g_est = 0.08
    else:
        g_est = 0.05

    # 高护城河现金牛（ROE>=18% 且 净利率>=20%）避免因单季增速放缓被过度外推为长期零增长
    if (fundamental.roe_pct or 0) >= 18 and (fundamental.net_margin_pct or 0) >= 20:
        g_est = max(g_est, 0.04)

    g_est = float(np.clip(g_est, min_g, max_g))
    if wacc <= g_term + 0.01:
        wacc = g_term + 0.06

    pv_cashflows = 0.0
    cf_t = fcf_ps
    for t in range(1, years + 1):
        # 增速逐年向永续增速温和衰减，避免外推失真
        g_t = g_est * (1.0 - 0.1 * (t - 1)) + g_term * (0.1 * (t - 1))
        cf_t = cf_t * (1.0 + g_t)
        pv_cashflows += cf_t / ((1.0 + wacc) ** t)

    terminal_val = (cf_t * (1.0 + g_term)) / (wacc - g_term)
    pv_terminal = terminal_val / ((1.0 + wacc) ** years)
    intrinsic = pv_cashflows + pv_terminal

    # 合理性防呆：过滤明显跨币种错配（>5x 或 <0.2x），轻度极端值做软限幅保留低估/高估信号
    if intrinsic < quote.price * 0.18 or intrinsic > quote.price * 5.0:
        return None
    intrinsic = float(np.clip(intrinsic, quote.price * 0.30, quote.price * 3.2))
    return round(intrinsic, 2)


def _compute_pe_multiple_value(
    quote: QuoteData,
    fundamental: FundamentalAnalysisResult,
    val_history: Optional[ValuationHistory],
) -> Optional[float]:
    """基于质量锚定合理 PE 或 3 年历史中位 PE 计算相对估值。"""
    eps = quote.eps
    if (eps is None or eps <= 0) and quote.pe_ttm and quote.pe_ttm > 0:
        eps = quote.price / quote.pe_ttm
    if not eps or eps <= 0:
        return None

    # 基准合理 PE：结合历史中位 PE 与成长/ROE质量 PE
    quality_pe = 14.0
    if fundamental.roe_pct is not None:
        if fundamental.roe_pct >= 25:
            quality_pe += 7.0
        elif fundamental.roe_pct >= 18:
            quality_pe += 4.5
        elif fundamental.roe_pct >= 12:
            quality_pe += 2.0
    growth = fundamental.profit_yoy_pct if fundamental.profit_yoy_pct is not None else fundamental.revenue_yoy_pct
    if growth is not None:
        quality_pe += float(np.clip(growth * 0.35, -4.0, 12.0))
    quality_pe = float(np.clip(quality_pe, 8.0, 35.0))

    if val_history and val_history.pe_median and 5.0 <= val_history.pe_median <= 60.0:
        target_pe = 0.55 * val_history.pe_median + 0.45 * quality_pe
    else:
        target_pe = quality_pe

    val = eps * target_pe
    if val < quote.price * 0.25 or val > quote.price * 3.5:
        return None
    return round(val, 2)


def analyze_valuation(
    ticker: ResolvedTicker,
    quote: QuoteData,
    fundamental: FundamentalAnalysisResult,
    val_history: Optional[ValuationHistory],
    broker_reports: List[BrokerReport],
    cfg: AppConfig,
    financials: Optional[List[FinancialPeriod]] = None,
) -> ValuationAnalysisResult:
    """交叉融合多套经典估值模型，输出合理价值区间、安全边际与估值评分。"""
    price = float(quote.price)
    pe = quote.pe_ttm or (val_history.pe_current if val_history else None)
    pb = quote.pb or (val_history.pb_current if val_history else None)

    # PEG 补算（若数据源缺失且利润正增长）
    peg = quote.peg
    if peg is None and pe and pe > 0:
        g_ref = fundamental.profit_yoy_pct if (fundamental.profit_yoy_pct and fundamental.profit_yoy_pct > 2) else fundamental.revenue_yoy_pct
        if g_ref and g_ref > 2:
            peg = round(pe / g_ref, 2)

    # 1. 格雷厄姆数 Graham Number = sqrt(22.5 * EPS * BPS)
    graham_num = None
    eps_use = quote.eps if (quote.eps and quote.eps > 0) else (price / pe if (pe and pe > 0) else None)
    bps_use = quote.bps if (quote.bps and quote.bps > 0) else (price / pb if (pb and pb > 0) else None)
    if eps_use and bps_use and eps_use > 0 and bps_use > 0:
        graham_num = round(math.sqrt(22.5 * eps_use * bps_use), 2)

    # 2. DCF 自由现金流折现
    dcf_val = _compute_dcf_per_share(quote, fundamental, ticker, cfg, financials=financials)

    # 3. 相对 PE 锚定估值
    pe_val = _compute_pe_multiple_value(quote, fundamental, val_history)

    # 4. 机构一致目标价（优先 Yahoo 卖方一致目标价；A 股研报不再用 predict_eps * predict_pe 同义反复反算现价，
    #    改用卖方次年一致预测 EPS × 历史中位/质量合理 PE 估算隐含前瞻估值）
    analyst_mean = quote.target_mean_price
    analyst_low = quote.target_low_price
    analyst_high = quote.target_high_price

    if analyst_mean is None and broker_reports:
        next_eps = [r.predict_eps_next_year for r in broker_reports if r.predict_eps_next_year and r.predict_eps_next_year > 0]
        if next_eps:
            med_next_eps = float(np.median(next_eps))
            if val_history and val_history.pe_median and 6.0 <= val_history.pe_median <= 45.0:
                ref_pe = float(val_history.pe_median)
            else:
                ref_pe = 16.0 if (fundamental.roe_pct or 0) >= 15.0 else 13.0
            cand_target = round(med_next_eps * ref_pe, 2)
            if price * 0.35 <= cand_target <= price * 3.0:
                analyst_mean = cand_target

    # 合成综合合理估值区间（排除高ROE轻资产股格雷厄姆数系统性偏低造成的扭曲）
    anchors: List[float] = []
    if dcf_val:
        anchors.append(dcf_val)
    if pe_val:
        anchors.append(pe_val)
    if analyst_mean:
        anchors.append(analyst_mean)
    if graham_num:
        # 仅当格雷厄姆数未因极高ROE/极低净资产严重偏离现价(>65%)时纳入中枢，但始终展示供参考
        if graham_num >= price * 0.40:
            anchors.append(graham_num)

    fair_low = fair_mid = fair_high = upside_pct = mos_pct = None
    if anchors:
        fair_mid = round(float(np.median(anchors)), 2)
        # 剔除偏离中位数超过 45% 的单一极端离群值，确保合理估值区间稳健可读
        core_anchors = [a for a in anchors if 0.55 * fair_mid <= a <= 1.55 * fair_mid] or [fair_mid]
        fair_low = round(min(min(core_anchors), fair_mid * 0.90), 2)
        fair_high = round(max(max(core_anchors), fair_mid * 1.12), 2)
        upside_pct = round((fair_mid - price) / price * 100.0, 1) if price > 0 else None
        mos_pct = round((fair_mid - price) / fair_mid * 100.0, 1) if fair_mid > 0 else None

    pe_pct = val_history.pe_percentile if val_history else None
    pb_pct = val_history.pb_percentile if val_history else None

    # 估值综合评分 (0-100)
    score = 50.0
    highlights: List[str] = []

    if upside_pct is not None:
        if upside_pct >= 30:
            score += 24
            highlights.append(f"综合合理估值中枢约 {fair_mid:.2f}，较现价存在 +{upside_pct:.1f}% 上行空间，安全边际显著。")
        elif upside_pct >= 12:
            score += 14
            highlights.append(f"综合合理估值中枢约 {fair_mid:.2f}，较现价偏低约 {upside_pct:.1f}%，具备一定估值折价。")
        elif upside_pct >= -8:
            score += 2
            highlights.append(f"现价 {price:.2f} 接近综合估值中枢 {fair_mid:.2f}（空间 {upside_pct:+.1f}%），估值处于合理区间。")
        elif upside_pct >= -22:
            score -= 12
            highlights.append(f"现价较估值中枢 {fair_mid:.2f} 溢价约 {abs(upside_pct):.1f}%，估值偏贵。")
        else:
            score -= 22
            highlights.append(f"现价大幅高于估值中枢 {fair_mid:.2f}（空间 {upside_pct:+.1f}%），存在明显估值泡沫风险。")

    if pe_pct is not None:
        if pe_pct <= 20:
            score += 14
            highlights.append(f"PE-TTM 处于近 {val_history.years} 年 {pe_pct:.1f}% 极低分位，历史估值极具性价比。")
        elif pe_pct <= 40:
            score += 7
            highlights.append(f"PE-TTM 处于近 {val_history.years} 年 {pe_pct:.1f}% 偏低分位。")
        elif pe_pct >= 80:
            score -= 12
            highlights.append(f"PE-TTM 处于近 {val_history.years} 年 {pe_pct:.1f}% 高分位，历史估值处于高位区间。")
        elif pe_pct >= 65:
            score -= 5

    if peg is not None and peg > 0:
        if peg <= 1.0:
            score += 8
            highlights.append(f"PEG={peg:.2f} ≤ 1.0，成长性与估值匹配度优秀（林奇 GARP 甜蜜区）。")
        elif peg <= 1.5:
            score += 3
        elif peg >= 2.8:
            score -= 8
            highlights.append(f"PEG={peg:.2f} 偏高，当前股价已透支较多未来增长预期。")

    if quote.dividend_yield_pct is not None and quote.dividend_yield_pct >= 3.0:
        score += 6
        highlights.append(f"股息率约 {quote.dividend_yield_pct:.2f}%，具备红利防御垫。")

    if analyst_mean and quote.analyst_count:
        a_up = (analyst_mean - price) / price * 100.0
        highlights.append(
            f"市场 {quote.analyst_count} 家机构一致目标均价 {analyst_mean:.2f}（潜在空间 {a_up:+.1f}%，评级：{quote.analyst_recommendation or 'N/A'}）。"
        )

    # v4.0 周期股“低PE景气顶点”防陷阱校验（区分高PB周期顶部 vs 低PB周期复苏）
    cyclical_status = ""
    cyclical_note = ""
    ind_text = f"{ticker.industry} {quote.industry} {quote.sector}".lower()
    cyclical_kws = (
        "基础化工", "化工", "农化", "煤炭", "石油", "油气", "有色", "小金属", "钢铁",
        "建筑材料", "水泥", "元件", "覆铜板", "半导体", "航运", "面板", "光伏", "锂",
        "chemical", "coal", "oil", "metal", "mining", "semiconductor", "electronic components",
    )
    is_cyclical = any(k in ind_text for k in cyclical_kws)
    if is_cyclical and pe is not None and 0 < pe <= 22.0:
        hist_gms = [fp.gross_margin_pct for fp in (financials or []) if fp.gross_margin_pct is not None]
        gm_gap = (
            (fundamental.gross_margin_pct - float(np.median(hist_gms)))
            if (fundamental.gross_margin_pct is not None and len(hist_gms) >= 4)
            else 0.0
        )
        prof_yoy = fundamental.profit_yoy_pct or 0.0
        boom_signal = (prof_yoy >= 150.0) or (gm_gap >= 10.0)
        if boom_signal and pb_pct is not None and pb_pct >= 62.0:
            cyclical_status = "高点警惕"
            cyclical_note = (
                f"周期景气高点警惕：当前 PE 仅 {pe:.1f}x 但 PB 处于近3年 {pb_pct:.0f}% 高分位"
                f"（净利同比 {prof_yoy:+.0f}%，毛利较历史中枢 {gm_gap:+.1f}pct），强周期行业须严防『低PE周期顶陷阱』，"
                "需紧盯产品现货价与单季毛利率拐点。"
            )
            score -= 10.0
            highlights.append(cyclical_note)
        elif (prof_yoy >= 60.0 or gm_gap >= 8.0) and pb_pct is not None and pb_pct <= 30.0:
            cyclical_status = "低位复苏"
            cyclical_note = (
                f"低位周期复苏特征：盈利强势放量且 PB 仅处近3年 {pb_pct:.0f}% 低分位，"
                "周期赔率优于高位周期股，但仍须持续跟踪行业价格与库存周期拐点。"
            )
            highlights.append(cyclical_note)

    score = round(float(np.clip(score, 5.0, 95.0)), 1)
    if score >= 76:
        status = "明显低估"
    elif score >= 62:
        status = "合理偏低"
    elif score >= 46:
        status = "基本合理"
    elif score >= 33:
        status = "合理偏高"
    else:
        status = "明显高估"

    models_used: Dict[str, Optional[float]] = {
        "DCF 现金流折现": dcf_val,
        "相对 PE 合理估值": pe_val,
        "格雷厄姆数": graham_num,
        "机构一致目标价": round(analyst_mean, 2) if analyst_mean else None,
    }

    return ValuationAnalysisResult(
        score=score,
        status=status,
        current_price=price,
        pe_ttm=round(pe, 2) if pe is not None else None,
        forward_pe=round(quote.forward_pe, 2) if quote.forward_pe is not None else None,
        pb=round(pb, 2) if pb is not None else None,
        ps_ttm=round(quote.ps_ttm, 2) if quote.ps_ttm is not None else None,
        peg=round(peg, 2) if peg is not None else None,
        ev_to_ebitda=round(quote.ev_to_ebitda, 2) if quote.ev_to_ebitda is not None else None,
        dividend_yield_pct=round(quote.dividend_yield_pct, 2) if quote.dividend_yield_pct is not None else None,
        graham_number=graham_num,
        dcf_intrinsic_value=dcf_val,
        pe_multiple_value=pe_val,
        analyst_target_mean=round(analyst_mean, 2) if analyst_mean is not None else None,
        analyst_target_low=round(analyst_low, 2) if analyst_low is not None else None,
        analyst_target_high=round(analyst_high, 2) if analyst_high is not None else None,
        fair_value_low=fair_low,
        fair_value_mid=fair_mid,
        fair_value_high=fair_high,
        upside_pct=upside_pct,
        margin_of_safety_pct=mos_pct,
        pe_percentile=pe_pct,
        pb_percentile=pb_pct,
        cyclical_status=cyclical_status,
        cyclical_note=cyclical_note,
        models_used=models_used,
        highlights=highlights,
    )
