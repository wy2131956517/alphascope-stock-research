"""高可读性交互式 HTML 投研报告生成器（机构级视觉排版 + 内嵌 Plotly 交互图表）。"""

from __future__ import annotations

import html
import json
from datetime import datetime
from typing import Any, Dict, List, Optional

from ..models import ResearchReport


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""))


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


def _rating_theme(rating: str) -> Dict[str, str]:
    mapping = {
        "强烈推荐": {"bg": "#ecfdf5", "fg": "#047857", "border": "#6ee7b7", "accent": "#059669"},
        "建议买入": {"bg": "#f0fdf4", "fg": "#15803d", "border": "#86efac", "accent": "#16a34a"},
        "逢低关注": {"bg": "#eff6ff", "fg": "#1d4ed8", "border": "#93c5fd", "accent": "#2563eb"},
        "中性观望": {"bg": "#fffbeb", "fg": "#b45309", "border": "#fcd34d", "accent": "#d97706"},
        "谨慎减持": {"bg": "#fff7ed", "fg": "#c2410c", "border": "#fdba74", "accent": "#ea580c"},
        "回避": {"bg": "#fef2f2", "fg": "#b91c1c", "border": "#fca5a5", "accent": "#dc2626"},
    }
    return mapping.get(rating, {"bg": "#f1f5f9", "fg": "#334155", "border": "#cbd5e1", "accent": "#475569"})


def _plotly_tag(source: str = "cdn") -> str:
    if source == "inline":
        try:
            import plotly.offline as pyo
            js = pyo.get_plotlyjs()
            return f"<script>{js}</script>"
        except Exception:
            pass
    return '<script src="https://cdn.plot.ly/plotly-2.35.2.min.js" charset="utf-8"></script>'


BASE_CSS = """
:root {
  --bg: #f4f6fa;
  --card: #ffffff;
  --ink: #0f172a;
  --muted: #64748b;
  --line: #e2e8f0;
  --primary: #1d4ed8;
  --green: #059669;
  --green-bg: #ecfdf5;
  --amber: #d97706;
  --amber-bg: #fffbeb;
  --red: #dc2626;
  --red-bg: #fef2f2;
  --radius: 14px;
  --shadow: 0 2px 12px rgba(15, 23, 42, 0.05);
}
* { box-sizing: border-box; }
body {
  margin: 0;
  background: var(--bg);
  color: var(--ink);
  font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", "Segoe UI", Roboto, sans-serif;
  line-height: 1.6;
  -webkit-font-smoothing: antialiased;
}
.container { max-width: 1240px; margin: 0 auto; padding: 24px 20px 60px; }
.num { font-variant-numeric: tabular-nums; }
.card {
  background: var(--card);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  box-shadow: var(--shadow);
  padding: 20px 22px;
  margin-bottom: 18px;
}
.hero {
  background: linear-gradient(135deg, #0f172a 0%, #1e293b 65%, #1e3a5f 100%);
  color: #f8fafc;
  border: none;
  padding: 26px 28px;
}
.hero-top { display: flex; justify-content: space-between; align-items: center; gap: 20px; flex-wrap: wrap; }
.hero-title { display: flex; align-items: baseline; gap: 12px; flex-wrap: wrap; }
.hero-title h1 { margin: 0; font-size: 28px; font-weight: 700; letter-spacing: -0.02em; }
.badge {
  display: inline-flex; align-items: center; padding: 3px 10px;
  border-radius: 999px; font-size: 12px; font-weight: 600;
}
.badge-dark { background: rgba(255,255,255,0.14); color: #e2e8f0; }
.price-row { display: flex; align-items: baseline; gap: 14px; margin-top: 10px; flex-wrap: wrap; }
.price-main { font-size: 34px; font-weight: 800; letter-spacing: -0.02em; }
.price-chg { font-size: 16px; font-weight: 700; padding: 2px 10px; border-radius: 8px; }
.chg-up { background: rgba(239,68,68,0.2); color: #fca5a5; }
.chg-down { background: rgba(16,185,129,0.2); color: #6ee7b7; }
.hero-meta { color: #94a3b8; font-size: 13px; margin-top: 8px; }
.score-box {
  display: flex; align-items: center; gap: 16px;
  background: rgba(255,255,255,0.08);
  border: 1px solid rgba(255,255,255,0.16);
  border-radius: 14px; padding: 14px 20px;
}
.score-ring {
  width: 74px; height: 74px; border-radius: 50%;
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  font-weight: 800; font-size: 24px; border: 4px solid;
}
.score-ring small { font-size: 11px; font-weight: 500; opacity: 0.8; }
.hero-summary {
  margin-top: 16px; padding-top: 14px;
  border-top: 1px solid rgba(255,255,255,0.14);
  font-size: 14.5px; color: #e2e8f0;
}
.section-title {
  display: flex; align-items: center; justify-content: space-between;
  margin: 0 0 14px 0; font-size: 17px; font-weight: 700; color: var(--ink);
  border-left: 4px solid var(--primary); padding-left: 10px;
}
.section-sub { font-size: 12px; font-weight: 500; color: var(--muted); }
.grid-5 { display: grid; grid-template-columns: repeat(5, 1fr); gap: 12px; }
.grid-3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; }
.grid-2 { display: grid; grid-template-columns: repeat(2, 1fr); gap: 16px; }
@media (max-width: 960px) {
  .grid-5 { grid-template-columns: repeat(2, 1fr); }
  .grid-3 { grid-template-columns: repeat(2, 1fr); }
  .grid-2 { grid-template-columns: 1fr; }
}
@media (max-width: 600px) {
  .grid-5, .grid-3 { grid-template-columns: 1fr; }
}
.kpi-tile {
  background: #f8fafc; border: 1px solid var(--line); border-radius: 12px; padding: 14px 16px;
}
.kpi-label { font-size: 12px; color: var(--muted); font-weight: 600; margin-bottom: 4px; }
.kpi-val { font-size: 19px; font-weight: 800; color: var(--ink); }
.kpi-sub { font-size: 12px; color: var(--muted); margin-top: 3px; }
.chk-card {
  border-radius: 12px; padding: 13px 15px; border: 1px solid var(--line);
  display: flex; flex-direction: column; gap: 4px;
}
.chk-pass { background: var(--green-bg); border-color: #a7f3d0; }
.chk-warn { background: var(--amber-bg); border-color: #fde68a; }
.chk-fail { background: var(--red-bg); border-color: #fecaca; }
.chk-head { display: flex; justify-content: space-between; align-items: center; font-weight: 700; font-size: 14px; }
.chk-val { font-size: 13px; font-weight: 700; }
.chk-desc { font-size: 12.5px; color: #334155; }
.debate-bull { background: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 12px; padding: 16px 18px; }
.debate-bear { background: #fef2f2; border: 1px solid #fecaca; border-radius: 12px; padding: 16px 18px; }
.debate-bull h3 { margin: 0 0 10px; color: #15803d; font-size: 15px; }
.debate-bear h3 { margin: 0 0 10px; color: #b91c1c; font-size: 15px; }
.debate-bull ul, .debate-bear ul { margin: 0; padding-left: 18px; font-size: 13.5px; }
.debate-bull li, .debate-bear li { margin-bottom: 6px; }
.master-card {
  border: 1px solid var(--line); border-radius: 12px; padding: 14px 16px; background: #fafcff;
}
.master-top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }
.master-name { font-weight: 700; font-size: 14.5px; }
.master-style { font-size: 11.5px; color: var(--muted); }
.pill-bull { background: #dcfce7; color: #166534; }
.pill-neu { background: #fef3c7; color: #92400e; }
.pill-bear { background: #fee2e2; color: #991b1b; }
.bar-track { height: 7px; background: #e2e8f0; border-radius: 99px; overflow: hidden; margin: 8px 0; }
.bar-fill { height: 100%; border-radius: 99px; }
.master-summary { font-size: 12.5px; color: #334155; margin: 6px 0; }
.master-reasons { margin: 6px 0 0; padding-left: 16px; font-size: 12px; color: #475569; }
.table-wrap { overflow-x: auto; }
table.data-table { width: 100%; border-collapse: collapse; font-size: 13.5px; }
table.data-table th {
  text-align: left; background: #f8fafc; color: #475569; font-weight: 600;
  padding: 10px 12px; border-bottom: 2px solid var(--line); white-space: nowrap;
}
table.data-table td {
  padding: 9px 12px; border-bottom: 1px solid #f1f5f9; vertical-align: middle;
}
table.data-table tr:hover td { background: #f8fafc; }
.chart-box { width: 100%; min-height: 360px; }
.chart-tall { width: 100%; min-height: 480px; }
.notes-list { margin: 12px 0 0; padding-left: 18px; font-size: 13.5px; color: #334155; }
.notes-list li { margin-bottom: 5px; }
.ai-box {
  background: linear-gradient(135deg, #eef2ff 0%, #f5f3ff 100%);
  border: 1px solid #c7d2fe; border-radius: 12px; padding: 16px 20px; font-size: 14px;
}
.feed-list { list-style: none; padding: 0; margin: 0; }
.feed-list li {
  display: flex; align-items: baseline; gap: 10px; padding: 8px 0;
  border-bottom: 1px dashed #e2e8f0; font-size: 13.5px;
}
.feed-list li:last-child { border-bottom: none; }
.feed-list a { color: #1e40af; text-decoration: none; }
.feed-list a:hover { text-decoration: underline; }
.tag-pos { color: #059669; font-weight: 700; }
.tag-neg { color: #dc2626; font-weight: 700; }
.tag-neu { color: #64748b; }
.footer {
  margin-top: 24px; padding: 16px 20px; background: #f8fafc;
  border: 1px solid var(--line); border-radius: 12px; font-size: 12.5px; color: var(--muted);
}
.quick-card {
  background: linear-gradient(180deg, #ffffff 0%, #f8fbff 100%);
  border-left: 4px solid var(--primary);
}
.quick-card ol { margin: 0; padding-left: 20px; font-size: 14.5px; color: #1e293b; }
.quick-card li { margin: 7px 0; }
.callout-warn {
  margin-top: 12px; background: #fffbeb; border: 1px solid #fde68a;
  border-radius: 10px; padding: 12px 16px; font-size: 13.5px; color: #78350f;
}
.callout-blue {
  margin-top: 12px; background: #eff6ff; border: 1px solid #bfdbfe;
  border-radius: 10px; padding: 12px 16px; font-size: 13.5px; color: #1e3a8a;
}
.callout-green {
  margin-top: 12px; background: #ecfdf5; border: 1px solid #a7f3d0;
  border-radius: 10px; padding: 12px 16px; font-size: 13.5px; color: #065f46;
}
tr.row-critical td { background: #fef2f2 !important; color: #0f172a; font-weight: 700; }
tr.row-critical td:first-child::after {
  content: " ← 临界"; color: #dc2626; font-size: 11.5px; font-weight: 800;
}
.struct-item {
  background: #f8fafc; border: 1px solid var(--line); border-radius: 11px; padding: 14px 16px;
}
.struct-title { font-weight: 700; font-size: 14px; color: var(--ink); margin-bottom: 5px; }
.struct-desc { font-size: 13px; color: #475569; margin: 0; }
.inv-box { background: #fef2f2; border: 1px solid #fecaca; border-radius: 12px; padding: 16px 18px; }
.trk-box { background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 12px; padding: 16px 18px; }
.inv-box h3 { margin: 0 0 10px; font-size: 14.5px; color: #b91c1c; }
.trk-box h3 { margin: 0 0 10px; font-size: 14.5px; color: #1d4ed8; }
.inv-box ul, .trk-box ul { margin: 0; padding-left: 18px; font-size: 13.5px; color: #334155; }
.inv-box li, .trk-box li { margin-bottom: 6px; }
@media print {
  body { background: #fff; }
  .card { box-shadow: none; break-inside: avoid; }
}
"""


def render_html_report(report: ResearchReport, plotly_source: str = "cdn") -> str:
    """渲染单股深度交互式 HTML 投研报告。"""
    tk = report.ticker
    q = report.quote
    f = report.fundamental
    v = report.valuation
    t = report.technical
    r = report.risk
    p = report.action_plan
    s = report.sentiment_flow
    theme = _rating_theme(report.rating)

    # A/HK 红涨绿跌，US 绿涨红跌
    is_up = (q.change_pct or 0) >= 0
    if tk.market == "US":
        chg_cls = "chg-down" if is_up else "chg-up"  # green for up in US
    else:
        chg_cls = "chg-up" if is_up else "chg-down"

    # 交易纪律检查清单 HTML
    chk_cards = []
    for item in report.checklist:
        cls = f"chk-{item.status}"
        chk_cards.append(
            f"""<div class="chk-card {cls}">
              <div class="chk-head"><span>{_esc(item.name)}</span><span>{_esc(item.symbol)}</span></div>
              <div class="chk-val num">{_esc(item.value)}</div>
              <div class="chk-desc">{_esc(item.detail)}</div>
            </div>"""
        )

    # 投资大师委员会卡片 HTML
    master_cards = []
    for m in report.masters:
        pill_cls = "pill-bull" if m.signal == "看多" else ("pill-bear" if m.signal == "看空" else "pill-neu")
        bar_col = "#059669" if m.score >= 64 else ("#dc2626" if m.score <= 42 else "#d97706")
        reasons_li = "".join(f"<li>{_esc(x)}</li>" for x in m.reasons)
        master_cards.append(
            f"""<div class="master-card">
              <div class="master-top">
                <div>
                  <div class="master-name">{_esc(m.master_name)}</div>
                  <div class="master-style">{_esc(m.style_tag)}</div>
                </div>
                <span class="badge {pill_cls}">{_esc(m.signal)} · {m.score:.0f}分</span>
              </div>
              <div class="bar-track"><div class="bar-fill" style="width:{min(100,max(5,m.score)):.0f}%;background:{bar_col};"></div></div>
              <div class="master-summary">{_esc(m.summary)}</div>
              <ul class="master-reasons">{reasons_li}</ul>
            </div>"""
        )

    # 财报表行 HTML
    fin_rows = []
    for fp in report.financial_periods[:6]:
        fin_rows.append(
            f"""<tr>
              <td><strong>{_esc(fp.period)}</strong></td>
              <td class="num">{_esc(_fcap(fp.revenue))}</td>
              <td class="num">{_esc(_fn(fp.revenue_yoy_pct, '%', 1, True))}</td>
              <td class="num">{_esc(_fcap(fp.net_profit))}</td>
              <td class="num">{_esc(_fn(fp.net_profit_yoy_pct, '%', 1, True))}</td>
              <td class="num">{_esc(_fn(fp.roe_pct, '%', 1))}</td>
              <td class="num">{_esc(_fn(fp.gross_margin_pct, '%', 1))}</td>
              <td class="num">{_esc(_fn(fp.net_margin_pct, '%', 1))}</td>
              <td class="num">{_esc(_fn(fp.debt_to_asset_pct, '%', 1))}</td>
            </tr>"""
        )

    # 估值模型行 HTML
    val_model_rows = []
    for m_name, m_val in v.models_used.items():
        gap_str = f"{(m_val - v.current_price)/v.current_price*100:+.1f}%" if (m_val and v.current_price > 0) else "—"
        val_model_rows.append(
            f"<tr><td><strong>{_esc(m_name)}</strong></td><td class='num'>{_esc(_fn(m_val, ' ' + tk.currency))}</td><td class='num'>{_esc(gap_str)}</td></tr>"
        )

    # 券商研报行 HTML
    broker_section = ""
    if report.broker_reports:
        b_rows = "".join(
            f"""<tr>
              <td class="num">{_esc(br.publish_date)}</td>
              <td><strong>{_esc(br.org_name)}</strong></td>
              <td><span class="badge pill-bull">{_esc(br.rating or '覆盖')}</span></td>
              <td class="num">{_esc(_fn(br.predict_eps_next_year))}</td>
              <td class="num">{_esc(_fn(br.predict_pe_next_year, 'x', 1))}</td>
              <td>{_esc(br.title)}</td>
            </tr>"""
            for br in report.broker_reports[:8]
        )
        broker_section = f"""
        <div class="card">
          <h2 class="section-title">近期券商研报与一致盈利预测 <span class="section-sub">近 180 天机构覆盖</span></h2>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>日期</th><th>券商机构</th><th>评级</th><th>明年预测EPS</th><th>明年预测PE</th><th>研报标题</th></tr></thead>
              <tbody>{b_rows}</tbody>
            </table>
          </div>
        </div>"""

    # 公告与新闻 Feed HTML
    feed_items = report.announcements[:5] + report.news[:7]
    feed_html = ""
    if feed_items:
        li_list = []
        for it in feed_items:
            t_cls = "tag-pos" if it.sentiment == "positive" else ("tag-neg" if it.sentiment == "negative" else "tag-neu")
            t_lbl = "利好" if it.sentiment == "positive" else ("风险" if it.sentiment == "negative" else "中性")
            title_el = f'<a href="{_esc(it.url)}" target="_blank" rel="noopener">{_esc(it.title)}</a>' if it.url else _esc(it.title)
            li_list.append(
                f'<li><span class="{t_cls}">[{t_lbl}]</span><span class="num" style="color:#64748b;min-width:86px;">{_esc(it.date or "近期")}</span>'
                f'<span style="color:#475569;font-size:12px;">[{_esc(it.source)}]</span><span>{title_el}</span></li>'
            )
        feed_html = f"""
        <div class="card">
          <h2 class="section-title">最新公司公告与市场资讯 <span class="section-sub">舆情自动极性标注</span></h2>
          <ul class="feed-list">{''.join(li_list)}</ul>
        </div>"""

    # AI 点评区（仅在配置并启用 --ai 时渲染）
    ai_block = ""
    if report.ai_commentary:
        ai_block = f"""
        <div class="card">
          <h2 class="section-title">AI 投委会深度研判 <span class="section-sub">基于上方量化事实数据合成</span></h2>
          <div class="ai-box">{_esc(report.ai_commentary).replace(chr(10), '<br>')}</div>
        </div>"""

    # 速读三句话卡片
    quick_block = ""
    if report.quick_takeaways:
        q_lis = "".join(f"<li>{_esc(item)}</li>" for item in report.quick_takeaways)
        quick_block = f"""
        <div class="card quick-card">
          <h2 class="section-title">速读 · 三句话核心结论 <span class="section-sub">10 秒把握核心逻辑与临界前提</span></h2>
          <ol>{q_lis}</ol>
        </div>"""

    # 情景敏感性测算卡片（含再跌 20% 临界点标红）
    stress_block = ""
    if report.stress_scenarios:
        dd = report.deep_dive_notes or {}
        st_title = dd.get("stress_title") or "盈利情景敏感性测算（含“再跌 20% 临界点”）"
        driver_col = dd.get("stress_driver_col") or "情景假设"
        st_rows = []
        for row in report.stress_scenarios:
            cls = ' class="row-critical"' if row.get("is_critical") else ""
            st_rows.append(
                f"""<tr{cls}>
                  <td>{_esc(row.get('scenario'))}</td>
                  <td class="num">{_esc(row.get('profit'))}</td>
                  <td class="num">{_esc(row.get('dividend'))}</td>
                  <td class="num">{_esc(row.get('pe_now'))}</td>
                  <td class="num">{_esc(row.get('yield_now'))}</td>
                  <td class="num">{_esc(row.get('pe_drop20'))}</td>
                </tr>"""
            )
        st_note_html = f'<div class="callout-warn">{_esc(report.stress_note)}</div>' if report.stress_note else ""
        stress_block = f"""
        <div class="card">
          <h2 class="section-title">{_esc(st_title)} <span class="section-sub">区分「真便宜」与「盈利下修陷阱」</span></h2>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>{_esc(driver_col)}</th><th>预期净利润</th><th>估算分红</th><th>现价 PE</th><th>现价股息率</th><th>股价再跌 20% 后 PE</th></tr></thead>
              <tbody>{''.join(st_rows)}</tbody>
            </table>
          </div>
          {st_note_html}
        </div>"""

    # 买方专题深度复核（核心纠偏 + 结构性变量 + 双条件纪律）
    deep_block = ""
    dd = report.deep_dive_notes or {}
    if dd.get("core_reconciliations") or dd.get("structural_variables"):
        rec_html = ""
        if dd.get("core_reconciliations"):
            rec_cards = "".join(
                f"""<div class="struct-item">
                  <div class="struct-title">{_esc(it.get('label'))} <span class="badge pill-neu" style="margin-left:6px;">{_esc(it.get('status'))}</span></div>
                  <p class="struct-desc">{_esc(it.get('detail'))}</p>
                </div>"""
                for it in dd["core_reconciliations"]
            )
            rec_html = f'<div class="grid-3" style="margin-bottom:14px;">{rec_cards}</div>'

        sv_html = ""
        if dd.get("structural_variables"):
            sv_cards = "".join(
                f"""<div class="struct-item">
                  <div class="struct-title">{_esc(it.get('title'))}</div>
                  <p class="struct-desc">{_esc(it.get('detail'))}</p>
                </div>"""
                for it in dd["structural_variables"]
            )
            sv_html = f'<div class="grid-2">{sv_cards}</div>'

        dual_html = (
            f'<div class="callout-blue"><strong>双条件建仓纪律升级：</strong>{_esc(dd["dual_discipline"])}</div>'
            if dd.get("dual_discipline")
            else ""
        )
        deep_block = f"""
        <div class="card">
          <h2 class="section-title">{_esc(dd.get('title') or '买方深度逻辑复核与结构性变量')} <span class="section-sub">事实口径校准 · 商业本质拆解</span></h2>
          {rec_html}
          {sv_html}
          {dual_html}
        </div>"""

    # 结论失效条件（证伪红线）+ 高频跟踪清单
    inv_trk_block = ""
    if report.invalidation_conditions or report.tracking_checklist:
        inv_li = "".join(f"<li>{_esc(x)}</li>" for x in report.invalidation_conditions)
        trk_li = "".join(f"<li>{_esc(x)}</li>" for x in report.tracking_checklist)
        inv_trk_block = f"""
        <div class="card">
          <h2 class="section-title">风控证伪红线与后续跟踪清单 <span class="section-sub">触发红线应重估而非盲目加仓</span></h2>
          <div class="grid-2">
            <div class="inv-box">
              <h3>🚨 结论失效条件（触发任一即重估）</h3>
              <ul>{inv_li}</ul>
            </div>
            <div class="trk-box">
              <h3>🔭 高频跟踪清单（持续验证逻辑）</h3>
              <ul>{trk_li}</ul>
            </div>
          </div>
        </div>"""

    # 历史估值分位图容器（有 Baostock 历史序列时渲染）
    has_val_hist = bool(report.valuation_history and report.valuation_history.dates)
    val_hist_card = ""
    if has_val_hist:
        vh = report.valuation_history
        val_hist_card = f"""
        <div class="card">
          <h2 class="section-title">近 {vh.years} 年历史 PE-TTM / PB 估值分位走势
            <span class="section-sub">PE分位 {_fn(vh.pe_percentile, '%', 1)} ｜ 中位数 {_fn(vh.pe_median, 'x')} ｜ PB分位 {_fn(vh.pb_percentile, '%', 1)}</span>
          </h2>
          <div id="chart-val-hist" class="chart-box"></div>
        </div>"""

    # 图表数据打包给前端 Plotly JS
    fin_chron = list(reversed(report.financial_periods[:6]))
    chart_payload = {
        "currency": tk.currency,
        "price": q.price,
        "stop_loss": p.stop_loss_price,
        "target_cons": p.target_price_conservative,
        "kline": t.chart_series,
        "pillars": {"labels": list(report.pillar_scores.keys()), "values": list(report.pillar_scores.values())},
        "masters": {
            "names": [m.master_name for m in report.masters],
            "scores": [m.score for m in report.masters],
            "signals": [m.signal for m in report.masters],
        },
        "valuation": {
            "current": v.current_price,
            "fair_low": v.fair_value_low,
            "fair_mid": v.fair_value_mid,
            "fair_high": v.fair_value_high,
            "models": {k: val for k, val in v.models_used.items() if val is not None},
        },
        "financials": {
            "periods": [fp.period for fp in fin_chron],
            "revenue_yi": [round(fp.revenue / 1e8, 2) if fp.revenue is not None else None for fp in fin_chron],
            "profit_yi": [round(fp.net_profit / 1e8, 2) if fp.net_profit is not None else None for fp in fin_chron],
            "roe": [round(fp.roe_pct, 2) if fp.roe_pct is not None else None for fp in fin_chron],
            "gross_margin": [round(fp.gross_margin_pct, 2) if fp.gross_margin_pct is not None else None for fp in fin_chron],
            "net_margin": [round(fp.net_margin_pct, 2) if fp.net_margin_pct is not None else None for fp in fin_chron],
        },
        "val_history": {
            "dates": report.valuation_history.dates,
            "pe": report.valuation_history.pe_series,
            "pe_median": report.valuation_history.pe_median,
            "pb": report.valuation_history.pb_series,
        }
        if has_val_hist and report.valuation_history
        else None,
        "chip": t.chip_profile or None,
        "equity_curve": r.equity_curve or None,
        "benchmark_name": r.benchmark_name or "市场基准",
        "monthly_returns": r.monthly_returns or [],
        "stock_name": tk.name,
    }

    # 形态识别 & 神奇九转 & 斐波那契卡片 HTML
    pat_items = []
    for pt in (t.patterns_detected or []):
        p_cls = "pill-bull" if pt.get("signal") == "偏多" else ("pill-bear" if pt.get("signal") == "偏空" else "pill-neu")
        pat_items.append(
            f"""<li style="margin-bottom:8px;"><span class="badge {p_cls}" style="margin-right:6px;">{_esc(pt.get('signal'))}</span><strong>{_esc(pt.get('name'))}</strong>：{_esc(pt.get('detail'))}</li>"""
        )
    fib = t.fibonacci_levels or {}
    fib_txt = (
        f"120日高 {fib['high_120']} / 低 {fib['low_120']} ｜ 38.2%={fib['fib_382']} ｜ 50%={fib['fib_500']} ｜ 61.8%={fib['fib_618']}"
        if fib
        else "—"
    )
    cp = t.chip_profile or {}
    chip_sub = (
        f"获利盘 {cp['winner_ratio_pct']}% ｜ 平均成本 {cp['avg_cost']} ｜ 筹码峰(POC) {cp['poc_price']} ｜ 90%集中度 {cp['concentration_90_pct']}%"
        if cp
        else "暂无筹码分布数据"
    )
    td_label = (t.td_sequential or {}).get("label", "—")

    # 数据自检徽章 (Dexter 范式)
    audit = report.data_audit or {}
    audit_badge = (
        f'<span class="badge badge-dark">✓ 数据自检 {audit.get("passed", 0)}/{audit.get("total", 0)} ({audit.get("completeness_pct", 0)}%)</span>'
        if audit
        else ""
    )
    audit_summary = (
        " ｜ ".join(f"{'✓' if c['status']=='pass' else '⚠'} {c['item']}({c['detail']})" for c in (audit.get("checks") or []))
        if audit
        else ""
    )

    bull_li = "".join(f"<li>{_esc(x)}</li>" for x in report.bull_case)
    bear_li = "".join(f"<li>{_esc(x)}</li>" for x in report.bear_case)
    notes_li = "".join(f"<li>{_esc(x)}</li>" for x in p.execution_notes)
    f_details_li = "".join(f"<li>{_esc(x)}</li>" for x in f.piotroski_details)
    src_str = " ｜ ".join(f"{k}: {val}" for k, val in report.sources_used.items())
    warn_html = f"<br><strong>数据提示：</strong>{_esc('；'.join(report.warnings))}" if report.warnings else ""

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{_esc(tk.name)} ({_esc(tk.symbol)}) 深度投研报告 · AlphaScope</title>
{_plotly_tag(plotly_source)}
<style>{BASE_CSS}</style>
</head>
<body>
<div class="container">

  <!-- 1. Hero 核心决策区 -->
  <div class="card hero">
    <div class="hero-top">
      <div>
        <div class="hero-title">
          <h1>{_esc(tk.name)}</h1>
          <span class="badge badge-dark num">{_esc(tk.symbol)} · {_esc(tk.market)}股</span>
          <span class="badge badge-dark">{_esc(tk.industry or q.industry or '综合行业')}</span>
          <span class="badge badge-dark">风险等级：{_esc(r.risk_level)}</span>
          {audit_badge}
        </div>
        <div class="price-row">
          <span class="price-main num">{q.price:.2f} <small style="font-size:16px;font-weight:500;">{_esc(tk.currency)}</small></span>
          <span class="price-chg num {chg_cls}">{_fn(q.change_pct, '%', 2, True)} ({_fn(q.change, '', 2, True)})</span>
          <span style="color:#cbd5e1;font-size:14px;" class="num">总市值：{_esc(_fcap(q.market_cap, tk.currency))}</span>
          <span style="color:#cbd5e1;font-size:14px;" class="num">PE-TTM：{_esc(_fn(v.pe_ttm, 'x'))} ｜ PB：{_esc(_fn(v.pb, 'x'))}</span>
        </div>
        <div class="hero-meta">报告生成：{_esc(report.generated_at)} ｜ 方法论融合：FinRobot + ai-hedge-fund + TradingAgents + daily_stock_analysis + go-stock + QuantStats + FinanceToolkit + Dexter</div>
      </div>

      <div class="score-box">
        <div class="score-ring num" style="border-color:{theme['accent']};color:#fff;">
          {report.overall_score:.0f}
          <small>/100</small>
        </div>
        <div>
          <div style="font-size:12px;color:#94a3b8;">综合投资评级</div>
          <div style="font-size:22px;font-weight:800;color:{theme['border']};">{_esc(report.rating)}</div>
          <div style="font-size:13px;color:#e2e8f0;">{_esc(p.action_label)}</div>
        </div>
      </div>
    </div>
    <div class="hero-summary">{_esc(report.executive_summary)}</div>
  </div>

  <!-- 1.5 速读三句话 -->
  {quick_block}

  <!-- 2. 可执行操作计划条 -->
  <div class="card">
    <h2 class="section-title">可执行投资操作计划 <span class="section-sub">适配周期：{_esc(p.horizon)}</span></h2>
    <div class="grid-5">
      <div class="kpi-tile" style="background:{theme['bg']};border-color:{theme['border']};">
        <div class="kpi-label">核心策略</div>
        <div class="kpi-val" style="color:{theme['fg']};">{_esc(p.action_label)}</div>
        <div class="kpi-sub">评级：{_esc(report.rating)}</div>
      </div>
      <div class="kpi-tile">
        <div class="kpi-label">理想买入区间</div>
        <div class="kpi-val num" style="color:var(--green);">{_esc(p.ideal_buy_zone)}</div>
        <div class="kpi-sub">严守不追高、分批低吸纪律</div>
      </div>
      <div class="kpi-tile">
        <div class="kpi-label">风控止损价</div>
        <div class="kpi-val num" style="color:var(--red);">{_esc(_fn(p.stop_loss_price, ' ' + tk.currency))}</div>
        <div class="kpi-sub num">距现价 {_esc(_fn(r.stop_loss_pct, '%', 1, True))} (ATR动态风控)</div>
      </div>
      <div class="kpi-tile">
        <div class="kpi-label">目标价（保守 / 乐观）</div>
        <div class="kpi-val num">{_esc(_fn(p.target_price_conservative))} / {_esc(_fn(p.target_price_optimistic))}</div>
        <div class="kpi-sub num">综合估值空间：{_esc(_fn(v.upside_pct, '%', 1, True))}</div>
      </div>
      <div class="kpi-tile">
        <div class="kpi-label">建议仓位 / 盈亏比</div>
        <div class="kpi-val num">{_esc(p.suggested_position_pct)}</div>
        <div class="kpi-sub num">潜在盈亏比：{_esc(_fn(p.risk_reward_ratio, ' : 1'))}</div>
      </div>
    </div>
    <ul class="notes-list">{notes_li}</ul>
  </div>

  {ai_block}

  <!-- 3. 交易纪律红绿灯检查清单 -->
  <div class="card">
    <h2 class="section-title">交易纪律检查清单 <span class="section-sub">借鉴 daily_stock_analysis 决策仪表盘</span></h2>
    <div class="grid-3">{''.join(chk_cards)}</div>
  </div>

  <!-- 4. 多空对抗辩论 -->
  <div class="card">
    <h2 class="section-title">多空对抗辩论（Bull vs. Bear） <span class="section-sub">借鉴 TradingAgents 投研辩论机制</span></h2>
    <div class="grid-2">
      <div class="debate-bull">
        <h3>🟢 看多核心论据（Bull Case）</h3>
        <ul>{bull_li}</ul>
      </div>
      <div class="debate-bear">
        <h3>🔴 看空风险与证伪点（Bear Case）</h3>
        <ul>{bear_li}</ul>
      </div>
    </div>
  </div>

  <!-- 4.5 情景敏感性测算 + 买方深度复核 + 证伪与跟踪 -->
  {stress_block}
  {deep_block}
  {inv_trk_block}

  <!-- 5. 雷达图 + 投资大师委员会 -->
  <div class="grid-2">
    <div class="card">
      <h2 class="section-title">五维量化能力雷达图 <span class="section-sub">综合得分 {report.overall_score:.1f}</span></h2>
      <div id="chart-radar" class="chart-box"></div>
    </div>
    <div class="card">
      <h2 class="section-title">投资大师委员会投票得分 <span class="section-sub">借鉴 ai-hedge-fund 多流派视角</span></h2>
      <div id="chart-masters" class="chart-box"></div>
    </div>
  </div>

  <div class="card">
    <h2 class="section-title">五大投资大师逐一评审细节</h2>
    <div class="grid-3">{''.join(master_cards)}</div>
  </div>

  <!-- 6. 交互式 K 线技术走势图 -->
  <div class="card">
    <h2 class="section-title">量价 K 线、均线系统、布林带与 MACD 趋势图
      <span class="section-sub">趋势：{_esc(t.trend_status)} ｜ BIAS20：{_esc(_fn(t.bias20_pct, '%', 1, True))} ｜ RSI(14)：{_esc(_fn(t.rsi14, '', 1))}</span>
    </h2>
    <div id="chart-kline" class="chart-tall"></div>
  </div>

  <!-- 6.5 筹码分布 CYQ + 形态识别/神奇九转/斐波那契 (借鉴 go-stock / InStock / tk-trade) -->
  <div class="grid-2">
    <div class="card">
      <h2 class="section-title">筹码/成交量分布（CYQ Volume Profile）
        <span class="section-sub">{_esc(chip_sub)}</span>
      </h2>
      <div id="chart-chip" class="chart-box"></div>
    </div>
    <div class="card">
      <h2 class="section-title">形态识别、神奇九转与斐波那契关键位
        <span class="section-sub">借鉴 go-stock / InStock / tk-trade</span>
      </h2>
      <div style="margin-bottom:10px;padding:10px 14px;background:#f8fafc;border:1px solid var(--line);border-radius:10px;font-size:13.5px;">
        <strong>神奇九转 (TD Sequential)：</strong>{_esc(td_label)}<br>
        <strong>120日斐波那契回撤：</strong><span class="num">{_esc(fib_txt)}</span>
      </div>
      <ul style="list-style:none;padding:0;margin:0;font-size:13.5px;">{''.join(pat_items)}</ul>
    </div>
  </div>

  <!-- 6.8 QuantStats 机构级业绩风险体检：基准对比净值 + 月度收益热力图 -->
  <div class="grid-2">
    <div class="card">
      <h2 class="section-title">近 1 年累计净值对比（个股 vs {_esc(r.benchmark_name or '大盘基准')}）
        <span class="section-sub">超额Alpha：{_esc(_fn(r.alpha_1y_pct, '%', 1, True))} ｜ 相关系数：{_esc(_fn(r.correlation_1y))}</span>
      </h2>
      <div id="chart-equity" class="chart-box"></div>
    </div>
    <div class="card">
      <h2 class="section-title">月度收益率热力图（QuantStats 范式）
        <span class="section-sub">Sortino：{_esc(_fn(r.sortino_ratio_1y))} ｜ Calmar：{_esc(_fn(r.calmar_ratio_1y))} ｜ 日胜率：{_esc(_fn(r.win_rate_daily_pct, '%', 1))}</span>
      </h2>
      <div id="chart-monthly" class="chart-box"></div>
    </div>
  </div>

  <!-- 7. 估值足球场 + 估值明细 -->
  <div class="grid-2">
    <div class="card">
      <h2 class="section-title">多模型估值足球场对比 <span class="section-sub">估值结论：{_esc(v.status)}</span></h2>
      <div id="chart-valuation" class="chart-box"></div>
    </div>
    <div class="card">
      <h2 class="section-title">核心估值模型与乘数明细</h2>
      <div class="table-wrap">
        <table class="data-table">
          <thead><tr><th>估值模型 / 指标</th><th>测算结果</th><th>较现价对比</th></tr></thead>
          <tbody>
            {''.join(val_model_rows)}
            <tr><td>PE-TTM / 远期PE</td><td class="num">{_esc(_fn(v.pe_ttm, 'x'))} / {_esc(_fn(v.forward_pe, 'x'))}</td><td class="num">历史分位 {_esc(_fn(v.pe_percentile, '%', 1))}</td></tr>
            <tr><td>PB / PS / PEG</td><td class="num">{_esc(_fn(v.pb, 'x'))} / {_esc(_fn(v.ps_ttm, 'x'))} / {_esc(_fn(v.peg))}</td><td class="num">股息率 {_esc(_fn(v.dividend_yield_pct, '%'))}</td></tr>
            <tr><td>综合合理估值区间</td><td class="num"><strong>{_esc(_fn(v.fair_value_low))} ~ {_esc(_fn(v.fair_value_high))} {_esc(tk.currency)}</strong></td><td class="num">中枢 {_esc(_fn(v.fair_value_mid))} ({_esc(_fn(v.upside_pct, '%', 1, True))})</td></tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>

  {val_hist_card}

  <!-- 8. 基本面多期财务走势 + Piotroski 财务审计 -->
  <div class="card">
    <h2 class="section-title">多期财务业绩趋势与盈利能力 <span class="section-sub">质量等级：{_esc(f.quality_grade)} ｜ Piotroski F-Score：{f.piotroski_f_score}/{f.piotroski_max_available}</span></h2>
    <div id="chart-financials" class="chart-box"></div>
    <div class="table-wrap" style="margin-top:14px;">
      <table class="data-table">
        <thead><tr><th>报告期</th><th>营业收入</th><th>营收同比</th><th>归母净利润</th><th>净利同比</th><th>ROE</th><th>毛利率</th><th>净利率</th><th>资产负债率</th></tr></thead>
        <tbody>{''.join(fin_rows) or '<tr><td colspan="9" style="text-align:center;color:#94a3b8;">暂无多期财报序列</td></tr>'}</tbody>
      </table>
    </div>
  </div>

  <div class="grid-2">
    <div class="card">
      <h2 class="section-title">Piotroski 财务排雷逐项核查 <span class="section-sub">达标 {f.piotroski_f_score} / {f.piotroski_max_available}</span></h2>
      <ul class="notes-list" style="margin-top:0;">{f_details_li or '<li>暂无足够连续财报对比项</li>'}</ul>
    </div>
    <div class="card">
      <h2 class="section-title">风险量化画像、信用排雷与支撑阻力位</h2>
      <div class="table-wrap">
        <table class="data-table">
          <tbody>
            <tr><td><strong>Altman Z''-Score 信用区</strong></td><td class="num">{_esc(_fn(f.altman_z_score))}（{_esc(f.altman_zone or '—')}）</td><td><strong>应计盈余质量 (TATA)</strong></td><td class="num">{_esc(_fn(f.accrual_ratio_pct, '%', 2, True))}（{_esc(f.accrual_status or '—')}）</td></tr>
            <tr><td><strong>近1年年化波动率</strong></td><td class="num">{_esc(_fn(r.annual_volatility_pct, '%', 1))}</td><td><strong>近1年最大回撤</strong></td><td class="num">{_esc(_fn(r.max_drawdown_1y_pct, '%', 1))}</td></tr>
            <tr><td><strong>夏普 / 索提诺 / 卡玛</strong></td><td class="num">{_esc(_fn(r.sharpe_ratio_1y))} / {_esc(_fn(r.sortino_ratio_1y))} / {_esc(_fn(r.calmar_ratio_1y))}</td><td><strong>日度 VaR(95%) / Beta</strong></td><td class="num">{_esc(_fn(r.var_95_daily_pct, '%'))} / {_esc(_fn(r.beta))}</td></tr>
            <tr><td><strong>1年收益 vs {_esc(r.benchmark_name or '基准')}</strong></td><td class="num">{_esc(_fn(r.stock_return_1y_pct, '%', 1, True))} vs {_esc(_fn(r.benchmark_return_1y_pct, '%', 1, True))}</td><td><strong>1年超额 Alpha / 日胜率</strong></td><td class="num">{_esc(_fn(r.alpha_1y_pct, '%', 1, True))} / {_esc(_fn(r.win_rate_daily_pct, '%', 1))}</td></tr>
            <tr><td><strong>关键支撑位</strong></td><td class="num">{_esc(', '.join(f'{x:.2f}' for x in t.support_levels) or '—')}</td><td><strong>关键阻力位</strong></td><td class="num">{_esc(', '.join(f'{x:.2f}' for x in t.resistance_levels) or '—')}</td></tr>
            <tr><td><strong>净现比 / FCF Yield</strong></td><td class="num">{_esc(_fn(f.ocf_to_net_profit, 'x'))} / {_esc(_fn(f.fcf_yield_pct, '%'))}</td><td><strong>5日/20日主力资金</strong></td><td class="num">{_esc(_fcap(s.main_flow_5d))} / {_esc(_fcap(s.main_flow_20d))}</td></tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>

  {broker_section}
  {feed_html}

  <div class="footer">
    <strong>数据来源：</strong>{_esc(src_str)}{warn_html}<br>
    <strong>数据自检审计（Dexter 范式）：</strong>{_esc(audit_summary or '已完成基础校验')}<br>
    <strong>免责声明：</strong>本报告由 AlphaScope 通用股票调研系统基于公开市场数据与开源量化分析框架自动生成，仅供研究与学习参考，不构成任何证券买卖建议或收益保证。市场有风险，投资需谨慎。
  </div>
</div>

<script>
const D = {json.dumps(chart_payload, ensure_ascii=False)};
const cfg = {{responsive: true, displaylogo: false, modeBarButtonsToRemove: ['lasso2d', 'select2d']}};

// 1. 五维能力雷达图
Plotly.newPlot('chart-radar', [{{
  type: 'scatterpolar',
  r: [...D.pillars.values, D.pillars.values[0]],
  theta: [...D.pillars.labels, D.pillars.labels[0]],
  fill: 'toself',
  fillcolor: 'rgba(29, 78, 216, 0.16)',
  line: {{color: '#1d4ed8', width: 2.5}},
  marker: {{size: 6, color: '#1d4ed8'}},
  name: '量化得分'
}}], {{
  polar: {{radialaxis: {{visible: true, range: [0, 100], tickfont: {{size: 11}}}}}},
  margin: {{t: 30, b: 30, l: 55, r: 55}},
  showlegend: false,
  paper_bgcolor: 'transparent',
  font: {{family: 'PingFang SC, Microsoft YaHei, sans-serif'}}
}}, cfg);

// 2. 投资大师委员会评分条形图
const mColors = D.masters.scores.map(s => s >= 64 ? '#059669' : (s <= 42 ? '#dc2626' : '#d97706'));
Plotly.newPlot('chart-masters', [{{
  type: 'bar',
  orientation: 'h',
  y: [...D.masters.names].reverse(),
  x: [...D.masters.scores].reverse(),
  text: [...D.masters.scores].reverse().map((s, i) => `${{s.toFixed(1)}} (${{[...D.masters.signals].reverse()[i]}})`),
  textposition: 'outside',
  marker: {{color: [...mColors].reverse(), borderRadius: 6}}
}}], {{
  xaxis: {{range: [0, 112], title: '评分 (0-100)'}},
  margin: {{t: 20, b: 42, l: 115, r: 30}},
  paper_bgcolor: 'transparent',
  plot_bgcolor: 'transparent',
  font: {{family: 'PingFang SC, Microsoft YaHei, sans-serif'}}
}}, cfg);

// 3. 交互式 K 线 + 均线 + 布林带 + 成交量 + MACD
if (D.kline && D.kline.dates && D.kline.dates.length > 0) {{
  const k = D.kline;
  const traces = [
    {{
      type: 'candlestick', x: k.dates, open: k.open, high: k.high, low: k.low, close: k.close,
      name: '日K线', increasing: {{line: {{color: '#ef4444'}}}}, decreasing: {{line: {{color: '#10b981'}}}},
      xaxis: 'x', yaxis: 'y'
    }},
    {{type: 'scatter', mode: 'lines', x: k.dates, y: k.ma5, name: 'MA5', line: {{width: 1.2, color: '#f59e0b'}}, xaxis: 'x', yaxis: 'y'}},
    {{type: 'scatter', mode: 'lines', x: k.dates, y: k.ma20, name: 'MA20', line: {{width: 1.6, color: '#2563eb'}}, xaxis: 'x', yaxis: 'y'}},
    {{type: 'scatter', mode: 'lines', x: k.dates, y: k.ma60, name: 'MA60', line: {{width: 1.6, color: '#7c3aed'}}, xaxis: 'x', yaxis: 'y'}},
    {{type: 'scatter', mode: 'lines', x: k.dates, y: k.boll_upper, name: 'BOLL上轨', line: {{width: 1, dash: 'dot', color: '#94a3b8'}}, xaxis: 'x', yaxis: 'y'}},
    {{type: 'scatter', mode: 'lines', x: k.dates, y: k.boll_lower, name: 'BOLL下轨', line: {{width: 1, dash: 'dot', color: '#94a3b8'}}, xaxis: 'x', yaxis: 'y'}},
    {{
      type: 'bar', x: k.dates, y: k.volume, name: '成交量',
      marker: {{color: k.close.map((c, i) => c >= k.open[i] ? 'rgba(239,68,68,0.45)' : 'rgba(16,185,129,0.45)')}},
      xaxis: 'x', yaxis: 'y2', showlegend: false
    }},
    {{
      type: 'bar', x: k.dates, y: k.macd_hist, name: 'MACD柱',
      marker: {{color: k.macd_hist.map(v => (v || 0) >= 0 ? 'rgba(239,68,68,0.65)' : 'rgba(16,185,129,0.65)')}},
      xaxis: 'x', yaxis: 'y3', showlegend: false
    }},
    {{type: 'scatter', mode: 'lines', x: k.dates, y: k.macd_dif, name: 'DIF', line: {{width: 1.2, color: '#2563eb'}}, xaxis: 'x', yaxis: 'y3', showlegend: false}},
    {{type: 'scatter', mode: 'lines', x: k.dates, y: k.macd_dea, name: 'DEA', line: {{width: 1.2, color: '#f59e0b'}}, xaxis: 'x', yaxis: 'y3', showlegend: false}}
  ];
  const shapes = [];
  const ann = [];
  if (D.stop_loss) {{
    shapes.push({{type:'line', xref:'paper', x0:0, x1:1, yref:'y', y0:D.stop_loss, y1:D.stop_loss, line:{{color:'#dc2626', width:1.3, dash:'dash'}}}});
    ann.push({{xref:'paper', x:0.01, yref:'y', y:D.stop_loss, text:`止损 ${{D.stop_loss}}`, showarrow:false, font:{{size:11, color:'#dc2626'}}, yshift:10, bgcolor:'rgba(255,255,255,0.85)'}});
  }}
  if (D.target_cons) {{
    shapes.push({{type:'line', xref:'paper', x0:0, x1:1, yref:'y', y0:D.target_cons, y1:D.target_cons, line:{{color:'#059669', width:1.3, dash:'dash'}}}});
    ann.push({{xref:'paper', x:0.01, yref:'y', y:D.target_cons, text:`目标 ${{D.target_cons}}`, showarrow:false, font:{{size:11, color:'#059669'}}, yshift:10, bgcolor:'rgba(255,255,255,0.85)'}});
  }}
  Plotly.newPlot('chart-kline', traces, {{
    xaxis: {{type: 'category', rangeslider: {{visible: false}}, nticks: 10}},
    yaxis: {{domain: [0.38, 1.0], title: `价格 (${{D.currency}})`, autorange: true}},
    yaxis2: {{domain: [0.20, 0.34], title: '量'}},
    yaxis3: {{domain: [0.0, 0.16], title: 'MACD'}},
    shapes: shapes,
    annotations: ann,
    legend: {{orientation: 'h', y: 1.06, x: 0}},
    margin: {{t: 35, b: 35, l: 62, r: 20}},
    paper_bgcolor: 'transparent',
    plot_bgcolor: '#fcfdff',
    font: {{family: 'PingFang SC, Microsoft YaHei, sans-serif'}}
  }}, cfg);
}}

// 4. 估值足球场图
const vEntries = Object.entries(D.valuation.models);
if (vEntries.length > 0) {{
  const labels = vEntries.map(e => e[0]);
  const vals = vEntries.map(e => e[1]);
  if (D.valuation.fair_mid) {{
    labels.push('综合估值中枢');
    vals.push(D.valuation.fair_mid);
  }}
  Plotly.newPlot('chart-valuation', [{{
    type: 'bar',
    orientation: 'h',
    y: labels,
    x: vals,
    text: vals.map(v => `${{v.toFixed(2)}} ${{D.currency}}`),
    textposition: 'outside',
    marker: {{color: labels.map(l => l === '综合估值中枢' ? '#1d4ed8' : '#60a5fa')}}
  }}], {{
    shapes: [{{
      type: 'line', x0: D.valuation.current, x1: D.valuation.current, y0: -0.5, y1: labels.length - 0.5,
      line: {{color: '#dc2626', width: 2.5, dash: 'dash'}}
    }}],
    annotations: [{{
      x: D.valuation.current, y: labels.length - 0.55, text: `现价 ${{D.valuation.current.toFixed(2)}}`,
      showarrow: true, arrowhead: 2, ax: 36, ay: -18, font: {{color: '#dc2626', size: 12, weight: 'bold'}}
    }}],
    xaxis: {{title: `每股价值 (${{D.currency}})`, range: [0, Math.max(...vals, D.valuation.current) * 1.28]}},
    margin: {{t: 30, b: 42, l: 118, r: 30}},
    paper_bgcolor: 'transparent',
    plot_bgcolor: 'transparent',
    font: {{family: 'PingFang SC, Microsoft YaHei, sans-serif'}}
  }}, cfg);
}} else {{
  document.getElementById('chart-valuation').innerHTML = '<p style="color:#94a3b8;padding:40px;text-align:center;">缺少足够财报数据构建多模型估值对比图</p>';
}}

// 5. 多期财务业绩图
if (D.financials.periods.length > 0) {{
  Plotly.newPlot('chart-financials', [
    {{type: 'bar', x: D.financials.periods, y: D.financials.revenue_yi, name: '营业收入(亿)', marker: {{color: '#93c5fd'}}}},
    {{type: 'bar', x: D.financials.periods, y: D.financials.profit_yi, name: '归母净利润(亿)', marker: {{color: '#2563eb'}}}},
    {{type: 'scatter', mode: 'lines+markers', x: D.financials.periods, y: D.financials.roe, name: 'ROE (%)', yaxis: 'y2', line: {{color: '#059669', width: 2.5}}}},
    {{type: 'scatter', mode: 'lines+markers', x: D.financials.periods, y: D.financials.gross_margin, name: '毛利率 (%)', yaxis: 'y2', line: {{color: '#d97706', width: 2, dash: 'dot'}}}}
  ], {{
    barmode: 'group',
    yaxis: {{title: '金额（亿元）'}},
    yaxis2: {{title: '比率（%）', overlaying: 'y', side: 'right'}},
    legend: {{orientation: 'h', y: 1.12, x: 0}},
    margin: {{t: 38, b: 40, l: 60, r: 58}},
    paper_bgcolor: 'transparent',
    plot_bgcolor: 'transparent',
    font: {{family: 'PingFang SC, Microsoft YaHei, sans-serif'}}
  }}, cfg);
}}

// 6. 多年历史 PE 估值分位图（A股 Baostock）
if (D.val_history && document.getElementById('chart-val-hist')) {{
  const vh = D.val_history;
  const vhTraces = [
    {{type: 'scatter', mode: 'lines', x: vh.dates, y: vh.pe, name: 'PE-TTM', line: {{color: '#1d4ed8', width: 2}}, fill: 'tozeroy', fillcolor: 'rgba(29,78,216,0.08)'}},
    {{type: 'scatter', mode: 'lines', x: vh.dates, y: vh.pb, name: 'PB-MRQ', yaxis: 'y2', line: {{color: '#7c3aed', width: 1.8, dash: 'dot'}}}}
  ];
  const vhShapes = vh.pe_median ? [{{
    type: 'line', xref: 'paper', x0: 0, x1: 1, yref: 'y', y0: vh.pe_median, y1: vh.pe_median,
    line: {{color: '#d97706', width: 1.5, dash: 'dash'}}
  }}] : [];
  Plotly.newPlot('chart-val-hist', vhTraces, {{
    yaxis: {{title: 'PE-TTM (倍)'}},
    yaxis2: {{title: 'PB-MRQ (倍)', overlaying: 'y', side: 'right'}},
    shapes: vhShapes,
    legend: {{orientation: 'h', y: 1.12}},
    margin: {{t: 36, b: 36, l: 55, r: 55}},
    paper_bgcolor: 'transparent',
    plot_bgcolor: 'transparent',
    font: {{family: 'PingFang SC, Microsoft YaHei, sans-serif'}}
  }}, cfg);
}}

// 7. 筹码/成交量分布图 (CYQ Volume Profile)
if (D.chip && D.chip.price_bins && document.getElementById('chart-chip')) {{
  const cp = D.chip;
  const barColors = cp.price_bins.map(p => p <= D.price ? 'rgba(239, 68, 68, 0.72)' : 'rgba(100, 116, 139, 0.55)');
  Plotly.newPlot('chart-chip', [{{
    type: 'bar',
    orientation: 'h',
    y: cp.price_bins,
    x: cp.weights_pct,
    marker: {{color: barColors}},
    hovertemplate: '价位: %{{y}}<br>筹码占比: %{{x:.2f}}%<extra></extra>',
    name: '筹码占比'
  }}], {{
    xaxis: {{title: '筹码占比 (%)'}},
    yaxis: {{title: `价格 (${{D.currency}})`}},
    shapes: [
      {{type:'line', xref:'paper', x0:0, x1:1, yref:'y', y0:D.price, y1:D.price, line:{{color:'#1d4ed8', width:2, dash:'dash'}}}},
      {{type:'line', xref:'paper', x0:0, x1:1, yref:'y', y0:cp.avg_cost, y1:cp.avg_cost, line:{{color:'#d97706', width:1.6, dash:'dot'}}}}
    ],
    annotations: [
      {{xref:'paper', x:0.98, xanchor:'right', yref:'y', y:D.price, text:`现价 ${{D.price.toFixed(2)}} (获利盘 ${{cp.winner_ratio_pct}}%)`, showarrow:false, font:{{size:11, color:'#1d4ed8'}}, bgcolor:'rgba(255,255,255,0.88)'}},
      {{xref:'paper', x:0.98, xanchor:'right', yref:'y', y:cp.avg_cost, text:`均成本 ${{cp.avg_cost}}`, showarrow:false, font:{{size:11, color:'#b45309'}}, yshift:-12, bgcolor:'rgba(255,255,255,0.88)'}}
    ],
    margin: {{t: 22, b: 42, l: 58, r: 18}},
    paper_bgcolor: 'transparent', plot_bgcolor: '#fcfdff',
    font: {{family: 'PingFang SC, Microsoft YaHei, sans-serif'}}
  }}, cfg);
}} else if (document.getElementById('chart-chip')) {{
  document.getElementById('chart-chip').innerHTML = '<p style="color:#94a3b8;padding:40px;text-align:center;">K线数据不足，暂无法构建筹码分布图</p>';
}}

// 8. 个股 vs 市场基准累计净值曲线 (QuantStats 范式)
if (D.equity_curve && D.equity_curve.dates && D.equity_curve.dates.length > 0 && document.getElementById('chart-equity')) {{
  Plotly.newPlot('chart-equity', [
    {{type:'scatter', mode:'lines', x:D.equity_curve.dates, y:D.equity_curve.stock_norm, name:D.stock_name, line:{{color:'#1d4ed8', width:2.4}}}},
    {{type:'scatter', mode:'lines', x:D.equity_curve.dates, y:D.equity_curve.bench_norm, name:D.benchmark_name, line:{{color:'#94a3b8', width:1.8, dash:'dot'}}}}
  ], {{
    yaxis: {{title: '归一化净值 (起点=100)'}},
    shapes: [{{type:'line', xref:'paper', x0:0, x1:1, yref:'y', y0:100, y1:100, line:{{color:'#cbd5e1', width:1}}}}],
    legend: {{orientation:'h', y:1.12}},
    margin: {{t:34, b:38, l:55, r:20}},
    paper_bgcolor:'transparent', plot_bgcolor:'#fcfdff',
    font: {{family: 'PingFang SC, Microsoft YaHei, sans-serif'}}
  }}, cfg);
}} else if (document.getElementById('chart-equity')) {{
  document.getElementById('chart-equity').innerHTML = '<p style="color:#94a3b8;padding:40px;text-align:center;">基准指数数据暂不可用</p>';
}}

// 9. 月度收益率热力图 (QuantStats Monthly Returns Heatmap)
if (D.monthly_returns && D.monthly_returns.length > 0 && document.getElementById('chart-monthly')) {{
  const years = [...new Set(D.monthly_returns.map(x => x.year))].sort();
  const months = ['1月','2月','3月','4月','5月','6月','7月','8月','9月','10月','11月','12月'];
  const z = years.map(yr => Array.from({{length:12}}, (_, m) => {{
    const hit = D.monthly_returns.find(x => x.year === yr && x.month === m + 1);
    return hit ? hit.ret_pct : null;
  }}));
  const txt = z.map(row => row.map(v => v === null ? '' : (v >= 0 ? `+${{v.toFixed(1)}}%` : `${{v.toFixed(1)}}%`)));
  Plotly.newPlot('chart-monthly', [{{
    type: 'heatmap',
    x: months,
    y: years.map(String),
    z: z,
    text: txt,
    texttemplate: '%{{text}}',
    textfont: {{size: 11}},
    zmid: 0,
    colorscale: [[0,'#16a34a'],[0.5,'#f8fafc'],[1,'#dc2626']],
    showscale: false,
    hovertemplate: '%{{y}}年%{{x}}: %{{text}}<extra></extra>'
  }}], {{
    margin: {{t: 22, b: 36, l: 48, r: 16}},
    yaxis: {{autorange: 'reversed'}},
    paper_bgcolor:'transparent', plot_bgcolor:'transparent',
    font: {{family: 'PingFang SC, Microsoft YaHei, sans-serif'}}
  }}, cfg);
}}
</script>
</body>
</html>"""


def render_comparison_html(
    reports: List[ResearchReport],
    report_links: Optional[Dict[str, str]] = None,
    plotly_source: str = "cdn",
    fx_to_cny: Optional[Dict[str, float]] = None,
    same_company_label: str = "",
) -> str:
    """渲染多股横向对比或同公司跨市场多地上市（A+H / 港+美）可视化 HTML 看板。"""
    ranked = sorted(reports, key=lambda r: r.overall_score, reverse=True)
    links = report_links or {}
    fx = fx_to_cny or {"CNY": 1.0, "HKD": 0.90, "USD": 7.00}

    # 若为同一公司 A+H 多地上市，生成高可读性 A/H 溢价与股息率对比专卡
    ah_card_html = ""
    if same_company_label and len(reports) >= 2:
        by_mkt = {r.ticker.market: r for r in reports}
        if "A" in by_mkt and "HK" in by_mkt:
            ra, rh = by_mkt["A"], by_mkt["HK"]
            hk_rate = fx.get("HKD", 0.90)
            hk_cny = rh.quote.price * hk_rate
            ah_prem = (ra.quote.price - hk_cny) / hk_cny * 100.0 if hk_cny > 0 else 0.0
            a_div = ra.valuation.dividend_yield_pct
            h_div = rh.valuation.dividend_yield_pct
            # 同股同权每股派息相同：若一方股息率因源抖动缺失，按实时汇率平价精确反推
            if a_div is None and h_div is not None and ra.quote.price > 0 and hk_cny > 0:
                a_div = round(h_div * (hk_cny / ra.quote.price), 2)
            elif h_div is None and a_div is not None and ra.quote.price > 0 and hk_cny > 0:
                h_div = round(a_div * (ra.quote.price / hk_cny), 2)
            h_div_net = h_div * 0.80 if h_div is not None else None
            disc_pct = (1.0 - hk_cny / ra.quote.price) * 100.0 if ra.quote.price > 0 else 0.0
            verdict = (
                f"同股同权下，A股较H股溢价 {ah_prem:+.1f}%（港股折合 {hk_cny:.2f} CNY，便宜约 {disc_pct:.1f}%）。"
                + (
                    f"港股即便按 20% 港股通红利税折算，税后股息率仍约 {h_div_net:.2f}% vs A股 {a_div:.2f}%，具备港股通/港股账户优先考虑 H股，A股账户围绕 A股支撑带分批配置。"
                    if (h_div_net is not None and a_div is not None and h_div_net > a_div)
                    else "结合账户渠道、流动性与红利税差异灵活择优。"
                )
            )
            # 计算 A+H 分部股本加权真实总市值（市值2 = A股股本×A股价 + H股股本×H股价×汇率）
            a_sh = ra.quote.a_shares
            h_sh = ra.quote.h_shares
            tot_sh = ra.quote.total_shares
            recon_html = ""
            if a_sh and h_sh and a_sh > 0 and h_sh > 0:
                weighted_cap = a_sh * ra.quote.price + h_sh * rh.quote.price * hk_rate
                sw_cap = (tot_sh or (a_sh + h_sh)) * ra.quote.price
                diff_cap = sw_cap - weighted_cap
                # 估算 TTM 净利润用于公司级加权 PE
                ttm_np = (sw_cap / ra.valuation.pe_ttm) if (ra.valuation.pe_ttm and ra.valuation.pe_ttm > 0) else ra.quote.net_income
                w_pe = (weighted_cap / ttm_np) if (ttm_np and ttm_np > 0) else None
                h_share_ratio = h_sh / (a_sh + h_sh) * 100.0
                recon_html = f"""
                <div style="margin-top:16px;">
                  <div style="font-weight:700;font-size:14.5px;margin-bottom:8px;color:#0f172a;">市值口径对账（三个数，回答三个不同的问题）</div>
                  <div class="table-wrap">
                    <table class="data-table">
                      <thead><tr><th>市值 / 估值口径</th><th>计算方法（实时汇率 1 HKD = {hk_rate:.4f} CNY）</th><th>测算结果</th><th>回答什么问题</th></tr></thead>
                      <tbody>
                        <tr><td>A股行情软件“总市值”</td><td class="num">{(a_sh+h_sh)/1e8:.2f} 亿总股本 × {ra.quote.price:.2f} CNY</td><td class="num"><strong>{sw_cap/1e8:,.0f} 亿 CNY</strong></td><td><span class="badge pill-bear">系统性偏高</span>（未扣 H股折价）</td></tr>
                        <tr style="background:#f0fdf4;"><td><strong>A+H 分部加权真实市值（市值2）</strong></td><td class="num">{a_sh/1e8:.2f} 亿A × {ra.quote.price:.2f} + {h_sh/1e8:.2f} 亿H × {rh.quote.price:.2f} × {hk_rate:.4f}</td><td class="num"><strong>{weighted_cap/1e8:,.0f} 亿 CNY</strong>（动态PE {_esc(_fn(w_pe, 'x', 1))}）</td><td><span class="badge pill-bull">公司整体值多少</span>（H股占比 {h_share_ratio:.1f}%）</td></tr>
                        <tr><td>A股买入者视角（{_esc(ra.ticker.symbol)}）</td><td class="num">A股现价 {ra.quote.price:.2f} CNY</td><td class="num"><strong>PE {_esc(_fn(ra.valuation.pe_ttm, 'x', 1))}</strong> ｜ 股息 {_esc(_fn(a_div, '%'))}</td><td>买 A股这一笔贵不贵</td></tr>
                        <tr><td>H股买入者视角（{_esc(rh.ticker.symbol)}）</td><td class="num">H股现价 {rh.quote.price:.2f} HKD（折 {hk_cny:.2f} CNY）</td><td class="num"><strong>PE {_esc(_fn(rh.valuation.pe_ttm, 'x', 1))}</strong> ｜ 税后息 {_esc(_fn(h_div_net, '%'))}</td><td>买港股这一笔贵不贵</td></tr>
                      </tbody>
                    </table>
                  </div>
                  <div class="callout-green">
                    <strong>口径核心提示：</strong>行情软件的 {sw_cap/1e8:,.0f} 亿与加权真实市值 {weighted_cap/1e8:,.0f} 亿相差约 <strong>{diff_cap/1e8:,.0f} 亿</strong>，本质正是 A/H 溢价所致（A股总市值与H股总市值均为全股本口径，不可直接相加，必须按分部股本加权）。
                  </div>
                </div>"""

            dd_shared = ra.deep_dive_notes or rh.deep_dive_notes or {}
            dual_disc_html = (
                f'<div class="callout-warn"><strong>双条件建仓与跨市场纪律：</strong>{_esc(dd_shared["dual_discipline"])}</div>'
                if dd_shared.get("dual_discipline")
                else ""
            )

            ah_card_html = f"""
            <div class="card">
              <h2 class="section-title">A / H 跨市场同股溢价、真实市值对账与股息率对比
                <span class="section-sub">实时汇率：1 HKD = {hk_rate:.4f} CNY</span>
              </h2>
              <div class="grid-5">
                <div class="kpi-tile">
                  <div class="kpi-label">A/H 溢价率</div>
                  <div class="kpi-val num" style="color:{'#dc2626' if ah_prem >= 20 else '#1d4ed8'};">{ah_prem:+.1f}%</div>
                  <div class="kpi-sub">H股较A股便宜约 {disc_pct:.1f}%</div>
                </div>
                <div class="kpi-tile">
                  <div class="kpi-label">A股价格 ({_esc(ra.ticker.symbol)})</div>
                  <div class="kpi-val num">{ra.quote.price:.2f} CNY</div>
                  <div class="kpi-sub num">PE {_esc(_fn(ra.valuation.pe_ttm, 'x'))} ｜ 评分 {ra.overall_score:.1f}</div>
                </div>
                <div class="kpi-tile">
                  <div class="kpi-label">港股价格 ({_esc(rh.ticker.symbol)})</div>
                  <div class="kpi-val num">{rh.quote.price:.2f} HKD</div>
                  <div class="kpi-sub num">折合 {hk_cny:.2f} CNY ｜ PE {_esc(_fn(rh.valuation.pe_ttm, 'x'))}</div>
                </div>
                <div class="kpi-tile">
                  <div class="kpi-label">A股股息率</div>
                  <div class="kpi-val num" style="color:var(--green);">{_esc(_fn(a_div, '%'))}</div>
                  <div class="kpi-sub">持股满1年免红利税</div>
                </div>
                <div class="kpi-tile">
                  <div class="kpi-label">港股股息率 (税前 / 税后估)</div>
                  <div class="kpi-val num" style="color:var(--green);">{_esc(_fn(h_div, '%'))}</div>
                  <div class="kpi-sub num">港股通税后约 {_esc(_fn(h_div_net, '%'))}</div>
                </div>
              </div>
              {recon_html}
              <div class="callout-blue">
                <strong>跨市场优选结论：</strong>{_esc(verdict)}
              </div>
              {dual_disc_html}
            </div>"""

    rows_html = []
    for idx, r in enumerate(ranked, 1):
        theme = _rating_theme(r.rating)
        href = links.get(f"{r.ticker.market}:{r.ticker.symbol}") or links.get(r.ticker.symbol)
        name_cell = f'<a href="{_esc(href)}" style="font-weight:700;color:#1d4ed8;text-decoration:none;">{_esc(r.ticker.name)} ({_esc(r.ticker.symbol)})</a>' if href else f"<strong>{_esc(r.ticker.name)}</strong> ({_esc(r.ticker.symbol)})"
        rows_html.append(
            f"""<tr>
              <td class="num"><strong>#{idx}</strong></td>
              <td>{name_cell}</td>
              <td>{_esc(r.ticker.market)}</td>
              <td class="num">{r.quote.price:.2f} {_esc(r.ticker.currency)}</td>
              <td class="num"><strong>{r.overall_score:.1f}</strong></td>
              <td><span class="badge" style="background:{theme['bg']};color:{theme['fg']};border:1px solid {theme['border']};">{_esc(r.rating)}</span></td>
              <td class="num">{r.fundamental.score:.0f}</td>
              <td class="num">{r.valuation.score:.0f}</td>
              <td class="num">{r.technical.score:.0f}</td>
              <td class="num">{_esc(_fn(r.fundamental.roe_pct, '%', 1))}</td>
              <td class="num">{_esc(_fn(r.valuation.pe_ttm, 'x', 1))}</td>
              <td class="num">{_esc(_fn(r.valuation.dividend_yield_pct, '%', 2))}</td>
              <td class="num">{_esc(_fn(r.valuation.upside_pct, '%', 1, True))}</td>
              <td>{_esc(r.risk.risk_level)}</td>
              <td>{_esc(r.action_plan.action_label)}</td>
            </tr>"""
        )

    payload = {
        "names": [f"{r.ticker.name}({r.ticker.symbol}·{r.ticker.market})" for r in ranked],
        "overall": [r.overall_score for r in ranked],
        "fund": [r.fundamental.score for r in ranked],
        "val": [r.valuation.score for r in ranked],
        "tech": [r.technical.score for r in ranked],
        "health": [r.fundamental.health_score for r in ranked],
    }

    page_title = f"{same_company_label} · 跨市场多地上市联合调研" if same_company_label else "多股横向调研对比看板"

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{_esc(page_title)} · AlphaScope</title>
{_plotly_tag(plotly_source)}
<style>{BASE_CSS}</style>
</head>
<body>
<div class="container">
  <div class="card hero">
    <div class="hero-title">
      <h1>{_esc(page_title)}</h1>
      <span class="badge badge-dark">联合分析 {len(ranked)} 个上市标的</span>
    </div>
    <div class="hero-meta">生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ｜ 点击标的名称可直达各市场单股深度交互研报</div>
  </div>

  {ah_card_html}

  <div class="card">
    <h2 class="section-title">综合量化排名总览</h2>
    <div class="table-wrap">
      <table class="data-table">
        <thead>
          <tr><th>排名</th><th>标的</th><th>市场</th><th>最新价</th><th>综合分</th><th>评级</th><th>基本面</th><th>估值</th><th>技术面</th><th>ROE</th><th>PE-TTM</th><th>股息率</th><th>估值空间</th><th>风险</th><th>建议策略</th></tr>
        </thead>
        <tbody>{''.join(rows_html)}</tbody>
      </table>
    </div>
  </div>

  <div class="grid-2">
    <div class="card">
      <h2 class="section-title">基本面质量 × 估值性价比 四象限矩阵 <span class="section-sub">右上角 = 好公司 + 好价格</span></h2>
      <div id="cmp-quad" class="chart-box"></div>
    </div>
    <div class="card">
      <h2 class="section-title">多维度分项评分横向对比</h2>
      <div id="cmp-bars" class="chart-box"></div>
    </div>
  </div>

  <div class="footer">免责声明：本对比看板基于公开市场数据自动生成，仅供投资研究对比参考，不构成任何证券买卖要约。</div>
</div>
<script>
const C = {json.dumps(payload, ensure_ascii=False)};
const cfg = {{responsive: true, displaylogo: false}};

Plotly.newPlot('cmp-quad', [{{
  type: 'scatter', mode: 'markers+text',
  x: C.val, y: C.fund, text: C.names, textposition: 'top center',
  marker: {{size: C.overall.map(v => Math.max(14, v * 0.42)), color: C.overall, colorscale: 'Viridis', showscale: true, colorbar: {{title: '综合分'}}}}
}}], {{
  xaxis: {{title: '估值性价比得分 →（越右越便宜）', range: [0, 100]}},
  yaxis: {{title: '基本面质量得分 →（越上越优质）', range: [0, 100]}},
  shapes: [
    {{type:'line', x0:55, x1:55, y0:0, y1:100, line:{{color:'#94a3b8', dash:'dot'}}}},
    {{type:'line', x0:0, x1:100, y0:55, y1:55, line:{{color:'#94a3b8', dash:'dot'}}}}
  ],
  annotations: [
    {{x: 82, y: 92, text: '黄金击球区 (质优价廉)', showarrow: false, font: {{color: '#059669', size: 12}}}},
    {{x: 24, y: 92, text: '好公司但偏贵', showarrow: false, font: {{color: '#d97706', size: 12}}}},
    {{x: 82, y: 12, text: '低估但基本面弱', showarrow: false, font: {{color: '#64748b', size: 12}}}}
  ],
  margin: {{t: 25, b: 48, l: 55, r: 25}},
  paper_bgcolor: 'transparent', plot_bgcolor: '#fcfdff',
  font: {{family: 'PingFang SC, Microsoft YaHei, sans-serif'}}
}}, cfg);

Plotly.newPlot('cmp-bars', [
  {{type: 'bar', name: '基本面', x: C.names, y: C.fund, marker: {{color: '#1d4ed8'}}}},
  {{type: 'bar', name: '估值', x: C.names, y: C.val, marker: {{color: '#059669'}}}},
  {{type: 'bar', name: '技术面', x: C.names, y: C.tech, marker: {{color: '#d97706'}}}},
  {{type: 'bar', name: '财务安全', x: C.names, y: C.health, marker: {{color: '#7c3aed'}}}}
], {{
  barmode: 'group',
  yaxis: {{range: [0, 100], title: '得分'}},
  legend: {{orientation: 'h', y: 1.12}},
  margin: {{t: 38, b: 60, l: 48, r: 20}},
  paper_bgcolor: 'transparent', plot_bgcolor: 'transparent',
  font: {{family: 'PingFang SC, Microsoft YaHei, sans-serif'}}
}}, cfg);
</script>
</body>
</html>"""
