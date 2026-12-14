"""高可读性结构化 Markdown 研报生成器（适配 GitHub / Obsidian / 飞书 / 钉钉 / Notion）。"""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from ..models import ResearchReport


def _fn(v: Optional[float], suf: str = "", digits: int = 2, signed: bool = False) -> str:
    if v is None:
        return "—"
    s = f"{v:+.{digits}f}" if signed else f"{v:.{digits}f}"
    return f"{s}{suf}"


def _fcap(v: Optional[float], cur: str = "") -> str:
    if v is None:
        return "—"
    sign = "-" if v < 0 else ""
    av = abs(v)
    if av >= 1e12:
        return f"{sign}{av/1e12:.2f}万亿 {cur}".strip()
    if av >= 1e8:
        return f"{sign}{av/1e8:.2f}亿 {cur}".strip()
    if av >= 1e4:
        return f"{sign}{av/1e4:.1f}万 {cur}".strip()
    return f"{sign}{av:.0f} {cur}".strip()


def _bar(score: float, width: int = 12) -> str:
    n = int(round(max(0.0, min(100.0, score)) / 100.0 * width))
    return "🟩" * (n // 2) + "⬜" * ((width - n) // 2) if False else ("█" * n + "░" * (width - n))


def render_markdown_report(report: ResearchReport) -> str:
    """将 ResearchReport 渲染为层次清晰、便于阅读与分享的 Markdown 研报。"""
    tk = report.ticker
    q = report.quote
    f = report.fundamental
    v = report.valuation
    t = report.technical
    r = report.risk
    p = report.action_plan
    s = report.sentiment_flow

    lines: List[str] = []
    lines.append(f"# 📊 {tk.name}（{tk.symbol} · {tk.market}股）深度投研报告")
    lines.append("")
    lines.append(
        f"> **报告生成时间**：{report.generated_at} ｜ **所属行业**：{tk.industry or q.industry or '未分类'} ｜ "
        f"**综合评分**：**{report.overall_score:.1f} / 100** ｜ **投资评级**：**{report.rating}** ｜ **风险等级**：{r.risk_level}"
    )
    lines.append("")
    lines.append("## 一、核心结论与一键决策仪表盘")
    lines.append("")
    if report.quick_takeaways:
        lines.append("### ⚡ 速读 · 三句话")
        for idx, qt in enumerate(report.quick_takeaways, 1):
            lines.append(f"{idx}. {qt}")
        lines.append("")
    lines.append(report.executive_summary)
    lines.append("")

    if report.ai_commentary:
        lines.append("### 🤖 AI 投委会深度研判")
        lines.append("")
        lines.append(report.ai_commentary)
        lines.append("")

    # 关键价格与操作锚点表
    lines.append("### 操作计划与价位锚点")
    lines.append("")
    lines.append("| 核心维度 | 指标/建议值 | 说明与纪律 |")
    lines.append("| :--- | :--- | :--- |")
    lines.append(f"| **最新股价 / 涨跌幅** | **{q.price:.2f} {tk.currency}** ({_fn(q.change_pct, '%', 2, True)}) | 总市值：{_fcap(q.market_cap, tk.currency)} |")
    lines.append(f"| **投资评级与策略** | **{report.rating}**（{p.action_label}） | 适配周期：{p.horizon} |")
    lines.append(f"| **理想买入区间** | **{p.ideal_buy_zone}** | 严守不追高纪律，优先回踩支撑分批建仓 |")
    lines.append(f"| **风控止损价** | **{_fn(p.stop_loss_price, ' ' + tk.currency)}** ({_fn(r.stop_loss_pct, '%', 1, True)}) | 结合 ATR(14) 波动与下方关键支撑位动态测算 |")
    lines.append(f"| **阶段目标价（保守/乐观）** | **{_fn(p.target_price_conservative)} / {_fn(p.target_price_optimistic)} {tk.currency}** | 潜在盈亏比：**{_fn(p.risk_reward_ratio, ' : 1')}** |")
    lines.append(f"| **建议仓位区间** | **{p.suggested_position_pct}** | 波动率风险预算单股上限：{r.recommended_max_position_pct:.1f}% |")
    lines.append("")

    lines.append("**执行纪律备忘：**")
    for note in p.execution_notes:
        lines.append(f"- {note}")
    lines.append("")

    lt_p = getattr(p, "long_term_plan", None) or {}
    st_p = getattr(p, "short_term_plan", None) or {}
    if lt_p or st_p:
        lines.append("### 🏛️ 中长期投资建议 vs ⚡ 短线交易建议（含市场情绪与板块轮动）")
        lines.append("")
        if lt_p:
            lines.append(f"- **中长期投资（{lt_p.get('horizon', p.horizon)}）**：**{lt_p.get('rating', report.rating)}（{lt_p.get('action_label', p.action_label)}）** ｜ 买区 `{lt_p.get('buy_zone', p.ideal_buy_zone)}` ｜ 仓位 `{lt_p.get('position_pct', p.suggested_position_pct)}` ｜ 止损 `{_fn(lt_p.get('stop_loss_price'))}` ｜ 逻辑：{lt_p.get('core_thesis', '')}")
        if st_p:
            lines.append(f"- **短线交易（{st_p.get('horizon', '3~15个交易日')}）**：**{st_p.get('signal', '')}** ｜ 仓位 `{st_p.get('position_pct', '')}` ｜ 短线止损 `{_fn(st_p.get('stop_loss_price'))}` ｜ 短线止盈 `{_fn(st_p.get('take_profit_price'))}`")
            lines.append(f"  - K线技术：{st_p.get('tech_basis', '')}")
            lines.append(f"  - 市场情绪：{st_p.get('sentiment_basis', '')}")
            lines.append(f"  - 板块轮动：{st_p.get('sector_basis', '')}")
            lines.append(f"  - 入场触发：{st_p.get('entry_trigger', '')}")
        lines.append("")

    # 五维评分 + 交易纪律检查清单
    lines.append("### 五维定量评分")
    lines.append("")
    lines.append("| 评估维度 | 得分 (0-100) | 强度可视化 |")
    lines.append("| :--- | :---: | :--- |")
    for dim, sc in report.pillar_scores.items():
        lines.append(f"| {dim} | **{sc:.1f}** | `{_bar(sc)}` |")
    lines.append("")

    lines.append("### 交易纪律检查清单（借鉴 `daily_stock_analysis`）")
    lines.append("")
    lines.append("| 状态 | 检查项 | 当前状态 | 纪律说明 |")
    lines.append("| :---: | :--- | :--- | :--- |")
    for chk in report.checklist:
        lines.append(f"| {chk.symbol} | **{chk.name}** | {chk.value} | {chk.detail} |")
    lines.append("")

    # 二、多空辩论
    lines.append("## 二、多空对抗辩论（借鉴 `TradingAgents`）")
    lines.append("")
    lines.append("### 🟢 看多核心论据（Bull Case）")
    for b in report.bull_case:
        lines.append(f"- {b}")
    lines.append("")
    lines.append("### 🔴 看空风险与证伪点（Bear Case）")
    for b in report.bear_case:
        lines.append(f"- {b}")
    lines.append("")

    if report.stress_scenarios:
        dd = report.deep_dive_notes or {}
        st_title = dd.get("stress_title") or "情景敏感性测算（含“再跌 20% 临界点”）"
        d_col = dd.get("stress_driver_col") or "情景假设"
        lines.append(f"### 📐 {st_title}")
        lines.append("")
        lines.append(f"| {d_col} | 预期净利润 | 估算分红 | 现价 PE | 现价股息率 | 再跌 20% 后 PE |")
        lines.append("| :--- | :---: | :---: | :---: | :---: | :---: |")
        for row in report.stress_scenarios:
            mark = " **← 临界**" if row.get("is_critical") else ""
            lines.append(
                f"| {row.get('scenario')}{mark} | {row.get('profit')} | {row.get('dividend')} | "
                f"{row.get('pe_now')} | {row.get('yield_now')} | {row.get('pe_drop20')} |"
            )
        lines.append("")
        if report.stress_note:
            lines.append(f"> {report.stress_note}")
            lines.append("")

    dd = report.deep_dive_notes or {}
    if dd.get("core_reconciliations") or dd.get("structural_variables"):
        lines.append(f"### 🔍 {dd.get('title') or '买方深度逻辑复核与结构性变量'}")
        lines.append("")
        for it in dd.get("core_reconciliations") or []:
            lines.append(f"- **【{it.get('status')}】{it.get('label')}**：{it.get('detail')}")
        for it in dd.get("structural_variables") or []:
            lines.append(f"- **{it.get('title')}**：{it.get('detail')}")
        if dd.get("dual_discipline"):
            lines.append(f"- **双条件建仓纪律**：{dd['dual_discipline']}")
        lines.append("")

    if report.invalidation_conditions or report.tracking_checklist:
        lines.append("### 🚨 结论失效条件（证伪红线）与后续跟踪清单")
        lines.append("")
        if report.invalidation_conditions:
            lines.append("**结论失效条件（触发任一应重估而非加仓）：**")
            for ic in report.invalidation_conditions:
                lines.append(f"- ❌ {ic}")
            lines.append("")
        if report.tracking_checklist:
            lines.append("**后续高频跟踪清单：**")
            for tk_item in report.tracking_checklist:
                lines.append(f"- 🔭 {tk_item}")
            lines.append("")

    # 三、投资大师委员会
    lines.append("## 三、投资大师委员会投票（借鉴 `virattt/ai-hedge-fund`）")
    lines.append("")
    lines.append("| 投资大师 | 风格流派 | 信号 | 得分 | 信念度 | 核心评语与关键依据 |")
    lines.append("| :--- | :--- | :---: | :---: | :---: | :--- |")
    for m in report.masters:
        badge = "🟢 看多" if m.signal == "看多" else ("🔴 看空" if m.signal == "看空" else "🟡 中性")
        reason_txt = "；".join(m.reasons[:2]) if m.reasons else m.summary
        lines.append(f"| **{m.master_name}** | {m.style_tag} | {badge} | **{m.score:.1f}** | {m.conviction_pct}% | {m.summary}（{reason_txt}） |")
    lines.append("")

    # 四、基本面与财务质量审计
    lines.append("## 四、基本面与财务质量审计（借鉴 `FinRobot` 确定性财务计算）")
    lines.append("")
    lines.append(
        f"- **基本面得分**：**{f.score:.1f}/100** ｜ **财务安全分**：**{f.health_score:.1f}/100** ｜ "
        f"**综合质量等级**：**{f.quality_grade}** ｜ **Piotroski F-Score**：**{f.piotroski_f_score}/{f.piotroski_max_available}**"
    )
    lines.append("")
    lines.append("| 核心财务指标 | 数值 | 核心财务指标 | 数值 |")
    lines.append("| :--- | :---: | :--- | :---: |")
    lines.append(f"| 净资产收益率 (ROE) | {_fn(f.roe_pct, '%')} | 总资产收益率 (ROA) | {_fn(f.roa_pct, '%')} |")
    lines.append(f"| 销售毛利率 | {_fn(f.gross_margin_pct, '%')} | 销售净利率 | {_fn(f.net_margin_pct, '%')} |")
    lines.append(f"| 营收同比增速 | {_fn(f.revenue_yoy_pct, '%', 2, True)} | 净利润同比增速 | {_fn(f.profit_yoy_pct, '%', 2, True)} |")
    lines.append(f"| 资产负债率 | {_fn(f.debt_to_asset_pct, '%')} | 流动比率 | {_fn(f.current_ratio)} |")
    lines.append(f"| 净现比 (OCF/净利润) | {_fn(f.ocf_to_net_profit, 'x')} | 自由现金流收益率 (FCF Yield) | {_fn(f.fcf_yield_pct, '%')} |")
    lines.append(f"| Altman Z''-Score 信用区 | {_fn(f.altman_z_score)}（{f.altman_zone or '—'}） | 应计盈余质量 (Beneish TATA) | {_fn(f.accrual_ratio_pct, '%', 2, True)}（{f.accrual_status or '—'}） |")
    lines.append("")

    if report.financial_periods:
        lines.append("### 多期财务走势表")
        lines.append("")
        lines.append("| 报告期 | 营业收入 | 营收同比 | 归母净利润 | 净利同比 | ROE | 毛利率 | 净利率 | 资产负债率 |")
        lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
        for fp in report.financial_periods[:6]:
            lines.append(
                f"| {fp.period} | {_fcap(fp.revenue)} | {_fn(fp.revenue_yoy_pct, '%', 1, True)} | "
                f"{_fcap(fp.net_profit)} | {_fn(fp.net_profit_yoy_pct, '%', 1, True)} | "
                f"{_fn(fp.roe_pct, '%', 1)} | {_fn(fp.gross_margin_pct, '%', 1)} | "
                f"{_fn(fp.net_margin_pct, '%', 1)} | {_fn(fp.debt_to_asset_pct, '%', 1)} |"
            )
        lines.append("")

    if f.piotroski_details:
        lines.append("**Piotroski 财务健康逐项核查：**")
        for d in f.piotroski_details:
            lines.append(f"- {d}")
        lines.append("")

    # 五、多模型交叉估值
    lines.append("## 五、多模型交叉估值分析")
    lines.append("")
    lines.append(
        f"- **估值状态**：**{v.status}**（得分 **{v.score:.1f}/100**）｜ "
        f"**综合合理价值区间**：{_fn(v.fair_value_low)} ~ {_fn(v.fair_value_high)} {tk.currency}（中枢 **{_fn(v.fair_value_mid)}**，潜在空间 **{_fn(v.upside_pct, '%', 1, True)}**）"
    )
    lines.append("")
    lines.append("| 估值指标 / 模型 | 测算值 | 参考对比（现价 {:.2f}） |".format(v.current_price))
    lines.append("| :--- | :---: | :--- |")
    lines.append(f"| 市盈率 PE-TTM / 远期 PE | {_fn(v.pe_ttm, 'x')} / {_fn(v.forward_pe, 'x')} | 历史分位：{_fn(v.pe_percentile, '%', 1)} |")
    lines.append(f"| 市净率 PB / 市销率 PS | {_fn(v.pb, 'x')} / {_fn(v.ps_ttm, 'x')} | PB历史分位：{_fn(v.pb_percentile, '%', 1)} |")
    lines.append(f"| PEG / EV-EBITDA / 股息率 | {_fn(v.peg)} / {_fn(v.ev_to_ebitda, 'x')} / {_fn(v.dividend_yield_pct, '%')} | — |")
    for m_name, m_val in v.models_used.items():
        gap = f"{(m_val - v.current_price)/v.current_price*100:+.1f}%" if (m_val and v.current_price > 0) else "—"
        lines.append(f"| {m_name} | {_fn(m_val, ' ' + tk.currency)} | 较现价空间：{gap} |")
    lines.append("")
    for h in v.highlights:
        lines.append(f"- {h}")
    lines.append("")

    # 六、技术面、资金面与风险画像
    lines.append("## 六、技术趋势、资金动向与风险画像")
    lines.append("")
    lines.append("| 技术/风控指标 | 数值 | 技术/风控指标 | 数值 |")
    lines.append("| :--- | :---: | :--- | :---: |")
    lines.append(f"| 均线趋势 / 得分 | {t.trend_status} ({t.score:.1f}) | 最新日K线解构 | {getattr(t, 'candle_desc', '') or '—'} |")
    lines.append(f"| MA5 / MA10 / MA20 | {_fn(t.ma5)} / {_fn(t.ma10)} / {_fn(t.ma20)} | MA60 / MA250(年线) / VWAP20 | {_fn(t.ma60)} / {_fn(t.ma250)} / {_fn(getattr(t, 'vwap20', None))} |")
    lines.append(f"| 乖离率 BIAS5 / BIAS20 | {_fn(t.bias5_pct, '%', 1, True)} / {_fn(t.bias20_pct, '%', 1, True)} | 布林带状态 / 带宽 | {getattr(t, 'boll_status', '') or '—'}（位置 {_fn(t.boll_pos_pct, '%', 0)} / 带宽 {_fn(getattr(t, 'boll_width_pct', None), '%', 1)}） |")
    lines.append(f"| MACD 状态 / 柱动能 | {t.macd_signal}（{getattr(t, 'macd_hist_trend', '') or '—'}） | DIF / DEA / MACD柱 | {_fn(t.macd_dif, '', 3)} / {_fn(t.macd_dea, '', 3)} / {_fn(t.macd_hist, '', 3, True)} |")
    lines.append(f"| KDJ(9,3,3) 状态 | {getattr(t, 'kdj_signal', '') or '—'}（K={_fn(t.kdj_k,'',1)}/D={_fn(t.kdj_d,'',1)}/J={_fn(t.kdj_j,'',1)}） | RSI(14) / CCI(14) / WR(14) | {_fn(t.rsi14, '', 1)} ({t.rsi_status}) / {_fn(getattr(t, 'cci14', None), '', 0, True)} / {_fn(getattr(t, 'wr14', None), '', 1)} |")
    lines.append(f"| 5日量比 / OBV 能量潮 | {_fn(t.volume_ratio_5d, 'x')} / {getattr(t, 'obv_status', '') or '—'} | DMI/ADX(14) 趋势强度 | {getattr(t, 'adx_status', '') or '—'}（ADX={_fn(getattr(t, 'adx14', None), '', 1)}） |")
    lines.append(f"| 阶段涨跌 (5/20/60日) | {_fn(t.ret_5d_pct, '%', 1, True)} / {_fn(t.ret_20d_pct, '%', 1, True)} / {_fn(t.ret_60d_pct, '%', 1, True)} | 距52周高/低点 | {_fn(t.dist_52w_high_pct, '%', 1, True)} / {_fn(t.dist_52w_low_pct, '%', 1, True)} |")
    lines.append(f"| 关键支撑位 | {', '.join(f'{x:.2f}' for x in t.support_levels) or '—'} | 关键阻力位 | {', '.join(f'{x:.2f}' for x in t.resistance_levels) or '—'} |")
    lines.append(f"| 近1年年化波动率 | {_fn(r.annual_volatility_pct, '%', 1)} | 近1年最大回撤 | {_fn(r.max_drawdown_1y_pct, '%', 1)} |")
    lines.append(f"| 夏普 / 索提诺 / 卡玛 | {_fn(r.sharpe_ratio_1y)} / {_fn(r.sortino_ratio_1y)} / {_fn(r.calmar_ratio_1y)} | 日度 VaR(95%) / Beta | {_fn(r.var_95_daily_pct, '%')} / {_fn(r.beta)} |")
    lines.append(f"| 1年收益 vs {r.benchmark_name or '基准'} | {_fn(r.stock_return_1y_pct, '%', 1, True)} vs {_fn(r.benchmark_return_1y_pct, '%', 1, True)} | 超额 Alpha / 日胜率 | {_fn(r.alpha_1y_pct, '%', 1, True)} / {_fn(r.win_rate_daily_pct, '%', 1)} |")
    lines.append("")

    if t.chip_profile:
        cp = t.chip_profile
        lines.append(
            f"**筹码分布（CYQ 借鉴 `go-stock`/`InStock`）**：获利盘比例 **{cp.get('winner_ratio_pct')}%** ｜ "
            f"市场平均成本 **{cp.get('avg_cost')}** ｜ 主力筹码峰(POC) **{cp.get('poc_price')}** ｜ 90%集中度 **{cp.get('concentration_90_pct')}%**"
        )
    if t.td_sequential:
        lines.append(f"**神奇九转（TD Sequential）**：{t.td_sequential.get('label')}")
    if t.patterns_detected:
        pat_txt = "；".join(f"[{p['signal']}]{p['name']}({p['detail']})" for p in t.patterns_detected)
        lines.append(f"**形态与背离识别**：{pat_txt}")
    lines.append("")

    if s.highlights:
        lines.append("**资金面与情绪摘要：**")
        for h in s.highlights:
            lines.append(f"- {h}")
        lines.append("")

    # 七/八、机构研报 / 公告 / 新闻（动态章节编号避免跳号）
    sec_num = 7
    cn_nums = {7: "七", 8: "八", 9: "九"}
    if report.broker_reports:
        lines.append(f"## {cn_nums[sec_num]}、近期券商研报与盈利预测")
        sec_num += 1
        lines.append("")
        lines.append("| 日期 | 机构 | 评级 | 预测明年EPS | 预测明年PE | 研报标题 |")
        lines.append("| :--- | :--- | :---: | :---: | :---: | :--- |")
        for br in report.broker_reports[:8]:
            lines.append(
                f"| {br.publish_date} | {br.org_name} | {br.rating or '—'} | "
                f"{_fn(br.predict_eps_next_year)} | {_fn(br.predict_pe_next_year, 'x', 1)} | {br.title} |"
            )
        lines.append("")

    feed = (report.announcements[:5] + report.news[:6])
    if feed:
        lines.append(f"## {cn_nums[sec_num]}、最新公司公告与财经资讯")
        lines.append("")
        for item in feed:
            tag = "🟢" if item.sentiment == "positive" else ("🔴" if item.sentiment == "negative" else "⚪")
            title_md = f"[{item.title}]({item.url})" if item.url else item.title
            lines.append(f"- {tag} `{item.date or '近期'}` [{item.source}] {title_md}")
        lines.append("")

    # 数据源与免责声明
    lines.append("---")
    src_txt = " ｜ ".join(f"{k}: {val}" for k, val in report.sources_used.items())
    lines.append(f"**数据来源**：{src_txt}")
    if report.warnings:
        lines.append(f"**数据说明**：{'；'.join(report.warnings)}")
    lines.append("")
    lines.append(
        "> ⚠️ **免责声明**：本报告由通用量化投研程序基于公开市场数据自动生成，仅供投资研究与学习参考，不构成任何具体证券买卖要约或投资收益承诺。股市有风险，决策请结合自身风险承受能力独立判断。"
    )
    return "\n".join(lines)


def render_comparison_markdown(
    reports: List[ResearchReport],
    fx_to_cny: Optional[dict] = None,
    same_company_label: str = "",
) -> str:
    """生成多股横向对比或同公司多地上市（A+H / 港+美）对比 Markdown 报告。"""
    ranked = sorted(reports, key=lambda r: r.overall_score, reverse=True)
    fx = fx_to_cny or {"CNY": 1.0, "HKD": 0.90, "USD": 7.00}

    title = (
        f"# 📊 {same_company_label} — 跨市场多地上市联合调研报告（{datetime.now().strftime('%Y-%m-%d %H:%M')}）"
        if same_company_label
        else f"# 📊 多股横向调研对比报告（{datetime.now().strftime('%Y-%m-%d %H:%M')}）"
    )
    lines: List[str] = [title, ""]

    # 若为同一公司多地上市，优先输出 A/H 溢价率与跨市场优选结论专章
    if same_company_label and len(reports) >= 2:
        by_mkt = {r.ticker.market: r for r in reports}
        lines.append("## 一、跨市场同股对比与溢价率分析")
        lines.append("")
        lines.append(
            f"> **实时参考汇率**：`1 HKD = {fx.get('HKD', 0.9):.4f} CNY` ｜ `1 USD = {fx.get('USD', 7.0):.4f} CNY`"
        )
        lines.append("")

        if "A" in by_mkt and "HK" in by_mkt:
            ra, rh = by_mkt["A"], by_mkt["HK"]
            hk_cny = rh.quote.price * fx.get("HKD", 0.9)
            ah_prem = (ra.quote.price - hk_cny) / hk_cny * 100.0 if hk_cny > 0 else 0.0
            a_div = ra.valuation.dividend_yield_pct
            h_div = rh.valuation.dividend_yield_pct
            if a_div is None and h_div is not None and ra.quote.price > 0 and hk_cny > 0:
                a_div = round(h_div * (hk_cny / ra.quote.price), 2)
            elif h_div is None and a_div is not None and ra.quote.price > 0 and hk_cny > 0:
                h_div = round(a_div * (ra.quote.price / hk_cny), 2)
            h_div_after_tax = (h_div * 0.80) if h_div is not None else None  # 港股通红利税约 20%

            lines.append("| 对比维度 | A股（{} {}） | 港股（{} {}） | 跨市场差异解读 |".format(
                ra.ticker.symbol, ra.ticker.name, rh.ticker.symbol, rh.ticker.name
            ))
            lines.append("| :--- | :---: | :---: | :--- |")
            lines.append(f"| **最新原币股价** | **{ra.quote.price:.2f} CNY** | **{rh.quote.price:.2f} HKD** | 港股折合人民币约 **{hk_cny:.2f} CNY** |")
            lines.append(f"| **A/H 溢价率** | **{ah_prem:+.1f}%** | 折价基准 | {'A股相对H股显著溢价，H股价格折扣厚实' if ah_prem >= 15 else ('A/H 价差温和' if ah_prem >= 0 else '罕见 A股折价于H股')} |")
            lines.append(f"| **PE-TTM / PB** | {_fn(ra.valuation.pe_ttm, 'x')} / {_fn(ra.valuation.pb, 'x')} | {_fn(rh.valuation.pe_ttm, 'x')} / {_fn(rh.valuation.pb, 'x')} | 同股同权下估值倍数直接对比 |")
            lines.append(f"| **股息率（税前 / 港股通税后估）** | {_fn(a_div, '%')} | {_fn(h_div, '%')}（税后约 {_fn(h_div_after_tax, '%')}） | 港股通分红按 20% 税率估算；A股持股满1年免红利税 |")
            lines.append(f"| **综合评分 / 评级** | **{ra.overall_score:.1f}**（{ra.rating}） | **{rh.overall_score:.1f}**（{rh.rating}） | — |")
            lines.append(f"| **技术趋势 / 风险等级** | {ra.technical.trend_status} / {ra.risk.risk_level} | {rh.technical.trend_status} / {rh.risk.risk_level} | — |")
            lines.append(f"| **理想买入区间 / 止损位** | {ra.action_plan.ideal_buy_zone} / {_fn(ra.action_plan.stop_loss_price)} | {rh.action_plan.ideal_buy_zone} / {_fn(rh.action_plan.stop_loss_price)} | 结合各自市场支撑带分批介入 |")
            lines.append("")

            # A+H 分部股本加权真实总市值（市值2）对账
            a_sh, h_sh = ra.quote.a_shares, rh.quote.h_shares or ra.quote.h_shares
            if a_sh and h_sh and a_sh > 0 and h_sh > 0:
                hk_rate = fx.get("HKD", 0.9)
                weighted_cap = a_sh * ra.quote.price + h_sh * rh.quote.price * hk_rate
                sw_cap = (ra.quote.total_shares or (a_sh + h_sh)) * ra.quote.price
                ttm_np = (sw_cap / ra.valuation.pe_ttm) if (ra.valuation.pe_ttm and ra.valuation.pe_ttm > 0) else ra.quote.net_income
                w_pe = (weighted_cap / ttm_np) if (ttm_np and ttm_np > 0) else None
                lines.append("### 市值口径对账（三个数，回答三个不同的问题）")
                lines.append("")
                lines.append("| 口径 | 算法 | 结果 | 回答什么 |")
                lines.append("| :--- | :--- | :---: | :--- |")
                lines.append(f"| A股软件“总市值” | {(a_sh+h_sh)/1e8:.2f}亿总股本 × {ra.quote.price:.2f}元 | **{sw_cap/1e8:,.0f} 亿 CNY** | ⚠️ 系统性偏高 |")
                lines.append(f"| **A+H 分部加权真实市值（市值2）** | {a_sh/1e8:.2f}亿A × {ra.quote.price:.2f} + {h_sh/1e8:.2f}亿H × {rh.quote.price:.2f} × {hk_rate:.4f} | **{weighted_cap/1e8:,.0f} 亿 CNY（动态PE {_fn(w_pe, 'x', 1)}）** | ✅ 公司整体值多少 |")
                lines.append(f"| A股买入者视角 | 买 A股 ({ra.ticker.symbol}) | **PE {_fn(ra.valuation.pe_ttm, 'x', 1)} / 息 {_fn(a_div, '%')}** | 我买 A股贵不贵 |")
                lines.append(f"| H股买入者视角 | 买 H股 ({rh.ticker.symbol}) | **PE {_fn(rh.valuation.pe_ttm, 'x', 1)} / 税后息 {_fn(h_div_after_tax, '%')}** | 我买港股贵不贵 |")
                lines.append("")

            # 自动生成跨市场优选结论
            pref_notes = []
            if ah_prem >= 20:
                pref_notes.append(f"**价格与估值性价比**：当前 A/H 溢价率高达 **{ah_prem:+.1f}%**，同一家公司港股价格便宜约 **{100 - hk_cny/ra.quote.price*100:.1f}%**。")
                if h_div_after_tax is not None and a_div is not None and h_div_after_tax > a_div:
                    pref_notes.append(f"**红利视角**：即便扣除 20% 港股通红利税，H股税后股息率（约 **{h_div_after_tax:.2f}%**）仍高于 A股（**{a_div:.2f}%**），持有港股通/港股账户时 **H股更具长期配置性价比**。")
            elif ah_prem <= 5:
                pref_notes.append(f"**价格与红利视角**：当前 A/H 溢价仅 **{ah_prem:+.1f}%**，叠加 A股持股满一年免征红利税优势，**A股综合性价比不逊于甚至优于 H股**。")
            else:
                pref_notes.append(f"**价格与账户适配**：当前 A/H 溢价 **{ah_prem:+.1f}%** 处于温和区间，纯 A股账户可直接围绕 A股支撑带配置，具备港股账户者可优先比较税后股息与流动性。")
            lines.append("**跨市场优选建议：**")
            for pn in pref_notes:
                lines.append(f"- {pn}")
            lines.append("")
        else:
            lines.append("> 注：美股 ADR 与港股存在每份 ADR 对应不同股数换算比例，跨市场估值性价比请优先以 **PE-TTM、PB、股息率与综合评分** 对齐比较。")
            lines.append("")

    lines.append(f"本次共调研 **{len(ranked)}** 个上市标的，按五维量化模型与投资大师委员会综合得分排序：")
    lines.append("")
    lines.append("| 排名 | 标的 | 市场 | 最新价 | 综合评分 | 评级 | 基本面 | 估值 | 技术面 | 财务安全 | ROE% | PE-TTM | 股息率 | 估值空间 | 风险等级 | 建议策略 |")
    lines.append("| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |")
    for idx, r in enumerate(ranked, 1):
        lines.append(
            f"| {idx} | **{r.ticker.name}** ({r.ticker.symbol}) | {r.ticker.market} | "
            f"{r.quote.price:.2f} {r.ticker.currency} | **{r.overall_score:.1f}** | **{r.rating}** | "
            f"{r.fundamental.score:.0f} | {r.valuation.score:.0f} | {r.technical.score:.0f} | {r.fundamental.health_score:.0f} | "
            f"{_fn(r.fundamental.roe_pct, '%', 1)} | {_fn(r.valuation.pe_ttm, 'x', 1)} | {_fn(r.valuation.dividend_yield_pct, '%', 2)} | "
            f"{_fn(r.valuation.upside_pct, '%', 1, True)} | {r.risk.risk_level} | {r.action_plan.action_label} |"
        )
    lines.append("")
    lines.append("## 逐标的核查结论")
    lines.append("")
    for idx, r in enumerate(ranked, 1):
        lines.append(f"{idx}. **{r.ticker.name}（{r.ticker.symbol} · {r.ticker.market}股）**：{r.executive_summary}")
    lines.append("")
    lines.append("> ⚠️ 免责声明：以上对比结果基于公开数据与确定性量化模型自动计算，仅供研究参考，不构成投资建议。")
    return "\n".join(lines)
