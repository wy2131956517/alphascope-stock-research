"""单股建仓与做T计算器页面（stock_calc.html）。

对自选股里的每一只（A 股 / 港股 / 美股）单独生成完整计划（预算、整手/每手/股数、分批建仓、做T价位、止损、股息、收益拆解），
并在页面里嵌入一个纯前端计算器：选股 + 改总资金/仓位/做T次数/做T动用比例，所有数字即时重算。
数据全部来自 `strategies/capital_plan.py` 的 `build_all_stock_plans`（与四只组合示例同一套逻辑）。
预算与金额统一按人民币口径；港股按每手股数、美股 1 股起，价格保持本地币种并附汇率折算。
"""

from __future__ import annotations

import json
from html import escape as _esc
from typing import Any, Dict, List

from .capital_site import _EXTRA_CSS, _pct, _wan, _rc
from .market_buckets import A_BOARD_LABELS, a_board_counts, a_board_key
from .sector_site import _header, _page

_MK_LABEL = {"A": "A股", "HK": "港股", "US": "美股"}
_MK_UNIT = {"A": "手", "HK": "手", "US": "股"}

_SC_CSS = """
.sc-top-link{display:inline-flex;align-items:center;gap:6px;font-size:12.5px;font-weight:700;color:#1d4ed8;background:#eff6ff;border:1px solid #bfdbfe;border-radius:999px;padding:5px 12px;text-decoration:none;margin-top:6px;}
.sc-top-link:hover{background:#dbeafe;}
.sc-grid{grid-template-columns:repeat(auto-fit,minmax(170px,1fr));}
.sc-field-wide{grid-column:span 2;}
@media(max-width:720px){.sc-field-wide{grid-column:span 1;}}
.cp-field select{width:100%;box-sizing:border-box;border:1px solid #cbd5e1;border-radius:9px;padding:7px 9px;font-size:13px;font-family:inherit;color:#0f172a;background:#fff;}
.cp-field select:focus{outline:2px solid #93c5fd;border-color:#3b82f6;}
.sc-kpi-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin-top:12px;padding-top:12px;border-top:1px dashed #dbeafe;}
@media(max-width:980px){.sc-kpi-grid{grid-template-columns:repeat(2,minmax(0,1fr));}}
@media(max-width:720px){.sc-kpi-grid{grid-template-columns:1fr;}}
.sc-filter{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:10px 0 10px;}
.sc-filter input{flex:0 1 360px;min-width:200px;box-sizing:border-box;border:1px solid #cbd5e1;border-radius:10px;padding:8px 11px;font-size:13px;font-family:inherit;color:#0f172a;background:#fff;}
.sc-filter input:focus{outline:2px solid #93c5fd;border-color:#3b82f6;}
.sc-filter .cnt{font-size:12px;color:#64748b;}
.sc-mkt{display:flex;gap:6px;flex-wrap:wrap;align-items:center;}
.sc-mkt-btn{font-size:12px;font-weight:700;padding:6px 12px;border-radius:999px;border:1px solid #cbd5e1;background:#fff;color:#334155;cursor:pointer;font-family:inherit;}
.sc-mkt-btn:hover{background:#f1f5f9;}
.sc-mkt-btn.on{background:#0f766e;border-color:#0f766e;color:#fff;}
.sc-aboard{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-top:6px;transition:opacity .15s;}
.sc-aboard.dim{opacity:.45;}
.sc-aboard-title{font-size:11.5px;color:#64748b;font-weight:700;}
.sc-aboard-btn{font-size:11.5px;font-weight:700;padding:4px 10px;border-radius:999px;border:1px dashed #cbd5e1;background:#f8fafc;color:#475569;cursor:pointer;font-family:inherit;}
.sc-aboard-btn:hover{background:#e2e8f0;}
.sc-aboard-btn.on{background:#0e7490;border-color:#0e7490;border-style:solid;color:#fff;}
.sc-pick{display:inline-block;font-size:11.5px;font-weight:800;color:#1d4ed8;background:#eff6ff;border:1px solid #bfdbfe;border-radius:999px;padding:3px 10px;text-decoration:none;white-space:nowrap;}
.sc-pick:hover{background:#dbeafe;}
#sc-table tbody tr:hover{background:#f8fafc;}
#sc-table th,#sc-table td{padding-left:8px;padding-right:8px;}
.sc-strong{font-weight:800;color:#0f172a;}
.sc-tag{display:inline-block;font-size:10.5px;padding:1px 7px;border-radius:999px;background:#eef2f8;color:#475569;font-weight:700;white-space:nowrap;}
.sc-tag.hk{background:#fef3c7;color:#92400e;}
.sc-tag.us{background:#e0e7ff;color:#3730a3;}
.sc-tag.a{background:#dcfce7;color:#166534;}
.sc-empty{padding:18px;color:#b45309;font-size:13px;}
.sc-flow{font-size:12.5px;color:#475569;line-height:1.75;}
.sc-flow b{color:#0f172a;}
.sc-risk-list{margin:0;padding-left:18px;font-size:12.5px;line-height:1.85;color:#334155;}
.sc-mini-note{font-size:11.5px;color:#94a3b8;line-height:1.65;margin-top:6px;}
.sc-two{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:12px;margin-top:12px;}
"""

_SC_JS = r"""
const SC = __SC__;
const MK_LABEL = {A: 'A股', HK: '港股', US: '美股'};
const esc = function (s) {
  return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
};
const f2 = function (x) { return (x == null || !isFinite(x)) ? '—' : Number(x).toFixed(2); };
const f1 = function (x) { return (x == null || !isFinite(x)) ? '—' : Number(x).toFixed(1); };
const pct = function (x, nd, sign) {
  if (x == null || !isFinite(x)) return '—';
  const v = Number(x).toFixed(nd == null ? 1 : nd);
  return (sign === false ? '' : (x > 0 ? '+' : '')) + v + '%';
};
const wan = function (x) { return (x == null || !isFinite(x)) ? '—' : (x / 10000).toFixed(1); };
const yuan = function (x) { return Math.round(x).toLocaleString('zh-CN'); };
const clamp = function (v, a, b) { return Math.max(a, Math.min(b, v)); };
const ndOf = function (p) { return p.price_nd == null ? 2 : p.price_nd; };
const px = function (p, x) { const nd = ndOf(p); return (x == null || !isFinite(x)) ? '—' : Number(x).toFixed(nd); };
const unitOf = function (p) { return p.lot_unit || '手'; };
const curOf = function (p) { return p.currency || 'CNY'; };
const fxOf = function (p) { return p.fx_to_cny || 1; };
const lotOf = function (p) { return p.lot_size || 100; };
const crOf = function (p) { return p.cost_rate != null ? p.cost_rate : SC.cost_rate; };
const mkOf = function (p) { return p.market || 'A'; };
const mki = function (p) { return MK_LABEL[mkOf(p)] || mkOf(p); };
const divTaxNote = function (p) { return mkOf(p) === 'A' ? '长期持有免税估算' : '税前估算，未扣预扣税'; };
const localNote = function (p, localAmt) {
  if (curOf(p) === 'CNY') return '';
  return ' · 本地币 ' + yuan(localAmt) + ' ' + curOf(p);
};
function splitLots(total, weights) {
  if (total <= 0) return weights.map(function () { return 0; });
  const sw = weights.reduce(function (a, b) { return a + b; }, 0);
  if (sw <= 0) return weights.map(function () { return 0; });
  const raw = weights.map(function (w) { return total * w / sw; });
  const base = raw.map(function (x) { return Math.floor(x); });
  let rem = total - base.reduce(function (a, b) { return a + b; }, 0);
  const order = raw.map(function (x, i) { return [x - base[i], i]; }).sort(function (a, b) { return b[0] - a[0]; });
  for (let k = 0; k < rem; k++) base[order[k][1]] += 1;
  return base;
}
function defaultTpm(p) {
  const pm = (p.t_stats && p.t_stats.t_both_per_month) || 2;
  return Math.max(1, Math.round(pm * 0.5));
}
function readInputs() {
  const sel = document.getElementById('sc-symbol');
  const p = SC.plans.find(function (x) { return x.symbol === sel.value; }) || SC.plans[0];
  // 全部自动计算，无需用户手填任何参数：
  // 总资金按 3000 万组合基准；单票仓位取自动规则上限（<=20%）；
  // 做T次数按该股近 120 日历史双向触格频率 × 0.5（至少 1 次/月）；
  // 单次做T动用底仓固定为策略默认 10%。
  const totalWan = 3000;
  let weight = SC.max_weight_pct;
  let tpm = defaultTpm(p);
  let tfrac = 10;
  const rawWeight = weight;
  weight = clamp(weight, 0, SC.max_weight_pct);
  tfrac = clamp(tfrac, 1, 50);
  tpm = clamp(tpm, 0, 60);
  return { p: p, totalWan: totalWan, weight: weight, rawWeight: rawWeight, tpm: tpm, tfrac: tfrac };
}
function calc(p, totalWan, weight, tfrac) {
  const total = totalWan * 10000;
  const budget = Math.round(total * weight / 100);
  const fx = fxOf(p);
  const lot = lotOf(p);
  const cr = crOf(p);
  const lotCost = p.price * lot * fx;
  const totalLots = lotCost > 0 ? Math.floor(budget / lotCost) : 0;
  const estCost = totalLots * lot * p.price * fx;
  const estCostLocal = totalLots * lot * p.price;
  const residual = Math.max(0, budget - estCost);
  const div = budget * p.dividend_yield_pct / 100;
  const cashInc = residual * SC.cash_yield_pct / 100;
  const step = p.t.step;
  const tLots = totalLots > 0 ? Math.min(Math.max(1, Math.round(totalLots * tfrac / 100)), totalLots) : 0;
  const tShares = tLots * lot;
  const tAmount = tShares * p.price * fx;
  const tAmountLocal = tShares * p.price;
  const gross = tShares * step * fx;
  const grossLocal = tShares * step;
  const cost = tAmount * cr;
  const net = tShares > 0 ? Math.max(0, gross - cost) : 0;
  return { total: total, budget: budget, fx: fx, lot: lot, cr: cr, totalLots: totalLots, estCost: estCost, estCostLocal: estCostLocal, residual: residual, div: div, cashInc: cashInc, tLots: tLots, tShares: tShares, tAmount: tAmount, tAmountLocal: tAmountLocal, gross: gross, grossLocal: grossLocal, cost: cost, net: net };
}
function kpisHtml(p, c, tpm) {
  const tAnnual = tpm * 12 * c.net;
  const defensive = c.div + c.cashInc + tAnnual;
  const target = c.budget * SC.target_annual_pct / 100;
  const need = Math.max(0, target - defensive);
  const loss = c.estCost * Math.abs(p.stop_loss_pct) / 100;
  const unit = unitOf(p);
  const items = [
    ['该股投入预算', wan(c.budget) + ' 万', '总资金 ' + (c.total > 0 ? (c.total / 10000).toFixed(0) : '0') + ' 万 × 仓位 ' + f1(c.budget > 0 && c.total > 0 ? c.budget / c.total * 100 : 0) + '%（单票上限 ' + SC.max_weight_pct + '%）', '#2563eb'],
    ['按现价可买', c.totalLots + ' ' + unit, '共 ' + (c.totalLots * c.lot).toLocaleString('zh-CN') + ' 股（每' + unit + ' ' + c.lot + ' 股）· 约 ' + wan(c.estCost) + ' 万人民币' + localNote(p, c.estCostLocal) + ' · 余现金 ' + wan(c.residual) + ' 万', '#7c3aed'],
    ['年股息（按预算）', wan(c.div) + ' 万', '股息率 ' + f2(p.dividend_yield_pct) + '% · ' + divTaxNote(p), '#059669'],
    ['单次做T净收益', '约 ' + yuan(c.net) + ' 元', c.tLots + ' ' + unit + '（' + c.tShares.toLocaleString('zh-CN') + ' 股 ≈ ' + wan(c.tAmount) + ' 万人民币）· 动用底仓 ' + f1(c.totalLots > 0 ? c.tLots / c.totalLots * 100 : 0) + '%', '#d97706'],
    ['做T年收益', yuan(tAnnual) + ' 元', '每月 ' + tpm + ' 次 × 12 · 扣来回成本 ' + f2(c.cr * 100) + '%', '#b45309'],
    ['防守收益合计', wan(defensive) + ' 万', '股息 + 现金利息 + 做T，占预算 ' + (c.budget > 0 ? f1(defensive / c.budget * 100) : 0) + '%', '#0891b2'],
    ['距 10% 目标还差', wan(need) + ' 万', '相对预算年化 ' + (c.budget > 0 ? f1(need / c.budget * 100) : 0) + '% · 需股价/估值修复补足', '#6d28d9'],
    ['全部止损最大亏损', wan(loss) + ' 万', '止损价 ' + px(p, p.stop_loss) + ' ' + curOf(p) + '（' + pct(p.stop_loss_pct) + '）· 占预算 ' + (c.budget > 0 ? f1(loss / c.budget * 100) : 0) + '%', '#dc2626']
  ];
  return items.map(function (it) {
    return '<div class="cp-out"><div class="k">' + esc(it[0]) + '</div><div class="v">' + esc(it[1]) + '</div><div class="n">' + esc(it[2]) + '</div></div>';
  }).join('');
}
function detailHtml(p, c, tpm, tfrac) {
  const ts = p.t_stats || {};
  const pb = ts.pullback_probs_20d || {};
  const unit = unitOf(p);
  const cur = curOf(p);
  const weights = p.batches.map(function (b) { return b.weight_pct || 0; });
  const lotsSplit = splitLots(c.totalLots, weights);
  let rows = '';
  let planned = 0;
  p.batches.forEach(function (b, i) {
    if (b.skipped || b.price == null) {
      rows += '<tr class="skip"><td>' + esc(b.name) + '</td><td class="r">—</td><td class="r">—</td><td class="r">—</td><td class="r">—</td><td class="r">—</td><td><div class="cp-cond">' + esc(b.condition) + '</div></td></tr>';
    } else {
      const lots = lotsSplit[i];
      const amt = lots * c.lot * b.price * c.fx;
      planned += amt;
      rows += '<tr' + (b.name && b.name.indexOf('第 2') === 0 ? ' class="hl"' : '') + '><td><b>' + esc(b.name) + '</b></td><td class="r">' + b.weight_pct + '%</td><td class="r"><b>' + px(p, b.price) + '</b></td><td class="r">' + pct(b.distance_pct, 2) + '</td><td class="r">' + lots + ' ' + unit + '</td><td class="r">' + wan(amt) + ' 万</td><td><div class="cp-cond">' + esc(b.condition) + '</div></td></tr>';
    }
  });
  const bothDays = ts.t_both_pct == null ? '—' : Math.round(ts.t_both_pct * (ts.t_valid_days || 120) / 100);
  const tAnnual = tpm * 12 * c.net;
  const defensive = c.div + c.cashInc + tAnnual;
  const target = c.budget * SC.target_annual_pct / 100;
  const need = Math.max(0, target - defensive);
  const loss = c.estCost * Math.abs(p.stop_loss_pct) / 100;
  const lotRule = mkOf(p) === 'HK' ? ('港股按每手股数下单（1 手 = ' + lotOf(p) + ' 股）') : (mkOf(p) === 'US' ? '美股 1 股起下单' : 'A 股 100 股/手');
  const chgCls = (p.change_pct || 0) > 0 ? 'up' : ((p.change_pct || 0) < 0 ? 'down' : 'muted');
  const hlong = (p.horizons && p.horizons.h_long != null) ? p.horizons.h_long : '—';
  const reportLink = p.report_href ? '<a class="cp-nm" href="' + esc(p.report_href) + '" style="font-weight:700;color:#2563eb;">完整研报 ›</a>' : '';
  const fxNote = cur === 'CNY' ? '' : ' · 汇率 1 ' + cur + ' = ' + p.fx_to_cny + ' CNY';
  const head = '<div class="cp-card-head"><div><div class="cp-card-title"><span style="color:' + esc(p.color) + ';">' + esc(p.name) + '</span> <span class="cp-pill ' + _rc_js(p.rating) + '">' + esc(p.rating || '') + '</span> <span class="sc-tag ' + esc(mkOf(p).toLowerCase()) + '">' + esc(mki(p)) + '</span></div>'
    + '<div class="cp-card-meta">' + esc(p.symbol) + ' · ' + esc(p.sector_name || '') + ' · ' + esc(p.trend_status || '') + ' · PE ' + (p.pe_ttm == null ? '—' : p.pe_ttm) + ' / PB ' + (p.pb == null ? '—' : p.pb) + ' · 股息率 <b>' + f2(p.dividend_yield_pct) + '%</b> · 综合分 <b>' + (p.overall_score == null ? '—' : p.overall_score) + '</b> · 长期分 <b>' + hlong + '</b> · ' + reportLink + fxNote + '</div></div>'
    + '<div style="text-align:right;"><div class="cp-card-price">' + px(p, p.price) + ' <span style="font-size:11px;color:#64748b;">' + esc(cur) + '</span> <span class="' + chgCls + '" style="font-size:12px;">' + pct(p.change_pct, 2) + '</span></div><div class="cp-muted">ATR14 ' + px(p, p.atr14) + '（' + f2(p.atr_pct) + '%）</div></div></div>';
  const localCost = cur === 'CNY' ? '' : ' · 本地币 ' + yuan(c.estCostLocal) + ' ' + cur;
  const stats = '<div class="cp-stats">'
    + '<div class="cp-stat"><div class="k">买入区（研报）</div><div class="v">' + px(p, p.zone_low) + ' ~ ' + px(p, p.zone_high) + '</div><div class="n">上沿距现价 ' + pct((p.zone_high / p.price - 1) * 100, 2) + ' · ' + esc(cur) + '</div></div>'
    + '<div class="cp-stat"><div class="k">止损位（收盘价）</div><div class="v down">' + px(p, p.stop_loss) + '</div><div class="n">' + pct(p.stop_loss_pct) + ' · 跌破减半、3 日不收回清仓</div></div>'
    + '<div class="cp-stat"><div class="k">研报保守目标</div><div class="v up">' + px(p, p.target_price) + '</div><div class="n">空间 ' + pct(p.target_upside_pct) + '（非承诺）</div></div>'
    + '<div class="cp-stat"><div class="k">MA20 / MA60</div><div class="v">' + px(p, p.ma20) + ' / ' + px(p, p.ma60) + '</div><div class="n">现价' + (p.price >= p.ma20 ? '站上' : '低于') + ' MA20</div></div>'
    + '<div class="cp-stat"><div class="k">年股息（按预算）</div><div class="v">' + wan(c.div) + ' 万</div><div class="n">股息率 ' + f2(p.dividend_yield_pct) + '% · ' + divTaxNote(p) + '</div></div>'
    + '<div class="cp-stat"><div class="k">按现价可买</div><div class="v">' + c.totalLots + ' ' + unit + '</div><div class="n">约 ' + wan(c.estCost) + ' 万人民币' + localCost + '</div></div>'
    + '</div>';
  const batchBox = '<div class="cp-box"><h4>分批建仓表（总计 ' + c.totalLots + ' ' + unit + ' · 按触发价全部成交约 ' + wan(planned) + ' 万人民币）</h4><table class="cp-mini"><tr><th>批次</th><th class="r">比例</th><th class="r">触发价(' + esc(cur) + ')</th><th class="r">距现价</th><th class="r">数量</th><th class="r">金额(CNY)</th><th>触发条件</th></tr>' + rows + '</table></div>';
  const tBox = '<div class="cp-box"><h4>做T价位表（以最新收盘 ' + px(p, p.price) + ' ' + esc(cur) + ' 为锚 · 单边 ' + f2(SC.t_atr_k) + '×ATR = ' + px(p, p.t.step) + ' ' + esc(cur) + ' / ' + f2(p.t.step_pct) + '%）</h4>'
    + '<table class="cp-mini"><tr><th>项目</th><th class="r">价位</th><th>操作</th></tr>'
    + '<tr><td><b>正T · 先买后卖</b></td><td class="r">买 ' + px(p, p.t.buy_price) + ' → 卖 ' + px(p, p.t.sell_price) + '</td><td>回踩 ' + px(p, p.t.buy_price) + ' 买 ' + c.tShares.toLocaleString('zh-CN') + ' 股，反弹到 ' + px(p, p.t.sell_price) + ' 卖等量底仓</td></tr>'
    + '<tr><td><b>反T · 先卖后买</b></td><td class="r">卖 ' + px(p, p.t.sell_price) + ' → 买回 ' + px(p, p.t.buy_price) + '</td><td>冲高 ' + px(p, p.t.sell_price) + ' 先卖 ' + c.tShares.toLocaleString('zh-CN') + ' 股，回落到 ' + px(p, p.t.buy_price) + ' 买回</td></tr>'
    + '<tr><td>单次动用</td><td class="r">' + c.tLots + ' ' + unit + '</td><td>约 ' + wan(c.tAmount) + ' 万人民币' + localNote(p, c.tAmountLocal) + '（底仓 ' + f1(c.totalLots > 0 ? c.tLots / c.totalLots * 100 : 0) + '%）</td></tr>'
    + '<tr><td>单次毛收益 − 成本</td><td class="r up"><b>≈ ' + yuan(c.net) + ' 元</b></td><td>毛 ' + yuan(c.gross) + ' 元 − 来回成本 ' + yuan(c.cost) + ' 元（' + f2(c.cr * 100) + '%）</td></tr>'
    + '<tr><td>历史触发机会</td><td class="r">' + bothDays + ' 天 / ' + (ts.t_valid_days || 120) + ' 日</td><td>双向都够到格子 ' + (ts.t_both_pct == null ? '—' : f1(ts.t_both_pct) + '%') + '（约 ' + (ts.t_both_per_month == null ? '—' : f1(ts.t_both_per_month)) + ' 次/月）；日均振幅 ' + (ts.avg_amp_120 == null ? '—' : f1(ts.avg_amp_120) + '%') + '</td></tr>'
    + '</table><div class="cp-cond" style="margin-top:6px;">* 行情每天变：开盘前把「中轴」改成昨日收盘价，买入价 = 中轴 − ' + px(p, p.t.step) + '，卖出价 = 中轴 + ' + px(p, p.t.step) + '（按 ATR 自动伸缩，报价精度随市场）。单边价差至少 3 个最小价位才做；' + esc(mki(p)) + '来回成本按 ' + f2(c.cr * 100) + '% 计，正T/反T均需覆盖成本。</div></div>';
  const incomeRows = ''
    + '<tr><td>投入预算</td><td class="r"><b>' + wan(c.budget) + ' 万</b></td><td class="r">' + f1(c.budget > 0 && c.total > 0 ? c.budget / c.total * 100 : 0) + '% 总资金（人民币）</td></tr>'
    + '<tr><td>按现价买入花费</td><td class="r"><b>' + wan(c.estCost) + ' 万</b></td><td class="r">' + c.totalLots + ' ' + unit + localCost + '</td></tr>'
    + '<tr><td>剩余现金（预算 − 实际）</td><td class="r">' + wan(c.residual) + ' 万</td><td class="r">按年化 ' + f1(SC.cash_yield_pct) + '% 计息</td></tr>'
    + '<tr><td>年股息</td><td class="r up"><b>' + wan(c.div) + ' 万</b></td><td class="r">股息率 ' + f2(p.dividend_yield_pct) + '%（按预算估 · ' + divTaxNote(p) + '）</td></tr>'
    + '<tr><td>现金利息</td><td class="r">' + yuan(c.cashInc) + ' 元</td><td class="r">剩余现金 × ' + f1(SC.cash_yield_pct) + '%</td></tr>'
    + '<tr><td>做T年收益</td><td class="r up"><b>' + yuan(tAnnual) + ' 元</b></td><td class="r">' + tpm + ' 次/月 × 12 × ' + yuan(c.net) + ' 元</td></tr>'
    + '<tr class="total"><td>防守收益合计</td><td class="r">' + wan(defensive) + ' 万</td><td class="r">占预算 ' + (c.budget > 0 ? f1(defensive / c.budget * 100) : 0) + '%</td></tr>'
    + '<tr class="total"><td>距 ' + f1(SC.target_annual_pct) + '% 目标还差</td><td class="r">' + wan(need) + ' 万</td><td class="r">相对预算年化 ' + (c.budget > 0 ? f1(need / c.budget * 100) : 0) + '%</td></tr>';
  const incomeBox = '<div class="cp-box"><h4>💰 这一笔钱的收益拆解（该股单独 · 人民币口径）</h4><table class="cp-mini"><tr><th>项目</th><th class="r">金额</th><th class="r">口径</th></tr>' + incomeRows + '</table>'
    + '<div class="cp-cond" style="margin-top:6px;">目标 = 该股预算 × ' + f1(SC.target_annual_pct) + '%。前三块（股息 + 现金利息 + 做T）是防守收益，缺口需要股价/估值修复来补，不是承诺得到。港股/美股金额已按 1 ' + esc(cur) + ' = ' + c.fx + ' 元人民币折算（预算与净值统一人民币口径）。</div></div>';
  const histBox = '<div class="cp-box"><h4>📉 历史统计（近 250 / 120 交易日）</h4><table class="cp-mini">'
    + '<tr><th>20 日内回踩 1%</th><td class="r"><b>' + pct(pb['1.0'], 1, false) + '</b></td><th>回踩 2%</th><td class="r"><b>' + pct(pb['2.0'], 1, false) + '</b></td></tr>'
    + '<tr><th>回踩 3%</th><td class="r">' + pct(pb['3.0'], 1, false) + '</td><th>回踩 4.5%</th><td class="r">' + pct(pb['4.5'], 1, false) + '</td></tr>'
    + '<tr><th>近 120 日均振幅</th><td class="r">' + (ts.avg_amp_120 == null ? '—' : f1(ts.avg_amp_120) + '%') + '</td><th>近 60 日均振幅</th><td class="r">' + (ts.avg_amp_60 == null ? '—' : f1(ts.avg_amp_60) + '%') + '</td></tr>'
    + '<tr><th>盘中触及 MA20 天数占比</th><td class="r">' + (ts.ma20_touch_pct == null ? '—' : f1(ts.ma20_touch_pct) + '%') + '</td><th>双向触格（机会上限）</th><td class="r">' + (ts.t_both_pct == null ? '—' : f1(ts.t_both_pct) + '%（约 ' + f1(ts.t_both_per_month) + ' 次/月）') + '</td></tr>'
    + '</table><div class="sc-mini-note">回踩概率 = 历史上任一天之后 20 个交易日内最低价触及「当时收盘价 − x%」的比例；双向触格 = 当日最高、最低分别越过昨收 ± 0.4×ATR 的天数占比（日线无法证明先后顺序，不代表能成交在极值价）。均为历史频率，不是预测。</div></div>';
  const riskBox = '<div class="cp-box"><h4>🛡 止损与纪律（该股单独）</h4><div class="sc-flow">'
    + '<b>止损位：</b>' + px(p, p.stop_loss) + ' ' + esc(cur) + '（距现价 ' + pct(p.stop_loss_pct) + '）；按现价满仓（' + c.totalLots + ' ' + unit + '）估算最大亏损约 <b>' + wan(loss) + ' 万人民币</b>，占预算 ' + (c.budget > 0 ? f1(loss / c.budget * 100) : 0) + '%。收盘跌破止损：次日不补仓，已建仓位先减半，3 个交易日未收回则清仓。</div>'
    + '<ul class="sc-risk-list" style="margin-top:6px;">'
    + '<li>买入：A 股只在 <b>14:45 之后</b>按收盘价确认触发；港股/美股可在尾盘时段按收盘价附近确认，避免盘中假破位；不追高于触发价 2%。</li>'
    + '<li>分批：第 1 批 30% 试仓，回踩买区下沿加主仓，深支撑或右侧确认补剩余；20 个交易日未触发的条件单按新价格重算。</li>'
    + '<li>做T：只动用底仓 <b>' + f1(c.totalLots > 0 ? c.tLots / c.totalLots * 100 : 0) + '%（' + c.tLots + ' ' + unit + '，约 ' + wan(c.tAmount) + ' 万人民币）</b>；价差必须覆盖来回成本约 ' + f2(c.cr * 100) + '%；财报日、除权除息日、重大公告日不做T。</li>'
    + '<li>交易制度：A 股 T+1（做T需用底仓）；港股、美股 T+0。' + lotRule + '。</li>'
    + '<li>做T失败：正T买入后不涨，尾盘卖回等量底仓；反T卖出后不回落，尾盘买回，不增加隔夜仓位。</li>'
    + '<li>股息与目标价：目标价来自研报保守目标（' + px(p, p.target_price) + '，空间 ' + pct(p.target_upside_pct) + '），不是承诺；股息率按最新一期估算，实际看公司公告。</li>'
    + '</ul></div>';
  return '<div class="cp-card" style="--c:' + esc(p.color) + ';">' + head + stats + '<div class="cp-split">' + batchBox + tBox + '</div></div>'
    + '<div class="sc-two">' + incomeBox + histBox + '</div>'
    + '<div class="sc-two" style="grid-template-columns:1fr;">' + riskBox + '</div>';
}
function _rc_js(rc) {
  if (rc === '强烈推荐' || rc === '建议买入') return 'buy';
  if (rc === '逢低关注') return 'watch';
  return 'hold';
}
function render() {
  const inp = readInputs();
  const p = inp.p;
  const c = calc(p, inp.totalWan, inp.weight, inp.tfrac);
  document.getElementById('sc-kpi-grid').innerHTML = kpisHtml(p, c, inp.tpm);
  document.getElementById('sc-detail').innerHTML = detailHtml(p, c, inp.tpm, inp.tfrac);
  const warn = document.getElementById('sc-warn');
  let msgs = [];
  if (inp.totalWan <= 0) msgs.push('总资金需大于 0。');
  if (inp.weight <= 0) msgs.push('该股仓位需大于 0。');
  if (c.totalLots <= 0 && inp.totalWan > 0 && inp.weight > 0) msgs.push('预算 ' + wan(c.budget) + ' 万人民币，不足买入 1 ' + unitOf(p) + '（1 ' + unitOf(p) + ' = ' + lotOf(p) + ' 股，约 ' + yuan(p.price * lotOf(p) * fxOf(p)) + ' 元人民币）：请提高总资金/仓位，或换价格更低的股票。');
  if (inp.rawWeight > SC.max_weight_pct + 1e-9) msgs.push('该股仓位已按单票上限 ' + SC.max_weight_pct + '% 封顶（' + wan(c.total * SC.max_weight_pct / 100) + ' 万）。');
  warn.textContent = msgs.join(' ');
  warn.style.display = msgs.length ? 'block' : 'none';
  const btn = document.querySelectorAll('#sc-table .sc-pick');
  btn.forEach(function (a) { if (a.getAttribute('data-symbol') === p.symbol) { a.style.background = '#dbeafe'; } });
}
function applyStock(sym, resetTpm) {
  const sel = document.getElementById('sc-symbol');
  if (!SC.plans.some(function (x) { return x.symbol === sym; })) return;
  sel.value = sym;
  render();
}
let scMkt = 'all';
let scAboard = 'ALL';
function scMatchAb(board, sel) {
  if (!sel || sel === 'ALL') return true;
  if (sel === 'sh') return board === 'sh_main' || board === 'star';
  if (sel === 'sz') return board === 'sz_main' || board === 'chinext';
  return board === sel;
}
function applyScFilter() {
  const search = document.getElementById('sc-search');
  const q0 = search ? search.value.trim().toLowerCase() : '';
  const q = q0.replace(/\s+/g, ' ');
  const qrev = q.length >= 2 ? q.split('').reverse().join('') : q;
  const rows = document.querySelectorAll('#sc-table tbody tr');
  let n = 0;
  rows.forEach(function (tr) {
    const m = tr.getAttribute('data-market') || 'A';
    const ab = tr.getAttribute('data-aboard') || '';
    const hitM = scMkt === 'all' || (scMkt === 'A' ? (m === 'A' && scMatchAb(ab, scAboard)) : m === scMkt);
    const ds = (tr.getAttribute('data-search') || '').toLowerCase();
    const hitQ = !q || ds.indexOf(q) >= 0 || (qrev !== q && ds.indexOf(qrev) >= 0);
    const hit = hitM && hitQ;
    tr.style.display = hit ? '' : 'none';
    if (hit) n += 1;
  });
  const cnt = document.getElementById('sc-count');
  if (cnt) cnt.textContent = '显示 ' + n + ' / ' + rows.length + ' 只';
  document.querySelectorAll('.sc-mkt-btn').forEach(function (b) {
    if (b.getAttribute('data-mkt') === scMkt) b.classList.add('on'); else b.classList.remove('on');
  });
  document.querySelectorAll('.sc-aboard-btn').forEach(function (b) {
    if (scMkt === 'A' && b.getAttribute('data-aboard') === scAboard) b.classList.add('on'); else b.classList.remove('on');
  });
  const abBox = document.getElementById('sc-aboard');
  if (abBox) abBox.classList.toggle('dim', scMkt === 'HK' || scMkt === 'US');
}
document.addEventListener('DOMContentLoaded', function () {
  const sel = document.getElementById('sc-symbol');
  const params = new URLSearchParams(location.search);
  const qsym = params.get('symbol');
  const initP = (qsym && SC.plans.some(function (x) { return x.symbol === qsym; })) ? qsym : (SC.plans.some(function (x) { return x.symbol === '600519'; }) ? '600519' : (SC.plans[0] && SC.plans[0].symbol));
  if (initP) sel.value = initP;
  sel.addEventListener('change', function () {
    render();
    try { history.replaceState(null, '', '?symbol=' + encodeURIComponent(sel.value)); } catch (e) {}
  });
  document.querySelectorAll('#sc-table .sc-pick').forEach(function (a) {
    a.addEventListener('click', function (ev) {
      ev.preventDefault();
      applyStock(a.getAttribute('data-symbol'), true);
      try { history.replaceState(null, '', '?symbol=' + encodeURIComponent(a.getAttribute('data-symbol'))); } catch (e) {}
      const top = document.querySelector('.cp-calc');
      if (top && top.scrollIntoView) top.scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
  });
  const search = document.getElementById('sc-search');
  if (search) {
    let scComposing = false;
    search.addEventListener('compositionstart', function () { scComposing = true; });
    search.addEventListener('compositionend', function () { scComposing = false; applyScFilter(); });
    search.addEventListener('input', function () { if (!scComposing) applyScFilter(); });
  }
  document.querySelectorAll('.sc-mkt-btn').forEach(function (b) {
    b.addEventListener('click', function () {
      scMkt = b.getAttribute('data-mkt') || 'all';
      if (scMkt !== 'A') scAboard = 'ALL';
      applyScFilter();
    });
  });
  document.querySelectorAll('.sc-aboard-btn').forEach(function (b) {
    b.addEventListener('click', function () {
      scMkt = 'A';
      scAboard = b.getAttribute('data-aboard') || 'ALL';
      applyScFilter();
    });
  });
  render();
});
"""


def _rc_pill(rating: str) -> str:
    return f'<span class="cp-pill {_rc(rating or "")}">{_esc(rating or "")}</span>'


def _mk_label(m: str) -> str:
    return _MK_LABEL.get(m or "A", m or "A")


def _mk_unit(m: str) -> str:
    return _MK_UNIT.get(m or "A", "手")


def _payload(res: Dict[str, Any]) -> Dict[str, Any]:
    plans: List[Dict[str, Any]] = []
    for p in res.get("plans") or []:
        t = p.get("t") or {}
        ts = p.get("t_stats") or {}
        market = p.get("market") or "A"
        plans.append(
            {
                "symbol": p["symbol"],
                "name": p["name"],
                "color": p.get("color") or "#2563eb",
                "market": market,
                "currency": p.get("currency") or {"A": "CNY", "HK": "HKD", "US": "USD"}.get(market, "CNY"),
                "lot_size": p.get("lot_size") or (1 if market == "US" else 100),
                "lot_unit": p.get("lot_unit") or _mk_unit(market),
                "fx_to_cny": p.get("fx_to_cny") or 1.0,
                "price_nd": p.get("price_nd") if p.get("price_nd") is not None else (3 if market == "HK" else 2),
                "cost_rate": round((p.get("cost_rate_pct") if p.get("cost_rate_pct") is not None else 0.14) / 100.0, 5),
                "sector_name": p.get("sector_name") or "",
                "report_href": p.get("report_href") or "",
                "rating": p.get("rating") or "",
                "overall_score": p.get("overall_score"),
                "price": p["price"],
                "change_pct": p.get("change_pct"),
                "pe_ttm": p.get("pe_ttm"),
                "pb": p.get("pb"),
                "dividend_yield_pct": p.get("dividend_yield_pct") or 0,
                "trend_status": p.get("trend_status") or "",
                "horizons": p.get("horizons") or {},
                "zone_low": p.get("zone_low"),
                "zone_high": p.get("zone_high"),
                "stop_loss": p.get("stop_loss"),
                "stop_loss_pct": p.get("stop_loss_pct"),
                "target_price": p.get("target_price"),
                "target_upside_pct": p.get("target_upside_pct"),
                "ma20": p.get("ma20"),
                "ma60": p.get("ma60"),
                "atr14": p.get("atr14"),
                "atr_pct": p.get("atr_pct"),
                "regime": p.get("regime"),
                "exit_plan": p.get("exit_plan"),
                "batches": [
                    {
                        "name": b.get("name"),
                        "weight_pct": b.get("weight_pct"),
                        "price": b.get("price"),
                        "lots": b.get("lots"),
                        "amount": b.get("amount"),
                        "distance_pct": b.get("distance_pct"),
                        "condition": b.get("condition"),
                        "skipped": bool(b.get("skipped")),
                    }
                    for b in (p.get("batches") or [])
                ],
                "t": {
                    "anchor": t.get("anchor"),
                    "step": t.get("step"),
                    "step_pct": t.get("step_pct"),
                    "buy_price": t.get("buy_price"),
                    "sell_price": t.get("sell_price"),
                    "amount": t.get("amount"),
                    "net": t.get("net"),
                    "lots": t.get("lots"),
                },
                "t_stats": {
                    "t_both_pct": ts.get("t_both_pct"),
                    "t_both_per_month": ts.get("t_both_per_month"),
                    "t_up_pct": ts.get("t_up_pct"),
                    "t_down_pct": ts.get("t_down_pct"),
                    "t_valid_days": ts.get("t_valid_days"),
                    "avg_amp_60": ts.get("avg_amp_60"),
                    "avg_amp_120": ts.get("avg_amp_120"),
                    "ma20_touch_pct": ts.get("ma20_touch_pct"),
                    "pullback_probs_20d": ts.get("pullback_probs_20d") or {},
                },
            }
        )
    return {
        "max_weight_pct": res["assumptions"]["max_weight_pct"],
        "target_annual_pct": res["assumptions"]["target_annual_pct"],
        "t_atr_k": res["assumptions"]["t_atr_k"],
        "cost_rate": round(res["assumptions"]["cost_rate_pct"] / 100.0, 5),
        "cash_yield_pct": res["assumptions"]["cash_yield_pct"],
        "fx_to_cny": res["assumptions"].get("fx_to_cny") or {},
        "plans": plans,
    }


def _server_detail(p: Dict[str, Any], total_capital: float, tpm: int = 5, tfrac_pct: float = 10.0) -> str:
    """无 JS 时的默认展示（默认 600519 · 3000 万 · 20% · 10% 做T仓）；支持多市场字段。"""
    t = p.get("t") or {}
    ts = p.get("t_stats") or {}
    pb = ts.get("pullback_probs_20d") or {}
    market = p.get("market") or "A"
    cur = p.get("currency") or "CNY"
    unit = p.get("lot_unit") or _mk_unit(market)
    lot = int(p.get("lot_size") or (1 if market == "US" else 100))
    fx = float(p.get("fx_to_cny") or 1.0)
    cr = float(p.get("cost_rate_pct") or 0.14) / 100.0
    nd = int(p.get("price_nd") if p.get("price_nd") is not None else (3 if market == "HK" else 2))

    def fm(v: Any) -> str:
        try:
            return f"{float(v):.{nd}f}"
        except (TypeError, ValueError):
            return "—"

    total_lots = p.get("total_lots") or 0
    budget = p.get("budget") or 0.0
    est_cost = p.get("est_full_cost") or 0.0
    residual = max(0.0, budget - est_cost)
    div = p.get("dividend_income") or 0.0
    cash_inc = residual * 1.5 / 100.0
    t_lots = max(1, round(total_lots * tfrac_pct / 100.0)) if total_lots > 0 else 0
    t_lots = min(t_lots, total_lots)
    t_shares = t_lots * lot
    t_amount = round(t_shares * p["price"] * fx, 0)
    gross = round(t_shares * (t.get("step") or 0) * fx, 0)
    cost = round(t_amount * cr, 0)
    net = max(0.0, gross - cost) if t_shares else 0.0
    t_annual = tpm * 12 * net
    defensive = div + cash_inc + t_annual
    target = budget * 10.0 / 100.0
    need = max(0.0, target - defensive)
    loss = est_cost * abs(p.get("stop_loss_pct") or 0) / 100.0
    chg = p.get("change_pct")
    chg_cls = "up" if (chg or 0) > 0 else ("down" if (chg or 0) < 0 else "muted")
    hlong = (p.get("horizons") or {}).get("h_long")
    report_link = f'<a class="cp-nm" href="{_esc(p.get("report_href") or "#")}" style="font-weight:700;color:#2563eb;">完整研报 ›</a>'
    rows = ""
    for b in p.get("batches") or []:
        if b.get("skipped") or b.get("price") is None:
            rows += (
                f"<tr class='skip'><td>{_esc(b.get('name'))}</td><td class='r'>—</td><td class='r'>—</td><td class='r'>—</td><td class='r'>—</td><td class='r'>—</td>"
                f"<td><div class='cp-cond'>{_esc(b.get('condition'))}</div></td></tr>"
            )
        else:
            rows += (
                f"<tr class='{'hl' if str(b.get('name', '')).startswith('第 2') else ''}'><td><b>{_esc(b.get('name'))}</b></td><td class='r'>{b.get('weight_pct')}%</td>"
                f"<td class='r'><b>{fm(b['price'])}</b></td><td class='r'>{_pct(b.get('distance_pct'), nd=2)}</td>"
                f"<td class='r'>{b.get('lots')} {unit}</td><td class='r'>{_wan(b.get('amount'))} 万</td>"
                f"<td><div class='cp-cond'>{_esc(b.get('condition'))}</div></td></tr>"
            )
    both_days = round((ts.get("t_both_pct") or 0) * (ts.get("t_valid_days") or 120) / 100.0)
    hist_rows = (
        f"<tr><th>20 日内回踩 1%</th><td class='r'><b>{_pct(pb.get('1.0'), sign=False)}</b></td><th>回踩 2%</th><td class='r'><b>{_pct(pb.get('2.0'), sign=False)}</b></td></tr>"
        f"<tr><th>回踩 3%</th><td class='r'>{_pct(pb.get('3.0'), sign=False)}</td><th>回踩 4.5%</th><td class='r'>{_pct(pb.get('4.5'), sign=False)}</td></tr>"
        f"<tr><th>近 120 日均振幅</th><td class='r'>{ts.get('avg_amp_120', '—')}%</td><th>近 60 日均振幅</th><td class='r'>{ts.get('avg_amp_60', '—')}%</td></tr>"
        f"<tr><th>盘中触及 MA20 天数占比</th><td class='r'>{ts.get('ma20_touch_pct', '—')}%</td><th>双向触格（机会上限）</th><td class='r'>{ts.get('t_both_pct', '—')}%（约 {ts.get('t_both_per_month', '—')} 次/月）</td></tr>"
    )
    return f"""
<div class="cp-card" style="--c:{p.get('color', '#2563eb')};">
  <div class="cp-card-head">
    <div>
      <div class="cp-card-title"><span style="color:{p.get('color', '#2563eb')};">{_esc(p.get('name'))}</span> {_rc_pill(p.get('rating', ''))} <span class="sc-tag {market.lower()}">{_esc(_mk_label(market))}</span></div>
      <div class="cp-card-meta">{_esc(p.get('symbol'))} · {_esc(p.get('sector_name', ''))} · {_esc(p.get('trend_status', ''))} · PE {p.get('pe_ttm')} / PB {p.get('pb')} · 股息率 <b>{p.get('dividend_yield_pct', 0):.2f}%</b> · 综合分 <b>{p.get('overall_score')}</b> · 长期分 <b>{hlong if hlong is not None else '—'}</b> · {report_link}</div>
    </div>
    <div style="text-align:right;">
      <div class="cp-card-price">{fm(p['price'])} <span style="font-size:11px;color:#64748b;">{_esc(cur)}</span> <span class="{chg_cls}" style="font-size:12px;">{_pct(chg, nd=2)}</span></div>
      <div class="cp-muted">ATR14 {fm(p.get('atr14', 0))}（{p.get('atr_pct', 0):.2f}%）</div>
    </div>
  </div>
  <div class="cp-stats">
    <div class="cp-stat"><div class="k">买入区（研报）</div><div class="v">{fm(p['zone_low'])} ~ {fm(p['zone_high'])}</div><div class="n">上沿距现价 {_pct((p['zone_high'] / p['price'] - 1) * 100, nd=2)} · {_esc(cur)}</div></div>
    <div class="cp-stat"><div class="k">止损位（收盘价）</div><div class="v down">{fm(p['stop_loss'])}</div><div class="n">{_pct(p.get('stop_loss_pct'), nd=2)} · 跌破减半、3 日不收回清仓</div></div>
    <div class="cp-stat"><div class="k">研报保守目标</div><div class="v up">{fm(p.get('target_price', 0))}</div><div class="n">空间 {_pct(p.get('target_upside_pct'))}（非承诺）</div></div>
    <div class="cp-stat"><div class="k">MA20 / MA60</div><div class="v">{fm(p.get('ma20', 0))} / {fm(p.get('ma60', 0))}</div><div class="n">现价{'站上' if p['price'] >= p.get('ma20', p['price']) else '低于'} MA20</div></div>
    <div class="cp-stat"><div class="k">年股息（按预算）</div><div class="v">{_wan(div)} 万</div><div class="n">股息率 {p.get('dividend_yield_pct', 0):.2f}%</div></div>
    <div class="cp-stat"><div class="k">按现价可买</div><div class="v">{total_lots} {unit}</div><div class="n">约 {_wan(est_cost)} 万人民币</div></div>
  </div>
  <div class="cp-split">
    <div class="cp-box"><h4>分批建仓表（总计 {total_lots} {unit} · 按触发价全部成交约 {_wan(p.get('planned_cost'))} 万人民币）</h4>
      <table class="cp-mini"><tr><th>批次</th><th class="r">比例</th><th class="r">触发价({_esc(cur)})</th><th class="r">距现价</th><th class="r">数量</th><th class="r">金额(CNY)</th><th>触发条件</th></tr>{rows}</table>
    </div>
    <div class="cp-box"><h4>做T价位表（以最新收盘 {fm(p['price'])} {_esc(cur)} 为锚 · 单边 0.4×ATR = {fm(t.get('step', 0))} {_esc(cur)} / {t.get('step_pct', 0):.2f}%）</h4>
      <table class="cp-mini">
        <tr><th>项目</th><th class="r">价位</th><th>操作</th></tr>
        <tr><td><b>正T · 先买后卖</b></td><td class="r">买 {fm(t.get('buy_price', 0))} → 卖 {fm(t.get('sell_price', 0))}</td><td>回踩 {fm(t.get('buy_price', 0))} 买 {t_shares:,} 股，反弹到 {fm(t.get('sell_price', 0))} 卖等量底仓</td></tr>
        <tr><td><b>反T · 先卖后买</b></td><td class="r">卖 {fm(t.get('sell_price', 0))} → 买回 {fm(t.get('buy_price', 0))}</td><td>冲高 {fm(t.get('sell_price', 0))} 先卖 {t_shares:,} 股，回落到 {fm(t.get('buy_price', 0))} 买回</td></tr>
        <tr><td>单次动用</td><td class="r">{t_lots} {unit}</td><td>约 {_wan(t_amount)} 万人民币（底仓 {tfrac_pct:.1f}%）</td></tr>
        <tr><td>单次毛收益 − 成本</td><td class="r up"><b>≈ {net:,.0f} 元</b></td><td>毛 {gross:,.0f} 元 − 来回成本 {cost:,.0f} 元（{cr * 100:.2f}%）</td></tr>
        <tr><td>历史触发机会</td><td class="r">{both_days} 天 / {ts.get('t_valid_days', 120)} 日</td><td>双向都够到格子 {ts.get('t_both_pct', '—')}%（约 {ts.get('t_both_per_month', '—')} 次/月）；日均振幅 {ts.get('avg_amp_120', '—')}%</td></tr>
      </table>
    </div>
  </div>
</div>
<div class="sc-two">
  <div class="cp-box"><h4>💰 这一笔钱的收益拆解（该股单独 · 人民币口径）</h4>
    <table class="cp-mini">
      <tr><th>项目</th><th class="r">金额</th><th class="r">口径</th></tr>
      <tr><td>投入预算</td><td class="r"><b>{_wan(budget)} 万</b></td><td class="r">{p.get('weight_pct', 20):.1f}% 总资金</td></tr>
      <tr><td>按现价买入花费</td><td class="r"><b>{_wan(est_cost)} 万</b></td><td class="r">{total_lots} {unit}</td></tr>
      <tr><td>剩余现金（预算 − 实际）</td><td class="r">{_wan(residual)} 万</td><td class="r">按年化 1.5% 计息</td></tr>
      <tr><td>年股息</td><td class="r up"><b>{_wan(div)} 万</b></td><td class="r">股息率 {p.get('dividend_yield_pct', 0):.2f}%（按预算估）</td></tr>
      <tr><td>现金利息</td><td class="r">{cash_inc:,.0f} 元</td><td class="r">剩余现金 × 1.5%</td></tr>
      <tr><td>做T年收益</td><td class="r up"><b>{t_annual:,.0f} 元</b></td><td class="r">{tpm} 次/月 × 12 × {net:,.0f} 元</td></tr>
      <tr class="total"><td>防守收益合计</td><td class="r">{_wan(defensive)} 万</td><td class="r">占预算 {(defensive / budget * 100 if budget else 0):.1f}%</td></tr>
      <tr class="total"><td>距 10% 目标还差</td><td class="r">{_wan(need)} 万</td><td class="r">相对预算年化 {(need / budget * 100 if budget else 0):.1f}%</td></tr>
    </table>
  </div>
  <div class="cp-box"><h4>📉 历史统计（近 250 / 120 交易日）</h4>
    <table class="cp-mini">{hist_rows}</table>
  </div>
</div>
"""


def _all_table_rows(plans: List[Dict[str, Any]]) -> str:
    rows = ""
    for p in plans:
        market = p.get("market") or "A"
        cur = p.get("currency") or "CNY"
        unit = p.get("lot_unit") or _mk_unit(market)
        nd = int(p.get("price_nd") if p.get("price_nd") is not None else (3 if market == "HK" else 2))

        def fm(v: Any) -> str:
            try:
                return f"{float(v):.{nd}f}"
            except (TypeError, ValueError):
                return "—"

        b = [x for x in (p.get("batches") or []) if not x.get("skipped") and x.get("price") is not None]
        btxt = " / ".join(fm(x["price"]) for x in b) or "—"
        chg = p.get("change_pct")
        ts = p.get("t_stats") or {}
        pb = ts.get("pullback_probs_20d") or {}
        mk_lbl = _mk_label(market)
        pk = f"{p['symbol']}|{p['name']}|{p.get('sector_name', '')}|{p.get('rating', '')}|{mk_lbl}|{cur}|{p['name']}"
        t = p.get("t") or {}
        rows += (
            f"<tr data-symbol=\"{_esc(p['symbol'])}\" data-market=\"{_esc(market)}\" data-aboard=\"{_esc(a_board_key(market, p['symbol']))}\" data-search=\"{_esc(pk)}\">"
            f"<td><span class='sc-strong'>{_esc(p['name'])}</span> {_rc_pill(p.get('rating', ''))} <span class='sc-tag {market.lower()}'>{_esc(mk_lbl)}</span><div class='cp-muted'>{_esc(p['symbol'])} · {_esc(cur)} · {_esc(p.get('sector_name', ''))} · 综合 {p.get('overall_score')} · 股息 {p.get('dividend_yield_pct', 0):.2f}%</div></td>"
            f"<td class='r'><b>{fm(p['price'])}</b><div class='cp-muted {('up' if (chg or 0) > 0 else 'down' if (chg or 0) < 0 else '')}'>{_pct(chg, nd=2)}</div></td>"
            f"<td class='r'>{fm(p.get('zone_low', 0))} ~ {fm(p.get('zone_high', 0))}</td>"
            f"<td class='r'>{btxt}</td>"
            f"<td class='r down'>{fm(p.get('stop_loss', 0))}<div class='cp-muted'>{_pct(p.get('stop_loss_pct'), nd=1)}</div></td>"
            f"<td class='r'>{fm(p.get('target_price', 0))}<div class='cp-muted up'>{_pct(p.get('target_upside_pct'))}</div></td>"
            f"<td class='r'>{p.get('total_lots', 0)} {unit}<div class='cp-muted'>约 {_wan(p.get('est_full_cost'))} 万 CNY</div></td>"
            f"<td class='r up'><b>{t.get('net', 0):,.0f} 元</b><div class='cp-muted'>{t.get('lots', 0)} {unit} · {_wan(t.get('amount'))} 万</div></td>"
            f"<td class='r'>{ts.get('t_both_pct', '—')}%<div class='cp-muted'>约 {ts.get('t_both_per_month', '—')} 次/月 · 回踩2% {_pct(pb.get('2.0'), sign=False)}</div></td>"
            f"<td><a class='sc-pick' href='?symbol={_esc(p['symbol'])}' data-symbol=\"{_esc(p['symbol'])}\">算一算 ›</a></td>"
            f"</tr>"
        )
    return rows


def render_stock_calc_page(res: Dict[str, Any], updated_at: str = "") -> str:
    if not res.get("ok"):
        body = f"""
{_header("index.html", "返回首页", "单股建仓与做T")}
<style>{_EXTRA_CSS}{_SC_CSS}</style>
<div class="cp-wrap"><div class="cp-h1">🧮 单股建仓与做T</div>
<div class="cp-warn">计算失败：{_esc(str(res.get('reason') or '股票池为空或缺少最新研报'))}。请先确认 reports/ 与 docs/manifest.json 已生成。</div></div>"""
        return _page("单股建仓与做T · AlphaScope", body, "#0f766e")

    plans = res.get("plans") or []
    payload = _payload(res)
    js = _SC_JS.replace("__SC__", json.dumps(payload, ensure_ascii=False).replace("</", "<\\/"))
    default_plan = next((p for p in plans if p.get("symbol") == "600519"), plans[0])
    options = "".join(
        f'<option value="{_esc(p["symbol"])}">[{_esc(_mk_label(p.get("market") or "A"))}] {_esc(p["symbol"])} {_esc(p["name"])} · {_esc(p.get("currency") or "CNY")} · {_esc(p.get("sector_name", ""))} · {_esc(p.get("rating", ""))} · 综合 {p.get("overall_score")}</option>'
        for p in plans
    )
    n = len(plans)
    mk_counts = {"A": 0, "HK": 0, "US": 0}
    for p in plans:
        m = p.get("market") or "A"
        mk_counts[m] = mk_counts.get(m, 0) + 1
    mk_summary = " · ".join(f"{_mk_label(k)} {mk_counts.get(k, 0)} 只" for k in ("A", "HK", "US") if mk_counts.get(k, 0))
    ab_cnt = a_board_counts(plans)
    ab_buttons = (
        f'<button type="button" class="sc-aboard-btn" data-aboard="ALL">全部A股 {ab_cnt["ALL"]}</button>'
        f'<button type="button" class="sc-aboard-btn" data-aboard="sh">沪市 {ab_cnt["sh"]}</button>'
        f'<button type="button" class="sc-aboard-btn" data-aboard="sz">深市 {ab_cnt["sz"]}</button>'
        f'<button type="button" class="sc-aboard-btn" data-aboard="sh_main">沪市主板 {ab_cnt["sh_main"]}</button>'
        f'<button type="button" class="sc-aboard-btn" data-aboard="sz_main">深市主板 {ab_cnt["sz_main"]}</button>'
        f'<button type="button" class="sc-aboard-btn" data-aboard="star">科创板 {ab_cnt["star"]}</button>'
        f'<button type="button" class="sc-aboard-btn" data-aboard="chinext">创业板 {ab_cnt["chinext"]}</button>'
    )
    if ab_cnt.get("bse", 0):
        ab_buttons += f'<button type="button" class="sc-aboard-btn" data-aboard="bse">北交所 {ab_cnt["bse"]}</button>'
    failed = res.get("failed") or []
    fail_note = f"（{len(failed)} 只缺数据已跳过）" if failed else ""
    table_rows = _all_table_rows(plans)
    _default_tpm = max(1, round(float(((default_plan.get("t_stats") or {}).get("t_both_per_month") or 2)) * 0.5))
    detail = _server_detail(default_plan, 30_000_000.0, _default_tpm, 10.0)
    fx_map = (res.get("assumptions") or {}).get("fx_to_cny") or {}
    fx_txt = "，".join(
        f"1 {k} = {float(fx_map.get(k, 0)):.4f} 元 CNY" for k in ("HKD", "USD") if k in fx_map
    )

    body = f"""
{_header("index.html", "返回首页", "单股建仓与做T")}
<style>{_EXTRA_CSS}{_SC_CSS}</style>
<div class="cp-wrap">
  <div class="cp-h1">🧮 单股建仓与做T</div>
  <div class="cp-sub">自选股全市场 · 共 {n} 只（{mk_summary}）{fail_note} · 每只单独按最新研报与日线统计计算 · 同一套规则可复用</div>
  <p class="cp-lead">不再只算固定四只或只看 A 股：自选股里每一只（A 股、港股、美股）都在下方单独列出一条计划。在上方选任意一只股票，<b>仓位、做T次数等参数全部自动计算、无需手填</b>（总资金 3000 万组合基准、单票 ≤20% 封顶、做T次数 = 该股历史双向触格频率 × 0.5、单次动用底仓 10%），页面会用<b>与四只组合完全相同的一套规则</b>，单独算出这只股的：可买多少手/股、分批建仓价位与数量、做T正T/反T价位与单次净收益、股息/做T/现金利息的防守收益、距 10% 年化目标还差多少、止损位与最大亏损。港股按港交所每手股数（如腾讯 100 股、中海油 1000 股）、T+0、成本约 0.25%；美股 1 股起、T+0、成本约 0.06%；价格保持本地币种（港元/美元），预算与金额按实时汇率折成人民币统一比较。下方表格支持按市场筛选与搜索，点「算一算」可载入，也可用链接直接打开例如 <b>?symbol=600519</b> 或 <b>?symbol=00700</b>。</p>
  <div class="cp-warn">⚠ 诚实边界：没有任何策略能「确保不亏损」。单股计划的纪律是：<b>只在买入区/回踩分批挂条件单</b>、<b>单票不超过总资金 20%</b>、<b>收盘跌破止损先减半、3 日不收回清仓</b>、<b>做T只用底仓一小部分且必须覆盖来回成本</b>、<b>目标价与股息率不是承诺</b>。本页是量化规则与执行纪律，不构成投资建议。</div>

  <div class="cp-calc" id="sc-calc">
    <h3>① 选一只股票 · 系统自动模拟计算</h3>
    <div class="hint">仓位、做T次数等参数全部由系统按规则自动取值，无需手填：总资金按 3000 万人民币组合基准；单票仓位自动取策略上限（≤{res['assumptions']['max_weight_pct']}%，即 {res['assumptions']['max_weight_pct']}% 封顶）；做T次数按所选股票近 120 日历史双向触格频率 × 0.5 自动估算（至少 1 次/月）；单次做T动用底仓固定为 10%。切换股票后所有价位、数量、净收益自动重算。</div>
    <div class="cp-calc-grid sc-grid">
      <div class="cp-field sc-field-wide"><label for="sc-symbol">股票（自选股 · A股 / 港股 / 美股 · 按综合分排序）</label><select id="sc-symbol">{options}</select></div>
    </div>
    <div class="cp-calc-warn" id="sc-warn" style="display:none;"></div>
    <div class="cp-calc-out sc-kpi-grid" id="sc-kpi-grid"><div class="cp-out"><div class="k">计算结果</div><div class="v">加载中…</div></div></div>
  </div>

  <div id="sc-detail">{detail}</div>

  <details class="cp-foldbox">
    <summary>📚 全部自选股计划速览：{n} 只（A股 / 港股 / 美股），点展开表格与筛选</summary>
    <div class="foldbody">
      <p class="cp-note" style="margin-top:2px;">所有股票用同一口径单独计算：总资金 3000 万人民币、单只顶格 20%（600 万）；A 股 100 股/手（T+1），港股按每手股数（T+0），美股 1 股起（T+0）。港股/美股金额按生成时汇率折人民币{('（' + _esc(fx_txt) + '）') if fx_txt else ''}。点「算一算 ›」会把该股载入上方自动计算器。</p>
      <div class="sc-filter">
        <div class="sc-mkt">
          <button type="button" class="sc-mkt-btn on" data-mkt="all">全部 {n}</button>
          <button type="button" class="sc-mkt-btn" data-mkt="A">A股 {mk_counts.get('A', 0)}</button>
          <button type="button" class="sc-mkt-btn" data-mkt="HK">港股 {mk_counts.get('HK', 0)}</button>
          <button type="button" class="sc-mkt-btn" data-mkt="US">美股 {mk_counts.get('US', 0)}</button>
        </div>
        <div class="sc-aboard" id="sc-aboard">
          <span class="sc-aboard-title">A股细分：</span>
          {ab_buttons}
        </div>
        <input id="sc-search" type="search" inputmode="search" autocomplete="off" placeholder="搜索股票：输入名称或代码，如 光大银行 / 601818" />
        <span class="cnt" id="sc-count">显示 {n} / {n} 只</span>
      </div>
      <div class="cp-scroll"><table class="cp-t" id="sc-table" style="min-width:1040px;">
        <thead><tr><th>标的</th><th class="r">现价 / 涨跌</th><th class="r">买入区</th><th class="r">分批触发价</th><th class="r">止损</th><th class="r">目标（空间）</th><th class="r">600 万 CNY 可买</th><th class="r">单次做T净收益</th><th class="r">做T机会</th><th></th></tr></thead>
        <tbody>{table_rows}</tbody>
      </table></div>
    </div>
  </details>

  <div class="cp-2col" style="margin-top:18px;">
    <div class="cp-box"><h4>🔁 这套计算怎么复用（后端入口）</h4>
      <div class="sc-flow">单只股票的计算逻辑已经独立成一个可反复调用的函数（与四只组合示例共用同一份实现，自动识别 A/HK/US）：<br>
      <b>Python：</b><code>build_single_stock_plan("600519", total_capital=30_000_000, weight_pct=20)</code> 或 <code>build_single_stock_plan("00700", total_capital=30_000_000, weight_pct=20)</code><br>
      <b>命令行：</b><code>python -m stock_research.strategies.capital_plan --symbol 00700 --total 30000000 --weight 20</code><br>
      每日重建站点（<code>build_site.py</code>）会用最新研报、日线、每手股数与汇率重算全部 {n} 只自选股并重新生成本页；任意一只股票都可单独调用、批量调用或传入自定义总资金与仓位。</div></div>
    <div class="cp-box"><h4>📐 口径与假设</h4>
      <ul>
        <li><b>交易单位：</b>A 股 100 股/手（T+1）；港股按港交所每手股数（腾讯 100、中海油 1000、工行 1000 等，T+0）；美股 1 股起（T+0）。</li>
        <li><b>预算与汇率：</b>总资金默认 3000 万人民币，单票仓位自动封顶 20%（600 万）；港股/美股价格与买卖价保持港元/美元，预算、金额、股息与收益统一按实时汇率折人民币（当前 {_esc(fx_txt or '实时汇率')}）。</li>
        <li><b>价位来源：</b>买入区/止损/保守目标价直接取该股最新研报 <code>action_plan</code>；分批价位按买入区上下沿、支撑位、MA20/MA60、布林下轨与压力位计算；港股价格保留 3 位小数。</li>
        <li><b>做T：</b>单边步长 = 0.4×ATR14，按各市场最小报价单位取整且至少 3 个最小价位；来回成本 A 股约 0.14%、港股约 0.25%、美股约 0.06%；每次动用底仓比例可调（默认 10%）。</li>
        <li><b>股息与目标：</b>股息按预算 × 最新股息率估算（A 股长期持有免税口径；港股/美股为税前估算，未扣预扣税），现金利息按 1.5% 估；目标年化 10% 是分析基准，不是收益承诺。</li>
      </ul></div>
  </div>

  <div class="cp-lim"><h3>⚠ 必须知道的局限与风险</h3>
    <ol>
      <li><b>无法保证不亏损：</b>止损只能限制单次损失；遇到跳空低开可能滑过止损价成交，系统性风险下多只同跌。</li>
      <li><b>价格与数据时点：</b>所有价位基于最新一期研报与日线缓存（页面生成时间 {_esc(updated_at or '')}）；行情变化后需重建站点，或按页面公式用最新收盘价重算做T中轴。汇率波动也会影响港美股折人民币金额与收益。</li>
      <li><b>做T不是稳定收入：</b>日线「双向触格」无法证明先跌后涨还是先涨后跌，也不代表能成交在极值价，实际收益取决于分时执行；A 股 T+1 做T必须用底仓。</li>
      <li><b>港美股制度差异：</b>港股无涨跌停、每手股数多、买卖价差与交易费用更高；美股盘前盘后与汇率、预扣税规则不同；股息率与目标价可能失效，需结合个股基本面与公告核实。</li>
      <li><b>个股差异：</b>单只股票集中度高；多市场组合还叠加汇率风险，需按自身风险承受能力分散。</li>
      <li><b>不构成投资建议：</b>本页为量化规则与执行纪律说明，投资决策与风险由投资者自行承担。</li>
    </ol></div>

  <div class="cp-foot">数据来源：本地 reports/ 最新一期研报与 .cache 日线（每只约 380 个交易日）；港股每手股数来自港交所证券资料缓存（stock_research/data/hk_board_lot.json），汇率来自实时接口；页面由本地量化引擎生成，页面生成时间 {_esc(updated_at or '')}。共计算 {n} 只自选股（{mk_summary}）{fail_note}。</div>
</div>
<script>{js}</script>
"""
    return _page("单股建仓与做T · AlphaScope", body, "#0f766e")