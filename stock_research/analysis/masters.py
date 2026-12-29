"""投资大师委员会定量评估引擎（深度借鉴 virattt/ai-hedge-fund 多流派投票思想）。"""

from __future__ import annotations

from typing import List

import numpy as np

from ..models import (
    FundamentalAnalysisResult,
    MasterVerdict,
    QuoteData,
    TechnicalAnalysisResult,
    ValuationAnalysisResult,
)
from ..utils.symbols import is_financial_sector


def _to_verdict(
    master_id: str,
    master_name: str,
    style_tag: str,
    score: float,
    reasons: List[str],
    summary: str,
) -> MasterVerdict:
    s = round(float(np.clip(score, 5.0, 96.0)), 1)
    if s >= 64:
        signal = "看多"
    elif s <= 42:
        signal = "看空"
    else:
        signal = "中性"
    conviction = int(round(min(95.0, max(35.0, abs(s - 52.0) * 1.6 + 42.0))))
    return MasterVerdict(
        master_id=master_id,
        master_name=master_name,
        style_tag=style_tag,
        score=s,
        signal=signal,
        conviction_pct=conviction,
        summary=summary,
        reasons=reasons[:4],
    )


def evaluate_masters_committee(
    quote: QuoteData,
    fund: FundamentalAnalysisResult,
    val: ValuationAnalysisResult,
    tech: TechnicalAnalysisResult,
) -> List[MasterVerdict]:
    """用 5 大经典投资流派（巴菲特/格雷厄姆/彼得林奇/欧奈尔/皮奥特罗基）并行审视同一标的。"""
    verdicts: List[MasterVerdict] = []

    # 1. 沃伦·巴菲特 (Warren Buffett) — 护城河与质量价值
    wb = 50.0
    wb_reasons: List[str] = []
    if fund.roe_pct is not None:
        if fund.roe_pct >= 20:
            wb += 18
            wb_reasons.append(f"ROE 高达 {fund.roe_pct:.1f}%（远超 15% 护城河门槛）")
        elif fund.roe_pct >= 15:
            wb += 12
            wb_reasons.append(f"ROE 为 {fund.roe_pct:.1f}%，资本回报持续优秀")
        elif fund.roe_pct < 10:
            wb -= 14
            wb_reasons.append(f"ROE 仅 {fund.roe_pct:.1f}%，未体现强劲经济护城河")
    is_financial = is_financial_sector(quote.industry, quote.sector)
    if fund.gross_margin_pct is not None and not is_financial:
        if fund.gross_margin_pct >= 45:
            wb += 10
            wb_reasons.append(f"毛利率 {fund.gross_margin_pct:.1f}%，拥有显著定价权")
        elif fund.gross_margin_pct < 20:
            wb -= 8
            wb_reasons.append(f"毛利率 {fund.gross_margin_pct:.1f}% 偏低，行业竞争激烈")
    if fund.ocf_to_net_profit is not None:
        if fund.ocf_to_net_profit >= 1.0:
            wb += 8
            wb_reasons.append(f"净现比 {fund.ocf_to_net_profit:.2f}x，自由现金流创造能力强")
        elif fund.ocf_to_net_profit < 0.6:
            wb -= 10
            wb_reasons.append(f"净现比仅 {fund.ocf_to_net_profit:.2f}x，盈利质量打折")
    if fund.debt_to_asset_pct is not None and not is_financial:
        if fund.debt_to_asset_pct <= 40:
            wb += 6
        elif fund.debt_to_asset_pct >= 70:
            wb -= 10
            wb_reasons.append(f"资产负债率 {fund.debt_to_asset_pct:.1f}% 偏高，杠杆防御力不足")
    if val.upside_pct is not None:
        if val.upside_pct >= 15:
            wb += 12
            wb_reasons.append(f"相对内在估值存在 +{val.upside_pct:.1f}% 安全边际（好公司+好价格）")
        elif val.upside_pct <= -15:
            wb -= 12
            wb_reasons.append(f"估值溢价约 {abs(val.upside_pct):.1f}%，好公司但当前出价偏贵")
    wb_sum = (
        "具备护城河与现金流壁垒且估值合理，符合长期复利持有标准。"
        if wb >= 64
        else ("商业质地可圈可点，但价格安全边际或盈利确定性尚需等待更好击球点。" if wb >= 45 else "护城河特征或安全边际不满足价值投资核心要求。")
    )
    verdicts.append(_to_verdict("warren_buffett", "沃伦·巴菲特", "护城河与质量复利", wb, wb_reasons, wb_sum))

    # 2. 本杰明·格雷厄姆 (Benjamin Graham) — 防御型深度价值
    bg = 50.0
    bg_reasons: List[str] = []
    if val.graham_number and val.current_price > 0:
        g_gap = (val.graham_number - val.current_price) / val.current_price * 100.0
        if g_gap >= 10:
            bg += 20
            bg_reasons.append(f"现价低于格雷厄姆数（{val.graham_number:.2f}）约 {g_gap:.1f}%，存在深度折价")
        elif g_gap >= -15:
            bg += 6
            bg_reasons.append(f"现价接近格雷厄姆防御线（{val.graham_number:.2f}）")
        else:
            bg -= 14
            bg_reasons.append(f"现价高于格雷厄姆数（{val.graham_number:.2f}），不属经典烟蒂/深度低估")
    if val.pe_ttm is not None and val.pe_ttm > 0:
        if val.pe_ttm <= 15:
            bg += 14
            bg_reasons.append(f"PE-TTM={val.pe_ttm:.1f}x ≤ 15x，满足防御型投资者市盈率纪律")
        elif val.pe_ttm <= 25:
            bg += 2
        else:
            bg -= 12
            bg_reasons.append(f"PE-TTM={val.pe_ttm:.1f}x 显著高于 15x 防御上限")
    if val.pe_ttm and val.pb and val.pe_ttm > 0 and val.pb > 0:
        pe_pb = val.pe_ttm * val.pb
        if pe_pb <= 22.5:
            bg += 10
            bg_reasons.append(f"PE×PB={pe_pb:.1f} ≤ 22.5，严守格雷厄姆经典估值铁律")
        elif pe_pb >= 80:
            bg -= 8
    if fund.current_ratio is not None and not is_financial:
        if fund.current_ratio >= 2.0:
            bg += 8
            bg_reasons.append(f"流动比率 {fund.current_ratio:.2f} ≥ 2.0，短期偿债缓冲充裕")
        elif fund.current_ratio < 1.0:
            bg -= 10
            bg_reasons.append(f"流动比率 {fund.current_ratio:.2f} < 1.0，短期流动性偏紧")
    if val.dividend_yield_pct and val.dividend_yield_pct >= 2.5:
        bg += 6
        bg_reasons.append(f"股息率 {val.dividend_yield_pct:.2f}%，提供稳定现金分红保护")
    bg_sum = (
        "安全边际厚实、资产负债稳健，满足防御型深度价值选股准则。"
        if bg >= 64
        else ("估值与防御特征居中，缺乏深度折价保护垫。" if bg >= 43 else "市盈率/市净率溢价较高，不符合格雷厄姆保守安全边际原则。")
    )
    verdicts.append(_to_verdict("ben_graham", "本杰明·格雷厄姆", "深度价值与安全边际", bg, bg_reasons, bg_sum))

    # 3. 彼得·林奇 (Peter Lynch) — GARP 合理价格成长
    pl = 50.0
    pl_reasons: List[str] = []
    # 林奇六类股自动分类
    g_rev = fund.revenue_yoy_pct or 0.0
    g_prof = fund.profit_yoy_pct if fund.profit_yoy_pct is not None else g_rev
    if g_prof >= 20:
        lynch_type = "快速增长型 (Fast Grower)"
        pl += 14
    elif g_prof >= 8:
        lynch_type = "稳定增长型 (Stalwart)"
        pl += 8
    elif g_prof >= 0:
        lynch_type = "缓慢增长型 (Slow Grower)"
        pl += 0
    else:
        lynch_type = "周期/困境承压型 (Cyclical/Turnaround)"
        pl -= 10
    pl_reasons.append(f"林奇分类归属「{lynch_type}」（营收同比 {g_rev:+.1f}%，净利同比 {g_prof:+.1f}%）")

    if val.peg is not None and val.peg > 0:
        if val.peg <= 1.0:
            pl += 18
            pl_reasons.append(f"PEG={val.peg:.2f} ≤ 1.0，成长与估值高度匹配")
        elif val.peg <= 1.6:
            pl += 7
            pl_reasons.append(f"PEG={val.peg:.2f} 处于合理成长溢价区间")
        elif val.peg >= 2.5:
            pl -= 14
            pl_reasons.append(f"PEG={val.peg:.2f} 偏高，为增长支付了过高溢价")
    elif val.pe_ttm and val.pe_ttm <= 18 and g_prof >= 8:
        pl += 10
        pl_reasons.append(f"低市盈率（{val.pe_ttm:.1f}x）配合稳健盈利增长")

    if fund.debt_to_asset_pct is not None and not is_financial:
        if fund.debt_to_asset_pct <= 50:
            pl += 5
            pl_reasons.append("资产负债率可控，成长扩张未依赖激进举债")
        elif fund.debt_to_asset_pct >= 75:
            pl -= 8

    pl_sum = (
        f"归类为{lynch_type}，成长增速与估值性价比协调，具备 GARP 配置价值。"
        if pl >= 64
        else (f"归类为{lynch_type}，需跟踪业绩增速是否能消化当前估值倍数。" if pl >= 44 else f"归类为{lynch_type}，当前增速与估值匹配度偏弱。")
    )
    verdicts.append(_to_verdict("peter_lynch", "彼得·林奇", "GARP 合理价格成长", pl, pl_reasons, pl_sum))

    # 4. 威廉·欧奈尔 (William O'Neil) — CAN SLIM 趋势动量
    wo = 50.0
    wo_reasons: List[str] = []
    if tech.trend_status == "多头排列":
        wo += 16
        wo_reasons.append("均线呈标准多头排列，符合顺势趋势加速形态")
    elif tech.trend_status == "空头排列":
        wo -= 18
        wo_reasons.append("均线空头排列，违背 CAN SLIM 右侧强势股纪律")
    elif tech.trend_status == "震荡偏强":
        wo += 6

    if tech.dist_52w_high_pct is not None:
        if tech.dist_52w_high_pct >= -12:
            wo += 12
            wo_reasons.append(f"距52周新高仅 {tech.dist_52w_high_pct:.1f}%，处于强势领涨通道")
        elif tech.dist_52w_high_pct <= -30:
            wo -= 10
            wo_reasons.append(f"较52周高点回撤 {abs(tech.dist_52w_high_pct):.1f}%，上方套牢阻力较重")

    if tech.ret_60d_pct is not None:
        if tech.ret_60d_pct >= 12:
            wo += 8
            wo_reasons.append(f"近60日涨幅 +{tech.ret_60d_pct:.1f}%，中期相对强度突出")
        elif tech.ret_60d_pct <= -12:
            wo -= 8
            wo_reasons.append(f"近60日跌幅 {tech.ret_60d_pct:.1f}%，中期动能偏弱")

    if fund.profit_yoy_pct is not None and fund.profit_yoy_pct >= 15:
        wo += 10
        wo_reasons.append(f"业绩同比 +{fund.profit_yoy_pct:.1f}%，符合 CAN SLIM 盈利爆发催化")

    if tech.bias20_pct is not None and tech.bias20_pct > 15:
        wo -= 8
        wo_reasons.append(f"20日乖离率 +{tech.bias20_pct:.1f}% 远离枢轴买点，短线不宜盲目追突破")

    wo_sum = (
        "量价趋势与中期动量共振向上，符合右侧强势股特征。"
        if wo >= 64
        else ("趋势尚在构筑或震荡换手期，等待放量突破关键阻力确认。" if wo >= 44 else "中期走势弱势空头，不符合右侧动量介入条件。")
    )
    verdicts.append(_to_verdict("william_oneil", "威廉·欧奈尔", "CAN SLIM 趋势动量", wo, wo_reasons, wo_sum))

    # 5. 约瑟夫·皮奥特罗基 (Joseph Piotroski) — 财务质量与历史估值锚
    jp = 50.0
    jp_reasons: List[str] = []
    if fund.piotroski_max_available >= 4:
        ratio = fund.piotroski_f_score / fund.piotroski_max_available
        jp += (ratio - 0.5) * 44.0
        jp_reasons.append(f"Piotroski F-Score 得分 {fund.piotroski_f_score}/{fund.piotroski_max_available}（财务改善率 {ratio*100:.0f}%）")
    if val.pe_percentile is not None:
        if val.pe_percentile <= 25:
            jp += 16
            jp_reasons.append(f"PE 处于历史 {val.pe_percentile:.1f}% 低分位，量化估值均值回归胜率高")
        elif val.pe_percentile >= 75:
            jp -= 14
            jp_reasons.append(f"PE 处于历史 {val.pe_percentile:.1f}% 高分位，量化赔率偏低")
    if fund.fcf_yield_pct is not None:
        if fund.fcf_yield_pct >= 4.0:
            jp += 8
            jp_reasons.append(f"自由现金流收益率 {fund.fcf_yield_pct:.1f}%，现金回报扎实")
    if fund.red_flags:
        jp -= min(16.0, 6.0 * len(fund.red_flags))
        jp_reasons.append(f"检测到 {len(fund.red_flags)} 项财务风险提示，扣减安全分")

    jp_sum = (
        "财务基本面健康度高且未触发明显财务雷区，量化质量因子突出。"
        if jp >= 64
        else ("财务质量中规中矩，未出现严重恶化但也缺乏显著超额因子。" if jp >= 44 else "财务改善因子或现金流质量偏弱，需防范基本面下修风险。")
    )
    verdicts.append(_to_verdict("piotroski_quant", "皮奥特罗基量化", "F-Score 财务质量因子", jp, jp_reasons, jp_sum))

    return verdicts
