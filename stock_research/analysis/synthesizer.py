"""综合投研决策引擎（整合五维定量 + 大师委员会 + 交易纪律清单 + 多空辩论 + 操作计划）。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import re
from typing import Any, Dict, List, Optional

import numpy as np
import yaml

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


def _analyze_sentiment_flow(
    bundle: ResearchBundle, tech: Optional[TechnicalAnalysisResult] = None
) -> SentimentFlowResult:
    """分析主力资金流向、两融杠杆、实时人气拥挤度、质押/解禁/增减持/回购事件与机构评级共振。"""
    score = 52.0
    highlights: List[str] = []
    event_alerts: List[str] = []
    extras: Dict[str, Any] = dict(bundle.sentiment_extras or {})

    # 1. 主力资金流向（实证 60d IC 为负，不再重仓追涨加分；仅作温和观察与持续流出提示）
    flow_5d = flow_20d = None
    if bundle.capital_flows:
        flow_5d = sum(x.main_net for x in bundle.capital_flows[-5:])
        flow_20d = sum(x.main_net for x in bundle.capital_flows[-20:])
        b20_ref = tech.bias20_pct if tech else None
        if flow_5d > 0 and flow_20d > 0:
            if b20_ref is not None and b20_ref >= 12.0:
                score -= 3
                highlights.append(f"近5/20日主力净流入但乖离已达 {b20_ref:+.1f}%，警惕短期资金拥挤派发。")
            else:
                score += 3
                highlights.append(f"近5日与近20日主力资金温和净流入（5日 {flow_5d/1e8:+.2f} 亿 / 20日 {flow_20d/1e8:+.2f} 亿）。")
        elif flow_5d > 0:
            score += 2
            highlights.append(f"近5日主力资金转向净流入（{flow_5d/1e8:+.2f} 亿元），短期资金承接增强。")
        elif flow_5d < 0 and flow_20d < 0:
            score -= 4
            highlights.append(f"近5日及20日主力资金呈净流出（5日 {flow_5d/1e8:+.2f} 亿 / 20日 {flow_20d/1e8:+.2f} 亿），筹码有派发迹象。")
        else:
            highlights.append(f"近5日主力资金净流出 {flow_5d/1e8:+.2f} 亿元，但20日维度仍维持净流入。")

    # 2. 两融杠杆资金流向（A股 RPTA_WEB_RZRQ_GGMX）
    m_bal = extras.get("margin_balance_yi")
    m_ratio = extras.get("margin_ratio_pct")
    m_5d = extras.get("margin_net_5d_yi")
    m_10d = extras.get("margin_net_10d_yi")
    if m_bal is not None:
        m_desc = f"融资余额 {m_bal:.2f} 亿" + (f"（占流通市值 {m_ratio:.2f}%）" if m_ratio is not None else "")
        if m_10d is not None and m_5d is not None:
            if m_10d >= 0.8 and m_5d > 0:
                score += 6
                highlights.append(f"两融杠杆资金积极加仓：{m_desc}，近5日净买 {m_5d:+.2f} 亿 / 近10日 {m_10d:+.2f} 亿。")
            elif m_10d <= -0.8 and m_5d < 0:
                score -= 5
                highlights.append(f"两融杠杆资金持续撤离：{m_desc}，近5日净卖 {m_5d:+.2f} 亿 / 近10日 {m_10d:+.2f} 亿。")
            else:
                highlights.append(f"两融持仓平稳：{m_desc}（近10日净变动 {m_10d:+.2f} 亿）。")
        if m_ratio is not None and m_ratio >= 10.0:
            event_alerts.append(f"高融资占比（{m_ratio:.1f}%），下跌时需防杠杆盘踩踏")

    # 3. 东财实时全市场人气拥挤度（逆向风险监控）
    hot_rank = extras.get("hot_rank")
    hot_total = extras.get("hot_total") or 5500
    b20 = tech.bias20_pct if tech else None
    if hot_rank is not None:
        if hot_rank <= 50 and b20 is not None and b20 >= 12.0:
            score -= 8
            msg = f"市场情绪极度拥挤：东财人气榜第 {hot_rank}/{hot_total} 名且 BIAS20 达 {b20:+.1f}%，严防一致看多后的高位派发！"
            highlights.append(msg)
            event_alerts.append(f"人气拥挤过热(Top{hot_rank})")
        elif hot_rank <= 200 and (b20 is None or b20 < 8.0):
            score += 3
            highlights.append(f"东财全市场人气排名第 {hot_rank}/{hot_total} 名，资金关注度高且短期未明显过热。")
        elif hot_rank <= 500:
            highlights.append(f"东财全市场人气排名第 {hot_rank}/{hot_total} 名，交投关注度处于中上水平。")

    # 4. 事件驱动与排雷日历（质押 / 未来90日解禁 / 近180日增减持 / 回购）
    pledge_ratio = extras.get("pledge_ratio_pct")
    if pledge_ratio is not None:
        if pledge_ratio >= 50.0:
            score -= 10
            event_alerts.append(f"极高股权质押 {pledge_ratio:.1f}%")
            highlights.append(f"重大事件预警：大股东股权质押比例高达 {pledge_ratio:.1f}%（≥50% 红线），存在流动性与平仓风险。")
        elif pledge_ratio >= 30.0:
            score -= 5
            event_alerts.append(f"高质押 {pledge_ratio:.1f}%")
            highlights.append(f"事件提示：股权质押比例达 {pledge_ratio:.1f}%（≥30%），需跟踪控股股东偿债与解质押进度。")

    u_cnt = extras.get("unlock_90d_count")
    u_cap = extras.get("unlock_90d_cap_yi") or 0.0
    u_ratio = extras.get("unlock_next_ratio_pct")
    u_date = extras.get("unlock_next_date")
    if u_cnt and ((u_ratio is not None and u_ratio >= 3.0) or u_cap >= 10.0):
        score -= 7
        ratio_txt = f"占流通盘 {u_ratio:.1f}%" if u_ratio is not None else f"约 {u_cap:.1f} 亿"
        event_alerts.append(f"90日内解禁({u_date} · {ratio_txt})")
        highlights.append(f"解禁供给预警：未来90天有 {u_cnt} 批限售股解禁（最近 {u_date}，{ratio_txt}，合计市值约 {u_cap:.1f} 亿）。")

    ins_net = extras.get("insider_180d_net_pct")
    if ins_net is not None:
        if ins_net >= 0.2:
            score += 5
            highlights.append(f"近半年重要股东净增持 +{ins_net:.2f}%，产业资本释放积极信号。")
        elif ins_net <= -0.5:
            score -= 6
            event_alerts.append(f"近半年股东净减持 {ins_net:.2f}%")
            highlights.append(f"近半年重要股东累计净减持 {ins_net:.2f}%，需留意减持筹码消化。")

    has_buyback = any(
        ("回购" in (a.title or "")) and ("质押" not in (a.title or "")) and ("逆回购" not in (a.title or ""))
        for a in bundle.announcements
    )
    if has_buyback:
        extras["has_recent_buyback"] = True
        score += 4
        highlights.append("近期公司公告涉及股份回购/注销，对股价与每股收益形成正向催化。")

    # 5. 量价异动情绪（高位放量滞涨预警）
    if tech and tech.volume_ratio_5d is not None and tech.volume_ratio_5d >= 2.2:
        chg = bundle.quote.change_pct or 0.0
        if (b20 is not None and b20 >= 10.0) and chg <= 0.5:
            score -= 6
            highlights.append(f"高位放量滞涨预警：当日量比达 {tech.volume_ratio_5d:.1f}x 但涨幅仅 {chg:+.2f}%，警惕获利盘派发。")
            event_alerts.append("高位放量滞涨")
        elif chg >= 3.0 and (b20 is None or b20 < 10.0):
            score += 4
            highlights.append(f"放量上攻信号：当日量比 {tech.volume_ratio_5d:.1f}x 伴随涨幅 {chg:+.2f}%，买盘介入积极。")

    # 6. 卖方机构评级（A 股卖方评级整体偏乐观，降低盲目加分，仅记录机构覆盖度与明确偏空警示）
    broker_total = len(bundle.broker_reports)
    broker_buy = sum(1 for r in bundle.broker_reports if any(k in r.rating for k in ("买入", "增持", "推荐", "强烈")))
    if broker_total > 0:
        ratio = broker_buy / broker_total
        if ratio >= 0.75:
            score += 2
            highlights.append(f"近半年 {broker_total} 篇券商研报中 {broker_buy} 篇给予买入/增持评级，机构关注度高。")
        elif ratio >= 0.5:
            score += 1

    rec_key = (bundle.quote.analyst_recommendation or "").lower()
    if rec_key in ("strong_buy", "buy"):
        score += 8
        highlights.append(f"国际机构一致评级为「{rec_key}」（覆盖分析师 {bundle.quote.analyst_count or '-'} 位）。")
    elif rec_key in ("underperform", "sell"):
        score -= 10
        highlights.append(f"国际机构一致评级偏空（{rec_key}）。")

    # 7. 新闻与公告舆情
    all_items = bundle.news + bundle.announcements
    pos_cnt = sum(1 for x in all_items if x.sentiment == "positive")
    neg_cnt = sum(1 for x in all_items if x.sentiment == "negative")
    neu_cnt = len(all_items) - pos_cnt - neg_cnt
    if all_items:
        score += (pos_cnt - neg_cnt * 1.4) * 2.5
        highlights.append(f"近期抓取资讯/公告 {len(all_items)} 条（偏多 {pos_cnt} / 中性 {neu_cnt} / 偏空 {neg_cnt}）。")

    # 8. 大盘整体温度计上下文（仅展示参考，不人为拉歪个股相对评分）
    mb = extras.get("market_breadth")
    if isinstance(mb, dict) and mb.get("up_ratio_pct") is not None:
        highlights.append(
            f"A股大盘温度：{mb.get('regime_label')}（全市场上涨 {mb.get('up_cnt')} 家 / 下跌 {mb.get('down_cnt')} 家，赚钱效应 {mb.get('up_ratio_pct'):.1f}%，两市成交约 {mb.get('total_turnover_yi', 0):.0f} 亿）。"
        )

    score = round(float(np.clip(score, 12.0, 94.0)), 1)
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
        event_alerts=event_alerts,
        extras=extras,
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
        if "近期抓取资讯" in h or "A股大盘温度" in h:
            if "近期抓取资讯" in h and sent.news_negative_cnt >= 2 and sent.news_negative_cnt > sent.news_positive_cnt:
                bears.append(h)
            elif "近期抓取资讯" in h and sent.news_positive_cnt >= 3 and sent.news_positive_cnt > sent.news_negative_cnt:
                bulls.append(h)
            continue
        if any(k in h for k in ("净流入", "买入", "strong_buy", "buy", "加仓", "净增持", "回购", "放量上攻")):
            bulls.append(h)
        elif any(k in h for k in ("净流出", "偏空", "sell", "撤离", "拥挤", "质押", "解禁", "净减持", "滞涨")):
            bears.append(h)
    if val.cyclical_status == "高点警惕" and val.cyclical_note:
        bears.insert(0, val.cyclical_note)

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
        fund = analyze_fundamental(bundle.quote, bundle.financials, bundle.sentiment_extras)
        tech = analyze_technical(bundle.kline_records, bundle.quote, self.cfg)
        val = analyze_valuation(
            bundle.ticker,
            bundle.quote,
            fund,
            bundle.valuation_history,
            bundle.broker_reports,
            self.cfg,
            financials=bundle.financials,
        )
        sent = _analyze_sentiment_flow(bundle, tech)
        masters = evaluate_masters_committee(bundle.quote, fund, val, tech)
        risk = analyze_risk(
            bundle.kline_records,
            bundle.quote,
            fund,
            tech,
            self.cfg,
            benchmark_name=bundle.benchmark_name,
            benchmark_records=bundle.benchmark_records,
        )

        # 五维定量分
        pillar_scores: Dict[str, float] = {
            "基本面质量": fund.score,
            "估值性价比": val.score,
            "技术面趋势": tech.score,
            "财务安全度": fund.health_score,
            "资金与催化": sent.score,
        }
        w_f = float(self.cfg.get("scoring.pillar_weights.fundamental", 0.25))
        w_v = float(self.cfg.get("scoring.pillar_weights.valuation", 0.30))
        w_t = float(self.cfg.get("scoring.pillar_weights.technical", 0.12))
        w_h = float(self.cfg.get("scoring.pillar_weights.financial_health", 0.25))
        w_s = float(self.cfg.get("scoring.pillar_weights.sentiment_flow", 0.08))
        # 缺失维度按弃权处理并重归一化权重（与 backtest_scores.py 口径一致，避免无数据默认 50 分拉偏综合分）
        has_val = bool(
            val.fair_value_mid is not None
            or val.pe_ttm is not None
            or val.pb is not None
            or val.dividend_yield_pct is not None
        )
        has_tech = bool(bundle.kline_records and len(bundle.kline_records) >= 15)
        has_sent = bool(
            sent.main_flow_5d is not None
            or sent.northbound_pct is not None
            or sent.highlights
            or sent.event_alerts
            or abs(float(sent.score) - 50.0) > 1e-6
        )
        active_pillars = [
            (fund.score, w_f, True),
            (val.score, w_v, has_val),
            (tech.score, w_t, has_tech),
            (fund.health_score, w_h, True),
            (sent.score, w_s, has_sent),
        ]
        active_w_sum = sum(w for _, w, ok in active_pillars if ok and w > 0)
        if active_w_sum > 1e-9:
            pillar_weighted = sum(sc * w for sc, w, ok in active_pillars if ok and w > 0) / active_w_sum
        else:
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

        # 融合综合得分（85% 五维定量 + 15% 大师共识，减少重复计权）
        raw_overall = 0.85 * pillar_weighted + 0.15 * master_weighted

        # 过热折价：BIAS20 >= 12% 或 RSI14 >= 75 施加递进扣分，避免短期追高标的霸榜
        overheat_pen = 0.0
        if tech.bias20_pct is not None and tech.bias20_pct >= 12.0:
            overheat_pen += min(10.0, (tech.bias20_pct - 12.0) * 0.8 + 2.0)
        if tech.rsi14 is not None and tech.rsi14 >= 75.0:
            overheat_pen += min(6.0, (tech.rsi14 - 75.0) * 0.4 + 1.5)
        overall = round(float(np.clip(raw_overall - overheat_pen, 5.0, 96.0)), 1)

        # 若触发多重重大财务雷区，施加风控保守封顶（借鉴 daily_stock_analysis）
        if len(fund.red_flags) >= 3:
            overall = min(overall, 52.0)

        rating = self._score_to_rating(overall)
        action_plan = self._build_action_plan(bundle, overall, rating, val, tech, risk, fund, sent)
        checklist = _build_checklist(fund, val, tech, masters, action_plan.risk_reward_ratio, self.cfg)
        bull_case, bear_case = _build_debate(fund, val, tech, sent, risk, masters)

        exec_summary = self._build_executive_summary(bundle, overall, rating, fund, val, tech, masters, action_plan)
        deep_dive = self._load_deep_dive_notes(bundle.ticker.symbol)
        quick_takeaways = self._build_quick_takeaways(bundle, overall, rating, fund, val, tech, deep_dive)
        stress_scenarios, stress_note = self._build_stress_scenarios(bundle, fund, val, deep_dive)
        invalidations = self._build_invalidation_conditions(bundle, fund, val, risk, deep_dive)
        tracking = self._build_tracking_checklist(bundle, fund, val, deep_dive)
        data_audit = self._run_self_validation_audit(bundle, fund, val, tech, risk)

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
            quick_takeaways=quick_takeaways,
            stress_scenarios=stress_scenarios,
            stress_note=stress_note,
            invalidation_conditions=invalidations,
            tracking_checklist=tracking,
            deep_dive_notes=deep_dive,
            data_audit=data_audit,
            financial_periods=bundle.financials,
            capital_flows=bundle.capital_flows,
            valuation_history=bundle.valuation_history,
            news=bundle.news,
            announcements=bundle.announcements,
            broker_reports=bundle.broker_reports,
            sources_used=bundle.sources_used,
            warnings=bundle.warnings,
        )

    def _load_deep_dive_notes(self, symbol: str) -> Dict[str, Any]:
        """加载 research_notes/ 下的公司/行业专题深度复核扩展（自动匹配代码或别名列表）。"""
        notes_dir = self.cfg.root_dir / "research_notes"
        if not notes_dir.exists():
            return {}
        sym_u = symbol.upper()
        for fp in sorted(notes_dir.glob("*.yaml")):
            try:
                data = yaml.safe_load(fp.read_text(encoding="utf-8")) or {}
                targets = [str(x).upper() for x in (data.get("symbols") or [fp.stem])]
                if sym_u in targets:
                    return data
            except Exception:
                continue
        return {}

    @staticmethod
    def _build_quick_takeaways(
        bundle: ResearchBundle,
        overall: float,
        rating: str,
        fund: FundamentalAnalysisResult,
        val: ValuationAnalysisResult,
        tech: TechnicalAnalysisResult,
        deep_dive: Dict[str, Any],
    ) -> List[str]:
        if deep_dive.get("quick_takeaways"):
            return list(deep_dive["quick_takeaways"])[:4]

        tk = bundle.ticker
        pe_s = f"PE-TTM {val.pe_ttm:.1f}x" if val.pe_ttm else "估值见多模型对比"
        div_s = f"、股息率 {val.dividend_yield_pct:.2f}%" if val.dividend_yield_pct else ""
        up_s = f"（较估值中枢空间 {val.upside_pct:+.1f}%）" if val.upside_pct is not None else ""
        t1 = f"估值与评级定位：{tk.name}当前综合评分 {overall:.1f}/100（{rating}），{pe_s}{div_s}，估值判定为「{val.status}」{up_s}。"

        roe_s = f"ROE {fund.roe_pct:.1f}%" if fund.roe_pct is not None else "盈利指标平稳"
        rev_s = f"营收同比 {fund.revenue_yoy_pct:+.1f}%" if fund.revenue_yoy_pct is not None else ""
        prof_s = f"净利同比 {fund.profit_yoy_pct:+.1f}%" if fund.profit_yoy_pct is not None else ""
        growth_part = "、".join(x for x in (rev_s, prof_s) if x)
        t2 = f"基本面与财务质地：质量评级 {fund.quality_grade}（{roe_s}{'，' + growth_part if growth_part else ''}），Piotroski 财务排雷 {fund.piotroski_f_score}/{fund.piotroski_max_available}。"

        t3 = (
            f"交易节奏与风控边界：技术面呈「{tech.trend_status}」（BIAS20 {tech.bias20_pct:+.1f}%）；"
            f"若未来盈利下修超过 20%，即使股价下跌 20% 也不会变得更便宜，须同时紧盯业绩兑现与止损纪律。"
            if tech.bias20_pct is not None
            else f"交易节奏与风控边界：技术面呈「{tech.trend_status}」，须同时紧盯业绩兑现与止损纪律。"
        )
        return [t1, t2, t3]

    @staticmethod
    def _build_stress_scenarios(
        bundle: ResearchBundle,
        fund: FundamentalAnalysisResult,
        val: ValuationAnalysisResult,
        deep_dive: Dict[str, Any],
    ) -> tuple[List[Dict[str, Any]], str]:
        """构建情景敏感性测算表（含“股价再跌 20% 时的 PE”与临界点高亮）。"""
        if deep_dive.get("stress_scenarios"):
            return list(deep_dive["stress_scenarios"]), str(deep_dive.get("stress_note") or "")

        pe = val.pe_ttm
        if not pe or pe <= 0 or pe > 120:
            return [], ""

        mkt_cap = bundle.quote.market_cap
        base_profit = (mkt_cap / pe) if (mkt_cap and mkt_cap > 0) else None
        div_y = val.dividend_yield_pct
        payout_est = (div_y / 100.0 * pe) if (div_y and div_y > 0) else None
        if payout_est is not None and payout_est > 0.95:
            payout_est = 0.45

        specs = [
            ("乐观情景（盈利 +15%）", 1.15, False),
            ("基准情景（盈利持平）", 1.00, False),
            ("越跌越贵临界（盈利 −20%）", 0.80, True),
            ("偏弱情景（盈利 −30%）", 0.70, False),
            ("深度承压（盈利 −40%）", 0.60, False),
        ]
        rows: List[Dict[str, Any]] = []
        for label, mult, is_crit in specs:
            sc_pe = round(pe / mult, 1)
            drop20_pe = round(sc_pe * 0.80, 1)
            prof_str = f"≈{base_profit * mult / 1e8:.0f} 亿" if base_profit else f"{mult*100:.0f}% 基准"
            div_str = (
                f"{base_profit * mult * payout_est / 1e8:.0f} 亿"
                if (base_profit and payout_est)
                else "—"
            )
            dy_str = f"{div_y * mult:.2f}%" if div_y else "—"
            rows.append(
                {
                    "scenario": label,
                    "profit": prof_str,
                    "dividend": div_str,
                    "pe_now": f"{sc_pe:.1f}x",
                    "yield_now": dy_str,
                    "pe_drop20": f"{drop20_pe:.1f}x",
                    "is_critical": is_crit,
                }
            )
        note = (
            f"核心洞察：只看「再跌 20% 后 PE」一列——盈利持平时跌 20% 估值降至 {pe*0.8:.1f}x（真便宜）；"
            f"但一旦盈利同步下修超过 20%（临界行），即便股价再跌 20%，PE 仍回到今天的 {pe:.1f}x 甚至更高，构成「越跌越贵」的价值陷阱。"
        )
        return rows, note

    @staticmethod
    def _build_invalidation_conditions(
        bundle: ResearchBundle,
        fund: FundamentalAnalysisResult,
        val: ValuationAnalysisResult,
        risk: RiskAnalysisResult,
        deep_dive: Dict[str, Any],
    ) -> List[str]:
        if deep_dive.get("invalidation_conditions"):
            return list(deep_dive["invalidation_conditions"])

        conds: List[str] = []
        if risk.stop_loss_price:
            conds.append(f"股价收盘连续有效跌破风控止损线 {risk.stop_loss_price:.2f} {bundle.ticker.currency}（技术破位）。")
        if fund.roe_pct is not None and fund.roe_pct >= 12:
            floor = max(8.0, round(fund.roe_pct * 0.65, 1))
            conds.append(f"核心资本回报恶化：年化 ROE 跌破 {floor:.1f}% 或连续两季净利润同比转负超过 -15%。")
        else:
            conds.append("业绩改善证伪：连续两期营业收入或归母净利润增速低于市场一致预期下沿。")
        conds.append("盈利现金含金量恶化：经营现金流/净利润（净现比）持续跌破 0.7x 或出现大额资产/商誉减值。")
        if val.dividend_yield_pct and val.dividend_yield_pct >= 2.5:
            conds.append("股东回报承诺下调：年度派息率或回购力度显著低于历史中枢。")
        else:
            conds.append("行业竞争格局恶化导致核心业务毛利率连续两个季度同比收窄超过 3 个百分点。")
        return conds[:4]

    @staticmethod
    def _build_tracking_checklist(
        bundle: ResearchBundle,
        fund: FundamentalAnalysisResult,
        val: ValuationAnalysisResult,
        deep_dive: Dict[str, Any],
    ) -> List[str]:
        if deep_dive.get("tracking_checklist"):
            return list(deep_dive["tracking_checklist"])

        items = [
            "下期季报/年报：重点核验营收增速、扣非净利润增速与毛利率变化趋势。",
            "现金流与资本开支：跟踪自由现金流（FCF）覆盖分红/回购的能力与资产减值项。",
            "机构一致预期修正：观察卖方对未来 1-2 年 EPS 预测是否出现连续上修或下调。",
            "量价节奏与估值锚：关注 MA20 生命线得失、主力资金流向及估值分位变化。",
        ]
        if bundle.ticker.market in ("A", "HK"):
            items.append("若为 A+H / 港美两地上市标的，同步跟踪跨市场溢价率与汇率波动。")
        return items[:5]

    @staticmethod
    def _run_self_validation_audit(
        bundle: ResearchBundle,
        fund: FundamentalAnalysisResult,
        val: ValuationAnalysisResult,
        tech: TechnicalAnalysisResult,
        risk: RiskAnalysisResult,
    ) -> Dict[str, Any]:
        """借鉴 virattt/dexter 自校验循环：自动审查数据鲜活度、估值一致性与指标完备性。"""
        checks: List[Dict[str, str]] = []

        # 1. 行情与K线时效性
        k_fresh = bool(bundle.kline_records and len(bundle.kline_records) >= 120)
        last_dt = bundle.kline_records[-1]["date"] if bundle.kline_records else "无"
        checks.append(
            {
                "item": "行情与K线长度",
                "status": "pass" if k_fresh else "warn",
                "detail": f"共 {len(bundle.kline_records)} 个交易日，最新至 {last_dt}",
            }
        )

        # 2. 多期财报覆盖
        fin_ok = len(bundle.financials) >= 2
        latest_p = bundle.financials[0].period if bundle.financials else "无"
        checks.append(
            {
                "item": "多期财报完整度",
                "status": "pass" if fin_ok else "warn",
                "detail": f"已拉取 {len(bundle.financials)} 期财报（最新：{latest_p}）",
            }
        )

        # 3. 估值交叉验证（至少 2 套估值模型成功测算）
        valid_models = [k for k, v in val.models_used.items() if v is not None]
        checks.append(
            {
                "item": "估值模型交叉验算",
                "status": "pass" if len(valid_models) >= 2 else "warn",
                "detail": f"{len(valid_models)}/4 套模型有效（{', '.join(valid_models) or '无'}）",
            }
        )

        # 4. 财务排雷完备度（Piotroski + Altman Z + TATA）
        f_ok = fund.piotroski_max_available >= 5
        checks.append(
            {
                "item": "财务排雷审计深度",
                "status": "pass" if f_ok else "warn",
                "detail": f"Piotroski {fund.piotroski_f_score}/{fund.piotroski_max_available} ｜ Altman Z: {fund.altman_zone or '—'}",
            }
        )

        # 5. 基准对比与筹码完整度
        b_ok = bool(risk.equity_curve and tech.chip_profile)
        checks.append(
            {
                "item": "基准Alpha与筹码分布",
                "status": "pass" if b_ok else "warn",
                "detail": f"基准 {risk.benchmark_name or '无'}（Alpha {risk.alpha_1y_pct:+.1f}%）｜ CYQ筹码已计算"
                if (b_ok and risk.alpha_1y_pct is not None)
                else "部分历史基准或筹码序列待补全",
            }
        )

        passed = sum(1 for c in checks if c["status"] == "pass")
        pct = int(round(passed / len(checks) * 100))
        return {
            "completeness_pct": pct,
            "passed": passed,
            "total": len(checks),
            "checks": checks,
        }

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

    @staticmethod
    def _match_sector_board(industry: str, sector_rot: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """将个股申万行业模糊匹配至东财全市场实时行业板块轮动排行。"""
        boards = (sector_rot or {}).get("boards") or {}
        if not boards or not industry:
            return None
        parts = [p.strip() for p in industry.replace("·", "/").split("/") if p.strip()]
        aliases = {
            "白酒": "酿酒行业",
            "油气开采": "石油行业",
            "石油石化": "石油行业",
            "煤炭开采": "煤炭行业",
            "元件": "电子器件",
            "半导体": "电子器件",
            "消费电子": "电子器件",
            "电子": "电子器件",
            "通信设备": "电子信息",
            "通信": "电子信息",
            "软件开发": "电子信息",
            "计算机": "电子信息",
            "水泥": "水泥行业",
            "建筑材料": "建筑建材",
            "农林牧渔": "农林牧渔",
            "航空装备": "飞机制造",
            "国防军工": "飞机制造",
            "自动化设备": "机械行业",
            "工程机械": "机械行业",
            "机械设备": "机械行业",
            "电力设备": "发电设备",
            "电机": "电器行业",
            "小家电": "家电行业",
            "家用电器": "家电行业",
            "非银金融": "金融行业",
            "保险": "金融行业",
            "银行": "金融行业",
            "小金属": "有色金属",
            "金属新材料": "有色金属",
            "有色金属": "有色金属",
            "农化制品": "农药化肥",
            "化学原料": "化工行业",
            "化学制品": "化工行业",
            "基础化工": "化工行业",
            "化学制药": "生物制药",
            "中药": "生物制药",
            "医药生物": "生物制药",
            "休闲食品": "食品行业",
            "食品饮料": "食品行业",
            "服装家纺": "服装鞋类",
            "纺织服饰": "纺织行业",
            "橡胶": "塑料制品",
        }
        cands = []
        for p in reversed(parts):
            cands.append(p)
            if p in aliases:
                cands.append(aliases[p])
            cands.append(p + "行业")
        for c in cands:
            if c in boards:
                return boards[c]
        for c in cands:
            for bname, info in boards.items():
                if c in bname or bname in c:
                    return info
        return None

    def _build_action_plan(
        self,
        bundle: ResearchBundle,
        overall: float,
        rating: str,
        val: ValuationAnalysisResult,
        tech: TechnicalAnalysisResult,
        risk: RiskAnalysisResult,
        fund: Optional[FundamentalAnalysisResult] = None,
        sent: Optional[SentimentFlowResult] = None,
    ) -> ActionPlan:
        price = float(bundle.quote.price)
        cur = bundle.ticker.currency

        # 目标价设定：综合估值中枢存在时始终以它作为「保守目标」，
        # 不再因为现价高于中枢就跳过它去改用可能严重偏高的机构目标价（会造成估值已高估但目标价/盈亏比仍很高的矛盾）
        if val.fair_value_mid and val.fair_value_mid > 0:
            target_cons = round(val.fair_value_mid, 2)
        elif val.analyst_target_mean and val.analyst_target_mean > price * 1.03:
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

        # 盈亏比：分别计算「现价盈亏比」与「理想买区中点盈亏比」，避免追高误判
        risk_dist = max(price - stop_loss, price * 0.02)
        reward_dist = max(target_cons - price, 0.0)
        rr_ratio = round(reward_dist / risk_dist, 2) if risk_dist > 0 else None

        # ATR 驱动的严格单调三批建仓梯子（B1 30% / B2 40% / B3 30%），保证批次间距 >= max(0.8*ATR, 2%) 且高于止损线
        atr_use = tech.atr14 if (tech.atr14 and tech.atr14 > 0) else round(price * 0.025, 2)
        min_gap = max(0.8 * atr_use, price * 0.02)
        b1_px = round(max(buy_high, stop_loss + 1.5 * min_gap), 2)
        b1_px = min(b1_px, round(price, 2))
        b2_floor = round(stop_loss * 1.02, 2)
        b2_px = round(max(buy_low, b1_px - max(atr_use, min_gap)), 2)
        if b1_px - b2_px < min_gap:
            b2_px = round(max(b2_floor, b1_px - min_gap), 2)
        # 严格保证单调性：b1_px > b2_px > stop_loss，防止紧凑止损时 b2 反超 b1
        if b2_px >= b1_px:
            b2_px = round(max(stop_loss * 1.01, b1_px - max(0.01, (b1_px - stop_loss) * 0.45)), 2)
        b3_cand = round(b2_px - max(1.2 * atr_use, min_gap), 2)
        tranche_ladder = [
            {"batch": "B1 试仓", "weight_pct": 30, "price": round(b1_px, 2), "trigger": "回踩企稳首笔试探"},
            {"batch": "B2 主仓", "weight_pct": 40, "price": round(b2_px, 2), "trigger": "核心支撑区逢低加仓"},
        ]
        if b3_cand > stop_loss + 0.5 * atr_use and b2_px - b3_cand >= min_gap * 0.85:
            tranche_ladder.append(
                {"batch": "B3 深回踩", "weight_pct": 30, "price": round(b3_cand, 2), "trigger": "情绪错杀补齐仓位"}
            )
        else:
            tranche_ladder[1]["weight_pct"] = 70

        # 风险预算定仓（单笔最大净值回撤控制在 1.5% 内，叠加波动率与硬上限）
        stop_dist_pct = max(2.0, abs((b1_px - stop_loss) / max(b1_px, 0.01) * 100.0))
        risk_budget_cap = round(min(risk.recommended_max_position_pct, 1.5 / (stop_dist_pct / 100.0)), 1)
        max_pos = max(3.0, min(risk.recommended_max_position_pct, risk_budget_cap))

        # 纪律硬联动：追高过热 / 多重财务雷区 / 周期顶点 / 盈亏比极差时，自动降级操作建议
        overheat_block = (tech.bias20_pct is not None and tech.bias20_pct >= 15.0) or (tech.rsi14 is not None and tech.rsi14 >= 75.0)
        fundamental_block = bool(fund and len(fund.red_flags) >= 2)
        cyclical_block = getattr(val, "cyclical_status", "") == "高点警惕"
        rr_block = rr_ratio is not None and rr_ratio < 1.0

        if rating == "强烈推荐":
            action_label = "分批建仓"
            pos_str = f"{max(4.0, round(max_pos * 0.60, 1))}% ~ {max_pos:.1f}%"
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

        discipline_overrides: List[str] = []
        if rating in ("强烈推荐", "建议买入", "逢低关注"):
            if overheat_block:
                action_label = "严禁追高 · 等待回踩买区"
                pos_str = f"现价 0%（回踩 {buy_low:.2f}~{buy_high:.2f} 后 ≤{round(max_pos * 0.6, 1)}%）"
                discipline_overrides.append("触发短线过热红线(BIAS20≥15%或RSI≥75)")
            elif fundamental_block or cyclical_block:
                action_label = "降档观察 · 严控风险敞口"
                pos_str = f"0% ~ {round(max_pos * 0.40, 1)}%"
                discipline_overrides.append("触发财务排雷或周期高点警示")
            elif rr_block:
                action_label = "赔率不足 · 等待更低买点"
                pos_str = f"0% ~ {round(max_pos * 0.45, 1)}%"
                discipline_overrides.append("现价盈亏比 < 1.0")

        tp_note = (
            f"止盈与追踪纪律：盈利达 +1.5R（约 {round(b1_px + 1.5 * (b1_px - stop_loss), 2):.2f} {cur}）将止损上移至成本价保本；"
            f"接近保守目标位 {target_cons:.2f} {cur} 分批兑现 1/3~1/2 仓位，余仓采用 2.5×ATR 吊灯移动止损。"
            if target_cons > price * 1.03
            else f"估值警戒：现价（{price:.2f} {cur}）已高于保守估值中枢（{target_cons:.2f} {cur}），不宜按现价追入，已有持仓建议逢高分批兑现并用 2×ATR 移动止盈保护利润。"
        )
        notes = [
            f"分批建仓纪律：优先在 {buy_low:.2f} ~ {buy_high:.2f} {cur} 支撑/回踩带按梯子分批介入，避免单日情绪化满仓追高{val_caution}。",
            f"风控止损纪律：若收盘有效跌破 {stop_loss:.2f} {cur}（较现价 {risk.stop_loss_pct:+.1f}%）或核心业绩逻辑证伪，果断执行减仓止损。",
            tp_note,
        ]
        if discipline_overrides:
            notes.insert(0, "纪律联锁提示：" + "；".join(discipline_overrides) + "，已自动下调即时操作档位。")

        # 1) 中长期投资建议（价值/基本面/周期/估值安全边际视角）
        roe_txt = f"ROE {fund.roe_pct:.1f}%" if (fund and fund.roe_pct is not None) else "基本面平稳"
        q_grade = fund.quality_grade if fund else "B"
        up_txt = f"估值空间 {val.upside_pct:+.1f}%" if val.upside_pct is not None else val.status
        cyc_txt = f"；周期提示：{val.cyclical_status}" if getattr(val, "cyclical_status", "") else ""
        alert_txt = f"；需关注事件：{', '.join(sent.event_alerts[:2])}" if (sent and sent.event_alerts) else ""
        long_term_plan = {
            "rating": rating,
            "action_label": action_label,
            "horizon": horizon,
            "buy_zone": f"{buy_low:.2f} ~ {buy_high:.2f} {cur}",
            "target_conservative": round(target_cons, 2),
            "target_optimistic": round(target_opt, 2),
            "stop_loss_price": round(stop_loss, 2),
            "position_pct": pos_str,
            "tranche_ladder": tranche_ladder,
            "core_thesis": f"基本面质量 {q_grade} 级（{roe_txt}），当前估值「{val.status}」（{up_txt}）{cyc_txt}{alert_txt}。",
            "execution_steps": notes,
        }

        # 2) 短线交易建议（K线走势 + 大盘市场情绪 + 板块轮动 + 资金拥挤度视角）
        ex = (sent.extras if sent else {}) or {}
        mb = ex.get("market_breadth") or {}
        srot = ex.get("sector_rotation") or {}
        ind_str = bundle.ticker.industry or bundle.quote.industry or ""
        matched_board = self._match_sector_board(ind_str, srot)

        # 大盘情绪研判
        up_ratio = mb.get("up_ratio_pct")
        regime = mb.get("regime_label") or ""
        turn_yi = mb.get("total_turnover_yi")
        if up_ratio is not None:
            turn_s = f"，两市成交 {int(turn_yi)} 亿" if turn_yi else ""
            sentiment_basis = f"大盘情绪「{regime}」（全市场上涨家数占比 {up_ratio:.1f}%{turn_s}）"
        else:
            sentiment_basis = "跨市场标的以自身量价与资金承接为主"

        hr = ex.get("hot_rank")
        m5 = ex.get("margin_net_5d_yi")
        f5 = sent.main_flow_5d if sent else None
        flow_parts = []
        if f5 is not None:
            flow_parts.append(f"5日主力 {f5/1e8:+.2f}亿")
        if m5 is not None:
            flow_parts.append(f"5日两融 {m5:+.2f}亿")
        if hr is not None:
            flow_parts.append(f"东财人气第{hr}名")
        if flow_parts:
            sentiment_basis += "；个股资金情绪：" + " / ".join(flow_parts) + "。"

        # 板块轮动研判
        top_in = srot.get("top_inflow") or []
        top_hot_names = "、".join(f"{x['name']}({x['chg_pct']:+.1f}%)" for x in top_in[:3] if x.get("chg_pct") is not None)
        sec_score_adj = 0.0
        if matched_board:
            rk = matched_board["rank_inflow"]
            tot_b = matched_board["total_boards"]
            b_chg = matched_board.get("chg_pct") or 0.0
            b_net = matched_board.get("main_net_yi")
            b_amt = matched_board.get("amount_yi")
            ldr = f"（领涨 {matched_board['leader_name']} {matched_board.get('leader_chg_pct', 0):+.1f}%）" if matched_board.get("leader_name") else ""
            if rk <= max(10, int(tot_b * 0.25)) and b_chg > 0:
                sec_stage = "主线领涨风口"
                sec_score_adj = 8.0
            elif rk >= int(tot_b * 0.72) or (b_net is not None and b_net < -5.0 and b_chg < -0.5) or b_chg < -1.0:
                sec_stage = "轮动退潮承压"
                sec_score_adj = -6.0
            else:
                sec_stage = "震荡轮动过渡"
                sec_score_adj = 0.0
            flow_metric = f" / 主力净流 {b_net:+.1f}亿" if b_net is not None else (f" / 板块成交 {b_amt:.1f}亿" if b_amt is not None else "")
            sector_basis = (
                f"所属板块「{matched_board['name']}」处于【{sec_stage}】（全市场行业第 {rk}/{tot_b} 名，"
                f"板块涨跌 {b_chg:+.2f}%{flow_metric}{ldr}）"
                + (f"；当前全市场领涨前3板块：{top_hot_names}。" if top_hot_names else "。")
            )
        else:
            sector_basis = (
                f"所属行业「{ind_str or '综合'}」"
                + (f"；当前A股主线资金净流入前3板块：{top_hot_names}，注意高低切换节奏。" if top_hot_names else "，重点观察板块内部龙头风向。")
            )

        # 短线交易得分与信号决策
        st_score = float(tech.score) + sec_score_adj
        if up_ratio is not None:
            if up_ratio >= 60:
                st_score += 4.0
            elif up_ratio <= 30:
                st_score -= 5.0
        if f5 is not None and f5 > 0:
            st_score += 4.0
        elif f5 is not None and f5 < 0:
            st_score -= 3.0

        b20 = tech.bias20_pct or 0.0
        j_val = tech.kdj_j if tech.kdj_j is not None else 50.0
        rsi_val = tech.rsi14 if tech.rsi14 is not None else 50.0
        is_squeeze = "收口" in (tech.boll_status or "")
        td_lbl = (tech.td_sequential or {}).get("label", "")

        sup1 = tech.support_levels[0] if tech.support_levels else round(price * 0.96, 2)
        res1 = tech.resistance_levels[0] if tech.resistance_levels else round(price * 1.07, 2)
        atr_val = tech.atr14 or round(price * 0.03, 2)
        st_stop = round(max(sup1 * 0.985, price - 1.6 * atr_val, price * 0.88), 2)
        if st_stop >= price * 0.985:
            st_stop = round(price * 0.955, 2)
        st_tp = round(max(res1, price * 1.05), 2)

        td_is_high9 = bool(re.search(r"高\s*(?:[9]|\d{2,})|上涨九转计数\s*9\s*/\s*9", td_lbl))
        if b20 >= 14.0 or rsi_val >= 74.0 or td_is_high9:
            st_signal = "短线防追高 / 逢高减仓止盈"
            st_pos = "0% ~ 5%（只卖不追）"
            st_trigger = f"乖离率已达 {b20:+.1f}%（RSI {rsi_val:.1f} / {td_lbl or '短线偏热'}），严禁追涨；若已有盈利，靠近 {st_tp:.2f} {cur} 分批兑现，回踩 MA10({(tech.ma10 or sup1):.2f}) 缩量企稳后再考虑。"
        elif tech.trend_status == "多头排列" and st_score >= 65:
            st_signal = "右侧趋势低吸（顺势做多）"
            st_pos = "10% ~ 15%"
            low_ref = round(max(sup1, (tech.ma10 or price * 0.97) * 0.995), 2)
            st_trigger = f"多头趋势与资金共振，可在回踩 {low_ref:.2f} ~ {price:.2f} {cur}（MA5/MA10附近）不破时低吸，或放量突破 {st_tp:.2f} 跟随。"
        elif (j_val <= 12.0 or rsi_val <= 37.0 or "低9" in td_lbl) and ("底背离" in tech.obv_status or any("底背离" in p.get("name", "") for p in tech.patterns_detected)):
            st_signal = "左侧超跌潜伏（轻仓博弈反弹）"
            st_pos = "5% ~ 8%（快进快出）"
            st_trigger = f"短线已呈超跌信号（KDJ-J={j_val:.1f} / RSI={rsi_val:.1f}），等待日内出现缩量下影线或放量阳线站上 MA5({(tech.ma5 or price):.2f}) 时轻仓博弈反抽 {st_tp:.2f}。"
        elif is_squeeze:
            st_signal = "布林极度收口（待放量变盘跟随）"
            st_pos = "5% 试探 / 突破加仓"
            st_trigger = f"布林带极度收口待选方向，向上放量（量比≥1.5x）突破 {min(res1, tech.boll_upper or res1):.2f} {cur} 可右侧跟进；若放量跌破 {sup1:.2f} 则放弃。"
        elif tech.trend_status == "空头排列" or st_score < 45:
            st_signal = "短线观望（等待右侧止跌企稳）"
            st_pos = "0%（空仓等待）"
            st_trigger = f"均线与短期动能偏弱，切勿盲目接飞刀；需等待放量阳线收复 MA10({(tech.ma10 or price*1.02):.2f}) 且 MACD 绿柱明显缩短后再择机参与。"
        else:
            st_signal = "区间波段高抛低吸（控制节奏）"
            st_pos = "5% ~ 10%"
            st_trigger = f"当前处于震荡整理期，围绕第一支撑 {sup1:.2f} {cur} 低吸、第一阻力 {st_tp:.2f} {cur} 附近高抛，不破不立、不做追高。"

        tech_basis = (
            f"日K「{tech.candle_desc}」，{tech.trend_status}（技术分 {tech.score:.1f}），"
            f"MACD「{tech.macd_signal}」，KDJ-J={j_val:.1f}，RSI={rsi_val:.1f}"
            + (f"（近1年「{bt_name}」实测10日胜率 {bt_win:.0f}%）" if (bt_name := (getattr(tech, "signal_backtest", None) or {}).get("best_strategy")) and (bt_win := (getattr(tech, "signal_backtest", None) or {}).get("best_win_10d_pct")) is not None else "")
            + "。"
        )
        short_term_plan = {
            "signal": st_signal,
            "horizon": "3~15 个交易日",
            "position_pct": st_pos,
            "entry_trigger": st_trigger,
            "stop_loss_price": st_stop,
            "take_profit_price": st_tp,
            "matched_board": matched_board["name"] if matched_board else "",
            "matched_rank": matched_board["rank_inflow"] if matched_board else None,
            "matched_total": matched_board["total_boards"] if matched_board else None,
            "matched_chg": matched_board.get("chg_pct") if matched_board else None,
            "tech_basis": tech_basis,
            "sentiment_basis": sentiment_basis,
            "sector_basis": sector_basis,
            "discipline_notes": [
                f"短线入场前先看大盘情绪与板块是否同步承接，逆大盘硬抄底仓位不超过 5%。",
                f"短线严格止损位 {st_stop:.2f} {cur}：收盘跌破即无条件止损，绝不把短线套单硬熬成“被动长线”。",
                f"短线目标止盈位 {st_tp:.2f} {cur}：到达压力位或遇到放量长上影/红柱转缩时果断落袋。",
            ],
        }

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
            long_term_plan=long_term_plan,
            short_term_plan=short_term_plan,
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
