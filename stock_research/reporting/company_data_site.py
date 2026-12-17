"""全市场 A 股公司资料库页面（docs/company_data.html）生成器。

页面运行时只加载静态 JSON：
- data/companies/index.json（全市场精简索引，支持搜索/筛选）
- data/companies/quality.json（覆盖率、更新时间、近期错误）
- data/companies/shards/shard_XXXX.json（按 100 家一组的详情分片，点击公司时按需加载）

新增模块会在详情弹窗的“其他模块”中自动展示，不需要改前端。
"""

from __future__ import annotations

from pathlib import Path

HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>全市场公司资料库 · AlphaScope</title>
<style>
:root{--ink:#0f172a;--muted:#64748b;--line:#e6eaf2;--bg:#f6f8fc;--card:#fff;--teal:#0f766e;--up:#b91c1c;--down:#15803d;}
*{box-sizing:border-box;}
body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;line-height:1.6;}
a{color:#1d4ed8;text-decoration:none;}
a:hover{text-decoration:underline;}
.topbar{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;padding:12px 20px;background:#0f172a;color:#e2e8f0;font-size:13px;}
.topbar a{color:#cbd5e1;font-weight:700;}
.topbar a:hover{color:#fff;text-decoration:none;}
.wrap{max-width:1280px;margin:0 auto;padding:18px 16px 44px;}
.hero{background:linear-gradient(120deg,#0f766e 0%,#0f172a 72%);color:#fff;border-radius:18px;padding:22px 24px;box-shadow:0 8px 26px rgba(15,23,42,.16);}
.hero h1{margin:0 0 6px;font-size:22px;letter-spacing:.2px;}
.hero .sub{color:#cbd5e1;font-size:12.5px;}
.badge{display:inline-block;background:rgba(255,255,255,.14);border:1px solid rgba(255,255,255,.24);padding:2px 9px;border-radius:999px;font-size:11px;margin-left:8px;vertical-align:middle;}
.notice{margin:12px 0 0;padding:11px 14px;border-radius:12px;background:#fff7ed;border:1px solid #fed7aa;color:#7c2d12;font-size:12.5px;line-height:1.75;}
.notice b{color:#9a3412;}
.kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:14px 0;}
@media(max-width:760px){.kpis{grid-template-columns:repeat(2,minmax(0,1fr));}}
@media(max-width:620px){
  .wrap{padding:12px 10px 36px;overflow:hidden;}
  .topbar{padding:10px 12px;font-size:12px;}
  .hero{padding:16px;border-radius:14px;}
  .hero h1{font-size:19px;}
  .panel{padding:12px 10px;}
  .toolbar input[type=search]{min-width:0;flex:1 1 100%;}
  .toolbar select{flex:1 1 calc(50% - 4px);max-width:none;min-width:0;}
  .count{margin-left:0;}
  .table-wrap{max-width:100%;}
  .modal-card{width:96vw;max-height:90vh;padding:16px 14px;}
}
.kpi{background:#fff;border:1px solid var(--line);border-radius:14px;padding:12px 14px;box-shadow:0 1px 2px rgba(15,23,42,.03);}
.kpi .k{font-size:11px;color:var(--muted);font-weight:700;}
.kpi .v{font-size:21px;font-weight:800;margin-top:2px;color:var(--ink);font-variant-numeric:tabular-nums;}
.kpi .s{font-size:11px;color:#94a3b8;margin-top:2px;}
.panel{background:#fff;border:1px solid var(--line);border-radius:16px;padding:14px 16px;box-shadow:0 1px 2px rgba(15,23,42,.03);}
.toolbar{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:10px;}
.toolbar input[type=search]{flex:1;min-width:230px;border:1px solid #dbe3ee;border-radius:10px;padding:8px 12px;font-size:13px;outline:none;}
.toolbar input[type=search]:focus{border-color:#14b8a6;box-shadow:0 0 0 3px rgba(20,184,166,.12);}
.toolbar select{border:1px solid #dbe3ee;border-radius:10px;padding:8px 10px;font-size:13px;background:#fff;max-width:240px;}
.tabs{display:flex;gap:6px;flex-wrap:wrap;margin:2px 0 10px;}
.tab-btn{border:1px solid var(--line);background:#fff;color:#475569;border-radius:999px;padding:5px 12px;font-size:12px;font-weight:700;cursor:pointer;}
.tab-btn.on{background:var(--teal);border-color:var(--teal);color:#fff;}
.check{display:inline-flex;align-items:center;gap:4px;font-size:12px;color:#475569;white-space:nowrap;cursor:pointer;}
.count{font-size:12px;color:var(--muted);margin-left:auto;white-space:nowrap;}
.table-wrap{overflow:auto;max-height:66vh;border:1px solid #e8edf5;border-radius:12px;}
table{width:100%;border-collapse:collapse;font-size:12.5px;min-width:980px;}
th,td{padding:8px 9px;border-bottom:1px solid #eef2f8;text-align:left;white-space:nowrap;}
th{color:#64748b;font-size:11px;font-weight:700;background:#f8fafc;position:sticky;top:0;z-index:2;cursor:pointer;user-select:none;}
tbody tr{cursor:pointer;}
tbody tr:hover{background:#f0fdfa;}
.name-cell{font-weight:800;color:#0f172a;}
.sub{font-size:11px;color:#94a3b8;font-weight:500;}
.r{text-align:right;font-variant-numeric:tabular-nums;}
.up{color:var(--up);font-weight:700;}
.down{color:var(--down);font-weight:700;}
.flat{color:#64748b;}
.tag{display:inline-block;border-radius:6px;padding:1px 6px;font-size:10.5px;font-weight:700;border:1px solid transparent;}
.tag-mk{background:#eff6ff;color:#1d4ed8;border-color:#bfdbfe;}
.tag-bd{background:#f5f3ff;color:#6d28d9;border-color:#ddd6fe;}
.tag-ind{background:#f1f5f9;color:#475569;border-color:#e2e8f0;}
.tag-ok{background:#ecfdf5;color:#047857;border-color:#a7f3d0;}
.tag-warn{background:#fffbeb;color:#b45309;border-color:#fde68a;}
.tag-err{background:#fef2f2;color:#b91c1c;border-color:#fecaca;}
.tag-rep{background:#ecfdf5;color:#047857;border-color:#a7f3d0;}
.more-btn{display:block;width:100%;margin-top:10px;border:1px dashed #cbd5e1;background:#f8fafc;color:#334155;border-radius:10px;padding:9px;font-size:13px;font-weight:700;cursor:pointer;}
.more-btn[hidden]{display:none;}
.empty{color:#94a3b8;text-align:center;padding:30px 10px;font-size:13px;}
.footer{margin-top:16px;font-size:11.5px;color:#94a3b8;line-height:1.8;text-align:center;}
/* modal */
.modal{position:fixed;inset:0;z-index:9999;display:flex;align-items:center;justify-content:center;padding:16px;}
.modal[hidden]{display:none;}
.modal-mask{position:absolute;inset:0;background:rgba(15,23,42,.58);}
.modal-card{position:relative;width:min(820px,96vw);max-height:90vh;overflow:auto;background:#fff;border-radius:16px;box-shadow:0 24px 70px rgba(15,23,42,.35);padding:16px 18px 20px;}
.modal-close{position:absolute;top:10px;right:12px;border:none;background:#f1f5f9;color:#475569;width:28px;height:28px;border-radius:50%;font-size:17px;cursor:pointer;line-height:28px;}
.modal-head{display:flex;align-items:baseline;gap:8px;flex-wrap:wrap;margin:0 28px 6px 0;}
.modal-head h2{margin:0;font-size:20px;}
.modal-price{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap;margin:4px 0 8px;}
.modal-price .big{font-size:28px;font-weight:800;font-variant-numeric:tabular-nums;}
.modal-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:7px;margin:8px 0 10px;}
@media(max-width:620px){.modal-grid{grid-template-columns:repeat(2,minmax(0,1fr));}.kv.wide{grid-template-columns:98px 1fr;}}
.modal-grid .cell{background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:6px 8px;}
.modal-grid .k{font-size:10.5px;color:#64748b;font-weight:700;}
.modal-grid .v{font-size:12.5px;font-weight:800;color:#0f172a;margin-top:1px;font-variant-numeric:tabular-nums;word-break:break-word;}
.modal h3{font-size:13.5px;margin:14px 0 6px;color:#0f172a;display:flex;align-items:center;gap:8px;flex-wrap:wrap;}
.modal h3 .ts{font-size:10.5px;font-weight:500;color:#94a3b8;}
.kv{display:grid;grid-template-columns:92px 1fr;gap:4px 10px;font-size:12.5px;}
.kv.wide{grid-template-columns:118px 1fr;}
.kv .k{color:#64748b;font-weight:700;}
.kv .v{color:#0f172a;white-space:pre-wrap;word-break:break-word;}
.concepts{display:flex;flex-wrap:wrap;gap:5px;margin-top:8px;}
.concept{background:#f0fdfa;border:1px solid #99f6e4;color:#0f766e;border-radius:999px;padding:1px 8px;font-size:11px;font-weight:700;}
.report{border:1px solid #e8edf5;border-radius:11px;padding:9px 11px;margin-bottom:7px;background:#fcfdff;}
.report .rt{font-size:11px;color:#64748b;margin-bottom:2px;display:flex;gap:6px;flex-wrap:wrap;align-items:center;}
.report h4{margin:0 0 3px;font-size:13px;line-height:1.5;}
.report h4 a{color:#0f172a;}
.report h4 a:hover{color:#1d4ed8;}
.report p{margin:0;font-size:11.5px;color:#64748b;line-height:1.7;white-space:pre-wrap;}
.rating{background:#fef2f2;color:#b91c1c;border:1px solid #fecaca;border-radius:5px;padding:0 5px;font-weight:700;font-size:10.5px;}
.action-row{display:flex;gap:8px;padding:6px 0;border-bottom:1px solid #eef2f8;font-size:12px;}
.action-row:last-child{border-bottom:none;}
.action-row .d{color:#64748b;font-weight:700;min-width:78px;}
pre.json{max-height:220px;overflow:auto;background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:8px;font-size:11px;white-space:pre-wrap;word-break:break-word;}
.loading{color:#94a3b8;font-size:12px;padding:14px 0;}
</style>
</head>
<body>
<div class="topbar">
  <div><a href="realtime_paper.html">← 盘中实时模拟盘</a> · <a href="ths_data.html">7×24 快讯 / 自选研报</a> · <a href="index.html">门户首页</a></div>
  <div id="gen-time">数据加载中…</div>
</div>
<div class="wrap">
  <div class="hero">
    <h1>全市场公司资料库 <span class="badge" id="coverage-badge">A 股全量</span></h1>
    <div class="sub" id="hero-sub">覆盖全部活跃 A 股 · 公司基本资料（F10）/ 亮点 / 概念 / 券商研报 / 分红记录 · 模块化增量自动更新</div>
  </div>
  <div class="notice" id="notice">
    <b>数据口径：</b>公司池、行业与实时行情来自同花顺全部 A 股实时表头；公司基本资料（全称、主营、经营范围、简介、实控人、上市日期、员工、联系方式等）来自东方财富 F10 全市场批量接口；同花顺短线亮点（概念/人气）来自 <code>thsdk</code> 免费只读接口，对未收录个股由 F10 资料自动补齐；研报与分红来自东方财富公开批量接口。免费接口偶发失败会保留旧数据并在下次自动重试，详情里会显示各模块更新时间与状态。
  </div>

  <div class="kpis">
    <div class="kpi"><div class="k">公司总数</div><div class="v" id="k-total">—</div><div class="s">当前活跃 A 股</div></div>
    <div class="kpi"><div class="k">公司概况覆盖</div><div class="v" id="k-profile">—</div><div class="s" id="k-profile-sub">东方财富 F10 全量 + 同花顺亮点</div></div>
    <div class="kpi"><div class="k">有研报覆盖</div><div class="v" id="k-reports">—</div><div class="s" id="k-reports-sub">最新券商研报</div></div>
    <div class="kpi"><div class="k">公司行动覆盖</div><div class="v" id="k-actions">—</div><div class="s">分红 / 送转 / 配股</div></div>
  </div>

  <div class="panel">
    <div class="tabs" id="market-tabs">
      <button type="button" class="tab-btn on" data-mk="all">全部</button>
      <button type="button" class="tab-btn" data-mk="SH">沪市</button>
      <button type="button" class="tab-btn" data-mk="SZ">深市</button>
      <button type="button" class="tab-btn" data-mk="BJ">北交所</button>
      <button type="button" class="tab-btn" data-mk="科创板">科创板</button>
      <button type="button" class="tab-btn" data-mk="创业板">创业板</button>
    </div>
    <div class="toolbar">
      <input type="search" id="q" placeholder="搜索代码、名称、拼音、行业…" autocomplete="off" />
      <select id="industry"><option value="">全部行业</option></select>
      <select id="sort">
        <option value="mcap">总市值从大到小</option>
        <option value="pctd">涨幅从高到低</option>
        <option value="pcta">跌幅从大到小</option>
        <option value="reports">研报数量从多到少</option>
        <option value="code">代码升序</option>
      </select>
      <label class="check"><input type="checkbox" id="only-reports" /> 仅有研报</label>
      <label class="check"><input type="checkbox" id="only-profile" /> 仅资料完整</label>
      <span class="count" id="result-count"></span>
    </div>
    <div class="table-wrap">
      <table>
        <thead><tr>
          <th>代码</th><th>名称</th><th>市场 / 板块</th><th>行业</th>
          <th class="r">最新价</th><th class="r">涨跌幅</th><th class="r">总市值</th>
          <th class="r">PE(TTM)</th><th class="r">研报</th><th>资料</th>
        </tr></thead>
        <tbody id="tbody"></tbody>
      </table>
    </div>
    <div class="empty" id="empty" hidden>没有匹配的公司，换个关键词或筛选条件试试。</div>
    <button type="button" class="more-btn" id="more" hidden>加载更多</button>
  </div>

  <div class="footer" id="footer">AlphaScope · 全市场公司资料库 · 数据加载中…</div>
</div>

<div class="modal" id="modal" hidden>
  <div class="modal-mask" data-close="1"></div>
  <div class="modal-card" role="dialog" aria-modal="true" aria-label="公司资料详情">
    <button type="button" class="modal-close" data-close="1" aria-label="关闭">×</button>
    <div id="modal-body"><div class="loading">加载公司资料…</div></div>
  </div>
</div>

<script>
(function(){
  var DATA_ROOT = "data/companies/";
  var SHARD_SIZE = 100;
  var PAGE = 80;
  var state = {
    rows: [], byCode: {}, quality: null, modulesMeta: {},
    moduleShardsMeta: {}, moduleShards: {}, loadingModuleShards: {},
    mk: "all", kw: "", industry: "", sort: "mcap",
    onlyReports: false, onlyProfile: false, limit: PAGE, filtered: [],
    shards: {}, modalCode: null, loadingShard: {}
  };
  var el = function(id){ return document.getElementById(id); };
  function esc(s){
    return String(s === null || s === undefined ? "" : s)
      .replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;")
      .replace(/"/g,"&quot;").replace(/'/g,"&#39;");
  }
  function norm(s){ return String(s || "").toLowerCase().replace(/\s+/g,""); }
  function num(v){ var n = Number(v); return isFinite(n) ? n : null; }
  function fmt(v, digits){ if(v === null || v === undefined || !isFinite(Number(v))) return "—"; return Number(v).toFixed(digits === undefined ? 2 : digits); }
  function fmtPct(v){ if(v === null || v === undefined || !isFinite(Number(v))) return "—"; var n = Number(v); return (n > 0 ? "+" : "") + n.toFixed(2) + "%"; }
  function fmtChina(v){
    if(v === null || v === undefined || !isFinite(Number(v))) return "—";
    var n = Number(v);
    if(Math.abs(n) >= 1e8) return (n/1e8).toFixed(2) + "亿";
    if(Math.abs(n) >= 1e4) return (n/1e4).toFixed(2) + "万";
    return n.toFixed(2);
  }
  function fmtTs(ts){
    if(!ts) return "未知";
    var d = new Date(Number(ts) * 1000);
    function p(x){ return (x < 10 ? "0" : "") + x; }
    return d.getFullYear() + "-" + p(d.getMonth()+1) + "-" + p(d.getDate()) + " " + p(d.getHours()) + ":" + p(d.getMinutes());
  }
  function clsPct(v){ var n = Number(v); if(!isFinite(n) || n === 0) return "flat"; return n > 0 ? "up" : "down"; }
  function getJSON(url){
    return fetch(url, {cache:"no-store"}).then(function(r){
      if(!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    });
  }
  function qs(obj){
    var out = [];
    for(var k in obj) if(Object.prototype.hasOwnProperty.call(obj,k)) out.push(encodeURIComponent(k) + "=" + encodeURIComponent(obj[k]));
    return out.join("&");
  }

  function rowFromArray(a){
    return { code:a[0], name:a[1], market:a[2], board:a[3], industry:a[4], pinyin:a[5],
      price:a[6], pct:a[7], mcap:a[8], pe:a[9], reports:a[10], shard:a[11], status:a[12] };
  }

  function init(){
    Promise.all([
      getJSON(DATA_ROOT + "index.json"),
      getJSON(DATA_ROOT + "quality.json").catch(function(){ return null; })
    ]).then(function(res){
      var idx = res[0] || {};
      state.quality = res[1] || {};
      state.modulesMeta = idx.modules_meta || state.quality.modules_meta || {};
      state.moduleShardsMeta = idx.module_shards || {};
      SHARD_SIZE = Number(idx.shard_size || 100);
      state.rows = (idx.items || []).map(rowFromArray);
      state.byCode = {};
      state.rows.forEach(function(r){ state.byCode[r.code] = r; });
      var gen = idx.generated_at || state.quality.generated_at || "—";
      el("gen-time").textContent = "数据更新 " + gen;
      var c = (state.quality && state.quality.counts) || {};
      el("k-total").textContent = (state.rows.length || c.companies || 0).toLocaleString();
      el("k-profile").textContent = (Math.max(c.profile_ok || 0, c.basic_ok || 0)).toLocaleString() + (state.rows.length ? " / " + state.rows.length.toLocaleString() : "");
      el("k-profile-sub").textContent = "F10 基础资料 " + (c.basic_ok || 0).toLocaleString() + " · 同花顺亮点收录 " + (c.profile_content || 0).toLocaleString();
      el("k-reports").textContent = ((c.reports_content || 0).toLocaleString());
      el("k-reports-sub").textContent = "共 " + (c.report_items || 0).toLocaleString() + " 篇最新研报";
      el("k-actions").textContent = ((c.actions_ok || 0).toLocaleString());
      el("footer").textContent = "AlphaScope · 全市场公司资料库 · 数据更新 " + gen + " · " + (state.quality.source || "同花顺免费只读接口") + " · 仅用于研究参考，不构成投资建议";
      if(state.quality.recent_errors && state.quality.recent_errors.length){
        el("notice").innerHTML += ' <span style="color:#b45309;">本次有 ' + state.quality.recent_errors.length + ' 个近期错误示例，下次运行自动补齐。</span>';
      }
      buildIndustries();
      bind();
      apply();
      var h = (location.hash || "").replace(/^#/, "");
      if(h && state.byCode[h]) openCompany(h);
    }).catch(function(err){
      el("tbody").innerHTML = '<tr><td colspan="10" class="empty">数据加载失败：' + esc(err.message) + '<br>请通过 http(s) 访问页面，或先运行 <code>refresh_company_data.py</code> 导出数据。</td></tr>';
      el("gen-time").textContent = "数据加载失败";
    });
  }

  function buildIndustries(){
    var cnt = {};
    state.rows.forEach(function(r){ if(r.industry){ cnt[r.industry] = (cnt[r.industry] || 0) + 1; } });
    var list = Object.keys(cnt).sort(function(a,b){ return cnt[b] - cnt[a] || a.localeCompare(b,"zh"); });
    var sel = el("industry");
    list.forEach(function(name){
      var o = document.createElement("option");
      o.value = name; o.textContent = name + "（" + cnt[name] + "）";
      sel.appendChild(o);
    });
  }

  function bind(){
    document.querySelectorAll("#market-tabs .tab-btn").forEach(function(btn){
      btn.addEventListener("click", function(){
        document.querySelectorAll("#market-tabs .tab-btn").forEach(function(b){ b.classList.toggle("on", b === btn); });
        state.mk = btn.getAttribute("data-mk");
        resetLimitAndRender();
      });
    });
    el("q").addEventListener("input", function(){ state.kw = el("q").value; resetLimitAndRender(); });
    el("industry").addEventListener("change", function(){ state.industry = el("industry").value; resetLimitAndRender(); });
    el("sort").addEventListener("change", function(){ state.sort = el("sort").value; resetLimitAndRender(); });
    el("only-reports").addEventListener("change", function(){ state.onlyReports = el("only-reports").checked; resetLimitAndRender(); });
    el("only-profile").addEventListener("change", function(){ state.onlyProfile = el("only-profile").checked; resetLimitAndRender(); });
    el("more").addEventListener("click", function(){ state.limit += PAGE; renderRows(); });
    el("tbody").addEventListener("click", function(e){
      var tr = e.target.closest("tr[data-code]");
      if(tr) openCompany(tr.getAttribute("data-code"));
    });
    el("modal").addEventListener("click", function(e){
      if(e.target && e.target.getAttribute("data-close") === "1") closeModal();
    });
    document.addEventListener("keydown", function(e){
      if(e.key === "Escape") closeModal();
    });
    window.addEventListener("hashchange", function(){
      var h = (location.hash || "").replace(/^#/, "");
      if(!h || !state.byCode[h]) closeModal(); else if(state.modalCode !== h) openCompany(h);
    });
  }

  function resetLimitAndRender(){ state.limit = PAGE; apply(); }

  function apply(){
    var kw = norm(state.kw);
    var list = state.rows.filter(function(r){
      if(state.mk === "SH" || state.mk === "SZ" || state.mk === "BJ"){ if(r.market !== state.mk) return false; }
      else if(state.mk === "科创板" || state.mk === "创业板"){ if(r.board !== state.mk) return false; }
      if(state.industry && r.industry !== state.industry) return false;
      if(state.onlyReports && !(r.reports > 0)) return false;
      if(state.onlyProfile && r.status === 2) return false;
      if(kw){
        var hay = norm(r.code + " " + r.name + " " + r.pinyin + " " + r.industry + " " + r.board);
        if(hay.indexOf(kw) < 0) return false;
      }
      return true;
    });
    var s = state.sort;
    list.sort(function(a,b){
      if(s === "mcap") return (b.mcap || 0) - (a.mcap || 0);
      if(s === "pctd") return (b.pct === null ? -999 : b.pct) - (a.pct === null ? -999 : a.pct);
      if(s === "pcta") return (a.pct === null ? 999 : a.pct) - (b.pct === null ? 999 : b.pct);
      if(s === "reports") return (b.reports || 0) - (a.reports || 0) || (b.mcap || 0) - (a.mcap || 0);
      return String(a.code).localeCompare(String(b.code));
    });
    state.filtered = list;
    el("result-count").textContent = "匹配 " + list.length.toLocaleString() + " 家";
    renderRows();
  }

  function statusHtml(r){
    if(r.status === 0) return '<span class="tag tag-ok">完整</span>';
    if(r.status === 1) return '<span class="tag tag-warn">部分</span>';
    return '<span class="tag" style="background:#f8fafc;color:#94a3b8;border-color:#e2e8f0;">待补</span>';
  }

  function renderRows(){
    var rows = state.filtered.slice(0, state.limit);
    if(!rows.length){
      el("tbody").innerHTML = "";
      el("empty").hidden = false;
      el("more").hidden = true;
      return;
    }
    el("empty").hidden = true;
    var html = rows.map(function(r){
      var pctCls = clsPct(r.pct);
      var price = r.price === null || r.price === undefined ? "—" : fmt(r.price, Number(r.price) < 10 ? 3 : 2);
      return '<tr data-code="' + esc(r.code) + '">' +
        '<td class="sub" style="font-weight:700;color:#334155;">' + esc(r.code) + '</td>' +
        '<td><div class="name-cell">' + esc(r.name) + '</div><div class="sub">' + esc(r.pinyin || "") + '</div></td>' +
        '<td><span class="tag tag-mk">' + esc(r.market) + '</span> <span class="tag tag-bd">' + esc(r.board) + '</span></td>' +
        '<td><span class="tag tag-ind">' + esc(r.industry || "—") + '</span></td>' +
        '<td class="r">' + price + '</td>' +
        '<td class="r ' + pctCls + '">' + fmtPct(r.pct) + '</td>' +
        '<td class="r">' + fmtChina(r.mcap) + '</td>' +
        '<td class="r">' + (r.pe === null || r.pe === undefined ? "—" : fmt(r.pe, 2)) + '</td>' +
        '<td class="r">' + (r.reports > 0 ? '<span class="tag tag-rep">' + r.reports + ' 篇</span>' : '<span class="sub">—</span>') + '</td>' +
        '<td>' + statusHtml(r) + '</td></tr>';
    }).join("");
    el("tbody").innerHTML = html;
    var more = el("more");
    if(state.limit < state.filtered.length){
      more.hidden = false;
      more.textContent = "加载更多公司（已显示 " + rows.length.toLocaleString() + " / " + state.filtered.length.toLocaleString() + "）";
    } else {
      more.hidden = true;
    }
  }

  function shardUrl(i){ return DATA_ROOT + "shards/shard_" + String(i).padStart(4,"0") + ".json"; }

  function loadShard(i){
    if(state.shards[i]) return Promise.resolve(state.shards[i]);
    if(state.loadingShard[i]) return state.loadingShard[i];
    state.loadingShard[i] = getJSON(shardUrl(i)).then(function(arr){
      var map = {};
      (arr || []).forEach(function(d){ if(d && d.basic && d.basic.code) map[d.basic.code] = d; });
      state.shards[i] = map;
      delete state.loadingShard[i];
      return map;
    }).catch(function(err){ delete state.loadingShard[i]; throw err; });
    return state.loadingShard[i];
  }

  function loadModuleShard(mod, i){
    var key = mod + ":" + i;
    if(state.moduleShards[key]) return Promise.resolve(state.moduleShards[key]);
    if(state.loadingModuleShards[key]) return state.loadingModuleShards[key];
    var rel = state.moduleShardsMeta[mod] || ("modules/" + mod);
    var url = DATA_ROOT + rel + "/shard_" + String(i).padStart(4, "0") + ".json";
    state.loadingModuleShards[key] = getJSON(url).then(function(map){
      state.moduleShards[key] = map || {};
      delete state.loadingModuleShards[key];
      return state.moduleShards[key];
    }).catch(function(){
      delete state.loadingModuleShards[key];
      return {};
    });
    return state.loadingModuleShards[key];
  }

  function attachModuleShards(detail, i){
    var mods = detail.modules || {};
    var names = Object.keys(mods).filter(function(n){ return mods[n] && mods[n].split; });
    if(!names.length) return Promise.resolve(detail);
    return Promise.all(names.map(function(n){ return loadModuleShard(n, i); })).then(function(maps){
      names.forEach(function(n, idx){
        var m = maps[idx] && maps[idx][detail.basic.code];
        if(m){
          mods[n].data = m.data;
          if(m.version !== undefined) mods[n].version = m.version;
          if(m.fetched_at !== undefined) mods[n].fetched_at = m.fetched_at;
          if(m.status) mods[n].status = m.status;
          if(m.error !== undefined) mods[n].error = m.error;
        }
      });
      return detail;
    });
  }

  function openCompany(code){
    var row = state.byCode[code];
    if(!row) return;
    state.modalCode = code;
    el("modal").hidden = false;
    document.body.style.overflow = "hidden";
    if(location.hash !== "#" + code) history.replaceState(null, "", "#" + code);
    var body = el("modal-body");
    body.innerHTML = '<div class="loading">加载 ' + esc(row.name) + ' 资料…</div>';
    loadShard(row.shard).then(function(map){
      if(state.modalCode !== code) return null;
      var detail = map[code];
      if(!detail){ body.innerHTML = '<div class="empty">该公司的详情分片尚未导出，请稍后刷新数据。</div>'; return null; }
      return attachModuleShards(detail, row.shard);
    }).then(function(detail){
      if(!detail || state.modalCode !== code) return;
      body.innerHTML = renderDetail(detail, row);
    }).catch(function(err){
      if(state.modalCode !== code) return;
      body.innerHTML = '<div class="empty">详情加载失败：' + esc(err.message) + '</div>';
    });
  }

  function closeModal(){
    if(el("modal").hidden) return;
    el("modal").hidden = true;
    document.body.style.overflow = "";
    state.modalCode = null;
    if(location.hash) history.replaceState(null, "", location.pathname + location.search);
  }

  function moduleSectionTitle(name, m, fallbackTitle){
    var meta = state.modulesMeta[name] || {};
    var title = fallbackTitle || meta.description || name;
    var st = m && m.status;
    var tag = st === "error" ? '<span class="tag tag-err">抓取失败</span>' : (st === "warn" ? '<span class="tag tag-warn">有告警</span>' : '<span class="tag tag-ok">正常</span>');
    var ts = m && m.fetched_at ? '<span class="ts">更新 ' + esc(fmtTs(m.fetched_at)) + '</span>' : "";
    return esc(title) + " " + tag + " " + ts;
  }

  function renderBasicSections(detail, row){
    var mods = detail.modules || {};
    var mk = (mods.market_snapshot || {}).data || {};
    var pf = mods.profile || {};
    var pfd = (pf && pf.data) || {};
    var cbMod = mods.company_basic || {};
    var cbd = (cbMod && cbMod.data) || {};
    var thsHas = !!((pf && pf.data) && (!pfd.unavailable) && (pfd.company_highlights || pfd.main_business || (pfd.concepts || []).length));
    var f10Has = Object.keys(cbd).length > 0;
    var out = [];
    var price = mk.price !== undefined ? mk.price : row.price;
    var pct = mk.change_percent !== undefined ? mk.change_percent : row.pct;
    var pctCls = clsPct(pct);
    var priceTxt = price === null || price === undefined ? "—" : fmt(price, Number(price) < 10 ? 3 : 2);
    out.push('<div class="modal-head"><h2>' + esc(row.name) + '</h2>' +
      '<span class="tag tag-mk">' + esc(row.code) + '</span>' +
      '<span class="tag tag-mk">' + esc(row.market) + '</span>' +
      '<span class="tag tag-bd">' + esc(row.board) + '</span>' +
      '<span class="tag tag-ind">' + esc(row.industry || "—") + '</span></div>');
    out.push('<div class="modal-price"><span class="big">' + priceTxt + '</span>' +
      '<span class="' + pctCls + '" style="font-weight:800;font-size:15px;">' + fmtPct(pct) + '</span>' +
      '<span class="sub">昨收 ' + (mk.previous_close !== undefined && mk.previous_close !== null ? fmt(mk.previous_close, 2) : "—") + '</span></div>');
    var cells = [
      ["总市值", fmtChina(mk.market_cap !== undefined ? mk.market_cap : row.mcap)],
      ["流通市值", fmtChina(mk.float_market_cap)],
      ["PE(TTM)", mk.pe_ttm !== undefined && mk.pe_ttm !== null ? fmt(mk.pe_ttm, 2) : (row.pe !== null && row.pe !== undefined ? fmt(row.pe, 2) : "—")],
      ["换手率", mk.turnover_rate !== undefined && mk.turnover_rate !== null ? fmt(mk.turnover_rate, 2) + "%" : "—"],
      ["成交额", fmtChina(mk.turnover)],
      ["量比", mk.volume_ratio !== undefined && mk.volume_ratio !== null ? fmt(mk.volume_ratio, 2) : "—"],
      ["5日涨跌", mk.five_day_change_percent !== undefined && mk.five_day_change_percent !== null ? fmtPct(mk.five_day_change_percent) : "—"],
      ["人气排名", pfd.hot_rank ? "#" + esc(pfd.hot_rank) : "—"]
    ];
    out.push('<div class="modal-grid">' + cells.map(function(c){ return '<div class="cell"><div class="k">' + c[0] + '</div><div class="v">' + c[1] + '</div></div>'; }).join("") + '</div>');

    // 公司概况：同花顺亮点 + 东方财富 F10 自动补齐
    if(thsHas || f10Has){
      var profTitle = thsHas ? "公司概况：亮点、主营与概念" : "公司概况（东方财富 F10 自动补齐）";
      out.push('<h3>' + moduleSectionTitle(thsHas ? "profile" : "company_basic", thsHas ? pf : cbMod, profTitle) + '</h3>');
      if(thsHas && pf.status === "warn" && pf.error) out.push('<div class="sub" style="color:#b45309;">' + esc(pf.error) + '</div>');
      if(pf.status === "error" && pf.data) out.push('<div class="sub" style="color:#b91c1c;">' + esc(pf.error || "抓取失败") + '，以下可能为旧数据</div>');
      var highlights = pfd.company_highlights || cbd.company_profile || "";
      var mainBiz = pfd.main_business || cbd.main_business || "";
      var controller = pfd.controller || cbd.actual_holder || "";
      var region = pfd.region || cbd.province || "";
      var kvs = [];
      if(highlights) kvs.push(["公司亮点", highlights]);
      if(mainBiz) kvs.push(["主营业务", mainBiz]);
      if(pfd.most_profitable_business) kvs.push(["最赚钱业务", pfd.most_profitable_business]);
      if(controller) kvs.push(["实际控制人", controller]);
      if(region) kvs.push(["所属地区", region]);
      if(kvs.length) out.push('<div class="kv">' + kvs.map(function(x){ return '<div class="k">' + x[0] + '</div><div class="v">' + esc(x[1]) + '</div>'; }).join("") + '</div>');
      else out.push('<div class="sub">暂无公司概况数据。</div>');
      out.push('<div class="sub" style="margin-top:4px;">概况来源：' + (thsHas ? "同花顺短线亮点" + (f10Has ? " + 东方财富 F10 补齐" : "") : "东方财富 F10 公司基本资料") + '</div>');
      if((pfd.concepts || []).length){
        out.push('<div class="concepts">' + pfd.concepts.map(function(c){ return '<span class="concept">' + esc(c) + '</span>'; }).join("") + '</div>');
      }
    } else {
      out.push('<h3>公司概况</h3><div class="sub">尚未抓取到公司概况，下次自动更新时会补齐。</div>');
    }

    // 公司基本资料（东方财富 F10，全市场覆盖）
    if(f10Has){
      out.push('<h3>' + moduleSectionTitle("company_basic", cbMod, "公司基本资料（东方财富 F10）") + '</h3>');
      var f10rows = [
        ["公司全称", cbd.name_full], ["英文名称", cbd.name_en], ["曾用名", cbd.former_name],
        ["证券类型", cbd.security_type], ["交易市场", cbd.market_name],
        ["东方财富行业", cbd.industry_em], ["证监会行业", cbd.industry_csrc], ["行业层级", cbd.industry_level],
        ["主营业务", cbd.main_business], ["所属省份", cbd.province],
        ["成立日期", cbd.found_date], ["上市日期", cbd.listing_date],
        ["注册资本", cbd.reg_capital ? cbd.reg_capital + " 万元" : ""],
        ["员工人数", cbd.emp_num ? cbd.emp_num + " 人" : ""],
        ["实际控制人", cbd.actual_holder], ["法定代表人", cbd.legal_person],
        ["董事长", cbd.chairman], ["总经理", cbd.president], ["董事会秘书", cbd.secretary],
        ["注册地址", cbd.reg_address], ["办公地址", cbd.address],
        ["公司官网", cbd.org_web], ["电子邮箱", cbd.org_email], ["联系电话", cbd.org_tel],
        ["统一社会信用代码", cbd.reg_num], ["经营范围", cbd.business_scope], ["公司简介", cbd.company_profile]
      ];
      var f10html = f10rows.filter(function(x){ return x[1]; }).map(function(x){
        return '<div class="k">' + x[0] + '</div><div class="v">' + esc(x[1]) + '</div>';
      }).join("");
      if(f10html) out.push('<div class="kv wide">' + f10html + '</div>');
      else out.push('<div class="sub">东方财富 F10 暂未返回该公司详细资料。</div>');
      if(cbMod.status === "error") out.push('<div class="sub" style="color:#b91c1c;">F10 抓取失败：' + esc(cbMod.error || "") + '</div>');
    }

    // 研报
    var rr = mods.research_reports;
    if(rr){
      var items = rr.data || [];
      out.push('<h3>' + moduleSectionTitle("research_reports", rr, "最新券商研报") + '</h3>');
      if(rr.status === "error") out.push('<div class="sub" style="color:#b91c1c;">' + esc(rr.error || "抓取失败") + '</div>');
      if(items.length){
        out.push(items.map(function(r){
          var tags = '';
          if(r.org) tags += '<span>' + esc(r.org) + '</span>';
          if(r.rating) tags += '<span class="rating">' + esc(r.rating) + '</span>';
          if(r.date) tags += '<span>' + esc(r.date) + '</span>';
          if(r.researcher) tags += '<span>分析师：' + esc(r.researcher) + '</span>';
          var title = r.url ? '<a href="' + esc(r.url) + '" target="_blank" rel="noopener">' + esc(r.title || "（无标题）") + '</a>' : esc(r.title || "（无标题）");
          return '<div class="report"><div class="rt">' + tags + '</div><h4>' + title + '</h4>' +
            (r.abstract ? '<p>' + esc(r.abstract) + '</p>' : '') + '</div>';
        }).join(""));
      } else {
        out.push('<div class="sub">暂无券商研报覆盖。</div>');
      }
    }

    // 公司行动
    var ca = mods.corporate_actions;
    if(ca){
      var acts = ca.data || [];
      out.push('<h3>' + moduleSectionTitle("corporate_actions", ca, "分红与公司行动") + '</h3>');
      if(ca.status === "error") out.push('<div class="sub" style="color:#b91c1c;">' + esc(ca.error || "抓取失败") + '</div>');
      if(acts.length){
        out.push(acts.map(function(a){
          return '<div class="action-row"><span class="d">' + esc(a.date || "—") + '</span><span>' + esc(a.summary || "") + '</span></div>';
        }).join(""));
      } else {
        out.push('<div class="sub">近期暂无分红、送转或配股记录。</div>');
      }
    }

    // 其他模块：新增模块自动显示，不需改前端
    var known = {market_snapshot:1, profile:1, company_basic:1, research_reports:1, corporate_actions:1};
    Object.keys(mods).forEach(function(name){
      if(known[name]) return;
      var m = mods[name] || {};
      var meta = state.modulesMeta[name] || {};
      out.push('<h3>' + moduleSectionTitle(name, m, meta.description || ("其他数据 · " + name)) + '</h3>');
      if(m.error) out.push('<div class="sub" style="color:#b91c1c;">' + esc(m.error) + '</div>');
      out.push('<pre class="json">' + esc(JSON.stringify(m.data, null, 2)) + '</pre>');
    });

    out.push('<div class="footer" style="text-align:left;margin-top:14px;">数据来源：同花顺全部 A 股实时表头与免费只读亮点（thsdk 公开项目临时账号）+ 东方财富 F10 公司基本资料 / 研报 / 分红公开接口。免费接口偶发失败会保留旧数据并自动重试；本页仅用于研究参考，不构成投资建议。</div>');
    return out.join("");
  }

  function renderDetail(detail, row){
    return renderBasicSections(detail, row);
  }

  init();
})();
</script>
</body>
</html>
"""


def write_company_page(docs_dir: Path) -> Path:
    out = Path(docs_dir) / "company_data.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(HTML, encoding="utf-8")
    return out


if __name__ == "__main__":
    print(write_company_page(Path(__file__).resolve().parents[2] / "docs"))