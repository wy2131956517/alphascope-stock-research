"""多股 PK 对比页（独立投研工具页）。

最多选 6 只股票，放在同一张四维评分图和一张关键指标对比表里逐项比较；
支持搜索添加、从自选池预设选股、本地记忆选择、悬停图表查看分数，并自动标出每项最优。
页面不依赖 Plotly，静态生成即可直接使用。
"""

from __future__ import annotations

import json
from html import escape as _esc
from typing import Any, Dict, List

from .sector_site import _header, _page

_EXTRA_CSS = r"""
.pk-wrap{max-width:1280px;margin:0 auto;padding:22px 22px 56px;}
.pk-hero{display:flex;align-items:flex-end;justify-content:space-between;gap:14px;flex-wrap:wrap;margin-bottom:14px;}
.pk-h1{font-size:25px;font-weight:800;letter-spacing:-.4px;margin:4px 0 5px;}
.pk-lead{font-size:12.5px;line-height:1.7;color:var(--muted);max-width:840px;margin:0;}
.pk-hero-actions{display:flex;gap:7px;flex-wrap:wrap;}
.pk-btn{border:1px solid var(--line);background:var(--surface);color:var(--ink-2);border-radius:9px;height:33px;padding:0 11px;font-size:12px;font-weight:700;cursor:pointer;font-family:inherit;transition:all .13s;}
.pk-btn:hover{border-color:var(--brand);color:var(--brand);background:var(--brand-soft);}
.pk-btn.primary{background:var(--brand);border-color:var(--brand);color:#fff;}
.pk-btn.primary:hover{filter:brightness(1.06);}
.pk-card{background:var(--surface);border:1px solid var(--line);border-radius:16px;box-shadow:var(--shadow);}
.pk-picker{padding:12px 14px;margin-bottom:13px;}
.pk-search-wrap{position:relative;max-width:560px;}
.pk-search{width:100%;height:38px;border-radius:10px;border:1px solid var(--line);background:var(--surface-2);color:var(--ink);padding:0 12px 0 34px;font-size:13px;font-family:inherit;outline:none;}
.pk-search:focus{border-color:var(--brand);background:var(--surface);box-shadow:0 0 0 3px var(--brand-soft);}
.pk-search-ic{position:absolute;left:11px;top:9px;font-size:14px;color:var(--muted-2);pointer-events:none;}
.pk-suggest{display:none;position:absolute;left:0;right:0;top:43px;z-index:20;background:var(--surface);border:1px solid var(--line);border-radius:11px;box-shadow:0 14px 36px rgba(15,23,42,.18);max-height:300px;overflow:auto;padding:5px;}
.pk-suggest.on{display:block;}
.pk-sug-item{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:8px 9px;border-radius:8px;cursor:pointer;font-size:12.5px;}
.pk-sug-item:hover{background:var(--brand-soft);}
.pk-sug-item b{font-weight:800;color:var(--ink);}
.pk-sug-item small{color:var(--muted);font-size:11px;}
.pk-sug-add{color:var(--brand);font-weight:800;font-size:11px;white-space:nowrap;}
.pk-sug-empty{padding:12px 8px;color:var(--muted);font-size:12px;}
.pk-chips{display:flex;flex-wrap:wrap;gap:7px;margin-top:10px;align-items:center;}
.pk-chips:empty{display:none;}
.pk-chip{display:inline-flex;align-items:center;gap:6px;background:var(--surface-2);border:1px solid var(--line);border-radius:999px;padding:4px 6px 4px 9px;font-size:12px;font-weight:700;color:var(--ink);}
.pk-chip i{width:8px;height:8px;border-radius:50%;display:inline-block;background:var(--c,#2563eb);}
.pk-chip span{color:var(--muted);font-weight:600;font-size:11px;}
.pk-chip button{border:none;background:transparent;color:var(--muted);cursor:pointer;font-size:15px;line-height:1;padding:0 2px;border-radius:50%;}
.pk-chip button:hover{color:var(--down);background:var(--down-soft);}
.pk-count{margin-left:auto;font-size:11.5px;color:var(--muted);white-space:nowrap;}
.pk-count b{color:var(--brand);font-size:13px;}
.pk-summary{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin-bottom:13px;}
.pk-win{background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:10px 12px;box-shadow:var(--shadow);border-left:3px solid var(--c,#2563eb);}
.pk-win small{display:block;font-size:10.5px;color:var(--muted);font-weight:700;letter-spacing:.2px;}
.pk-win b{display:block;font-size:14px;margin-top:3px;color:var(--ink);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.pk-win em{font-style:normal;color:var(--c,#2563eb);font-weight:800;margin-left:4px;font-variant-numeric:tabular-nums;}
.pk-grid{display:grid;grid-template-columns:minmax(0,1.45fr) minmax(260px,.55fr);gap:13px;align-items:stretch;margin-bottom:13px;}
.pk-chart-card{padding:13px 14px 10px;min-width:0;}
.pk-card-head{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:8px;}
.pk-card-head h3{margin:0;font-size:14px;font-weight:800;color:var(--ink);}
.pk-card-head span{font-size:11px;color:var(--muted);}
.pk-canvas-wrap{position:relative;border:1px solid var(--line-soft);border-radius:10px;background:#fbfcfe;}
.pk-canvas-wrap canvas{display:block;width:100%;height:310px;cursor:crosshair;}
.pk-tip{position:absolute;display:none;pointer-events:none;z-index:4;background:rgba(15,23,42,.96);color:#e2e8f0;border:1px solid #334155;border-radius:8px;padding:6px 8px;font-size:11px;line-height:1.55;box-shadow:0 8px 24px rgba(15,23,42,.25);white-space:nowrap;}
.pk-legend{display:flex;flex-wrap:wrap;gap:7px 12px;margin-top:8px;font-size:11px;color:var(--muted);}
.pk-legend span{display:inline-flex;align-items:center;gap:5px;}
.pk-legend i{width:8px;height:8px;border-radius:2px;display:inline-block;background:var(--c);}
.pk-rank-card{padding:13px 14px;min-width:0;}
.pk-winners{display:flex;flex-direction:column;gap:8px;}
.pk-winner{background:var(--surface-2);border:1px solid var(--line-soft);border-radius:10px;padding:8px 10px;display:flex;justify-content:space-between;gap:8px;align-items:center;}
.pk-winner small{display:block;font-size:10.5px;color:var(--muted);font-weight:700;}
.pk-winner b{display:block;font-size:12.5px;color:var(--ink);margin-top:2px;}
.pk-winner em{font-style:normal;font-size:16px;font-weight:800;color:var(--brand);font-variant-numeric:tabular-nums;}
.pk-rank-note{margin-top:9px;font-size:11px;color:var(--muted);line-height:1.55;}
.pk-table-card{padding:13px 14px 10px;}
.pk-table-wrap{overflow:auto;max-height:620px;border:1px solid var(--line-soft);border-radius:10px;}
table.pk-t{border-collapse:separate;border-spacing:0;width:100%;font-size:12px;min-width:640px;}
table.pk-t th,table.pk-t td{padding:9px 10px;border-bottom:1px solid var(--line-soft);vertical-align:middle;}
table.pk-t thead th{position:sticky;top:0;z-index:2;background:var(--surface-2);border-bottom:1px solid var(--line);text-align:center;font-weight:800;color:var(--ink);white-space:nowrap;}
table.pk-t thead th:first-child{left:0;z-index:3;text-align:left;color:var(--muted);font-size:11px;min-width:122px;}
table.pk-t tbody td:first-child{position:sticky;left:0;z-index:1;background:var(--surface);font-weight:700;color:var(--ink-2);white-space:nowrap;border-right:1px solid var(--line-soft);}
table.pk-t tbody tr:last-child td{border-bottom:none;}
table.pk-t tbody tr:hover td{background:var(--surface-2);}
table.pk-t tbody tr:hover td:first-child{background:var(--surface-2);}
.pk-th-inner{display:inline-flex;flex-direction:column;align-items:center;gap:2px;line-height:1.35;}
.pk-th-name{font-size:13px;font-weight:800;color:var(--ink);display:inline-flex;align-items:center;gap:5px;}
.pk-th-name i{width:8px;height:8px;border-radius:50%;display:inline-block;background:var(--c);}
.pk-th-sub{font-size:10.5px;color:var(--muted);font-weight:600;}
.pk-th-x{border:none;background:transparent;color:var(--muted-2);cursor:pointer;font-size:14px;line-height:1;padding:0 2px;border-radius:50%;}
.pk-th-x:hover{color:var(--down);background:var(--down-soft);}
table.pk-t td{text-align:center;color:var(--ink-2);font-variant-numeric:tabular-nums;}
table.pk-t td.best{background:color-mix(in srgb,var(--brand) 7%,transparent);color:var(--brand);font-weight:800;position:relative;}
table.pk-t td.best .pk-star{font-size:9px;position:absolute;top:3px;right:4px;color:#f59e0b;}
.pk-cell-main{font-weight:800;color:var(--ink);}
.pk-cell-sub{font-size:10.5px;color:var(--muted);margin-top:2px;font-weight:500;}
.pk-up{color:var(--up);}.pk-down{color:var(--down);}
.pk-pill{display:inline-block;padding:1px 7px;border-radius:999px;font-size:10.5px;font-weight:800;background:var(--brand-soft);color:var(--brand);}
.pk-rt{display:inline-block;padding:1px 7px;border-radius:6px;font-size:10.5px;font-weight:800;background:var(--surface-2);border:1px solid var(--line);color:var(--ink-2);}
.pk-link{color:var(--brand);font-weight:800;text-decoration:none;}
.pk-link:hover{text-decoration:underline;}
.pk-empty{padding:36px 20px;text-align:center;}
.pk-empty h3{margin:0 0 6px;font-size:16px;}
.pk-empty p{margin:0 0 14px;font-size:12.5px;color:var(--muted);}
.pk-presets{display:flex;gap:8px;justify-content:center;flex-wrap:wrap;}
.pk-howto{margin-top:12px;font-size:12px;color:var(--muted);line-height:1.75;}
.pk-howto summary{cursor:pointer;font-weight:800;color:var(--ink);padding:2px 0;}
.pk-howto ul{margin:6px 0 0;padding-left:18px;}
.pk-howto li{margin:3px 0;}
@media (max-width:960px){
  .pk-grid{grid-template-columns:1fr;}
  .pk-rank-card .pk-winners{display:grid;grid-template-columns:1fr 1fr;gap:8px;}
}
@media (max-width:720px){
  .pk-wrap{padding:16px 13px 40px;}
  .pk-h1{font-size:21px;}
  .pk-summary{grid-template-columns:1fr 1fr;gap:8px;}
  .pk-win b{font-size:12.5px;}
  .pk-canvas-wrap canvas{height:270px;}
  .pk-search-wrap{max-width:none;}
  .pk-rank-card .pk-winners{grid-template-columns:1fr;}
}
@media (prefers-color-scheme: dark){
  .pk-canvas-wrap{background:#0e1626;}
  table.pk-t td.best{background:color-mix(in srgb,var(--brand) 16%,transparent);}
}
"""

_JS = r"""
(function(){
const STOCKS = __STOCKS__;
const MAX_PK = 6;
const COLORS = ['#2563eb', '#dc2626', '#059669', '#d97706', '#7c3aed', '#0891b2'];
const DIMS = [
  {k:'overall_score', label:'综合评分', color:'#2563eb'},
  {k:'fund_score', label:'基本面质量', color:'#059669'},
  {k:'val_score', label:'估值性价比', color:'#d97706'},
  {k:'tech_score', label:'技术面', color:'#7c3aed'}
];
let selected = [];
let hoverBar = null;

function esc(s){ return String(s === null || s === undefined ? '' : s).replace(/[&<>"']/g, function(c){ return ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]; }); }
function num(v){ return (v === null || v === undefined || v === '' || !isFinite(Number(v))) ? null : Number(v); }
function f1(v){ const n = num(v); return n === null ? '—' : n.toFixed(1); }
function f2(v){ const n = num(v); return n === null ? '—' : n.toFixed(2); }
function pct(v){ const n = num(v); return n === null ? '—' : (n >= 0 ? '+' : '') + n.toFixed(1) + '%'; }
function shortMacd(s){
  s = String(s || '');
  if (!s) return '—';
  if (s.includes('金叉') || s.includes('多头')) return '多头';
  if (s.includes('死叉') || s.includes('空头')) return '空头';
  return s;
}
function findStock(k){ return STOCKS.find(function(s){ return s.k === k; }); }
function colorOf(k){ const i = selected.indexOf(k); return COLORS[(i < 0 ? 0 : i) % COLORS.length]; }

function save(){
  try { localStorage.setItem('alphascope_pk', JSON.stringify(selected)); } catch(e){}
}
function load(){
  let arr = [];
  try { arr = JSON.parse(localStorage.getItem('alphascope_pk') || '[]'); } catch(e){}
  if (!Array.isArray(arr)) arr = [];
  arr = arr.filter(function(k){ return !!findStock(k); }).slice(0, MAX_PK);
  selected = Array.from(new Set(arr));
  if (!selected.length && STOCKS.length >= 3){
    selected = STOCKS.slice(0, 3).map(function(s){ return s.k; });
  }
}
function setSelected(keys){
  selected = Array.from(new Set(keys.filter(function(k){ return !!findStock(k); }))).slice(0, MAX_PK);
  save();
  render();
}
function addStock(k){
  if (selected.indexOf(k) >= 0) return;
  if (selected.length >= MAX_PK){ alert('最多同时对比 ' + MAX_PK + ' 只股票'); return; }
  selected.push(k); save(); render();
}
function removeStock(k){
  selected = selected.filter(function(x){ return x !== k; });
  save(); render();
}

function renderChips(){
  const el = document.getElementById('pk-chips');
  const cnt = document.getElementById('pk-count');
  if (!el || !cnt) return;
  el.innerHTML = selected.map(function(k){
    const s = findStock(k); if (!s) return '';
    return '<span class="pk-chip" style="--c:' + colorOf(k) + ';"><i></i>' + esc(s.n) + ' <span>' + esc(s.sy) + '</span>' +
      '<button type="button" data-rm="' + esc(k) + '" title="移出对比" aria-label="移出">×</button></span>';
  }).join('');
  el.querySelectorAll('[data-rm]').forEach(function(b){
    b.addEventListener('click', function(){ removeStock(b.getAttribute('data-rm')); });
  });
  cnt.innerHTML = '已选 <b>' + selected.length + '</b> / ' + MAX_PK + ' 只';
}

function renderSuggest(){
  const input = document.getElementById('pk-search');
  const box = document.getElementById('pk-suggest');
  if (!input || !box) return;
  const q = input.value.trim().toLowerCase();
  if (!q){ box.classList.remove('on'); box.innerHTML = ''; return; }
  const matched = STOCKS.filter(function(s){
    if (selected.indexOf(s.k) >= 0) return false;
    return ((s.n || '') + ' ' + (s.sy || '') + ' ' + (s.ind || '')).toLowerCase().includes(q);
  }).slice(0, 12);
  if (!matched.length){
    box.innerHTML = '<div class="pk-sug-empty">没有匹配的标的（已选中的会排除）</div>';
  } else {
    box.innerHTML = matched.map(function(s){
      return '<div class="pk-sug-item" data-add="' + esc(s.k) + '">' +
        '<div><b>' + esc(s.n) + '</b> <small>' + esc(s.sy) + ' · ' + esc(s.m) + '股 · ' + esc(s.ind || '') + '</small></div>' +
        '<span class="pk-sug-add">+ 加入对比</span></div>';
    }).join('');
    box.querySelectorAll('[data-add]').forEach(function(el){
      el.addEventListener('click', function(){
        addStock(el.getAttribute('data-add'));
        input.value = ''; box.classList.remove('on'); box.innerHTML = '';
        input.focus();
      });
    });
  }
  box.classList.add('on');
}

function bestIdx(list, key, dir){
  const vals = list.map(function(s){ return num(s[key]); });
  let best = null;
  vals.forEach(function(v){
    if (v === null) return;
    if (key === 'pe' || key === 'pb'){ if (v <= 0) return; }
    if (best === null) { best = v; return; }
    if (dir === 'high' && v > best) best = v;
    if (dir === 'low' && v < best) best = v;
  });
  const set = new Set();
  vals.forEach(function(v, i){
    if (v === null || best === null) return;
    if (key === 'pe' || key === 'pb'){ if (v <= 0) return; }
    if (Math.abs(v - best) < 1e-9) set.add(i);
  });
  return set;
}

function cellBest(set, i){
  return set.has(i) ? ' class="best"' : '';
}

function renderSummary(list){
  const el = document.getElementById('pk-summary');
  const winEl = document.getElementById('pk-winners');
  if (!el || !winEl) return;
  const wins = {};
  DIMS.forEach(function(d){
    const bi = bestIdx(list, d.k, 'high');
    const idx = bi.size ? Array.from(bi)[0] : -1;
    wins[d.k] = idx >= 0 ? {stock:list[idx], value:list[idx][d.k]} : null;
  });
  el.innerHTML = DIMS.map(function(d){
    const w = wins[d.k];
    return '<div class="pk-win" style="--c:' + d.color + ';"><small>' + d.label + '领先</small>' +
      '<b title="' + esc(w ? w.stock.n : '') + '">' + esc(w ? w.stock.n : '—') + '<em>' + (w ? f1(w.value) : '—') + '</em></b></div>';
  }).join('');
  const hzBest = [];
  [['h_short','短期博弈'],['h_mid','中期波段'],['h_long','长期价值']].forEach(function(arr){
    const k = arr[0], label = arr[1];
    const vals = list.map(function(s){ return s[k] === null || s[k] === undefined ? null : num(s[k]); });
    let bi = -1, bv = null;
    vals.forEach(function(v, i){ if (v !== null && (bv === null || v > bv)){ bv = v; bi = i; } });
    if (bi >= 0) hzBest.push({label:label, stock:list[bi], value:bv});
  });
  winEl.innerHTML = [
    {label:'综合评分最高', stock: wins.overall_score ? wins.overall_score.stock : null, value: wins.overall_score ? wins.overall_score.value : null, color:'#2563eb'},
    {label:'基本面质量最高', stock: wins.fund_score ? wins.fund_score.stock : null, value: wins.fund_score ? wins.fund_score.value : null, color:'#059669'},
    {label:'估值性价比最高', stock: wins.val_score ? wins.val_score.stock : null, value: wins.val_score ? wins.val_score.value : null, color:'#d97706'},
    {label:'技术面最强', stock: wins.tech_score ? wins.tech_score.stock : null, value: wins.tech_score ? wins.tech_score.value : null, color:'#7c3aed'}
  ].concat(hzBest).map(function(w){
    return '<div class="pk-winner"><div><small>' + w.label + '</small><b>' + esc(w.stock ? w.stock.n : '—') + (w.stock ? ' · ' + esc(w.stock.sy) : '') + '</b></div><em>' + (w.value === null ? '—' : f1(w.value)) + '</em></div>';
  }).join('') + '<div class="pk-rank-note">自动标出各项最高分，仅供横向比较；单维高分不等于综合最优，请结合下方全部指标和研报判断。</div>';
}

function renderTable(list){
  const el = document.getElementById('pk-table');
  if (!el) return;
  if (!list.length){ el.innerHTML = ''; return; }
  const rows = [
    {label:'综合评分', fn:s=>'<div class="pk-cell-main">' + f1(s.overall_score) + '</div>', best:['overall_score','high']},
    {label:'综合评级', fn:s=>'<span class="pk-rt">' + esc(s.rating || '—') + '</span>'},
    {label:'基本面质量', fn:s=>'<div class="pk-cell-main" style="color:#059669;">' + f1(s.fund_score) + '</div>', best:['fund_score','high']},
    {label:'估值性价比', fn:s=>'<div class="pk-cell-main" style="color:#d97706;">' + f1(s.val_score) + '</div>', best:['val_score','high']},
    {label:'技术面', fn:s=>'<div class="pk-cell-main" style="color:#7c3aed;">' + f1(s.tech_score) + '</div>', best:['tech_score','high']},
    {label:'短期 / 中期 / 长期', fn:s=>'<div class="pk-cell-main">' + f1(s.h_short) + ' / ' + f1(s.h_mid) + ' / ' + f1(s.h_long) + '</div><div class="pk-cell-sub">三视角评分</div>'},
    {label:'现价 / 今涨跌', fn:s=>'<div class="pk-cell-main">' + f2(s.price) + '</div><div class="pk-cell-sub ' + (num(s.chg) > 0 ? 'pk-up' : num(s.chg) < 0 ? 'pk-down' : '') + '">' + pct(s.chg) + '</div>'},
    {label:'PE-TTM', fn:s=>'<div class="pk-cell-main">' + f1(s.pe) + '</div>', best:['pe','low']},
    {label:'PB', fn:s=>'<div class="pk-cell-main">' + f2(s.pb) + '</div>', best:['pb','low']},
    {label:'ROE', fn:s=>'<div class="pk-cell-main">' + (num(s.roe) === null ? '—' : f1(s.roe) + '%') + '</div>', best:['roe','high']},
    {label:'净利同比', fn:s=>'<div class="pk-cell-main">' + (num(s.profit) === null ? '—' : pct(s.profit)) + '</div>', best:['profit','high']},
    {label:'股息率', fn:s=>'<div class="pk-cell-main">' + (num(s.dy) === null ? '—' : f2(s.dy) + '%') + '</div>', best:['dy','high']},
    {label:'估值空间', fn:s=>'<div class="pk-cell-main">' + pct(s.up) + '</div>', best:['up','high']},
    {label:'风险收益比', fn:s=>'<div class="pk-cell-main">' + f2(s.rr) + '</div>', best:['rr','high']},
    {label:'行业领域', fn:s=>'<div style="font-size:11.5px;line-height:1.45;">' + esc(s.ind || '—') + '</div>'},
    {label:'理想买区 / 止损', fn:s=>'<div class="pk-cell-main" style="font-size:11.5px;">' + esc(s.buy || '—') + '</div><div class="pk-cell-sub">止损 ' + f2(s.stop) + '</div>'},
    {label:'趋势 / 技术', fn:s=>'<div class="pk-cell-main" style="font-size:11.5px;">' + esc(s.trend || '—') + '</div><div class="pk-cell-sub">' + esc(shortMacd(s.macd)) + ' · RSI ' + f1(s.rsi) + '</div>'},
    {label:'风险等级', fn:s=>'<span class="pk-pill">' + esc(s.risk || '—') + '</span>'}
  ];
  const bestSets = rows.map(function(r){
    return r.best ? bestIdx(list, r.best[0], r.best[1]) : new Set();
  });
  const head = '<thead><tr><th>对比维度</th>' + list.map(function(s){
    return '<th><div class="pk-th-inner"><div class="pk-th-name"><i style="--c:' + colorOf(s.k) + ';"></i>' +
      '<a class="pk-link" href="' + esc(s.h || '#') + '" title="打开完整研报">' + esc(s.n) + '</a>' +
      '<button type="button" class="pk-th-x" data-rm="' + esc(s.k) + '" title="移出对比">×</button></div>' +
      '<div class="pk-th-sub">' + esc(s.sy) + ' · ' + esc(s.m) + '股</div></div></th>';
  }).join('') + '</tr></thead>';
  const body = '<tbody>' + rows.map(function(r, ri){
    const bs = bestSets[ri];
    return '<tr><td>' + esc(r.label) + '</td>' + list.map(function(s, ci){
      return '<td' + cellBest(bs, ci) + '>' + (bs.has(ci) ? '<span class="pk-star">★</span>' : '') + r.fn(s) + '</td>';
    }).join('') + '</tr>';
  }).join('') + '</tbody>';
  el.innerHTML = '<table class="pk-t">' + head + body + '</table>';
  el.querySelectorAll('[data-rm]').forEach(function(b){
    b.addEventListener('click', function(){ removeStock(b.getAttribute('data-rm')); });
  });
}

function renderLegend(list){
  const el = document.getElementById('pk-legend');
  if (!el) return;
  el.innerHTML = list.map(function(s){
    return '<span><i style="--c:' + colorOf(s.k) + ';"></i>' + esc(s.n) + ' (' + esc(s.sy) + ')</span>';
  }).join('');
}

function drawChart(list){
  const cv = document.getElementById('pk-canvas');
  const tip = document.getElementById('pk-tip');
  if (!cv) return;
  const wrap = cv.parentElement;
  const W = Math.max(300, Math.floor((wrap.clientWidth || 720) - 2));
  const H = window.innerWidth <= 720 ? 270 : 310;
  const dpr = window.devicePixelRatio || 1;
  if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)){
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
    cv.style.width = W + 'px'; cv.style.height = H + 'px';
  }
  const ctx = cv.getContext('2d');
  if (!ctx) return;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, W, H);
  const dark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
  const cs = getComputedStyle(document.documentElement);
  const ink = (cs.getPropertyValue('--ink') || '#0f172a').trim() || '#0f172a';
  const muted = (cs.getPropertyValue('--muted') || '#64748b').trim() || '#64748b';
  const line = (cs.getPropertyValue('--line') || '#e2e8f0').trim() || '#e2e8f0';
  const surface = dark ? '#0e1626' : '#fbfcfe';
  const padL = 44, padR = 16, padT = 16, padB = 38;
  const x0 = padL, x1 = W - padR, y0 = padT, y1 = H - padB;
  const Y = function(v){ return y1 - (y1 - y0) * Math.max(0, Math.min(100, v)) / 100; };
  // grid + y labels
  ctx.strokeStyle = line; ctx.lineWidth = 1;
  ctx.font = '10px ui-monospace,SFMono-Regular,Menlo,monospace';
  ctx.fillStyle = muted; ctx.textAlign = 'right'; ctx.textBaseline = 'middle';
  for (let g = 0; g <= 100; g += 20){
    const y = Y(g);
    ctx.beginPath(); ctx.moveTo(x0, y); ctx.lineTo(x1, y); ctx.stroke();
    ctx.fillText(g, x0 - 7, y);
  }
  const nDim = DIMS.length;
  const nSer = Math.max(1, list.length);
  const groupW = (x1 - x0) / nDim;
  const barGap = nSer > 4 ? 1 : 2;
  const groupPad = Math.min(12, groupW * 0.15);
  const avail = groupW - groupPad * 2 - (nSer - 1) * barGap;
  const barW = Math.max(3, Math.min(26, avail / nSer));
  const bars = [];
  DIMS.forEach(function(d, di){
    const cx = x0 + groupW * (di + 0.5);
    const totalW = nSer * barW + (nSer - 1) * barGap;
    const startX = cx - totalW / 2;
    list.forEach(function(s, si){
      const v = num(s[d.k]);
      const val = v === null ? 0 : Math.max(0, Math.min(100, v));
      const bx = startX + si * (barW + barGap);
      const by = Y(val);
      const bh = y1 - by;
      const color = colorOf(s.k);
      ctx.fillStyle = color;
      ctx.globalAlpha = 0.86;
      ctx.beginPath();
      const rad = Math.min(3, barW / 2);
      ctx.moveTo(bx, y1);
      ctx.lineTo(bx, by + rad);
      ctx.quadraticCurveTo(bx, by, bx + rad, by);
      ctx.lineTo(bx + barW - rad, by);
      ctx.quadraticCurveTo(bx + barW, by, bx + barW, by + rad);
      ctx.lineTo(bx + barW, y1);
      ctx.closePath();
      ctx.fill();
      ctx.globalAlpha = 1;
      if (v !== null && nSer <= 4 && barW >= 12){
        ctx.fillStyle = ink;
        ctx.font = '9.5px ui-monospace,SFMono-Regular,Menlo,monospace';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'bottom';
        ctx.fillText(Math.round(v), bx + barW / 2, Math.max(y0 + 2, by - 3));
      }
      bars.push({x:bx, y:by, w:barW, h:bh, dim:d.label, stock:s, val:v, color:color, di:di, si:si});
    });
    ctx.fillStyle = muted;
    ctx.font = (W < 480 ? '10.5px' : '11.5px') + ' -apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif';
    ctx.textAlign = 'center'; ctx.textBaseline = 'top';
    ctx.fillText(d.label, cx, y1 + 8);
  });
  cv._bars = bars;
  cv._list = list;
  // store draw info on canvas
  cv._tip = tip;
}

function bindChart(){
  const cv = document.getElementById('pk-canvas');
  const tip = document.getElementById('pk-tip');
  if (!cv || !tip) return;
  function pick(ev){
    const bars = cv._bars || [];
    const rect = cv.getBoundingClientRect();
    const mx = ev.clientX - rect.left, my = ev.clientY - rect.top;
    let best = null;
    bars.forEach(function(b){
      if (mx >= b.x - 2 && mx <= b.x + b.w + 2 && my >= b.y - 4 && my <= b.y + b.h + 2){
        if (!best || b.h < best.h) best = b;
      }
    });
    return best;
  }
  cv.addEventListener('mousemove', function(ev){
    const b = pick(ev);
    if (!b){ tip.style.display = 'none'; cv.style.cursor = 'crosshair'; return; }
    cv.style.cursor = 'pointer';
    tip.style.display = 'block';
    tip.innerHTML = '<b>' + esc(b.stock.n) + '</b> ' + esc(b.stock.sy) + '<br>' + esc(b.dim) + '：<b>' + (b.val === null ? '—' : Number(b.val).toFixed(1)) + '</b>';
    const wrapRect = cv.parentElement.getBoundingClientRect();
    let tx = ev.clientX - wrapRect.left + 10;
    let ty = ev.clientY - wrapRect.top + 10;
    if (tx + 150 > wrapRect.width) tx = ev.clientX - wrapRect.left - 160;
    if (ty + 56 > wrapRect.height) ty = ev.clientY - wrapRect.top - 62;
    tip.style.left = Math.max(4, tx) + 'px';
    tip.style.top = Math.max(4, ty) + 'px';
  });
  cv.addEventListener('mouseleave', function(){ tip.style.display = 'none'; });
  cv.addEventListener('click', function(ev){
    const b = pick(ev);
    if (b && b.stock && b.stock.h) window.location.href = b.stock.h;
  });
}

function render(){
  loadEmptyCheck();
  renderChips();
  const list = selected.map(findStock).filter(Boolean);
  const content = document.getElementById('pk-content');
  const empty = document.getElementById('pk-empty');
  if (!content || !empty) return;
  if (!list.length){
    content.style.display = 'none';
    empty.style.display = 'block';
    return;
  }
  content.style.display = 'block';
  empty.style.display = 'none';
  renderSummary(list);
  renderLegend(list);
  drawChart(list);
  renderTable(list);
}

function loadEmptyCheck(){
  // ensure initial selection loaded only once
  if (!window.__pkLoaded){
    window.__pkLoaded = true;
    load();
  }
}

function init(){
  const input = document.getElementById('pk-search');
  const box = document.getElementById('pk-suggest');
  if (input){
    input.addEventListener('input', renderSuggest);
    input.addEventListener('keydown', function(ev){
      if (ev.key === 'Enter'){
        const first = box && box.querySelector('[data-add]');
        if (first){ ev.preventDefault(); addStock(first.getAttribute('data-add')); input.value = ''; box.classList.remove('on'); box.innerHTML = ''; }
      }
      if (ev.key === 'Escape'){ box.classList.remove('on'); }
    });
    document.addEventListener('click', function(ev){
      if (ev.target === input || (box && box.contains(ev.target))) return;
      if (box){ box.classList.remove('on'); }
    });
  }
  const clearBtn = document.getElementById('pk-clear');
  if (clearBtn) clearBtn.addEventListener('click', function(){ setSelected([]); });
  document.querySelectorAll('[data-preset]').forEach(function(btn){
    btn.addEventListener('click', function(){
      const type = btn.getAttribute('data-preset');
      let arr = STOCKS.slice();
      if (type === 'top3') arr.sort(function(a,b){ return num(b.overall_score) - num(a.overall_score); });
      else if (type === 'quality') arr.sort(function(a,b){ return num(b.fund_score) - num(a.fund_score); });
      else if (type === 'value') arr.sort(function(a,b){ return num(b.val_score) - num(a.val_score); });
      else if (type === 'div') arr.sort(function(a,b){ return (num(b.dividend_yield_pct) || 0) - (num(a.dividend_yield_pct) || 0); });
      setSelected(arr.slice(0, 3).map(function(s){ return s.k; }));
    });
  });
  bindChart();
  let rt = null;
  window.addEventListener('resize', function(){
    clearTimeout(rt);
    rt = setTimeout(function(){
      const list = selected.map(findStock).filter(Boolean);
      if (list.length) drawChart(list);
    }, 120);
  });
  if (window.matchMedia){
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    if (mq.addEventListener) mq.addEventListener('change', function(){
      const list = selected.map(findStock).filter(Boolean);
      if (list.length) drawChart(list);
    });
  }
  render();
}
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
else init();
})();
"""


def _compact_stock(s: Dict[str, Any]) -> Dict[str, Any]:
    def _hz(v: Any) -> Any:
        if isinstance(v, dict):
            return v.get("score")
        return v
    return {
        "k": str(s.get("key") or s.get("symbol") or ""),
        "n": str(s.get("name") or ""),
        "sy": str(s.get("symbol") or ""),
        "m": str(s.get("market") or ""),
        "ind": str(s.get("industry") or ""),
        "rating": str(s.get("rating") or ""),
        "price": s.get("price"),
        "chg": s.get("change_pct"),
        "overall_score": s.get("overall_score"),
        "fund_score": s.get("fund_score"),
        "val_score": s.get("val_score"),
        "tech_score": s.get("tech_score"),
        "pe": s.get("pe_ttm"),
        "pb": s.get("pb"),
        "roe": s.get("roe_pct"),
        "profit": s.get("profit_yoy_pct"),
        "dy": s.get("dividend_yield_pct"),
        "up": s.get("upside_pct"),
        "rr": s.get("risk_reward_ratio"),
        "buy": str(s.get("ideal_buy_zone") or ""),
        "stop": s.get("st_stop") if s.get("st_stop") is not None else s.get("stop_loss_price"),
        "trend": str(s.get("trend_status") or ""),
        "macd": str(s.get("macd_signal") or ""),
        "rsi": s.get("rsi14"),
        "risk": str(s.get("risk_level") or ""),
        "h_short": _hz(s.get("h_short")),
        "h_mid": _hz(s.get("h_mid")),
        "h_long": _hz(s.get("h_long")),
        "h": s.get("report_href") or "#",
    }


def render_pk_page(stocks: List[Dict[str, Any]], updated_at: str = "") -> str:
    """生成独立的多股 PK 对比页。"""
    rows = [_compact_stock(s) for s in stocks]
    body = f"""
{_header("index.html", "返回首页", "多股PK对比")}
<style>{_EXTRA_CSS}</style>
<div class="pk-wrap">
  <div class="pk-hero">
    <div>
      <h1 class="pk-h1">多股 PK 对比</h1>
      <p class="pk-lead">最多选 6 只股票，放在同一张四维评分图和指标表里横向比较；每项最优自动标 ★。数据来自 { _esc((updated_at or "最新研报快照")[:16]) } 的本地研报快照，仅供投研参考。</p>
    </div>
    <div class="pk-hero-actions">
      <button type="button" class="pk-btn" id="pk-top3" onclick="document.querySelector('[data-preset=top3]') && document.querySelector('[data-preset=top3]').click()">按综合分选前 3</button>
      <button type="button" class="pk-btn" id="pk-clear">清空对比</button>
    </div>
  </div>

  <div class="pk-card pk-picker">
    <div class="pk-search-wrap">
      <span class="pk-search-ic">🔍</span>
      <input id="pk-search" class="pk-search" type="search" placeholder="搜索股票名称 / 代码 / 行业，点击加入对比（最多 6 只）" autocomplete="off" />
      <div id="pk-suggest" class="pk-suggest"></div>
    </div>
    <div class="pk-chips" id="pk-chips"></div>
    <div class="pk-count" id="pk-count"></div>
  </div>

  <div class="pk-card pk-empty" id="pk-empty" style="display:none;">
    <h3>还没有选择对比标的</h3>
    <p>在上方搜索添加股票，或先用一个预设开始：</p>
    <div class="pk-presets">
      <button type="button" class="pk-btn primary" data-preset="top3">综合分前 3</button>
      <button type="button" class="pk-btn" data-preset="quality">质量前 3</button>
      <button type="button" class="pk-btn" data-preset="value">估值前 3</button>
      <button type="button" class="pk-btn" data-preset="div">股息前 3</button>
    </div>
  </div>

  <div id="pk-content">
    <div class="pk-summary" id="pk-summary"></div>
    <div class="pk-grid">
      <div class="pk-card pk-chart-card">
        <div class="pk-card-head"><h3>四维评分对比</h3><span>悬停柱子看具体分数 · 点击可跳到对应研报</span></div>
        <div class="pk-canvas-wrap">
          <canvas id="pk-canvas" aria-label="多股四维评分对比图"></canvas>
          <div class="pk-tip" id="pk-tip"></div>
        </div>
        <div class="pk-legend" id="pk-legend"></div>
      </div>
      <div class="pk-card pk-rank-card">
        <div class="pk-card-head"><h3>快速结论</h3><span>各项领先</span></div>
        <div class="pk-winners" id="pk-winners"></div>
      </div>
    </div>
    <div class="pk-card pk-table-card">
      <div class="pk-card-head"><h3>关键指标逐项对比</h3><span>★ = 该项最优（数值项自动标注）</span></div>
      <div class="pk-table-wrap" id="pk-table"></div>
    </div>
    <details class="pk-howto">
      <summary>对比口径与注意事项</summary>
      <ul>
        <li>评分来自同一套本地规则引擎：综合评分由基本面、估值、技术等维度合成，不是收益预测。</li>
        <li>PE / PB 标 ★ 时只比较正数，负值或空值不参与；不同市场、不同行业的估值口径有差异，跨行业对比请结合研报看原因。</li>
        <li>三视角评分分别对应短期、中期、长期逻辑，不能互相相加；某只票短期强不代表长期好。</li>
        <li>本页只做横向展示和排序辅助，不构成任何投资建议。</li>
      </ul>
    </details>
  </div>
</div>
<script>
{_JS.replace("__STOCKS__", json.dumps(rows, ensure_ascii=False))}
</script>
"""
    return _page("多股PK对比 · AlphaScope", body)