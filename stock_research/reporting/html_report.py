"""高可读性交互式 HTML 投研报告生成器 v3.0（克制编辑部美学 + 五大分栏工作台 + 懒加载 Plotly 图表）。"""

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
        "强烈推荐": {"bg": "#ecfdf5", "fg": "#047857", "border": "#a7f3d0", "ring": "#059669"},
        "建议买入": {"bg": "#f0fdf4", "fg": "#15803d", "border": "#bbf7d0", "ring": "#16a34a"},
        "逢低关注": {"bg": "#eff6ff", "fg": "#1d4ed8", "border": "#bfdbfe", "ring": "#2563eb"},
        "中性观望": {"bg": "#fffbeb", "fg": "#b45309", "border": "#fde68a", "ring": "#d97706"},
        "谨慎减持": {"bg": "#fff7ed", "fg": "#c2410c", "border": "#fed7aa", "ring": "#ea580c"},
        "回避": {"bg": "#fff1f2", "fg": "#be123c", "border": "#fecdd3", "ring": "#e11d48"},
    }
    return mapping.get(rating, {"bg": "#f1f5f9", "fg": "#334155", "border": "#cbd5e1", "ring": "#475569"})


def _plotly_tag(source: str = "cdn") -> str:
    if source == "inline":
        try:
            import plotly.offline as pyo
            return f"<script>{pyo.get_plotlyjs()}</script>"
        except Exception:
            pass
    return '<script src="https://cdn.plot.ly/plotly-2.35.2.min.js" charset="utf-8"></script>'


BASE_CSS = """
:root {
  --bg: #f6f7f9;
  --surface: #ffffff;
  --surface-alt: #f9fafb;
  --ink: #0f172a;
  --ink-2: #334155;
  --muted: #64748b;
  --line: #e5e9f0;
  --line-soft: #f1f5f9;
  --brand: #1d4ed8;
  --brand-soft: #eff6ff;
  --green: #047857;
  --green-soft: #ecfdf5;
  --amber: #b45309;
  --amber-soft: #fffbeb;
  --red: #be123c;
  --red-soft: #fff1f2;
  --radius: 16px;
  --shadow: 0 1px 2px rgba(15, 23, 42, 0.04), 0 6px 20px rgba(15, 23, 42, 0.04);
}
* { box-sizing: border-box; }
body {
  margin: 0;
  background: var(--bg);
  color: var(--ink);
  font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", "Segoe UI", Roboto, sans-serif;
  line-height: 1.68;
  font-size: 15px;
  -webkit-font-smoothing: antialiased;
}
.num { font-variant-numeric: tabular-nums; }
.wrap { max-width: 1120px; margin: 0 auto; padding: 28px 20px 72px; }

/* 顶部克制浅色机构页头 */
.header-card {
  background: var(--surface);
  border: 1px solid var(--line);
  border-top: 4px solid var(--brand);
  border-radius: var(--radius);
  box-shadow: var(--shadow);
  padding: 26px 30px 22px;
  margin-bottom: 18px;
}
.head-row {
  display: flex; justify-content: space-between; align-items: flex-start; gap: 24px; flex-wrap: wrap;
}
.eyebrow {
  display: inline-flex; align-items: center; gap: 8px; flex-wrap: wrap;
  font-size: 12.5px; color: var(--muted); font-weight: 600; margin-bottom: 6px;
}
.chip {
  display: inline-flex; align-items: center; padding: 2px 10px;
  border-radius: 999px; font-size: 12px; font-weight: 600;
  background: #f1f5f9; color: var(--ink-2);
}
.chip-ok { background: var(--green-soft); color: var(--green); }
.chip-warn { background: var(--amber-soft); color: var(--amber); }
.chip-bad { background: var(--red-soft); color: var(--red); }
.chip-blue { background: var(--brand-soft); color: var(--brand); }
.stock-h1 {
  margin: 0; font-size: 30px; font-weight: 800; letter-spacing: -0.02em; color: var(--ink);
  display: flex; align-items: baseline; gap: 12px; flex-wrap: wrap;
}
.stock-code { font-size: 16px; font-weight: 600; color: var(--muted); }
.price-strip {
  display: flex; align-items: baseline; gap: 14px; flex-wrap: wrap; margin-top: 12px;
}
.price-big { font-size: 32px; font-weight: 800; letter-spacing: -0.02em; color: var(--ink); }
.price-cur { font-size: 14px; font-weight: 600; color: var(--muted); margin-left: 3px; }
.chg-pill { font-size: 14px; font-weight: 700; padding: 3px 10px; border-radius: 8px; }
.chg-red { background: #fef2f2; color: #dc2626; }
.chg-green { background: #ecfdf5; color: #059669; }
.meta-inline { font-size: 13.5px; color: var(--muted); display: flex; gap: 16px; flex-wrap: wrap; }
.meta-inline strong { color: var(--ink-2); font-weight: 600; }

/* 右侧环形评分仪 */
.score-panel {
  display: flex; align-items: center; gap: 16px;
  background: var(--surface-alt); border: 1px solid var(--line);
  border-radius: 14px; padding: 14px 20px; min-width: 245px;
}
.ring-wrap { position: relative; width: 68px; height: 68px; flex: none; }
.ring-wrap svg { transform: rotate(-90deg); width: 68px; height: 68px; }
.ring-num {
  position: absolute; inset: 0; display: flex; flex-direction: column;
  align-items: center; justify-content: center;
  font-size: 20px; font-weight: 800; line-height: 1;
}
.ring-num small { font-size: 10px; color: var(--muted); font-weight: 600; margin-top: 2px; }
.rating-label { font-size: 12px; color: var(--muted); }
.rating-big { font-size: 21px; font-weight: 800; line-height: 1.25; }
.rating-act { font-size: 13px; color: var(--ink-2); margin-top: 2px; }

.head-foot {
  margin-top: 16px; padding-top: 14px; border-top: 1px solid var(--line-soft);
  display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px;
  font-size: 12.5px; color: var(--muted);
}

/* 吸顶分段导航 Tab 栏 */
.tab-bar-wrap {
  position: sticky; top: 44px; z-index: 90;
  background: rgba(246, 247, 249, 0.92); backdrop-filter: blur(10px);
  padding: 10px 0 14px; margin-bottom: 10px;
}
.tab-bar {
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
  background: var(--surface); border: 1px solid var(--line);
  border-radius: 14px; padding: 6px; box-shadow: var(--shadow);
  overflow-x: auto; -webkit-overflow-scrolling: touch;
}
.tab-group { display: flex; gap: 4px; flex: 1; min-width: max-content; }
.tab-btn {
  border: none; background: transparent; color: var(--muted);
  font-size: 13.5px; font-weight: 600; padding: 9px 15px; border-radius: 10px;
  cursor: pointer; white-space: nowrap; transition: all .15s ease;
  font-family: inherit;
}
.tab-btn:hover { background: var(--surface-alt); color: var(--ink); }
.tab-btn.active {
  background: var(--ink); color: #ffffff;
  box-shadow: 0 2px 8px rgba(15, 23, 42, 0.14);
}
.btn-expand {
  border: 1px solid var(--line); background: var(--surface-alt); color: var(--ink-2);
  font-size: 12.5px; font-weight: 600; padding: 7px 12px; border-radius: 9px;
  cursor: pointer; white-space: nowrap; font-family: inherit;
}
.btn-expand:hover { border-color: #cbd5e1; background: #fff; }
.tab-panel { display: none; animation: fadeIn .18s ease; }
.tab-panel.active { display: block; }
body.show-all .tab-panel { display: block !important; }
body.show-all .panel-divider { display: flex !important; }
.panel-divider {
  display: none; align-items: center; gap: 10px; margin: 28px 0 14px;
  font-size: 13px; font-weight: 700; color: var(--brand); letter-spacing: 0.06em;
}
.panel-divider::after { content: ""; flex: 1; height: 1px; background: var(--line); }
@keyframes fadeIn { from { opacity: 0; transform: translateY(3px); } to { opacity: 1; transform: none; } }

/* 通用卡片与排版 */
.card {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  box-shadow: var(--shadow);
  padding: 22px 26px;
  margin-bottom: 18px;
}
.sec-head {
  display: flex; justify-content: space-between; align-items: baseline;
  gap: 12px; flex-wrap: wrap; margin-bottom: 16px;
}
.sec-title {
  margin: 0; font-size: 17px; font-weight: 700; color: var(--ink);
  display: flex; align-items: center; gap: 9px;
}
.sec-dot { width: 4px; height: 17px; border-radius: 3px; background: var(--brand); flex: none; }
.sec-sub { font-size: 12.5px; color: var(--muted); font-weight: 500; }

/* 速读三句话 */
.quick-box {
  background: linear-gradient(180deg, #ffffff 0%, #f8fbff 100%);
  border-left: 4px solid var(--brand);
}
.quick-list { margin: 0; padding-left: 20px; }
.quick-list li { margin: 9px 0; color: var(--ink-2); font-size: 15px; line-height: 1.75; }

/* 栅格系统 */
.grid-5 { display: grid; grid-template-columns: repeat(5, 1fr); gap: 12px; }
.grid-3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; }
.grid-2 { display: grid; grid-template-columns: repeat(2, 1fr); gap: 16px; }
@media (max-width: 960px) {
  .grid-5 { grid-template-columns: repeat(2, 1fr); }
  .grid-3 { grid-template-columns: repeat(2, 1fr); }
  .grid-2 { grid-template-columns: 1fr; }
}
@media (max-width: 600px) {
  .wrap { padding: 18px 14px 56px; }
  .header-card, .card { padding: 18px 16px; }
  .stock-h1 { font-size: 24px; }
  .price-big { font-size: 26px; }
  .grid-5, .grid-3 { grid-template-columns: 1fr; }
}

.kpi-tile {
  background: var(--surface-alt); border: 1px solid var(--line);
  border-radius: 12px; padding: 14px 16px;
}
.kpi-k { font-size: 12px; color: var(--muted); font-weight: 600; }
.kpi-v { font-size: 18.5px; font-weight: 800; color: var(--ink); margin-top: 4px; }
.kpi-s { font-size: 12px; color: var(--muted); margin-top: 3px; }

/* 纪律检查卡 */
.chk-card {
  border-radius: 12px; padding: 14px 16px; border: 1px solid var(--line);
  display: flex; flex-direction: column; gap: 4px;
}
.chk-pass { background: #f3fbf7; border-color: #bbf7d0; }
.chk-warn { background: #fffcf0; border-color: #fde68a; }
.chk-fail { background: #fff5f6; border-color: #fecdd3; }
.chk-top { display: flex; justify-content: space-between; align-items: center; font-weight: 700; font-size: 13.5px; }
.chk-val { font-size: 13.5px; font-weight: 700; color: var(--ink); }
.chk-desc { font-size: 12.5px; color: var(--ink-2); }

/* 多空与证伪双栏 */
.pane-bull { background: #f3fbf7; border: 1px solid #bbf7d0; border-radius: 12px; padding: 18px 20px; }
.pane-bear { background: #fff5f6; border: 1px solid #fecdd3; border-radius: 12px; padding: 18px 20px; }
.pane-track { background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 12px; padding: 18px 20px; }
.pane-bull h3 { margin: 0 0 10px; font-size: 15px; color: var(--green); }
.pane-bear h3 { margin: 0 0 10px; font-size: 15px; color: var(--red); }
.pane-track h3 { margin: 0 0 10px; font-size: 15px; color: var(--brand); }
.clean-ul { margin: 0; padding-left: 18px; font-size: 14px; color: var(--ink-2); }
.clean-ul li { margin: 7px 0; }

/* 提示条 */
.callout {
  margin-top: 14px; border-radius: 11px; padding: 13px 16px; font-size: 13.5px; line-height: 1.7;
}
.callout-blue { background: #f3f7fd; border: 1px solid #cfe0fa; color: #1e3a8a; }
.callout-warn { background: #fffbeb; border: 1px solid #fde68a; color: #78350f; }
.callout-green { background: #ecfdf5; border: 1px solid #a7f3d0; color: #065f46; }

/* 大师卡片 */
.master-card {
  border: 1px solid var(--line); border-radius: 12px; padding: 16px 18px; background: var(--surface-alt);
}
.master-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; }
.master-name { font-weight: 700; font-size: 14.5px; color: var(--ink); }
.master-style { font-size: 12px; color: var(--muted); }
.bar-track { height: 6px; background: #e2e8f0; border-radius: 99px; overflow: hidden; margin: 10px 0; }
.bar-fill { height: 100%; border-radius: 99px; }
.master-sum { font-size: 13px; color: var(--ink-2); margin: 0 0 6px; }
.master-reasons { margin: 0; padding-left: 16px; font-size: 12px; color: var(--muted); }
.master-reasons li { margin: 3px 0; }

/* 表格 */
.table-wrap { overflow-x: auto; }
table.data-table { width: 100%; border-collapse: collapse; font-size: 13.5px; }
table.data-table th {
  text-align: left; background: #f8fafc; color: var(--muted); font-weight: 600;
  font-size: 12.5px; padding: 10px 12px; border-bottom: 1px solid var(--line); white-space: nowrap;
}
table.data-table td {
  padding: 10px 12px; border-bottom: 1px solid var(--line-soft); color: var(--ink-2); vertical-align: middle;
}
table.data-table tr:last-child td { border-bottom: none; }
table.data-table tbody tr:hover td { background: #fafcff; }
tr.row-critical td { background: #fff1f2 !important; color: var(--ink); font-weight: 700; }
tr.row-critical td:first-child::after { content: " ← 临界"; color: var(--red); font-size: 11.5px; font-weight: 800; }

/* 结构性变量卡片 */
.struct-item {
  background: var(--surface-alt); border: 1px solid var(--line); border-radius: 12px; padding: 15px 17px;
}
.struct-title { font-weight: 700; font-size: 14px; color: var(--ink); margin-bottom: 5px; }
.struct-desc { font-size: 13px; color: var(--ink-2); margin: 0; line-height: 1.65; }

/* 资讯流 */
.feed-list { list-style: none; padding: 0; margin: 0; }
.feed-list li {
  display: flex; align-items: baseline; gap: 10px; padding: 9px 0;
  border-bottom: 1px solid var(--line-soft); font-size: 13.5px;
}
.feed-list li:last-child { border-bottom: none; }
.feed-list a { color: var(--brand); text-decoration: none; }
.feed-list a:hover { text-decoration: underline; }

.chart-box { width: 100%; height: 350px; }
.chart-tall { width: 100%; height: 620px; }

.footer {
  margin-top: 26px; padding: 18px 22px; background: var(--surface);
  border: 1px solid var(--line); border-radius: 14px; font-size: 12.5px; color: var(--muted); line-height: 1.85;
}
@media print {
  body { background: #fff; }
  .tab-bar-wrap { display: none !important; }
  .tab-panel { display: block !important; }
  .panel-divider { display: flex !important; }
  .card, .header-card { box-shadow: none; break-inside: avoid; }
}
"""


def render_html_report(report: ResearchReport, plotly_source: str = "cdn") -> str:
    """渲染单股五分栏工作台式交互 HTML 研报（克制、清爽、高可读）。"""
    tk = report.ticker
    q = report.quote
    f = report.fundamental
    v = report.valuation
    t = report.technical
    r = report.risk
    p = report.action_plan
    s = report.sentiment_flow
    theme = _rating_theme(report.rating)
    dd = report.deep_dive_notes or {}

    is_up = (q.change_pct or 0) >= 0
    chg_cls = ("chg-green" if is_up else "chg-red") if tk.market == "US" else ("chg-red" if is_up else "chg-green")

    # SVG 环形评分仪计算
    radius = 28
    circ = 2 * 3.14159 * radius
    dash_offset = circ * (1.0 - max(0.0, min(100.0, report.overall_score)) / 100.0)

    # 数据自检徽章
    audit = report.data_audit or {}
    audit_chip = (
        f'<span class="chip chip-ok">✓ 数据自检 {audit.get("passed", 0)}/{audit.get("total", 0)}</span>'
        if audit
        else ""
    )
    audit_summary = (
        " ｜ ".join(f"{'✓' if c['status']=='pass' else '⚠'} {c['item']}({c['detail']})" for c in (audit.get("checks") or []))
        if audit
        else ""
    )

    # --- TAB 1：核心结论与计划 ---
    quick_html = ""
    if report.quick_takeaways:
        q_lis = "".join(f"<li>{_esc(x)}</li>" for x in report.quick_takeaways)
        quick_html = f"""
        <div class="card quick-box">
          <div class="sec-head">
            <h2 class="sec-title"><span class="sec-dot"></span>速读 · 三句话核心结论</h2>
            <span class="sec-sub">10 秒把握估值口径、核心驱动与临界风险</span>
          </div>
          <ol class="quick-list">{q_lis}</ol>
        </div>"""

    ai_block = ""
    if report.ai_commentary:
        ai_block = f"""
        <div class="card" style="background:#f8faff;border-color:#c7d2fe;">
          <div class="sec-head">
            <h2 class="sec-title"><span class="sec-dot"></span>AI 投委会深度研判</h2>
            <span class="sec-sub">基于本页量化事实数据合成</span>
          </div>
          <div style="font-size:14.5px;color:#1e293b;">{_esc(report.ai_commentary).replace(chr(10), '<br>')}</div>
        </div>"""

    notes_li = "".join(f"<li>{_esc(x)}</li>" for x in p.execution_notes)

    lt_p = getattr(p, "long_term_plan", None) or {}
    st_p = getattr(p, "short_term_plan", None) or {}
    dual_advice_card = ""
    if lt_p or st_p:
        lt_steps = "".join(f"<li>{_esc(x)}</li>" for x in (lt_p.get("execution_steps") or p.execution_notes))
        st_steps = "".join(f"<li>{_esc(x)}</li>" for x in (st_p.get("discipline_notes") or []))
        st_sig = str(st_p.get("signal") or "观察等待")
        st_badge = "chip-ok" if ("低吸" in st_sig or "跟随" in st_sig or "潜伏" in st_sig) else ("chip-bad" if "追高" in st_sig or "止盈" in st_sig else "chip-warn")
        dual_advice_card = f"""
    <div class="card">
      <div class="sec-head">
        <h2 class="sec-title"><span class="sec-dot"></span>双轨制买入建议：中长期投资 vs 短线交易（含市场情绪与板块轮动）</h2>
        <span class="sec-sub">投资看基本面与估值赔率，短线看K线、情绪与资金轮动</span>
      </div>
      <div class="grid-2">
        <div style="border:1px solid #bfdbfe;background:#f8fbff;border-radius:12px;padding:16px 18px;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:10px;flex-wrap:wrap;">
            <strong style="font-size:15.5px;color:#1e3a8a;">🏛️ 中长期投资建议（{_esc(lt_p.get('horizon') or p.horizon)}）</strong>
            <span class="chip chip-ok">{_esc(lt_p.get('rating') or report.rating)} · {_esc(lt_p.get('action_label') or p.action_label)}</span>
          </div>
          <p style="margin:0 0 10px;font-size:13.5px;color:#334155;"><strong>核心逻辑：</strong>{_esc(lt_p.get('core_thesis') or report.executive_summary)}</p>
          <div style="display:grid;grid-template-columns:repeat(2,1fr);gap:8px;margin-bottom:10px;background:#fff;padding:10px 12px;border-radius:9px;border:1px solid #e2e8f0;">
            <div><div style="font-size:11.5px;color:var(--muted);">中长线理想买区</div><div class="num" style="font-weight:800;color:var(--green);">{_esc(lt_p.get('buy_zone') or p.ideal_buy_zone)}</div></div>
            <div><div style="font-size:11.5px;color:var(--muted);">建议仓位 / 盈亏比</div><div class="num" style="font-weight:800;">{_esc(lt_p.get('position_pct') or p.suggested_position_pct)} <span class="muted" style="font-weight:600;font-size:11.5px;">({_esc(_fn(p.risk_reward_ratio, ':1'))})</span></div></div>
            <div><div style="font-size:11.5px;color:var(--muted);">目标价（保守/乐观）</div><div class="num" style="font-weight:700;">{_esc(_fn(lt_p.get('target_conservative')))} / {_esc(_fn(lt_p.get('target_optimistic')))} {_esc(tk.currency)}</div></div>
            <div><div style="font-size:11.5px;color:var(--muted);">风控止损/调仓线</div><div class="num" style="font-weight:700;color:var(--red);">{_esc(_fn(lt_p.get('stop_loss_price'), ' ' + tk.currency))} <span class="muted" style="font-size:11px;">({_esc(_fn(r.stop_loss_pct, '%', 1, True))})</span></div></div>
          </div>
          <ul class="clean-ul" style="font-size:13px;">{lt_steps}</ul>
        </div>

        <div style="border:1px solid #fde68a;background:#fffdf5;border-radius:12px;padding:16px 18px;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:10px;flex-wrap:wrap;">
            <strong style="font-size:15.5px;color:#92400e;">⚡ 短线交易建议（{_esc(st_p.get('horizon') or '3~15个交易日')}）</strong>
            <span class="chip {st_badge}">{_esc(st_sig)}</span>
          </div>
          <div style="font-size:13px;color:#334155;display:flex;flex-direction:column;gap:5px;margin-bottom:10px;">
            <div><strong>• K线与技术：</strong>{_esc(st_p.get('tech_basis') or '—')}</div>
            <div><strong>• 大盘与资金情绪：</strong>{_esc(st_p.get('sentiment_basis') or '—')}</div>
            <div><strong>• 板块轮动定位：</strong>{_esc(st_p.get('sector_basis') or '—')}</div>
          </div>
          <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-bottom:10px;background:#fff;padding:10px 12px;border-radius:9px;border:1px solid #fde68a;">
            <div><div style="font-size:11.5px;color:var(--muted);">短线仓位</div><div class="num" style="font-weight:800;">{_esc(st_p.get('position_pct') or '—')}</div></div>
            <div><div style="font-size:11.5px;color:var(--muted);">短线止损位</div><div class="num" style="font-weight:800;color:var(--red);">{_esc(_fn(st_p.get('stop_loss_price'), ' ' + tk.currency))}</div></div>
            <div><div style="font-size:11.5px;color:var(--muted);">短线止盈目标</div><div class="num" style="font-weight:800;color:var(--green);">{_esc(_fn(st_p.get('take_profit_price'), ' ' + tk.currency))}</div></div>
          </div>
          <div class="callout callout-warn" style="margin:0 0 10px;font-size:13px;"><strong>入场触发条件：</strong>{_esc(st_p.get('entry_trigger') or '—')}</div>
          <ul class="clean-ul" style="font-size:13px;">{st_steps}</ul>
        </div>
      </div>
    </div>"""
    chk_cards = "".join(
        f"""<div class="chk-card chk-{item.status}">
          <div class="chk-top"><span>{_esc(item.name)}</span><span>{_esc(item.symbol)}</span></div>
          <div class="chk-val num">{_esc(item.value)}</div>
          <div class="chk-desc">{_esc(item.detail)}</div>
        </div>"""
        for item in report.checklist
    )
    bull_li = "".join(f"<li>{_esc(x)}</li>" for x in report.bull_case)
    bear_li = "".join(f"<li>{_esc(x)}</li>" for x in report.bear_case)
    inv_li = "".join(f"<li>{_esc(x)}</li>" for x in report.invalidation_conditions)
    trk_li = "".join(f"<li>{_esc(x)}</li>" for x in report.tracking_checklist)

    # --- TAB 2：技术趋势与筹码 ---
    cp = t.chip_profile or {}
    chip_sub = (
        f"获利盘 {cp['winner_ratio_pct']}% ｜ 平均成本 {cp['avg_cost']} ｜ 筹码峰(POC) {cp['poc_price']} ｜ 90%集中度 {cp['concentration_90_pct']}%"
        if cp
        else "暂无筹码分布数据"
    )
    td_label = (t.td_sequential or {}).get("label", "—")
    fib = t.fibonacci_levels or {}
    fib_txt = (
        f"120日高 {fib['high_120']} / 低 {fib['low_120']} ｜ 38.2%={fib['fib_382']} ｜ 50%={fib['fib_500']} ｜ 61.8%={fib['fib_618']}"
        if fib
        else "—"
    )
    pat_items = "".join(
        f"""<li style="padding:8px 0;border-bottom:1px solid var(--line-soft);font-size:13.5px;">
          <span class="chip {'chip-ok' if pt.get('signal')=='偏多' else ('chip-bad' if pt.get('signal')=='偏空' else 'chip-warn')}" style="margin-right:8px;">{_esc(pt.get('signal'))}</span>
          <strong>{_esc(pt.get('name'))}</strong>：{_esc(pt.get('detail'))}
        </li>"""
        for pt in (t.patterns_detected or [])
    )

    ts_data = getattr(t, "trend_story", None) or {}
    trend_story_card = ""
    if ts_data:
        st_b = ts_data.get("short_term") or {}
        md_b = ts_data.get("mid_term") or {}
        lg_b = ts_data.get("long_term") or {}
        vp_d = ts_data.get("volume_price_diag") or "—"
        trend_story_card = f"""
    <div class="card">
      <div class="sec-head">
        <h2 class="sec-title"><span class="sec-dot"></span>多周期 K 线走势深度拆解（短线 / 波段 / 长线 / 量价配合）</h2>
        <span class="sec-sub">不止看单根K线，而是看清趋势结构与高低点重心</span>
      </div>
      <div class="grid-3" style="margin-bottom:12px;">
        <div class="struct-item">
          <div class="struct-title">⏱️ 短期走势（5~20日）· {_esc(st_b.get('label', ''))}</div>
          <p class="struct-desc">{_esc(st_b.get('summary', '—'))}</p>
        </div>
        <div class="struct-item">
          <div class="struct-title">📈 中期走势（20~60日）· {_esc(md_b.get('label', ''))}</div>
          <p class="struct-desc">{_esc(md_b.get('summary', '—'))}</p>
        </div>
        <div class="struct-item">
          <div class="struct-title">🧭 长期走势（年线/52周）· {_esc(lg_b.get('label', ''))}</div>
          <p class="struct-desc">{_esc(lg_b.get('summary', '—'))}</p>
        </div>
      </div>
      <div class="callout callout-blue" style="margin:0;"><strong>量价配合诊断：</strong>{_esc(vp_d)}</div>
    </div>"""

    bg_list = getattr(t, "beginner_guide", None) or []
    beginner_guide_card = ""
    if bg_list:
        bg_cards = "".join(
            f"""<div class="struct-item" style="background:#f8fafc;">
              <div class="struct-title" style="color:var(--accent);">{_esc(item.get('lesson'))}</div>
              <div style="font-size:13.5px;font-weight:700;color:var(--ink);margin-bottom:6px;">{_esc(item.get('conclusion'))}</div>
              <p class="struct-desc" style="margin-bottom:8px;"><strong>怎么看：</strong>{_esc(item.get('how_to_read'))}</p>
              <div style="font-size:12.5px;color:#0f766e;background:#f0fdfa;border:1px solid #ccfbf1;border-radius:7px;padding:7px 10px;"><strong>💡 实战口诀：</strong>{_esc(item.get('action_tip'))}</div>
            </div>"""
            for item in bg_list
        )
        beginner_guide_card = f"""
    <details class="card" style="padding:0;">
      <summary style="cursor:pointer;padding:16px 22px;font-weight:800;font-size:15px;">🎓 小白实战看图教学（点击展开 · 结合当前股票实盘数据 4 步学会看图）</summary>
      <div style="padding:0 22px 18px;">
      <div class="grid-2">{bg_cards}</div>
      </div>
    </details>"""

    bt_data = getattr(t, "signal_backtest", None) or {}
    backtest_card = ""
    if bt_data and bt_data.get("strategies"):
        bt_rows = "".join(
            f"""<tr>
              <td><strong>{_esc(st_r.get('name'))}</strong></td>
              <td class="num">{int(st_r.get('count') or 0)} 次</td>
              <td class="num">{_esc(_fn(st_r.get('win_5d_pct'), '%', 1))}</td>
              <td class="num">{_esc(_fn(st_r.get('avg_5d_pct'), '%', 2, True))}</td>
              <td class="num">{'回撤风险 ' + _esc(_fn(st_r.get('win_10d_pct'), '%', 1)) if st_r.get('is_warning') else _esc(_fn(st_r.get('win_10d_pct'), '%', 1))}</td>
              <td class="num">{'—' if st_r.get('is_warning') else _esc(_fn(st_r.get('avg_10d_pct'), '%', 2, True))}</td>
            </tr>"""
            for st_r in bt_data["strategies"]
        )
        best_msg = (
            f"近 {bt_data.get('sample_days')} 个交易日实盘回测：<strong>「{_esc(bt_data.get('best_strategy'))}」</strong> 10 日胜率 <strong>{bt_data.get('best_win_10d_pct')}%</strong>（均值 {bt_data.get('best_avg_10d_pct'):+.2f}%，触发 {bt_data.get('best_count')} 次）"
            if bt_data.get("best_strategy")
            else f"基于本股近 {bt_data.get('sample_days', 0)} 个交易日实盘前瞻回测（含 5 日冷却期去重）"
        )
        backtest_card = f"""
    <div class="card">
      <div class="sec-head">
        <h2 class="sec-title"><span class="sec-dot"></span>本股历史技术信号回测校验（去重前瞻实测）</h2>
        <span class="sec-sub">{best_msg}</span>
      </div>
      <div class="table-wrap">
        <table class="data-table">
          <thead><tr><th>技术触发信号</th><th>近1年触发次数</th><th>5日上涨胜率</th><th>5日均值收益</th><th>10日胜率 / 过热回撤率</th><th>10日均值收益</th></tr></thead>
          <tbody>{bt_rows}</tbody>
        </table>
      </div>
    </div>"""

    # --- TAB 3：估值与情景测算 ---
    val_model_rows = "".join(
        f"<tr><td><strong>{_esc(m_name)}</strong></td><td class='num'>{_esc(_fn(m_val, ' ' + tk.currency))}</td>"
        f"<td class='num'>{_esc(f'{(m_val - v.current_price)/v.current_price*100:+.1f}%' if (m_val and v.current_price > 0) else '—')}</td></tr>"
        for m_name, m_val in v.models_used.items()
    )

    stress_card = ""
    if report.stress_scenarios:
        st_title = dd.get("stress_title") or "盈利情景敏感性测算（含“再跌 20% 临界点”）"
        d_col = dd.get("stress_driver_col") or "情景假设"
        st_rows = "".join(
            f"""<tr{' class="row-critical"' if row.get('is_critical') else ''}>
              <td>{_esc(row.get('scenario'))}</td>
              <td class="num">{_esc(row.get('profit'))}</td>
              <td class="num">{_esc(row.get('dividend'))}</td>
              <td class="num">{_esc(row.get('pe_now'))}</td>
              <td class="num">{_esc(row.get('yield_now'))}</td>
              <td class="num">{_esc(row.get('pe_drop20'))}</td>
            </tr>"""
            for row in report.stress_scenarios
        )
        st_note = f'<div class="callout callout-warn">{_esc(report.stress_note)}</div>' if report.stress_note else ""
        stress_card = f"""
        <div class="card">
          <div class="sec-head">
            <h2 class="sec-title"><span class="sec-dot"></span>{_esc(st_title)}</h2>
            <span class="sec-sub">区分「真便宜」与「盈利下修陷阱」</span>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>{_esc(d_col)}</th><th>预期净利润</th><th>估算分红</th><th>现价 PE</th><th>现价股息率</th><th>股价再跌 20% 后 PE</th></tr></thead>
              <tbody>{st_rows}</tbody>
            </table>
          </div>
          {st_note}
        </div>"""

    has_val_hist = bool(report.valuation_history and report.valuation_history.dates)
    val_hist_card = ""
    if has_val_hist and report.valuation_history:
        vh = report.valuation_history
        val_hist_card = f"""
        <div class="card">
          <div class="sec-head">
            <h2 class="sec-title"><span class="sec-dot"></span>近 {vh.years} 年历史 PE-TTM / PB 估值分位走势</h2>
            <span class="sec-sub num">PE分位 {_fn(vh.pe_percentile, '%', 1)} ｜ 中位数 {_fn(vh.pe_median, 'x')} ｜ PB分位 {_fn(vh.pb_percentile, '%', 1)}</span>
          </div>
          <div id="chart-val-hist" class="chart-box"></div>
        </div>"""

    deep_card = ""
    if dd.get("core_reconciliations") or dd.get("structural_variables"):
        rec_html = ""
        if dd.get("core_reconciliations"):
            rec_cards = "".join(
                f"""<div class="struct-item">
                  <div class="struct-title">{_esc(it.get('label'))} <span class="chip chip-warn" style="margin-left:6px;">{_esc(it.get('status'))}</span></div>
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
            f'<div class="callout callout-blue"><strong>双条件建仓纪律升级：</strong>{_esc(dd["dual_discipline"])}</div>'
            if dd.get("dual_discipline")
            else ""
        )
        deep_card = f"""
        <div class="card">
          <div class="sec-head">
            <h2 class="sec-title"><span class="sec-dot"></span>{_esc(dd.get('title') or '买方深度逻辑复核与结构性变量')}</h2>
            <span class="sec-sub">商业本质拆解 · 事实口径校准</span>
          </div>
          {rec_html}{sv_html}{dual_html}
        </div>"""

    # --- TAB 4：基本面与大师评审 ---
    master_cards = "".join(
        f"""<div class="master-card">
          <div class="master-head">
            <div>
              <div class="master-name">{_esc(m.master_name)}</div>
              <div class="master-style">{_esc(m.style_tag)}</div>
            </div>
            <span class="chip {'chip-ok' if m.signal=='看多' else ('chip-bad' if m.signal=='看空' else 'chip-warn')}">{_esc(m.signal)} · {m.score:.0f}分</span>
          </div>
          <div class="bar-track"><div class="bar-fill" style="width:{min(100,max(5,m.score)):.0f}%;background:{'#059669' if m.score>=64 else ('#dc2626' if m.score<=42 else '#d97706')};"></div></div>
          <p class="master-sum">{_esc(m.summary)}</p>
          <ul class="master-reasons">{''.join(f'<li>{_esc(x)}</li>' for x in m.reasons)}</ul>
        </div>"""
        for m in report.masters
    )

    fin_rows = "".join(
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
        for fp in report.financial_periods[:6]
    )
    f_details_li = "".join(f"<li>{_esc(x)}</li>" for x in f.piotroski_details)

    # --- TAB 5：风险体检与资讯 ---
    broker_card = ""
    if report.broker_reports:
        b_rows = "".join(
            f"""<tr>
              <td class="num">{_esc(br.publish_date)}</td>
              <td><strong>{_esc(br.org_name)}</strong></td>
              <td><span class="chip chip-ok">{_esc(br.rating or '覆盖')}</span></td>
              <td class="num">{_esc(_fn(br.predict_eps_next_year))}</td>
              <td class="num">{_esc(_fn(br.predict_pe_next_year, 'x', 1))}</td>
              <td>{_esc(br.title)}</td>
            </tr>"""
            for br in report.broker_reports[:8]
        )
        broker_card = f"""
        <div class="card">
          <div class="sec-head">
            <h2 class="sec-title"><span class="sec-dot"></span>近期券商研报与盈利预测</h2>
            <span class="sec-sub">近 180 天机构覆盖</span>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>日期</th><th>机构</th><th>评级</th><th>明年预测EPS</th><th>明年预测PE</th><th>研报标题</th></tr></thead>
              <tbody>{b_rows}</tbody>
            </table>
          </div>
        </div>"""

    feed_items = report.announcements[:5] + report.news[:7]
    feed_card = ""
    if feed_items:
        li_list = []
        for it in feed_items:
            t_cls = "chip-ok" if it.sentiment == "positive" else ("chip-bad" if it.sentiment == "negative" else "")
            t_lbl = "利好" if it.sentiment == "positive" else ("风险" if it.sentiment == "negative" else "中性")
            title_el = f'<a href="{_esc(it.url)}" target="_blank" rel="noopener">{_esc(it.title)}</a>' if it.url else _esc(it.title)
            li_list.append(
                f'<li><span class="chip {t_cls}">{t_lbl}</span>'
                f'<span class="num" style="color:var(--muted);min-width:86px;font-size:12.5px;">{_esc(it.date or "近期")}</span>'
                f'<span style="color:var(--muted);font-size:12px;">[{_esc(it.source)}]</span><span>{title_el}</span></li>'
            )
        feed_card = f"""
        <div class="card">
          <div class="sec-head">
            <h2 class="sec-title"><span class="sec-dot"></span>最新公司公告与市场资讯</h2>
            <span class="sec-sub">自动情感标注</span>
          </div>
          <ul class="feed-list">{''.join(li_list)}</ul>
        </div>"""

    # 周期股景气高点/低位复苏提示（TAB 2 顶部横幅）
    cyclical_banner = ""
    if getattr(v, "cyclical_note", ""):
        c_cls = "callout-warn" if getattr(v, "cyclical_status", "") == "高点警惕" else "callout-blue"
        c_title = "周期股景气高点警惕" if getattr(v, "cyclical_status", "") == "高点警惕" else "周期位置研判"
        cyclical_banner = f'<div class="callout {c_cls}" style="margin-bottom:16px;"><strong>{c_title}：</strong>{_esc(v.cyclical_note)}</div>'

    # v4.0 情绪温度、杠杆资金与事件排雷卡片（TAB 5 顶部展示）
    sent_ex = getattr(s, "extras", None) or {}
    sent_alerts = getattr(s, "event_alerts", None) or []
    sent_event_card = ""
    if sent_ex or s.highlights:
        mb = sent_ex.get("market_breadth") or {}
        mb_txt = (
            f"{mb.get('regime_label', '—')}（涨 {mb.get('up_cnt', '-')}/跌 {mb.get('down_cnt', '-')}，赚钱效应 {mb.get('up_ratio_pct', '-')}%，成交 {int(mb.get('total_turnover_yi') or 0)} 亿）"
            if mb.get("up_ratio_pct") is not None
            else "—"
        )
        m_bal = sent_ex.get("margin_balance_yi")
        m_rat = sent_ex.get("margin_ratio_pct")
        m_5 = sent_ex.get("margin_net_5d_yi")
        m_10 = sent_ex.get("margin_net_10d_yi")
        margin_txt = (
            f"{m_bal:.2f} 亿（占流通盘 {m_rat:.2f}%）" if (m_bal is not None and m_rat is not None)
            else (f"{m_bal:.2f} 亿" if m_bal is not None else "—")
        )
        margin_flow_txt = (
            f"5日 {m_5:+.2f} 亿 / 10日 {m_10:+.2f} 亿"
            if (m_5 is not None and m_10 is not None)
            else "—"
        )
        hr = sent_ex.get("hot_rank")
        hr_tot = sent_ex.get("hot_total") or 5500
        hot_txt = f"全市场第 {hr} / {hr_tot} 名" if hr is not None else "—"
        pr = sent_ex.get("pledge_ratio_pct")
        if pr is None:
            pledge_html = "—"
        elif pr >= 50:
            pledge_html = f'<span class="chip chip-bad">极高风险 {pr:.2f}%</span>'
        elif pr >= 30:
            pledge_html = f'<span class="chip chip-warn">偏高警惕 {pr:.2f}%</span>'
        else:
            pledge_html = f'<span class="chip chip-ok">安全 {pr:.2f}%</span>'
        u_cnt = sent_ex.get("unlock_90d_count")
        unlock_txt = (
            f"未来90日 {u_cnt} 批（最近 {sent_ex.get('unlock_next_date')}，约 {sent_ex.get('unlock_90d_cap_yi', 0):.1f} 亿）"
            if u_cnt
            else "未来90日无重大限售解禁"
        )
        ins_net = sent_ex.get("insider_180d_net_pct")
        ins_txt = (
            f"{ins_net:+.2f}%（增 {sent_ex.get('insider_180d_inc_cnt', 0)} 次 / 减 {sent_ex.get('insider_180d_dec_cnt', 0)} 次）"
            if ins_net is not None
            else "近180日无大股东增减持记录"
        )
        if sent_ex.get("has_recent_buyback"):
            ins_txt += " ｜ 近期含回购/注销公告"
        alerts_bar = (
            '<div class="callout callout-warn" style="margin-top:12px;"><strong>事件与情绪预警：</strong>'
            + " ｜ ".join(_esc(a) for a in sent_alerts)
            + "</div>"
            if sent_alerts
            else ""
        )
        s_hi_li = "".join(f"<li>{_esc(h)}</li>" for h in (s.highlights or [])[:6])
        sent_event_card = f"""
        <div class="card">
          <div class="sec-head">
            <h2 class="sec-title"><span class="sec-dot"></span>市场情绪、杠杆资金与事件排雷（v4.0）</h2>
            <span class="sec-sub">资金与情绪分：<strong>{s.score:.1f}</strong>（{_esc(s.signal)}）</span>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <tbody>
                <tr><td><strong>A股大盘温度</strong></td><td class="num">{_esc(mb_txt)}</td><td><strong>东财实时人气</strong></td><td class="num">{_esc(hot_txt)}</td></tr>
                <tr><td><strong>两融余额 / 占比</strong></td><td class="num">{_esc(margin_txt)}</td><td><strong>两融近5日 / 10日净买</strong></td><td class="num">{_esc(margin_flow_txt)}</td></tr>
                <tr><td><strong>大股东股权质押</strong></td><td>{pledge_html}</td><td><strong>未来90日限售解禁</strong></td><td class="num">{_esc(unlock_txt)}</td></tr>
                <tr><td><strong>近180日股东增减持</strong></td><td colspan="3" class="num">{_esc(ins_txt)}</td></tr>
              </tbody>
            </table>
          </div>
          {alerts_bar}
          <ul class="clean-ul" style="margin-top:12px;">{s_hi_li}</ul>
        </div>"""

    # TAB 3 全维度技术参数矩阵卡片
    macd_cross_str = (
        f"金叉第 {t.macd_cross_days} 日"
        if (getattr(t, "macd_cross_days", None) and t.macd_cross_days > 0)
        else (f"死叉第 {abs(t.macd_cross_days)} 日" if getattr(t, "macd_cross_days", None) else "—")
    )
    macd_cls = "chip-ok" if ("金叉" in t.macd_signal or "多头" in t.macd_signal) else ("chip-bad" if ("死叉" in t.macd_signal or "空头" in t.macd_signal) else "")
    kdj_sig_txt = getattr(t, "kdj_signal", "") or "—"
    kdj_cls = "chip-ok" if ("金叉" in kdj_sig_txt or "多头" in kdj_sig_txt or "超卖" in kdj_sig_txt) else ("chip-bad" if ("死叉" in kdj_sig_txt or "空头" in kdj_sig_txt) else "chip-warn")
    rsi_cls = "chip-bad" if (t.rsi14 and t.rsi14 >= 75) else ("chip-ok" if (t.rsi14 and 40 <= t.rsi14 <= 68) else "chip-warn")
    tech_matrix_card = f"""
    <div class="card">
      <div class="sec-head">
        <h2 class="sec-title"><span class="sec-dot"></span>全维度技术参数矩阵（K线 / 均线 / MACD / KDJ / RSI / BOLL / ADX / OBV）</h2>
        <span class="sec-sub">技术面综合得分：<strong>{t.score:.1f}</strong>（{_esc(t.signal)} · {_esc(t.trend_status)}）</span>
      </div>
      <div class="table-wrap">
        <table class="data-table">
          <tbody>
            <tr>
              <td><strong>最新单根 K 线</strong></td>
              <td><strong>{_esc(getattr(t, 'candle_desc', '') or '—')}</strong></td>
              <td><strong>5 日量比 / 20日VWAP</strong></td>
              <td class="num">{_esc(_fn(t.volume_ratio_5d, 'x'))} / {_esc(_fn(getattr(t, 'vwap20', None)))} {_esc(tk.currency)}</td>
            </tr>
            <tr>
              <td><strong>短中期均线 (MA5 / 10 / 20)</strong></td>
              <td class="num">{_esc(_fn(t.ma5))} / {_esc(_fn(t.ma10))} / {_esc(_fn(t.ma20))}</td>
              <td><strong>长周期均线 (MA60 / 120 / 250)</strong></td>
              <td class="num">{_esc(_fn(t.ma60))} / {_esc(_fn(t.ma120))} / {_esc(_fn(t.ma250))}</td>
            </tr>
            <tr>
              <td><strong>乖离率 (BIAS 5 / 10 / 20)</strong></td>
              <td class="num">{_esc(_fn(t.bias5_pct, '%', 2, True))} / {_esc(_fn(t.bias10_pct, '%', 2, True))} / <strong>{_esc(_fn(t.bias20_pct, '%', 2, True))}</strong></td>
              <td><strong>区间涨跌 (5D / 20D / 60D / 1Y)</strong></td>
              <td class="num">{_esc(_fn(t.ret_5d_pct, '%', 1, True))} / {_esc(_fn(t.ret_20d_pct, '%', 1, True))} / {_esc(_fn(t.ret_60d_pct, '%', 1, True))} / {_esc(_fn(t.ret_250d_pct, '%', 1, True))}</td>
            </tr>
            <tr>
              <td><strong>MACD 状态与金叉周期</strong></td>
              <td><span class="chip {macd_cls}">{_esc(t.macd_signal)}</span> <span class="num" style="color:var(--muted);font-size:12px;">({_esc(macd_cross_str)})</span></td>
              <td><strong>DIF / DEA / 柱动能</strong></td>
              <td class="num">{_esc(_fn(t.macd_dif, '', 3))} / {_esc(_fn(t.macd_dea, '', 3))} / {_esc(_fn(t.macd_hist, '', 3))}（{_esc(getattr(t, 'macd_hist_trend', '') or '—')}）</td>
            </tr>
            <tr>
              <td><strong>KDJ (9,3,3) 状态</strong></td>
              <td><span class="chip {kdj_cls}">{_esc(kdj_sig_txt)}</span> <span class="num">K={_esc(_fn(t.kdj_k, '', 1))} D={_esc(_fn(t.kdj_d, '', 1))} J={_esc(_fn(t.kdj_j, '', 1))}</span></td>
              <td><strong>RSI(14) / CCI(14) / WR(14)</strong></td>
              <td class="num"><span class="chip {rsi_cls}">{_esc(_fn(t.rsi14, '', 1))}</span> ({_esc(t.rsi_status)}) ｜ CCI {_esc(_fn(getattr(t, 'cci14', None), '', 1))} ｜ WR {_esc(_fn(getattr(t, 'wr14', None), '', 1))}</td>
            </tr>
            <tr>
              <td><strong>布林带 (上 / 中 / 下轨)</strong></td>
              <td class="num">{_esc(_fn(t.boll_upper))} / {_esc(_fn(t.boll_mid))} / {_esc(_fn(t.boll_lower))}</td>
              <td><strong>布林位置 %B / 带宽状态</strong></td>
              <td class="num">{_esc(_fn(t.boll_pos_pct, '%', 1))} ｜ 带宽 {_esc(_fn(getattr(t, 'boll_width_pct', None), '%', 1))}（{_esc(getattr(t, 'boll_status', '') or '—')}）</td>
            </tr>
            <tr>
              <td><strong>DMI / ADX(14) 趋势强度</strong></td>
              <td class="num">ADX {_esc(_fn(getattr(t, 'adx14', None), '', 1))}（+DI {_esc(_fn(getattr(t, 'plus_di', None), '', 1))} / -DI {_esc(_fn(getattr(t, 'minus_di', None), '', 1))} · {_esc(getattr(t, 'adx_status', '') or '—')}）</td>
              <td><strong>OBV 能量潮 / ATR(14) 波幅</strong></td>
              <td class="num">{_esc(getattr(t, 'obv_status', '') or '—')} ｜ ATR {_esc(_fn(t.atr14))} ({_esc(_fn(t.atr_pct, '%', 2))})</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>"""

    # 图表 JSON 数据包
    fin_chron = list(reversed(report.financial_periods[:6]))
    chart_payload = {
        "currency": tk.currency,
        "stock_name": tk.name,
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
    }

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
<div class="wrap">

  <!-- 1. 克制通透的机构级页头 -->
  <header class="header-card">
    <div class="head-row">
      <div style="flex:1;min-width:260px;">
        <div class="eyebrow">
          <span class="chip chip-blue">{_esc(tk.market)}股 · {_esc(tk.industry or q.industry or '综合行业')}</span>
          <span class="chip">风险：{_esc(r.risk_level)}</span>
          {audit_chip}
        </div>
        <h1 class="stock-h1">
          {_esc(tk.name)}
          <span class="stock-code num">{_esc(tk.symbol)}</span>
        </h1>
        <div class="price-strip">
          <span class="price-big num">{q.price:.2f}<span class="price-cur">{_esc(tk.currency)}</span></span>
          <span class="chg-pill num {chg_cls}">{_fn(q.change_pct, '%', 2, True)} ({_fn(q.change, '', 2, True)})</span>
          <div class="meta-inline num">
            <span>总市值 <strong>{_esc(_fcap(q.market_cap, tk.currency))}</strong></span>
            <span>PE-TTM <strong>{_esc(_fn(v.pe_ttm, 'x'))}</strong></span>
            <span>PB <strong>{_esc(_fn(v.pb, 'x'))}</strong></span>
            <span>股息率 <strong>{_esc(_fn(v.dividend_yield_pct, '%'))}</strong></span>
          </div>
        </div>
      </div>

      <div class="score-panel">
        <div class="ring-wrap">
          <svg viewBox="0 0 68 68">
            <circle cx="34" cy="34" r="{radius}" fill="none" stroke="#e2e8f0" stroke-width="5.5"></circle>
            <circle cx="34" cy="34" r="{radius}" fill="none" stroke="{theme['ring']}" stroke-width="5.5"
              stroke-linecap="round" stroke-dasharray="{circ:.1f}" stroke-dashoffset="{dash_offset:.1f}"></circle>
          </svg>
          <div class="ring-num num" style="color:{theme['fg']};">{report.overall_score:.0f}<small>/100</small></div>
        </div>
        <div>
          <div class="rating-label">综合投资评级</div>
          <div class="rating-big" style="color:{theme['fg']};">{_esc(report.rating)}</div>
          <div class="rating-act">{_esc(p.action_label)}</div>
        </div>
      </div>
    </div>
    <div class="head-foot">
      <span>生成时间：{_esc(report.generated_at)} ｜ 质量等级：<strong>{_esc(f.quality_grade)}</strong> ｜ 趋势：<strong>{_esc(t.trend_status)}</strong> ｜ 估值：<strong>{_esc(v.status)}</strong></span>
      <span>分栏阅读：点击下方标签切换视角，按需展开全部内容</span>
    </div>
  </header>

  <!-- 2. 吸顶五分栏工作台导航 -->
  <div class="tab-bar-wrap">
    <div class="tab-bar">
      <div class="tab-group" role="tablist">
        <button class="tab-btn active" data-tab="overview">📋 核心结论与计划</button>
        <button class="tab-btn" data-tab="valuation">💰 估值与情景测算</button>
        <button class="tab-btn" data-tab="technical">📈 技术趋势与筹码</button>
        <button class="tab-btn" data-tab="fundamental">🏛️ 基本面与大师</button>
        <button class="tab-btn" data-tab="risk">🛡️ 风险体检与资讯</button>
      </div>
      <button id="btn-toggle-all" class="btn-expand" type="button">展开全文</button>
    </div>
  </div>

  <!-- ================= TAB 1: 核心结论与计划 ================= -->
  <section id="panel-overview" class="tab-panel active">
    {quick_html}
    {ai_block}

    {dual_advice_card if dual_advice_card else f'''
    <div class="card">
      <div class="sec-head">
        <h2 class="sec-title"><span class="sec-dot"></span>可执行操作计划与价位锚点</h2>
        <span class="sec-sub">适配周期：{_esc(p.horizon)}</span>
      </div>
      <div class="grid-5">
        <div class="kpi-tile" style="background:{theme["bg"]};border-color:{theme["border"]};">
          <div class="kpi-k">投资评级</div>
          <div class="kpi-v" style="color:{theme["fg"]};">{_esc(report.rating)}</div>
          <div class="kpi-s">{_esc(p.action_label)}</div>
        </div>
        <div class="kpi-tile"><div class="kpi-k">理想买入区间</div><div class="kpi-v num" style="color:var(--green);">{_esc(p.ideal_buy_zone)}</div></div>
        <div class="kpi-tile"><div class="kpi-k">风控止损价</div><div class="kpi-v num" style="color:var(--red);">{_esc(_fn(p.stop_loss_price, " " + tk.currency))}</div></div>
        <div class="kpi-tile"><div class="kpi-k">目标价</div><div class="kpi-v num">{_esc(_fn(p.target_price_conservative))} / {_esc(_fn(p.target_price_optimistic))}</div></div>
        <div class="kpi-tile"><div class="kpi-k">建议仓位</div><div class="kpi-v num">{_esc(p.suggested_position_pct)}</div></div>
      </div>
      <ul class="clean-ul" style="margin-top:14px;">{notes_li}</ul>
    </div>'''}

    <div class="card">
      <div class="sec-head">
        <h2 class="sec-title"><span class="sec-dot"></span>交易纪律红绿灯检查清单</h2>
        <span class="sec-sub">开仓前逐项核查</span>
      </div>
      <div class="grid-3">{chk_cards}</div>
    </div>

    <div class="card">
      <div class="sec-head">
        <h2 class="sec-title"><span class="sec-dot"></span>多空对抗辩论（Bull vs. Bear）</h2>
        <span class="sec-sub">等权呈现正反论据，消除确认偏误</span>
      </div>
      <div class="grid-2">
        <div class="pane-bull">
          <h3>🟢 看多核心论据</h3>
          <ul class="clean-ul">{bull_li}</ul>
        </div>
        <div class="pane-bear">
          <h3>🔴 看空风险与压力点</h3>
          <ul class="clean-ul">{bear_li}</ul>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="sec-head">
        <h2 class="sec-title"><span class="sec-dot"></span>结论失效红线与后续跟踪清单</h2>
        <span class="sec-sub">触发红线应果断重估，而非盲目加仓</span>
      </div>
      <div class="grid-2">
        <div class="pane-bear">
          <h3>🚨 结论失效条件（证伪红线）</h3>
          <ul class="clean-ul">{inv_li}</ul>
        </div>
        <div class="pane-track">
          <h3>🔭 高频跟踪清单</h3>
          <ul class="clean-ul">{trk_li}</ul>
        </div>
      </div>
    </div>
  </section>

  <!-- ================= TAB 2: 估值与情景测算 ================= -->
  <div class="panel-divider">💰 估值与情景测算</div>
  <section id="panel-valuation" class="tab-panel">
    {cyclical_banner}
    <div class="grid-2">
      <div class="card">
        <div class="sec-head">
          <h2 class="sec-title"><span class="sec-dot"></span>多模型估值足球场</h2>
          <span class="sec-sub">结论：{_esc(v.status)}</span>
        </div>
        <div id="chart-valuation" class="chart-box"></div>
      </div>
      <div class="card">
        <div class="sec-head">
          <h2 class="sec-title"><span class="sec-dot"></span>核心估值模型与乘数</h2>
          <span class="sec-sub num">现价 {v.current_price:.2f} {_esc(tk.currency)}</span>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>估值模型 / 指标</th><th>测算结果</th><th>较现价对比</th></tr></thead>
            <tbody>
              {val_model_rows}
              <tr><td>PE-TTM / 远期PE</td><td class="num">{_esc(_fn(v.pe_ttm, 'x'))} / {_esc(_fn(v.forward_pe, 'x'))}</td><td class="num">历史分位 {_esc(_fn(v.pe_percentile, '%', 1))}</td></tr>
              <tr><td>PB / PS / PEG</td><td class="num">{_esc(_fn(v.pb, 'x'))} / {_esc(_fn(v.ps_ttm, 'x'))} / {_esc(_fn(v.peg))}</td><td class="num">股息率 {_esc(_fn(v.dividend_yield_pct, '%'))}</td></tr>
              <tr><td><strong>综合合理估值区间</strong></td><td class="num"><strong>{_esc(_fn(v.fair_value_low))} ~ {_esc(_fn(v.fair_value_high))}</strong></td><td class="num">中枢 {_esc(_fn(v.fair_value_mid))} ({_esc(_fn(v.upside_pct, '%', 1, True))})</td></tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    {stress_card}
    {val_hist_card}
    {deep_card}
  </section>

  <!-- ================= TAB 3: 技术趋势与筹码 ================= -->
  <div class="panel-divider">📈 技术趋势与筹码</div>
  <section id="panel-technical" class="tab-panel">
    <div class="card">
      <div class="sec-head">
        <h2 class="sec-title"><span class="sec-dot"></span>四联交互看盘图（日K + 均线系统 + 布林带 / 成交量 / MACD / KDJ &amp; RSI）</h2>
        <span class="sec-sub num">趋势：{_esc(t.trend_status)} ｜ {_esc(t.macd_signal)} ｜ {_esc(getattr(t, 'kdj_signal', ''))} ｜ BIAS20 {_esc(_fn(t.bias20_pct, '%', 1, True))}</span>
      </div>
      <div id="chart-kline" class="chart-tall"></div>
    </div>

    {tech_matrix_card}
    {trend_story_card}
    {backtest_card}
    {beginner_guide_card}

    <div class="grid-2">
      <div class="card">
        <div class="sec-head">
          <h2 class="sec-title"><span class="sec-dot"></span>CYQ 筹码/成交量分布</h2>
          <span class="sec-sub num">{_esc(chip_sub)}</span>
        </div>
        <div id="chart-chip" class="chart-box"></div>
      </div>
      <div class="card">
        <div class="sec-head">
          <h2 class="sec-title"><span class="sec-dot"></span>形态识别、神奇九转与关键位</h2>
          <span class="sec-sub">自动信号扫描</span>
        </div>
        <div class="callout callout-blue" style="margin-top:0;margin-bottom:14px;">
          <strong>神奇九转 (TD9)：</strong>{_esc(td_label)}<br>
          <strong>120 日斐波那契：</strong><span class="num">{_esc(fib_txt)}</span><br>
          <strong>支撑 / 阻力位：</strong><span class="num">支撑 {_esc(', '.join(f'{x:.2f}' for x in t.support_levels) or '—')} ｜ 阻力 {_esc(', '.join(f'{x:.2f}' for x in t.resistance_levels) or '—')}</span>
        </div>
        <ul style="list-style:none;padding:0;margin:0;">{pat_items}</ul>
      </div>
    </div>
  </section>

  <!-- ================= TAB 4: 基本面与大师评审 ================= -->
  <div class="panel-divider">🏛️ 基本面与大师评审</div>
  <section id="panel-fundamental" class="tab-panel">
    <div class="grid-2">
      <div class="card">
        <div class="sec-head">
          <h2 class="sec-title"><span class="sec-dot"></span>五维量化能力雷达图</h2>
          <span class="sec-sub num">综合分 {report.overall_score:.1f}</span>
        </div>
        <div id="chart-radar" class="chart-box"></div>
      </div>
      <div class="card">
        <div class="sec-head">
          <h2 class="sec-title"><span class="sec-dot"></span>投资大师委员会投票得分</h2>
          <span class="sec-sub">5 大经典流派并行打分</span>
        </div>
        <div id="chart-masters" class="chart-box"></div>
      </div>
    </div>

    <div class="card">
      <div class="sec-head">
        <h2 class="sec-title"><span class="sec-dot"></span>五大投资大师逐一评审</h2>
        <span class="sec-sub">巴菲特 / 格雷厄姆 / 彼得·林奇 / 欧奈尔 / 皮奥特罗基</span>
      </div>
      <div class="grid-3">{master_cards}</div>
    </div>

    <div class="card">
      <div class="sec-head">
        <h2 class="sec-title"><span class="sec-dot"></span>多期财务业绩趋势与盈利能力</h2>
        <span class="sec-sub">质量等级：{_esc(f.quality_grade)} ｜ ROE {_esc(_fn(f.roe_pct, '%'))} ｜ 毛利率 {_esc(_fn(f.gross_margin_pct, '%'))}</span>
      </div>
      <div id="chart-financials" class="chart-box"></div>
      <div class="table-wrap" style="margin-top:16px;">
        <table class="data-table">
          <thead><tr><th>报告期</th><th>营业收入</th><th>营收同比</th><th>归母净利润</th><th>净利同比</th><th>ROE</th><th>毛利率</th><th>净利率</th><th>资产负债率</th></tr></thead>
          <tbody>{fin_rows or '<tr><td colspan="9" style="text-align:center;color:var(--muted);">暂无多期财报序列</td></tr>'}</tbody>
        </table>
      </div>
    </div>

    <div class="card">
      <div class="sec-head">
        <h2 class="sec-title"><span class="sec-dot"></span>三重财务排雷审计</h2>
        <span class="sec-sub">Piotroski {f.piotroski_f_score}/{f.piotroski_max_available} ｜ Altman Z'' {_esc(_fn(f.altman_z_score))} ｜ Beneish TATA {_esc(_fn(f.accrual_ratio_pct, '%', 2, True))}</span>
      </div>
      <div class="grid-3" style="margin-bottom:14px;">
        <div class="kpi-tile">
          <div class="kpi-k">Piotroski F-Score</div>
          <div class="kpi-v num">{f.piotroski_f_score} / {f.piotroski_max_available}</div>
          <div class="kpi-s">9 项财务改善与质量核查</div>
        </div>
        <div class="kpi-tile">
          <div class="kpi-k">Altman Z''-Score 信用区</div>
          <div class="kpi-v num">{_esc(_fn(f.altman_z_score))}</div>
          <div class="kpi-s">{_esc(f.altman_zone or '—')}</div>
        </div>
        <div class="kpi-tile">
          <div class="kpi-k">应计盈余质量 (Beneish TATA)</div>
          <div class="kpi-v num">{_esc(_fn(f.accrual_ratio_pct, '%', 2, True))}</div>
          <div class="kpi-s">{_esc(f.accrual_status or '—')}</div>
        </div>
      </div>
      <ul class="clean-ul" style="columns:2;column-gap:28px;">{f_details_li or '<li>暂无足够连续财报对比项</li>'}</ul>
    </div>
  </section>

  <!-- ================= TAB 5: 风险体检与资讯 ================= -->
  <div class="panel-divider">🛡️ 风险体检与资讯</div>
  <section id="panel-risk" class="tab-panel">
    <div class="grid-2">
      <div class="card">
        <div class="sec-head">
          <h2 class="sec-title"><span class="sec-dot"></span>近 1 年净值对比（vs {_esc(r.benchmark_name or '大盘基准')}）</h2>
          <span class="sec-sub num">超额 Alpha {_esc(_fn(r.alpha_1y_pct, '%', 1, True))} ｜ 相关系数 {_esc(_fn(r.correlation_1y))}</span>
        </div>
        <div id="chart-equity" class="chart-box"></div>
      </div>
      <div class="card">
        <div class="sec-head">
          <h2 class="sec-title"><span class="sec-dot"></span>月度收益率热力图（QuantStats）</h2>
          <span class="sec-sub num">Sortino {_esc(_fn(r.sortino_ratio_1y))} ｜ Calmar {_esc(_fn(r.calmar_ratio_1y))}</span>
        </div>
        <div id="chart-monthly" class="chart-box"></div>
      </div>
    </div>

    <div class="card">
      <div class="sec-head">
        <h2 class="sec-title"><span class="sec-dot"></span>风险与资金量化体检表</h2>
        <span class="sec-sub">风险等级：{_esc(r.risk_level)}</span>
      </div>
      <div class="table-wrap">
        <table class="data-table">
          <tbody>
            <tr><td><strong>近 1 年年化波动率</strong></td><td class="num">{_esc(_fn(r.annual_volatility_pct, '%', 1))}</td><td><strong>近 1 年最大回撤</strong></td><td class="num">{_esc(_fn(r.max_drawdown_1y_pct, '%', 1))}</td></tr>
            <tr><td><strong>夏普 / 索提诺 / 卡玛</strong></td><td class="num">{_esc(_fn(r.sharpe_ratio_1y))} / {_esc(_fn(r.sortino_ratio_1y))} / {_esc(_fn(r.calmar_ratio_1y))}</td><td><strong>日度 VaR(95%) / Beta</strong></td><td class="num">{_esc(_fn(r.var_95_daily_pct, '%'))} / {_esc(_fn(r.beta))}</td></tr>
            <tr><td><strong>1 年收益 vs {_esc(r.benchmark_name or '基准')}</strong></td><td class="num">{_esc(_fn(r.stock_return_1y_pct, '%', 1, True))} vs {_esc(_fn(r.benchmark_return_1y_pct, '%', 1, True))}</td><td><strong>超额 Alpha / 日胜率</strong></td><td class="num">{_esc(_fn(r.alpha_1y_pct, '%', 1, True))} / {_esc(_fn(r.win_rate_daily_pct, '%', 1))}</td></tr>
            <tr><td><strong>净现比 / FCF Yield</strong></td><td class="num">{_esc(_fn(f.ocf_to_net_profit, 'x'))} / {_esc(_fn(f.fcf_yield_pct, '%'))}</td><td><strong>5 日 / 20 日主力资金</strong></td><td class="num">{_esc(_fcap(s.main_flow_5d))} / {_esc(_fcap(s.main_flow_20d))}</td></tr>
          </tbody>
        </table>
      </div>
    </div>

    {sent_event_card}
    {broker_card}
    {feed_card}
  </section>

  <footer class="footer">
    <strong>数据来源：</strong>{_esc(src_str)}{warn_html}<br>
    <strong>数据自检审计（Dexter 范式）：</strong>{_esc(audit_summary or '已完成基础校验')}<br>
    <strong>免责声明：</strong>本报告由 AlphaScope 通用投研系统基于公开市场数据与确定性量化模型自动生成，仅供投资研究与学习参考，不构成任何具体证券买卖要约或收益承诺。市场有风险，决策请独立判断。
  </footer>
</div>

<script>
const D = {json.dumps(chart_payload, ensure_ascii=False)};
const cfg = {{responsive: true, displaylogo: false, modeBarButtonsToRemove: ['lasso2d', 'select2d']}};
const fontCfg = {{family: 'PingFang SC, Microsoft YaHei, sans-serif', size: 12}};
const rendered = {{}};

function renderTabCharts(tabName) {{
  if (typeof Plotly === 'undefined') return;

  if (tabName === 'valuation' && !rendered.valuation) {{
    rendered.valuation = true;
    const vEntries = Object.entries(D.valuation.models || {{}});
    if (vEntries.length > 0 && document.getElementById('chart-valuation')) {{
      const labels = vEntries.map(e => e[0]);
      const vals = vEntries.map(e => e[1]);
      if (D.valuation.fair_mid) {{ labels.push('综合估值中枢'); vals.push(D.valuation.fair_mid); }}
      Plotly.newPlot('chart-valuation', [{{
        type: 'bar', orientation: 'h', y: labels, x: vals,
        text: vals.map(v => `${{v.toFixed(2)}} ${{D.currency}}`), textposition: 'outside',
        marker: {{color: labels.map(l => l === '综合估值中枢' ? '#1d4ed8' : '#93c5fd')}}
      }}], {{
        shapes: [{{type:'line', x0:D.valuation.current, x1:D.valuation.current, y0:-0.5, y1:labels.length-0.5, line:{{color:'#be123c', width:2.2, dash:'dash'}}}}],
        annotations: [{{x:D.valuation.current, y:labels.length-0.55, text:`现价 ${{D.valuation.current.toFixed(2)}}`, showarrow:true, arrowhead:2, ax:36, ay:-16, font:{{color:'#be123c', size:12}}}}],
        xaxis: {{title: `每股价值 (${{D.currency}})`, range: [0, Math.max(...vals, D.valuation.current) * 1.28]}},
        margin: {{t: 26, b: 42, l: 112, r: 24}}, paper_bgcolor: 'transparent', plot_bgcolor: 'transparent', font: fontCfg
      }}, cfg);
    }}
    if (D.val_history && document.getElementById('chart-val-hist')) {{
      const vh = D.val_history;
      Plotly.newPlot('chart-val-hist', [
        {{type:'scatter', mode:'lines', x:vh.dates, y:vh.pe, name:'PE-TTM', line:{{color:'#1d4ed8', width:2}}, fill:'tozeroy', fillcolor:'rgba(29,78,216,0.07)'}},
        {{type:'scatter', mode:'lines', x:vh.dates, y:vh.pb, name:'PB-MRQ', yaxis:'y2', line:{{color:'#7c3aed', width:1.7, dash:'dot'}}}}
      ], {{
        yaxis: {{title:'PE-TTM (倍)'}}, yaxis2: {{title:'PB-MRQ (倍)', overlaying:'y', side:'right'}},
        shapes: vh.pe_median ? [{{type:'line', xref:'paper', x0:0, x1:1, yref:'y', y0:vh.pe_median, y1:vh.pe_median, line:{{color:'#d97706', width:1.4, dash:'dash'}}}}] : [],
        legend: {{orientation:'h', y:1.12}}, margin: {{t:34, b:36, l:52, r:52}},
        paper_bgcolor:'transparent', plot_bgcolor:'transparent', font: fontCfg
      }}, cfg);
    }}
  }}

  if (tabName === 'technical' && !rendered.technical) {{
    rendered.technical = true;
    if (D.kline && D.kline.dates && D.kline.dates.length > 0 && document.getElementById('chart-kline')) {{
      const k = D.kline;
      const shapes = [], ann = [];
      if (D.stop_loss) {{
        shapes.push({{type:'line', xref:'paper', x0:0, x1:1, yref:'y', y0:D.stop_loss, y1:D.stop_loss, line:{{color:'#be123c', width:1.3, dash:'dash'}}}});
        ann.push({{xref:'paper', x:0.01, yref:'y', y:D.stop_loss, text:`止损 ${{D.stop_loss}}`, showarrow:false, font:{{size:11, color:'#be123c'}}, yshift:10, bgcolor:'rgba(255,255,255,0.88)'}});
      }}
      if (D.target_cons) {{
        shapes.push({{type:'line', xref:'paper', x0:0, x1:1, yref:'y', y0:D.target_cons, y1:D.target_cons, line:{{color:'#047857', width:1.3, dash:'dash'}}}});
        ann.push({{xref:'paper', x:0.01, yref:'y', y:D.target_cons, text:`目标 ${{D.target_cons}}`, showarrow:false, font:{{size:11, color:'#047857'}}, yshift:10, bgcolor:'rgba(255,255,255,0.88)'}});
      }}
      const traces = [
        {{type:'candlestick', x:k.dates, open:k.open, high:k.high, low:k.low, close:k.close, name:'日K线', increasing:{{line:{{color:'#dc2626'}}}}, decreasing:{{line:{{color:'#059669'}}}}, xaxis:'x', yaxis:'y'}},
        {{type:'scatter', mode:'lines', x:k.dates, y:k.ma5, name:'MA5', line:{{width:1.1, color:'#f59e0b'}}, xaxis:'x', yaxis:'y'}},
        {{type:'scatter', mode:'lines', x:k.dates, y:k.ma10 || [], name:'MA10', line:{{width:1.1, color:'#0ea5e9'}}, xaxis:'x', yaxis:'y'}},
        {{type:'scatter', mode:'lines', x:k.dates, y:k.ma20, name:'MA20', line:{{width:1.7, color:'#1d4ed8'}}, xaxis:'x', yaxis:'y'}},
        {{type:'scatter', mode:'lines', x:k.dates, y:k.ma60, name:'MA60', line:{{width:1.5, color:'#7c3aed'}}, xaxis:'x', yaxis:'y'}},
        {{type:'scatter', mode:'lines', x:k.dates, y:k.ma250 || [], name:'MA250(年线)', line:{{width:1.5, dash:'dashdot', color:'#be123c'}}, xaxis:'x', yaxis:'y'}},
        {{type:'scatter', mode:'lines', x:k.dates, y:k.boll_upper, name:'BOLL上轨', line:{{width:1, dash:'dot', color:'#94a3b8'}}, xaxis:'x', yaxis:'y'}},
        {{type:'scatter', mode:'lines', x:k.dates, y:k.boll_lower, name:'BOLL下轨', line:{{width:1, dash:'dot', color:'#94a3b8'}}, xaxis:'x', yaxis:'y'}},
        {{type:'bar', x:k.dates, y:k.volume, name:'成交量', marker:{{color:k.close.map((c,i)=>c>=k.open[i]?'rgba(220,38,38,0.45)':'rgba(5,150,105,0.45)')}}, xaxis:'x', yaxis:'y2', showlegend:false}},
        {{type:'bar', x:k.dates, y:k.macd_hist, name:'MACD柱', marker:{{color:k.macd_hist.map(v=>(v||0)>=0?'rgba(220,38,38,0.65)':'rgba(5,150,105,0.65)')}}, xaxis:'x', yaxis:'y3', showlegend:false}},
        {{type:'scatter', mode:'lines', x:k.dates, y:k.macd_dif, name:'DIF', line:{{width:1.3, color:'#1d4ed8'}}, xaxis:'x', yaxis:'y3', showlegend:false}},
        {{type:'scatter', mode:'lines', x:k.dates, y:k.macd_dea, name:'DEA', line:{{width:1.3, color:'#f59e0b'}}, xaxis:'x', yaxis:'y3', showlegend:false}}
      ];
      if (k.kdj_k && k.kdj_k.length) {{
        traces.push(
          {{type:'scatter', mode:'lines', x:k.dates, y:k.kdj_k, name:'KDJ-K', line:{{width:1.2, color:'#2563eb'}}, xaxis:'x', yaxis:'y4', showlegend:false}},
          {{type:'scatter', mode:'lines', x:k.dates, y:k.kdj_d, name:'KDJ-D', line:{{width:1.2, color:'#d97706'}}, xaxis:'x', yaxis:'y4', showlegend:false}},
          {{type:'scatter', mode:'lines', x:k.dates, y:k.kdj_j, name:'KDJ-J', line:{{width:1.1, dash:'dot', color:'#9333ea'}}, xaxis:'x', yaxis:'y4', showlegend:false}}
        );
      }} else if (k.rsi14 && k.rsi14.length) {{
        traces.push({{type:'scatter', mode:'lines', x:k.dates, y:k.rsi14, name:'RSI14', line:{{width:1.3, color:'#7c3aed'}}, xaxis:'x', yaxis:'y4', showlegend:false}});
      }}
      shapes.push(
        {{type:'line', xref:'paper', x0:0, x1:1, yref:'y4', y0:80, y1:80, line:{{color:'#fca5a5', width:1, dash:'dot'}}}},
        {{type:'line', xref:'paper', x0:0, x1:1, yref:'y4', y0:20, y1:20, line:{{color:'#86efac', width:1, dash:'dot'}}}}
      );
      Plotly.newPlot('chart-kline', traces, {{
        xaxis: {{type:'category', rangeslider:{{visible:false}}, nticks:10}},
        yaxis: {{domain:[0.45,1.0], title:`价格 (${{D.currency}})`, autorange:true}},
        yaxis2: {{domain:[0.31,0.42], title:'量'}},
        yaxis3: {{domain:[0.16,0.28], title:'MACD'}},
        yaxis4: {{domain:[0.0,0.13], title:'KDJ'}},
        shapes, annotations: ann,
        legend: {{orientation:'h', y:1.05}}, margin: {{t:34, b:30, l:58, r:16}},
        paper_bgcolor:'transparent', plot_bgcolor:'#fafbfd', font: fontCfg
      }}, cfg);
    }}
    if (D.chip && D.chip.price_bins && document.getElementById('chart-chip')) {{
      const cp = D.chip;
      Plotly.newPlot('chart-chip', [{{
        type:'bar', orientation:'h', y:cp.price_bins, x:cp.weights_pct,
        marker:{{color:cp.price_bins.map(p=>p<=D.price?'rgba(220,38,38,0.72)':'rgba(100,116,139,0.48)')}},
        hovertemplate:'价位: %{{y}}<br>筹码占比: %{{x:.2f}}%<extra></extra>'
      }}], {{
        xaxis:{{title:'筹码占比 (%)'}}, yaxis:{{title:`价格 (${{D.currency}})`}},
        shapes:[
          {{type:'line', xref:'paper', x0:0, x1:1, yref:'y', y0:D.price, y1:D.price, line:{{color:'#1d4ed8', width:2, dash:'dash'}}}},
          {{type:'line', xref:'paper', x0:0, x1:1, yref:'y', y0:cp.avg_cost, y1:cp.avg_cost, line:{{color:'#d97706', width:1.6, dash:'dot'}}}}
        ],
        annotations:[
          {{xref:'paper', x:0.98, xanchor:'right', yref:'y', y:D.price, text:`现价 ${{D.price.toFixed(2)}} (获利盘 ${{cp.winner_ratio_pct}}%)`, showarrow:false, font:{{size:11, color:'#1d4ed8'}}, bgcolor:'rgba(255,255,255,0.9)'}},
          {{xref:'paper', x:0.98, xanchor:'right', yref:'y', y:cp.avg_cost, text:`均成本 ${{cp.avg_cost}}`, showarrow:false, font:{{size:11, color:'#b45309'}}, yshift:-13, bgcolor:'rgba(255,255,255,0.9)'}}
        ],
        margin:{{t:20, b:40, l:56, r:16}}, paper_bgcolor:'transparent', plot_bgcolor:'#fafbfd', font: fontCfg
      }}, cfg);
    }}
  }}

  if (tabName === 'fundamental' && !rendered.fundamental) {{
    rendered.fundamental = true;
    if (document.getElementById('chart-radar')) {{
      Plotly.newPlot('chart-radar', [{{
        type:'scatterpolar',
        r:[...D.pillars.values, D.pillars.values[0]],
        theta:[...D.pillars.labels, D.pillars.labels[0]],
        fill:'toself', fillcolor:'rgba(29,78,216,0.14)', line:{{color:'#1d4ed8', width:2.4}}, marker:{{size:6, color:'#1d4ed8'}}
      }}], {{
        polar:{{radialaxis:{{visible:true, range:[0,100], tickfont:{{size:10}}}}}},
        margin:{{t:28, b:28, l:54, r:54}}, showlegend:false, paper_bgcolor:'transparent', font: fontCfg
      }}, cfg);
    }}
    if (document.getElementById('chart-masters')) {{
      const mColors = D.masters.scores.map(s => s >= 64 ? '#059669' : (s <= 42 ? '#be123c' : '#d97706'));
      Plotly.newPlot('chart-masters', [{{
        type:'bar', orientation:'h',
        y:[...D.masters.names].reverse(), x:[...D.masters.scores].reverse(),
        text:[...D.masters.scores].reverse().map((s,i)=>`${{s.toFixed(1)}} (${{[...D.masters.signals].reverse()[i]}})`),
        textposition:'outside', marker:{{color:[...mColors].reverse()}}
      }}], {{
        xaxis:{{range:[0,115], title:'评分 (0-100)'}},
        margin:{{t:18, b:40, l:112, r:26}}, paper_bgcolor:'transparent', plot_bgcolor:'transparent', font: fontCfg
      }}, cfg);
    }}
    if (D.financials.periods.length > 0 && document.getElementById('chart-financials')) {{
      Plotly.newPlot('chart-financials', [
        {{type:'bar', x:D.financials.periods, y:D.financials.revenue_yi, name:'营业收入(亿)', marker:{{color:'#bfdbfe'}}}},
        {{type:'bar', x:D.financials.periods, y:D.financials.profit_yi, name:'归母净利润(亿)', marker:{{color:'#1d4ed8'}}}},
        {{type:'scatter', mode:'lines+markers', x:D.financials.periods, y:D.financials.roe, name:'ROE (%)', yaxis:'y2', line:{{color:'#047857', width:2.4}}}},
        {{type:'scatter', mode:'lines+markers', x:D.financials.periods, y:D.financials.gross_margin, name:'毛利率 (%)', yaxis:'y2', line:{{color:'#d97706', width:1.8, dash:'dot'}}}}
      ], {{
        barmode:'group', yaxis:{{title:'金额（亿元）'}}, yaxis2:{{title:'比率（%）', overlaying:'y', side:'right'}},
        legend:{{orientation:'h', y:1.12}}, margin:{{t:36, b:38, l:56, r:54}},
        paper_bgcolor:'transparent', plot_bgcolor:'transparent', font: fontCfg
      }}, cfg);
    }}
  }}

  if (tabName === 'risk' && !rendered.risk) {{
    rendered.risk = true;
    if (D.equity_curve && D.equity_curve.dates && D.equity_curve.dates.length > 0 && document.getElementById('chart-equity')) {{
      Plotly.newPlot('chart-equity', [
        {{type:'scatter', mode:'lines', x:D.equity_curve.dates, y:D.equity_curve.stock_norm, name:D.stock_name, line:{{color:'#1d4ed8', width:2.4}}}},
        {{type:'scatter', mode:'lines', x:D.equity_curve.dates, y:D.equity_curve.bench_norm, name:D.benchmark_name, line:{{color:'#94a3b8', width:1.8, dash:'dot'}}}}
      ], {{
        yaxis:{{title:'归一化净值 (起点=100)'}},
        shapes:[{{type:'line', xref:'paper', x0:0, x1:1, yref:'y', y0:100, y1:100, line:{{color:'#cbd5e1', width:1}}}}],
        legend:{{orientation:'h', y:1.12}}, margin:{{t:34, b:36, l:54, r:16}},
        paper_bgcolor:'transparent', plot_bgcolor:'#fafbfd', font: fontCfg
      }}, cfg);
    }}
    if (D.monthly_returns && D.monthly_returns.length > 0 && document.getElementById('chart-monthly')) {{
      const years = [...new Set(D.monthly_returns.map(x => x.year))].sort();
      const months = ['1月','2月','3月','4月','5月','6月','7月','8月','9月','10月','11月','12月'];
      const z = years.map(yr => Array.from({{length:12}}, (_, m) => {{
        const hit = D.monthly_returns.find(x => x.year === yr && x.month === m + 1);
        return hit ? hit.ret_pct : null;
      }}));
      const txt = z.map(row => row.map(v => v === null ? '' : (v >= 0 ? `+${{v.toFixed(1)}}%` : `${{v.toFixed(1)}}%`)));
      Plotly.newPlot('chart-monthly', [{{
        type:'heatmap', x:months, y:years.map(String), z, text:txt, texttemplate:'%{{text}}',
        textfont:{{size:10.5}}, zmid:0, colorscale:[[0,'#16a34a'],[0.5,'#f8fafc'],[1,'#dc2626']],
        showscale:false, hovertemplate:'%{{y}}年%{{x}}: %{{text}}<extra></extra>'
      }}], {{
        margin:{{t:18, b:36, l:46, r:12}}, yaxis:{{autorange:'reversed'}},
        paper_bgcolor:'transparent', plot_bgcolor:'transparent', font: fontCfg
      }}, cfg);
    }}
  }}
}}

function activateTab(tabName) {{
  document.body.classList.remove('show-all');
  document.getElementById('btn-toggle-all').textContent = '展开全文';
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.toggle('active', b.dataset.tab === tabName));
  document.querySelectorAll('.tab-panel').forEach(p => p.classList.toggle('active', p.id === 'panel-' + tabName));
  requestAnimationFrame(() => {{
    renderTabCharts(tabName);
    document.querySelectorAll('#panel-' + tabName + ' .js-plotly-plot').forEach(el => Plotly.Plots.resize(el));
  }});
}}

document.querySelectorAll('.tab-btn').forEach(btn => {{
  btn.addEventListener('click', () => activateTab(btn.dataset.tab));
}});

document.getElementById('btn-toggle-all').addEventListener('click', () => {{
  const showingAll = document.body.classList.toggle('show-all');
  document.getElementById('btn-toggle-all').textContent = showingAll ? '恢复分栏' : '展开全文';
  if (showingAll) {{
    ['valuation', 'technical', 'fundamental', 'risk'].forEach(renderTabCharts);
    requestAnimationFrame(() => {{
      document.querySelectorAll('.js-plotly-plot').forEach(el => Plotly.Plots.resize(el));
    }});
  }}
}});

// 打印时自动渲染全部图表
window.addEventListener('beforeprint', () => {{
  ['valuation', 'technical', 'fundamental', 'risk'].forEach(renderTabCharts);
}});
(function() {{
  const h = (window.location.hash || '').replace('#', '');
  if (['overview', 'valuation', 'technical', 'fundamental', 'risk'].includes(h)) {{
    setTimeout(() => activateTab(h), 25);
  }}
}})();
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
    """渲染多股横向对比或同公司跨市场多地上市（A+H / 港+美）清晰双栏对比 HTML 看板。"""
    ranked = sorted(reports, key=lambda r: r.overall_score, reverse=True)
    links = report_links or {}
    fx = fx_to_cny or {"CNY": 1.0, "HKD": 0.90, "USD": 7.00}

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

            a_sh, h_sh, tot_sh = ra.quote.a_shares, ra.quote.h_shares, ra.quote.total_shares
            recon_html = ""
            if a_sh and h_sh and a_sh > 0 and h_sh > 0:
                weighted_cap = a_sh * ra.quote.price + h_sh * rh.quote.price * hk_rate
                sw_cap = (tot_sh or (a_sh + h_sh)) * ra.quote.price
                diff_cap = sw_cap - weighted_cap
                ttm_np = (sw_cap / ra.valuation.pe_ttm) if (ra.valuation.pe_ttm and ra.valuation.pe_ttm > 0) else ra.quote.net_income
                w_pe = (weighted_cap / ttm_np) if (ttm_np and ttm_np > 0) else None
                h_share_ratio = h_sh / (a_sh + h_sh) * 100.0
                recon_html = f"""
                <div class="card">
                  <div class="sec-head">
                    <h2 class="sec-title"><span class="sec-dot"></span>市值口径对账（三个数，回答三个不同的问题）</h2>
                    <span class="sec-sub num">实时汇率：1 HKD = {hk_rate:.4f} CNY</span>
                  </div>
                  <div class="table-wrap">
                    <table class="data-table">
                      <thead><tr><th>市值 / 估值口径</th><th>计算方法</th><th>测算结果</th><th>回答什么问题</th></tr></thead>
                      <tbody>
                        <tr><td>A股行情软件“总市值”</td><td class="num">{(a_sh+h_sh)/1e8:.2f} 亿总股本 × {ra.quote.price:.2f} CNY</td><td class="num"><strong>{sw_cap/1e8:,.0f} 亿 CNY</strong></td><td><span class="chip chip-bad">系统性偏高</span>（未扣 H股折价）</td></tr>
                        <tr style="background:#f3fbf7;"><td><strong>A+H 分部加权真实市值（市值2）</strong></td><td class="num">{a_sh/1e8:.2f} 亿A × {ra.quote.price:.2f} + {h_sh/1e8:.2f} 亿H × {rh.quote.price:.2f} × {hk_rate:.4f}</td><td class="num"><strong>{weighted_cap/1e8:,.0f} 亿 CNY</strong>（动态PE {_esc(_fn(w_pe, 'x', 1))}）</td><td><span class="chip chip-ok">公司整体值多少</span>（H股占 {h_share_ratio:.1f}%）</td></tr>
                        <tr><td>A股买入者视角（{_esc(ra.ticker.symbol)}）</td><td class="num">A股现价 {ra.quote.price:.2f} CNY</td><td class="num"><strong>PE {_esc(_fn(ra.valuation.pe_ttm, 'x', 1))}</strong> ｜ 股息 {_esc(_fn(a_div, '%'))}</td><td>买 A股这一笔贵不贵</td></tr>
                        <tr><td>H股买入者视角（{_esc(rh.ticker.symbol)}）</td><td class="num">H股现价 {rh.quote.price:.2f} HKD（折 {hk_cny:.2f} CNY）</td><td class="num"><strong>PE {_esc(_fn(rh.valuation.pe_ttm, 'x', 1))}</strong> ｜ 税后息 {_esc(_fn(h_div_net, '%'))}</td><td>买港股这一笔贵不贵</td></tr>
                      </tbody>
                    </table>
                  </div>
                  <div class="callout callout-green">
                    <strong>口径核心提示：</strong>行情软件的 {sw_cap/1e8:,.0f} 亿与加权真实市值 {weighted_cap/1e8:,.0f} 亿相差约 <strong>{diff_cap/1e8:,.0f} 亿</strong>，本质是 A/H 溢价所致（A股总市值与H股总市值均为全股本口径，不可直接相加）。
                  </div>
                </div>"""

            dd_shared = ra.deep_dive_notes or rh.deep_dive_notes or {}
            dual_html = (
                f'<div class="callout callout-warn"><strong>双条件建仓纪律：</strong>{_esc(dd_shared["dual_discipline"])}</div>'
                if dd_shared.get("dual_discipline")
                else ""
            )

            ah_card_html = f"""
            <div class="card">
              <div class="sec-head">
                <h2 class="sec-title"><span class="sec-dot"></span>A / H 跨市场核心指标速览</h2>
                <span class="sec-sub num">实时汇率：1 HKD = {hk_rate:.4f} CNY</span>
              </div>
              <div class="grid-5">
                <div class="kpi-tile">
                  <div class="kpi-k">A/H 溢价率</div>
                  <div class="kpi-v num" style="color:{'var(--red)' if ah_prem>=20 else 'var(--brand)'};">{ah_prem:+.1f}%</div>
                  <div class="kpi-s">H股较A股便宜约 {disc_pct:.1f}%</div>
                </div>
                <div class="kpi-tile">
                  <div class="kpi-k">A股现价 ({_esc(ra.ticker.symbol)})</div>
                  <div class="kpi-v num">{ra.quote.price:.2f} CNY</div>
                  <div class="kpi-s num">PE {_esc(_fn(ra.valuation.pe_ttm, 'x'))} ｜ 评分 {ra.overall_score:.1f}</div>
                </div>
                <div class="kpi-tile">
                  <div class="kpi-k">港股现价 ({_esc(rh.ticker.symbol)})</div>
                  <div class="kpi-v num">{rh.quote.price:.2f} HKD</div>
                  <div class="kpi-s num">折合 {hk_cny:.2f} CNY ｜ PE {_esc(_fn(rh.valuation.pe_ttm, 'x'))}</div>
                </div>
                <div class="kpi-tile">
                  <div class="kpi-k">A股股息率</div>
                  <div class="kpi-v num" style="color:var(--green);">{_esc(_fn(a_div, '%'))}</div>
                  <div class="kpi-s">持股满 1 年免红利税</div>
                </div>
                <div class="kpi-tile">
                  <div class="kpi-k">港股股息率 (税前 / 税后)</div>
                  <div class="kpi-v num" style="color:var(--green);">{_esc(_fn(h_div, '%'))}</div>
                  <div class="kpi-s num">港股通税后约 {_esc(_fn(h_div_net, '%'))}</div>
                </div>
              </div>
              <div class="callout callout-blue"><strong>跨市场优选结论：</strong>{_esc(verdict)}</div>
              {dual_html}
            </div>
            {recon_html}"""

    rows_html = ""
    for idx, r in enumerate(ranked, 1):
        th = _rating_theme(r.rating)
        href = links.get(f"{r.ticker.market}:{r.ticker.symbol}") or links.get(r.ticker.symbol)
        name_cell = f'<a href="{_esc(href)}" style="font-weight:700;color:var(--brand);text-decoration:none;">{_esc(r.ticker.name)} ({_esc(r.ticker.symbol)}) →</a>' if href else f"<strong>{_esc(r.ticker.name)}</strong> ({_esc(r.ticker.symbol)})"
        rows_html += f"""<tr>
          <td class="num"><strong>#{idx}</strong></td>
          <td>{name_cell}</td>
          <td><span class="chip">{_esc(r.ticker.market)}</span></td>
          <td class="num">{r.quote.price:.2f} {_esc(r.ticker.currency)}</td>
          <td class="num"><strong>{r.overall_score:.1f}</strong></td>
          <td><span class="chip" style="background:{th['bg']};color:{th['fg']};">{_esc(r.rating)}</span></td>
          <td class="num">{r.fundamental.score:.0f} / {r.valuation.score:.0f} / {r.technical.score:.0f}</td>
          <td class="num">{_esc(_fn(r.fundamental.roe_pct, '%', 1))}</td>
          <td class="num">{_esc(_fn(r.valuation.pe_ttm, 'x', 1))}</td>
          <td class="num">{_esc(_fn(r.valuation.dividend_yield_pct, '%', 2))}</td>
          <td class="num">{_esc(_fn(r.valuation.upside_pct, '%', 1, True))}</td>
          <td>{_esc(r.action_plan.action_label)}</td>
        </tr>"""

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
<div class="wrap">
  <header class="header-card">
    <div class="eyebrow"><span class="chip chip-blue">跨市场横向对比</span><span class="chip">共 {len(ranked)} 个上市标的</span></div>
    <h1 class="stock-h1">{_esc(page_title)}</h1>
    <div class="head-foot">
      <span>生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ｜ 点击下方标的名称可直达各自单股深度交互研报</span>
    </div>
  </header>

  {ah_card_html}

  <div class="card">
    <div class="sec-head">
      <h2 class="sec-title"><span class="sec-dot"></span>综合量化排名总览</h2>
      <span class="sec-sub">基本面 / 估值 / 技术面 并列对比</span>
    </div>
    <div class="table-wrap">
      <table class="data-table">
        <thead>
          <tr><th>排名</th><th>标的（点击查看详情）</th><th>市场</th><th>最新价</th><th>综合分</th><th>评级</th><th>基/估/技</th><th>ROE</th><th>PE-TTM</th><th>股息率</th><th>估值空间</th><th>建议策略</th></tr>
        </thead>
        <tbody>{rows_html}</tbody>
      </table>
    </div>
  </div>

  <div class="grid-2">
    <div class="card">
      <div class="sec-head">
        <h2 class="sec-title"><span class="sec-dot"></span>基本面质量 × 估值性价比 四象限</h2>
        <span class="sec-sub">右上角 = 好公司 + 好价格</span>
      </div>
      <div id="cmp-quad" class="chart-box"></div>
    </div>
    <div class="card">
      <div class="sec-head">
        <h2 class="sec-title"><span class="sec-dot"></span>分项量化得分对比</h2>
        <span class="sec-sub">四维横向强弱一眼分明</span>
      </div>
      <div id="cmp-bars" class="chart-box"></div>
    </div>
  </div>

  <footer class="footer">免责声明：本对比看板基于公开市场数据自动生成，仅供投资研究对比参考，不构成任何证券买卖要约。</footer>
</div>
<script>
const C = {json.dumps(payload, ensure_ascii=False)};
const cfg = {{responsive: true, displaylogo: false}};
const fontCfg = {{family: 'PingFang SC, Microsoft YaHei, sans-serif', size: 12}};

Plotly.newPlot('cmp-quad', [{{
  type:'scatter', mode:'markers+text', x:C.val, y:C.fund, text:C.names, textposition:'top center',
  marker:{{size:C.overall.map(v=>Math.max(15,v*0.4)), color:C.overall, colorscale:'Viridis', showscale:true, colorbar:{{title:'综合分'}}}}
}}], {{
  xaxis:{{title:'估值性价比得分 →（越右越低估）', range:[0,102]}},
  yaxis:{{title:'基本面质量得分 →（越上越优质）', range:[0,102]}},
  shapes:[
    {{type:'line', x0:55, x1:55, y0:0, y1:102, line:{{color:'#cbd5e1', dash:'dot'}}}},
    {{type:'line', x0:0, x1:102, y0:55, y1:55, line:{{color:'#cbd5e1', dash:'dot'}}}}
  ],
  annotations:[
    {{x:82, y:96, text:'黄金击球区（质优价廉）', showarrow:false, font:{{color:'#047857', size:11.5}}}},
    {{x:24, y:96, text:'好公司但偏贵', showarrow:false, font:{{color:'#b45309', size:11.5}}}}
  ],
  margin:{{t:20, b:46, l:54, r:20}}, paper_bgcolor:'transparent', plot_bgcolor:'#fafbfd', font:fontCfg
}}, cfg);

Plotly.newPlot('cmp-bars', [
  {{type:'bar', name:'基本面', x:C.names, y:C.fund, marker:{{color:'#1d4ed8'}}}},
  {{type:'bar', name:'估值', x:C.names, y:C.val, marker:{{color:'#059669'}}}},
  {{type:'bar', name:'技术面', x:C.names, y:C.tech, marker:{{color:'#d97706'}}}},
  {{type:'bar', name:'财务安全', x:C.names, y:C.health, marker:{{color:'#7c3aed'}}}}
], {{
  barmode:'group', yaxis:{{range:[0,102], title:'得分'}}, legend:{{orientation:'h', y:1.12}},
  margin:{{t:36, b:56, l:46, r:16}}, paper_bgcolor:'transparent', plot_bgcolor:'transparent', font:fontCfg
}}, cfg);
</script>
</body>
</html>"""
