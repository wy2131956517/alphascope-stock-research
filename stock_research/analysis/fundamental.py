"""基本面与财务健康分析引擎（借鉴 FinRobot 确定性财务审计 + Piotroski F-Score + 杜邦分解）。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from ..models import FinancialPeriod, FundamentalAnalysisResult, QuoteData


def _pick_comparable_pair(periods: List[FinancialPeriod]) -> Tuple[Optional[FinancialPeriod], Optional[FinancialPeriod]]:
    """选择可同比对比的最近两期财报（优先年报对年报，否则同类型或相隔一年）。"""
    if not periods:
        return None, None
    annuals = [p for p in periods if p.report_type == "annual"]
    if len(annuals) >= 2:
        return annuals[0], annuals[1]
    latest = periods[0]
    # 若最新为季报/中报，寻找去年的同月日报告期
    target_md = latest.report_date[5:] if len(latest.report_date) >= 10 else ""
    for p in periods[1:]:
        if target_md and len(p.report_date) >= 10 and p.report_date[5:] == target_md:
            return latest, p
    return latest, (periods[1] if len(periods) > 1 else None)


def _compute_piotroski(
    cur: Optional[FinancialPeriod], prev: Optional[FinancialPeriod], quote: QuoteData
) -> Tuple[int, int, List[str]]:
    """计算经典 Piotroski F-Score (9项财务质量与改善审计)。"""
    score = 0
    avail = 0
    details: List[str] = []

    roa = cur.roa_pct if (cur and cur.roa_pct is not None) else quote.roa_pct
    if roa is not None:
        avail += 1
        ok = roa > 0
        score += int(ok)
        details.append(f"{'✓' if ok else '✗'} 资产回报率 ROA > 0 ({roa:.2f}%)")

    ocf = cur.operating_cashflow if (cur and cur.operating_cashflow is not None) else quote.operating_cashflow
    if ocf is not None:
        avail += 1
        ok = ocf > 0
        score += int(ok)
        details.append(f"{'✓' if ok else '✗'} 经营性现金流为正")

    if cur and prev and cur.roa_pct is not None and prev.roa_pct is not None:
        avail += 1
        ok = cur.roa_pct >= prev.roa_pct
        score += int(ok)
        details.append(f"{'✓' if ok else '✗'} ROA 同比改善 ({prev.roa_pct:.2f}% → {cur.roa_pct:.2f}%)")

    net_prof = cur.net_profit if (cur and cur.net_profit is not None) else quote.net_income
    ocf_np = cur.ocf_to_net_profit if (cur and cur.ocf_to_net_profit is not None) else (
        (ocf / net_prof) if (ocf is not None and net_prof and net_prof > 0) else None
    )
    if ocf_np is not None:
        avail += 1
        ok = ocf_np >= 1.0
        score += int(ok)
        details.append(f"{'✓' if ok else '✗'} 盈利现金含金量 OCF/净利润 ≥ 1.0 ({ocf_np:.2f}x)")

    if cur and prev and cur.debt_to_asset_pct is not None and prev.debt_to_asset_pct is not None:
        avail += 1
        ok = cur.debt_to_asset_pct <= prev.debt_to_asset_pct + 0.5
        score += int(ok)
        details.append(f"{'✓' if ok else '✗'} 资产负债率下降/稳定 ({prev.debt_to_asset_pct:.1f}% → {cur.debt_to_asset_pct:.1f}%)")

    if cur and prev and cur.current_ratio is not None and prev.current_ratio is not None:
        avail += 1
        ok = cur.current_ratio >= prev.current_ratio
        score += int(ok)
        details.append(f"{'✓' if ok else '✗'} 流动比率同比提升 ({prev.current_ratio:.2f} → {cur.current_ratio:.2f})")

    if cur and prev and cur.gross_margin_pct is not None and prev.gross_margin_pct is not None:
        avail += 1
        ok = cur.gross_margin_pct >= prev.gross_margin_pct - 0.3
        score += int(ok)
        details.append(f"{'✓' if ok else '✗'} 毛利率维持或扩大 ({prev.gross_margin_pct:.1f}% → {cur.gross_margin_pct:.1f}%)")

    if (
        cur and prev
        and cur.revenue and cur.total_assets and cur.total_assets > 0
        and prev.revenue and prev.total_assets and prev.total_assets > 0
    ):
        avail += 1
        at_cur = cur.revenue / cur.total_assets
        at_prev = prev.revenue / prev.total_assets
        ok = at_cur >= at_prev * 0.98
        score += int(ok)
        details.append(f"{'✓' if ok else '✗'} 总资产周转率改善 ({at_prev:.2f} → {at_cur:.2f})")

    # 第9项：净利率或ROE质量检验（替代无法跨市场统一获取的增发股本项）
    roe = cur.roe_pct if (cur and cur.roe_pct is not None) else quote.roe_pct
    if roe is not None:
        avail += 1
        ok = roe >= 12.0
        score += int(ok)
        details.append(f"{'✓' if ok else '✗'} 资本回报质量 ROE ≥ 12% ({roe:.1f}%)")

    return score, avail, details


def analyze_fundamental(
    quote: QuoteData,
    financials: List[FinancialPeriod],
    sentiment_extras: Optional[Dict[str, Any]] = None,
) -> FundamentalAnalysisResult:
    """全面评估盈利能力、成长动能、现金流质量、资产负债安全与财务排雷。"""
    latest = financials[0] if financials else None
    cur_cmp, prev_cmp = _pick_comparable_pair(financials)

    # 优先取年化/完整口径 ROE（注意：若 latest 为季报且 quote.roe_pct 来自 Yahoo TTM，优先 TTM）
    roe = quote.roe_pct if quote.roe_pct is not None else (cur_cmp.roe_pct if cur_cmp else None)
    if cur_cmp and cur_cmp.report_type == "annual" and cur_cmp.roe_pct is not None and quote.roe_pct is None:
        roe = cur_cmp.roe_pct

    roa = quote.roa_pct if quote.roa_pct is not None else (cur_cmp.roa_pct if cur_cmp else None)
    roic = (latest.roic_pct if latest and latest.roic_pct is not None else None) or (cur_cmp.roic_pct if cur_cmp else None)
    gross_m = quote.gross_margin_pct if quote.gross_margin_pct is not None else (latest.gross_margin_pct if latest else None)
    net_m = quote.net_margin_pct if quote.net_margin_pct is not None else (latest.net_margin_pct if latest else None)
    rev_yoy = quote.revenue_yoy_pct if quote.revenue_yoy_pct is not None else (latest.revenue_yoy_pct if latest else None)
    prof_yoy = quote.profit_yoy_pct if quote.profit_yoy_pct is not None else (latest.net_profit_yoy_pct if latest else None)
    debt_asset = quote.debt_to_asset_pct if quote.debt_to_asset_pct is not None else (latest.debt_to_asset_pct if latest else None)
    curr_ratio = quote.current_ratio if quote.current_ratio is not None else (latest.current_ratio if latest else None)

    ocf = quote.operating_cashflow if quote.operating_cashflow is not None else (cur_cmp.operating_cashflow if cur_cmp else None)
    fcf = quote.free_cashflow if quote.free_cashflow is not None else (cur_cmp.free_cashflow if cur_cmp else None)
    net_inc = quote.net_income if quote.net_income is not None else (cur_cmp.net_profit if cur_cmp else None)

    ocf_to_np = (latest.ocf_to_net_profit if latest and latest.ocf_to_net_profit is not None else None)
    if ocf_to_np is None and ocf is not None and net_inc and net_inc > 0:
        ocf_to_np = round(ocf / net_inc, 2)
    elif ocf_to_np is not None:
        ocf_to_np = round(ocf_to_np, 2)

    fcf_yield = None
    if fcf is not None and quote.market_cap and quote.market_cap > 0:
        fcf_yield = round(fcf / quote.market_cap * 100.0, 2)

    # Piotroski F-Score
    f_score, f_avail, f_details = _compute_piotroski(cur_cmp, prev_cmp, quote)

    # 杜邦分解
    dupont: Dict[str, Optional[float]] = {
        "net_margin_pct": round(net_m, 2) if net_m is not None else None,
        "asset_turnover": None,
        "equity_multiplier": None,
        "roe_pct": round(roe, 2) if roe is not None else None,
    }
    if cur_cmp and cur_cmp.revenue and cur_cmp.total_assets and cur_cmp.total_assets > 0:
        dupont["asset_turnover"] = round(cur_cmp.revenue / cur_cmp.total_assets, 2)
    if cur_cmp and cur_cmp.total_assets and cur_cmp.total_equity and cur_cmp.total_equity > 0:
        dupont["equity_multiplier"] = round(cur_cmp.total_assets / cur_cmp.total_equity, 2)
    elif debt_asset is not None and 0 <= debt_asset < 98:
        dupont["equity_multiplier"] = round(1.0 / (1.0 - debt_asset / 100.0), 2)

    # 借鉴 FinanceToolkit / Beneish M-Score：Altman Z''-Score 信用安全区 + Sloan TATA 应计盈余质量
    altman_z, altman_zone = _compute_altman_z(quote, cur_cmp, debt_asset, curr_ratio, roa)
    accrual_pct, accrual_status = _compute_accrual_quality(cur_cmp, net_inc, ocf)

    # 基本面得分 (0-100)：盈利质量 + 成长动能 + 护城河利润率
    score = 50.0
    strengths: List[str] = []
    red_flags: List[str] = []

    if roe is not None:
        if roe >= 22:
            score += 18
            strengths.append(f"极高净资产收益率 ROE={roe:.1f}%，具备顶级资本回报与护城河特征。")
        elif roe >= 15:
            score += 13
            strengths.append(f"优秀盈利能力 ROE={roe:.1f}%，长期高于 15% 巴菲特优选线。")
        elif roe >= 10:
            score += 5
        elif roe >= 5:
            score -= 5
        else:
            score -= 14
            red_flags.append(f"ROE 偏低（{roe:.1f}%），资本创造回报能力薄弱。")

    is_financial = any(
        k in f"{quote.industry} {quote.sector}".lower()
        for k in ("银行", "保险", "证券", "多元金融", "金融", "bank", "insurance")
    )

    if gross_m is not None and not is_financial:
        if gross_m >= 50:
            score += 10
            strengths.append(f"高毛利率 {gross_m:.1f}%，体现强劲品牌定价权或技术壁垒。")
        elif gross_m >= 30:
            score += 5
        elif gross_m < 15:
            score -= 7
            red_flags.append(f"毛利率偏薄（{gross_m:.1f}%），抗成本波动与价格战能力较弱。")

    if net_m is not None:
        if net_m >= 20:
            score += 8
            strengths.append(f"净利率高达 {net_m:.1f}%，盈利转化效率突出。")
        elif net_m >= 10:
            score += 4
        elif net_m < 0:
            score -= 15
            red_flags.append(f"公司当前处于亏损状态（净利率 {net_m:.1f}%）。")

    if rev_yoy is not None:
        if rev_yoy >= 20:
            score += 11
            strengths.append(f"营收高速扩张（同比 +{rev_yoy:.1f}%），业务景气度强劲。")
        elif rev_yoy >= 8:
            score += 6
            strengths.append(f"营收稳健增长（同比 +{rev_yoy:.1f}%）。")
        elif rev_yoy < -5:
            score -= 10
            red_flags.append(f"营业收入同比萎缩 {rev_yoy:.1f}%，需求或份额承压。")
        elif rev_yoy < 0:
            score -= 4

    if prof_yoy is not None:
        if prof_yoy >= 20:
            score += 10
            strengths.append(f"净利润强劲增长（同比 +{prof_yoy:.1f}%），业绩释放兑现度高。")
        elif prof_yoy >= 5:
            score += 5
        elif prof_yoy < -15:
            score -= 12
            red_flags.append(f"净利润同比大幅下滑 {prof_yoy:.1f}%，盈利拐点尚未确立。")
        elif prof_yoy < 0:
            score -= 4

    # 财务安全与排雷得分 (0-100)
    health_score = 55.0
    if f_avail >= 4:
        f_ratio = f_score / f_avail
        health_score = 35.0 + f_ratio * 45.0
        if f_ratio >= 0.75:
            strengths.append(f"Piotroski 财务审计高分通过（{f_score}/{f_avail} 项达标），财务质地扎实。")
        elif f_ratio <= 0.40:
            red_flags.append(f"Piotroski 财务质量偏弱（仅 {f_score}/{f_avail} 项达标）。")

    is_financial = any(
        k in f"{quote.industry} {quote.sector}".lower()
        for k in ("银行", "保险", "证券", "多元金融", "金融", "bank", "insurance")
    )

    if debt_asset is not None:
        if is_financial:
            # 银行与保险因吸收存款/提取保险责任准备金，负债率天然 80%-92%，不按制造业红线扣分
            health_score += 4
        elif debt_asset <= 35:
            health_score += 12
            strengths.append(f"资产负债率仅 {debt_asset:.1f}%，资产负债表极其稳健。")
        elif debt_asset <= 55:
            health_score += 5
        elif debt_asset >= 75:
            health_score -= 15
            red_flags.append(f"资产负债率偏高（{debt_asset:.1f}%），需关注偿债压力。")

    if curr_ratio is not None and not is_financial:
        if curr_ratio >= 2.0:
            health_score += 8
        elif curr_ratio >= 1.2:
            health_score += 3
        elif curr_ratio < 0.9:
            health_score -= 10
            red_flags.append(f"流动比率低于 1.0（{curr_ratio:.2f}），短期流动性偏紧。")

    if ocf_to_np is not None:
        if ocf_to_np >= 1.0:
            health_score += 10
            strengths.append(f"净现比 {ocf_to_np:.2f}x（经营现金流覆盖净利润），利润含金量高。")
        elif ocf_to_np < 0.5:
            health_score -= 12
            red_flags.append(f"净现比仅 {ocf_to_np:.2f}x，存在利润现金含金量不足或应收账款积压风险。")

    if fcf_yield is not None and fcf_yield >= 4.0:
        score += 5
        strengths.append(f"自由现金流收益率达 {fcf_yield:.1f}%，具备持续分红与回购实力。")
    elif fcf is not None and fcf < 0:
        health_score -= 8
        red_flags.append("自由现金流为负，需留意资本开支扩张周期对现金的消耗。")

    # v4.0 治理与事件硬排雷：大股东股权质押比例红线（中国结算官方数据）
    pledge_ratio = (sentiment_extras or {}).get("pledge_ratio_pct")
    if pledge_ratio is not None:
        if pledge_ratio >= 50.0:
            health_score -= 16
            red_flags.append(f"大股东股权质押比例极高（{pledge_ratio:.1f}% ≥ 50%），存在平仓及流动性连锁风险！")
        elif pledge_ratio >= 30.0:
            health_score -= 8
            red_flags.append(f"股权质押比例偏高（{pledge_ratio:.1f}% ≥ 30%），需密切关注控股股东资金链安全。")

    score = round(float(np.clip(score, 5.0, 96.0)), 1)
    health_score = round(float(np.clip(health_score, 5.0, 96.0)), 1)

    avg_q = 0.65 * score + 0.35 * health_score
    if avg_q >= 84:
        grade = "A+"
    elif avg_q >= 74:
        grade = "A"
    elif avg_q >= 65:
        grade = "B+"
    elif avg_q >= 55:
        grade = "B"
    elif avg_q >= 42:
        grade = "C"
    else:
        grade = "D"

    return FundamentalAnalysisResult(
        score=score,
        health_score=health_score,
        piotroski_f_score=f_score,
        piotroski_max_available=f_avail,
        piotroski_details=f_details,
        quality_grade=grade,
        roe_pct=round(roe, 2) if roe is not None else None,
        roa_pct=round(roa, 2) if roa is not None else None,
        roic_pct=round(roic, 2) if roic is not None else None,
        gross_margin_pct=round(gross_m, 2) if gross_m is not None else None,
        net_margin_pct=round(net_m, 2) if net_m is not None else None,
        revenue_yoy_pct=round(rev_yoy, 2) if rev_yoy is not None else None,
        profit_yoy_pct=round(prof_yoy, 2) if prof_yoy is not None else None,
        debt_to_asset_pct=round(debt_asset, 2) if debt_asset is not None else None,
        current_ratio=round(curr_ratio, 2) if curr_ratio is not None else None,
        ocf_to_net_profit=ocf_to_np,
        fcf_yield_pct=fcf_yield,
        altman_z_score=altman_z,
        altman_zone=altman_zone,
        accrual_ratio_pct=accrual_pct,
        accrual_status=accrual_status,
        dupont=dupont,
        red_flags=red_flags,
        strengths=strengths,
    )


def _compute_altman_z(
    quote: QuoteData,
    cur: Optional[FinancialPeriod],
    debt_asset: Optional[float],
    curr_ratio: Optional[float],
    roa: Optional[float],
) -> Tuple[Optional[float], str]:
    """计算广义 Altman Z''-Score（排除银行/保险/证券等高杠杆金融业）。"""
    ind = f"{quote.industry} {quote.sector}".lower()
    if any(k in ind for k in ("银行", "保险", "证券", "金融", "bank", "insurance", "financial")):
        return None, "金融业不适用"
    if debt_asset is None or roa is None:
        return None, "数据不足"

    # X1: 营运资本/总资产代理; X2: 留存收益/总资产代理; X3: 息税前利润/总资产; X4: 市值或净资产/总负债
    x1 = float(np.clip(((curr_ratio or 1.2) - 1.0) * 0.16, -0.25, 0.45))
    eq_ratio = max(0.02, 1.0 - debt_asset / 100.0)
    x2 = eq_ratio * 0.55
    x3 = (roa / 100.0) * 1.25
    liab_ratio = max(0.05, debt_asset / 100.0)
    if cur and cur.total_assets and quote.market_cap and cur.total_assets > 0:
        tot_liab = cur.total_assets * liab_ratio
        x4 = float(np.clip(quote.market_cap / max(tot_liab, 1.0), 0.1, 8.0))
    else:
        x4 = float(np.clip(eq_ratio / liab_ratio, 0.1, 8.0))

    z_val = round(6.56 * x1 + 3.26 * x2 + 6.72 * x3 + 1.05 * x4, 2)
    if z_val >= 2.60:
        zone = "安全区 (Safe Zone)"
    elif z_val >= 1.10:
        zone = "灰色警惕区 (Grey Zone)"
    else:
        zone = "财务困境预警 (Distress)"
    return z_val, zone


def _compute_accrual_quality(
    cur: Optional[FinancialPeriod], net_inc: Optional[float], ocf: Optional[float]
) -> Tuple[Optional[float], str]:
    """计算 Sloan / Beneish TATA 应计盈余比率 = (净利润 - 经营现金流) / 总资产。"""
    if not cur or not cur.total_assets or cur.total_assets <= 0:
        return None, ""
    np_use = cur.net_profit if cur.net_profit is not None else net_inc
    ocf_use = cur.operating_cashflow if cur.operating_cashflow is not None else ocf
    if np_use is None or ocf_use is None:
        return None, ""
    tata_pct = round((np_use - ocf_use) / cur.total_assets * 100.0, 2)
    if tata_pct <= -3.0:
        status = "现金流大幅领先利润（高含金量）"
    elif tata_pct <= 3.0:
        status = "盈余质量稳健正常"
    elif tata_pct <= 7.0:
        status = "应计项偏高（关注应收/存货）"
    else:
        status = "警惕纸面富贵（Beneish TATA 偏高）"
    return tata_pct, status
