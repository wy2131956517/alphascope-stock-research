"""综合投研决策引擎（整合五维定量 + 大师委员会 + 交易纪律清单 + 多空辩论 + 操作计划）。"""

from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Optional

import numpy as np

from ..config import AppConfig
from ..models import (
    ActionPlan,
    ChecklistItem,
    FundamentalAnalysisResult,
    MasterVerdict,
    ResearchBundle,
    ResearchReport,
    RiskAnalysisResult,
    SentimentFlowResult,
    TechnicalAnalysisResult,
    ValuationAnalysisResult,
)
from .fundamental import analyze_fundamental
from .masters import evaluate_masters_committee
from .risk import analyze_risk
from .technical import analyze_technical
from .valuation import analyze_valuation


def _analyze_sentiment_flow(bundle: ResearchBundle) -> SentimentFlowResult:
    """分析主力资金流向（A股）、机构评级共振与最新新闻/公告舆情。"""
    score = 52.0
    highlights: List[str] = []

    # 1. 主力资金流向（A股）
    flow_5d = flow_20d = None
    if bundle.capital_flows:
        flow_5d = sum(x.main_net for x in bundle.capital_flows[-5:])
        flow_20d = sum(x.main_net for x in bundle.capital_flows[-20:])
        if flow_5d > 0 and flow_20d > 0:
            score += 14
            highlights.append(f"近5日与近20日主力资金持续净流入（5日 {flow_5d/1e8:+.2f} 亿 / 20日 {flow_20d/1e8:+.2f} 亿）。")
        elif flow_5d > 0:
            score += 7
            highlights.append(f"近5日主力资金转向净流入（{flow_5d/1e8:+.2f} 亿元），短期资金承接增强。")
        elif flow_5d < 0 and flow_20d < 0:
            score -= 10
            highlights.append(f"近5日及20日主力资金呈净流出（5日 {flow_5d/1e8:+.2f} 亿 / 20日 {flow_20d/1e8:+.2f} 亿），筹码有派发迹象。")
        else:
            score -= 3
            highlights.append(f"近5日主力资金净流出 {flow_5d/1e8:+.2f} 亿元，但20日维度仍维持净流入。")

    # 2. 卖方机构评级
    broker_total = len(bundle.broker_reports)
    broker_buy = sum(1 for r in bundle.broker_reports if any(k in r.rating for k in ("买入", "增持", "推荐", "强烈")))
    if broker_total > 0:
        ratio = broker_buy / broker_total
        if ratio >= 0.75:
            score += 10
            highlights.append(f"近半年 {broker_total} 篇券商研报中 {broker_buy} 篇给予买入/增持评级，机构覆盖积极。")
        elif ratio >= 0.5:
            score += 4

    rec_key = (bundle.quote.analyst_recommendation or "").lower()
    if rec_key in ("strong_buy", "buy"):
        score += 10
        highlights.append(f"国际机构一致评级为「{rec_key}」（覆盖分析师 {bundle.quote.analyst_count or '-'} 位）。")
    elif rec_key in ("underperform", "sell"):
        score -= 12
        highlights.append(f"国际机构一致评级偏空（{rec_key}）。")

    # 3. 新闻与公告舆情
    all_items = bundle.news + bundle.announcements
    pos_cnt = sum(1 for x in all_items if x.sentiment == "positive")
    neg_cnt = sum(1 for x in all_items if x.sentiment == "negative")
    neu_cnt = len(all_items) - pos_cnt - neg_cnt
    if all_items:
        score += (pos_cnt - neg_cnt * 1.4) * 3.0
        highlights.append(f"近期抓取资讯/公告 {len(all_items)} 条（偏多 {pos_cnt} / 中性 {neu_cnt} / 偏空 {neg_cnt}）。")

    score = round(float(np.clip(score, 15.0, 92.0)), 1)
    signal = "偏多" if score >= 60 else ("偏空" if score <= 42 else "中性")

    return SentimentFlowResult(
        score=score,
        signal=signal,
        main_flow_5d=flow_5d,
        main_flow_20d=flow_20d,
        news_positive_cnt=pos_cnt,
        news_negative_cnt=neg_cnt,
        news_neutral_cnt=neu_cnt,
        broker_buy_cnt=broker_buy,
        broker_total_cnt=broker_total,
        highlights=highlights or ["当前暂无显著异常资金流或极端舆情信号，情绪面中性。"],
    )


def _build_checklist(
    fund: FundamentalAnalysisResult,
    val: ValuationAnalysisResult,
    tech: TechnicalAnalysisResult,
    masters: List[MasterVerdict],
    rr_ratio: Optional[float],
    cfg: AppConfig,
) -> List[ChecklistItem]:
    """构建交易纪律检查清单（直接借鉴 ZhuLinsen/daily_stock_analysis 决策仪表盘）。"""
    items: List[ChecklistItem] = []

    # 1. 均线多头趋势
    if tech.trend_status == "多头排列":
        items.append(ChecklistItem("均线趋势排列", "pass", "✓", tech.trend_status, "MA5 > MA10 > MA20 标准多头，顺势而为。"))
    elif tech.trend_status in ("震荡偏强", "震荡整理"):
        items.append(ChecklistItem("均线趋势排列", "warn", "⚠️", tech.trend_status, "尚未形成明确多头加速，宜分批低吸不追涨。"))
    else:
        items.append(ChecklistItem("均线趋势排列", "fail", "❌", tech.trend_status, "均线偏空承压，左侧介入需极高估值安全边际并严设止损。"))

    # 2. 乖离率防追高纪律
    b20 = tech.bias20_pct
    warn_line = float(cfg.get("risk.bias20_warn_pct", 8.0))
    danger_line = float(cfg.get("risk.bias20_danger_pct", 15.0))
    if b20 is None:
        items.append(ChecklistItem("乖离率防追高", "warn", "⚠️", "N/A", "缺少20日均线数据。"))
    elif b20 >= danger_line:
        items.append(ChecklistItem("乖离率防追高", "fail", "❌", f"BIAS20 {b20:+.1f}%", f"显著超买（≥{danger_line:.0f}%），严禁追高！"))
    elif b20 >= warn_line:
        items.append(ChecklistItem("乖离率防追高", "warn", "⚠️", f"BIAS20 {b20:+.1f}%", f"偏离20日线较远（≥{warn_line:.0f}%），等待回踩确认。"))
    else:
        items.append(ChecklistItem("乖离率防追高", "pass", "✓", f"BIAS20 {b20:+.1f}%", "股价贴近或低于均线成本区，无短期追高风险。"))

    # 3. 估值安全边际
    if val.score >= 62:
        items.append(ChecklistItem("估值安全边际", "pass", "✓", f"{val.status} ({val.upside_pct:+.1f}%)" if val.upside_pct is not None else val.status, "估值具备向上修复空间与保护垫。"))
    elif val.score >= 45:
        items.append(ChecklistItem("估值安全边际", "warn", "⚠️", f"{val.status} ({val.upside_pct:+.1f}%)" if val.upside_pct is not None else val.status, "估值基本合理，超额收益更依赖盈利增长兑现。"))
    else:
        items.append(ChecklistItem("估值安全边际", "fail", "❌", f"{val.status} ({val.upside_pct:+.1f}%)" if val.upside_pct is not None else val.status, "当前估值溢价较高，容错空间有限。"))

    # 4. 财务健康与排雷
    if not fund.red_flags and fund.health_score >= 65:
        items.append(ChecklistItem("财务排雷审计", "pass", "✓", f"质量 {fund.quality_grade} / F-Score {fund.piotroski_f_score}/{fund.piotroski_max_available}", "未检测到重大财务风险，盈利与现金流匹配良好。"))
    elif len(fund.red_flags) <= 1 and fund.health_score >= 48:
        items.append(ChecklistItem("财务排雷审计", "warn", "⚠️", f"质量 {fund.quality_grade} ({len(fund.red_flags)}项提示)", fund.red_flags[0] if fund.red_flags else "财务指标总体平稳但需持续跟踪。"))
    else:
        items.append(ChecklistItem("财务排雷审计", "fail", "❌", f"质量 {fund.quality_grade} ({len(fund.red_flags)}项警示)", "；".join(fund.red_flags[:2])))

    # 5. 投资大师委员会共识
    bull_m = sum(1 for m in masters if m.signal == "看多")
    bear_m = sum(1 for m in masters if m.signal == "看空")
    if bull_m >= 3 and bear_m == 0:
        items.append(ChecklistItem("大师委员会共识", "pass", "✓", f"{bull_m}多 / {len(masters)-bull_m-bear_m}中 / {bear_m}空", "多数投资流派达成看多一致，逻辑共振。"))
    elif bull_m >= 2 and bull_m > bear_m:
        items.append(ChecklistItem("大师委员会共识", "warn", "⚠️", f"{bull_m}多 / {len(masters)-bull_m-bear_m}中 / {bear_m}空", "流派观点存在一定分歧（如成长与深度价值视角差异）。"))
    else:
        items.append(ChecklistItem("大师委员会共识", "fail", "❌", f"{bull_m}多 / {len(masters)-bull_m-bear_m}中 / {bear_m}空", "投资委员会整体偏谨慎，缺乏跨流派共识支持。"))

    # 6. 风险收益比 (盈亏比)
    min_rr = float(cfg.get("risk.min_risk_reward_ratio", 1.5))
    if rr_ratio is not None and rr_ratio >= min_rr:
        items.append(ChecklistItem("潜在盈亏比", "pass", "✓", f"{rr_ratio:.2f} : 1", f"目标收益相对止损风险 ≥ {min_rr:.1f}:1，赔率合算。"))
    elif rr_ratio is not None and rr_ratio >= 1.0:
        items.append(ChecklistItem("潜在盈亏比", "warn", "⚠️", f"{rr_ratio:.2f} : 1", "盈亏比一般，可通过等待回调至更低买点改善赔率。"))
    else:
        items.append(ChecklistItem("潜在盈亏比", "fail", "❌", f"{rr_ratio:.2f} : 1" if rr_ratio is not None else "偏低", "现价追入风险收益比不佳，耐心等待更优价格区间。"))

    return items


def _build_debate(
    fund: FundamentalAnalysisResult,
    val: ValuationAnalysisResult,
    tech: TechnicalAnalysisResult,
    sent: SentimentFlowResult,
    risk: RiskAnalysisResult,
    masters: List[MasterVerdict],
) -> tuple[List[str], List[str]]:
    """构建结构化多空辩论论据（借鉴 TradingAgents Bull vs. Bear Researchers）。"""
    bulls: List[str] = []
    bears: List[str] = []

    bulls.extend(fund.strengths[:3])
    for h in val.highlights:
        if any(k in h for k in ("上行空间", "偏低", "低分位", "甜蜜区", "红利", "目标均价")):
            bulls.append(h)
        elif any(k in h for k in ("溢价", "泡沫", "高分位", "偏高", "透支")):
            bears.append(h)

    for h in tech.highlights:
        if any(k in h for k in ("多头", "金叉", "年线（", "性价比佳")) and "下方" not in h:
            bulls.append(h)
        elif any(k in h for k in ("空头", "死叉", "超买", "追高", "下方", "承压")):
            bears.append(h)

    for h in sent.highlights:
        if "近期抓取资讯" in h:
            if sent.news_negative_cnt >= 2 and sent.news_negative_cnt > sent.news_positive_cnt:
                bears.append(h)
            elif sent.news_positive_cnt >= 3 and sent.news_positive_cnt > sent.news_negative_cnt:
                bulls.append(h)
            continue
        if any(k in h for k in ("净流入", "买入", "strong_buy", "buy")):
            bulls.append(h)
        elif any(k in h for k in ("净流出", "偏空", "sell")):
            bears.append(h)

    bears.extend(fund.red_flags[:3])
    bears.extend(risk.warnings[:2])

    # 补充大师视角中最鲜明的多/空观点
    top_bull_m = max(masters, key=lambda m: m.score)
    top_bear_m = min(masters, key=lambda m: m.score)
    if top_bull_m.score >= 60:
        bulls.append(f"【{top_bull_m.master_name}视角】{top_bull_m.summary}")
    if top_bear_m.score <= 48:
        bears.append(f"【{top_bear_m.master_name}视角】{top_bear_m.summary}")

    if not bulls:
        bulls.append("公司保持正常经营，若后续业绩超预期或市场风格切换，存在估值修复弹性。")
    if not bears:
        bears.append("宏观经济波动、行业竞争格局变化及系统性估值下杀仍构成潜在下行风险。")

    # 去重保序
    bulls = list(dict.fromkeys(bulls))[:6]
    bears = list(dict.fromkeys(bears))[:6]
    return bulls, bears


class ResearchSynthesizer:
    """将聚合数据包转化为结构化、可执行、高可读性的最终投研报告。"""

    def __init__(self, cfg: AppConfig) -> None:
        self.cfg = cfg

    def analyze(self, bundle: ResearchBundle) -> ResearchReport:
        fund = analyze_fundamental(bundle.quote, bundle.financials)
        tech = analyze_technical(bundle.kline_records, bundle.quote, self.cfg)
        val = analyze_valuation(
            bundle.ticker,
            bundle.quote,
            fund,
            bundle.valuation_history,
            bundle.broker_reports,
            self.cfg,
        )
        sent = _analyze_sentiment_flow(bundle)
        masters = evaluate_masters_committee(bundle.quote, fund, val, tech)
        risk = analyze_risk(bundle.kline_records, bundle.quote, fund, tech, self.cfg)

        # 五维定量分
        pillar_scores: Dict[str, float] = {
            "基本面质量": fund.score,
            "估值性价比": val.score,
            "技术面趋势": tech.score,
            "财务安全度": fund.health_score,
            "资金与催化": sent.score,
        }
        w_f = float(self.cfg.get("scoring.pillar_weights.fundamental", 0.30))
        w_v = float(self.cfg.get("scoring.pillar_weights.valuation", 0.25))
        w_t = float(self.cfg.get("scoring.pillar_weights.technical", 0.20))
        w_h = float(self.cfg.get("scoring.pillar_weights.financial_health", 0.15))
        w_s = float(self.cfg.get("scoring.pillar_weights.sentiment_flow", 0.10))
        pillar_weighted = (
            fund.score * w_f
            + val.score * w_v
            + tech.score * w_t
            + fund.health_score * w_h
            + sent.score * w_s
        )

        # 大师委员会加权分
        m_weights = self.cfg.get("scoring.master_weights", {}) or {}
        m_num = 0.0
        m_den = 0.0
        for mv in masters:
            w = float(m_weights.get(mv.master_id, 0.2))
            m_num += mv.score * w
            m_den += w
        master_weighted = m_num / m_den if m_den > 0 else pillar_weighted

        # 融合综合得分（70% 五维定量 + 30% 大师共识）
        overall = round(float(np.clip(0.70 * pillar_weighted + 0.30 * master_weighted, 5.0, 96.0)), 1)

        # 若触发严重乖离率或多重重大财务雷区，施加风控保守封顶（借鉴 daily_stock_analysis）
        if len(fund.red_flags) >= 3:
            overall = min(overall, 52.0)

        rating = self._score_to_rating(overall)
        action_plan = self._build_action_plan(bundle, overall, rating, val, tech, risk)
        checklist = _build_checklist(fund, val, tech, masters, action_plan.risk_reward_ratio, self.cfg)
        bull_case, bear_case = _build_debate(fund, val, tech, sent, risk, masters)

        exec_summary = self._build_executive_summary(bundle, overall, rating, fund, val, tech, masters, action_plan)

        return ResearchReport(
            generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            ticker=bundle.ticker,
            quote=bundle.quote,
            overall_score=overall,
            rating=rating,
            pillar_scores=pillar_scores,
            fundamental=fund,
            valuation=val,
            technical=tech,
            sentiment_flow=sent,
            risk=risk,
            masters=masters,
            checklist=checklist,
            bull_case=bull_case,
            bear_case=bear_case,
            action_plan=action_plan,
            executive_summary=exec_summary,
            financial_periods=bundle.financials,
            capital_flows=bundle.capital_flows,
            valuation_history=bundle.valuation_history,
            news=bundle.news,
            announcements=bundle.announcements,
            broker_reports=bundle.broker_reports,
            sources_used=bundle.sources_used,
            warnings=bundle.warnings,
        )

    def _score_to_rating(self, score: float) -> str:
        t = self.cfg.get("scoring.rating_thresholds", {}) or {}
        if score >= float(t.get("strong_buy", 78)):
            return "强烈推荐"
        if score >= float(t.get("buy", 66)):
            return "建议买入"
        if score >= float(t.get("accumulate", 56)):
            return "逢低关注"
        if score >= float(t.get("hold", 45)):
            return "中性观望"
        if score >= float(t.get("reduce", 34)):
            return "谨慎减持"
        return "回避"

    def _build_action_plan(
        self,
        bundle: ResearchBundle,
        overall: float,
        rating: str,
        val: ValuationAnalysisResult,
        tech: TechnicalAnalysisResult,
        risk: RiskAnalysisResult,
    ) -> ActionPlan:
        price = float(bundle.quote.price)
        cur = bundle.ticker.currency

        # 目标价设定：优先采用综合估值中枢 / 上沿 / 技术阻力
        target_cons = val.fair_value_mid if (val.fair_value_mid and val.fair_value_mid > price * 1.03) else None
        if target_cons is None:
            if val.analyst_target_mean and val.analyst_target_mean > price * 1.03:
                target_cons = round(val.analyst_target_mean, 2)
            elif tech.resistance_levels:
                target_cons = round(max(tech.resistance_levels[0], price * 1.10), 2)
            else:
                target_cons = round(price * 1.12, 2)

        target_opt = val.fair_value_high if (val.fair_value_high and val.fair_value_high > target_cons * 1.03) else round(target_cons * 1.15, 2)
        stop_loss = risk.stop_loss_price or round(price * 0.92, 2)

        # 理想买入区间（严守不追高纪律，且始终保证买点严格高于止损位！）
        if tech.bias20_pct is not None and tech.bias20_pct > 5.0 and tech.ma20:
            buy_high = min(price * 0.99, max(tech.ma10 or tech.ma20, tech.ma20 * 1.02))
        elif tech.ma10 and tech.ma10 < price:
            buy_high = min(price, tech.ma10 * 1.015)
        else:
            buy_high = price * 0.995

        buy_high = max(buy_high, stop_loss * 1.03)
        buy_low = tech.support_levels[0] if tech.support_levels else price * 0.955
        buy_low = min(buy_low, buy_high * 0.98)
        buy_low = max(buy_low, stop_loss * 1.015)
        if buy_low >= buy_high:
            buy_low = round(stop_loss * 1.015, 2)
            buy_high = round(max(buy_high, buy_low * 1.02), 2)

        val_caution = ""
        if val.fair_value_mid and price > val.fair_value_mid * 1.12:
            val_caution = f"（注：当前股价高于估值中枢 {val.fair_value_mid:.2f} {cur}，左侧长期配置建议更耐心等待估值回归）"

        # 盈亏比 = (保守目标价 - 现价) / (现价 - 止损价)
        risk_dist = max(price - stop_loss, price * 0.02)
        reward_dist = max(target_cons - price, 0.0)
        rr_ratio = round(reward_dist / risk_dist, 2) if risk_dist > 0 else None

        max_pos = risk.recommended_max_position_pct
        if rating == "强烈推荐":
            action_label = "分批建仓"
            pos_str = f"{max(5.0, round(max_pos * 0.65, 1))}% ~ {max_pos:.1f}%"
            horizon = "中长期 (6-18个月)"
        elif rating == "建议买入":
            action_label = "回调低吸 / 分批配置"
            pos_str = f"{max(3.0, round(max_pos * 0.45, 1))}% ~ {round(max_pos * 0.85, 1)}%"
            horizon = "中长期 (6-12个月)"
        elif rating == "逢低关注":
            action_label = "轻仓试探 / 等待击球点"
            pos_str = f"0% ~ {round(max_pos * 0.50, 1)}%"
            horizon = "波段/中期 (3-12个月)"
        elif rating == "中性观望":
            action_label = "持有观察 / 暂不追高"
            pos_str = f"0% ~ {round(max_pos * 0.30, 1)}%"
            horizon = "观察等待催化"
        elif rating == "谨慎减持":
            action_label = "逢高减仓 / 控制敞口"
            pos_str = "建议逐步降至 5% 以下"
            horizon = "防御风控为主"
        else:
            action_label = "空仓回避"
            pos_str = "0%"
            horizon = "回避等待基本面反转"

        notes = [
            f"分批建仓纪律：优先在 {buy_low:.2f} ~ {buy_high:.2f} {cur} 支撑/回踩带分 2~3 笔介入，避免单日情绪化满仓追高{val_caution}。",
            f"风控止损纪律：若收盘有效跌破 {stop_loss:.2f} {cur}（较现价 {risk.stop_loss_pct:+.1f}%）或核心业绩逻辑证伪，果断执行减仓止损。",
            f"止盈与动态跟踪：接近保守目标位 {target_cons:.2f} {cur} 可分批兑现部分利润，结合下期财报增速与估值分位动态上移止盈线。",
        ]

        return ActionPlan(
            rating=rating,
            action_label=action_label,
            suggested_position_pct=pos_str,
            ideal_buy_zone=f"{buy_low:.2f} ~ {buy_high:.2f} {cur}",
            stop_loss_price=round(stop_loss, 2),
            target_price_conservative=round(target_cons, 2),
            target_price_optimistic=round(target_opt, 2),
            risk_reward_ratio=rr_ratio,
            horizon=horizon,
            execution_notes=notes,
        )

    @staticmethod
    def _build_executive_summary(
        bundle: ResearchBundle,
        overall: float,
        rating: str,
        fund: FundamentalAnalysisResult,
        val: ValuationAnalysisResult,
        tech: TechnicalAnalysisResult,
        masters: List[MasterVerdict],
        plan: ActionPlan,
    ) -> str:
        tk = bundle.ticker
        q = bundle.quote
        bull_m = sum(1 for m in masters if m.signal == "看多")
        val_part = (
            f"当前估值「{val.status}」（综合合理中枢约 {val.fair_value_mid:.2f} {tk.currency}，潜在空间 {val.upside_pct:+.1f}%）"
            if val.fair_value_mid is not None and val.upside_pct is not None
            else f"当前估值判定为「{val.status}」"
        )
        pe_part = f"，PE-TTM {val.pe_ttm:.1f}x" if val.pe_ttm else ""
        roe_part = f"ROE {fund.roe_pct:.1f}%" if fund.roe_pct is not None else "基本面平稳"
        return (
            f"{tk.name}（{tk.symbol}，{tk.market}股）最新价 {q.price:.2f} {tk.currency}，综合调研评分 {overall:.1f}/100，"
            f"给予「{rating}」评级（建议策略：{plan.action_label}）。"
            f"基本面质量评级 {fund.quality_grade}（{roe_part}，Piotroski 财务审计 {fund.piotroski_f_score}/{fund.piotroski_max_available}）；"
            f"{val_part}{pe_part}；技术面呈「{tech.trend_status}」；"
            f"投资大师委员会 5 大流派中有 {bull_m} 位看多。"
        )
