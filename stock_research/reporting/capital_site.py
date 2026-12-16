"""3000 万组合方案页面（capital.html）。

把 `strategies/capital_plan.py` 算出的四股组合建仓梯子、做T价位、股息/做T收益预算、
保本纪律渲染为静态页。页面只展示固定组合方案，不再重复提供手动调参计算器
（单股计算与自动参数见 stock_calc.html）。
"""

from __future__ import annotations

import json
from html import escape as _esc
from typing import Any, Dict, List, Optional

from .sector_site import _header, _page

_EXTRA_CSS = """
.cp-wrap{max-width:1240px;margin:0 auto;padding:26px 22px 60px;}
.cp-h1{font-size:26px;font-weight:800;letter-spacing:-.4px;margin:6px 0 6px;}
.cp-sub{font-size:13.5px;font-weight:700;color:#334155;margin-bottom:8px;}
.cp-lead{font-size:13.5px;line-height:1.75;color:#475569;max-width:1000px;}
.cp-warn{background:#fffbeb;border:1px solid #fde68a;border-radius:12px;padding:12px 16px;font-size:12.5px;line-height:1.75;color:#78350f;margin:14px 0 4px;}
.cp-kpis{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:12px;margin:18px 0 8px;}
.cp-alloc{background:#fff;border:1px solid #e6eaf2;border-radius:14px;padding:12px 15px 11px;margin:4px 0 8px;}
.cp-alloc-title{font-size:12.5px;font-weight:800;color:#0f172a;display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;}
.cp-alloc-title span{font-weight:600;color:#94a3b8;font-size:11px;}
.cp-alloc-bar{display:flex;height:22px;border-radius:8px;overflow:hidden;margin-top:9px;background:#eef2f7;}
.cp-alloc-seg{height:100%;display:flex;align-items:center;justify-content:center;font-size:10px;font-weight:800;color:#fff;white-space:nowrap;min-width:2px;}
.cp-alloc-legend{display:flex;gap:12px;flex-wrap:wrap;margin-top:8px;font-size:11px;color:#475569;}
.cp-alloc-legend i{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:4px;vertical-align:1px;}
.cp-kpi{background:#fff;border:1px solid #e6eaf2;border-radius:14px;padding:14px 16px;box-shadow:0 1px 2px rgba(15,23,42,.04);border-top:3px solid var(--c,#2563eb);}
.cp-kpi .k{font-size:11.5px;color:#64748b;font-weight:700;letter-spacing:.3px;}
.cp-kpi .v{font-size:19px;font-weight:800;margin-top:6px;color:#0f172a;font-variant-numeric:tabular-nums;}
.cp-kpi .n{font-size:11.5px;color:#94a3b8;margin-top:4px;line-height:1.5;}
.cp-h2{font-size:18px;font-weight:800;margin:38px 0 8px;display:flex;align-items:center;gap:9px;flex-wrap:wrap;}
.cp-h2 .bar{width:4px;height:18px;border-radius:2px;background:var(--c,#2563eb);}
.cp-h2 .tag{font-size:11.5px;font-weight:600;color:#64748b;background:#eef2f8;padding:2px 8px;border-radius:999px;}
.cp-note{font-size:12.5px;color:#64748b;line-height:1.75;margin:0 0 12px;max-width:1020px;}
.cp-scroll{overflow-x:auto;background:#fff;border:1px solid #e6eaf2;border-radius:14px;}
table.cp-t{border-collapse:collapse;width:100%;font-size:12.5px;min-width:880px;}
table.cp-t th{background:#f7f9fc;color:#64748b;font-weight:700;text-align:left;padding:9px 10px;white-space:nowrap;border-bottom:1px solid #e6eaf2;}
table.cp-t td{padding:9px 10px;border-bottom:1px solid #f1f4f9;vertical-align:top;color:#334155;line-height:1.55;}
table.cp-t tr:last-child td{border-bottom:none;}
table.cp-t td.r,table.cp-t th.r{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap;}
table.cp-t td.c,table.cp-t th.c{text-align:center;white-space:nowrap;}
table.cp-t tr.total td{background:#f8fafc;font-weight:800;}
.cp-nm{font-weight:800;color:#0f172a;text-decoration:none;}
.cp-nm:hover{text-decoration:underline;}
.cp-muted{color:#94a3b8;font-size:11px;line-height:1.5;margin-top:2px;}
.up{color:#dc2626;} .down{color:#059669;} .muted{color:#94a3b8;}
.cp-pill{display:inline-block;font-size:10.5px;font-weight:800;padding:1px 7px;border-radius:999px;white-space:nowrap;background:#eef2f8;color:#475569;}
.cp-pill.buy{background:#fee2e2;color:#b91c1c;}
.cp-pill.hold{background:#fef3c7;color:#b45309;}
.cp-pill.watch{background:#e0e7ff;color:#3730a3;}
.cp-pill.ok{background:#dcfce7;color:#166534;}
.cp-calc{background:#fff;border:1px solid #dbeafe;border-radius:16px;padding:16px 18px;margin-top:14px;box-shadow:0 2px 10px rgba(37,99,235,.06);}
.cp-calc h3{margin:0 0 4px;font-size:14.5px;font-weight:800;color:#1e3a8a;}
.cp-calc .hint{font-size:11.5px;color:#94a3b8;margin-bottom:10px;}
.cp-calc-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;align-items:end;}
.cp-field label{display:block;font-size:11px;font-weight:700;color:#64748b;margin-bottom:4px;}
.cp-field input{width:100%;box-sizing:border-box;border:1px solid #cbd5e1;border-radius:9px;padding:7px 9px;font-size:13px;font-family:inherit;color:#0f172a;background:#fff;}
.cp-field input:focus{outline:2px solid #93c5fd;border-color:#3b82f6;}
.cp-field .unit{font-size:10.5px;color:#94a3b8;margin-top:2px;}
.cp-calc-out{display:grid;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:8px;margin-top:12px;padding-top:12px;border-top:1px dashed #dbeafe;}
.cp-out{background:#f8fafc;border:1px solid #eef2f8;border-radius:10px;padding:8px 11px;}
.cp-out .k{font-size:10.5px;color:#64748b;font-weight:700;}
.cp-out .v{font-size:16px;font-weight:800;margin-top:2px;color:#0f172a;font-variant-numeric:tabular-nums;}
.cp-out .n{font-size:10.5px;color:#94a3b8;margin-top:2px;line-height:1.4;}
.cp-calc-warn{font-size:12px;color:#b45309;margin-top:8px;display:none;}
.cp-card{background:#fff;border:1px solid #e6eaf2;border-radius:16px;padding:16px 18px;margin:12px 0;box-shadow:0 1px 2px rgba(15,23,42,.04);border-left:5px solid var(--c,#2563eb);}
.cp-card-head{display:flex;justify-content:space-between;align-items:flex-start;gap:10px;flex-wrap:wrap;}
.cp-card-title{font-size:18px;font-weight:800;color:#0f172a;display:flex;align-items:center;gap:8px;flex-wrap:wrap;}
.cp-card-price{font-size:15px;font-weight:800;font-variant-numeric:tabular-nums;}
.cp-card-meta{font-size:12px;color:#64748b;margin-top:5px;line-height:1.65;}
.cp-card-meta b{color:#334155;font-variant-numeric:tabular-nums;}
.cp-stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:7px;margin-top:10px;}
.cp-stat{background:#f8fafc;border:1px solid #eef2f8;border-radius:9px;padding:7px 10px;}
.cp-stat .k{font-size:10.5px;color:#64748b;font-weight:700;}
.cp-stat .v{font-size:14px;font-weight:800;margin-top:2px;color:#0f172a;font-variant-numeric:tabular-nums;}
.cp-stat .n{font-size:10px;color:#94a3b8;margin-top:1px;}
.cp-split{display:grid;grid-template-columns:1fr;gap:12px;margin-top:12px;}
.cp-box{background:#f8fafc;border:1px solid #eef2f8;border-radius:12px;padding:10px 12px;}
.cp-box h4{margin:0 0 6px;font-size:12.5px;font-weight:800;color:#475569;}
table.cp-mini{border-collapse:collapse;width:100%;font-size:12px;}
table.cp-mini th{color:#94a3b8;font-weight:700;text-align:left;padding:4px 5px;border-bottom:1px solid #e2e8f0;white-space:nowrap;}
table.cp-mini td{padding:5px 5px;border-bottom:1px solid #eef2f8;color:#334155;vertical-align:top;line-height:1.5;}
table.cp-mini td.r,table.cp-mini th.r{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap;}
table.cp-mini tr:last-child td{border-bottom:none;}
table.cp-mini tr.skip td{color:#94a3b8;}
table.cp-mini tr.hl td{background:#eff6ff;}
.cp-cond{font-size:11px;color:#64748b;line-height:1.45;margin-top:2px;}
.cp-2col{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:12px;}
.cp-box ul,.cp-box ol{margin:0;padding-left:18px;font-size:12.5px;line-height:1.8;color:#334155;}
.cp-step{font-size:12.5px;line-height:1.8;color:#334155;}
.cp-step b{color:#0f172a;}
.cp-lim{margin-top:24px;background:#fff;border:1px solid #fde68a;border-radius:16px;padding:16px 20px;}
.cp-lim h3{margin:0 0 8px;font-size:14px;font-weight:800;color:#92400e;}
.cp-lim ol{margin:0;padding-left:20px;font-size:12.5px;line-height:1.85;color:#475569;}
.cp-foot{font-size:11.5px;color:#94a3b8;margin-top:20px;line-height:1.7;}
/* 逐年路径模拟 */
.cp-sim{background:#fff;border:1px solid #dbeafe;border-radius:16px;padding:16px 18px;margin-top:12px;box-shadow:0 2px 10px rgba(37,99,235,.06);}
.sim-presets{display:flex;gap:7px;flex-wrap:wrap;margin-bottom:12px;}
.sim-preset{border:1px solid #cbd5e1;background:#f8fafc;color:#334155;border-radius:999px;padding:5px 12px;font-size:12px;font-weight:800;cursor:pointer;font-family:inherit;}
.sim-preset:hover{border-color:#3b82f6;color:#1d4ed8;}
.sim-preset.active{background:#eff6ff;border-color:#3b82f6;color:#1d4ed8;box-shadow:0 0 0 1px #3b82f6;}
.sim-preset small{font-weight:600;color:#94a3b8;margin-left:3px;}
.sim-controls{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:10px;align-items:end;}
.sim-field label{display:block;font-size:11px;font-weight:700;color:#64748b;margin-bottom:4px;}
.sim-field input[type=number]{width:100%;box-sizing:border-box;border:1px solid #cbd5e1;border-radius:9px;padding:7px 9px;font-size:13px;font-family:inherit;color:#0f172a;background:#fff;font-variant-numeric:tabular-nums;}
.sim-field input[type=number]:focus{outline:2px solid #93c5fd;border-color:#3b82f6;}
.sim-field .unit{font-size:10.5px;color:#94a3b8;margin-top:2px;line-height:1.35;}
.sim-check{display:flex;align-items:center;gap:7px;height:36px;font-size:12.5px;font-weight:700;color:#334155;cursor:pointer;user-select:none;}
.sim-check input{width:16px;height:16px;accent-color:#2563eb;cursor:pointer;}
.sim-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:9px;margin-top:14px;}
.sim-kpi{background:#f8fafc;border:1px solid #eef2f8;border-radius:11px;padding:9px 11px;}
.sim-kpi .k{font-size:10.5px;color:#64748b;font-weight:700;}
.sim-kpi .v{font-size:17px;font-weight:800;color:#0f172a;margin-top:2px;font-variant-numeric:tabular-nums;}
.sim-kpi .v.good{color:#dc2626;}
.sim-kpi .v.bad{color:#059669;}
.sim-kpi .n{font-size:10.5px;color:#94a3b8;margin-top:2px;line-height:1.4;}
.sim-chart-wrap{margin-top:14px;background:#f8fafc;border:1px solid #eef2f8;border-radius:12px;padding:10px 10px 4px;}
.sim-legend{display:flex;gap:12px;flex-wrap:wrap;font-size:11px;color:#64748b;padding:0 4px 4px;}
.sim-legend i{display:inline-block;width:16px;height:3px;border-radius:2px;vertical-align:middle;margin-right:4px;}
.sim-chart{width:100%;height:auto;display:block;}
.sim-table-wrap{margin-top:14px;overflow-x:auto;border:1px solid #eef2f8;border-radius:12px;}
table.sim-table{border-collapse:collapse;width:100%;min-width:980px;font-size:12px;}
table.sim-table th{background:#f7f9fc;color:#64748b;font-weight:700;text-align:right;padding:8px 9px;white-space:nowrap;border-bottom:1px solid #e6eaf2;}
table.sim-table th:first-child,table.sim-table td:first-child{text-align:left;}
table.sim-table td{padding:8px 9px;border-bottom:1px solid #f1f4f9;text-align:right;color:#334155;font-variant-numeric:tabular-nums;white-space:nowrap;}
table.sim-table tr:last-child td{border-bottom:none;}
table.sim-table td.act{text-align:left;white-space:normal;min-width:150px;color:#64748b;font-size:11.5px;}
table.sim-table td.up{color:#dc2626;font-weight:800;}
table.sim-table td.down{color:#059669;font-weight:800;}
.sim-final{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:8px;margin-top:12px;}
.sim-holding{background:#f8fafc;border:1px solid #eef2f8;border-left:4px solid var(--c,#2563eb);border-radius:10px;padding:8px 11px;font-size:11.5px;color:#475569;line-height:1.6;}
.sim-holding b{color:#0f172a;font-size:12.5px;}
.sim-assump{font-size:11.5px;color:#94a3b8;line-height:1.7;margin-top:10px;}
@media(max-width:980px){.cp-split{grid-template-columns:1fr;}.cp-kpis{grid-template-columns:repeat(3,minmax(0,1fr));}}
@media(max-width:720px){.cp-h1{font-size:21px;}.cp-card{padding:14px;}.cp-kpis{grid-template-columns:repeat(2,minmax(0,1fr));}.cp-sim{padding:13px;}}
"""

_ALL_JS = r"""
const CP = __CP__;
const yw = function (x) { return (x / 10000).toFixed(1); };
const yuan = function (x) { return Math.round(x).toLocaleString('zh-CN'); };
function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }
function calc() {
  const totalWan = Math.max(0, parseFloat(document.getElementById('cp-total').value) || 0);
  const total = totalWan * 10000;
  let invested = 0, divTotal = 0, lotsAll = 0, tNetSum = 0, tCnt = 0;
  CP.stocks.forEach(function (s) {
    const inp = document.getElementById('cp-w-' + s.symbol);
    let w = parseFloat(inp.value);
    if (!isFinite(w)) w = 0;
    w = clamp(w, 0, CP.max_weight_pct);
    const budget = total * w / 100;
    const lots = Math.floor(budget / (s.price * 100));
    const cost = lots * 100 * s.price;
    const d = cost * s.dividend_yield_pct / 100;
    invested += cost; divTotal += d; lotsAll += lots;
    const el = function (id) { const e = document.getElementById(id); if (e) e.textContent = id.indexOf('wan') >= 0 ? yw(cost) : String(lots); };
    el('cp-row-amt-' + s.symbol + '-wan'); el('cp-row-lots-' + s.symbol);
    const de = document.getElementById('cp-row-div-' + s.symbol + '-wan');
    if (de) de.textContent = yw(d);
    if (lots > 0 && w > 0) {
      const step = Math.max(Math.round(CP.t_atr_k * s.atr14 * 100) / 100, 0.03);
      const tLots = Math.max(1, Math.round(lots * CP.t_position_frac));
      const amt = tLots * 100 * s.price;
      const gross = tLots * 100 * step;
      const costT = amt * CP.cost_rate;
      const net = Math.max(0, gross - costT);
      tNetSum += net; tCnt += 1;
    }
  });
  const cash = Math.max(0, total - invested);
  const cashInc = cash * CP.cash_yield_pct / 100;
  const perMonth = Math.max(0, parseFloat(document.getElementById('cp-tpm').value) || 0);
  const avgNet = tCnt ? tNetSum / tCnt : 0;
  const tAnnual = perMonth * 12 * avgNet;
  const defensive = divTotal + cashInc + tAnnual;
  const target = total * CP.target_annual_pct / 100;
  const need = Math.max(0, target - defensive);
  const needInv = invested > 0 ? need / invested * 100 : 0;
  const set = function (id, txt) { const e = document.getElementById(id); if (e) e.textContent = txt; };
  set('cp-out-invested', yw(invested)); set('cp-out-invested-pct', (total > 0 ? invested / total * 100 : 0).toFixed(1));
  set('cp-out-cash', yw(cash)); set('cp-out-cash-pct', (total > 0 ? cash / total * 100 : 0).toFixed(1));
  set('cp-out-div', yw(divTotal));
  set('cp-out-tnet', Math.round(avgNet).toLocaleString());
  set('cp-out-tannual', yw(tAnnual));
  set('cp-out-def', yw(defensive));
  set('cp-out-defpct', (total > 0 ? defensive / total * 100 : 0).toFixed(1));
  set('cp-out-need', yw(need));
  set('cp-out-needpct', needInv.toFixed(1));
  const w = document.getElementById('cp-calc-warn');
  if (w) w.style.display = total <= 0 ? 'block' : 'none';
}
document.addEventListener('DOMContentLoaded', function () {
  ['cp-total', 'cp-tpm'].forEach(function (id) { const e = document.getElementById(id); if (e) { e.addEventListener('input', calc); e.addEventListener('change', calc); } });
  CP.stocks.forEach(function (s) {
    const e = document.getElementById('cp-w-' + s.symbol);
    if (e) {
      e.addEventListener('input', calc);
      e.addEventListener('change', function () { e.value = clamp(parseFloat(e.value) || 0, 0, CP.max_weight_pct); calc(); });
    }
  });
  calc();
});
"""


_PATH_SIM_JS = r"""
(function () {
  const D = window.CP_PATH_DATA;
  if (!D) return;
  const $ = function (id) { return document.getElementById(id); };
  const clamp = function (v, a, b) { return Math.max(a, Math.min(b, v)); };
  const wan = function (x) {
    return (x / 10000).toLocaleString('zh-CN', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  };
  const pct = function (x, nd) {
    const n = nd || 1;
    return (x >= 0 ? '+' : '') + (x * 100).toFixed(n) + '%';
  };
  const PRESETS = {
    conservative: { price: 0, divg: 0, tpm: 2 },
    base: { price: 6.4, divg: 2, tpm: 5 },
    bull: { price: 10, divg: 3, tpm: 9 }
  };

  function simulate(opts) {
    const years = opts.years;
    const priceRet = opts.priceRet;
    const divG = opts.divG;
    const tpm = opts.tpm;
    const cashYield = opts.cashYield;
    const reinvest = opts.reinvest;

    const state = D.stocks.map(function (s) {
      const dps = s.price * s.dividend_yield_pct / 100;
      return {
        symbol: s.symbol, name: s.name, color: s.color, lot: s.lot_size || 100,
        lot_unit: s.lot_unit || '手', shares: s.shares, p0: s.price, price: s.price,
        dps: dps
      };
    });
    let cash = D.initial_cash;
    const total0 = D.total_capital;
    let prevTotal = total0;
    let cumDiv = 0, cumT = 0, cumInt = 0, cumReinvest = 0;
    let minAsset = Infinity, minYear = 0, belowYears = 0, lossYears = 0;
    const rows = [];
    const series = [{ year: 0, total: total0, mv: D.initial_invested, cash: D.initial_cash }];

    for (let y = 1; y <= years; y++) {
      const startMv = state.reduce(function (a, s) { return a + s.shares * s.price; }, 0);
      const divTotal = state.reduce(function (a, s) { return a + s.shares * s.dps; }, 0);
      const tAnnual = tpm * 12 * D.avg_t_net * (D.initial_invested > 0 ? startMv / D.initial_invested : 1);
      const interest = cash * cashYield;

      state.forEach(function (s) { s.price *= (1 + priceRet); });
      cash += divTotal + tAnnual + interest;
      const totalBeforeReinv = state.reduce(function (a, s) { return a + s.shares * s.price; }, 0) + cash;
      let reinvested = 0;
      const actions = [];

      if (reinvest && totalBeforeReinv > 0) {
        const cap = totalBeforeReinv * 0.20;   // 单票上限：当年总资产的 20%
        const floor = totalBeforeReinv * 0.20; // 现金垫下限：当年总资产的 20%
        let avail = Math.max(0, cash - floor);
        const candidates = state.map(function (s) {
          const val = s.shares * s.price;
          const dy = s.price > 0 ? s.dps / s.price * 100 : 0;
          return { s: s, gap: cap - val, dy: dy };
        }).filter(function (c) {
          return c.gap > c.s.price * c.s.lot && avail > 0;
        }).sort(function (a, b) {
          return (b.dy - a.dy) || (b.gap - a.gap);
        });
        for (let i = 0; i < candidates.length; i++) {
          if (avail <= 0) break;
          const s = candidates[i].s;
          const curVal = s.shares * s.price;
          const room = Math.min(avail, Math.max(0, cap - curVal));
          const lots = Math.floor(room / (s.price * s.lot));
          if (lots <= 0) continue;
          const spend = lots * s.lot * s.price;
          if (spend > avail + 1e-6) continue;
          s.shares += lots * s.lot;
          cash -= spend;
          avail -= spend;
          reinvested += spend;
          actions.push(s.name + ' +' + lots + (s.lot_unit || '手'));
        }
      }

      const mv = state.reduce(function (a, s) { return a + s.shares * s.price; }, 0);
      const endTotal = mv + cash;
      const annualRet = prevTotal > 0 ? (endTotal / prevTotal - 1) : 0;
      const cumRet = endTotal / total0 - 1;

      state.forEach(function (s) { s.dps *= (1 + divG); });
      cumDiv += divTotal;
      cumT += tAnnual;
      cumInt += interest;
      cumReinvest += reinvested;
      if (endTotal < total0 - 1) belowYears++;
      if (annualRet < 0) lossYears++;
      if (endTotal < minAsset) { minAsset = endTotal; minYear = y; }

      rows.push({
        year: y, mv: mv, div: divTotal, t: tAnnual, interest: interest,
        reinvested: reinvested, cash: cash, endTotal: endTotal,
        annualRet: annualRet, cumRet: cumRet, actions: actions.join('、') || '—'
      });
      series.push({ year: y, total: endTotal, mv: mv, cash: cash });
      prevTotal = endTotal;
    }

    const endTotal = rows.length ? rows[rows.length - 1].endTotal : total0;
    const cagr = years > 0 && endTotal > 0 ? Math.pow(endTotal / total0, 1 / years) - 1 : 0;
    return {
      rows: rows, series: series, state: state, endTotal: endTotal,
      cagr: cagr, totalRet: endTotal / total0 - 1,
      cumDiv: cumDiv, cumT: cumT, cumInt: cumInt, cumReinvest: cumReinvest,
      minAsset: isFinite(minAsset) ? minAsset : total0, minYear: minYear,
      belowYears: belowYears, lossYears: lossYears
    };
  }

  function chartSvg(series) {
    const W = 860, H = 280, L = 62, R = 16, T = 16, B = 36;
    const vals = [];
    series.forEach(function (d) { vals.push(d.total, d.mv, d.cash); });
    let vmin = Math.min.apply(null, vals), vmax = Math.max.apply(null, vals);
    if (vmax <= vmin) { vmax = vmin + 1; }
    const pad = (vmax - vmin) * 0.08;
    vmin = Math.max(0, vmin - pad);
    vmax = vmax + pad;
    const x = function (i) { return L + (series.length > 1 ? (W - L - R) * i / (series.length - 1) : 0); };
    const y = function (v) { return T + (H - T - B) * (1 - (v - vmin) / (vmax - vmin)); };
    let out = '';
    for (let k = 0; k <= 4; k++) {
      const val = vmin + (vmax - vmin) * k / 4;
      const yy = y(val).toFixed(1);
      out += '<line x1="' + L + '" y1="' + yy + '" x2="' + (W - R) + '" y2="' + yy + '" stroke="#e2e8f0" stroke-width="1"/>';
      out += '<text x="' + (L - 7) + '" y="' + (Number(yy) + 3) + '" text-anchor="end" font-size="10" fill="#94a3b8">' + (val / 10000).toFixed(0) + '万</text>';
    }
    series.forEach(function (d, i) {
      if (series.length <= 13 || i % 2 === 0 || i === series.length - 1) {
        out += '<text x="' + x(i).toFixed(1) + '" y="' + (H - 11) + '" text-anchor="middle" font-size="10" fill="#94a3b8">' + (d.year === 0 ? '起点' : '第' + d.year + '年') + '</text>';
      }
    });
    function line(key, color, label) {
      const pts = series.map(function (d, i) { return x(i).toFixed(1) + ',' + y(d[key]).toFixed(1); }).join(' ');
      let s = '<polyline fill="none" stroke="' + color + '" stroke-width="2.3" stroke-linejoin="round" points="' + pts + '"/>';
      series.forEach(function (d, i) {
        s += '<circle cx="' + x(i).toFixed(1) + '" cy="' + y(d[key]).toFixed(1) + '" r="2.8" fill="' + color + '"><title>' + (d.year === 0 ? '起点' : '第' + d.year + '年') + ' ' + label + ' ' + (d[key] / 10000).toFixed(1) + '万</title></circle>';
      });
      return s;
    }
    out += line('total', '#2563eb', '总资产') + line('mv', '#059669', '持仓市值') + line('cash', '#d97706', '现金');
    return '<svg class="sim-chart" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="逐年资产路径">' + out + '</svg>';
  }

  function renderSim() {
    const years = clamp(Math.round(parseFloat(($('sim-years') || {}).value) || 5), 1, 15);
    const price = clamp(parseFloat(($('sim-price') || {}).value) || 0, -50, 50);
    const divg = clamp(parseFloat(($('sim-divg') || {}).value) || 0, -30, 30);
    const tpm = clamp(parseFloat(($('sim-tpm') || {}).value) || 0, 0, 30);
    const cashY = clamp(parseFloat(($('sim-cash') || {}).value) || 0, 0, 10);
    const reinvest = !!($('sim-reinvest') && $('sim-reinvest').checked);

    const res = simulate({
      years: years, priceRet: price / 100, divG: divg / 100,
      tpm: tpm, cashYield: cashY / 100, reinvest: reinvest
    });

    const kpiEl = $('sim-kpis');
    if (kpiEl) {
      const goodCls = res.cagr >= D.target_annual_pct / 100 ? 'good' : (res.cagr < 0 ? 'bad' : '');
      kpiEl.innerHTML =
        '<div class="sim-kpi"><div class="k">期末总资产（第 ' + years + ' 年末）</div><div class="v ' + (res.totalRet >= 0 ? 'good' : 'bad') + '">' + wan(res.endTotal) + ' 万</div><div class="n">相对 3000 万 ' + pct(res.totalRet) + '</div></div>' +
        '<div class="sim-kpi"><div class="k">年化收益率（CAGR）</div><div class="v ' + goodCls + '">' + pct(res.cagr) + '</div><div class="n">目标年化 10% · ' + (res.cagr >= D.target_annual_pct / 100 ? '已达到' : '未达到') + '</div></div>' +
        '<div class="sim-kpi"><div class="k">累计股息</div><div class="v">' + wan(res.cumDiv) + ' 万</div><div class="n">按各年持股数 × 每股股息累计</div></div>' +
        '<div class="sim-kpi"><div class="k">累计做T收益</div><div class="v">' + wan(res.cumT) + ' 万</div><div class="n">累计现金利息 ' + wan(res.cumInt) + ' 万</div></div>' +
        '<div class="sim-kpi"><div class="k">累计再投资</div><div class="v">' + wan(res.cumReinvest) + ' 万</div><div class="n">' + (reinvest ? '用于补足低配标的（整手）' : '已关闭，分红全部留现金') + '</div></div>' +
        '<div class="sim-kpi"><div class="k">最低年末总资产</div><div class="v ' + (res.minAsset < D.total_capital ? 'bad' : '') + '">' + wan(res.minAsset) + ' 万</div><div class="n">第 ' + res.minYear + ' 年末 · 低于初始本金 ' + res.belowYears + ' 年 / 单年亏损 ' + res.lossYears + ' 年</div></div>';
    }

    const chartEl = $('sim-chart');
    if (chartEl) chartEl.innerHTML = chartSvg(res.series);

    const tbody = $('sim-tbody');
    if (tbody) {
      tbody.innerHTML = res.rows.map(function (r) {
        return '<tr>' +
          '<td>第 ' + r.year + ' 年</td>' +
          '<td>' + wan(r.mv) + '</td>' +
          '<td>' + wan(r.div) + '</td>' +
          '<td>' + wan(r.t) + '</td>' +
          '<td>' + wan(r.interest) + '</td>' +
          '<td>' + wan(r.reinvested) + '</td>' +
          '<td>' + wan(r.cash) + '</td>' +
          '<td><b>' + wan(r.endTotal) + '</b></td>' +
          '<td class="' + (r.annualRet >= 0 ? 'up' : 'down') + '">' + pct(r.annualRet) + '</td>' +
          '<td class="' + (r.cumRet >= 0 ? 'up' : 'down') + '">' + pct(r.cumRet) + '</td>' +
          '<td class="act">' + (r.actions || '—') + '</td>' +
          '</tr>';
      }).join('');
    }

    const finalEl = $('sim-final');
    if (finalEl) {
      finalEl.innerHTML = res.state.map(function (s) {
        const val = s.shares * s.price;
        const w = res.endTotal > 0 ? val / res.endTotal * 100 : 0;
        const pchange = s.p0 > 0 ? (s.price / s.p0 - 1) : 0;
        return '<div class="sim-holding" style="--c:' + s.color + '"><b>' + s.name + ' ' + s.symbol + '</b><br>' +
          '持股 ' + s.shares.toLocaleString('zh-CN') + ' 股（' + Math.floor(s.shares / s.lot) + ' ' + (s.lot_unit || '手') + '）<br>' +
          '年末市值 ' + wan(val) + ' 万 · 占总资产 ' + w.toFixed(1) + '%<br>' +
          '股价较起点 ' + pct(pchange) + '（模拟假设）</div>';
      }).join('');
    }

    const noteEl = $('sim-assump');
    if (noteEl) {
      noteEl.innerHTML = '模拟口径：① 四只股票按同一个年均涨跌幅变化（仅用于压力测试，不代表四只会同步涨跌）；② 股息按年初持股数 × 当年每股股息计算，每股股息每年按「股息年增长」递增；③ 做T年收益 = 月次数 × 12 × 单次平均净收益（' + D.avg_t_net.toLocaleString('zh-CN') + ' 元）并按持仓市值 / 初始投入等比缩放；④ 现金利息按年初现金 × 现金年化计；⑤ 再投资在年末按当年总资产 20% 作为单票上限、20% 作为现金下限，优先补股息率最高且低于上限的标的，按整手成交、不计佣金与红利税；⑥ 未模拟年内回撤、停牌、除权跳空与个股分化，不能替代真实回测，也不保证收益。';
    }
  }

  function setPreset(key) {
    const p = PRESETS[key];
    if (!p) return;
    $('sim-price').value = p.price;
    $('sim-divg').value = p.divg;
    $('sim-tpm').value = p.tpm;
    document.querySelectorAll('.sim-preset').forEach(function (b) {
      b.classList.toggle('active', b.dataset.simPreset === key);
    });
    renderSim();
  }

  document.querySelectorAll('.sim-preset').forEach(function (btn) {
    btn.addEventListener('click', function () { setPreset(btn.dataset.simPreset); });
  });
  ['sim-years', 'sim-price', 'sim-divg', 'sim-tpm', 'sim-cash'].forEach(function (id) {
    const el = $(id);
    if (el) el.addEventListener('input', function () {
      document.querySelectorAll('.sim-preset').forEach(function (b) { b.classList.remove('active'); });
      renderSim();
    });
  });
  const reinvEl = $('sim-reinvest');
  if (reinvEl) reinvEl.addEventListener('change', renderSim);
  renderSim();
})();
"""


def _pct(v: Optional[float], sign: bool = True, nd: int = 1) -> str:
    if v is None:
        return "—"
    return f"{v:+.{nd}f}%" if sign else f"{v:.{nd}f}%"


def _wan(v: Optional[float], nd: int = 1) -> str:
    if v is None:
        return "—"
    return f"{v / 10000.0:,.{nd}f}"


def _rc(rc: str) -> str:
    if rc in ("强烈推荐", "建议买入"):
        return "buy"
    if rc in ("逢低关注",):
        return "watch"
    if rc in ("谨慎减持", "回避"):
        return "hold"
    return "hold"


def _allocation_visual(rep: Dict[str, Any]) -> str:
    """资金分配一眼看懂：四只标的预算占比 + 现金垫占比（静态 SVG 式堆叠条）。"""
    s = rep["summary"]
    total = float(s.get("total_capital") or 0) or 1.0
    colors = ["#2563eb", "#7c3aed", "#0891b2", "#059669"]
    segs = []
    legend = []
    for i, p in enumerate(rep.get("stocks") or []):
        pct = float(p.get("budget") or 0) / total * 100
        color = colors[i % len(colors)]
        segs.append(
            f'<div class="cp-alloc-seg" style="width:{max(2, pct):.2f}%;background:{color};" title="{_esc(p.get("name"))} {_esc(p.get("symbol"))}：{pct:.1f}%（{float(p.get("budget") or 0)/10000:.0f} 万）">{pct:.0f}%</div>'
        )
        legend.append(f'<span><i style="background:{color};"></i>{_esc(p.get("name"))} {_esc(p.get("symbol"))} · {float(p.get("budget") or 0)/10000:.0f} 万</span>')
    cash_pct = float(s.get("cash_pct") or max(0.0, 100.0 - sum(float(p.get("budget") or 0) / total * 100 for p in rep.get("stocks") or [])))
    if cash_pct > 0:
        segs.append(f'<div class="cp-alloc-seg" style="width:{cash_pct:.2f}%;background:#cbd5e1;color:#334155;" title="现金垫：{cash_pct:.1f}%（做T弹药 + 防回撤）">现金 {cash_pct:.0f}%</div>')
        legend.append(f'<span><i style="background:#cbd5e1;"></i>现金垫 · {float(s.get("cash") or 0)/10000:.0f} 万</span>')
    return f"""<div class="cp-alloc">
  <div class="cp-alloc-title">💰 资金分配一览<span>总资金 {total/10000:,.0f} 万 · 单只 ≤20%（600 万） · 剩下的留作现金垫</span></div>
  <div class="cp-alloc-bar">{''.join(segs)}</div>
  <div class="cp-alloc-legend">{''.join(legend)}</div>
</div>"""


def _kpis(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    items = [
        ("总资金 / 目标年化", f"{s['total_capital'] / 10000:,.0f} 万 · 10%", f"目标年收益 {s['target_income'] / 10000:,.0f} 万（300 万）", "#2563eb"),
        ("目标投入（整手取整）", f"{s['invested'] / 10000:,.1f} 万", f"占 {s['invested_pct']}% ｜ 四只各不超过 20%（600 万）", "#7c3aed"),
        ("保留现金垫", f"{s['cash'] / 10000:,.1f} 万", f"占 {s['cash_pct']}% ｜ 做T弹药 + 防回撤（按年化 1.5% 计息）", "#0891b2"),
        ("预估年股息", f"{s['annual_dividend'] / 10000:,.1f} 万", f"占总资金 {s['annual_dividend_pct_total']}% ｜ 投入部分股息率 {s['weighted_div_yield']}%", "#059669"),
        ("单次做T净收益", f"约 {s['avg_t_net']:,.0f} 元", f"四只均值 ｜ 每次动用底仓 10%（约 {s['avg_t_amount'] / 10000:.0f} 万）", "#d97706"),
        ("全部止损的最大损失", f"{s['max_stop_loss'] / 10000:,.1f} 万", f"占总资金 {s['stop_loss_pct_of_total']}% ｜ 约等于一年股息 + 2 个月做T", "#dc2626"),
    ]
    return "<div class='cp-kpis'>" + "".join(
        f"<div class='cp-kpi' style='--c:{c};'><div class='k'>{_esc(k)}</div><div class='v'>{_esc(v)}</div><div class='n'>{_esc(n)}</div></div>"
        for k, v, n, c in items
    ) + "</div>"


def _calc_panel(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    a = rep["assumptions"]
    stock_fields = "".join(
        f"<div class='cp-field'><label for='cp-w-{p['symbol']}'>{_esc(p['name'])} 仓位</label>"
        f"<input id='cp-w-{p['symbol']}' type='number' min='0' max='{a['max_weight_pct']:.0f}' step='1' value='20' />"
        f"<div class='unit'>%，单只上限 {a['max_weight_pct']:.0f}% · 现价 {p['price']:.2f}</div></div>"
        for p in rep["stocks"]
    )
    return f"""
<div class="cp-calc">
  <h3>🧮 参数调节（改数字，下面结果即时重算）</h3>
  <div class="hint">默认：总资金 3000 万，四只各 20%（600 万），做T 每月合计 5 次。四只合计最多 80%，所以现金垫永远 ≥ 20%。所有金额按现价、100 股整数倍取整估算。</div>
  <div class="cp-calc-grid">
    <div class="cp-field"><label for="cp-total">总资金</label><input id="cp-total" type="number" min="100" step="100" value="{s['total_capital'] / 10000:.0f}" /><div class="unit">万元</div></div>
    {stock_fields}
    <div class="cp-field"><label for="cp-tpm">做T次数（4只合计）</label><input id="cp-tpm" type="number" min="0" max="30" step="1" value="5" /><div class="unit">次 / 月（保守 2 · 中性 5 · 积极 9）</div></div>
  </div>
  <div class="cp-calc-out">
    <div class="cp-out"><div class="k">合计投入</div><div class="v"><span id="cp-out-invested">—</span> 万</div><div class="n">占 <span id="cp-out-invested-pct">—</span>%</div></div>
    <div class="cp-out"><div class="k">现金垫</div><div class="v"><span id="cp-out-cash">—</span> 万</div><div class="n">占 <span id="cp-out-cash-pct">—</span>%</div></div>
    <div class="cp-out"><div class="k">预估年股息</div><div class="v"><span id="cp-out-div">—</span> 万</div><div class="n">长期持有（>1 年）免税估算</div></div>
    <div class="cp-out"><div class="k">做T单次平均净收益</div><div class="v"><span id="cp-out-tnet">—</span> 元</div><div class="n">扣除来回成本 {a['cost_rate_pct']:.2f}%</div></div>
    <div class="cp-out"><div class="k">做T年收益</div><div class="v"><span id="cp-out-tannual">—</span> 万</div><div class="n">按输入的每月次数 × 12</div></div>
    <div class="cp-out"><div class="k">防守收益合计</div><div class="v"><span id="cp-out-def">—</span> 万</div><div class="n">股息 + 现金利息 + 做T，占 <span id="cp-out-defpct">—</span>%</div></div>
    <div class="cp-out"><div class="k">距 10% 目标还差收益</div><div class="v"><span id="cp-out-need">—</span> 万</div><div class="n">相当于投入部分年涨 <span id="cp-out-needpct">—</span>%</div></div>
  </div>
  <div class="cp-calc-warn" id="cp-calc-warn">总资金需大于 0。</div>
</div>"""


def _overview_table(rep: Dict[str, Any]) -> str:
    rows = ""
    for p in rep["stocks"]:
        zp = f"{p['zone_low']:.2f} ~ {p['zone_high']:.2f}"
        b = [x for x in p["batches"] if not x.get("skipped")]
        btxt = " / ".join(f"{x['price']:.2f}" for x in b)
        chg = p.get("change_pct")
        rows += f"""
<tr>
  <td><a class="cp-nm" href="{_esc(p['report_href'] or '#')}">{_esc(p['name'])}</a> <span class="cp-pill {_rc(p['rating'])}">{_esc(p['rating'])}</span>
      <div class="cp-muted">{p['symbol']} · 综合 {p['overall_score']} 分 · 长期分 {p['horizons'].get('h_long') if p['horizons'].get('h_long') is not None else '—'}</div></td>
  <td class="r"><b>{p['price']:.2f}</b><div class="cp-muted {('up' if (chg or 0) > 0 else 'down' if (chg or 0) < 0 else '')}">{_pct(chg, sign=True, nd=2)}</div></td>
  <td class="r">{p['budget'] / 10000:,.1f} 万<div class="cp-muted"><span id="cp-row-amt-{p['symbol']}-wan">{p['budget'] / 10000:.1f}</span> 万 · 整手 <span id="cp-row-lots-{p['symbol']}">{p['total_lots']}</span> 手</div></td>
  <td class="r">{p['dividend_yield_pct']:.2f}%<div class="cp-muted">年股息约 <span id="cp-row-div-{p['symbol']}-wan">{p['dividend_income'] / 10000:.1f}</span> 万</div></td>
  <td class="r">{zp}<div class="cp-muted">距上沿 {_pct((p['zone_high'] / p['price'] - 1) * 100, nd=2)}</div></td>
  <td class="r">{btxt}<div class="cp-muted">分 3 档 · 具体条件见下方执行卡</div></td>
  <td class="r down">{p['stop_loss']:.2f}<div class="cp-muted">{_pct(p['stop_loss_pct'], nd=1)}</div></td>
  <td class="r">{p['target_price']:.2f}<div class="cp-muted up">{_pct(p['target_upside_pct'])}（研报目标）</div></td>
</tr>"""
    return f"""
<div class="cp-scroll"><table class="cp-t">
<tr><th>标的</th><th class="r">现价 / 日涨跌</th><th class="r">单只预算 / 整手</th><th class="r">股息率 / 年股息</th><th class="r">买入区</th><th class="r">分批触发价（B1 / B2 / B4）</th><th class="r">止损位</th><th class="r">目标价（空间）</th></tr>
{rows}
</table></div>
<p class="cp-note">预算 = 3000 万 × 20% = 600 万，按 100 股（1 手）整数倍取整；止损价/买入区/目标价直接取自当地最新研报的 action_plan（目标价为卖方/模型保守目标，不是承诺）。</p>"""


def _stock_card(p: Dict[str, Any]) -> str:
    t = p["t"]
    ts = p.get("t_stats") or {}
    head = f"""
<div class="cp-card-head">
  <div>
    <div class="cp-card-title"><span style="color:{p['color']};">{_esc(p['name'])}</span> <span class="cp-pill {_rc(p['rating'])}">{_esc(p['rating'])}</span></div>
    <div class="cp-card-meta">{p['symbol']} · {_esc(p['trend_status'])} · PE {p['pe_ttm']} / PB {p['pb']} · 股息率 <b>{p['dividend_yield_pct']:.2f}%</b> · 财务安全度 <b>{p['pillars'].get('财务安全度')}</b> · 长期分 <b>{p['horizons'].get('h_long') if p['horizons'].get('h_long') is not None else '—'}</b> · <b>{p['total_lots']} 手（{p['total_shares']:,} 股）</b> · <a class="cp-nm" href="{_esc(p['report_href'] or '#')}" style="font-weight:700;color:#2563eb;">完整研报 ›</a></div>
  </div>
  <div style="text-align:right;">
    <div class="cp-card-price">{p['price']:.2f} <span class="{('up' if (p.get('change_pct') or 0) > 0 else 'down' if (p.get('change_pct') or 0) < 0 else 'muted')}" style="font-size:12px;">{_pct(p.get('change_pct'), nd=2)}</span></div>
    <div class="cp-muted">ATR14 {p['atr14']:.2f}（{p['atr_pct']:.2f}%）</div>
  </div>
</div>"""
    stats = f"""
<div class="cp-stats">
  <div class="cp-stat"><div class="k">买入区（研报）</div><div class="v">{p['zone_low']:.2f} ~ {p['zone_high']:.2f}</div><div class="n">上沿距现价 {_pct((p['zone_high'] / p['price'] - 1) * 100, nd=2)}</div></div>
  <div class="cp-stat"><div class="k">止损位（收盘价）</div><div class="v down">{p['stop_loss']:.2f}</div><div class="n">{_pct(p['stop_loss_pct'], nd=1)} · 跌破减半、3 日不收回清仓</div></div>
  <div class="cp-stat"><div class="k">研报保守目标</div><div class="v up">{p['target_price']:.2f}</div><div class="n">空间 {_pct(p['target_upside_pct'])}（非承诺）</div></div>
  <div class="cp-stat"><div class="k">MA20 / MA60</div><div class="v">{p['ma20']:.2f} / {p['ma60']:.2f}</div><div class="n">现价{'站上' if p['price'] >= p['ma20'] else '低于'} MA20</div></div>
  <div class="cp-stat"><div class="k">年股息（600 万）</div><div class="v">{_wan(p['dividend_income'])} 万</div><div class="n">股息率 {p['dividend_yield_pct']:.2f}%</div></div>
  <div class="cp-stat"><div class="k">整手目标</div><div class="v">{p['total_lots']} 手</div><div class="n">按现价约 {_wan(p['est_full_cost'])} 万</div></div>
</div>"""

    brows = ""
    for b in p["batches"]:
        if b.get("skipped"):
            brows += (
                f"<tr class='skip'><td>{_esc(b['name'])}</td><td class='r'>—</td><td class='r'>—</td><td class='r'>—</td><td class='r'>—</td><td class='r'>—</td>"
                f"<td><div class='cp-cond'>{_esc(b['condition'])}</div></td></tr>"
            )
        else:
            brows += (
                f"<tr class='{'hl' if b['name'].startswith('第 2') else ''}'><td><b>{_esc(b['name'])}</b></td><td class='r'>{b['weight_pct']}%</td>"
                f"<td class='r'><b>{b['price']:.2f}</b></td><td class='r'>{_pct(b['distance_pct'], nd=2)}</td>"
                f"<td class='r'>{b['lots']} 手</td><td class='r'>{_wan(b['amount'])} 万</td>"
                f"<td><div class='cp-cond'>{_esc(b['condition'])}</div></td></tr>"
            )
    batch_tbl = f"""
<div class="cp-box"><h4>分批建仓表（总计 {p['total_lots']} 手 · 按触发价全部成交约 {_wan(p['planned_cost'])} 万）</h4>
<table class="cp-mini">
<tr><th>批次</th><th class="r">比例</th><th class="r">触发价</th><th class="r">距现价</th><th class="r">手数</th><th class="r">金额</th><th>触发条件</th></tr>
{brows}
</table></div>"""

    both_days = round((ts.get("t_both_pct") or 0) * (ts.get("t_valid_days") or 120) / 100.0)
    t_tbl = f"""
<div class="cp-box"><h4>做T价位表（以最新收盘 {p['price']:.2f} 为锚 · 单边 0.4×ATR = {t['step']:.2f} 元 / {t['step_pct']:.2f}%）</h4>
<table class="cp-mini">
<tr><th>项目</th><th class="r">价位</th><th>操作</th></tr>
<tr><td><b>正T · 先买后卖</b></td><td class="r">买 {t['buy_price']:.2f} → 卖 {t['sell_price']:.2f}</td><td>回踩 {t['buy_price']:.2f} 买 {t['shares']:,} 股，反弹到 {t['sell_price']:.2f} 卖等量底仓</td></tr>
<tr><td><b>反T · 先卖后买</b></td><td class="r">卖 {t['sell_price']:.2f} → 买回 {t['buy_price']:.2f}</td><td>冲高 {t['sell_price']:.2f} 先卖 {t['shares']:,} 股，回落到 {t['buy_price']:.2f} 买回</td></tr>
<tr><td>单次动用</td><td class="r">{t['lots']} 手</td><td>约 {_wan(t['amount'])} 万元（底仓 10%）</td></tr>
<tr><td>单次毛收益 − 成本</td><td class="r up"><b>≈ {t['net']:,.0f} 元</b></td><td>毛 {t['gross']:,.0f} 元 − 来回成本 {t['cost']:,.0f} 元（{t['cost_rate_pct']:.2f}%）</td></tr>
<tr><td>历史触发机会</td><td class="r">{both_days} 天 / 120 日</td><td>双向都够到格子 {ts.get('t_both_pct', '—')}%（约 {ts.get('t_both_per_month', '—')} 次/月）；日均振幅 {ts.get('avg_amp_120', '—')}%</td></tr>
</table>
<div class="cp-cond" style="margin-top:6px;">* 行情每天变：开盘前把「中轴」改成昨日收盘价，买入价 = 中轴 − {t['step']:.2f}，卖出价 = 中轴 + {t['step']:.2f}（按 ATR 自动伸缩）。单边价差至少 3 个最小价位（银行股取 0.03 元）才做。</div>
</div>"""

    return f"""
<div class="cp-card" style="--c:{p['color']};">
{head}
{stats}
<div class="cp-split">{batch_tbl}{t_tbl}</div>
</div>"""


def _timing_section(rep: Dict[str, Any]) -> str:
    rows = ""
    for p in rep["stocks"]:
        ts = p.get("t_stats") or {}
        pb = ts.get("pullback_probs_20d") or {}
        rows += (
            f"<tr><td><a class='cp-nm' href='{_esc(p['report_href'] or '#')}'>{_esc(p['name'])}</a><div class='cp-muted'>现价 {p['price']:.2f} · B1 {min(p['price'], p['zone_high']):.2f}</div></td>"
            f"<td class='r'>{_pct(pb.get('1.0'), sign=False)}</td><td class='r'>{_pct(pb.get('2.0'), sign=False)}</td><td class='r'>{_pct(pb.get('3.0'), sign=False)}</td><td class='r'>{_pct(pb.get('4.5'), sign=False)}</td>"
            f"<td class='r'>{ts.get('ma20_touch_pct', '—')}%</td><td class='r'>{ts.get('avg_amp_60', '—')}%</td></tr>"
        )
    entry_time = "".join(f"<li>{_esc(x)}</li>" for x in rep["rules"]["entry_time"])
    return f"""
<div class="cp-h2" style="--c:#2563eb;"><span class="bar"></span>⏰ 什么时候建仓<span class="tag">挂条件单，让价格来找你</span></div>
<p class="cp-note">四只票的 B1（买区上沿）距现价都只有 0.5%–0.6%，基本是一步之遥；B2（买区下沿）在 −2.5%。所以不需要第一天冲进去买满：第一天只下「第 1 批 30%」；剩下的按下面节奏挂条件单等回踩。所有买点只在 14:45 之后按收盘确认（避免盘中假破位），并且收盘跌破止损位的当天绝不因为「便宜了」而加仓。</p>
<div class="cp-2col">
  <div class="cp-box"><h4>日内时间窗口（执行建仓/止损）</h4><ul>{entry_time}</ul></div>
  <div class="cp-box"><h4>20 个交易日建仓节奏</h4><div class="cp-step">
    <b>第 1 天（今天或下一个交易日）</b>：四只若收盘价 ≤ B1（茅台 1506.45 / 中海油 29.29 / 光大 3.16 / 邮储 5.52），各下第 1 批 30%；否则挂 B1 条件单。<br>
    <b>第 1–10 个交易日</b>：等 B2（茅台 1476.32 / 中海油 28.71 / 光大 3.10 / 邮储 5.41），成交后四只各到 70%（中海油到 65%）。<br>
    <b>第 10–20 个交易日</b>：触发 B3 或 B4 → 补齐剩余：中海油 B3 = 28.29；右侧确认 = 茅台站上 1555.44、中海油站上 30.14、光大站上 3.23、邮储站上 5.67（收盘站稳 3 日）。<br>
    <b>20 个交易日后</b>：仍未触发的条件单作废，按新价格重算；<b>绝不在高于 B1 的价格把仓位买满</b>。<br>
    <b>全程止损</b>：收盘跌破 1445.89 / 28.12 / 3.04 / 5.30 → 停止加仓，已建仓位减半，3 日未收回清仓。
  </div></div>
</div>
<div class="cp-scroll" style="margin-top:12px;"><table class="cp-t" style="min-width:820px;">
<tr><th>标的（近 250 个交易日统计）</th><th class="r">20 日内回踩 1% 概率</th><th class="r">回踩 2%</th><th class="r">回踩 3%</th><th class="r">回踩 4.5%</th><th class="r">盘中触及 MA20 天数占比</th><th class="r">近 60 日均振幅</th></tr>
{rows}
</table></div>
<p class="cp-note">回踩概率 = 历史 250 个交易日里，任一天之后的 20 个交易日内最低价触及「当时收盘价 − x%」的比例。它只是历史频率，不是预测；但足够说明：这四只票 20 天内回踩 2% 的概率在 71%–81%，等回踩比追高更划算，也是「不追高」这份纪律的数据依据。</p>"""


def _t_section(rep: Dict[str, Any]) -> str:
    rows = ""
    for p in rep["stocks"]:
        t = p["t"]
        ts = p.get("t_stats") or {}
        rows += (
            f"<tr><td><b>{_esc(p['name'])}</b><div class='cp-muted'>{p['symbol']} · 现价 {p['price']:.2f}</div></td>"
            f"<td class='r'>{p['atr14']:.2f}（{p['atr_pct']:.2f}%）</td>"
            f"<td class='r'>{t['step']:.2f}（{t['step_pct']:.2f}%）</td>"
            f"<td class='r'>{t['buy_price']:.2f} / {t['sell_price']:.2f}</td>"
            f"<td class='r'>{t['lots']} 手（{_wan(t['amount'])} 万）</td>"
            f"<td class='r up'><b>{t['net']:,.0f} 元</b></td>"
            f"<td class='r'>{ts.get('t_both_pct', '—')}%（约 {ts.get('t_both_per_month', '—')} 次/月）</td>"
            f"<td class='r'>{ts.get('avg_amp_120', '—')}%</td></tr>"
        )
    t_time = "".join(f"<li>{_esc(x)}</li>" for x in rep["rules"]["t_time"])
    t_disc = "".join(f"<li>{_esc(x)}</li>" for x in rep["rules"]["t_discipline"])
    return f"""
<div class="cp-h2" style="--c:#d97706;"><span class="bar"></span>🔁 做T执行手册<span class="tag">底仓不动，用 10% 仓位做日内高抛低吸</span></div>
<div class="cp-2col">
  <div class="cp-box"><h4>两种做法（A 股 T+1，必须有底仓）</h4><div class="cp-step">
    <b>正 T（先买后卖，适合回踩）</b>：① 持有底仓 + 现金；② 盘中回踩到 <b>中轴 − 0.4×ATR</b>（买入价）→ 买入 10% 仓位；③ 反弹到中轴或 <b>中轴 + 0.4×ATR</b>（卖出价）→ 卖出等量底仓。净效果：底仓数量不变，现金变多。<br><br>
    <b>反 T（先卖后买，适合冲高）</b>：① 持有底仓；② 早盘冲高到 <b>中轴 + 0.4×ATR</b>（卖出价）→ 先卖 10% 底仓；③ 回落到中轴或 <b>中轴 − 0.4×ATR</b>（买入价）→ 买回等量。净效果：底仓数量不变，赚到冲高回落的差价。<br><br>
    <b>做T失败怎么办</b>：正T买入后没涨 → 尾盘按纪律卖回等量底仓（不增加隔夜仓位）；反T卖出后没回落 → 尾盘买回（不丢底仓）。做T永远只赚差价、不改变目标仓位。
  </div></div>
  <div class="cp-box"><h4>分时时间窗口</h4><ul>{t_time}</ul></div>
</div>
<div class="cp-box" style="margin-top:12px;"><h4>做T纪律（照做，不例外）</h4><ul>{t_disc}</ul></div>
<div class="cp-scroll" style="margin-top:12px;"><table class="cp-t" style="min-width:1040px;">
<tr><th>标的</th><th class="r">ATR14（占价%）</th><th class="r">单边步长 0.4×ATR</th><th class="r">正T买 / 卖（反T卖 / 回补）</th><th class="r">单次做T规模</th><th class="r">单次净收益</th><th class="r">近120日双向触格（机会上限）</th><th class="r">近120日均振幅</th></tr>
{rows}
</table></div>
<p class="cp-note">成本假设：来回约 {rep['assumptions']['cost_rate_pct']:.2f}%（佣金万 2.5×2 + 卖出印花税 0.05% + 过户费 + 滑点缓冲）。表中「双向触格」= 近 120 个交易日里当日最高、最低价分别越过「昨收 ± 0.4×ATR」两条线的天数占比——用日线只能判断区间够不够宽，<b>不能证明先跌后涨还是先涨后跌</b>，也不代表能成交在极值价，所以它是「机会上限」而不是可实现的收益预测；实际能抓到多少取决于分时执行。</p>"""


def _income_section(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    div_rows = ""
    for p in rep["stocks"]:
        div_rows += (
            f"<tr><td><b>{_esc(p['name'])}</b></td><td class='r'>{_wan(p['budget'])} 万</td><td class='r'>{p['dividend_yield_pct']:.2f}%</td>"
            f"<td class='r up'><b>{_wan(p['dividend_income'])} 万</b></td><td>{_esc('按最新一期股息率估算，实际以公司分红公告为准')}</td></tr>"
        )
    div_rows += f"<tr class='total'><td>合计</td><td class='r'>2400 万 · 实际 {_wan(s['invested'])} 万</td><td class='r'>投入部分 {s['weighted_div_yield']}%</td><td class='r up'>{_wan(s['annual_dividend'])} 万</td><td>占总资金 {s['annual_dividend_pct_total']}%</td></tr>"

    scen_rows = ""
    for sc in rep["t_scenarios"]:
        scen_rows += (
            f"<tr><td><b>{_esc(sc['label'])}</b></td><td class='r'>{sc['per_month']} 次/月</td><td class='r'>{_wan(sc['t_annual'])} 万</td>"
            f"<td class='r'>{_wan(s['annual_dividend'])} 万</td><td class='r'>{_wan(s['cash_income'])} 万</td>"
            f"<td class='r'><b>{_wan(sc['defensive'])} 万</b>（{sc['defensive_pct']}%）</td>"
            f"<td class='r'>{_wan(sc['need_price'])} 万</td><td class='r'><b>{sc['need_price_pct_invested']}%</b>（占总资金 {sc['need_price_pct_total']}%）</td></tr>"
        )

    rules = "".join(f"<li>{_esc(x)}</li>" for x in rep["rules"]["dividend_reinvest"])
    up_rows = ""
    for p in rep["stocks"]:
        up_rows += f"<tr><td>{_esc(p['name'])}</td><td class='r'>{p['price']:.2f}</td><td class='r'>{p['target_price']:.2f}</td><td class='r up'>{_pct(p['target_upside_pct'])}</td></tr>"
    return f"""
<div class="cp-h2" style="--c:#059669;"><span class="bar"></span>💰 分红再投资 + 年化 10% 怎么来<span class="tag">300 万目标拆账</span></div>
<p class="cp-note">3000 万的 10% = <b>300 万/年</b>。它不靠单押股价翻倍，而是拆成三块：股息（确定的现金流）+ 做T（纪律性增强）+ 股价/估值修复（研报目标价的剩余部分）。下面的「防守收益」是前两块 + 现金利息；第三块是还差的缺口。</p>
<div class="cp-split">
  <div class="cp-box"><h4>① 年股息预算（默认每只 600 万）</h4><table class="cp-mini">
  <tr><th>标的</th><th class="r">投入</th><th class="r">股息率</th><th class="r">年股息</th><th>口径</th></tr>
  {div_rows}</table>
  <div class="cp-cond" style="margin-top:6px;">红利税：持股满 1 年免征；1 个月至 1 年 10%；不满 1 个月 20%。本表按长期持有免税估算；分红到账当天股价会除权回落，不是白捡的钱。</div></div>
  <div class="cp-box"><h4>② 从 0 到 300 万：三种做T节奏的情景</h4><table class="cp-mini">
  <tr><th>情景</th><th class="r">做T频率</th><th class="r">做T年收益</th><th class="r">年股息</th><th class="r">现金利息</th><th class="r">防守收益合计</th><th class="r">还需股价涨</th><th class="r">占投入部分</th></tr>
  {scen_rows}</table>
  <div class="cp-cond" style="margin-top:6px;">单次做T平均净收益约 {s['avg_t_net']:,.0f} 元（四只均值，每次动用底仓 10%）；现金按年化 {rep['assumptions']['cash_yield_pct']:.1f}% 计息。历史双向触格机会合计约 12–13 次/月，中性按 5 次/月（约 1/3 执行率）估算。</div></div>
</div>
<div class="cp-2col" style="margin-top:12px;">
  <div class="cp-box"><h4>分红再投资规则</h4><ul>{rules}</ul></div>
  <div class="cp-box"><h4>研报保守目标价 vs 现价（只作空间参照，非承诺）</h4><table class="cp-mini">
  <tr><th>标的</th><th class="r">现价</th><th class="r">目标价</th><th class="r">空间</th></tr>{up_rows}
  <tr class="total"><td>四只等权平均</td><td class="r">—</td><td class="r">—</td><td class="r up">{_pct(s['target_upside_avg_pct'])}</td></tr></table>
  <div class="cp-cond" style="margin-top:6px;">目标价来自研报 action_plan 的保守目标 / 分析师均值。按中性情景只需投入部分年涨 {rep['t_scenarios'][1]['need_price_pct_invested']}% 即可凑够 300 万；目标空间足够覆盖，但只是「够得着」，不是「一定到」。</div></div>
</div>"""


def _path_sim_payload(rep: Dict[str, Any]) -> Dict[str, Any]:
    s = rep.get("summary") or {}
    stocks = rep.get("stocks") or []
    total = float(s.get("total_capital") or 30_000_000)
    palette = ["#b45309", "#0369a1", "#7c3aed", "#059669"]
    rows = []
    invested = 0.0
    for i, p in enumerate(stocks):
        price = float(p.get("price") or 0)
        shares = int(p.get("total_shares") or 0)
        invested += price * shares
        rows.append({
            "symbol": str(p.get("symbol") or ""),
            "name": str(p.get("name") or p.get("alias") or ""),
            "color": str(p.get("color") or palette[i % len(palette)]),
            "price": price,
            "shares": shares,
            "lot_size": int(p.get("lot_size") or 100),
            "lot_unit": str(p.get("lot_unit") or "手"),
            "dividend_yield_pct": float(p.get("dividend_yield_pct") or 0),
        })
    assumptions = rep.get("assumptions") or {}
    return {
        "total_capital": total,
        "initial_invested": round(invested, 2),
        "initial_cash": round(max(0.0, total - invested), 2),
        "target_annual_pct": float(assumptions.get("target_annual_pct") or 10.0),
        "cash_yield_pct": float(assumptions.get("cash_yield_pct") or 1.5),
        "avg_t_net": float(s.get("avg_t_net") or 0),
        "stocks": rows,
    }


def _path_sim_section(rep: Dict[str, Any]) -> str:
    payload = _path_sim_payload(rep)
    data_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    return f"""
<div class="cp-h2" style="--c:#2563eb;"><span class="bar"></span>📈 逐年路径模拟（分红再投资 + 做T + 现金垫）<span class="tag">1–15 年 · 参数可改</span></div>
<p class="cp-note">把上一节的年度估算扩展成逐年路径：每年先收股息、做T收益与现金利息，再按规则把可用现金以整手再投资回低估/低配的标的（单票上限 = 当年总资产 20%，现金至少留 20%），看复利后第 N 年末总资产与年化收益。默认「达标」情景的 6.4% 是按中性缺口反推的所需涨幅，不是预测；请把股价涨跌幅改成 0% 或负数做压力测试。</p>
<div class="cp-sim" id="cp-path-sim">
  <div class="sim-presets" role="group" aria-label="情景预设">
    <button type="button" class="sim-preset" data-sim-preset="conservative">保守<small>股价 0% · 做T 2 次/月</small></button>
    <button type="button" class="sim-preset active" data-sim-preset="base">达标<small>股价 6.4% · 做T 5 次/月</small></button>
    <button type="button" class="sim-preset" data-sim-preset="bull">乐观<small>股价 10% · 做T 9 次/月</small></button>
  </div>
  <div class="sim-controls">
    <div class="sim-field"><label for="sim-years">模拟年限</label><input id="sim-years" type="number" min="1" max="15" step="1" value="5" /><div class="unit">年（1–15）</div></div>
    <div class="sim-field"><label for="sim-price">四只股价年均涨跌</label><input id="sim-price" type="number" min="-50" max="50" step="0.1" value="6.4" /><div class="unit">%（四只统一假设，可填负数）</div></div>
    <div class="sim-field"><label for="sim-divg">每股股息年增长</label><input id="sim-divg" type="number" min="-20" max="30" step="0.5" value="2" /><div class="unit">%（每年递增）</div></div>
    <div class="sim-field"><label for="sim-tpm">做T次数（4只合计）</label><input id="sim-tpm" type="number" min="0" max="30" step="1" value="5" /><div class="unit">次/月；0 = 不做T</div></div>
    <div class="sim-field"><label for="sim-cash">现金年化利息</label><input id="sim-cash" type="number" min="0" max="10" step="0.1" value="{float(payload.get('cash_yield_pct') or 1.5):.1f}" /><div class="unit">%（按年初现金计息）</div></div>
    <label class="sim-check"><input id="sim-reinvest" type="checkbox" checked /> 分红/现金再投资</label>
  </div>
  <div class="sim-kpis" id="sim-kpis"></div>
  <div class="sim-chart-wrap">
    <div class="sim-legend">
      <span><i style="background:#2563eb;"></i>年末总资产</span>
      <span><i style="background:#059669;"></i>持仓市值</span>
      <span><i style="background:#d97706;"></i>现金</span>
    </div>
    <div id="sim-chart"></div>
  </div>
  <div class="sim-table-wrap">
    <table class="sim-table">
      <thead><tr>
        <th>年份</th><th>年末持仓市值(万)</th><th>当年股息(万)</th><th>做T收益(万)</th><th>现金利息(万)</th>
        <th>再投资(万)</th><th>年末现金(万)</th><th>年末总资产(万)</th><th>当年收益</th><th>累计收益</th><th style="text-align:left;">当年再投资动作</th>
      </tr></thead>
      <tbody id="sim-tbody"></tbody>
    </table>
  </div>
  <div class="sim-final" id="sim-final"></div>
  <div class="sim-assump" id="sim-assump"></div>
</div>
<script>
window.CP_PATH_DATA = {data_json};
{_PATH_SIM_JS}
</script>"""


def _risk_section(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    rows = ""
    for r in rep["stop_table"]:
        rows += (
            f"<tr><td><b>{_esc(r['name'])}</b></td><td class='r'>{r['price']:.2f}</td><td class='r down'><b>{r['stop_loss']:.2f}</b></td>"
            f"<td class='r'>{_pct(r['stop_loss_pct'])}</td><td class='r'>{_wan(r['est_loss_at_full'])} 万</td></tr>"
        )
    rules = "".join(f"<li>{_esc(x)}</li>" for x in rep["rules"]["risk"])
    mid = rep["t_scenarios"][1]
    return f"""
<div class="cp-h2" style="--c:#dc2626;"><span class="bar"></span>🛡 「持有期间不亏损」怎么落地<span class="tag">不承诺绝对不亏，只承诺纪律</span></div>
<p class="cp-note">先说实话：<b>没有任何策略能保证持有期间一定不亏</b>——市场系统性下跌、财报暴雷、地缘冲突都可能让这个组合跌破成本。能做的，是把「不亏」变成四道可执行的防线：① 分批低吸不追高（等回踩再买）；② 永远留 ≥20% 现金；③ 单票止损 + 组合熔断；④ 用股息、现金利息、做T 攒「安全垫」。把这四道防线做到位，才谈「力争不亏、亏也少亏」。</p>
<div class="cp-2col">
  <div class="cp-box"><h4>防线 1–2：止损位与最大损失</h4><table class="cp-mini">
  <tr><th>标的</th><th class="r">现价</th><th class="r">止损位</th><th class="r">距现价</th><th class="r">满仓止损损失</th></tr>{rows}
  <tr class="total"><td>合计</td><td class="r">—</td><td class="r">—</td><td class="r">—</td><td class="r down">{_wan(s['max_stop_loss'])} 万</td></tr></table>
  <div class="cp-cond" style="margin-top:6px;">按现价满仓（四只各 600 万）同时触及 −4.5% 止损计算，最大损失约 {_wan(s['max_stop_loss'])} 万元，占总资金 {s['stop_loss_pct_of_total']}%。实际分批买入的成本更低，止损损失会更小。</div></div>
  <div class="cp-box"><h4>防线 3：安全垫覆盖测算</h4><div class="cp-step">
    中性情景下，一年「股息 {_wan(s['annual_dividend'])} 万 + 现金利息 {_wan(s['cash_income'])} 万 + 做T {_wan(mid['t_annual'])} 万」= <b>{_wan(mid['defensive'])} 万</b>（占总资金 {mid['defensive_pct']}%），<b>足以覆盖一次四只全部止损的 {_wan(s['max_stop_loss'])} 万</b>。<br><br>
    每完成一次做T（净赚约 {s['avg_t_net']:,.0f} 元），摊在该股 600 万底仓上，相当于把成本降低约 <b>{s['avg_t_net'] / (s['invested'] / len(rep['stocks'])) * 100:.2f}%</b>（{s['avg_t_net']:,.0f} ÷ 600 万）；一年做 12 次就是约 {s['avg_t_net'] / (s['invested'] / len(rep['stocks'])) * 100 * 12:.1f}%。股息到账同理，是把成本「向下垫」。<br><br>
    <b>注意</b>：安全垫只用来抵御波动，不是加仓的借口；如果连续两年收不到股息或反复止损，必须重新评估这四只票的基本面。
  </div></div>
</div>
<div class="cp-box" style="margin-top:12px;"><h4>防线 4：仓位与熔断纪律</h4><ul>{rules}</ul></div>
<div class="cp-lim">
  <h3>⚠ 必须知道的局限与风险</h3>
  <ol>
    <li><b>无法保证不亏损</b>：止损只能限制单次损失，遇到一字跌停/跳空低开可能滑过止损价成交；系统性风险下四只同跌，止损也会同时触发。</li>
    <li><b>目标价不是承诺</b>：研报目标价来自分析师与模型，光大/邮储/中海油的目标价空间很大程度依赖各自行业景气和市场风险偏好；茅台当前价甚至高于模型公允中枢（研报买入逻辑是盈利筑底+估值溢价），四只里它估值最不便宜。</li>
    <li><b>做T不是稳定收入</b>：历史「双向触格」是日线近似，不能证明先跌后涨的先后顺序，也不代表能卖在最高/买在最低；扣除滑点后实际收益大概率低于表中估算。做T失败、卖飞、踏空都是常态，按纪律回到目标仓位。</li>
    <li><b>集中度风险</b>：四只里两只是银行（光大 + 邮储合计 40%），同属一个行业；若只买其中一只，其他三只每只仍有 20% 上限，总仓位会降到 60%，现金垫升到 40%，目标 10% 难度更大。</li>
    <li><b>股息不是固定</b>：银行分红率、中海油分红随油价与资本开支波动，茅台分红随利润；表中按最新股息率外推，实际到账可高可低。</li>
    <li><b>价格与图表是 2026-12-16 收盘快照</b>：所有价位（B1/B2/B4、止损位、做T格子）都会随价格变化，每天开盘前应按文中公式用最新收盘价重算；本页不构成投资建议。</li>
  </ol>
</div>"""


def render_capital_page(rep: Dict[str, Any], updated_at: str = "") -> str:
    if not rep.get("ok"):
        body = _header("index.html", "返回首页", "3000万组合方案") + f"""
<style>{_EXTRA_CSS}</style>
<div class="cp-wrap"><div class="cp-h1">🏦 3000 万组合方案</div>
<div class="cp-warn">建仓计划生成失败：{_esc(str(rep.get('reason') or '未知原因'))}。请确认 reports/ 下四只标的最新研报存在后重建。</div></div>"""
        return _page("3000万组合方案 · AlphaScope", body, "#b45309")

    s = rep["summary"]
    cards = "".join(_stock_card(p) for p in rep["stocks"])

    body = f"""
{_header("index.html", "返回首页", "3000万组合方案")}
<style>{_EXTRA_CSS}</style>
<div class="cp-wrap">
  <div class="cp-h1">🏦 3000 万组合方案</div>
  <div class="cp-sub">贵州茅台 · 中国海油 · 光大银行 · 邮储银行　｜　单票上限 20%（600 万）　｜　目标年化 10%（300 万）　｜　分红再投资　｜　底仓做T增强</div>
  <p class="cp-lead">这一页是固定四股组合的完整执行方案，回答三件事：<b>怎么建仓</b>（总资金 3000 万，四只各 20% = 600 万，整手算好股数，剩 20% 留现金垫，分 3 批挂条件单等回踩）、<b>什么时候买</b>（日内 14:45 收盘确认 + 20 个交易日节奏 + 历史回踩概率）、<b>什么价位做T</b>（按 0.4×ATR 算好的正T买/卖价与反T卖/回补价、单次股数与净收益）。</p>
  <a class="cp-nm" href="stock_calc.html" style="display:inline-block;margin:2px 0 4px;font-size:12.5px;font-weight:800;color:#1d4ed8;background:#eff6ff;border:1px solid #bfdbfe;border-radius:999px;padding:5px 12px;text-decoration:none;">🔍 想看全部自选股的单股计划？进入单股建仓与做T ›</a>
  <div class="cp-warn">⚠ 关于「确保持有期间不发生亏损」：没有任何策略能绝对保证不亏。本页把它落成四道纪律：<b>分批低吸不追高</b>（等回踩，不一次买满）＋<b>永远留 ≥20% 现金垫</b>（最多只投 80%）＋<b>单票 −4.5% 止损 + 组合回撤熔断</b>＋<b>用股息/现金利息/做T 攒安全垫</b>（中性情景年防守收益约 {_wan(rep['t_scenarios'][1]['defensive'])} 万，足以覆盖一次全部止损的 {_wan(s['max_stop_loss'])} 万）。做不到绝对不亏，但能做到「亏得有限、赚得可拆解」。</div>
  {_kpis(rep)}
  {_allocation_visual(rep)}

  <div class="cp-h2" style="--c:#7c3aed;"><span class="bar"></span>📋 建仓总表<span class="tag">四只各 20% · 整手取整 · 现价口径</span></div>
  <p class="cp-note">四只各 20% 是本方案的基准分配：四只顶格刚好投出 80% = 2400 万，剩下 20% = 600 万现金垫拿来做T弹药和防回撤。若只想研究其中一只，请到「单股建仓与做T」页选择对应股票。</p>
  {_overview_table(rep)}

  <div class="cp-h2" style="--c:#b45309;"><span class="bar"></span>🎯 每只标的的执行卡<span class="tag">分批买点 · 止损 · 做T价位</span></div>
  <p class="cp-note">每张卡上半部分是「什么价买、买多少手」（触发价按研报买入区与支撑位算出，手数按整手取整），下半部分是「什么价做T、一次赚多少」（中轴 = 最新收盘价，每日开盘前用最新收盘价重算格子）。</p>
  {cards}

  {_timing_section(rep)}
  {_t_section(rep)}
  {_income_section(rep)}
  {_path_sim_section(rep)}
  {_risk_section(rep)}

  <div class="cp-foot">数据来源：本地 reports/ 最新一期研报（{_esc(str(rep.get('generated_from') or ''))}）与 .cache 日线（380 个交易日）；价位/止损/目标价取自研报 action_plan / technical，做T格子与回踩概率由日线统计计算。页面生成时间 {_esc(updated_at or '')}。<br>本页为量化规则与执行纪律说明，不构成投资建议；所有价格、股息率、目标价均会随行情与财报变化，请以最新数据为准。</div>
</div>
"""
    return _page("3000万组合方案 · AlphaScope", body, "#b45309")