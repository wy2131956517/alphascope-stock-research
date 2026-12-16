"""质量 × 估值全景矩阵（独立投研工具页）。

把股票池里每只票的「基本面质量分」和「估值性价比分」放到同一张二维矩阵里：
右上 = 质量高且估值有吸引力（黄金击球区），左上 = 好公司偏贵，右下 = 低估值但质地待验证，
左下 = 双低回避。页面完全由研报快照字段静态生成，不带 Plotly 等重依赖，支持搜索、市场/板块筛选、
四象限联动、悬停详情、点击查看研报和筛选名单表格。
"""

from __future__ import annotations

import json
from html import escape as _esc
from typing import Any, Dict, List

from .sector_site import _header, _page

_EXTRA_CSS = r"""
.qm-wrap{max-width:1280px;margin:0 auto;padding:22px 22px 56px;}
.qm-h1{font-size:25px;font-weight:800;letter-spacing:-.4px;margin:4px 0 6px;}
.qm-lead{font-size:13px;line-height:1.75;color:var(--muted);max-width:920px;margin:0 0 14px;}
.qm-kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:11px;margin:14px 0 16px;}
.qm-kpi{position:relative;text-align:left;background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:12px 14px 11px;box-shadow:var(--shadow);cursor:pointer;font-family:inherit;color:var(--ink);transition:all .15s;overflow:hidden;}
.qm-kpi::before{content:"";position:absolute;left:0;top:0;bottom:0;width:4px;background:var(--c,#64748b);}
.qm-kpi:hover{border-color:var(--c,#2563eb);transform:translateY(-2px);}
.qm-kpi.on{border-color:var(--c,#2563eb);box-shadow:0 0 0 2px color-mix(in srgb,var(--c,#2563eb) 22%,transparent),var(--shadow);}
.qm-kpi .k{font-size:12px;font-weight:800;color:var(--ink);display:flex;align-items:center;gap:6px;}
.qm-kpi .k i{width:8px;height:8px;border-radius:50%;background:var(--c,#64748b);display:inline-block;}
.qm-kpi .v{font-size:21px;font-weight:800;margin-top:4px;line-height:1.15;letter-spacing:-.3px;}
.qm-kpi .v small{font-size:11px;font-weight:600;color:var(--muted);margin-left:4px;}
.qm-kpi .n{font-size:11.5px;color:var(--muted);margin-top:4px;line-height:1.45;}
.qm-layout{display:grid;grid-template-columns:minmax(0,1fr) 286px;gap:13px;align-items:start;}
.qm-card{background:var(--surface);border:1px solid var(--line);border-radius:16px;box-shadow:var(--shadow);}
.qm-chart-card{padding:14px 14px 12px;min-width:0;}
.qm-toolbar{display:flex;flex-wrap:wrap;gap:7px;align-items:center;margin-bottom:10px;}
.qm-toolbar input[type=search],.qm-toolbar select{height:32px;border:1px solid var(--line);background:var(--surface-2);color:var(--ink);border-radius:8px;padding:0 9px;font-size:12px;font-family:inherit;outline:none;}
.qm-toolbar input[type=search]{flex:1;min-width:170px;max-width:280px;}
.qm-toolbar input[type=search]:focus,.qm-toolbar select:focus{border-color:var(--brand);background:var(--surface);}
.qm-check{display:inline-flex;align-items:center;gap:5px;font-size:11.5px;color:var(--muted);white-space:nowrap;cursor:pointer;padding:0 3px;}
.qm-reset{border:1px solid var(--line);background:transparent;color:var(--muted);border-radius:8px;height:32px;padding:0 9px;font-size:11.5px;font-weight:700;cursor:pointer;font-family:inherit;}
.qm-reset:hover{border-color:var(--brand);color:var(--brand);}
.qm-cnt{margin-left:auto;font-size:11.5px;color:var(--muted);white-space:nowrap;}
.qm-cnt b{color:var(--ink);font-size:13px;font-variant-numeric:tabular-nums;}
.qm-canvas-wrap{position:relative;width:100%;border-radius:12px;overflow:hidden;border:1px solid var(--line-soft);background:#fbfcfe;}
.qm-canvas-wrap canvas{display:block;width:100%;height:500px;cursor:crosshair;touch-action:manipulation;}
.qm-tip{position:absolute;display:none;pointer-events:none;z-index:5;background:rgba(15,23,42,.96);color:#e2e8f0;border:1px solid #334155;border-radius:9px;padding:7px 9px;font-size:11px;line-height:1.55;box-shadow:0 8px 24px rgba(15,23,42,.25);max-width:240px;}
.qm-tip b{color:#fff;font-size:12px;}
.qm-legend{display:flex;flex-wrap:wrap;gap:10px 14px;margin-top:9px;font-size:11px;color:var(--muted);line-height:1.5;}
.qm-legend span{display:inline-flex;align-items:center;gap:5px;}
.qm-legend i{width:8px;height:8px;border-radius:50%;display:inline-block;background:var(--c);}
.qm-legend .qm-note{flex-basis:100%;color:var(--muted);font-size:10.5px;opacity:.85;}
.qm-side{position:sticky;top:78px;display:flex;flex-direction:column;gap:11px;min-width:0;}
.qm-detail{padding:14px;min-height:160px;}
.qm-detail-empty{font-size:12px;color:var(--muted);line-height:1.65;padding:18px 2px;}
.qm-detail-head{display:flex;justify-content:space-between;gap:8px;align-items:flex-start;}
.qm-detail-name{font-size:16px;font-weight:800;line-height:1.25;}
.qm-detail-sub{font-size:11px;color:var(--muted);margin-top:3px;}
.qm-qpill{display:inline-flex;align-items:center;gap:5px;padding:2px 8px;border-radius:999px;font-size:10.5px;font-weight:800;white-space:nowrap;background:color-mix(in srgb,var(--c) 13%,transparent);color:var(--c);border:1px solid color-mix(in srgb,var(--c) 28%,transparent);}
.qm-scoreline{margin-top:11px;}
.qm-scoreline .lbl{display:flex;justify-content:space-between;font-size:11px;color:var(--muted);margin-bottom:3px;}
.qm-scoreline .lbl b{color:var(--ink);font-size:12px;font-variant-numeric:tabular-nums;}
.qm-bar{height:6px;border-radius:4px;background:var(--line-soft);overflow:hidden;}
.qm-bar i{display:block;height:100%;border-radius:4px;background:var(--brand);}
.qm-met{display:grid;grid-template-columns:1fr 1fr;gap:7px;margin-top:11px;}
.qm-met div{background:var(--surface-2);border:1px solid var(--line-soft);border-radius:8px;padding:6px 8px;}
.qm-met small{display:block;font-size:10px;color:var(--muted);font-weight:600;}
.qm-met b{display:block;font-size:12.5px;margin-top:1px;font-variant-numeric:tabular-nums;color:var(--ink);}
.qm-detail-link{display:flex;align-items:center;justify-content:center;margin-top:11px;padding:8px 10px;border-radius:9px;background:var(--brand-soft);color:var(--brand);font-size:12px;font-weight:800;}
.qm-detail-link:hover{background:var(--brand);color:#fff;}
.qm-hint{font-size:11.5px;color:var(--muted);line-height:1.65;padding:11px 13px;}
.qm-list-card{margin-top:13px;padding:0 14px 12px;}
.qm-list-card summary{cursor:pointer;font-size:13px;font-weight:800;color:var(--ink);padding:12px 0 9px;list-style:none;display:flex;align-items:center;gap:7px;}
.qm-list-card summary::-webkit-details-marker{display:none;}
.qm-list-card summary::before{content:"▸";color:var(--muted);font-size:11px;transition:transform .15s;}
.qm-list-card details[open] summary::before{transform:rotate(90deg);}
.qm-list-tools{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:2px 0 9px;}
.qm-list-tools select{height:30px;border:1px solid var(--line);border-radius:8px;background:var(--surface-2);color:var(--ink);font-size:11.5px;padding:0 8px;font-family:inherit;}
.qm-table-wrap{overflow:auto;max-height:480px;border:1px solid var(--line-soft);border-radius:10px;}
table.qm-t{width:100%;border-collapse:collapse;font-size:12px;min-width:920px;}
table.qm-t th{position:sticky;top:0;z-index:1;background:var(--surface-2);color:var(--muted);font-size:10.5px;text-align:left;padding:8px 9px;border-bottom:1px solid var(--line);white-space:nowrap;font-weight:800;}
table.qm-t th.r,table.qm-t td.r{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap;}
table.qm-t td{padding:8px 9px;border-bottom:1px solid var(--line-soft);color:var(--ink-2);vertical-align:middle;line-height:1.4;}
table.qm-t tbody tr{cursor:pointer;}
table.qm-t tbody tr:hover{background:var(--surface-2);}
table.qm-t tbody tr.sel{background:var(--brand-soft);}
.qm-tname{font-weight:800;color:var(--ink);text-decoration:none;white-space:nowrap;}
.qm-tname:hover{color:var(--brand);}
.qm-tsub{font-size:10px;color:var(--muted);margin-top:2px;white-space:nowrap;}
.qm-tq{display:inline-block;padding:1px 6px;border-radius:5px;font-size:10px;font-weight:800;white-space:nowrap;background:color-mix(in srgb,var(--c) 12%,transparent);color:var(--c);}
.qm-howto{margin-top:13px;font-size:12px;color:var(--muted);line-height:1.75;}
.qm-howto summary{cursor:pointer;font-weight:800;color:var(--ink);padding:2px 0;}
.qm-howto ul{margin:6px 0 0;padding-left:18px;}
.qm-howto li{margin:3px 0;}
@media (max-width:960px){
  .qm-layout{grid-template-columns:1fr;}
  .qm-side{position:static;order:2;display:grid;grid-template-columns:1fr 1fr;align-items:start;}
  .qm-hint{display:none;}
  .qm-canvas-wrap canvas{height:420px;}
}
@media (max-width:720px){
  .qm-wrap{padding:16px 13px 40px;}
  .qm-h1{font-size:21px;}
  .qm-kpis{grid-template-columns:1fr 1fr;gap:8px;}
  .qm-kpi{padding:10px 11px;}
  .qm-kpi .v{font-size:18px;}
  .qm-toolbar input[type=search]{max-width:none;flex-basis:100%;}
  .qm-cnt{margin-left:0;flex-basis:100%;}
  .qm-side{grid-template-columns:1fr;}
  .qm-canvas-wrap canvas{height:380px;}
  .qm-legend{gap:6px 9px;}
}
@media (prefers-color-scheme: dark){
  .qm-canvas-wrap{background:#0e1626;}
}
"""

_JS = r"""
const ROWS = __ROWS__;
const THRESH = 55;
const QUADS = {
  gold: {label:'黄金击球区', short:'好公司 + 好价格', desc:'质量高、估值也有吸引力', color:'#16a34a'},
  expensive: {label:'好公司偏贵', short:'质量高但价格不便宜', desc:'公司优质，等更好的价格', color:'#d97706'},
  cheap: {label:'低估值待验证', short:'便宜但要先排雷', desc:'估值有吸引力，质地待验证', color:'#2563eb'},
  avoid: {label:'双低回避', short:'质量与估值都偏弱', desc:'优先回避，不急着抄底', color:'#94a3b8'}
};
const state = {q:'', market:'ALL', sector:'ALL', quad:'', showLabels:false, sort:'o', selected:null, hover:-1};
let PTS = [];
let MAP = null;

function esc(s){ return String(s === null || s === undefined ? '' : s).replace(/[&<>"']/g, function(c){ return ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]; }); }
function f1(v){ return (v === null || v === undefined || v === '') ? '—' : Number(v).toFixed(1); }
function f2(v){ return (v === null || v === undefined || v === '') ? '—' : Number(v).toFixed(2); }
function pct(v){ return (v === null || v === undefined || v === '') ? '—' : (Number(v) >= 0 ? '+' : '') + Number(v).toFixed(1) + '%'; }
function quadOf(v, f){
  if (v === null || v === undefined || f === null || f === undefined) return '';
  if (v >= THRESH && f >= THRESH) return 'gold';
  if (f >= THRESH) return 'expensive';
  if (v >= THRESH) return 'cheap';
  return 'avoid';
}
function quadPill(q){
  if (!q) return '';
  const m = QUADS[q];
  return '<span class="qm-qpill" style="--c:' + m.color + ';">' + esc(m.label) + '</span>';
}
function baseRows(){
  const q = state.q.trim().toLowerCase();
  return ROWS.filter(function(r){
    if (q && !((r.n || '') + ' ' + (r.sy || '') + ' ' + (r.ind || '')).toLowerCase().includes(q)) return false;
    if (state.market !== 'ALL' && r.m !== state.market) return false;
    if (state.sector !== 'ALL' && r.sec !== state.sector) return false;
    return true;
  });
}
function updateStats(base){
  const cnt = {gold:0, expensive:0, cheap:0, avoid:0};
  base.forEach(function(r){ const q = quadOf(r.v, r.f); if (q) cnt[q]++; });
  const total = base.length;
  ['gold','expensive','cheap','avoid'].forEach(function(q){
    const el = document.querySelector('.qm-kpi[data-quad="' + q + '"] .v');
    if (el) el.innerHTML = cnt[q] + '<small>只 · ' + (total ? Math.round(cnt[q] * 100 / total) : 0) + '%</small>';
    const card = document.querySelector('.qm-kpi[data-quad="' + q + '"]');
    if (card) card.classList.toggle('on', state.quad === q);
  });
}
function updateDetail(row){
  const el = document.getElementById('qm-detail');
  if (!el) return;
  if (!row){
    el.innerHTML = '<div class="qm-detail-empty">悬停气泡查看摘要，点击气泡锁定详情；点击右侧按钮可直达个股研报。</div>';
    return;
  }
  const q = quadOf(row.v, row.f);
  const qm = QUADS[q] || {label:'未评分', color:'#94a3b8'};
  const v = Math.max(0, Math.min(100, Number(row.v) || 0));
  const f = Math.max(0, Math.min(100, Number(row.f) || 0));
  const o = Math.max(0, Math.min(100, Number(row.o) || 0));
  el.innerHTML =
    '<div class="qm-detail-head"><div><div class="qm-detail-name">' + esc(row.n) + '</div>' +
    '<div class="qm-detail-sub">' + esc(row.sy) + ' · ' + esc(row.m) + '股 · ' + esc(row.sec || row.ind || '未分类') + '</div></div>' +
    '<span class="qm-qpill" style="--c:' + qm.color + ';">' + esc(qm.label) + '</span></div>' +
    '<div class="qm-scoreline"><div class="lbl"><span>基本面质量分</span><b>' + f1(row.f) + '</b></div><div class="qm-bar"><i style="width:' + f + '%;background:#16a34a;"></i></div></div>' +
    '<div class="qm-scoreline"><div class="lbl"><span>估值性价比分</span><b>' + f1(row.v) + '</b></div><div class="qm-bar"><i style="width:' + v + '%;background:#2563eb;"></i></div></div>' +
    '<div class="qm-scoreline"><div class="lbl"><span>综合评分</span><b>' + f1(row.o) + '</b></div><div class="qm-bar"><i style="width:' + o + '%;background:#7c3aed;"></i></div></div>' +
    '<div class="qm-met">' +
      '<div><small>PE-TTM</small><b>' + f1(row.pe) + '</b></div>' +
      '<div><small>PB</small><b>' + f2(row.pb) + '</b></div>' +
      '<div><small>ROE</small><b>' + (row.roe === null || row.roe === undefined ? '—' : f1(row.roe) + '%') + '</b></div>' +
      '<div><small>股息率</small><b>' + (row.dy === null || row.dy === undefined ? '—' : f2(row.dy) + '%') + '</b></div>' +
      '<div><small>估值空间</small><b>' + pct(row.up) + '</b></div>' +
      '<div><small>综合评级</small><b>' + esc(row.rt || '—') + '</b></div>' +
    '</div>' +
    (row.h ? '<a class="qm-detail-link" href="' + esc(row.h) + '">查看完整研报 ›</a>' : '');
}
function sortRows(rows){
  const k = state.sort;
  return rows.slice().sort(function(a, b){
    if (k === 'pe') {
      const av = (a.pe === null || a.pe === undefined || a.pe === '') ? 1e9 : Number(a.pe);
      const bv = (b.pe === null || b.pe === undefined || b.pe === '') ? 1e9 : Number(b.pe);
      if (av !== bv) return av - bv;
      return Number(b.o || 0) - Number(a.o || 0);
    }
    const av = Number(a[k] || 0), bv = Number(b[k] || 0);
    if (bv !== av) return bv - av;
    return Number(b.o || 0) - Number(a.o || 0);
  });
}
function renderTable(rows){
  const tb = document.getElementById('qm-tbody');
  if (!tb) return;
  const sorted = sortRows(rows);
  if (!sorted.length){
    tb.innerHTML = '<tr><td colspan="12" style="text-align:center;color:#94a3b8;padding:18px;">当前条件下没有匹配的标的</td></tr>';
    return;
  }
  tb.innerHTML = sorted.map(function(r, i){
    const q = quadOf(r.v, r.f);
    const qm = QUADS[q] || {label:'—', color:'#94a3b8'};
    return '<tr data-key="' + esc(r.k) + '" class="' + (state.selected === r.k ? 'sel' : '') + '">' +
      '<td class="r" style="color:#94a3b8;font-weight:700;">' + (i + 1) + '</td>' +
      '<td><a class="qm-tname" href="' + esc(r.h || '#') + '">' + esc(r.n) + '</a><div class="qm-tsub">' + esc(r.sy) + ' · ' + esc(r.m) + '股</div></td>' +
      '<td><span style="font-size:11px;color:var(--muted);">' + esc(r.ind || r.sec || '—') + '</span></td>' +
      '<td class="r"><b style="color:#16a34a;">' + f1(r.f) + '</b></td>' +
      '<td class="r"><b style="color:#2563eb;">' + f1(r.v) + '</b></td>' +
      '<td class="r"><b>' + f1(r.o) + '</b></td>' +
      '<td class="r">' + f1(r.pe) + '</td>' +
      '<td class="r">' + f2(r.pb) + '</td>' +
      '<td class="r">' + (r.roe === null || r.roe === undefined ? '—' : f1(r.roe) + '%') + '</td>' +
      '<td class="r">' + (r.dy === null || r.dy === undefined ? '—' : f2(r.dy) + '%') + '</td>' +
      '<td class="r">' + pct(r.up) + '</td>' +
      '<td><span class="qm-tq" style="--c:' + qm.color + ';">' + esc(qm.label) + '</span></td>' +
    '</tr>';
  }).join('');
  tb.querySelectorAll('tr').forEach(function(tr){
    tr.addEventListener('click', function(e){
      if (e && e.target && e.target.closest && e.target.closest('a')) return;
      const key = tr.getAttribute('data-key');
      const row = ROWS.find(function(x){ return x.k === key; });
      if (row){ state.selected = key; updateDetail(row); renderTable(rows); drawMap(rows); }
    });
  });
}
function computePts(rows){
  const groups = {};
  rows.forEach(function(r){
    if (r.v === null || r.v === undefined || r.f === null || r.f === undefined) return;
    const gx = Math.round(Number(r.v) * 10) / 10;
    const gy = Math.round(Number(r.f) * 10) / 10;
    const key = gx + '|' + gy;
    if (!groups[key]) groups[key] = [];
    groups[key].push(r);
  });
  const jitter = {};
  Object.keys(groups).forEach(function(key){
    const g = groups[key];
    if (g.length === 1){ jitter[g[0].k] = [0, 0]; return; }
    g.forEach(function(r, i){
      const ang = i * 2.399963229728653; // golden angle
      const rad = Math.min(17, 3.2 + 2.1 * Math.sqrt(i));
      jitter[r.k] = [Math.cos(ang) * rad, Math.sin(ang) * rad];
    });
  });
  return rows.filter(function(r){ return r.v !== null && r.v !== undefined && r.f !== null && r.f !== undefined; }).map(function(r){
    return {row: r, jx: (jitter[r.k] || [0,0])[0], jy: (jitter[r.k] || [0,0])[1]};
  });
}
function drawMap(rows){
  const cv = document.getElementById('qm-canvas');
  if (!cv) return;
  const wrap = cv.parentElement;
  const W = Math.max(300, Math.floor((wrap.clientWidth || 760) - 2));
  const H = window.innerWidth <= 720 ? 380 : (window.innerWidth <= 960 ? 420 : 500);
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
  const padL = W < 480 ? 42 : 54;
  const padR = 16;
  const padT = 20;
  const padB = W < 480 ? 34 : 42;
  const x0 = padL, x1 = W - padR, y0 = padT, y1 = H - padB;
  const X = function(v){ return x0 + (x1 - x0) * Math.max(0, Math.min(100, v)) / 100; };
  const Y = function(v){ return y1 - (y1 - y0) * Math.max(0, Math.min(100, v)) / 100; };
  MAP = {x0, x1, y0, y1, W, H, X, Y, surface, dark};
  // quadrant backgrounds
  const xm = X(THRESH), ym = Y(THRESH);
  ctx.fillStyle = dark ? 'rgba(22,163,74,.13)' : 'rgba(22,163,74,.075)';
  ctx.fillRect(xm, y0, x1 - xm, ym - y0);
  ctx.fillStyle = dark ? 'rgba(217,119,6,.12)' : 'rgba(217,119,6,.065)';
  ctx.fillRect(x0, y0, xm - x0, ym - y0);
  ctx.fillStyle = dark ? 'rgba(37,99,235,.11)' : 'rgba(37,99,235,.06)';
  ctx.fillRect(xm, ym, x1 - xm, y1 - ym);
  ctx.fillStyle = dark ? 'rgba(148,163,184,.09)' : 'rgba(148,163,184,.075)';
  ctx.fillRect(x0, ym, xm - x0, y1 - ym);
  // grid
  ctx.strokeStyle = line;
  ctx.globalAlpha = 0.7;
  ctx.lineWidth = 1;
  ctx.font = (W < 480 ? '10px' : '11px') + ' ui-monospace,SFMono-Regular,Menlo,monospace';
  ctx.fillStyle = muted;
  ctx.textAlign = 'right';
  ctx.textBaseline = 'middle';
  for (let g = 0; g <= 100; g += 20){
    const y = Y(g);
    ctx.beginPath(); ctx.moveTo(x0, y); ctx.lineTo(x1, y); ctx.stroke();
    ctx.fillText(g, x0 - 7, y);
  }
  ctx.textAlign = 'center';
  ctx.textBaseline = 'top';
  for (let g = 0; g <= 100; g += 20){
    const x = X(g);
    ctx.beginPath(); ctx.moveTo(x, y0); ctx.lineTo(x, y1); ctx.stroke();
    ctx.fillText(g, x, y1 + 7);
  }
  ctx.globalAlpha = 1;
  // threshold lines
  ctx.strokeStyle = dark ? 'rgba(203,213,225,.55)' : 'rgba(71,85,105,.55)';
  ctx.setLineDash([4, 4]);
  ctx.lineWidth = 1.2;
  ctx.beginPath(); ctx.moveTo(xm, y0); ctx.lineTo(xm, y1); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(x0, ym); ctx.lineTo(x1, ym); ctx.stroke();
  ctx.setLineDash([]);
  // axis labels
  ctx.fillStyle = muted;
  ctx.font = (W < 480 ? '10.5px' : '12px') + '-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'bottom';
  ctx.fillText('估值性价比得分  →  越右越有吸引力', (x0 + x1) / 2, H - 1);
  ctx.save();
  ctx.translate(12, (y0 + y1) / 2);
  ctx.rotate(-Math.PI / 2);
  ctx.textAlign = 'center';
  ctx.textBaseline = 'top';
  ctx.fillText('基本面质量得分  →  越上越优质', 0, 0);
  ctx.restore();
  // quadrant labels
  const labels = [
    ['gold', x1 - 8, y0 + 6, 'right', 'top'],
    ['expensive', x0 + 8, y0 + 6, 'left', 'top'],
    ['cheap', x1 - 8, y1 - 6, 'right', 'bottom'],
    ['avoid', x0 + 8, y1 - 6, 'left', 'bottom']
  ];
  ctx.font = (W < 480 ? '10.5px' : '12px') + ' -apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif';
  labels.forEach(function(item){
    const q = item[0], qm = QUADS[q];
    ctx.textAlign = item[3];
    ctx.textBaseline = item[4];
    ctx.fillStyle = qm.color;
    ctx.globalAlpha = 0.95;
    ctx.fillText(qm.label, item[1], item[2]);
  });
  ctx.globalAlpha = 1;
  // points
  const pts = computePts(rows);
  pts.forEach(function(p){
    const r = p.row;
    const q = quadOf(r.v, r.f) || 'avoid';
    const qm = QUADS[q];
    const rad = Math.max(5, Math.min(13, 5.5 + (Number(r.o) || 50) * 0.07));
    p.x = X(Number(r.v)) + p.jx;
    p.y = Y(Number(r.f)) + p.jy;
    p.r = rad;
    p.color = qm.color;
    p.quad = q;
  });
  // draw low overall first, high later
  const ordered = pts.slice().sort(function(a, b){ return Number(a.row.o || 0) - Number(b.row.o || 0); });
  ordered.forEach(function(p){
    ctx.beginPath();
    ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
    ctx.fillStyle = p.color;
    ctx.globalAlpha = 0.80;
    ctx.fill();
    ctx.globalAlpha = 1;
    ctx.lineWidth = 1.4;
    ctx.strokeStyle = surface;
    ctx.stroke();
  });
  // selection / hover rings
  const focusedKey = state.selected || (state.hover >= 0 && PTS[state.hover] ? PTS[state.hover].row.k : null);
  PTS = pts;
  pts.forEach(function(p){
    if (p.row.k !== focusedKey) return;
    ctx.beginPath();
    ctx.arc(p.x, p.y, p.r + 4, 0, Math.PI * 2);
    ctx.strokeStyle = p.color;
    ctx.lineWidth = 2.2;
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
    ctx.fillStyle = p.color;
    ctx.globalAlpha = 0.95;
    ctx.fill();
    ctx.globalAlpha = 1;
    ctx.lineWidth = 1.6;
    ctx.strokeStyle = surface;
    ctx.stroke();
  });
  // labels: selected + top 8 by overall (or all if checkbox)
  const labelSet = new Set();
  if (focusedKey) labelSet.add(focusedKey);
  if (state.showLabels) pts.forEach(function(p){ labelSet.add(p.row.k); });
  else {
    pts.slice().sort(function(a, b){ return Number(b.row.o || 0) - Number(a.row.o || 0); }).slice(0, 8).forEach(function(p){ labelSet.add(p.row.k); });
  }
  ctx.font = (W < 480 ? '10px' : '11px') + ' -apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif';
  ctx.textAlign = 'left';
  ctx.textBaseline = 'middle';
  pts.forEach(function(p){
    if (!labelSet.has(p.row.k)) return;
    const txt = p.row.n;
    const tw = ctx.measureText(txt).width;
    let lx = p.x + p.r + 4;
    let ly = p.y - 1;
    if (lx + tw > x1 - 2){ lx = p.x - p.r - 4 - tw; }
    if (ly < y0 + 10) ly = p.y + p.r + 9;
    ctx.lineWidth = 3;
    ctx.strokeStyle = surface;
    ctx.strokeText(txt, lx, ly);
    ctx.fillStyle = ink;
    ctx.fillText(txt, lx, ly);
  });
  cv._pts = pts;
  cv._rows = rows;
}
function updateCount(rows){
  const el = document.getElementById('qm-cnt');
  if (!el) return;
  const base = baseRows();
  el.innerHTML = '当前显示 <b>' + rows.length + '</b> / 筛选后 ' + base.length + ' 只（全池 ' + ROWS.length + '）';
  const sum = document.getElementById('qm-list-sum');
  if (sum) sum.textContent = '（' + rows.length + ' 只）';
}
function renderAll(){
  const base = baseRows();
  updateStats(base);
  const rows = state.quad ? base.filter(function(r){ return quadOf(r.v, r.f) === state.quad; }) : base;
  if (state.selected && !rows.some(function(r){ return r.k === state.selected; })){
    state.selected = rows.length ? sortRows(rows)[0].k : null;
  }
  if (!state.selected && rows.length){ state.selected = sortRows(rows)[0].k; }
  const selRow = state.selected ? ROWS.find(function(r){ return r.k === state.selected; }) : null;
  state.hover = -1;
  updateDetail(selRow);
  updateCount(rows);
  drawMap(rows);
  renderTable(rows);
}
function pickPoint(ev){
  const cv = document.getElementById('qm-canvas');
  const pts = cv && cv._pts ? cv._pts : [];
  const rect = cv.getBoundingClientRect();
  const mx = ev.clientX - rect.left;
  const my = ev.clientY - rect.top;
  let best = -1, bestD = 1e9;
  pts.forEach(function(p, i){
    const dx = p.x - mx, dy = p.y - my;
    const d = Math.sqrt(dx * dx + dy * dy);
    const lim = Math.max(11, p.r + 5);
    if (d < lim && d < bestD){ bestD = d; best = i; }
  });
  return best;
}
function bindCanvas(){
  const cv = document.getElementById('qm-canvas');
  const tip = document.getElementById('qm-tip');
  if (!cv || !tip) return;
  cv.addEventListener('mousemove', function(ev){
    const idx = pickPoint(ev);
    state.hover = idx;
    if (idx >= 0 && PTS[idx]){
      const p = PTS[idx], r = p.row;
      tip.style.display = 'block';
      tip.innerHTML = '<b>' + esc(r.n) + '</b> <span style="opacity:.75">' + esc(r.sy) + ' · ' + esc(r.m) + '股</span><br>' +
        '质量分 <b>' + f1(r.f) + '</b> · 估值分 <b>' + f1(r.v) + '</b> · 综合 <b>' + f1(r.o) + '</b><br>' +
        'PE ' + f1(r.pe) + ' · ROE ' + (r.roe === null || r.roe === undefined ? '—' : f1(r.roe) + '%') + ' · 股息 ' + (r.dy === null || r.dy === undefined ? '—' : f2(r.dy) + '%') + '<br>' +
        '<span style="color:' + p.color + ';font-weight:700;">' + esc((QUADS[p.quad] || {}).label || '') + '</span> · 点击看详情';
      const wrapRect = cv.parentElement.getBoundingClientRect();
      let tx = ev.clientX - wrapRect.left + 12;
      let ty = ev.clientY - wrapRect.top + 12;
      if (tx + 230 > wrapRect.width) tx = ev.clientX - wrapRect.left - 235;
      if (ty + 96 > wrapRect.height) ty = ev.clientY - wrapRect.top - 100;
      tip.style.left = Math.max(4, tx) + 'px';
      tip.style.top = Math.max(4, ty) + 'px';
      updateDetail(r);
      cv.style.cursor = 'pointer';
    } else {
      tip.style.display = 'none';
      cv.style.cursor = 'crosshair';
      const sr = state.selected ? ROWS.find(function(r){ return r.k === state.selected; }) : null;
      updateDetail(sr);
    }
  });
  cv.addEventListener('mouseleave', function(){
    tip.style.display = 'none';
    state.hover = -1;
    const sr = state.selected ? ROWS.find(function(r){ return r.k === state.selected; }) : null;
    updateDetail(sr);
    drawMap(cv._rows || []);
  });
  cv.addEventListener('click', function(ev){
    const idx = pickPoint(ev);
    if (idx >= 0 && PTS[idx]){
      state.selected = PTS[idx].row.k;
      updateDetail(PTS[idx].row);
      renderTable(cv._rows || []);
      drawMap(cv._rows || []);
    }
  });
  // touch/click tooltip for mobile
  cv.addEventListener('touchstart', function(ev){
    if (!ev.touches || !ev.touches[0]) return;
    const t = ev.touches[0];
    const idx = pickPoint({clientX:t.clientX, clientY:t.clientY});
    if (idx >= 0 && PTS[idx]){
      const p = PTS[idx], r = p.row;
      state.selected = r.k;
      updateDetail(r);
      renderTable(cv._rows || []);
      drawMap(cv._rows || []);
      const wrapRect = cv.parentElement.getBoundingClientRect();
      tip.style.display = 'block';
      tip.innerHTML = '<b>' + esc(r.n) + '</b> · 质量 ' + f1(r.f) + ' / 估值 ' + f1(r.v);
      tip.style.left = Math.max(4, Math.min(wrapRect.width - 210, p.x - 40)) + 'px';
      tip.style.top = Math.max(4, p.y - 42) + 'px';
    }
  }, {passive:true});
}
function init(){
  const q = document.getElementById('qm-search');
  const mk = document.getElementById('qm-market');
  const sec = document.getElementById('qm-sector');
  const sort = document.getElementById('qm-sort');
  const labels = document.getElementById('qm-labels');
  const reset = document.getElementById('qm-reset');
  if (q) q.addEventListener('input', function(){ state.q = q.value; renderAll(); });
  if (mk) mk.addEventListener('change', function(){ state.market = mk.value; renderAll(); });
  if (sec) sec.addEventListener('change', function(){ state.sector = sec.value; renderAll(); });
  if (sort) sort.addEventListener('change', function(){ state.sort = sort.value; renderAll(); });
  if (labels) labels.addEventListener('change', function(){ state.showLabels = labels.checked; renderAll(); });
  if (reset) reset.addEventListener('click', function(){
    state.q = ''; state.market = 'ALL'; state.sector = 'ALL'; state.quad = ''; state.showLabels = false; state.selected = null;
    if (q) q.value = ''; if (mk) mk.value = 'ALL'; if (sec) sec.value = 'ALL'; if (labels) labels.checked = false;
    renderAll();
  });
  document.querySelectorAll('.qm-kpi[data-quad]').forEach(function(card){
    card.addEventListener('click', function(){
      const qid = card.getAttribute('data-quad');
      state.quad = state.quad === qid ? '' : qid;
      renderAll();
      const wrap = document.querySelector('.qm-chart-card');
      if (wrap && window.innerWidth <= 720) wrap.scrollIntoView({behavior:'smooth', block:'start'});
    });
  });
  const tbody = document.getElementById('qm-tbody');
  if (tbody) tbody.addEventListener('click', function(e){
    const a = e.target.closest ? e.target.closest('a') : null;
    if (a) e.stopPropagation();
  });
  bindCanvas();
  let rt = null;
  window.addEventListener('resize', function(){
    clearTimeout(rt);
    rt = setTimeout(function(){ if (cvRows()) drawMap(cvRows()); }, 120);
  });
  function cvRows(){
    const base = baseRows();
    return state.quad ? base.filter(function(r){ return quadOf(r.v, r.f) === state.quad; }) : base;
  }
  if (window.matchMedia){
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    if (mq.addEventListener) mq.addEventListener('change', function(){ drawMap(cvRows()); });
  }
  renderAll();
}
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
else init();
"""


def _quad_of(val: Any, fund: Any) -> str:
    try:
        v = float(val)
        f = float(fund)
    except (TypeError, ValueError):
        return ""
    if v >= 55 and f >= 55:
        return "gold"
    if f >= 55:
        return "expensive"
    if v >= 55:
        return "cheap"
    return "avoid"


def _compact_stock(s: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "k": str(s.get("key") or s.get("symbol") or ""),
        "n": str(s.get("name") or ""),
        "sy": str(s.get("symbol") or ""),
        "m": str(s.get("market") or ""),
        "sec": str(s.get("sector_name") or ""),
        "ind": str(s.get("industry") or ""),
        "v": s.get("val_score"),
        "f": s.get("fund_score"),
        "o": s.get("overall_score"),
        "pe": s.get("pe_ttm"),
        "pb": s.get("pb"),
        "roe": s.get("roe_pct"),
        "dy": s.get("dividend_yield_pct"),
        "up": s.get("upside_pct"),
        "rt": s.get("rating") or "",
        "h": s.get("report_href") or "#",
        "px": s.get("price"),
        "chg": s.get("change_pct"),
    }


def render_valuation_map_page(stocks: List[Dict[str, Any]], updated_at: str = "") -> str:
    """生成独立的「质量×估值矩阵」页面。"""
    rows = [_compact_stock(s) for s in stocks]
    counts = {"gold": 0, "expensive": 0, "cheap": 0, "avoid": 0}
    for s in stocks:
        q = _quad_of(s.get("val_score"), s.get("fund_score"))
        if q:
            counts[q] += 1
    total = len(stocks)
    sectors = sorted({str(s.get("sector_name") or "") for s in stocks if s.get("sector_name")})
    sector_opts = "".join(f'<option value="{_esc(x)}">{_esc(x)}</option>' for x in sectors)
    meta = [
        ("gold", "黄金击球区", "质量高 + 估值有吸引力", "#16a34a"),
        ("expensive", "好公司偏贵", "公司优质，等更好价格", "#d97706"),
        ("cheap", "低估值待验证", "便宜，但先看质地排雷", "#2563eb"),
        ("avoid", "双低回避", "质量与估值都偏弱", "#94a3b8"),
    ]
    kpis = ""
    for qid, label, desc, color in meta:
        n = counts.get(qid, 0)
        pct_top = (n / total * 100) if total else 0
        kpis += (
            f'<button type="button" class="qm-kpi" data-quad="{qid}" style="--c:{color};">'
            f'<div class="k"><i></i>{_esc(label)}</div>'
            f'<div class="v">{n}<small>只 · {pct_top:.0f}%</small></div>'
            f'<div class="n">{_esc(desc)}</div></button>'
        )
    legend = "".join(
        f'<span><i style="--c:{color};"></i>{_esc(label)}</span>'
        for _, label, _, color in meta
    )
    body = f"""
{_header("index.html", "返回首页", "质量×估值矩阵")}
<style>{_EXTRA_CSS}</style>
<div class="qm-wrap">
  <h1 class="qm-h1">质量 × 估值全景矩阵</h1>
  <p class="qm-lead">
    横轴看<b>估值性价比</b>（越右越有吸引力），纵轴看<b>基本面质量</b>（越上越优质），气泡大小是综合评分。
    右上角是「好公司 + 好价格」的黄金击球区；数据来自 { _esc((updated_at or "最新研报快照")[:16]) } 的本地研报快照，仅作研究参考。
  </p>
  <div class="qm-kpis">{kpis}</div>
  <div class="qm-layout">
    <div class="qm-card qm-chart-card">
      <div class="qm-toolbar">
        <input id="qm-search" type="search" placeholder="搜索名称 / 代码 / 行业" autocomplete="off" />
        <select id="qm-market" aria-label="市场">
          <option value="ALL">全部市场</option>
          <option value="A">A股</option>
          <option value="HK">港股</option>
          <option value="US">美股</option>
        </select>
        <select id="qm-sector" aria-label="板块">
          <option value="ALL">全部板块</option>
          {sector_opts}
        </select>
        <label class="qm-check"><input id="qm-labels" type="checkbox" /> 显示全部名称</label>
        <button id="qm-reset" type="button">重置</button>
        <div class="qm-cnt" id="qm-cnt"></div>
      </div>
      <div class="qm-canvas-wrap">
        <canvas id="qm-canvas" aria-label="质量与估值矩阵"></canvas>
        <div class="qm-tip" id="qm-tip"></div>
      </div>
      <div class="qm-legend">
        {legend}
        <span class="qm-note">同分标的做了轻微散开避免完全重叠，准确分数以悬停/详情为准；阈值 55 分。</span>
      </div>
      <details class="qm-howto">
        <summary>这张图怎么读？</summary>
        <ul>
          <li><b>横轴：估值性价比分</b>，越高代表相对合理估值越有吸引力（越靠右越便宜）。</li>
          <li><b>纵轴：基本面质量分</b>，越高代表盈利质量、财务安全等综合质地越好（越靠上越优质）。</li>
          <li><b>气泡颜色：</b>绿=黄金击球区，橙=好公司偏贵，蓝=低估值待验证，灰=双低回避；点击上方象限卡片可只看该象限。</li>
          <li><b>注意：</b>矩阵只是把两个评分并排展示，不是收益预测；便宜不等于会涨，需结合研报里的风险与估值口径判断。</li>
        </ul>
      </details>
    </div>
    <aside class="qm-side">
      <div class="qm-card qm-detail" id="qm-detail">
        <div class="qm-detail-empty">悬停气泡查看摘要，点击气泡锁定详情；点击右侧按钮可直达个股研报。</div>
      </div>
      <div class="qm-card qm-hint">
        点击上方任意象限卡片可筛选；地图支持搜索、市场、板块联动。气泡最多默认标注综合分前 8 名，可勾选显示全部名称。
      </div>
    </aside>
  </div>
  <details class="qm-card qm-list-card">
    <summary>查看当前筛选名单 <span id="qm-list-sum" style="font-size:11px;font-weight:600;color:var(--muted);"></span></summary>
    <div class="qm-list-tools">
      <span style="font-size:11.5px;color:var(--muted);">排序</span>
      <select id="qm-sort" aria-label="排序">
        <option value="o">综合评分高到低</option>
        <option value="f">基本面质量分高到低</option>
        <option value="v">估值性价比分高到低</option>
        <option value="dy">股息率高到低</option>
        <option value="pe">PE 低到高</option>
      </select>
      <span style="font-size:11px;color:var(--muted);">仅展示当前筛选下的标的，点击行可锁定详情。</span>
    </div>
    <div class="qm-table-wrap">
      <table class="qm-t">
        <thead><tr>
          <th class="r">#</th><th>股票</th><th>行业</th><th class="r">质量分</th><th class="r">估值分</th>
          <th class="r">综合分</th><th class="r">PE-TTM</th><th class="r">PB</th><th class="r">ROE</th>
          <th class="r">股息率</th><th class="r">估值空间</th><th>象限</th>
        </tr></thead>
        <tbody id="qm-tbody"></tbody>
      </table>
    </div>
  </details>
</div>
<script>
{_JS.replace("__ROWS__", json.dumps(rows, ensure_ascii=False))}
</script>
"""
    return _page("质量×估值矩阵 · AlphaScope", body)