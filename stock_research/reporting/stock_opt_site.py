"""单股「什么策略最好」页面（stock_opt.html）。

数据来自 stock_research/strategies/per_stock_opt.py：
  - 先对市场常用策略做调研与规则化（10 类：买入持有、波动率目标持有、双均线、海龟突破、
    时序动量、MACD、上升趋势回踩、超跌均值回归、ATR 网格波段做T、12个月分批定投）；
  - 再对每只 A 股逐一走步（walk-forward）样本外回测：前 500 日选参 → 后 250 日测试，滚动拼接；
  - 所有仓位自动计算（目标波动 20% 或 风险预算 2% ÷ 2×ATR；ATR 网格自动半仓+半仓），
    页面不要求用户输入仓位、做T次数、资金量；
  - 每只股票输出「综合最优（年化 − 0.5×最大回撤）」与「收益最高（年化最高）」，并展示全部策略对比。
"""

from __future__ import annotations

import json
from html import escape as _esc
from pathlib import Path
from statistics import mean, median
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
.so-quick{background:linear-gradient(135deg,#eff6ff 0%,#f0fdfa 100%);border:1px solid #bfdbfe;border-radius:16px;padding:14px 16px;margin:14px 0 12px;box-shadow:0 4px 18px rgba(15,23,42,.05);}
.so-quick-title{font-size:17px;font-weight:800;color:#0f172a;}
.so-quick-sub{font-size:12.5px;color:#64748b;line-height:1.65;margin-top:4px;}
.so-quick-row{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:10px;}
.so-quick-row input{flex:1 1 300px;min-width:220px;box-sizing:border-box;border:1px solid #93c5fd;border-radius:11px;padding:10px 12px;font-size:14px;font-family:inherit;color:#0f172a;background:#fff;}
.so-quick-row input:focus{outline:2px solid #60a5fa;border-color:#2563eb;}
.so-quick-row .so-btn{padding:10px 16px;font-size:13.5px;}
.so-quick-msg{font-size:12.5px;line-height:1.7;color:#334155;margin-top:8px;}
.so-quick-matches{display:flex;gap:6px;flex-wrap:wrap;margin-top:6px;}
.so-quick-match{border:1px solid #bfdbfe;background:#fff;color:#1d4ed8;border-radius:999px;padding:4px 10px;font-size:12px;font-weight:700;font-family:inherit;cursor:pointer;}
.so-quick-match:hover{background:#eff6ff;}
.so-quick-chips{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px;}
.so-quick-chip{border:1px solid #cbd5e1;background:#fff;color:#475569;border-radius:999px;padding:4px 10px;font-size:11.5px;font-family:inherit;cursor:pointer;}
.so-quick-chip:hover{border-color:#60a5fa;color:#1d4ed8;background:#eff6ff;}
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
.so-tag{display:inline-block;font-size:10px;font-weight:800;padding:1px 7px;border-radius:999px;background:#e0f2fe;color:#075985;margin-left:4px;white-space:nowrap;}
.so-tag.ret{background:#fef3c7;color:#92400e;}
.so-tag.bh{background:#f1f5f9;color:#475569;}
.so-act{display:inline-block;font-size:11px;font-weight:800;padding:2px 8px;border-radius:6px;white-space:nowrap;}
.so-act.hold{background:#dcfce7;color:#166534;}
.so-act.wait{background:#f1f5f9;color:#475569;}
.so-act.buy{background:#fee2e2;color:#b91c1c;}
.so-act.sell{background:#e0e7ff;color:#3730a3;}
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
.so-chart .lg{font-size:11px;color:#cbd5e1;margin-bottom:4px;display:flex;gap:14px;flex-wrap:wrap;}
.so-chart .dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:4px;}
.so-chart svg{width:100%;height:auto;display:block;}
.so-fold-scroll{overflow-x:auto;margin-top:8px;}
.so-fold{width:100%;border-collapse:collapse;font-size:11.5px;min-width:900px;}
.so-fold th{background:#f1f5f9;color:#475569;text-align:left;padding:6px 7px;border-bottom:1px solid #cbd5e1;white-space:nowrap;font-weight:700;}
.so-fold td{padding:6px 7px;border-bottom:1px solid #eef2f7;color:#334155;vertical-align:top;}
.so-fold tr:last-child td{border-bottom:none;}
.so-fold tr.hl td{background:#eff6ff;}
.so-strat-table{width:100%;border-collapse:collapse;font-size:11.5px;margin-top:8px;}
.so-strat-table th{background:#f1f5f9;color:#475569;text-align:left;padding:6px 7px;border-bottom:1px solid #cbd5e1;white-space:nowrap;font-weight:700;}
.so-strat-table td{padding:6px 7px;border-bottom:1px solid #eef2f7;color:#334155;vertical-align:top;line-height:1.55;}
.so-strat-table tr:last-child td{border-bottom:none;}
.so-strat-table tr.hl td{background:#f0fdf4;}
.so-strat-table tr.ret td{background:#fffbeb;}
.so-research th,.so-research td{font-size:11.5px;vertical-align:top;line-height:1.55;}
.so-research .src{font-size:10.5px;color:#64748b;}
.so-research a{color:#0f766e;text-decoration:none;}
.so-research a:hover{text-decoration:underline;}
.so-empty{padding:18px;color:#b45309;font-size:13px;}
.so-foot-note{font-size:11.5px;color:#94a3b8;line-height:1.6;margin-top:6px;}
.so-concl{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:10px 0 4px;}
@media(max-width:900px){.so-concl{grid-template-columns:1fr;}}
.so-concl .c{background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:9px 11px;font-size:12px;line-height:1.65;color:#334155;}
.so-concl .c b{color:#0f172a;}
/* 策略动态模拟器 */
.so-sim{background:linear-gradient(135deg,#f8fbff 0%,#f0fdfa 100%);border:1px solid #bfdbfe;border-radius:16px;padding:14px 16px 12px;margin:14px 0 14px;box-shadow:0 4px 18px rgba(15,23,42,.05);}
.so-sim-head{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;flex-wrap:wrap;}
.so-sim-title{font-size:16px;font-weight:800;color:#0f172a;display:flex;align-items:center;gap:7px;}
.so-sim-desc{font-size:12px;color:#64748b;line-height:1.6;margin-top:3px;max-width:650px;}
.so-sim-pick{display:flex;gap:8px;flex-wrap:wrap;align-items:center;}
.so-sim-pick label{font-size:11.5px;font-weight:700;color:#475569;display:inline-flex;align-items:center;gap:5px;}
.so-sim-pick select{border:1px solid #cbd5e1;border-radius:9px;padding:6px 8px;font-size:12.5px;font-family:inherit;background:#fff;color:#0f172a;max-width:220px;}
.so-sim-stats{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:8px;margin:11px 0 8px;}
@media(max-width:900px){.so-sim-stats{grid-template-columns:repeat(2,minmax(0,1fr));}}
.so-sim-stat{background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:7px 9px;min-width:0;}
.so-sim-stat .k{font-size:10.5px;color:#64748b;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.so-sim-stat .v{font-size:16px;font-weight:800;color:#0f172a;margin-top:2px;font-variant-numeric:tabular-nums;white-space:nowrap;}
.so-sim-stat .v.up{color:#dc2626;}.so-sim-stat .v.down{color:#16a34a;}.so-sim-stat .v.mut{color:#475569;}
.so-sim-stat .s{font-size:10.5px;color:#94a3b8;margin-top:1px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.so-sim-canvas-wrap{position:relative;background:#0f172a;border-radius:12px;padding:8px 8px 2px;overflow:hidden;}
.so-sim-canvas-wrap canvas{display:block;width:100%;height:250px;cursor:crosshair;touch-action:none;}
.so-sim-tip{position:absolute;pointer-events:none;display:none;background:rgba(15,23,42,.94);border:1px solid #334155;border-radius:8px;padding:6px 8px;font-size:11px;line-height:1.55;color:#e2e8f0;box-shadow:0 4px 12px rgba(0,0,0,.35);white-space:nowrap;z-index:3;}
.so-sim-controls{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-top:9px;}
.so-btn{border:1px solid #cbd5e1;background:#fff;color:#334155;border-radius:9px;padding:6px 11px;font-size:12px;font-weight:700;font-family:inherit;cursor:pointer;line-height:1.3;}
.so-btn:hover{background:#f1f5f9;}
.so-btn.primary{background:#0f766e;border-color:#0f766e;color:#fff;}
.so-btn.primary:hover{background:#115e59;}
.so-sim-controls input[type=range]{flex:1 1 220px;min-width:150px;accent-color:#0f766e;}
.so-sim-date{font-size:12px;font-weight:800;color:#0f172a;font-variant-numeric:tabular-nums;min-width:86px;}
.so-sim-controls select{border:1px solid #cbd5e1;border-radius:8px;padding:5px 7px;font-size:11.5px;font-family:inherit;background:#fff;color:#334155;}
.so-sim-pills{display:flex;gap:5px;flex-wrap:wrap;margin-top:8px;}
.so-sim-pill{border:1px solid #dbeafe;background:#fff;color:#334155;border-radius:999px;padding:4px 10px;font-size:11.5px;font-weight:700;font-family:inherit;cursor:pointer;line-height:1.4;}
.so-sim-pill:hover{border-color:#93c5fd;background:#eff6ff;}
.so-sim-pill.on{background:#0f766e;border-color:#0f766e;color:#fff;}
.so-sim-now{font-size:12px;color:#334155;line-height:1.65;background:#fff;border:1px dashed #cbd5e1;border-radius:9px;padding:7px 10px;margin-top:8px;}
.so-sim-now b{color:#0f172a;}
.so-sim-note{font-size:10.5px;color:#94a3b8;line-height:1.55;margin-top:6px;}
.so-detail-fold summary{cursor:pointer;font-size:12.5px;font-weight:800;color:#0f766e;padding:7px 10px;background:#f0fdfa;border:1px solid #99f6e4;border-radius:9px;margin-top:10px;list-style:none;}
.so-detail-fold summary::-webkit-details-marker{display:none;}
.so-detail-fold summary:before{content:'▸ ';font-weight:900;}
.so-detail-fold[open] summary:before{content:'▾ ';}
details.so-foldbox{margin-top:10px;border:1px solid #e2e8f0;border-radius:12px;background:#fbfdff;}
details.so-foldbox>summary{cursor:pointer;padding:9px 12px;font-size:12.5px;font-weight:800;color:#334155;list-style:none;display:flex;align-items:center;gap:7px;}
details.so-foldbox>summary::-webkit-details-marker{display:none;}
details.so-foldbox>summary:before{content:'▸';color:#0f766e;font-weight:900;display:inline-block;width:10px;}
details.so-foldbox[open]>summary:before{content:'▾';}
details.so-foldbox>.foldbody{padding:0 12px 12px;}
"""

_SO_JS = r"""
const SO = __SO__;
let detailLoadToken = 0;
window.SO_DETAILS = window.SO_DETAILS || {};
function loadStockDetail(sym, onok, onerr) {
  if (window.SO_DETAILS && window.SO_DETAILS[sym]) { onok(window.SO_DETAILS[sym]); return; }
  const src = (SO.detail_base || 'stock_opt_data/') + encodeURIComponent(sym) + '.js';
  const s = document.createElement('script');
  s.src = src;
  s.onload = function () {
    if (window.SO_DETAILS && window.SO_DETAILS[sym]) onok(window.SO_DETAILS[sym]);
    else if (onerr) onerr('详情数据为空');
  };
  s.onerror = function () { s.remove(); if (onerr) onerr('网络错误或数据文件缺失'); };
  document.head.appendChild(s);
}
const TIER_LABEL = {A: '高可信 · 优先', B: '中等可信', C: '低可信 · 仅参考'};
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
const tierBadge = function (t) { const k = (t || 'C').toUpperCase(); return '<span class="so-badge ' + k.toLowerCase() + '">' + k + ' · ' + esc(TIER_LABEL[k] || '') + '</span>'; };
const actCls = function (a) {
  a = String(a || '');
  if (a.indexOf('买') >= 0) return 'buy';
  if (a.indexOf('卖') >= 0) return 'sell';
  if (a.indexOf('持有') >= 0 || a.indexOf('定投') >= 0) return 'hold';
  return 'wait';
};
const actBadge = function (a) { return '<span class="so-act ' + actCls(a) + '">' + esc(a || '—') + '</span>'; };
const state = { tier: (SO.summary && SO.summary.a > 0) ? 'A' : 'all', q: '', sort: 'default', beat: false, open: null };

function filtered() {
  const q = state.q.trim().toLowerCase();
  let arr = SO.items.map(function (r, i) { return { r: r, i: i }; }).filter(function (o) {
    const r = o.r;
    const tier = (r.trust && r.trust.tier) || 'C';
    if (state.tier !== 'all' && tier !== state.tier) return false;
    if (state.beat) {
      const bs = (r.best && r.best.score != null) ? r.best.score : -999;
      const hs = (r.buy_hold && r.buy_hold.score != null) ? r.buy_hold.score : -999;
      if (!(bs > hs)) return false;
    }
    if (q) {
      const hay = [r.symbol, r.name, r.sector_name, r.rating, tier,
        (r.best && r.best.label), (r.best_return && r.best_return.label),
        (r.best && r.best.params_text)].join(' ').toLowerCase();
      if (hay.indexOf(q) < 0) return false;
    }
    return true;
  });
  const tierRank = {A: 0, B: 1, C: 2};
  const sorters = {
    default: function (a, b) {
      const ra = tierRank[(a.r.trust && a.r.trust.tier) || 'C'], rb = tierRank[(b.r.trust && b.r.trust.tier) || 'C'];
      return ra - rb || ((b.r.best && b.r.best.score) || -999) - ((a.r.best && a.r.best.score) || -999);
    },
    best_score: function (a, b) { return ((b.r.best && b.r.best.score) || -999) - ((a.r.best && a.r.best.score) || -999); },
    best_ann: function (a, b) { return ((b.r.best && b.r.best.oos && b.r.best.oos.ann_pct) || -999) - ((a.r.best && a.r.best.oos && a.r.best.oos.ann_pct) || -999); },
    best_mdd: function (a, b) { return Math.abs((a.r.best && a.r.best.oos && a.r.best.oos.max_drawdown_pct) || 0) - Math.abs((b.r.best && b.r.best.oos && b.r.best.oos.max_drawdown_pct) || 0); },
    ret_ann: function (a, b) { return ((b.r.best_return && b.r.best_return.oos && b.r.best_return.oos.ann_pct) || -999) - ((a.r.best_return && a.r.best_return.oos && a.r.best_return.oos.ann_pct) || -999); },
    bh_ann: function (a, b) { return ((b.r.buy_hold && b.r.buy_hold.oos && b.r.buy_hold.oos.ann_pct) || -999) - ((a.r.buy_hold && a.r.buy_hold.oos && a.r.buy_hold.oos.ann_pct) || -999); },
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
    tbody.innerHTML = '<tr><td colspan="7"><div class="so-empty">没有符合筛选条件的股票。可以清空搜索或切换到「全部」。</div></td></tr>';
    return;
  }
  tbody.innerHTML = arr.map(function (o) {
    const r = o.r, d = r.data || {}, t = r.trust || {}, b = r.best || {}, br = r.best_return || {}, bh = r.buy_hold || {}, bo = b.oos || {}, bro = br.oos || {}, bho = bh.oos || {};
    const tier = (t.tier || 'C');
    const cur = b.current || {};
    return '<tr class="so-row' + (state.open === o.i ? ' on' : '') + '" data-idx="' + o.i + '">' +
      '<td><div class="so-num" style="font-size:13px;">' + esc(r.name) + ' <span style="font-weight:600;color:#64748b;font-size:11.5px;">' + esc(r.symbol) + '</span></div>' +
        '<div class="so-sub">' + esc(r.sector_name || '') + (r.rating ? ' · ' + esc(r.rating) : '') + (r.overall_score != null ? ' · 综合 ' + esc(r.overall_score) : '') + '</div>' +
        '<div class="so-links"><a href="' + esc(r.report_href || '#') + '" onclick="event.stopPropagation()">研报</a></div></td>' +
      '<td>' + tierBadge(tier) + '<div class="so-sub">' + esc((d.years != null ? d.years : '—') + ' 年 · 日均 ' + (d.avg_amount_60_yi != null ? d.avg_amount_60_yi : '—') + ' 亿') + '</div><div class="so-sub">走步 ' + esc(d.folds != null ? d.folds : '—') + ' 折 · 近3年ST ' + esc(d.st_recent != null ? d.st_recent : '—') + ' 天</div></td>' +
      '<td><div class="so-num" style="font-size:12.5px;">' + esc(b.label || '—') + '</div>' +
        '<div class="so-sub">' + esc(b.params_text || '') + '</div>' +
        '<div class="so-num ' + clsBy(bo.ann_pct) + '" style="font-size:12.5px;margin-top:2px;">年化 ' + pct(bo.ann_pct, 1) + '</div>' +
        '<div class="so-sub">回撤 ' + num(bo.max_drawdown_pct, 1) + '% · 综合分 ' + num(b.score, 1) + ' · 平均仓位 ' + num(bo.exposure_pct, 0) + '%</div></td>' +
      '<td><div class="so-num" style="font-size:12.5px;">' + esc(br.label || '—') + '</div>' +
        '<div class="so-sub">' + esc(br.params_text || '') + '</div>' +
        '<div class="so-num ' + clsBy(bro.ann_pct) + '" style="font-size:12.5px;margin-top:2px;">年化 ' + pct(bro.ann_pct, 1) + '</div>' +
        '<div class="so-sub">回撤 ' + num(bro.max_drawdown_pct, 1) + '% · 平均仓位 ' + num(bro.exposure_pct, 0) + '%</div></td>' +
      '<td><div class="so-num ' + clsBy(bho.ann_pct) + '" style="font-size:12.5px;">年化 ' + pct(bho.ann_pct, 1) + '</div>' +
        '<div class="so-sub">回撤 ' + num(bho.max_drawdown_pct, 1) + '% · 综合分 ' + num(bh.score, 1) + '</div>' +
        '<div class="so-sub">综合最优较基准：<b class="' + ((b.score || 0) > (bh.score || 0) ? 'up' : 'mut') + '">' + num((b.score || 0) - (bh.score || 0), 1) + ' 分</b></div></td>' +
      '<td>' + actBadge(cur.action) + ' <span class="so-num" style="font-size:12px;">' + num(cur.position_weight_pct, 0) + '%</span>' +
        '<div class="so-sub">' + esc(cur.text || '') + '</div></td>' +
      '<td><span class="so-open">展开 ›</span></td></tr>';
  }).join('');
}

function metric(k, v, cls) {
  return '<div class="so-metric"><div class="k">' + esc(k) + '</div><div class="v ' + (cls || '') + '">' + v + '</div></div>';
}

function curveSvg(bestCurve, bhCurve, oos) {
  if (!bestCurve || bestCurve.length < 2) return '';
  const w = 680, h = 170, pad = 12;
  let lo = 1, hi = 1;
  const use = bhCurve && bhCurve.length > 1 ? bestCurve.concat(bhCurve) : bestCurve;
  use.forEach(function (v) { if (v < lo) lo = v; if (v > hi) hi = v; });
  const span = (hi - lo) || 1;
  const mk = function (curve) {
    return curve.map(function (v, i) {
      const x = pad + (w - 2 * pad) * i / (curve.length - 1);
      const y = h - pad - (h - 2 * pad) * (v - lo) / span;
      return x.toFixed(1) + ',' + y.toFixed(1);
    }).join(' ');
  };
  const pts = mk(bestCurve);
  const ptsBh = (bhCurve && bhCurve.length > 1) ? mk(bhCurve) : '';
  const y1 = (h - pad - (h - 2 * pad) * (1 - lo) / span).toFixed(1);
  const last = bestCurve[bestCurve.length - 1];
  const color = last >= 1 ? '#34d399' : '#f87171';
  return '<div class="so-chart"><div class="t">走步样本外净值曲线（起点=1；策略每折开始重置持仓后连乘，基准为同期买入持有；区间 ' + esc((oos && oos.start) || '') + ' → ' + esc((oos && oos.end) || '') + '）</div>' +
    '<div class="lg"><span><span class="dot" style="background:' + color + ';"></span>综合最优策略（期末 ' + last.toFixed(2) + '）</span>' +
    (ptsBh ? '<span><span class="dot" style="background:#94a3b8;"></span>买入持有（期末 ' + bhCurve[bhCurve.length - 1].toFixed(2) + '）</span>' : '') + '</div>' +
    '<svg viewBox="0 0 ' + w + ' ' + (h + 20) + '" preserveAspectRatio="none">' +
    '<line x1="' + pad + '" y1="' + y1 + '" x2="' + (w - pad) + '" y2="' + y1 + '" stroke="#475569" stroke-width="1" stroke-dasharray="4 4"/>' +
    (ptsBh ? '<polyline fill="none" stroke="#94a3b8" stroke-width="1.7" points="' + ptsBh + '"/>' : '') +
    '<polyline fill="none" stroke="' + color + '" stroke-width="2" points="' + pts + '"/>' +
    '<text x="' + pad + '" y="' + (h + 13) + '" fill="#94a3b8" font-size="11">1.00 基准线</text>' +
    '<text x="' + (w - pad) + '" y="' + (h + 13) + '" fill="' + color + '" font-size="11" text-anchor="end">策略期末 ' + last.toFixed(2) + '</text>' +
    '</svg></div>';
}

function renderDetail(idx, detail) {
  const el = document.getElementById('so-detail');
  const summary = (idx != null && SO.items[idx]) ? SO.items[idx] : null;
  const r = detail || (summary && window.SO_DETAILS ? window.SO_DETAILS[summary.symbol] : null);
  if (!r) {
    el.innerHTML = '<div class="so-hint">' + (summary ? '正在加载 ' + esc(summary.name) + ' 的详细回测…' : '在上方输入股票代码或名称开始单股回测；也可以点下方任意一行「展开」，查看这只股票：10 类策略的样本外对比、自动仓位、当前操作、逐折走步明细与历史模拟。') + '</div>';
    return;
  }
  const d = r.data || {}, t = r.trust || {}, b = r.best || {}, br = r.best_return || {}, bh = r.buy_hold || {}, oos = b.oos || {};
  const cur = b.current || {};
  const folds = b.folds || [];
  const meta = (SO.strategy_meta || {})[b.name] || {};
  const reasons = (t.reasons || []).map(function (x) { return '<span>' + esc(x) + '</span>'; }).join(' · ');
  const rows = (r.strategies || []).map(function (st) {
    const o = st.oos || {}, c = st.current || {};
    const tags = (st.is_best ? '<span class="so-tag">综合最优</span>' : '') +
      (st.is_best_return ? '<span class="so-tag ret">收益最高</span>' : '') +
      (st.name === 'buy_hold' ? '<span class="so-tag bh">基准</span>' : '');
    return '<tr class="' + (st.is_best ? 'hl' : (st.is_best_return ? 'ret' : '')) + '">' +
      '<td><b>' + esc(st.label) + '</b> ' + tags + '<div class="so-sub">' + esc(st.params_text || '') + '</div></td>' +
      '<td>' + esc(st.category || '') + '</td>' +
      '<td class="' + clsBy(o.ann_pct) + '"><b>' + pct(o.ann_pct, 1) + '</b></td>' +
      '<td>' + num(o.max_drawdown_pct, 1) + '%</td>' +
      '<td>' + num(o.calmar, 2) + '</td>' +
      '<td>' + num(o.sharpe, 2) + '</td>' +
      '<td>' + esc(o.trades != null ? o.trades : '—') + '</td>' +
      '<td>' + (o.win_rate_pct != null ? esc(o.win_rate_pct) + '%' : '—') + '</td>' +
      '<td>' + num(o.exposure_pct, 1) + '%</td>' +
      '<td><b>' + num(st.score, 1) + '</b></td>' +
      '<td>' + actBadge(c.action) + ' ' + num(c.position_weight_pct, 0) + '%<div class="so-sub">' + esc(c.text || '') + '</div></td></tr>';
  }).join('');
  const foldRows = folds.length ? folds.map(function (f, i) {
    return '<tr><td>' + (i + 1) + '</td><td>' + esc(f.train_start || '') + ' → ' + esc(f.train_end || '') + '</td><td>' + esc(f.test_start || '') + ' → ' + esc(f.test_end || '') + '</td>' +
      '<td><b>' + esc(f.params_text || '') + '</b></td><td>' + pct(f.train_ann_pct, 1) + ' / ' + num(f.train_mdd_pct, 1) + '%</td>' +
      '<td class="' + clsBy(f.test_return_pct) + '"><b>' + pct(f.test_return_pct, 1) + '</b></td><td>' + pct(f.test_ann_pct, 1) + '</td>' +
      '<td>' + num(f.test_mdd_pct, 1) + '%</td><td>' + esc(f.test_trades != null ? f.test_trades : '—') + '</td><td>' + num(f.test_exposure_pct, 1) + '%</td></tr>';
  }).join('') : '<tr><td colspan="10">买入持有 / 分批定投不做参数拟合，无逐折选参记录；其样本外区间与其他策略相同。</td></tr>';
  const oosMetrics =
    metric('样本外年化', pct(oos.ann_pct, 1), clsBy(oos.ann_pct)) +
    metric('样本外累计', pct(oos.total_return_pct, 1), clsBy(oos.total_return_pct)) +
    metric('最大回撤', num(oos.max_drawdown_pct, 1) + '%', 'down') +
    metric('Calmar', num(oos.calmar, 2)) +
    metric('Sharpe', num(oos.sharpe, 2)) +
    metric('调仓 / 平仓次数', esc(oos.trades != null ? oos.trades : '—') + ' / ' + esc(oos.roundtrips != null ? oos.roundtrips : '—')) +
    metric('胜率（已平仓）', oos.win_rate_pct != null ? esc(oos.win_rate_pct) + '%' : '—') +
    metric('平均仓位', num(oos.exposure_pct, 1) + '%') +
    metric('综合分', num(b.score, 1)) +
    metric('同期买入持有年化', pct((bh.oos || {}).ann_pct, 1), clsBy((bh.oos || {}).ann_pct)) +
    metric('测试区间 / 折数', esc((d.start || '') + ' → ' + (d.end || '')) + ' · ' + esc(d.folds != null ? d.folds : '—') + ' 折') +
    metric('样本外交易日', esc(d.oos_days != null ? d.oos_days : '—'));
  el.innerHTML = '<div class="so-panel">' +
    '<h3>' + esc(r.name) + ' <span style="font-size:12px;color:#64748b;font-weight:600;">' + esc(r.symbol) + ' · ' + esc(r.sector_name || '') + '</span> ' + tierBadge((t.tier || 'C')) + '</h3>' +
    '<div class="meta">最新收盘 <b>' + num(r.latest_price, 2) + '</b>（' + esc(r.latest_date || '') + '）· 可信理由：' + reasons + '</div>' +
    '<div class="so-sig" style="margin-top:8px;"><b>结论：</b>' + esc((r.verdict || {}).text || '') + '</div>' +
    '<div class="so-dgrid">' +
      '<div class="so-box"><h4>🏆 综合最优策略：' + esc(b.label || '—') + '<span class="tag">' + esc(b.category || '') + '</span></h4>' +
        '<div class="so-sub">参数：<b>' + esc(b.params_text || '') + '</b> · ' + esc(meta.rules || '') + '</div>' +
        '<div class="so-sub">自动仓位：' + esc(meta.sizing || '') + '</div>' +
        '<div class="so-metrics">' + oosMetrics + '</div>' +
        '<div class="so-sig"><b>当前自动操作：</b>' + actBadge(cur.action) + ' <b>' + num(cur.position_weight_pct, 0) + '% 仓位</b> ' + esc(cur.text || '') +
          (cur.trigger_price != null ? '（触发/关键价 ' + num(cur.trigger_price, 2) + '）' : '') +
          (cur.stop_price != null ? '（止损/离场价 ' + num(cur.stop_price, 2) + '）' : '') + '</div>' +
        '<div class="so-foot-note">综合分 = 样本外年化 − 0.5×|最大回撤|（百分点），参评要求平均仓位 ≥25% 且至少调仓 1 次。' + (meta.source ? ' 依据：' + esc(meta.source) : '') + '</div></div>' +
      '<div class="so-box"><h4>💰 收益最高策略：' + esc(br.label || '—') + '<span class="tag warn">样本外年化最高</span></h4>' +
        '<div class="so-sub">参数：<b>' + esc(br.params_text || '') + '</b></div>' +
        '<div class="so-metrics">' +
          metric('样本外年化', pct((br.oos || {}).ann_pct, 1), clsBy((br.oos || {}).ann_pct)) +
          metric('最大回撤', num((br.oos || {}).max_drawdown_pct, 1) + '%', 'down') +
          metric('平均仓位', num((br.oos || {}).exposure_pct, 1) + '%') +
          metric('综合分', num(br.score, 1)) +
        '</div>' +
        '<div class="so-sig"><b>当前操作：</b>' + actBadge((br.current || {}).action) + ' <b>' + num((br.current || {}).position_weight_pct, 0) + '% 仓位</b> ' + esc((br.current || {}).text || '') + '</div>' +
        '<div class="so-sig" style="margin-top:6px;"><b>同期买入持有：</b>年化 ' + pct(((bh.oos || {}).ann_pct), 1) + '，最大回撤 ' + num(((bh.oos || {}).max_drawdown_pct), 1) + '%，综合分 ' + num(bh.score, 1) + '</div>' +
        '<div class="so-foot-note">“收益最高”只看样本外年化，不回撤约束；若你更在意回撤，看左边综合最优。两者不同说明收益与风险需要取舍。</div></div>' +
    '</div>' +
    curveSvg(b.curve, bh.curve, oos) +
    '<div class="so-box" style="margin-top:12px;"><h4>📋 全部 10 类策略逐股对比（按综合分排序）</h4>' +
      '<div class="so-fold-scroll"><table class="so-strat-table"><thead><tr><th>策略 / 参数</th><th>类别</th><th>样本外年化</th><th>最大回撤</th><th>Calmar</th><th>Sharpe</th><th>调仓</th><th>胜率</th><th>平均仓位</th><th>综合分</th><th>当前操作（自动仓位）</th></tr></thead><tbody>' + rows + '</tbody></table></div>' +
      '<div class="so-foot-note">所有策略仓位均由数据自动计算：趋势/动量类按目标年化波动 20% ÷ 近 60 日实际波动；突破/回踩/均值回归按单笔风险 2% ÷ (2×ATR)；ATR 网格做T为策略内固定 50% 底仓 + 50% 机动仓。无需用户输入仓位或做T次数。</div></div>' +
    '<div class="so-box" style="margin-top:12px;"><h4>📊 综合最优策略 · 逐折走步明细</h4>' +
      '<div class="so-sub">每折前 500 个交易日选参，随后 250 个交易日（末折至少 60 日）做样本外测试；测试期每折从现金开始。</div>' +
      '<div class="so-fold-scroll"><table class="so-fold"><thead><tr><th>折</th><th>训练区间</th><th>测试区间</th><th>训练选中的参数</th><th>训练年化 / 回撤</th><th>测试收益</th><th>测试年化</th><th>测试回撤</th><th>交易</th><th>平均仓位</th></tr></thead><tbody>' + foldRows + '</tbody></table></div></div>' +
    '<div class="so-links" style="margin-top:10px;"><a href="' + esc(r.report_href || '#') + '">打开最新研报 ›</a></div>' +
    '<div class="so-sub" style="margin-top:8px;">数据区间 ' + esc((d.start || '') + ' → ' + (d.end || '')) + '（' + esc(d.n != null ? d.n : '—') + ' 个有效交易日；原始 ' + esc(d.raw_n != null ? d.raw_n : '—') + ' 行，已剔除停牌/无效行）· 前复权（baostock）· 双边成本 ' + esc((SO.assumptions || {}).cost_round_trip_pct) + '% · 闲置现金 ' + esc((SO.assumptions || {}).cash_annual_pct) + '%/年。</div>' +
    '</div>';
}

/* ============ 策略动态模拟器 ============ */
const SIM = {stockIdx: 0, strat: '', i: 0, playing: false, raf: null, lastTs: 0, speed: 1, curve: [], bh: [], dates: [], stratObj: null, detail: null, hover: null, layout: null};

function simDateAt(i, n) {
  const d = SIM.dates || [];
  if (!d.length) return '第 ' + (Math.round(i) + 1) + ' 个观察点';
  const k = Math.round((n <= 1 ? 0 : i / (n - 1)) * (d.length - 1));
  return d[Math.max(0, Math.min(d.length - 1, k))];
}
function simCurveOf(r, name) {
  const list = r.strategies || [];
  const st = list.filter(function (x) { return x.name === name; })[0];
  if (st && st.curve && st.curve.length > 1) return st.curve;
  if (r.best && r.best.name === name && r.best.curve && r.best.curve.length > 1) return r.best.curve;
  if (name === 'buy_hold' && r.buy_hold && r.buy_hold.curve) return r.buy_hold.curve;
  return [];
}
function simStat(k, v, cls, sub) {
  return '<div class="so-sim-stat"><div class="k">' + esc(k) + '</div><div class="v ' + (cls || '') + '">' + v + '</div>' + (sub ? '<div class="s">' + esc(sub) + '</div>' : '') + '</div>';
}
function simUpdatePills() {
  const r = SIM.detail || {};
  const box = document.getElementById('sim-pills');
  if (!box) return;
  const list = (r.strategies || []).slice();
  box.innerHTML = list.map(function (st) {
    const tags = (st.is_best ? '★ ' : '') + st.label;
    return '<button type="button" class="so-sim-pill' + (st.name === SIM.strat ? ' on' : '') + '" data-sname="' + esc(st.name) + '">' + esc(tags) + '</button>';
  }).join('');
}
function simUpdateNow() {
  const r = SIM.detail || {};
  const st = SIM.stratObj || {};
  const c = st.current || {};
  const el = document.getElementById('sim-now');
  if (!el) return;
  const meta = (r.strategies || []).filter(function (x) { return x.name === SIM.strat; })[0] || {};
  el.innerHTML = '<b>今日自动操作（' + esc(st.label || SIM.strat) + '）：</b>' + actBadge(c.action) + ' <b>' + num(c.position_weight_pct, 0) + '% 仓位</b> · ' + esc(c.text || '—') +
    (c.trigger_price != null ? ' <span class="so-sub">触发/关键价 ' + num(c.trigger_price, 2) + '</span>' : '') +
    (c.stop_price != null ? ' <span class="so-sub">止损/离场价 ' + num(c.stop_price, 2) + '</span>' : '') +
    '<span class="so-sub"> · 参数：' + esc(meta.params_text || st.params_text || '') + '</span>';
}
function simUpdateStats() {
  const box = document.getElementById('sim-stats');
  if (!box) return;
  const curve = SIM.curve || [];
  if (curve.length < 2) {
    box.innerHTML = '<div class="so-sim-stat" style="grid-column:1/-1;"><div class="k">提示</div><div class="v" style="font-size:13px;">该股暂无足够样本外净值曲线</div></div>';
    return;
  }
  const n = curve.length;
  const i = Math.max(0, Math.min(n - 1, Math.round(SIM.i)));
  const v = curve[Math.round(SIM.i)] != null ? interpolate(curve, SIM.i) : curve[i];
  const b = SIM.bh && SIM.bh.length > 1 ? interpolate(SIM.bh, (SIM.i / (n - 1)) * (SIM.bh.length - 1)) : null;
  let peak = curve[0], mdd = 0;
  const upto = Math.max(1, Math.ceil(SIM.i));
  for (let k = 0; k <= Math.min(upto, n - 1); k++) {
    const x = curve[k];
    if (x > peak) peak = x;
    const dd = (x / peak - 1) * 100;
    if (dd < mdd) mdd = dd;
  }
  const ret = (v - 1) * 100;
  const bret = b != null ? (b - 1) * 100 : null;
  const excess = bret != null ? ret - bret : null;
  box.innerHTML =
    simStat('当前日期', esc(simDateAt(SIM.i, n)), '', '样本外第 ' + (Math.round(SIM.i) + 1) + ' / ' + n + ' 个观察点') +
    simStat('策略净值', v.toFixed(2), clsBy(ret), '累计 ' + pct(ret, 1)) +
    simStat('同期买入持有', b != null ? b.toFixed(2) : '—', b != null ? clsBy(bret) : 'mut', b != null ? '累计 ' + pct(bret, 1) : '无基准数据') +
    simStat('至今最大回撤', num(mdd, 1) + '%', 'down', '从区间内高点到低点') +
    simStat('相对买入持有', excess != null ? (excess > 0 ? '+' : '') + num(excess, 1) + ' 个百分点' : '—', excess != null ? clsBy(excess) : 'mut', excess != null ? (excess > 0 ? '跑赢基准' : '落后基准') : '');
  const dateEl = document.getElementById('sim-date');
  if (dateEl) dateEl.textContent = simDateAt(SIM.i, n);
  const range = document.getElementById('sim-range');
  if (range) range.value = String(Math.round(SIM.i));
}
function interpolate(arr, pos) {
  const lo = Math.floor(pos), hi = Math.min(arr.length - 1, lo + 1);
  if (lo === hi) return arr[lo];
  const t = pos - lo;
  return arr[lo] * (1 - t) + arr[hi] * t;
}
function simDraw() {
  const cv = document.getElementById('sim-canvas');
  if (!cv) return;
  const wrap = cv.parentElement;
  const W = Math.max(280, Math.floor((wrap.clientWidth || 640) - 16));
  const H = 250;
  const dpr = window.devicePixelRatio || 1;
  if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) {
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
    cv.style.width = W + 'px'; cv.style.height = H + 'px';
  }
  const ctx = cv.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, W, H);
  const curve = SIM.curve || [], bh = SIM.bh || [];
  if (curve.length < 2) {
    ctx.fillStyle = '#94a3b8'; ctx.font = '12px sans-serif'; ctx.fillText('暂无净值曲线', 16, 30);
    return;
  }
  const n = curve.length;
  const padL = 42, padR = 12, padT = 12, padB = 24;
  const x0 = padL, x1 = W - padR, y0 = padT, y1 = H - padB;
  const all = curve.concat(bh).filter(function (x) { return isFinite(x); });
  let lo = Math.min.apply(null, all.concat([1])), hi = Math.max.apply(null, all.concat([1]));
  const padV = Math.max(0.04, (hi - lo) * 0.10);
  lo -= padV; hi += padV;
  const span = (hi - lo) || 1;
  const X = function (i) { return x0 + (x1 - x0) * i / (n - 1); };
  const Y = function (v) { return y1 - (y1 - y0) * (v - lo) / span; };
  SIM.layout = {W: W, H: H, padL: padL, padR: padR, padT: padT, padB: padB, x0: x0, x1: x1, y0: y0, y1: y1, lo: lo, hi: hi};
  // grid & y labels
  ctx.font = '10px ui-monospace,SFMono-Regular,Menlo,monospace';
  ctx.textAlign = 'right'; ctx.textBaseline = 'middle';
  for (let g = 0; g <= 4; g++) {
    const v = lo + (hi - lo) * g / 4;
    const y = Y(v);
    ctx.strokeStyle = 'rgba(148,163,184,.16)'; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(x0, y); ctx.lineTo(x1, y); ctx.stroke();
    ctx.fillStyle = '#94a3b8'; ctx.fillText(v.toFixed(2), x0 - 5, y);
  }
  // 1.00 baseline
  if (1 >= lo && 1 <= hi) {
    ctx.strokeStyle = 'rgba(148,163,184,.55)'; ctx.setLineDash([4, 4]); ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(x0, Y(1)); ctx.lineTo(x1, Y(1)); ctx.stroke(); ctx.setLineDash([]);
  }
  // future faint + benchmark
  const drawLine = function (arr, upTo, color, width, alpha, dash) {
    if (!arr || arr.length < 2) return;
    ctx.beginPath(); ctx.globalAlpha = alpha; ctx.strokeStyle = color; ctx.lineWidth = width; ctx.lineJoin = 'round'; ctx.lineCap = 'round';
    if (dash) ctx.setLineDash(dash);
    const m = arr.length;
    for (let k = 0; k <= upTo; k++) {
      const x = x0 + (x1 - x0) * k / (m - 1), y = Y(arr[k]);
      if (k === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    }
    ctx.stroke(); ctx.globalAlpha = 1; ctx.setLineDash([]);
  };
  const cur = Math.max(0, Math.min(n - 1, SIM.i));
  // background area under strategy to cursor
  if (bh.length > 1) drawLine(bh, bh.length - 1, '#94a3b8', 1.5, 0.78, []);
  drawLine(curve, n - 1, '#2dd4bf', 1.4, 0.22, [3, 3]);
  // area under curve to current
  const cIdx = Math.floor(cur);
  if (cIdx >= 1) {
    const grad = ctx.createLinearGradient(0, y0, 0, y1);
    grad.addColorStop(0, 'rgba(45,212,191,.28)'); grad.addColorStop(1, 'rgba(45,212,191,.02)');
    ctx.beginPath(); ctx.moveTo(X(0), y1);
    for (let k = 0; k <= cIdx; k++) ctx.lineTo(X(k), Y(curve[k]));
    const xx = X(cur), yy = Y(interpolate(curve, cur));
    ctx.lineTo(xx, yy); ctx.lineTo(xx, y1); ctx.closePath(); ctx.fillStyle = grad; ctx.fill();
  }
  drawLine(curve, cIdx, '#2dd4bf', 2.4, 1, []);
  if (cur > cIdx && cIdx < n - 1) {
    ctx.beginPath(); ctx.strokeStyle = '#2dd4bf'; ctx.lineWidth = 2.4;
    ctx.moveTo(X(cIdx), Y(curve[cIdx])); ctx.lineTo(X(cur), Y(interpolate(curve, cur))); ctx.stroke();
  }
  // hover guide
  if (SIM.hover != null && SIM.hover >= 0 && SIM.hover < n) {
    const hx = X(SIM.hover);
    ctx.strokeStyle = 'rgba(226,232,240,.35)'; ctx.lineWidth = 1; ctx.setLineDash([3, 3]);
    ctx.beginPath(); ctx.moveTo(hx, y0); ctx.lineTo(hx, y1); ctx.stroke(); ctx.setLineDash([]);
  }
  // current dot
  const cx = X(cur), cy = Y(interpolate(curve, cur));
  ctx.beginPath(); ctx.arc(cx, cy, 6, 0, Math.PI * 2); ctx.fillStyle = 'rgba(45,212,191,.25)'; ctx.fill();
  ctx.beginPath(); ctx.arc(cx, cy, 3.5, 0, Math.PI * 2); ctx.fillStyle = '#5eead4'; ctx.fill();
  ctx.strokeStyle = '#0f172a'; ctx.lineWidth = 1.5; ctx.stroke();
  // x labels
  ctx.fillStyle = '#94a3b8'; ctx.font = '10px sans-serif'; ctx.textBaseline = 'top';
  ctx.textAlign = 'left'; ctx.fillText(simDateAt(0, n), x0, y1 + 6);
  ctx.textAlign = 'center'; ctx.fillText(simDateAt((n - 1) / 2, n), (x0 + x1) / 2, y1 + 6);
  ctx.textAlign = 'right'; ctx.fillText(simDateAt(n - 1, n), x1, y1 + 6);
}
function simRender() {
  simUpdateStats();
  simDraw();
  const btn = document.getElementById('sim-play');
  if (btn) btn.textContent = SIM.playing ? '⏸ 暂停' : '▶ 播放历史';
}
function simApplyStrategy() {
  const r = SIM.detail || {};
  const list = r.strategies || [];
  let st = list.filter(function (x) { return x.name === SIM.strat; })[0];
  if (!st) st = (r.best && list.filter(function (x) { return x.name === r.best.name; })[0]) || list[0] || r.best || r.buy_hold || {};
  SIM.strat = st.name || 'buy_hold';
  SIM.stratObj = st;
  SIM.curve = st.curve && st.curve.length > 1 ? st.curve : simCurveOf(r, SIM.strat);
  if ((!SIM.curve || SIM.curve.length < 2) && r.best) SIM.curve = r.best.curve || [];
  SIM.bh = (r.buy_hold && r.buy_hold.curve) || [];
  SIM.dates = r.curve_dates || [];
  SIM.i = SIM.curve.length ? SIM.curve.length - 1 : 0;
  SIM.hover = null;
  SIM.playing = false;
  if (SIM.raf) { cancelAnimationFrame(SIM.raf); SIM.raf = null; }
  const range = document.getElementById('sim-range');
  if (range) { range.min = '0'; range.max = String(Math.max(0, SIM.curve.length - 1)); range.value = String(SIM.i); }
  const ss = document.getElementById('sim-strat');
  if (ss) { ss.value = SIM.strat; }
  if (SIM._fillStrat) { SIM._fillStrat(); if (ss) ss.value = SIM.strat; }
  simUpdatePills();
  simUpdateNow();
  simRender();
}
function simLoad(idx, keepStrat, preloadedDetail) {
  if (!SO.items || !SO.items.length) return;
  SIM.stockIdx = Math.max(0, Math.min(SO.items.length - 1, idx || 0));
  const summary = SO.items[SIM.stockIdx];
  const sel = document.getElementById('sim-stock');
  if (sel) sel.value = String(SIM.stockIdx);
  const apply = function (r) {
    SIM.detail = r;
    const names = (r.strategies || []).map(function (x) { return x.name; });
    if (!keepStrat || names.indexOf(SIM.strat) < 0) {
      SIM.strat = (r.best && r.best.name) || (names.indexOf('buy_hold') >= 0 ? 'buy_hold' : names[0]) || '';
    }
    simApplyStrategy();
  };
  if (preloadedDetail) { apply(preloadedDetail); return; }
  if (window.SO_DETAILS && window.SO_DETAILS[summary.symbol]) { apply(window.SO_DETAILS[summary.symbol]); return; }
  SIM.detail = null;
  SIM.curve = []; SIM.bh = []; SIM.dates = [];
  const box = document.getElementById('sim-stats');
  if (box) box.innerHTML = '<div class="so-sim-stat" style="grid-column:1/-1;"><div class="k">正在加载</div><div class="v" style="font-size:13px;">正在加载 ' + esc(summary.name) + ' 的历史模拟数据…</div></div>';
  const now = document.getElementById('sim-now');
  if (now) now.innerHTML = '正在加载…';
  const pills = document.getElementById('sim-pills');
  if (pills) pills.innerHTML = '';
  loadStockDetail(summary.symbol, function (r) {
    if (SIM.stockIdx !== idx) return;
    apply(r);
    if (state.open === idx) renderDetail(idx, r);
  }, function (err) {
    if (box) box.innerHTML = '<div class="so-sim-stat" style="grid-column:1/-1;"><div class="k">加载失败</div><div class="v" style="font-size:13px;">' + esc(err) + '</div></div>';
  });
}
function simSetStrategy(name) {
  if (!name || name === SIM.strat) return;
  SIM.strat = name;
  simApplyStrategy();
}
function simTogglePlay() {
  if (!SIM.curve || SIM.curve.length < 2) return;
  if (SIM.playing) { SIM.playing = false; if (SIM.raf) cancelAnimationFrame(SIM.raf); SIM.raf = null; simRender(); return; }
  if (SIM.i >= SIM.curve.length - 1) SIM.i = 0;
  SIM.playing = true; SIM.lastTs = 0;
  simRender();
  SIM.raf = requestAnimationFrame(simTick);
}
function simTick(ts) {
  if (!SIM.playing) return;
  if (!SIM.lastTs) SIM.lastTs = ts;
  const dt = Math.min(90, ts - SIM.lastTs);
  SIM.lastTs = ts;
  const n = SIM.curve.length;
  SIM.i = Math.min(n - 1, SIM.i + dt / 1000 * (n / 4.2) * SIM.speed);
  const range = document.getElementById('sim-range');
  if (range) range.value = String(Math.round(SIM.i));
  simRender();
  if (SIM.i >= n - 1) { SIM.i = n - 1; SIM.playing = false; SIM.raf = null; simRender(); return; }
  SIM.raf = requestAnimationFrame(simTick);
}
function simInit() {
  if (!SO.items || !SO.items.length) return;
  const sel = document.getElementById('sim-stock');
  if (sel) {
    sel.innerHTML = SO.items.map(function (r, k) {
      return '<option value="' + k + '">' + esc(r.name) + '（' + esc(r.symbol) + '）· ' + esc((r.best && r.best.label) || '') + '</option>';
    }).join('');
    sel.onchange = function () { openStock(parseInt(sel.value, 10), false); };
  }
  const ss = document.getElementById('sim-strat');
  if (ss) {
    const fillStrat = function () {
      const r = SIM.detail || {};
      ss.innerHTML = (r.strategies || []).map(function (st) {
        return '<option value="' + esc(st.name) + '">' + esc(st.label) + (st.is_best ? ' ★综合最优' : '') + (st.is_best_return ? ' · 收益最高' : '') + '</option>';
      }).join('');
    };
    fillStrat();
    SIM._fillStrat = fillStrat;
    ss.onchange = function () { simSetStrategy(ss.value); };
  }
  const pills = document.getElementById('sim-pills');
  if (pills) pills.addEventListener('click', function (ev) {
    const b = ev.target.closest('[data-sname]'); if (b) simSetStrategy(b.getAttribute('data-sname'));
  });
  const play = document.getElementById('sim-play');
  if (play) play.onclick = simTogglePlay;
  const reset = document.getElementById('sim-reset');
  if (reset) reset.onclick = function () { SIM.playing = false; if (SIM.raf) cancelAnimationFrame(SIM.raf); SIM.raf = null; SIM.i = Math.max(0, SIM.curve.length - 1); simRender(); };
  const range = document.getElementById('sim-range');
  if (range) range.oninput = function () { SIM.playing = false; if (SIM.raf) cancelAnimationFrame(SIM.raf); SIM.raf = null; SIM.i = parseFloat(range.value) || 0; simRender(); };
  const sp = document.getElementById('sim-speed');
  if (sp) sp.onchange = function () { SIM.speed = parseFloat(sp.value) || 1; };
  const cv = document.getElementById('sim-canvas');
  if (cv) {
    const idxFromEvent = function (ev) {
      const rect = cv.getBoundingClientRect();
      const lay = SIM.layout || {x0: 42, x1: rect.width - 12};
      const x = (ev.clientX - rect.left) * ((SIM.layout ? SIM.layout.W / rect.width : 1));
      const ratio = (x - lay.x0) / Math.max(1, lay.x1 - lay.x0);
      return {idx: Math.max(0, Math.min(1, ratio)) * (SIM.curve.length - 1), cx: ev.clientX - rect.left};
    };
    cv.addEventListener('mousemove', function (ev) {
      if (!SIM.curve || SIM.curve.length < 2) return;
      const p = idxFromEvent(ev);
      SIM.hover = p.idx;
      const n = SIM.curve.length, i = Math.round(p.idx);
      const v = SIM.curve[i], b = SIM.bh && SIM.bh.length > 1 ? SIM.bh[Math.round((i / (n - 1)) * (SIM.bh.length - 1))] : null;
      const tip = document.getElementById('sim-tip');
      if (tip) {
        tip.style.display = 'block';
        tip.innerHTML = esc(simDateAt(i, n)) + '<br><b style="color:#5eead4;">策略 ' + v.toFixed(2) + '（' + pct((v - 1) * 100, 1) + '）</b>' + (b != null ? '<br>买入持有 ' + b.toFixed(2) + '（' + pct((b - 1) * 100, 1) + '）' : '');
        const wrapW = cv.parentElement.clientWidth;
        const left = Math.max(8, Math.min(wrapW - 170, p.cx + 12));
        tip.style.left = left + 'px';
        tip.style.top = '12px';
      }
      simDraw();
    });
    cv.addEventListener('mouseleave', function () {
      SIM.hover = null;
      const tip = document.getElementById('sim-tip'); if (tip) tip.style.display = 'none';
      simDraw();
    });
    cv.addEventListener('click', function (ev) {
      if (!SIM.curve || SIM.curve.length < 2) return;
      const p = idxFromEvent(ev);
      SIM.playing = false; if (SIM.raf) cancelAnimationFrame(SIM.raf); SIM.raf = null;
      SIM.i = Math.round(p.idx); simRender();
    });
  }
  window.addEventListener('resize', function () { if (document.getElementById('sim-canvas')) simDraw(); });
  simLoad(0, false);
}

function resetTableFilter() {
  state.tier = 'all';
  state.q = '';
  const qEl = document.getElementById('so-search');
  if (qEl) qEl.value = '';
  document.querySelectorAll('.so-tier-btn').forEach(function (x) { x.classList.toggle('on', x.getAttribute('data-tier') === 'all'); });
}
function openStock(idx, scrollToDetail) {
  if (!SO.items || !SO.items[idx]) return;
  const summary = SO.items[idx];
  state.open = idx;
  renderTable();
  const token = ++detailLoadToken;
  const detailEl = document.getElementById('so-detail');
  if (detailEl) detailEl.innerHTML = '<div class="so-hint">正在加载 <b>' + esc(summary.name) + '（' + esc(summary.symbol) + '）</b> 的多策略回测与历史模拟…</div>';
  loadStockDetail(summary.symbol, function (r) {
    if (token !== detailLoadToken) return;
    renderDetail(idx, r);
    if (document.getElementById('so-sim')) simLoad(idx, true, r);
    if (scrollToDetail) {
      const el = document.getElementById('so-detail');
      if (el) el.scrollIntoView({behavior: 'smooth', block: 'start'});
    }
  }, function (err) {
    if (token !== detailLoadToken) return;
    if (detailEl) detailEl.innerHTML = '<div class="so-hint">加载 ' + esc(summary.name) + ' 的详情失败：' + esc(err) + '。请刷新页面或稍后重试。</div>';
  });
}

function findStocks(q) {
  q = String(q || '').trim().toLowerCase();
  if (!q) return [];
  const exact = [], partial = [];
  SO.items.forEach(function (r, i) {
    const sym = String(r.symbol || '').toLowerCase();
    const nm = String(r.name || '').toLowerCase();
    if (sym === q || nm === q) exact.push(i);
    else if (sym.indexOf(q) >= 0 || nm.indexOf(q) >= 0) partial.push(i);
  });
  return exact.concat(partial).slice(0, 12);
}
function runQuickSearch() {
  const inp = document.getElementById('so-quick-input');
  const msg = document.getElementById('so-quick-msg');
  if (!inp || !msg) return;
  const q = inp.value.trim();
  if (!q) { msg.innerHTML = '请输入股票代码或名称，例如 600519、茅台、招商银行。'; return; }
  const matches = findStocks(q);
  if (matches.length === 1) {
    const r = SO.items[matches[0]];
    msg.innerHTML = '已找到 <b>' + esc(r.name) + '（' + esc(r.symbol) + '）</b>：综合最优是 <b>' + esc((r.best || {}).label || '—') + '</b>，下面展示完整对比和历史模拟。';
    resetTableFilter();
    openStock(matches[0], true);
    return;
  }
  if (matches.length > 1) {
    msg.innerHTML = '找到 ' + matches.length + ' 只，请点一个：<div class="so-quick-matches">' +
      matches.map(function (idx) {
        const r = SO.items[idx];
        return '<button type="button" class="so-quick-match" data-idx="' + idx + '">' + esc(r.name) + ' · ' + esc(r.symbol) + '</button>';
      }).join('') + '</div>';
    return;
  }
  const skipped = (SO.skipped || []).filter(function (x) {
    return String(x.symbol) === q || String(x.name || '').toLowerCase().indexOf(q.toLowerCase()) >= 0;
  });
  if (skipped.length) {
    const sk = skipped[0];
    msg.innerHTML = '<b>' + esc(sk.name) + '（' + esc(sk.symbol) + '）</b> 在股票池里，但暂时不能回测：' + esc(sk.reason || '历史数据不足');
    return;
  }
  msg.innerHTML = '当前股票池没有找到“' + esc(q) + '”。目前覆盖 ' + SO.items.length + ' 只有足够历史的 A 股，可以换代码或名称再试。';
}

document.getElementById('so-tbody').addEventListener('click', function (ev) {
  const tr = ev.target.closest('tr[data-idx]');
  if (!tr) return;
  const idx = parseInt(tr.getAttribute('data-idx'), 10);
  if (state.open === idx) { state.open = null; renderDetail(null); renderTable(); return; }
  openStock(idx, true);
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
var qi = document.getElementById('so-quick-input');
var qb = document.getElementById('so-quick-btn');
if (qi && qb) {
  qb.addEventListener('click', runQuickSearch);
  qi.addEventListener('keydown', function (ev) { if (ev.key === 'Enter') { ev.preventDefault(); runQuickSearch(); } });
}
var qm = document.getElementById('so-quick-msg');
if (qm) qm.addEventListener('click', function (ev) {
  const b = ev.target.closest('.so-quick-match');
  if (!b) return;
  const idx = parseInt(b.getAttribute('data-idx'), 10);
  if (!isNaN(idx)) { resetTableFilter(); openStock(idx, true); }
});
var qc = document.getElementById('so-quick-chips');
if (qc) {
  ['600519', '600938', '601818', '601658', '000001', '600036'].forEach(function (sym) {
    const hit = SO.items.find(function (r) { return String(r.symbol) === sym; });
    if (!hit) return;
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'so-quick-chip'; b.setAttribute('data-sym', sym);
    b.textContent = hit.name + ' ' + sym;
    b.addEventListener('click', function () {
      if (qi) qi.value = sym;
      runQuickSearch();
    });
    qc.appendChild(b);
  });
}
document.querySelectorAll('.so-tier-btn').forEach(function (x) { x.classList.toggle('on', x.getAttribute('data-tier') === state.tier); });
renderTable();
if (SO.items.length) renderDetail(null);
if (SO.items.length && document.getElementById('so-sim')) simInit();
"""


def _downsample(seq: List[float], max_points: int = 80) -> List[float]:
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


def _compact_st(st: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "name": st.get("name"),
        "label": st.get("label"),
        "category": st.get("category"),
        "params_text": st.get("params_text"),
        "oos": st.get("oos"),
        "score": st.get("score"),
        "current": st.get("current"),
        "is_best": bool(st.get("is_best")),
        "is_best_return": bool(st.get("is_best_return")),
        "curve": _downsample(st.get("curve") or [], 90),
    }


def _full_item(r: Dict[str, Any]) -> Dict[str, Any]:
    best = r.get("best") or {}
    br = r.get("best_return") or {}
    bh = r.get("buy_hold") or {}
    return {
        "symbol": r.get("symbol"),
        "name": r.get("name"),
        "sector_name": r.get("sector_name"),
        "report_href": r.get("report_href"),
        "rating": r.get("rating"),
        "overall_score": r.get("overall_score"),
        "latest_price": r.get("latest_price"),
        "latest_date": r.get("latest_date"),
        "data": r.get("data"),
        "trust": r.get("trust"),
        "verdict": r.get("verdict"),
        "best": {
            "name": best.get("name"), "label": best.get("label"), "category": best.get("category"),
            "params_text": best.get("params_text"), "oos": best.get("oos"), "score": best.get("score"),
            "current": best.get("current"), "folds": best.get("folds") or [],
            "curve": _downsample(best.get("curve") or [], 90),
        },
        "best_return": {
            "name": br.get("name"), "label": br.get("label"),
            "params_text": br.get("params_text"), "oos": br.get("oos"), "score": br.get("score"),
            "current": br.get("current"),
        },
        "buy_hold": {
            "label": bh.get("label"), "params_text": bh.get("params_text"),
            "oos": bh.get("oos"), "score": bh.get("score"), "current": bh.get("current"),
            "curve": _downsample(bh.get("curve") or [], 90),
        },
        "curve_dates": r.get("curve_dates") or [],
        "strategies": [_compact_st(st) for st in (r.get("strategies") or [])],
    }


def _summary_item(it: Dict[str, Any]) -> Dict[str, Any]:
    out = {k: v for k, v in it.items() if k not in ("strategies", "curve_dates")}
    best = dict(it.get("best") or {})
    best.pop("folds", None)
    best.pop("curve", None)
    bh = dict(it.get("buy_hold") or {})
    bh.pop("curve", None)
    out["best"] = best
    out["best_return"] = dict(it.get("best_return") or {})
    out["buy_hold"] = bh
    return out


def write_stock_opt_details(res: Dict[str, Any], out_root: Any) -> int:
    import shutil
    out_dir = Path(out_root) / "stock_opt_data"
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    count = 0
    for r in res.get("results") or []:
        sym = str(r.get("symbol") or "")
        if not sym:
            continue
        full = _full_item(r)
        blob = json.dumps(full, ensure_ascii=False, separators=(",", ":"))
        blob = blob.replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
        p = out_dir / f"{sym}.js"
        p.write_text("window.SO_DETAILS=window.SO_DETAILS||{};window.SO_DETAILS[" + json.dumps(sym) + "]=" + blob + ";", encoding="utf-8")
        count += 1
    return count


def _payload(res: Dict[str, Any]) -> Dict[str, Any]:
    items = []
    for r in res.get("results") or []:
        items.append(_summary_item(_full_item(r)))

    results = res.get("results") or []
    order = (res.get("assumptions") or {}).get("strategy_order") or []
    smeta = (res.get("assumptions") or {}).get("strategy_meta") or {}
    agg: List[Dict[str, Any]] = []
    for name in order:
        pairs = []
        for r in results:
            st = next((x for x in (r.get("strategies") or []) if x.get("name") == name), None)
            if st:
                pairs.append((r, st))
        if not pairs:
            continue
        meta = smeta.get(name) or {}
        anns = [st["oos"]["ann_pct"] for _, st in pairs]
        mdds = [st["oos"]["max_drawdown_pct"] for _, st in pairs]
        exps = [st["oos"]["exposure_pct"] for _, st in pairs]
        shs = [st["oos"]["sharpe"] for _, st in pairs]
        scores = [st["score"] for _, st in pairs]
        beat_bh = sum(1 for r, st in pairs if st["oos"]["ann_pct"] > ((r.get("buy_hold") or {}).get("oos") or {}).get("ann_pct", -999))
        agg.append(
            {
                "name": name,
                "label": meta.get("label") or name,
                "category": meta.get("category") or "",
                "rules": meta.get("rules") or "",
                "sizing": meta.get("sizing") or "",
                "source": meta.get("source") or "",
                "source_url": meta.get("source_url") or "",
                "count": len(pairs),
                "wins_best": sum(1 for _, st in pairs if st.get("is_best")),
                "wins_return": sum(1 for _, st in pairs if st.get("is_best_return")),
                "avg_ann": round(mean(anns), 2),
                "med_ann": round(median(anns), 2),
                "avg_mdd": round(mean(mdds), 2),
                "avg_exposure": round(mean(exps), 1),
                "avg_sharpe": round(mean(shs), 2),
                "avg_score": round(mean(scores), 2),
                "beat_bh": beat_bh,
                "beat_bh_pct": round(100.0 * beat_bh / len(pairs), 1),
            }
        )
    agg.sort(key=lambda x: (-x["wins_best"], -x["avg_score"]))

    a_res = [r for r in results if (r.get("trust") or {}).get("tier") == "A"]
    a_best_ann = [((r.get("best") or {}).get("oos") or {}).get("ann_pct") for r in a_res]
    a_best_ann = [x for x in a_best_ann if x is not None]
    a_bh_ann = [((r.get("buy_hold") or {}).get("oos") or {}).get("ann_pct") for r in a_res]
    a_bh_ann = [x for x in a_bh_ann if x is not None]
    a_beat_score = sum(1 for r in a_res if ((r.get("best") or {}).get("score", -999) > ((r.get("buy_hold") or {}).get("score", -999))))
    a_beat_ann = sum(1 for r in a_res if (((r.get("best") or {}).get("oos") or {}).get("ann_pct", -999) > ((r.get("buy_hold") or {}).get("oos") or {}).get("ann_pct", -999)))
    best_counts = {}
    ret_counts = {}
    for r in results:
        bl = (r.get("best") or {}).get("label") or "—"
        rl = (r.get("best_return") or {}).get("label") or "—"
        best_counts[bl] = best_counts.get(bl, 0) + 1
        ret_counts[rl] = ret_counts.get(rl, 0) + 1
    top_best = sorted(best_counts.items(), key=lambda x: -x[1])
    top_ret = sorted(ret_counts.items(), key=lambda x: -x[1])
    summary = {
        "count": len(results),
        "a": len(a_res),
        "b": len([r for r in results if (r.get("trust") or {}).get("tier") == "B"]),
        "c": len([r for r in results if (r.get("trust") or {}).get("tier") == "C"]),
        "skipped": len(res.get("skipped") or []),
        "a_best_ann_median": round(median(a_best_ann), 2) if a_best_ann else None,
        "a_bh_ann_median": round(median(a_bh_ann), 2) if a_bh_ann else None,
        "a_beat_score": a_beat_score,
        "a_beat_ann": a_beat_ann,
        "top_best": top_best,
        "top_ret": top_ret,
        "strategies_count": len(order),
        "generated_from": res.get("generated_from") or "",
    }
    return {
        "items": items,
        "summary": summary,
        "assumptions": res.get("assumptions") or {},
        "strategy_meta": smeta,
        "aggregate": agg,
        "detail_base": "stock_opt_data/",
        "skipped": [
            {
                "symbol": s.get("symbol"),
                "name": s.get("name"),
                "reason": s.get("reason") or "上市时间较短，历史不足 840 个交易日，无法完成走步回测",
            }
            for s in (res.get("skipped") or [])
        ],
    }


def _pct_txt(x: Any) -> str:
    if x is None:
        return "—"
    try:
        v = float(x)
    except (TypeError, ValueError):
        return "—"
    return f"{v:+.1f}%" if v != 0 else "0.0%"


def _agg_table(agg: List[Dict[str, Any]]) -> str:
    rows = []
    for a in agg:
        src = ""
        if a.get("source_url"):
            src = f'<div class="src"><a href="{_esc(a["source_url"])}" target="_blank" rel="noopener">{_esc(a["source"] or "来源")} ↗</a></div>'
        else:
            src = f'<div class="src">{_esc(a.get("source") or "")}</div>'
        rows.append(
            f"""<tr>
<td><b>{_esc(a['label'])}</b><div class="src">{_esc(a['name'])}</div></td>
<td><b>{_esc(a['category'])}</b><div class="src">{_esc(a['rules'])}</div></td>
<td class="src">{_esc(a['sizing'])}</td>
<td class="src">{src}</td>
<td><b>{a['wins_best']}</b> / {a['count']}</td>
<td>{a['wins_return']}</td>
<td><b>{_pct_txt(a['avg_ann'])}</b><div class="src">中位 {_pct_txt(a['med_ann'])}</div></td>
<td>{a['avg_mdd']:.1f}%</td>
<td>{a['avg_exposure']:.1f}%</td>
<td>{a['avg_sharpe']:.2f}</td>
<td>{a['avg_score']:+.1f}</td>
<td>{a['beat_bh_pct']:.0f}%<div class="src">{a['beat_bh']}/{a['count']} 只</div></td>
</tr>"""
        )
    return "".join(rows)


def render_stock_opt_page(res: Dict[str, Any], updated_at: str = "") -> str:
    if not res.get("ok"):
        body = f"""
{_header("index.html", "返回首页", "单股策略回测")}
<style>{_EXTRA_CSS}{_SO_CSS}</style>
<div class="cp-wrap"><div class="cp-h1">🎯 单股策略回测：每只股票用什么策略最好</div>
<div class="cp-warn">暂未生成回测结果：{_esc(str(res.get('reason') or '缺少长历史日线数据，请先运行 fetch_long_kline.py 拉取 .cache/long_kline/'))}。</div>
<div class="cp-box" style="margin-top:12px;"><h4>怎么恢复</h4><div class="cp-sub" style="line-height:1.9;">1）运行 <code>python fetch_long_kline.py</code> 拉取全部 A 股前复权长历史日线；<br>2）运行 <code>python -m stock_research.strategies.per_stock_opt --jobs 6 --refresh</code> 预计算逐股结果；<br>3）运行 <code>python build_site.py</code> 重建页面。</div></div></div>"""
        return _page("单股策略回测 · AlphaScope", body, "#0f766e")

    payload = _payload(res)
    sm = payload["summary"]
    agg = payload["aggregate"]
    skipped = res.get("skipped") or []
    js = _SO_JS.replace("__SO__", json.dumps(payload, ensure_ascii=False).replace("</", "<\\/"))
    n = sm.get("count") or 0
    a_cnt, b_cnt, c_cnt = sm.get("a") or 0, sm.get("b") or 0, sm.get("c") or 0
    top_best = sm.get("top_best") or []
    top_ret = sm.get("top_ret") or []
    top_best_txt = "、".join(f"{_esc(lbl)} {cnt} 只" for lbl, cnt in top_best[:4]) or "—"
    top_ret_txt = "、".join(f"{_esc(lbl)} {cnt} 只" for lbl, cnt in top_ret[:4]) or "—"
    skipped_html = ""
    no_cache = [s for s in skipped if "尚无长历史日线缓存" in str(s.get("reason") or "")]
    insufficient = [s for s in skipped if s not in no_cache]
    if skipped:
        parts = []
        if no_cache:
            parts.append(f"{len(no_cache)} 只尚无长历史日线缓存（本次长历史缓存只覆盖 {n} 只可回测 A 股，待后续补齐）")
        if insufficient:
            lines = "；".join(f"{_esc(str(s.get('name') or s.get('symbol')))}（{_esc(str(s.get('symbol')))}）：{_esc(str(s.get('reason') or '历史不足'))}" for s in insufficient[:8])
            more = f" 等 {len(insufficient)} 只" if len(insufficient) > 8 else ""
            parts.append(f"{len(insufficient)} 只有效历史不足（{lines}{more}）")
        skipped_html = f'<div class="cp-note">跳过 {len(skipped)} 只：' + "；".join(parts) + '。</div>'

    # 动态结论：不替用户拍脑袋，按全市场统计总结
    best_top_label, best_top_cnt = (top_best[0] if top_best else ("—", 0))
    ret_top_label, ret_top_cnt = (top_ret[0] if top_ret else ("—", 0))
    volatility_note = f"综合最优分布：{top_best_txt}。"
    return_note = f"收益最高分布：{top_ret_txt}。"
    a_note = (
        f"A 类高可信 {a_cnt} 只中：综合最优综合分跑赢买入持有 <b>{sm.get('a_beat_score')}/{a_cnt}</b>，"
        f"样本外年化跑赢买入持有 <b>{sm.get('a_beat_ann')}/{a_cnt}</b>；"
        f"A 类综合最优年化中位数 {_pct_txt(sm.get('a_best_ann_median'))}，同期买入持有中位数 {_pct_txt(sm.get('a_bh_ann_median'))}。"
    )

    body = f"""
{_header("index.html", "返回首页", "单股策略回测")}
<style>{_EXTRA_CSS}{_SO_CSS}</style>
<div class="cp-wrap">
  <div class="cp-h1">🎯 单股策略回测：每只股票用什么策略最好</div>
  <div class="cp-sub">10 类市场常用策略 · 逐股走步样本外回测 · 自动仓位 · 覆盖 {n} 只 A 股</div>
  <p class="cp-lead">输入任意一只股票，系统立刻把它和 10 类常用策略逐一回测对比，自动选出更适合它的做法，并给出可播放、可拖动查看的历史模拟；<b>无需输入仓位、做T次数或资金量</b>。</p>
  <div class="so-quick" id="so-quick">
    <div class="so-quick-title">🔍 输入一只股票，马上看它最适合什么策略</div>
    <div class="so-quick-sub">支持股票代码或名称，例如 600519、茅台、招商银行、中海油、光大银行、邮储银行。系统会回测 10 类策略，自动挑出综合最优，并生成可播放的历史模拟。</div>
    <div class="so-quick-row">
      <input id="so-quick-input" type="search" autocomplete="off" placeholder="输入股票代码或名称，比如 600519 或 招商银行" />
      <button id="so-quick-btn" class="so-btn primary" type="button">开始回测</button>
    </div>
    <div id="so-quick-msg" class="so-quick-msg"></div>
    <div id="so-quick-chips" class="so-quick-chips" aria-label="示例股票"></div>
  </div>
  <div id="so-detail" class="so-detail"><div class="so-hint">在上方输入股票代码或名称开始单股回测；也可以点下方任意一行「展开」，查看这只股票：全部 10 类策略的样本外对比、自动仓位、当前操作、逐折走步明细与净值曲线。</div></div>
  <details class="so-foldbox">
    <summary>规则与边界（点开查看：怎么测、仓位怎么来、结论怎么看）</summary>
    <div class="foldbody">
      <div class="so-concl" style="margin-top:4px;">
        <div class="c"><b>① 怎么测</b><br>每类策略先在历史训练窗选参数，再到之后没见过的区间验证，滚动拼接；信号只用当天收盘前数据，次日开盘成交。</div>
        <div class="c"><b>② 仓位怎么来</b><br>趋势/动量类按波动率目标自动定仓；突破、回踩、均值回归按单笔风险预算；ATR 网格自动 50% 底仓 + 50% 机动仓。</div>
        <div class="c"><b>③ 结论怎么看</b><br><b>综合最优</b> = 风险调整后更稳；<b>收益最高</b> = 只看年化。先看综合分是否跑赢买入持有，再看是否适合自己。</div>
      </div>
      <div class="cp-warn" style="margin-top:10px;">⚠ <b>边界：</b>历史回测不等于未来收益；日线无法还原盘中滑点、涨跌停封板与停牌复牌；做T按“收盘触发、次日开盘成交”保守近似，不假设同日高抛低吸。<b>综合最优</b>按「样本外年化 − 0.5×|最大回撤|」评分，并要求平均仓位 ≥25%、至少调仓 1 次，避免长期空仓取巧；<b>收益最高</b>只看样本外年化。价值/质量/红利因子因缺少历史 point-in-time 财务数据暂未纳入回测。可信度分级：A 类优先（历史 ≥5 年、日均成交额 ≥3 亿、近 3 年无 ST、走步 ≥2 折），B/C 仅作参考。</div>
    </div>
  </details>

  <div class="so-kpis">
    <div class="so-kpi"><div class="k">回测覆盖</div><div class="v">{n} 只 A 股</div><div class="s">跳过 {sm.get('skipped') or 0} 只（历史不足 840 个交易日）</div></div>
    <div class="so-kpi"><div class="k">A 类 · 高可信优先</div><div class="v" style="color:#166534;">{a_cnt} 只</div><div class="s">B 类 {b_cnt} 只 · C 类 {c_cnt} 只</div></div>
    <div class="so-kpi"><div class="k">A 类跑赢买入持有</div><div class="v">{sm.get('a_beat_score')} / {a_cnt}</div><div class="s">按综合分；年化跑赢 {sm.get('a_beat_ann')} / {a_cnt} 只</div></div>
    <div class="so-kpi"><div class="k">A 类样本外年化中位数</div><div class="v">{_pct_txt(sm.get('a_best_ann_median'))}</div><div class="s">综合最优；同期买入持有中位 {_pct_txt(sm.get('a_bh_ann_median'))}</div></div>
    <div class="so-kpi"><div class="k">策略库 / 数据口径</div><div class="v">{sm.get('strategies_count')} 类策略</div><div class="s">前复权 2015→今 · 双边成本 0.14% · 走步 500→250 日 · 生成 {_esc(updated_at or '')}</div></div>
  </div>
  {skipped_html}

  <div class="so-sim" id="so-sim">
    <div class="so-sim-head">
      <div>
        <div class="so-sim-title">▶ 策略动态模拟器 <span class="so-tag">自动参数 · 无需手填</span></div>
        <div class="so-sim-desc">选择股票和策略，点「播放历史」看样本外净值如何随时间变化；拖动时间条可回看任意一天的表现，并与同期买入持有对比。默认加载综合最优策略。</div>
      </div>
      <div class="so-sim-pick">
        <label>股票 <select id="sim-stock" aria-label="选择股票"></select></label>
        <label>策略 <select id="sim-strat" aria-label="选择策略"></select></label>
      </div>
    </div>
    <div class="so-sim-stats" id="sim-stats"></div>
    <div class="so-sim-canvas-wrap">
      <canvas id="sim-canvas" role="img" aria-label="策略样本外净值动态曲线"></canvas>
      <div class="so-sim-tip" id="sim-tip"></div>
    </div>
    <div class="so-sim-controls">
      <button class="so-btn primary" id="sim-play" type="button">▶ 播放历史</button>
      <button class="so-btn" id="sim-reset" type="button">↺ 重置</button>
      <input id="sim-range" type="range" min="0" max="1" value="1" step="1" aria-label="时间轴" />
      <span class="so-sim-date" id="sim-date">—</span>
      <select id="sim-speed" aria-label="播放速度"><option value="0.5">0.5×</option><option value="1" selected>1×</option><option value="2">2×</option><option value="4">4×</option></select>
    </div>
    <div class="so-sim-pills" id="sim-pills"></div>
    <div class="so-sim-now" id="sim-now"></div>
    <div class="so-sim-note">读法：曲线越高代表该策略历史模拟净值越高；回撤是截至当前日期的最大高点回落。播放只是展开展示历史回测，不预测未来收益；仓位与调仓规则均由策略按波动/ATR 自动计算。</div>
  </div>

  <div class="cp-box" style="margin-top:14px;">
    <h4>📚 一、全市场：哪种策略最常成为最优？</h4>
    <div class="so-concl">
      <div class="c"><b>综合最优最多：</b>{_esc(best_top_label)}（{best_top_cnt} 只）。{_esc(volatility_note)}</div>
      <div class="c"><b>收益最高最多：</b>{_esc(ret_top_label)}（{ret_top_cnt} 只）。{_esc(return_note)}</div>
      <div class="c"><b>A 类可信结论：</b>{a_note}</div>
    </div>
    <details class="so-foldbox">
      <summary>查看 10 类策略规则、自动仓位与全市场统计（{n} 只样本）</summary>
      <div class="foldbody">
        <div class="cp-sub" style="line-height:1.75;margin-bottom:6px;">表格按「被选为综合最优次数」排序；每个数字都是对全部 {n} 只 A 股逐股走步样本外回测后的平均值。来源链接可点开查看规则依据。</div>
        <div class="cp-scroll"><table class="cp-t so-research" style="min-width:1320px;">
          <thead><tr>
            <th>策略</th><th>类别与核心规则</th><th>仓位怎么自动定</th><th>调研来源 / 依据</th>
            <th>被选为综合最优</th><th>被选为收益最高</th><th>平均样本外年化</th><th>平均最大回撤</th><th>平均仓位</th><th>平均 Sharpe</th><th>平均综合分</th><th>年化跑赢买入持有</th>
          </tr></thead>
          <tbody>{_agg_table(agg)}</tbody>
        </table></div>
        <div class="cp-note">结论解读：不同股票的最优办法确实不同——没有单一策略在所有股票上胜出。综合分偏好“收益与回撤平衡”，所以低波动/趋势过滤/分批建仓常占优；收益最高则常由买入持有、分批定投或高弹性策略获得，但回撤也更大。单只股票的逐项对比在下方点击展开。</div>
      </div>
    </details>
  </div>

  <div class="cp-box" style="margin-top:14px;">
    <h4>🔎 二、逐股结果：每只股票什么办法最好</h4>
    <div class="so-toolbar">
      <div class="so-tiers">
        <button type="button" class="so-tier-btn a" data-tier="A">A 高可信 {a_cnt}</button>
        <button type="button" class="so-tier-btn b" data-tier="B">B 中等 {b_cnt}</button>
        <button type="button" class="so-tier-btn c" data-tier="C">C 低可信 {c_cnt}</button>
        <button type="button" class="so-tier-btn" data-tier="all">全部 {n}</button>
      </div>
      <input id="so-search" type="search" placeholder="搜索代码 / 名称 / 行业 / 策略，例如 600519、茅台、波动率、网格" />
      <select id="so-sort" title="排序方式">
        <option value="default">默认：可信度 → 综合分</option>
        <option value="best_score">综合最优 · 综合分（高→低）</option>
        <option value="best_ann">综合最优 · 年化（高→低）</option>
        <option value="best_mdd">综合最优 · 回撤（小→大）</option>
        <option value="ret_ann">收益最高 · 年化（高→低）</option>
        <option value="bh_ann">买入持有 · 年化（高→低）</option>
        <option value="years">历史长度（长→短）</option>
        <option value="symbol">代码</option>
      </select>
      <label><input type="checkbox" id="so-beat" /> 仅看综合最优综合分跑赢买入持有</label>
      <span class="cnt" id="so-count" style="font-size:12px;color:#64748b;"></span>
    </div>
    <div class="cp-scroll"><table class="cp-t" id="so-table" style="min-width:1420px;">
      <thead><tr>
        <th>标的</th>
        <th>可信度 / 数据质量</th>
        <th>综合最优策略（自动仓位）</th>
        <th>收益最高策略</th>
        <th>同期买入持有（基准）</th>
        <th>当前自动操作（按综合最优）</th>
        <th></th>
      </tr></thead>
      <tbody id="so-tbody"><tr><td colspan="7"><div class="so-empty">加载中…</div></td></tr></tbody>
    </table></div>
  </div>

  <div class="cp-2col" style="margin-top:18px;">
    <div class="cp-box"><h4>🧠 三、方法与为什么可信</h4>
      <ul class="sc-risk-list">
        <li><b>先调研再回测：</b>策略来自公开研究与经典规则（均线趋势研报、海龟交易原版规则、Jegadeesh &amp; Titman 动量、AQR 价值/动量/质量、A 股反转强于动量、RSI/布林均值回归、ATR 网格做T等），不是凭空捏造参数。</li>
        <li><b>逐股独立计算：</b>每只股票用自己的长历史日线、自己的波动率和 ATR 自动定仓；同一套规则在 {n} 只股票上分别走步验证，再横向汇总“哪类办法在哪些股票胜出”。</li>
        <li><b>走步样本外：</b>预热 280 日后，每折用前 500 个交易日（约 2 年）为每个策略族挑参数，再在随后 250 个交易日（约 1 年）做样本外测试，滚动向前拼接；买入持有与定投按同一段样本外区间连续回测作为基准。</li>
        <li><b>无前视：</b>信号只用当天收盘及之前数据，下一交易日开盘成交；A 股 T+1（次日开盘可卖）；双边成本 0.14%；停牌/无效行剔除；闲置现金年化 1.5%。</li>
        <li><b>结论不替你拍脑袋：</b>同时给出综合最优（风险调整）与收益最高（纯收益），并把 10 类策略的指标、当前信号、触发价/止损价全部摊开；若综合最优就是买入持有，页面会直接说明。</li>
      </ul></div>
    <div class="cp-box"><h4>📐 四、口径、自动仓位规则与局限</h4>
      <ul class="sc-risk-list">
        <li><b>自动仓位：</b>趋势/动量/双均线/MACD/时序动量/波动率目标持有 → 目标年化波动 20% ÷ 近 60 日实际波动率（上限 100%）；海龟/回踩/均值回归 → 单笔风险 2% ÷ (2×ATR/价格)（上限 100%）；ATR 网格做T → 策略内固定 50% 底仓 + 50% 机动仓；分批定投 → 每 21 个交易日加仓约 1/12 目标仓位。用户不需要输入任何仓位或做T次数。</li>
        <li><b>做T建模：</b>日线无法知道盘中先跌后涨还是先涨后跌，所以 ATR 网格做T只按“收盘触发、次日开盘成交”做波段模拟，不假设同日高抛低吸；真实盘中做T结果会受滑点、手续费和成交顺序影响，常比回测保守。</li>
        <li><b>未纳入回测的策略：</b>价值、质量、红利、低估值等基本面策略在学术与业界长期有效，但需要历史 point-in-time 财务与分红数据；本地仅有当前财务快照，若硬套会产生前视偏差，因此本轮只做价量策略回测，基本面策略仅作为研报里的辅助维度。</li>
        <li><b>复用：</b>单只 <code>python -m stock_research.strategies.per_stock_opt --symbol 600519 --refresh</code>；全量 <code>--jobs 6 --refresh</code>；缓存 <code>.cache/stock_opt/A_*.json</code>；页面由 <code>build_site.py</code> 重建。</li>
        <li><b>下一步可继续优化：</b>接入历史财务/分红做价值红利回测、组合层面分配资金（避免单股集中）、把当前信号每日留痕做“预测 vs 事后”对账、以及分钟级数据验证做T成交顺序。</li>
      </ul></div>
  </div>

  <div class="cp-lim"><h3>⚠ 必须知道的局限与风险</h3>
    <ol>
      <li><b>回测≠未来：</b>走步样本外只是历史规律，宏观、政策、行业景气与公司基本面变化会让历史规律失效；尤其 A 股风格切换快，过去 10 年最优不代表未来 1 年仍最优。</li>
      <li><b>日线级别限制：</b>无法模拟盘中滑点、涨跌停封板买不进/卖不出、停牌复牌跳空与冲击成本；做T只能保守近似，无法还原真实盘中先后顺序。</li>
      <li><b>单只股票测算≠组合建议：</b>逐股结论默认把全部资金放在这一只股票上比较策略，不是让你满仓单押；实盘需考虑仓位分散、相关性和个人风险承受力。</li>
      <li><b>综合分是人为口径：</b>“年化 − 0.5×|最大回撤|”只是把收益与回撤折成一个排序分，不是唯一真理；页面同时给出收益最高、Calmar、Sharpe、回撤与平均仓位，供你按自己的目标取舍。</li>
      <li><b>数据与生成时间：</b>baostock 前复权日线有延迟或个别缺口，页面生成时间 {_esc(updated_at or '')}；结果以生成时缓存为准，不构成投资建议。</li>
    </ol></div>

  <div class="cp-foot">数据来源：baostock / 新浪证券前复权日线长历史缓存（.cache/long_kline/）+ 本地逐股多策略走步回测缓存（.cache/stock_opt/）；页面由本地量化引擎生成，生成时间 {_esc(updated_at or '')}。共回测 {n} 只 A 股（A {a_cnt} / B {b_cnt} / C {c_cnt}），跳过 {sm.get('skipped') or 0} 只。历史回测不构成投资建议。</div>
</div>
<script>{js}</script>
"""
    return _page("单股策略回测 · AlphaScope", body, "#0f766e")