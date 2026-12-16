"""单股建仓与做T计算器页面（stock_calc.html）。

对股票池里的每一只 A 股单独生成完整计划（预算、整手、分批建仓、做T价位、止损、股息、收益拆解），
并在页面里嵌入一个纯前端计算器：选股 + 改总资金/仓位/做T次数/做T动用比例，所有数字即时重算。
数据全部来自 `strategies/capital_plan.py` 的 `build_all_stock_plans`（与四只组合示例同一套逻辑）。
"""

from __future__ import annotations

import json
from html import escape as _esc
from typing import Any, Dict, List

from .capital_site import _EXTRA_CSS, _pct, _wan, _rc
from .sector_site import _header, _page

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
.sc-filter input{flex:0 1 380px;min-width:220px;box-sizing:border-box;border:1px solid #cbd5e1;border-radius:10px;padding:8px 11px;font-size:13px;font-family:inherit;color:#0f172a;background:#fff;}
.sc-filter input:focus{outline:2px solid #93c5fd;border-color:#3b82f6;}
.sc-filter .cnt{font-size:12px;color:#64748b;}
.sc-pick{display:inline-block;font-size:11.5px;font-weight:800;color:#1d4ed8;background:#eff6ff;border:1px solid #bfdbfe;border-radius:999px;padding:3px 10px;text-decoration:none;white-space:nowrap;}
.sc-pick:hover{background:#dbeafe;}
#sc-table tbody tr:hover{background:#f8fafc;}
#sc-table th,#sc-table td{padding-left:8px;padding-right:8px;}
.sc-strong{font-weight:800;color:#0f172a;}
.sc-tag{display:inline-block;font-size:10.5px;padding:1px 7px;border-radius:999px;background:#eef2f8;color:#475569;font-weight:700;white-space:nowrap;}
.sc-empty{padding:18px;color:#b45309;font-size:13px;}
.sc-flow{font-size:12.5px;color:#475569;line-height:1.75;}
.sc-flow b{color:#0f172a;}
.sc-risk-list{margin:0;padding-left:18px;font-size:12.5px;line-height:1.85;color:#334155;}
.sc-mini-note{font-size:11.5px;color:#94a3b8;line-height:1.65;margin-top:6px;}
.sc-two{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:12px;margin-top:12px;}
"""

_SC_JS = r"""
const SC = __SC__;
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
  const totalWan = parseFloat(document.getElementById('sc-total').value);
  let weight = parseFloat(document.getElementById('sc-weight').value);
  let tpm = parseFloat(document.getElementById('sc-tpm').value);
  let tfrac = parseFloat(document.getElementById('sc-tfrac').value);
  if (!isFinite(totalWan)) totalWan = 0;
  if (!isFinite(weight)) weight = 0;
  if (!isFinite(tpm)) tpm = 0;
  if (!isFinite(tfrac)) tfrac = 10;
  const rawWeight = weight;
  weight = clamp(weight, 0, SC.max_weight_pct);
  tfrac = clamp(tfrac, 1, 50);
  tpm = clamp(tpm, 0, 60);
  return { p: SC.plans.find(function (x) { return x.symbol === sel.value; }) || SC.plans[0], totalWan: totalWan, weight: weight, rawWeight: rawWeight, tpm: tpm, tfrac: tfrac };
}
function calc(p, totalWan, weight, tfrac) {
  const total = totalWan * 10000;
  const budget = Math.round(total * weight / 100);
  const lotCost = p.price * 100;
  const totalLots = lotCost > 0 ? Math.floor(budget / lotCost) : 0;
  const estCost = totalLots * 100 * p.price;
  const residual = Math.max(0, budget - estCost);
  const div = budget * p.dividend_yield_pct / 100;
  const cashInc = residual * SC.cash_yield_pct / 100;
  const step = p.t.step;
  const tLots = totalLots > 0 ? Math.min(Math.max(1, Math.round(totalLots * tfrac / 100)), totalLots) : 0;
  const tShares = tLots * 100;
  const tAmount = tShares * p.price;
  const gross = tShares * step;
  const cost = tAmount * SC.cost_rate;
  const net = tShares > 0 ? Math.max(0, gross - cost) : 0;
  return { total: total, budget: budget, totalLots: totalLots, estCost: estCost, residual: residual, div: div, cashInc: cashInc, tLots: tLots, tShares: tShares, tAmount: tAmount, gross: gross, cost: cost, net: net };
}
function kpisHtml(p, c, tpm) {
  const tAnnual = tpm * 12 * c.net;
  const defensive = c.div + c.cashInc + tAnnual;
  const target = c.budget * SC.target_annual_pct / 100;
  const need = Math.max(0, target - defensive);
  const loss = c.estCost * Math.abs(p.stop_loss_pct) / 100;
  const items = [
    ['该股投入预算', wan(c.budget) + ' 万', '总资金 ' + (c.total > 0 ? (c.total / 10000).toFixed(0) : '0') + ' 万 × 仓位 ' + f1(c.budget > 0 && c.total > 0 ? c.budget / c.total * 100 : 0) + '%（单票上限 ' + SC.max_weight_pct + '%）', '#2563eb'],
    ['按现价整手可买', c.totalLots + ' 手', '共 ' + (c.totalLots * 100).toLocaleString('zh-CN') + ' 股 · 约 ' + wan(c.estCost) + ' 万 · 余现金 ' + wan(c.residual) + ' 万', '#7c3aed'],
    ['年股息（按预算）', wan(c.div) + ' 万', '股息率 ' + f2(p.dividend_yield_pct) + '% · 长期持有免税估算', '#059669'],
    ['单次做T净收益', '约 ' + yuan(c.net) + ' 元', c.tLots + ' 手（约 ' + wan(c.tAmount) + ' 万）· 动用底仓 ' + f1(c.tLots > 0 && c.totalLots > 0 ? c.tLots / c.totalLots * 100 : 0) + '%', '#d97706'],
    ['做T年收益', yuan(tAnnual) + ' 元', '每月 ' + tpm + ' 次 × 12 · 扣来回成本 ' + f2(SC.cost_rate * 100) + '%', '#b45309'],
    ['防守收益合计', wan(defensive) + ' 万', '股息 + 现金利息 + 做T，占预算 ' + (c.budget > 0 ? f1(defensive / c.budget * 100) : 0) + '%', '#0891b2'],
    ['距 10% 目标还差', wan(need) + ' 万', '相对预算年化 ' + (c.budget > 0 ? f1(need / c.budget * 100) : 0) + '% · 需股价/估值修复补足', '#6d28d9'],
    ['全部止损最大亏损', wan(loss) + ' 万', '止损价 ' + f2(p.stop_loss) + '（' + pct(p.stop_loss_pct) + '）· 占预算 ' + (c.budget > 0 ? f1(loss / c.budget * 100) : 0) + '%', '#dc2626']
  ];
  return items.map(function (it) {
    return '<div class="cp-out"><div class="k">' + esc(it[0]) + '</div><div class="v">' + esc(it[1]) + '</div><div class="n">' + esc(it[2]) + '</div></div>';
  }).join('');
}
function detailHtml(p, c, tpm, tfrac) {
  const ts = p.t_stats || {};
  const pb = ts.pullback_probs_20d || {};
  const weights = p.batches.map(function (b) { return b.weight_pct || 0; });
  const lotsSplit = splitLots(c.totalLots, weights);
  let rows = '';
  let planned = 0;
  p.batches.forEach(function (b, i) {
    if (b.skipped || b.price == null) {
      rows += '<tr class="skip"><td>' + esc(b.name) + '</td><td class="r">—</td><td class="r">—</td><td class="r">—</td><td class="r">—</td><td class="r">—</td><td><div class="cp-cond">' + esc(b.condition) + '</div></td></tr>';
    } else {
      const lots = lotsSplit[i];
      const amt = lots * 100 * b.price;
      planned += amt;
      rows += '<tr' + (b.name && b.name.indexOf('第 2') === 0 ? ' class="hl"' : '') + '><td><b>' + esc(b.name) + '</b></td><td class="r">' + b.weight_pct + '%</td><td class="r"><b>' + f2(b.price) + '</b></td><td class="r">' + pct(b.distance_pct, 2) + '</td><td class="r">' + lots + ' 手</td><td class="r">' + wan(amt) + ' 万</td><td><div class="cp-cond">' + esc(b.condition) + '</div></td></tr>';
    }
  });
  const bothDays = ts.t_both_pct == null ? '—' : Math.round(ts.t_both_pct * (ts.t_valid_days || 120) / 100);
  const tAnnual = tpm * 12 * c.net;
  const defensive = c.div + c.cashInc + tAnnual;
  const target = c.budget * SC.target_annual_pct / 100;
  const need = Math.max(0, target - defensive);
  const loss = c.estCost * Math.abs(p.stop_loss_pct) / 100;
  const chgCls = (p.change_pct || 0) > 0 ? 'up' : ((p.change_pct || 0) < 0 ? 'down' : 'muted');
  const hlong = (p.horizons && p.horizons.h_long != null) ? p.horizons.h_long : '—';
  const reportLink = p.report_href ? '<a class="cp-nm" href="' + esc(p.report_href) + '" style="font-weight:700;color:#2563eb;">完整研报 ›</a>' : '';
  const head = '<div class="cp-card-head"><div><div class="cp-card-title"><span style="color:' + esc(p.color) + ';">' + esc(p.name) + '</span> <span class="cp-pill ' + _rc_js(p.rating) + '">' + esc(p.rating || '') + '</span></div>'
    + '<div class="cp-card-meta">' + esc(p.symbol) + ' · ' + esc(p.sector_name || '') + ' · ' + esc(p.trend_status || '') + ' · PE ' + (p.pe_ttm == null ? '—' : p.pe_ttm) + ' / PB ' + (p.pb == null ? '—' : p.pb) + ' · 股息率 <b>' + f2(p.dividend_yield_pct) + '%</b> · 综合分 <b>' + (p.overall_score == null ? '—' : p.overall_score) + '</b> · 长期分 <b>' + hlong + '</b> · ' + reportLink + '</div></div>'
    + '<div style="text-align:right;"><div class="cp-card-price">' + f2(p.price) + ' <span class="' + chgCls + '" style="font-size:12px;">' + pct(p.change_pct, 2) + '</span></div><div class="cp-muted">ATR14 ' + f2(p.atr14) + '（' + f2(p.atr_pct) + '%）</div></div></div>';
  const stats = '<div class="cp-stats">'
    + '<div class="cp-stat"><div class="k">买入区（研报）</div><div class="v">' + f2(p.zone_low) + ' ~ ' + f2(p.zone_high) + '</div><div class="n">上沿距现价 ' + pct((p.zone_high / p.price - 1) * 100, 2) + '</div></div>'
    + '<div class="cp-stat"><div class="k">止损位（收盘价）</div><div class="v down">' + f2(p.stop_loss) + '</div><div class="n">' + pct(p.stop_loss_pct) + ' · 跌破减半、3 日不收回清仓</div></div>'
    + '<div class="cp-stat"><div class="k">研报保守目标</div><div class="v up">' + f2(p.target_price) + '</div><div class="n">空间 ' + pct(p.target_upside_pct) + '（非承诺）</div></div>'
    + '<div class="cp-stat"><div class="k">MA20 / MA60</div><div class="v">' + f2(p.ma20) + ' / ' + f2(p.ma60) + '</div><div class="n">现价' + (p.price >= p.ma20 ? '站上' : '低于') + ' MA20</div></div>'
    + '<div class="cp-stat"><div class="k">年股息（按预算）</div><div class="v">' + wan(c.div) + ' 万</div><div class="n">股息率 ' + f2(p.dividend_yield_pct) + '%</div></div>'
    + '<div class="cp-stat"><div class="k">整手可买</div><div class="v">' + c.totalLots + ' 手</div><div class="n">按现价约 ' + wan(c.estCost) + ' 万</div></div>'
    + '</div>';
  const batchBox = '<div class="cp-box"><h4>分批建仓表（总计 ' + c.totalLots + ' 手 · 按触发价全部成交约 ' + wan(planned) + ' 万）</h4><table class="cp-mini"><tr><th>批次</th><th class="r">比例</th><th class="r">触发价</th><th class="r">距现价</th><th class="r">手数</th><th class="r">金额</th><th>触发条件</th></tr>' + rows + '</table></div>';
  const tBox = '<div class="cp-box"><h4>做T价位表（以最新收盘 ' + f2(p.price) + ' 为锚 · 单边 ' + f2(SC.t_atr_k) + '×ATR = ' + f2(p.t.step) + ' 元 / ' + f2(p.t.step_pct) + '%）</h4>'
    + '<table class="cp-mini"><tr><th>项目</th><th class="r">价位</th><th>操作</th></tr>'
    + '<tr><td><b>正T · 先买后卖</b></td><td class="r">买 ' + f2(p.t.buy_price) + ' → 卖 ' + f2(p.t.sell_price) + '</td><td>回踩 ' + f2(p.t.buy_price) + ' 买 ' + (c.tLots * 100).toLocaleString('zh-CN') + ' 股，反弹到 ' + f2(p.t.sell_price) + ' 卖等量底仓</td></tr>'
    + '<tr><td><b>反T · 先卖后买</b></td><td class="r">卖 ' + f2(p.t.sell_price) + ' → 买回 ' + f2(p.t.buy_price) + '</td><td>冲高 ' + f2(p.t.sell_price) + ' 先卖 ' + (c.tLots * 100).toLocaleString('zh-CN') + ' 股，回落到 ' + f2(p.t.buy_price) + ' 买回</td></tr>'
    + '<tr><td>单次动用</td><td class="r">' + c.tLots + ' 手</td><td>约 ' + wan(c.tAmount) + ' 万元（底仓 ' + f1(c.totalLots > 0 ? c.tLots / c.totalLots * 100 : 0) + '%）</td></tr>'
    + '<tr><td>单次毛收益 − 成本</td><td class="r up"><b>≈ ' + yuan(c.net) + ' 元</b></td><td>毛 ' + yuan(c.gross) + ' 元 − 来回成本 ' + yuan(c.cost) + ' 元（' + f2(SC.cost_rate * 100) + '%）</td></tr>'
    + '<tr><td>历史触发机会</td><td class="r">' + bothDays + ' 天 / ' + (ts.t_valid_days || 120) + ' 日</td><td>双向都够到格子 ' + (ts.t_both_pct == null ? '—' : f1(ts.t_both_pct) + '%') + '（约 ' + (ts.t_both_per_month == null ? '—' : f1(ts.t_both_per_month)) + ' 次/月）；日均振幅 ' + (ts.avg_amp_120 == null ? '—' : f1(ts.avg_amp_120) + '%') + '</td></tr>'
    + '</table><div class="cp-cond" style="margin-top:6px;">* 行情每天变：开盘前把「中轴」改成昨日收盘价，买入价 = 中轴 − ' + f2(p.t.step) + '，卖出价 = 中轴 + ' + f2(p.t.step) + '（按 ATR 自动伸缩）。单边价差至少 3 个最小价位（低价股取 0.03 元）才做。</div></div>';
  const incomeRows = ''
    + '<tr><td>投入预算</td><td class="r"><b>' + wan(c.budget) + ' 万</b></td><td class="r">' + f1(c.budget > 0 && c.total > 0 ? c.budget / c.total * 100 : 0) + '% 总资金</td></tr>'
    + '<tr><td>按现价整手买入花费</td><td class="r"><b>' + wan(c.estCost) + ' 万</b></td><td class="r">' + c.totalLots + ' 手</td></tr>'
    + '<tr><td>剩余现金（预算 − 实际）</td><td class="r">' + wan(c.residual) + ' 万</td><td class="r">按年化 ' + f1(SC.cash_yield_pct) + '% 计息</td></tr>'
    + '<tr><td>年股息</td><td class="r up"><b>' + wan(c.div) + ' 万</b></td><td class="r">股息率 ' + f2(p.dividend_yield_pct) + '%（按预算估）</td></tr>'
    + '<tr><td>现金利息</td><td class="r">' + yuan(c.cashInc) + ' 元</td><td class="r">剩余现金 × ' + f1(SC.cash_yield_pct) + '%</td></tr>'
    + '<tr><td>做T年收益</td><td class="r up"><b>' + yuan(tAnnual) + ' 元</b></td><td class="r">' + tpm + ' 次/月 × 12 × ' + yuan(c.net) + ' 元</td></tr>'
    + '<tr class="total"><td>防守收益合计</td><td class="r">' + wan(defensive) + ' 万</td><td class="r">占预算 ' + (c.budget > 0 ? f1(defensive / c.budget * 100) : 0) + '%</td></tr>'
    + '<tr class="total"><td>距 ' + f1(SC.target_annual_pct) + '% 目标还差</td><td class="r">' + wan(need) + ' 万</td><td class="r">相对预算年化 ' + (c.budget > 0 ? f1(need / c.budget * 100) : 0) + '%</td></tr>';
  const incomeBox = '<div class="cp-box"><h4>💰 这一笔钱的收益拆解（该股单独）</h4><table class="cp-mini"><tr><th>项目</th><th class="r">金额</th><th class="r">口径</th></tr>' + incomeRows + '</table>'
    + '<div class="cp-cond" style="margin-top:6px;">目标 = 该股预算 × ' + f1(SC.target_annual_pct) + '%。前三块（股息 + 现金利息 + 做T）是防守收益，第三块是还差的缺口，需要股价/估值修复来补，不是承诺得到。</div></div>';
  const histBox = '<div class="cp-box"><h4>📉 历史统计（近 250 / 120 交易日）</h4><table class="cp-mini">'
    + '<tr><th>20 日内回踩 1%</th><td class="r"><b>' + pct(pb['1.0'], 1, false) + '</b></td><th>回踩 2%</th><td class="r"><b>' + pct(pb['2.0'], 1, false) + '</b></td></tr>'
    + '<tr><th>回踩 3%</th><td class="r">' + pct(pb['3.0'], 1, false) + '</td><th>回踩 4.5%</th><td class="r">' + pct(pb['4.5'], 1, false) + '</td></tr>'
    + '<tr><th>近 120 日均振幅</th><td class="r">' + (ts.avg_amp_120 == null ? '—' : f1(ts.avg_amp_120) + '%') + '</td><th>近 60 日均振幅</th><td class="r">' + (ts.avg_amp_60 == null ? '—' : f1(ts.avg_amp_60) + '%') + '</td></tr>'
    + '<tr><th>盘中触及 MA20 天数占比</th><td class="r">' + (ts.ma20_touch_pct == null ? '—' : f1(ts.ma20_touch_pct) + '%') + '</td><th>双向触格（机会上限）</th><td class="r">' + (ts.t_both_pct == null ? '—' : f1(ts.t_both_pct) + '%（约 ' + f1(ts.t_both_per_month) + ' 次/月）') + '</td></tr>'
    + '</table><div class="sc-mini-note">回踩概率 = 历史上任一天之后 20 个交易日内最低价触及「当时收盘价 − x%」的比例；双向触格 = 当日最高、最低分别越过昨收 ± 0.4×ATR 的天数占比（日线无法证明先后顺序，不代表能成交在极值价）。均为历史频率，不是预测。</div></div>';
  const riskBox = '<div class="cp-box"><h4>🛡 止损与纪律（该股单独）</h4><div class="sc-flow">'
    + '<b>止损位：</b>' + f2(p.stop_loss) + '（距现价 ' + pct(p.stop_loss_pct) + '）；按现价满仓（' + c.totalLots + ' 手）估算最大亏损约 <b>' + wan(loss) + ' 万</b>，占预算 ' + (c.budget > 0 ? f1(loss / c.budget * 100) : 0) + '%。收盘跌破止损：次日不补仓，已建仓位先减半，3 个交易日未收回则清仓。</div>'
    + '<ul class="sc-risk-list" style="margin-top:6px;">'
    + '<li>买入：只在 <b>14:45 之后</b>按收盘价确认触发（避免盘中假破位）；不追高于触发价 2%。</li>'
    + '<li>分批：第 1 批 30% 试仓，回踩买区下沿加主仓，深支撑或右侧确认补剩余；20 个交易日未触发的条件单按新价格重算。</li>'
    + '<li>做T：只动用底仓 <b>' + f1(c.totalLots > 0 ? c.tLots / c.totalLots * 100 : 0) + '%（' + c.tLots + ' 手，约 ' + wan(c.tAmount) + ' 万）</b>；价差必须覆盖来回成本约 ' + f2(SC.cost_rate * 100) + '%；财报日、除权除息日、重大公告日不做T。</li>'
    + '<li>做T失败：正T买入后不涨，尾盘卖回等量底仓；反T卖出后不回落，尾盘买回，不增加隔夜仓位。</li>'
    + '<li>股息与目标价：目标价来自研报保守目标（' + f2(p.target_price) + '，空间 ' + pct(p.target_upside_pct) + '），不是承诺；股息率按最新一期估算，实际看公司公告。</li>'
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
  if (c.totalLots <= 0 && inp.totalWan > 0 && inp.weight > 0) msgs.push('预算 ' + wan(c.budget) + ' 万，不足买入 1 手（1 手约 ' + yuan(p.price * 100) + ' 元）：请提高总资金/仓位，或换价格更低的股票。');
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
  if (resetTpm) {
    const p = SC.plans.find(function (x) { return x.symbol === sym; });
    document.getElementById('sc-tpm').value = defaultTpm(p);
  }
  render();
}
document.addEventListener('DOMContentLoaded', function () {
  const sel = document.getElementById('sc-symbol');
  const params = new URLSearchParams(location.search);
  const qsym = params.get('symbol');
  const initP = (qsym && SC.plans.some(function (x) { return x.symbol === qsym; })) ? qsym : (SC.plans.some(function (x) { return x.symbol === '600519'; }) ? '600519' : (SC.plans[0] && SC.plans[0].symbol));
  if (initP) sel.value = initP;
  const initObj = SC.plans.find(function (x) { return x.symbol === sel.value; });
  if (initObj) document.getElementById('sc-tpm').value = defaultTpm(initObj);
  ['sc-total', 'sc-weight', 'sc-tpm', 'sc-tfrac'].forEach(function (id) {
    const e = document.getElementById(id);
    if (e) { e.addEventListener('input', render); e.addEventListener('change', render); }
  });
  sel.addEventListener('change', function () {
    const obj = SC.plans.find(function (x) { return x.symbol === sel.value; });
    if (obj) document.getElementById('sc-tpm').value = defaultTpm(obj);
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
    search.addEventListener('input', function () {
      const q = search.value.trim().toLowerCase();
      const rows = document.querySelectorAll('#sc-table tbody tr');
      let n = 0;
      rows.forEach(function (tr) {
        const hit = !q || (tr.getAttribute('data-search') || '').toLowerCase().indexOf(q) >= 0;
        tr.style.display = hit ? '' : 'none';
        if (hit) n += 1;
      });
      const cnt = document.getElementById('sc-count');
      if (cnt) cnt.textContent = '显示 ' + n + ' / ' + rows.length + ' 只';
    });
  }
  render();
});
"""


def _rc_pill(rating: str) -> str:
    return f'<span class="cp-pill {_rc(rating or "")}">{_esc(rating or "")}</span>'


def _payload(res: Dict[str, Any]) -> Dict[str, Any]:
    plans: List[Dict[str, Any]] = []
    for p in res.get("plans") or []:
        t = p.get("t") or {}
        ts = p.get("t_stats") or {}
        plans.append(
            {
                "symbol": p["symbol"],
                "name": p["name"],
                "color": p.get("color") or "#2563eb",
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
        "plans": plans,
    }


def _server_detail(p: Dict[str, Any], total_capital: float, tpm: int = 5, tfrac_pct: float = 10.0) -> str:
    """无 JS 时的默认展示（默认 600519 · 3000 万 · 20% · 10% 做T仓）。"""
    t = p.get("t") or {}
    ts = p.get("t_stats") or {}
    pb = ts.get("pullback_probs_20d") or {}
    total_lots = p.get("total_lots") or 0
    budget = p.get("budget") or 0.0
    est_cost = p.get("est_full_cost") or 0.0
    residual = max(0.0, budget - est_cost)
    div = p.get("dividend_income") or 0.0
    cash_inc = residual * 1.5 / 100.0
    t_lots = max(1, round(total_lots * tfrac_pct / 100.0)) if total_lots > 0 else 0
    t_lots = min(t_lots, total_lots)
    t_shares = t_lots * 100
    t_amount = round(t_shares * p["price"], 0)
    gross = round(t_shares * (t.get("step") or 0), 0)
    cost = round(t_amount * 0.0014, 0)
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
                f"<td class='r'><b>{b['price']:.2f}</b></td><td class='r'>{_pct(b.get('distance_pct'), nd=2)}</td>"
                f"<td class='r'>{b.get('lots')} 手</td><td class='r'>{_wan(b.get('amount'))} 万</td>"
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
      <div class="cp-card-title"><span style="color:{p.get('color', '#2563eb')};">{_esc(p.get('name'))}</span> {_rc_pill(p.get('rating', ''))}</div>
      <div class="cp-card-meta">{p.get('symbol')} · {_esc(p.get('sector_name', ''))} · {_esc(p.get('trend_status', ''))} · PE {p.get('pe_ttm')} / PB {p.get('pb')} · 股息率 <b>{p.get('dividend_yield_pct', 0):.2f}%</b> · 综合分 <b>{p.get('overall_score')}</b> · 长期分 <b>{hlong if hlong is not None else '—'}</b> · {report_link}</div>
    </div>
    <div style="text-align:right;">
      <div class="cp-card-price">{p['price']:.2f} <span class="{chg_cls}" style="font-size:12px;">{_pct(chg, nd=2)}</span></div>
      <div class="cp-muted">ATR14 {p.get('atr14', 0):.2f}（{p.get('atr_pct', 0):.2f}%）</div>
    </div>
  </div>
  <div class="cp-stats">
    <div class="cp-stat"><div class="k">买入区（研报）</div><div class="v">{p['zone_low']:.2f} ~ {p['zone_high']:.2f}</div><div class="n">上沿距现价 {_pct((p['zone_high'] / p['price'] - 1) * 100, nd=2)}</div></div>
    <div class="cp-stat"><div class="k">止损位（收盘价）</div><div class="v down">{p['stop_loss']:.2f}</div><div class="n">{_pct(p.get('stop_loss_pct'), nd=2)} · 跌破减半、3 日不收回清仓</div></div>
    <div class="cp-stat"><div class="k">研报保守目标</div><div class="v up">{p.get('target_price', 0):.2f}</div><div class="n">空间 {_pct(p.get('target_upside_pct'))}（非承诺）</div></div>
    <div class="cp-stat"><div class="k">MA20 / MA60</div><div class="v">{p.get('ma20', 0):.2f} / {p.get('ma60', 0):.2f}</div><div class="n">现价{'站上' if p['price'] >= p.get('ma20', p['price']) else '低于'} MA20</div></div>
    <div class="cp-stat"><div class="k">年股息（按预算）</div><div class="v">{_wan(div)} 万</div><div class="n">股息率 {p.get('dividend_yield_pct', 0):.2f}%</div></div>
    <div class="cp-stat"><div class="k">整手可买</div><div class="v">{total_lots} 手</div><div class="n">按现价约 {_wan(est_cost)} 万</div></div>
  </div>
  <div class="cp-split">
    <div class="cp-box"><h4>分批建仓表（总计 {total_lots} 手 · 按触发价全部成交约 {_wan(p.get('planned_cost'))} 万）</h4>
      <table class="cp-mini"><tr><th>批次</th><th class="r">比例</th><th class="r">触发价</th><th class="r">距现价</th><th class="r">手数</th><th class="r">金额</th><th>触发条件</th></tr>{rows}</table>
    </div>
    <div class="cp-box"><h4>做T价位表（以最新收盘 {p['price']:.2f} 为锚 · 单边 0.4×ATR = {t.get('step', 0):.2f} 元 / {t.get('step_pct', 0):.2f}%）</h4>
      <table class="cp-mini">
        <tr><th>项目</th><th class="r">价位</th><th>操作</th></tr>
        <tr><td><b>正T · 先买后卖</b></td><td class="r">买 {t.get('buy_price', 0):.2f} → 卖 {t.get('sell_price', 0):.2f}</td><td>回踩 {t.get('buy_price', 0):.2f} 买 {t_shares:,} 股，反弹到 {t.get('sell_price', 0):.2f} 卖等量底仓</td></tr>
        <tr><td><b>反T · 先卖后买</b></td><td class="r">卖 {t.get('sell_price', 0):.2f} → 买回 {t.get('buy_price', 0):.2f}</td><td>冲高 {t.get('sell_price', 0):.2f} 先卖 {t_shares:,} 股，回落到 {t.get('buy_price', 0):.2f} 买回</td></tr>
        <tr><td>单次动用</td><td class="r">{t_lots} 手</td><td>约 {_wan(t_amount)} 万元（底仓 {tfrac_pct:.1f}%）</td></tr>
        <tr><td>单次毛收益 − 成本</td><td class="r up"><b>≈ {net:,.0f} 元</b></td><td>毛 {gross:,.0f} 元 − 来回成本 {cost:,.0f} 元（0.14%）</td></tr>
        <tr><td>历史触发机会</td><td class="r">{both_days} 天 / {ts.get('t_valid_days', 120)} 日</td><td>双向都够到格子 {ts.get('t_both_pct', '—')}%（约 {ts.get('t_both_per_month', '—')} 次/月）；日均振幅 {ts.get('avg_amp_120', '—')}%</td></tr>
      </table>
    </div>
  </div>
</div>
<div class="sc-two">
  <div class="cp-box"><h4>💰 这一笔钱的收益拆解（该股单独）</h4>
    <table class="cp-mini">
      <tr><th>项目</th><th class="r">金额</th><th class="r">口径</th></tr>
      <tr><td>投入预算</td><td class="r"><b>{_wan(budget)} 万</b></td><td class="r">{p.get('weight_pct', 20):.1f}% 总资金</td></tr>
      <tr><td>按现价整手买入花费</td><td class="r"><b>{_wan(est_cost)} 万</b></td><td class="r">{total_lots} 手</td></tr>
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
        b = [x for x in (p.get("batches") or []) if not x.get("skipped") and x.get("price") is not None]
        btxt = " / ".join(f"{x['price']:.2f}" for x in b) or "—"
        chg = p.get("change_pct")
        ts = p.get("t_stats") or {}
        pb = ts.get("pullback_probs_20d") or {}
        pk = f"{p['symbol']}|{p['name']}|{p.get('sector_name', '')}|{p.get('rating', '')}"
        t = p.get("t") or {}
        rows += (
            f"<tr data-symbol=\"{_esc(p['symbol'])}\" data-search=\"{_esc(pk)}\">"
            f"<td><span class='sc-strong'>{_esc(p['name'])}</span> {_rc_pill(p.get('rating', ''))}<div class='cp-muted'>{_esc(p['symbol'])} · {_esc(p.get('sector_name', ''))} · 综合 {p.get('overall_score')} · 股息 {p.get('dividend_yield_pct', 0):.2f}%</div></td>"
            f"<td class='r'><b>{p['price']:.2f}</b><div class='cp-muted {('up' if (chg or 0) > 0 else 'down' if (chg or 0) < 0 else '')}'>{_pct(chg, nd=2)}</div></td>"
            f"<td class='r'>{p.get('zone_low', 0):.2f} ~ {p.get('zone_high', 0):.2f}</td>"
            f"<td class='r'>{btxt}</td>"
            f"<td class='r down'>{p.get('stop_loss', 0):.2f}<div class='cp-muted'>{_pct(p.get('stop_loss_pct'), nd=1)}</div></td>"
            f"<td class='r'>{p.get('target_price', 0):.2f}<div class='cp-muted up'>{_pct(p.get('target_upside_pct'))}</div></td>"
            f"<td class='r'>{p.get('total_lots', 0)} 手<div class='cp-muted'>约 {_wan(p.get('est_full_cost'))} 万</div></td>"
            f"<td class='r up'><b>{t.get('net', 0):,.0f} 元</b><div class='cp-muted'>{t.get('lots', 0)} 手 · {_wan(t.get('amount'))} 万</div></td>"
            f"<td class='r'>{ts.get('t_both_pct', '—')}%<div class='cp-muted'>约 {ts.get('t_both_per_month', '—')} 次/月 · 回踩2% {_pct(pb.get('2.0'), sign=False)}</div></td>"
            f"<td><a class='sc-pick' href='?symbol={_esc(p['symbol'])}' data-symbol=\"{_esc(p['symbol'])}\">算一算 ›</a></td>"
            f"</tr>"
        )
    return rows


def render_stock_calc_page(res: Dict[str, Any], updated_at: str = "") -> str:
    if not res.get("ok"):
        body = f"""
{_header("index.html", "返回首页", "单股建仓与做T计算器")}
<style>{_EXTRA_CSS}{_SC_CSS}</style>
<div class="cp-wrap"><div class="cp-h1">🧮 单股建仓与做T计算器</div>
<div class="cp-warn">计算失败：{_esc(str(res.get('reason') or '股票池为空或缺少最新研报'))}。请先确认 reports/ 与 docs/manifest.json 已生成。</div></div>"""
        return _page("单股建仓与做T计算器 · AlphaScope", body, "#0f766e")

    plans = res.get("plans") or []
    payload = _payload(res)
    js = _SC_JS.replace("__SC__", json.dumps(payload, ensure_ascii=False).replace("</", "<\\/"))
    default_plan = next((p for p in plans if p.get("symbol") == "600519"), plans[0])
    options = "".join(
        f'<option value="{_esc(p["symbol"])}">{_esc(p["symbol"])} {_esc(p["name"])} · {_esc(p.get("sector_name", ""))} · {_esc(p.get("rating", ""))} · 综合 {p.get("overall_score")}</option>'
        for p in plans
    )
    n = len(plans)
    failed = res.get("failed") or []
    fail_note = f"（{len(failed)} 只缺数据已跳过）" if failed else ""
    table_rows = _all_table_rows(plans)
    detail = _server_detail(default_plan, 30_000_000.0, 5, 10.0)

    body = f"""
{_header("index.html", "返回首页", "单股建仓与做T计算器 · 任意 A 股")}
<style>{_EXTRA_CSS}{_SC_CSS}</style>
<div class="cp-wrap">
  <div class="cp-h1">🧮 单股建仓与做T计算器</div>
  <div class="cp-sub">任意 A 股 · 共 {n} 只{fail_note} · 每只单独按最新研报与日线统计计算 · 同一套规则可复用</div>
  <p class="cp-lead">不再只算固定四只：在上方选任意一只 A 股，输入总资金、该股仓位（≤20%）、每月做T次数和做T动用底仓比例，页面会用<b>与四只组合完全相同的一套规则</b>，单独算出这只股的：整手可买多少、分批建仓价位与手数、做T正T/反T价位与单次净收益、股息/做T/现金利息的防守收益、距 10% 年化目标还差多少、止损位与最大亏损。下方表格列出全部 {n} 只 A 股的单股计划速览，点「算一算」可载入。也可以直接收藏链接，例如 <b>?symbol=600519</b>。</p>
  <div class="cp-warn">⚠ 诚实边界：没有任何策略能「确保不亏损」。单股计划的纪律是：<b>只在买入区/回踩分批挂条件单</b>、<b>单票不超过总资金 20%</b>、<b>收盘跌破止损先减半、3 日不收回清仓</b>、<b>做T只用底仓一小部分且必须覆盖来回成本</b>、<b>目标价与股息率不是承诺</b>。本页是量化规则与执行纪律，不构成投资建议。</div>

  <div class="cp-calc" id="sc-calc">
    <h3>① 选一只股票 + 输入这笔钱</h3>
    <div class="hint">默认：总资金 3000 万、该股 20%（600 万封顶）、每月做T 5 次、每次动用底仓 10%。改任何数字，下面所有金额、手数、净收益即时重算；选股后做T次数会自动按该股历史双向触格频率 × 0.5 填入，可手动改。</div>
    <div class="cp-calc-grid sc-grid">
      <div class="cp-field sc-field-wide"><label for="sc-symbol">股票（A 股 · 按综合分排序）</label><select id="sc-symbol">{options}</select></div>
      <div class="cp-field"><label for="sc-total">总资金</label><input id="sc-total" type="number" min="0" step="100" value="3000" /><div class="unit">万元</div></div>
      <div class="cp-field"><label for="sc-weight">该股仓位</label><input id="sc-weight" type="number" min="0" max="20" step="1" value="20" /><div class="unit">% 总资金 · 单票上限 20%</div></div>
      <div class="cp-field"><label for="sc-tpm">做T次数</label><input id="sc-tpm" type="number" min="0" max="60" step="1" value="5" /><div class="unit">次 / 月（默认 = 历史触格 × 0.5）</div></div>
      <div class="cp-field"><label for="sc-tfrac">单次做T动用底仓</label><input id="sc-tfrac" type="number" min="1" max="50" step="1" value="10" /><div class="unit">%，默认 10%</div></div>
    </div>
    <div class="cp-calc-warn" id="sc-warn" style="display:none;"></div>
    <div class="cp-calc-out sc-kpi-grid" id="sc-kpi-grid"><div class="cp-out"><div class="k">计算结果</div><div class="v">加载中…</div></div></div>
  </div>

  <div id="sc-detail">{detail}</div>

  <div class="cp-h2" style="--c:#0f766e;"><span class="bar"></span>📚 全部 A 股单股计划速览<span class="tag">{n} 只 · 默认 3000 万 × 每只 20%</span></div>
  <p class="cp-note">所有股票用同一口径单独计算：总资金 3000 万、单只顶格 20%（600 万），价位/止损/目标价取自各自最新研报 action_plan 与 technical，做T格子与回踩概率由各自近 120/250 个交易日日线滚动统计。点「算一算 ›」会把该股载入上方计算器；改上方总资金/仓位/做T次数即可得到那只股票的专属结果。表格「做T机会」是近 120 日双向触格频率（机会上限，不是可实现收益预测）。</p>
  <div class="sc-filter"><input id="sc-search" type="search" placeholder="搜索代码 / 名称 / 行业 / 评级，例如 600519、银行、强烈推荐" /><span class="cnt" id="sc-count">显示 {n} / {n} 只</span></div>
  <div class="cp-scroll"><table class="cp-t" id="sc-table" style="min-width:1040px;">
    <thead><tr><th>标的</th><th class="r">现价 / 涨跌</th><th class="r">买入区</th><th class="r">分批触发价</th><th class="r">止损</th><th class="r">目标（空间）</th><th class="r">600 万可买</th><th class="r">单次做T净收益</th><th class="r">做T机会</th><th></th></tr></thead>
    <tbody>{table_rows}</tbody>
  </table></div>

  <div class="cp-2col" style="margin-top:18px;">
    <div class="cp-box"><h4>🔁 这套计算怎么复用（后端入口）</h4>
      <div class="sc-flow">单只股票的计算逻辑已经独立成一个可反复调用的函数（与四只组合示例共用同一份实现）：<br>
      <b>Python：</b><code>build_single_stock_plan("600519", total_capital=30_000_000, weight_pct=20)</code><br>
      <b>命令行：</b><code>python -m stock_research.strategies.capital_plan --symbol 600519 --total 30000000 --weight 20</code><br>
      每日重建站点（<code>build_site.py</code>）会用最新研报和日线重算全部 {n} 只 A 股并重新生成本页；任意一只股票都可单独调用、批量调用或传入自定义总资金与仓位。</div></div>
    <div class="cp-box"><h4>📐 口径与假设</h4>
      <ul>
        <li>A 股按 100 股（1 手）整数倍取整；总资金默认 3000 万，单票仓位自动封顶 20%；</li>
        <li>买入区/止损/保守目标价直接取该股最新研报 <code>action_plan</code>；分批价位按买入区上下沿、支撑位、MA20/MA60、布林下轨与压力位计算；</li>
        <li>做T单边步长 = 0.4×ATR14（最低 0.03 元），来回成本 0.14%，每次动用底仓比例可调（默认 10%）；</li>
        <li>股息按预算 × 最新股息率估算（长期持有免税），现金利息按 1.5% 估；目标年化 10% 是分析基准，不是收益承诺。</li>
      </ul></div>
  </div>

  <div class="cp-lim"><h3>⚠ 必须知道的局限与风险</h3>
    <ol>
      <li><b>无法保证不亏损：</b>止损只能限制单次损失；遇到跳空低开可能滑过止损价成交，系统性风险下多只同跌。</li>
      <li><b>价格与数据时点：</b>所有价位基于最新一期研报与日线缓存（页面生成时间 {_esc(updated_at or '')}）；行情变化后需重建站点，或按页面公式用最新收盘价重算做T中轴。</li>
      <li><b>做T不是稳定收入：</b>日线「双向触格」无法证明先跌后涨还是先涨后跌，也不代表能成交在极值价，实际收益取决于分时执行。</li>
      <li><b>个股差异：</b>单只股票集中度高；股息率、目标价、支撑位都可能失效，需结合个股基本面与公告核实。</li>
      <li><b>不构成投资建议：</b>本页为量化规则与执行纪律说明，投资决策与风险由投资者自行承担。</li>
    </ol></div>

  <div class="cp-foot">数据来源：本地 reports/ 最新一期研报与 .cache 日线（每只约 380 个交易日）；页面由本地量化引擎生成，页面生成时间 {_esc(updated_at or '')}。共计算 {n} 只 A 股{fail_note}。</div>
</div>
<script>{js}</script>
"""
    return _page("单股建仓与做T计算器 · AlphaScope", body, "#0f766e")