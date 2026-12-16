"""筛选器页：横截面多条件筛选 + 池内因子分位排名。

借鉴：
    - qlib 的 factor rank 思路：单个数值没有意义，同一时点池内的分位数才有意义，
      所以每个数值列都给出「在全部标的里排第几百分位」；
    - OpenBB 的 screener：先给一组预设，再允许逐项微调，不让用户从空白表单开始；
    - go-stock 的盯盘清单：把「今天该看哪几只」做成可一键切换的条件集合。

数据内联进页面，不依赖 fetch()，因此本地双击打开也能用（file:// 下 fetch 会被 CORS 拦掉）。
"""

from __future__ import annotations

import html
import json
from typing import Any, Dict, List

from .market_buckets import a_board_key
from .sector_site import _header, _page

_FIELDS = [
    "symbol", "name", "market", "a_board", "sector_name", "price", "change_pct", "overall_score", "rating",
    "h_short", "h_mid", "h_long", "g_short", "g_mid", "g_long",
    "pe_ttm", "pb", "dividend_yield_pct", "roe_pct", "profit_yoy_pct", "market_cap_yi",
    "rsi14", "boll_pos_pct", "bias20_pct", "volume_ratio_5d", "tech_signal", "trend_status",
    "risk_level", "red_flags_cnt", "pledge_ratio_pct", "action_label", "upside_pct", "report_href",
    "lhb_times_15d", "lhb_net_buy_yi", "lhb_last_date",
]

_JS = r"""
const DATA = __DATA__;
const fields = __FIELDS__;

// 分位数：0 表示最小，100 表示最大；needsReverse 用于「越小越好」的指标（PE/PB/回撤类）
function buildRank(key, reverse){
  const vals = DATA.map(r=>r[key]).filter(v=>v!==null && v!==undefined && v!=="" && !isNaN(v)).map(Number).sort((a,b)=>a-b);
  if(!vals.length) return ()=>null;
  return (v)=>{
    if(v===null||v===undefined||v===""||isNaN(v)) return null;
    const x=Number(v);
    let lo=0, hi=vals.length;
    while(lo<hi){ const mid=(lo+hi)>>1; if(vals[mid]<x) lo=mid+1; else hi=mid; }
    let cnt=lo; // 小于 x 的数量
    const pct = vals.length<2 ? 50 : Math.round(cnt/(vals.length-1)*100);
    return reverse ? 100-pct : pct;
  };
}
const rankPE = buildRank('pe_ttm', true);
const rankScore = buildRank('overall_score', false);
const rankDiv = buildRank('dividend_yield_pct', false);
const rankRoe = buildRank('roe_pct', false);

const PRESETS = {
  all:      {name:'全部标的', fn:()=>true},
  value:    {name:'深度价值', fn:r=>num(r.pe_ttm)>0 && num(r.pe_ttm)<=15 && num(r.pb)>0 && num(r.pb)<=1.5 && num(r.roe_pct)>=8},
  dividend: {name:'高股息',   fn:r=>num(r.dividend_yield_pct)>=4},
  breakout: {name:'强势突破', fn:r=>num(r.overall_score)>=60 && /金叉|多头|突破/.test((r.tech_signal||'')+(r.trend_status||'')) && num(r.boll_pos_pct)>=70},
  bottom:   {name:'低位企稳', fn:r=>num(r.bias20_pct)<=-5 && num(r.rsi14)>0 && num(r.rsi14)<=40},
  volume:   {name:'放量异动', fn:r=>num(r.volume_ratio_5d)>=2},
  warn:     {name:'风险警示', fn:r=>num(r.red_flags_cnt)>0 || /高|极高/.test(r.risk_level||'') || num(r.pledge_ratio_pct)>=30},
  lhb:      {name:'龙虎榜异动', fn:r=>num(r.lhb_times_15d)>=1},
  hs_a:     {name:'短线A档',   fn:r=>(r.g_short||'')==='A'},
  h_div:    {name:'长线高−短线低', fn:r=>num(r.h_long)>=64 && num(r.h_short)>0 && num(r.h_short)<45},
  h_all:    {name:'三视角共振', fn:r=>num(r.h_short)>=58 && num(r.h_mid)>=58 && num(r.h_long)>=64},
};

function num(v){ const x=parseFloat(v); return isNaN(x)?0:x; }
function fmt(v,d){ if(v===null||v===undefined||v==='') return '—'; const x=parseFloat(v); return isNaN(x)?String(v):x.toFixed(d); }
function pct(v,d){ if(v===null||v===undefined||v==='') return '—'; const x=parseFloat(v); return isNaN(x)?'—':x.toFixed(d)+'%'; }

let state = {preset:'all', market:'', sector:'', sort:'overall_score', dir:-1, q:''};

function aBoardOf(sym){
  const x = String(sym || '');
  if (x.startsWith('688') || x.startsWith('689')) return 'star';
  if (x.startsWith('300') || x.startsWith('301') || x.startsWith('302')) return 'chinext';
  if (x.startsWith('8') || x.startsWith('4') || x.startsWith('92')) return 'bse';
  if (x.startsWith('60')) return 'sh_main';
  if (x.startsWith('00')) return 'sz_main';
  return 'sz_main';
}
function matchABoard(board, sel){
  const b = board || '';
  if (!sel || sel === 'ALL') return true;
  if (sel === 'sh') return b === 'sh_main' || b === 'star';
  if (sel === 'sz') return b === 'sz_main' || b === 'chinext';
  return b === sel;
}
const AB_LABELS = {sh_main:'沪市主板', sz_main:'深市主板', star:'科创板', chinext:'创业板', bse:'北交所'};

function rowHtml(r){
  const peP = rankPE(r.pe_ttm), scoreP = rankScore(r.overall_score), divP = rankDiv(r.dividend_yield_pct), roeP = rankRoe(r.roe_pct);
  const bar = (p)=> p===null ? '<span class="muted">—</span>' :
    `<span class="rank"><span class="rank-track"><span class="rank-fill" style="width:${Math.max(2,Math.min(100,p))}%"></span></span><span class="rank-v">${p}</span></span>`;
  const chg = num(r.change_pct);
  const chgCls = chg>0?'up':(chg<0?'down':'muted');
  const href = r.report_href ? `${r.report_href}` : '#';
  return `<tr>
    <td><a href="${href}">${r.name||''}</a><div class="sub num">${r.symbol||''} · ${r.market==='A' ? 'A股·' + (AB_LABELS[r.a_board || aBoardOf(r.symbol)] || '') : (r.market||'') + '股'}</div></td>
    <td class="sub">${r.sector_name||'—'}</td>
    <td class="num">${fmt(r.price,2)}</td>
    <td class="num ${chgCls}">${pct(r.change_pct,2)}</td>
    <td class="num" style="font-weight:800;">${fmt(r.overall_score,1)}</td>
    <td>${bar(scoreP)}</td>
    <td class="num" style="font-weight:700;">${fmt(r.h_short,1)}<div class="sub">${r.g_short||''}</div></td>
    <td class="num" style="font-weight:700;">${fmt(r.h_mid,1)}<div class="sub">${r.g_mid||''}</div></td>
    <td class="num" style="font-weight:700;">${fmt(r.h_long,1)}<div class="sub">${r.g_long||''}</div></td>
    <td class="num">${fmt(r.pe_ttm,1)}</td>
    <td>${bar(peP)}</td>
    <td class="num">${fmt(r.pb,2)}</td>
    <td class="num">${pct(r.dividend_yield_pct,2)}</td>
    <td>${bar(divP)}</td>
    <td class="num">${pct(r.roe_pct,1)}</td>
    <td>${bar(roeP)}</td>
    <td class="sub">${r.tech_signal||r.trend_status||'—'}</td>
    <td class="sub">${r.risk_level||'—'}</td>
    <td class="sub">${num(r.lhb_times_15d)>0 ? `${r.lhb_times_15d}次·${parseFloat(r.lhb_net_buy_yi)>0?'净买':'净卖'}` : '—'}</td>
    <td class="sub" style="max-width:200px;white-space:normal;">${r.action_label||''}</td>
  </tr>`;
}

function render(){
  const preset = PRESETS[state.preset] || PRESETS.all;
  let rows = DATA.filter(preset.fn);
  if(state.market) {
    if (state.market.startsWith('A:')) {
      const ab = state.market.slice(2);
      rows = rows.filter(r=>r.market==='A' && matchABoard(r.a_board || aBoardOf(r.symbol), ab));
    } else {
      rows = rows.filter(r=>r.market===state.market);
    }
  }
  if(state.sector) rows = rows.filter(r=>r.sector_name===state.sector);
  if(state.q){ const q=state.q.toLowerCase(); rows = rows.filter(r=>((r.name||'')+(r.symbol||'')).toLowerCase().includes(q)); }
  const key=state.sort, dir=state.dir;
  rows.sort((a,b)=>{
    const av=a[key], bv=b[key];
    const an=parseFloat(av), bn=parseFloat(bv);
    const aok=!isNaN(an), bok=!isNaN(bn);
    if(aok&&bok) return (an-bn)*dir;
    if(aok) return -1;
    if(bok) return 1;
    return String(av||'').localeCompare(String(bv||''))*dir;
  });
  document.getElementById('tbody').innerHTML = rows.map(rowHtml).join('') || '<tr><td colspan="20" class="empty">当前条件下没有匹配的标的。</td></tr>';
  document.getElementById('count').textContent = rows.length;
  document.getElementById('total').textContent = DATA.length;
  document.getElementById('presetName').textContent = preset.name;
}

function init(){
  const c = {ALL: DATA.length, A:0, HK:0, US:0, sh:0, sz:0, sh_main:0, sz_main:0, star:0, chinext:0, bse:0};
  DATA.forEach(r=>{
    if(r.market === 'A') c.A += 1;
    else if(r.market === 'HK') c.HK += 1;
    else if(r.market === 'US') c.US += 1;
  });
  DATA.filter(r=>r.market==='A').forEach(r=>{
    const b = r.a_board || aBoardOf(r.symbol);
    c[b] = (c[b]||0) + 1;
    if(b==='sh_main'||b==='star') c.sh += 1;
    if(b==='sz_main'||b==='chinext') c.sz += 1;
  });
  const mkOpts = ['<option value="">全部市场 (' + c.ALL + ')</option>'];
  if (c.A) {
    mkOpts.push('<option value="A">A股 · 全部 (' + c.A + ')</option>');
    mkOpts.push('<option value="A:sh">A股 · 沪市 (' + c.sh + ')</option>');
    mkOpts.push('<option value="A:sz">A股 · 深市 (' + c.sz + ')</option>');
    mkOpts.push('<option value="A:sh_main">A股 · 沪市主板 (' + c.sh_main + ')</option>');
    mkOpts.push('<option value="A:sz_main">A股 · 深市主板 (' + c.sz_main + ')</option>');
    mkOpts.push('<option value="A:star">A股 · 科创板 (' + c.star + ')</option>');
    mkOpts.push('<option value="A:chinext">A股 · 创业板 (' + c.chinext + ')</option>');
    if (c.bse) mkOpts.push('<option value="A:bse">A股 · 北交所 (' + c.bse + ')</option>');
  }
  if (c.HK) mkOpts.push('<option value="HK">港股 (' + c.HK + ')</option>');
  if (c.US) mkOpts.push('<option value="US">美股 (' + c.US + ')</option>');
  const sectors = [...new Set(DATA.map(r=>r.sector_name).filter(Boolean))].sort();
  document.getElementById('market').innerHTML = mkOpts.join('');
  document.getElementById('sector').innerHTML = '<option value="">全部板块</option>' + sectors.map(s=>`<option value="${s}">${s}</option>`).join('');
  document.getElementById('presets').innerHTML = Object.entries(PRESETS).map(([k,v])=>
    `<button class="pbtn${k===state.preset?' on':''}" data-k="${k}">${v.name}</button>`).join('');
  document.querySelectorAll('.pbtn').forEach(b=>b.onclick=()=>{
    state.preset=b.dataset.k;
    document.querySelectorAll('.pbtn').forEach(x=>x.classList.toggle('on', x===b));
    render();
  });
  document.getElementById('market').onchange = e=>{ state.market=e.target.value; render(); };
  document.getElementById('sector').onchange = e=>{ state.sector=e.target.value; render(); };
  document.getElementById('q').oninput = e=>{ state.q=e.target.value.trim(); render(); };
  document.querySelectorAll('th[data-sort]').forEach(th=>th.onclick=()=>{
    const k=th.dataset.sort;
    if(state.sort===k){ state.dir=-state.dir; } else { state.sort=k; state.dir=-1; }
    render();
  });
  render();
}
document.addEventListener('DOMContentLoaded', init);
"""

_EXTRA_CSS = """
.pbtn{border:1px solid var(--line);background:var(--surface);color:var(--ink-2);border-radius:999px;
  padding:6px 13px;font-size:12px;font-weight:700;cursor:pointer;transition:.15s;}
.pbtn:hover{border-color:var(--brand);color:var(--brand);}
.pbtn.on{background:var(--brand);border-color:var(--brand);color:#fff;}
.filter-row{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:12px;}
.filter-row select,.filter-row input{border:1px solid var(--line);background:var(--surface);color:var(--ink);
  border-radius:9px;padding:7px 10px;font-size:12.5px;font-family:inherit;}
.rank{display:inline-flex;align-items:center;gap:6px;min-width:74px;}
.rank-track{flex:1;height:6px;background:var(--surface-2);border-radius:4px;overflow:hidden;}
.rank-fill{display:block;height:100%;background:var(--brand);border-radius:4px;}
.rank-v{font-size:10.5px;color:var(--muted);width:22px;text-align:right;}
th[data-sort]{cursor:pointer;user-select:none;}
th[data-sort]:hover{color:var(--brand);}
"""


def render_screener_page(stocks: List[Dict[str, Any]], updated_at: str) -> str:
    rows = []
    for s in stocks or []:
        row = {k: s.get(k) for k in _FIELDS}
        if row.get("market") == "A" and not row.get("a_board"):
            row["a_board"] = a_board_key("A", str(row.get("symbol") or ""))
        for hk, sk in (("short", "h_short"), ("mid", "h_mid"), ("long", "h_long")):
            h = s.get(sk) or {}
            row[sk] = h.get("score")
            row[f"g_{hk}"] = h.get("grade")
        rows.append(row)
    payload = json.dumps(rows, ensure_ascii=False)
    js = _JS.replace("__DATA__", payload).replace("__FIELDS__", json.dumps(_FIELDS))

    hero = f"""<section class="hero" style="--sector-color:#7c3aed;">
  <div class="hero-top">
    <div style="min-width:0;">
      <h1 class="hero-title">筛选器</h1>
      <div class="hero-tag">先给一组预设，再逐项微调。每个数值后面那条横条是它在全部标的里的分位，不是绝对好坏。</div>
    </div>
  </div>
  <div class="stat-row" style="grid-template-columns:repeat(3,1fr);">
    <div class="stat"><div class="stat-k">当前命中</div><div class="stat-v num"><span id="count">0</span></div></div>
    <div class="stat"><div class="stat-k">池内总数</div><div class="stat-v num"><span id="total">0</span></div></div>
    <div class="stat"><div class="stat-k">当前预设</div><div class="stat-v" style="font-size:17px;" id="presetName">—</div></div>
  </div>
</section>"""

    body = _header("index.html", "返回工作台", "筛选器") + f"""
<style>{_EXTRA_CSS}</style>
{hero}
<main class="wrap">
<section class="sec">
  <div class="sec-head"><span class="sec-dot" style="background:#7c3aed;"></span><h2 class="sec-title">预设与条件</h2>
  <span class="sec-note">数据更新于 {html.escape(updated_at)}</span></div>
  <div class="filter-row" id="presets"></div>
  <div class="filter-row">
    <select id="market"></select>
    <select id="sector"></select>
    <input id="q" placeholder="按名称或代码搜索" style="min-width:200px;" />
  </div>
  <div class="tbl-wrap"><table>
    <thead><tr>
      <th>标的</th><th>板块</th>
      <th data-sort="price">现价</th><th data-sort="change_pct">涨跌</th>
      <th data-sort="overall_score">综合分</th><th>分位</th>
      <th data-sort="h_short">短线</th><th data-sort="h_mid">中线</th><th data-sort="h_long">长线</th>
      <th data-sort="pe_ttm">PE</th><th>PE 分位</th>
      <th data-sort="pb">PB</th>
      <th data-sort="dividend_yield_pct">股息率</th><th>股息分位</th>
      <th data-sort="roe_pct">ROE</th><th>ROE 分位</th>
      <th>技术信号</th><th>风险</th><th>龙虎榜15日</th><th>操作建议</th>
    </tr></thead>
    <tbody id="tbody"></tbody>
  </table></div>
  <div class="assume">· 分位条：PE 分位已做反向处理，**越高表示相对池内越便宜**；综合分/股息率/ROE 分位越高表示越靠前<br />
· 预设条件是规则化的快速切面，不是买入信号；点表头可切排序，再次点击切换升降序<br />
· 页面数据内联自本次构建的研报快照，本地双击打开也能用，不需要联网</div>
</section>
</main>
<script>{js}</script>"""
    return _page("筛选器 · AlphaScope", body)