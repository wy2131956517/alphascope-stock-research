"""单股「怎么操作收益最大」回测页面（stock_opt.html）。

数据来自 stock_research/strategies/per_stock_opt.py：
  - 走步（walk-forward）样本外检验：每折用前 500 交易日选最优规则/参数，在随后 250 交易日做样本外检验；
  - 全样本历史最优：同一套候选规则在全历史上拟合，用于回答“这只股历史上怎么操作收益最大”（含前视，仅规则参考）；
  - 可信度分级 A/B/C：历史长度、近 60 日日均成交额、近 3 年 ST/停牌、走步折数；
  - 做T增强估算单独列出，不计入主收益。
页面前端支持按可信度筛选、搜索、排序、仅看跑赢买入持有，并展开每只股票的逐折明细与样本外净值曲线。
"""

from __future__ import annotations

import json
from html import escape as _esc
from statistics import median
from typing import Any, Dict, List

from .capital_site import _EXTRA_CSS
from .sector_site import _header, _page

_SO_CSS = """
.so-kpis{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px;margin:14px 0 10px;}
@media(max-width:980px){.so-kpis{grid-template-columns:repeat(2,minmax(0,1fr));}}
@media(max-width:560px){.so-kpis{grid-template-columns:1fr;}}
.so-kpi{background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:10px 12px;box-shadow:0 1px 2px rgba(15,23,42,.04);}
.so-kpi .k{font-size:11.5px;color:#64748b;}
.so-kpi .v{font-size:20px;font-weight:800;color:#0f172a;margin-top:3px;}
.so-kpi .s{font-size:11px;color:#94a3b8;margin-top:2px;line-height:1.45;}
.so-toolbar{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:12px 0 10px;}
.so-toolbar input[type=search]{flex:0 1 340px;min-width:210px;box-sizing:border-box;border:1px solid #cbd5e1;border-radius:10px;padding:8px 11px;font-size:13px;font-family:inherit;color:#0f172a;background:#fff;}
.so-toolbar input[type=search]:focus{outline:2px solid #93c5fd;border-color:#3b82f6;}
.so-toolbar select{border:1px solid #cbd5e1;border-radius:10px;padding:8px 10px;font-size:12.5px;font-family:inherit;color:#0f172a;background:#fff;}
.so-toolbar label{font-size:12.5px;color:#475569;display:inline-flex;align-items:center;gap:5px;user-select:none;}
.so-tiers{display:flex;gap:6px;flex-wrap:wrap;}
.so-tier-btn{font-size:12px;font-weight:700;padding:6px 12px;border-radius:999px;border:1px solid #cbd5e1;background:#fff;color:#334155;cursor:pointer;font-family:inherit;}
.so-tier-btn:hover{background:#f1f5f9;}
.so-tier-btn.on{background:#0f766e;border-color:#0f766e;color:#fff;}
.so-tier-btn.a{color:#166534;border-color:#86efac;background:#f0fdf4;}
.so-tier-btn.a.on{background:#166534;border-color:#166534;color:#fff;}
.so-tier-btn.b{color:#92400e;border-color:#fcd34d;background:#fffbeb;}
.so-tier-btn.b.on{background:#b45309;border-color:#b45309;color:#fff;}
.so-tier-btn.c{color:#475569;border-color:#cbd5e1;background:#f8fafc;}
.so-tier-btn.c.on{background:#475569;border-color:#475569;color:#fff;}
.so-badge{display:inline-block;font-size:10.5px;font-weight:800;padding:2px 8px;border-radius:999px;white-space:nowrap;line-height:1.6;}
.so-badge.a{background:#dcfce7;color:#166534;}
.so-badge.b{background:#fef3c7;color:#92400e;}
.so-badge.c{background:#e2e8f0;color:#475569;}
.so-verdict{display:inline-block;font-size:10.5px;font-weight:800;padding:2px 8px;border-radius:999px;white-space:normal;line-height:1.55;margin-top:4px;}
.so-verdict.good{background:#dcfce7;color:#166534;}
.so-verdict.ok{background:#fef3c7;color:#92400e;}
.so-verdict.weak{background:#fee2e2;color:#991b1b;}
.so-act{display:inline-block;font-size:11px;font-weight:800;padding:2px 8px;border-radius:6px;white-space:nowrap;}
.so-act.hold{background:#dcfce7;color:#166534;}
.so-act.wait{background:#f1f5f9;color:#475569;}
.so-sub{font-size:11px;color:#64748b;line-height:1.5;margin-top:2px;}
.so-num{font-weight:800;font-size:13.5px;white-space:nowrap;}
.so-num.up{color:#dc2626;}
.so-num.down{color:#16a34a;}
.so-num.mut{color:#475569;}
.so-row{cursor:pointer;}
.so-row:hover{background:#f8fafc;}
.so-row.on{background:#eff6ff;}
.so-open{display:inline-block;font-size:11.5px;font-weight:800;color:#1d4ed8;background:#eff6ff;border:1px solid #bfdbfe;border-radius:999px;padding:3px 10px;white-space:nowrap;}
.so-links a{display:inline-block;font-size:11px;font-weight:700;color:#0f766e;background:#ecfdf5;border:1px solid #a7f3d0;border-radius:999px;padding:2px 8px;text-decoration:none;margin:2px 4px 0 0;white-space:nowrap;}
.so-links a:hover{background:#d1fae5;}
.so-detail{margin-top:14px;}
.so-hint{font-size:12.5px;color:#94a3b8;border:1px dashed #cbd5e1;border-radius:12px;padding:14px;background:#f8fafc;}
.so-panel{background:#fff;border:1px solid #dbeafe;border-radius:14px;padding:14px 16px;box-shadow:0 1px 3px rgba(15,23,42,.05);}
.so-panel h3{margin:0 0 4px;font-size:16px;color:#0f172a;}
.so-panel .meta{font-size:12px;color:#64748b;line-height:1.7;}
.so-dgrid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:12px;}
@media(max-width:900px){.so-dgrid{grid-template-columns:1fr;}}
.so-box{border:1px solid #e2e8f0;border-radius:12px;padding:11px 12px;background:#fbfdff;}
.so-box h4{margin:0 0 6px;font-size:13.5px;color:#0f172a;display:flex;align-items:center;gap:6px;flex-wrap:wrap;}
.so-box .tag{font-size:10px;font-weight:700;padding:1px 6px;border-radius:999px;background:#eef2f8;color:#64748b;}
.so-box .tag.warn{background:#fff7ed;color:#9a3412;}
.so-metrics{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:6px;margin:8px 0;}
@media(max-width:560px){.so-metrics{grid-template-columns:repeat(2,minmax(0,1fr));}}
.so-metric{background:#fff;border:1px solid #eef2f7;border-radius:9px;padding:6px 8px;}
.so-metric .k{font-size:10.5px;color:#64748b;}
.so-metric .v{font-size:14px;font-weight:800;color:#0f172a;margin-top:1px;}
.so-metric .v.up{color:#dc2626;}
.so-metric .v.down{color:#16a34a;}
.so-sig{font-size:12.5px;color:#334155;line-height:1.65;background:#f8fafc;border:1px solid #e2e8f0;border-radius:9px;padding:7px 9px;margin-top:4px;}
.so-sig b{color:#0f172a;}
.so-chart{margin-top:12px;background:#0f172a;border-radius:12px;padding:10px 12px;}
.so-chart .t{font-size:11.5px;color:#cbd5e1;margin-bottom:4px;}
.so-chart svg{width:100%;height:auto;display:block;}
.so-fold-scroll{overflow-x:auto;margin-top:8px;}
.so-fold{width:100%;border-collapse:collapse;font-size:11.5px;min-width:760px;}
.so-fold th{background:#f1f5f9;color:#475569;text-align:left;padding:6px 7px;border-bottom:1px solid #cbd5e1;white-space:nowrap;font-weight:700;}
.so-fold td{padding:6px 7px;border-bottom:1px solid #eef2f7;color:#334155;white-space:nowrap;}
.so-fold tr:last-child td{border-bottom:none;}
.so-empty{padding:18px;color:#b45309;font-size:13px;}
.so-foot-note{font-size:11.5px;color:#94a3b8;line-height:1.6;margin-top:6px;}
"""

_SO_JS = r"""
const SO = __SO__;
const TIER_LABEL = {A: '高可信 · 优先', B: '中等可信', C: '低可信 · 仅参考'};
const RULE_LABEL = {ma: '均线趋势', breakout: '突破跟踪', pullback: '回踩低吸', buy_hold: '买入持有'};
const esc = function (s) {
  return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
};
const pct = function (x, nd) {
  if (x == null || !isFinite(x)) return '—';
  const v = Number(x).toFixed(nd == null ? 1 : nd);
  return (x > 0 ? '+' : '') + v + '%';
};
const num = function (x, nd) {
  if (x == null || !isFinite(x)) return '—';
  return Number(x).toFixed(nd == null ? 1 : nd);
};
const clsBy = function (x) { return x == null ? 'mut' : (x > 0 ? 'up' : (x < 0 ? 'down' : 'mut')); };
const paramsText = function (rule, p) {
  p = p || {};
  if (rule === 'ma') return 'MA' + p.fast + ' / MA' + p.slow;
  if (rule === 'breakout') return '收盘突破 ' + p.lookback + ' 日高点买入 · 回撤 ' + Math.round((p.trailing || 0) * 100) + '% 跟踪卖出';
  if (rule === 'pullback') return p.lookback + ' 日高点回撤 ' + Math.round((p.drop || 0) * 100) + '% 买入 · 止损 ' + Math.round((p.stop || 0) * 100) + '%';
  if (rule === 'buy_hold') return '买入并持有（不择时）';
  return JSON.stringify(p);
};
const ruleName = function (r) { return (r && r.rule_name) || RULE_LABEL[r && r.rule] || '—'; };
const tierBadge = function (t) { const k = (t || 'C').toUpperCase(); return '<span class="so-badge ' + k.toLowerCase() + '">' + k + ' · ' + esc(TIER_LABEL[k] || '') + '</span>'; };
const verdictBadge = function (v) { v = v || {}; return '<span class="so-verdict ' + esc(v.level || 'weak') + '">' + esc(v.text || '') + '</span>'; };
const state = { tier: (SO.summary && SO.summary.a > 0) ? 'A' : 'all', q: '', sort: 'default', beat: false, open: null };

function filtered() {
  const q = state.q.trim().toLowerCase();
  let arr = SO.items.map(function (r, i) { return { r: r, i: i }; }).filter(function (o) {
    const r = o.r;
    const tier = (r.trust && r.trust.tier) || 'C';
    if (state.tier !== 'all' && tier !== state.tier) return false;
    if (state.beat && !((r.oos && r.oos.excess_ann_pct) > 0)) return false;
    if (q) {
      const hay = [r.symbol, r.name, r.sector_name, r.rating, tier, ruleName(r.full_best), ruleName(r.best)].join(' ').toLowerCase();
      if (hay.indexOf(q) < 0) return false;
    }
    return true;
  });
  const tierRank = {A: 0, B: 1, C: 2};
  const sorters = {
    default: function (a, b) { const ra = tierRank[(a.r.trust && a.r.trust.tier) || 'C'] || 9, rb = tierRank[(b.r.trust && b.r.trust.tier) || 'C'] || 9; return ra - rb || ((b.r.oos && b.r.oos.ann_pct) || -999) - ((a.r.oos && a.r.oos.ann_pct) || -999); },
    oos_ann: function (a, b) { return ((b.r.oos && b.r.oos.ann_pct) || -999) - ((a.r.oos && a.r.oos.ann_pct) || -999); },
    excess: function (a, b) { return ((b.r.oos && b.r.oos.excess_ann_pct) || -999) - ((a.r.oos && a.r.oos.excess_ann_pct) || -999); },
    mdd: function (a, b) { return ((a.r.oos && a.r.oos.max_drawdown_pct) || -999) - ((b.r.oos && b.r.oos.max_drawdown_pct) || -999); },
    stability: function (a, b) { return ((b.r.oos && b.r.oos.stability_pct) || 0) - ((a.r.oos && a.r.oos.stability_pct) || 0); },
    full_ann: function (a, b) { return ((b.r.full_best && b.r.full_best.ann_pct) || -999) - ((a.r.full_best && a.r.full_best.ann_pct) || -999); },
    years: function (a, b) { return ((b.r.data && b.r.data.years) || 0) - ((a.r.data && a.r.data.years) || 0); },
    symbol: function (a, b) { return String(a.r.symbol).localeCompare(String(b.r.symbol)); }
  };
  arr.sort(sorters[state.sort] || sorters.default);
  return arr;
}

function renderTable() {
  const arr = filtered();
  const tbody = document.getElementById('so-tbody');
  const cnt = document.getElementById('so-count');
  if (cnt) cnt.textContent = '显示 ' + arr.length + ' / ' + SO.items.length + ' 只';
  if (!arr.length) {
    tbody.innerHTML = '<tr><td colspan="6"><div class="so-empty">没有符合筛选条件的股票。可以清空搜索或切换到「全部」。</div></td></tr>';
    return;
  }
  tbody.innerHTML = arr.map(function (o) {
    const r = o.r, d = r.data || {}, t = r.trust || {}, oos = r.oos || {}, fb = r.full_best || {}, best = r.best || {}, tier = (t.tier || 'C');
    const oosCls = clsBy(oos.ann_pct);
    const bhCls = clsBy(oos.excess_ann_pct);
    const bhTxt = (oos.buyhold_ann_pct == null) ? '—' : pct(oos.buyhold_ann_pct, 1);
    const actCls = best.holding ? 'hold' : 'wait';
    return '<tr class="so-row' + (state.open === o.i ? ' on' : '') + '" data-idx="' + o.i + '">' +
      '<td><div class="so-num" style="font-size:13px;">' + esc(r.name) + ' <span style="font-weight:600;color:#64748b;font-size:11.5px;">' + esc(r.symbol) + '</span></div>' +
        '<div class="so-sub">' + esc(r.sector_name || '') + (r.rating ? ' · ' + esc(r.rating) : '') + (r.overall_score != null ? ' · 综合 ' + esc(r.overall_score) : '') + '</div>' +
        '<div class="so-links"><a href="' + esc(r.report_href || '#') + '" onclick="event.stopPropagation()">研报</a><a href="stock_calc.html?symbol=' + esc(r.symbol) + '" onclick="event.stopPropagation()">建仓做T</a></div></td>' +
      '<td>' + tierBadge(tier) + '<div class="so-sub">' + esc((d.years != null ? d.years : '—') + ' 年 · 日均 ' + (d.avg_amount_60_yi != null ? d.avg_amount_60_yi : '—') + ' 亿') + '</div><div class="so-sub">走步 ' + esc(d.folds != null ? d.folds : '—') + ' 折 · 近3年ST ' + esc(d.st_recent != null ? d.st_recent : '—') + ' 天</div></td>' +
      '<td><div class="so-num ' + oosCls + '">年化 ' + pct(oos.ann_pct, 1) + '</div>' +
        '<div class="so-sub">累计 ' + pct(oos.total_return_pct, 1) + ' · 最大回撤 ' + num(oos.max_drawdown_pct, 1) + '%</div>' +
        '<div class="so-sub">交易 ' + esc(oos.trades != null ? oos.trades : '—') + ' 笔' + (oos.win_rate_pct != null ? ' · 胜率 ' + esc(oos.win_rate_pct) + '%' : '') + '</div>' +
        '<div class="so-sub">买入持有年化 ' + bhTxt + ' · 超额 <b class="' + bhCls + '">' + pct(oos.excess_ann_pct, 1) + '</b></div>' +
        '<div class="so-sub">策略稳定 ' + esc(oos.stability_pct != null ? oos.stability_pct : '—') + '% · 过拟合差 ' + num(oos.overfit_gap_pct, 1) + 'pp</div>' +
        verdictBadge(r.verdict) + '</td>' +
      '<td><div class="so-num" style="font-size:12.5px;">' + esc(ruleName(fb)) + '</div>' +
        '<div class="so-sub">' + esc(paramsText(fb.rule, fb.params)) + '</div>' +
        '<div class="so-sub">历史年化 <b>' + pct(fb.ann_pct, 1) + '</b> · 累计 ' + pct(fb.total_return_pct, 1) + '</div>' +
        '<div class="so-sub">最大回撤 ' + num(fb.max_drawdown_pct, 1) + '% · ' + esc(fb.trades != null ? fb.trades : '—') + ' 笔' + (fb.win_rate_pct != null ? ' · 胜率 ' + esc(fb.win_rate_pct) + '%' : '') + '</div></td>' +
      '<td><span class="so-act ' + actCls + '">' + esc(best.current_signal || '—') + '</span>' +
        '<div class="so-sub">走步规则：' + esc(ruleName(best)) + ' · ' + esc(paramsText(best.rule, best.params)) + '</div>' +
        '<div class="so-sub">' + esc(best.signal_text || '') + '</div></td>' +
      '<td><span class="so-open">展开 ›</span></td></tr>';
  }).join('');
}

function metric(k, v, cls) {
  return '<div class="so-metric"><div class="k">' + esc(k) + '</div><div class="v ' + (cls || '') + '">' + v + '</div></div>';
}

function curveSvg(curve, oos) {
  if (!curve || curve.length < 2) return '';
  const w = 640, h = 150, pad = 10;
  let lo = 1, hi = 1;
  curve.forEach(function (v) { if (v < lo) lo = v; if (v > hi) hi = v; });
  const span = (hi - lo) || 1;
  const pts = curve.map(function (v, i) {
    const x = pad + (w - 2 * pad) * i / (curve.length - 1);
    const y = h - pad - (h - 2 * pad) * (v - lo) / span;
    return x.toFixed(1) + ',' + y.toFixed(1);
  }).join(' ');
  const y1 = (h - pad - (h - 2 * pad) * (1 - lo) / span).toFixed(1);
  const last = curve[curve.length - 1];
  const color = last >= 1 ? '#34d399' : '#f87171';
  return '<div class="so-chart"><div class="t">走步样本外净值曲线（起点=1，按每折开始重置持仓并连乘；区间 ' + esc((oos && oos.start) || '') + ' → ' + esc((oos && oos.end) || '') + '）</div>' +
    '<svg viewBox="0 0 ' + w + ' ' + (h + 20) + '" preserveAspectRatio="none">' +
    '<line x1="' + pad + '" y1="' + y1 + '" x2="' + (w - pad) + '" y2="' + y1 + '" stroke="#475569" stroke-width="1" stroke-dasharray="4 4"/>' +
    '<polyline fill="none" stroke="' + color + '" stroke-width="2" points="' + pts + '"/>' +
    '<text x="' + pad + '" y="' + (h + 13) + '" fill="#94a3b8" font-size="11">1.00 基准线</text>' +
    '<text x="' + (w - pad) + '" y="' + (h + 13) + '" fill="' + color + '" font-size="11" text-anchor="end">期末 ' + last.toFixed(2) + '</text>' +
    '</svg></div>';
}

function renderDetail(idx) {
  const el = document.getElementById('so-detail');
  const r = SO.items[idx];
  if (!r) { el.innerHTML = '<div class="so-hint">点任意一行「展开」查看这只股票的走步每一折、全样本规则与做T估算。</div>'; return; }
  const d = r.data || {}, t = r.trust || {}, oos = r.oos || {}, fb = r.full_best || {}, best = r.best || {}, tv = r.t_overlay || {};
  const folds = r.folds || [];
  const reasons = (t.reasons || []).map(function (x) { return '<span>' + esc(x) + '</span>'; }).join(' · ');
  const foldRows = folds.map(function (f, i) {
    return '<tr><td>' + (i + 1) + '</td><td>' + esc(f.train_start || '') + ' → ' + esc(f.train_end || '') + '</td><td>' + esc(f.test_start || '') + ' → ' + esc(f.test_end || '') + '</td>' +
      '<td><b>' + esc(f.rule_name || RULE_LABEL[f.rule] || f.rule) + '</b><div class="so-sub">' + esc(paramsText(f.rule, f.params)) + '</div></td>' +
      '<td>' + pct(f.train_ann_pct, 1) + '</td><td class="' + clsBy(f.test_return_pct) + '"><b>' + pct(f.test_return_pct, 1) + '</b></td><td>' + pct(f.test_ann_pct, 1) + '</td>' +
      '<td>' + num(f.test_mdd_pct, 1) + '%</td><td>' + esc(f.test_trades != null ? f.test_trades : '—') + '</td><td>' + (f.test_win_rate_pct != null ? esc(f.test_win_rate_pct) + '%' : '—') + '</td>' +
      '<td>' + pct(f.bh_test_return_pct, 1) + '</td></tr>';
  }).join('');
  const oosMetrics =
    metric('样本外年化', pct(oos.ann_pct, 1), clsBy(oos.ann_pct)) +
    metric('样本外累计', pct(oos.total_return_pct, 1), clsBy(oos.total_return_pct)) +
    metric('最大回撤', num(oos.max_drawdown_pct, 1) + '%', 'down') +
    metric('交易 / 胜率', esc(oos.trades != null ? oos.trades : '—') + ' 笔' + (oos.win_rate_pct != null ? ' / ' + esc(oos.win_rate_pct) + '%' : '')) +
    metric('同期买入持有年化', oos.buyhold_ann_pct == null ? '—' : pct(oos.buyhold_ann_pct, 1), clsBy(oos.buyhold_ann_pct)) +
    metric('超额年化', pct(oos.excess_ann_pct, 1), clsBy(oos.excess_ann_pct)) +
    metric('样本内平均年化', pct(oos.in_sample_mean_ann_pct, 1)) +
    metric('过拟合差（内−外）', num(oos.overfit_gap_pct, 1) + 'pp') +
    metric('策略稳定度', esc(oos.stability_pct != null ? oos.stability_pct : '—') + '%') +
    metric('测试区间 / 折数', esc((oos.start || '') + ' → ' + (oos.end || '')) + ' · ' + esc(oos.folds != null ? oos.folds : '—') + ' 折');
  const fbMetrics =
    metric('历史年化（含前视）', pct(fb.ann_pct, 1), clsBy(fb.ann_pct)) +
    metric('历史累计', pct(fb.total_return_pct, 1), clsBy(fb.total_return_pct)) +
    metric('最大回撤', num(fb.max_drawdown_pct, 1) + '%', 'down') +
    metric('交易 / 胜率', esc(fb.trades != null ? fb.trades : '—') + ' 笔' + (fb.win_rate_pct != null ? ' / ' + esc(fb.win_rate_pct) + '%' : '')) +
    metric('区间', esc((fb.start || '') + ' → ' + (fb.end || ''))) +
    metric('当前信号（全样本规则）', esc(fb.current_signal || '—'));
  const tBlock = (tv.est_annual_pct == null)
    ? '<div class="so-sub">该股做T样本不足。</div>'
    : '做T步长 <b>' + esc(tv.k) + '×ATR14</b> · 近 3 年日线双向触格估算 ' + esc(tv.both_pct) + '% 的交易日（约 ' + esc(tv.both_per_month) + ' 次/月）· 按 10% 仓位、50% 执行率估算增强约 <b>' + pct(tv.est_annual_pct, 1) + '/年</b>（未计入主策略收益，也非可实现承诺）。';
  el.innerHTML = '<div class="so-panel">' +
    '<h3>' + esc(r.name) + ' <span style="font-size:12px;color:#64748b;font-weight:600;">' + esc(r.symbol) + ' · ' + esc(r.sector_name || '') + '</span> ' + tierBadge((t.tier || 'C')) + '</h3>' +
    '<div class="meta">最新应收盘 <b>' + num(r.latest_price, 2) + '</b>（' + esc(r.latest_date || '') + '）· 可信理由：' + reasons + '</div>' +
    '<div style="margin-top:6px;">' + verdictBadge(r.verdict) + '</div>' +
    '<div class="so-dgrid">' +
      '<div class="so-box"><h4>🧪 走步样本外检验（更可信）<span class="tag">滚动 500 日选参 → 250 日测试</span></h4>' +
        '<div class="so-sub">最后一折选中：<b>' + esc(ruleName(best)) + '</b> · ' + esc(paramsText(best.rule, best.params)) + '</div>' +
        '<div class="so-metrics">' + oosMetrics + '</div>' +
        '<div class="so-sig"><b>当前信号（走步规则）：</b><span class="so-act ' + (best.holding ? 'hold' : 'wait') + '">' + esc(best.current_signal || '—') + '</span> ' + esc(best.signal_text || '') + (best.trigger_price != null ? '（触发价 ' + num(best.trigger_price, 2) + '）' : '') + '</div>' +
        '<div class="so-sub">稳定度=各折选中同一策略族的占比；过拟合差=样本内平均年化−样本外年化，越小越稳。</div></div>' +
      '<div class="so-box"><h4>📈 全样本历史最优操作<span class="tag warn">含前视 · 只作规则参考</span></h4>' +
        '<div class="so-sub">历史拟合选中：<b>' + esc(ruleName(fb)) + '</b> · ' + esc(paramsText(fb.rule, fb.params)) + '</div>' +
        '<div class="so-metrics">' + fbMetrics + '</div>' +
        '<div class="so-sig"><b>当前信号（全样本规则）：</b>' + esc(fb.signal_text || '') + (fb.trigger_price != null ? '（触发价 ' + num(fb.trigger_price, 2) + '）' : '') + '</div>' +
        '<div class="so-sub">全样本最优是在整段历史上挑出来的“事后最好”，通常高估未来收益；是否可信要看左边走步样本外。</div></div>' +
    '</div>' +
    curveSvg(r.curve, oos) +
    '<div class="so-box" style="margin-top:12px;"><h4>📊 逐折走步明细</h4><div class="so-fold-scroll"><table class="so-fold"><thead><tr><th>折</th><th>训练区间</th><th>测试区间</th><th>训练选中的规则</th><th>训练年化</th><th>测试收益</th><th>测试年化</th><th>测试回撤</th><th>交易</th><th>胜率</th><th>同期买入持有</th></tr></thead><tbody>' + foldRows + '</tbody></table></div></div>' +
    '<div class="so-box" style="margin-top:12px;"><h4>🔁 做T增强估算<span class="tag">单独估算 · 不计入主收益</span></h4><div class="so-sig">' + tBlock + '</div>' +
      '<div class="so-foot-note">日线无法判断当天先跌后涨还是先涨后跌，双向触格次数是机会上限；做T需用底仓（A 股 T+1），且实际成交价与滑点会显著影响结果。</div></div>' +
    '<div class="so-links" style="margin-top:10px;"><a href="' + esc(r.report_href || '#') + '">打开最新研报 ›</a><a href="stock_calc.html?symbol=' + esc(r.symbol) + '">单股建仓/做T计算 ›</a></div>' +
    '<div class="so-sub" style="margin-top:8px;">数据区间 ' + esc((d.start || '') + ' → ' + (d.end || '')) + '（' + esc(d.n != null ? d.n : '—') + ' 个有效交易日；原始 ' + esc(d.raw_n != null ? d.raw_n : '—') + ' 行，已剔除停牌/无效行）· 前复权（baostock）· 双边成本 ' + esc((SO.assumptions || {}).cost_round_trip_pct) + '%。</div>' +
    '</div>';
}

document.getElementById('so-tbody').addEventListener('click', function (ev) {
  const tr = ev.target.closest('tr[data-idx]');
  if (!tr) return;
  const idx = parseInt(tr.getAttribute('data-idx'), 10);
  if (state.open === idx) { state.open = null; renderDetail(null); } else { state.open = idx; renderDetail(idx); }
  renderTable();
});
document.querySelectorAll('.so-tier-btn').forEach(function (b) {
  b.addEventListener('click', function () {
    state.tier = b.getAttribute('data-tier');
    document.querySelectorAll('.so-tier-btn').forEach(function (x) { x.classList.toggle('on', x === b); });
    renderTable();
  });
});
var qEl = document.getElementById('so-search');
if (qEl) qEl.addEventListener('input', function () { state.q = qEl.value; renderTable(); });
var sortEl = document.getElementById('so-sort');
if (sortEl) sortEl.addEventListener('change', function () { state.sort = sortEl.value; renderTable(); });
var beatEl = document.getElementById('so-beat');
if (beatEl) beatEl.addEventListener('change', function () { state.beat = beatEl.checked; renderTable(); });
document.querySelectorAll('.so-tier-btn').forEach(function (x) { x.classList.toggle('on', x.getAttribute('data-tier') === state.tier); });
renderTable();
if (SO.items.length) renderDetail(null);
"""


def _downsample(seq: List[float], max_points: int = 64) -> List[float]:
    if not seq:
        return []
    if len(seq) <= max_points:
        return list(seq)
    out: List[float] = []
    step = (len(seq) - 1) / (max_points - 1)
    for i in range(max_points):
        idx = int(round(i * step))
        out.append(seq[min(len(seq) - 1, idx)])
    return out


def _payload(res: Dict[str, Any]) -> Dict[str, Any]:
    items = []
    for r in res.get("results") or []:
        oos = r.get("oos") or {}
        items.append(
            {
                "symbol": r.get("symbol"),
                "name": r.get("name"),
                "sector_name": r.get("sector_name"),
                "sector_color": r.get("sector_color"),
                "report_href": r.get("report_href"),
                "rating": r.get("rating"),
                "overall_score": r.get("overall_score"),
                "latest_price": r.get("latest_price"),
                "latest_date": r.get("latest_date"),
                "data": r.get("data"),
                "trust": r.get("trust"),
                "full_best": r.get("full_best"),
                "best": r.get("best"),
                "oos": {k: v for k, v in oos.items() if k != "rule_counts"},
                "t_overlay": r.get("t_overlay"),
                "verdict": r.get("verdict"),
                "folds": r.get("folds"),
                "curve": _downsample(r.get("oos_curve") or [], 64),
            }
        )
    results = res.get("results") or []
    summary = {
        "count": len(results),
        "a": len([r for r in results if (r.get("trust") or {}).get("tier") == "A"]),
        "b": len([r for r in results if (r.get("trust") or {}).get("tier") == "B"]),
        "c": len([r for r in results if (r.get("trust") or {}).get("tier") == "C"]),
        "skipped": len(res.get("skipped") or []),
        "generated_from": res.get("generated_from") or "",
        "assumptions": res.get("assumptions") or {},
    }
    a_oos = [((r.get("oos") or {}).get("ann_pct")) for r in results if (r.get("trust") or {}).get("tier") == "A"]
    a_oos = [x for x in a_oos if x is not None]
    summary["a_oos_median"] = round(median(a_oos), 1) if a_oos else None
    a_excess = [((r.get("oos") or {}).get("excess_ann_pct")) for r in results if (r.get("trust") or {}).get("tier") == "A"]
    a_excess = [x for x in a_excess if x is not None]
    summary["a_excess_median"] = round(median(a_excess), 1) if a_excess else None
    a_beat = len([x for x in a_excess if x > 0])
    summary["a_beat_count"] = a_beat
    return {"items": items, "summary": summary, "assumptions": res.get("assumptions") or {}}


def render_stock_opt_page(res: Dict[str, Any], updated_at: str = "") -> str:
    if not res.get("ok"):
        body = f"""
{_header("index.html", "返回首页", "单股收益最大操作回测")}
<style>{_EXTRA_CSS}{_SO_CSS}</style>
<div class="cp-wrap"><div class="cp-h1">🎯 单股收益最大操作回测</div>
<div class="cp-warn">暂未生成回测结果：{_esc(str(res.get('reason') or '缺少长历史日线数据，请先运行 fetch_long_kline.py 拉取 .cache/long_kline/'))}。</div>
<div class="cp-box" style="margin-top:12px;"><h4>怎么恢复</h4><div class="cp-sub" style="line-height:1.9;">1）运行 <code>python fetch_long_kline.py</code> 拉取全部 A 股前复权长历史日线；<br>2）运行 <code>python -m stock_research.strategies.per_stock_opt --jobs 8</code> 预计算逐股结果；<br>3）运行 <code>python build_site.py</code> 重建页面。</div></div></div>"""
        return _page("单股收益最大操作回测 · AlphaScope", body, "#0f766e")

    payload = _payload(res)
    sm = payload["summary"]
    skipped = res.get("skipped") or []
    js = _SO_JS.replace("__SO__", json.dumps(payload, ensure_ascii=False).replace("</", "<\\/"))
    n = sm.get("count") or 0
    a_cnt, b_cnt, c_cnt = sm.get("a") or 0, sm.get("b") or 0, sm.get("c") or 0
    a_med = sm.get("a_oos_median")
    a_beat = sm.get("a_beat_count") or 0
    skipped_html = ""
    if skipped:
        lines = "；".join(f"{_esc(str(s.get('name') or s.get('symbol')))}（{_esc(str(s.get('symbol')))}）：{_esc(str(s.get('reason') or '历史不足'))}" for s in skipped[:12])
        more = f" 等 {len(skipped)} 只" if len(skipped) > 12 else ""
        skipped_html = f'<div class="cp-note">跳过 {len(skipped)} 只：{lines}{more}。</div>'

    body = f"""
{_header("index.html", "返回首页", "单股收益最大操作回测")}
<style>{_EXTRA_CSS}{_SO_CSS}</style>
<div class="cp-wrap">
  <div class="cp-h1">🎯 单股收益最大操作回测</div>
  <div class="cp-sub">长历史前复权日线 · 逐股走步（walk-forward）验证 · 先看高可信 A 类 · 覆盖 {n} 只 A 股</div>
  <p class="cp-lead">本页回答的是：<b>每一只股票，历史上「怎么操作收益最大」，以及这个结论可不可信。</b>对每只 A 股，用 2015 年以来（新股为上市以来）的前复权日线，在四类可解释规则里逐股计算：<b>买入持有、均线趋势、突破跟踪、回踩低吸</b>。输出两块：①<b>走步样本外检验</b>——每折用前 500 个交易日（约 2 年）挑出当时最优规则/参数，再在随后 250 个交易日（约 1 年）做样本外测试，不断向前滚动，把所有测试段拼成样本外收益；它决定这只股的结论可信不可信，也是排序依据。②<b>全样本历史最优</b>——同一套规则在整段历史上拟合出的“历史上收益最大”操作（含前视，只能当规则参考，不能当成未来预期）。所有信号只用当天收盘为止的数据、次日开盘成交、A 股 T+1、满仓/空仓、双边成本 0.14%。</p>
  <div class="cp-warn">⚠ 诚实边界：<b>历史回测不等于未来收益</b>；日线回测无法模拟盘中滑点、涨跌停封板、停牌复牌，也无法判断做T当天先跌后涨还是先涨后跌；全样本最优参数是用整段历史挑出来的（含前视），通常会高估未来。可信度分级：<b>A 高可信·优先</b>（历史 ≥5 年、近 60 日日均成交额 ≥3 亿、近 3 年无 ST 且停牌 ≤10 行、走步 ≥2 折）；<b>B 中等</b>（≥3.5 年、日均 ≥1 亿、近 3 年无 ST）；<b>C 低可信</b>（历史短/流动性不足/近期 ST）。<b>先看 A 类里样本外跑赢买入持有的股票</b>，B/C 只作参考。</div>

  <div class="so-kpis">
    <div class="so-kpi"><div class="k">回测覆盖</div><div class="v">{n} 只 A 股</div><div class="s">跳过 {sm.get('skipped') or 0} 只（历史不足/缺数据）</div></div>
    <div class="so-kpi"><div class="k">A 类 · 高可信优先</div><div class="v" style="color:#166534;">{a_cnt} 只</div><div class="s">B 类 {b_cnt} 只 · C 类 {c_cnt} 只</div></div>
    <div class="so-kpi"><div class="k">A 类样本外年化中位数</div><div class="v">{_pct_txt(a_med)}</div><div class="s">不同股票上市时间不同，区间不完全一致</div></div>
    <div class="so-kpi"><div class="k">A 类中跑赢买入持有</div><div class="v">{a_beat} / {a_cnt}</div><div class="s">按样本外年化超额 &gt; 0 计数（中位超额 {_pct_txt(sm.get('a_excess_median'))}）</div></div>
    <div class="so-kpi"><div class="k">数据与口径</div><div class="v">前复权 · 2015→今</div><div class="s">双边成本 0.14% · 收盘信号次日开盘成交 · 页面生成 {_esc(updated_at or '')}</div></div>
  </div>
  {skipped_html}

  <div class="so-toolbar">
    <div class="so-tiers">
      <button type="button" class="so-tier-btn a" data-tier="A">A 高可信 {a_cnt}</button>
      <button type="button" class="so-tier-btn b" data-tier="B">B 中等 {b_cnt}</button>
      <button type="button" class="so-tier-btn c" data-tier="C">C 低可信 {c_cnt}</button>
      <button type="button" class="so-tier-btn" data-tier="all">全部 {n}</button>
    </div>
    <input id="so-search" type="search" placeholder="搜索代码 / 名称 / 行业 / 策略 / 评级，例如 600519、茅台、均线、突破" />
    <select id="so-sort" title="排序方式">
      <option value="default">默认：可信度 → 样本外年化</option>
      <option value="oos_ann">样本外年化（高→低）</option>
      <option value="excess">样本外超额（高→低）</option>
      <option value="mdd">样本外最大回撤（小→大）</option>
      <option value="stability">策略稳定度（高→低）</option>
      <option value="full_ann">全样本历史年化（高→低 · 含前视）</option>
      <option value="years">历史长度（长→短）</option>
      <option value="symbol">代码</option>
    </select>
    <label><input type="checkbox" id="so-beat" /> 仅看样本外跑赢买入持有</label>
    <span class="cnt" id="so-count" style="font-size:12px;color:#64748b;"></span>
  </div>

  <div class="cp-scroll"><table class="cp-t" id="so-table" style="min-width:1340px;">
    <thead><tr>
      <th>标的</th>
      <th>可信度 / 数据质量</th>
      <th>走步样本外（可信度检验）</th>
      <th>全样本最优操作（历史拟合 · 含前视）</th>
      <th>当前信号（走步规则）</th>
      <th></th>
    </tr></thead>
    <tbody id="so-tbody"><tr><td colspan="6"><div class="so-empty">加载中…</div></td></tr></tbody>
  </table></div>

  <div id="so-detail" class="so-detail"><div class="so-hint">点任意一行「展开」，查看这只股票的走步每一折、全样本规则与做T估算。</div></div>

  <div class="cp-2col" style="margin-top:18px;">
    <div class="cp-box"><h4>🧠 这套方法为什么更可信</h4>
      <ul class="sc-risk-list">
        <li><b>无前视：</b>每折只用训练窗（500 日）挑规则，再拿训练窗之后的数据（250 日）做测试；信号只用到当天收盘，下一交易日开盘成交。</li>
        <li><b>走步而不是全样本挑最好：</b>全样本挑出的“最赚钱参数”往往过拟合；本页把“走步样本外”作为可信度检验，并展示样本内−样本外衰减（过拟合差）与策略稳定度。</li>
        <li><b>先看准确的方法和股票：</b>A 类要求历史长（≥5 年）、流动性充足（近 60 日日均成交额 ≥3 亿）、近期无 ST/少停牌、至少 2 折走步；历史短或流动性差的新股/小票放到 B/C，只作参考。</li>
        <li><b>规则少而可解释：</b>只有买入持有、均线趋势、突破跟踪、回踩低吸四类；不做高维参数搜索，避免“参数挖出来的漂亮曲线”。</li>
        <li><b>做T单独估算：</b>做T增强需要底仓和盘中执行，日线只能估算双向触格上限，单独列在详情里，不计入主策略的样本外收益。</li>
      </ul></div>
    <div class="cp-box"><h4>📐 口径、复用入口与改进方向</h4>
      <ul class="sc-risk-list">
        <li><b>口径：</b>baostock 前复权日线（2015-01-01 起，缓存 <code>.cache/long_kline/A_*.json</code>）；双边成本 0.14%（佣金+印花税+过户费+滑点缓冲）；A 股 T+1、100 股/手、满仓/空仓；停牌/无效行剔除后按可交易日连续回测。</li>
        <li><b>走步设置：</b>预热 130 日；训练 500 日 → 测试 250 日，滚动步长 250 日；末尾不足 250 日但 ≥60 日的部分按最后一折测试；每折开始重置为现金空仓（略保守）。</li>
        <li><b>复用：</b>单只 <code>optimize_stock("600519")</code>；批量 <code>python -m stock_research.strategies.per_stock_opt --jobs 8</code>；页面由 <code>build_site.py</code> 读取缓存重建。</li>
        <li><b>下一步（仍未做）：</b>把回测结果接入“留痕/历史对比”（每日记录信号与事后涨跌）；增加行业/风格分层与仓位管理；对 A 类股票做更严格的分辨率（周线/分钟级做T执行）；加入指数基准与无风险利率。</li>
      </ul></div>
  </div>

  <div class="cp-lim"><h3>⚠ 必须知道的局限与风险</h3>
    <ol>
      <li><b>回测≠未来：</b>走步样本外比全样本拟合更诚实，但仍只是历史规律；宏观、政策、行业景气与公司基本面变化会让历史规律失效。</li>
      <li><b>日线级别的限制：</b>无法还原盘中成交与滑点、涨跌停封板买不进/卖不出、停牌期间无法交易、大资金冲击成本；停牌日剔除后可能跳过复牌跳空。</li>
      <li><b>单只股票集中度高：</b>本页是逐股规则测算，不是组合建议；历史高收益往往伴随高回撤（详情里同时给出最大回撤与买入持有对比）。</li>
      <li><b>做T估算≠可实现收益：</b>双向触格只说明盘中既到过上下格，不能证明你能成交在极值；A 股 T+1 做T必须用底仓，实际交易成本与冲击成本会吞掉大部分空间。</li>
      <li><b>数据与口径：</b>前复权价格会随分红送转调整历史价；baostock 数据有延迟或个别缺口；页面生成时间 {_esc(updated_at or '')}，以生成时缓存为准，不构成投资建议。</li>
    </ol></div>

  <div class="cp-foot">数据来源：baostock 前复权日线长历史缓存（.cache/long_kline/）+ 本地逐股走步回测缓存（.cache/stock_opt/）；页面由本地量化引擎生成，页面生成时间 {_esc(updated_at or '')}。共回测 {n} 只 A 股（A {a_cnt} / B {b_cnt} / C {c_cnt}），跳过 {sm.get('skipped') or 0} 只。历史回测不构成投资建议。</div>
</div>
<script>{js}</script>
"""
    return _page("单股收益最大操作回测 · AlphaScope", body, "#0f766e")


def _pct_txt(x: Any) -> str:
    if x is None:
        return "—"
    try:
        v = float(x)
    except (TypeError, ValueError):
        return "—"
    return f"{v:+.1f}%" if v != 0 else "0.0%"