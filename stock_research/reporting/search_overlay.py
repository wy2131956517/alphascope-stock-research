"""全站「全市场股票搜索」浮层。

解决的问题：原来首页顶栏搜索框只能过滤自选池（122 只），池外股票搜不到。
本模块给每个页面注入一套自包含的搜索浮层（CSS+HTML+JS，0 依赖）：

1. 池内标的：即时本地匹配（名称 / 代码），点击直达研报页；
2. 池外任意标的：调腾讯 Smartbox 联想全市场 A / 港 / 美股，点击后跳到首页
   `index.html?qa=<腾讯代码>`，由首页自动切到「即时诊股」按实时行情现场计算；
3. 入口：首页顶栏「🔎 全市场搜索」按钮、各子页页头「🔎 搜全市场」按钮，
   全站统一快捷键 Ctrl/⌘+K；
4. 页面里留 `<!--AS_SEARCH-->` 占位符，由 `apply_search_overlay` 在构建末尾统一注入，
   base 前缀按页面所在目录自动取 `""` 或 `"../"`。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Sequence

SEARCH_PLACEHOLDER = "<!--AS_SEARCH-->"

_CSS = r"""
<style>
.gs-open-btn{display:inline-flex;align-items:center;gap:5px;padding:6px 11px;border-radius:9px;border:1px solid var(--line,#e5e9f0);background:var(--surface,#fff);color:var(--ink-2,#334155);font-family:inherit;font-size:12.5px;font-weight:700;cursor:pointer;white-space:nowrap;transition:all .14s;}
.gs-open-btn:hover{border-color:var(--brand,#2563eb);color:var(--brand,#2563eb);}
#gs-mask{display:none;position:fixed;inset:0;z-index:9999;background:rgba(15,23,42,.55);backdrop-filter:blur(3px);align-items:flex-start;justify-content:center;padding:7vh 12px 12px;}
#gs-mask.gs-on{display:flex;}
#gs-panel{width:min(680px,96vw);max-height:82vh;display:flex;flex-direction:column;background:var(--surface,#fff);color:var(--ink,#0f172a);border-radius:16px;box-shadow:0 24px 70px rgba(2,6,23,.45);overflow:hidden;border:1px solid var(--line,#e5e9f0);}
#gs-head{display:flex;align-items:center;gap:8px;padding:11px 14px;border-bottom:1px solid var(--line,#e5e9f0);}
#gs-ic{font-size:15px;flex:none;}
#gs-input{flex:1;min-width:0;height:40px;border:none;outline:none;background:transparent;color:inherit;font-size:15px;font-family:inherit;font-weight:600;}
#gs-input::placeholder{color:var(--muted-2,#94a3b8);font-weight:500;font-size:13px;}
#gs-close{flex:none;border:none;background:var(--surface-2,#f1f5f9);color:inherit;width:30px;height:30px;border-radius:8px;cursor:pointer;font-size:13px;font-weight:700;}
#gs-close:hover{background:rgba(239,68,68,.16);color:#ef4444;}
#gs-body{overflow-y:auto;padding:4px 8px 10px;min-height:120px;}
.gs-sec{font-size:11.5px;font-weight:800;color:var(--muted,#64748b);padding:8px 8px 4px;letter-spacing:.02em;}
.gs-row{display:flex;align-items:center;gap:8px;padding:9px 10px;border-radius:10px;cursor:pointer;text-decoration:none;color:inherit;}
.gs-row:hover{background:rgba(37,99,235,.10);}
.gs-badge{flex:none;font-size:11px;font-weight:700;padding:2px 7px;border-radius:6px;white-space:nowrap;}
.gs-b-in{background:rgba(22,163,74,.15);color:#15803d;}
.gs-b-a{background:rgba(37,99,235,.15);color:#1d4ed8;}
.gs-b-hk{background:rgba(217,119,6,.17);color:#b45309;}
.gs-b-us{background:rgba(124,58,237,.15);color:#6d28d9;}
.gs-name{font-weight:700;font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.gs-code{font-size:12px;color:var(--muted,#64748b);font-variant-numeric:tabular-nums;white-space:nowrap;}
.gs-meta{font-size:12px;color:var(--muted,#64748b);margin-left:auto;white-space:nowrap;}
.gs-arrow{flex:none;font-size:12px;font-weight:700;color:#2563eb;white-space:nowrap;}
.gs-empty{padding:20px 14px;text-align:center;font-size:13px;color:var(--muted,#64748b);line-height:1.75;}
.gs-chips{display:flex;flex-wrap:wrap;gap:6px;padding:4px 8px 6px;}
.gs-chip{border:none;background:var(--surface-2,#f1f5f9);color:inherit;font-family:inherit;font-size:12.5px;font-weight:600;padding:5px 10px;border-radius:8px;cursor:pointer;}
.gs-chip:hover{background:rgba(37,99,235,.15);color:#2563eb;}
.gs-chip .gs-code{margin-left:2px;font-weight:500;}
#gs-foot{padding:8px 14px;border-top:1px solid var(--line,#e5e9f0);font-size:11.5px;color:var(--muted,#64748b);line-height:1.5;}
@media (max-width:560px){.gs-meta{display:none;}}
</style>
"""

_HTML = """
<div id="gs-mask" aria-hidden="true">
  <div id="gs-panel" role="dialog" aria-label="全市场股票搜索">
    <div id="gs-head">
      <span id="gs-ic">🔎</span>
      <input id="gs-input" type="search" autocomplete="off" spellcheck="false"
             placeholder="输入 股票名称 / 代码 / 拼音首字母，如 邮储银行、601658、00700、NVDA、ycyh" />
      <button id="gs-close" type="button" title="关闭 (Esc)">✕</button>
    </div>
    <div id="gs-body"></div>
    <div id="gs-foot">池内标的 → 直达研报页；池外任意 A / 港 / 美股 → 进首页「即时诊股」按实时行情现场计算 · <a id="gs-cloud-link" href="cloud_report.html" style="font-weight:800;">☁️ 云端生成完整研报</a> · 快捷键 Ctrl / ⌘ + K</div>
  </div>
</div>
"""

_JS = r"""
<script>
(function(){
  if (window.__AS_SEARCH_READY) return; window.__AS_SEARCH_READY = true;
  var POOL = window.__AS_POOL || [];
  var BASE = window.__AS_BASE || '';
  var mask = document.getElementById('gs-mask');
  var input = document.getElementById('gs-input');
  var body = document.getElementById('gs-body');
  if (!mask || !input || !body) return;

  function normSym(m, s){
    s = String(s == null ? '' : s).toUpperCase().trim();
    if (m === 'HK') { s = s.replace(/[^0-9]/g, ''); s = ('00000' + s).slice(-5); }
    else if (m === 'A') { s = s.replace(/[^0-9]/g, ''); }
    else if (m === 'US') { s = s.split('.')[0]; }
    return s;
  }
  function poolKey(m, s){ return m + '|' + normSym(m, s); }
  function esc(s){
    return String(s == null ? '' : s).replace(/[&<>"']/g, function(c){
      return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];
    });
  }
  function mktCn(m){ return m === 'A' ? 'A股' : (m === 'HK' ? '港股' : (m === 'US' ? '美股' : String(m || ''))); }

  var poolMap = {};
  for (var i = 0; i < POOL.length; i++) { poolMap[poolKey(POOL[i].m, POOL[i].s)] = POOL[i]; }
  var topPool = POOL.slice().sort(function(a, b){ return (b.sc || 0) - (a.sc || 0); }).slice(0, 10);

  function rowPool(p){
    var sc = (p.sc == null || p.sc === '') ? '' : Number(p.sc).toFixed(1);
    return '<div class="gs-row" data-href="' + esc(BASE + p.h) + '">'
      + '<span class="gs-badge gs-b-in">池内研报</span>'
      + '<span class="gs-name">' + esc(p.n) + '</span>'
      + '<span class="gs-code">' + esc(p.s) + ' · ' + esc(mktCn(p.m)) + '</span>'
      + '<span class="gs-meta">' + esc(p.r || '') + (sc ? ' · ' + sc + '分' : '') + '</span>'
      + '<span class="gs-arrow">看研报 ›</span></div>';
  }
  function rowRemote(c){
    var cls = c.m === 'A' ? 'gs-b-a' : (c.m === 'HK' ? 'gs-b-hk' : 'gs-b-us');
    return '<div class="gs-row" data-qa="' + esc(c.tc) + '">'
      + '<span class="gs-badge ' + cls + '">' + esc(mktCn(c.m)) + '</span>'
      + '<span class="gs-name">' + esc(c.n) + '</span>'
      + '<span class="gs-code">' + esc(c.code) + '</span>'
      + '<span class="gs-meta">全市场 · 现场计算</span>'
      + '<span class="gs-arrow">即时诊股 ›</span></div>';
  }

  function renderDefault(){
    var html = '<div class="gs-sec">热门池内标的（按综合分）</div><div class="gs-chips">'
      + topPool.map(function(p){
          return '<button type="button" class="gs-chip" data-fill="' + esc(p.n) + '">' + esc(p.n)
            + ' <span class="gs-code">' + esc(p.s) + '</span></button>';
        }).join('')
      + '</div><div class="gs-empty" style="padding-top:6px;">输入股票名称、代码或拼音首字母开始搜索<br>池内标的直达研报；池外任意 A / 港 / 美股也可搜索并现场诊股。</div>';
    body.innerHTML = html;
  }

  function poolHit(q){
    var t = q.toLowerCase();
    var out = [];
    for (var i = 0; i < POOL.length; i++) {
      var p = POOL[i];
      if (String(p.n).toLowerCase().indexOf(t) >= 0 || String(p.s).toLowerCase().indexOf(t) >= 0) out.push(p);
    }
    out.sort(function(a, b){
      var an = String(a.n).toLowerCase(), bn = String(b.n).toLowerCase();
      var ax = an === t ? 2 : (an.indexOf(t) === 0 ? 1 : 0);
      var bx = bn === t ? 2 : (bn.indexOf(t) === 0 ? 1 : 0);
      if (ax !== bx) return bx - ax;
      return (b.sc || 0) - (a.sc || 0);
    });
    return out.slice(0, 12);
  }

  function parseRemote(hint){
    var out = [];
    String(hint || '').split('^').forEach(function(seg){
      var f = seg.split('~');
      if (f.length < 5 || !f[1] || !f[2]) return;
      var mkt = String(f[0] || ''), rawCode = String(f[1] || ''), nm = String(f[2] || ''), typ = String(f[4] || '');
      if (typ.indexOf('GP') !== 0) return;
      var m = (mkt === 'sh' || mkt === 'sz' || mkt === 'bj') ? 'A' : (mkt === 'hk' ? 'HK' : (mkt === 'us' ? 'US' : ''));
      if (!m) return;
      var code = rawCode, tc = '', key = '';
      if (m === 'A') { code = rawCode; tc = mkt + rawCode; key = poolKey('A', rawCode); }
      else if (m === 'HK') { code = ('00000' + rawCode).slice(-5); tc = 'hk' + code; key = poolKey('HK', code); }
      else { code = rawCode.split('.')[0].toUpperCase(); tc = 'us' + code; key = poolKey('US', code); }
      out.push({ m: m, code: code, n: nm, tc: tc, type: typ, key: key });
    });
    // 主上市地优先：A 股 → 港股 → 美股（ADR / OTC），同组内保持联想原顺序
    var rank = { A: 0, HK: 1, US: 2 };
    out.sort(function(a, b){ return (rank[a.m] || 0) - (rank[b.m] || 0); });
    return out;
  }

  function loadScript(src){
    return new Promise(function(resolve){
      var sc = document.createElement('script');
      var done = false;
      // 每次请求先清空全局变量，onload 时立刻快照，避免慢请求回包覆盖新查询
      try { window.v_hint = ''; } catch (e) {}
      sc.charset = 'gbk';
      sc.src = src + (src.indexOf('?') >= 0 ? '&' : '?') + '_t=' + Date.now();
      var finish = function(ok, hint){
        if (done) return; done = true;
        try { sc.remove(); } catch (e) {}
        resolve({ ok: ok, hint: hint == null ? '' : String(hint) });
      };
      sc.onload = function(){ finish(true, window.v_hint); };
      sc.onerror = function(){ finish(false, ''); };
      setTimeout(function(){ finish(false, ''); }, 6000);
      document.head.appendChild(sc);
    });
  }

  var reqId = 0, timer = null;
  var cloudLink = document.getElementById('gs-cloud-link');
  function updateCloudLink(){
    if (!cloudLink) return;
    var v = String(input.value || '').trim();
    cloudLink.href = BASE + 'cloud_report.html' + (v ? '?q=' + encodeURIComponent(v) : '');
  }

  function doQuery(raw){
    updateCloudLink();
    var q = String(raw || '').trim();
    if (!q) { renderDefault(); return; }
    var myId = ++reqId;
    var local = poolHit(q);
    var shown = {};
    local.forEach(function(p){ shown[poolKey(p.m, p.s)] = 1; });
    body.innerHTML = (local.length ? '<div class="gs-sec">池内研报（' + local.length + '）</div>' + local.map(rowPool).join('') : '')
      + '<div id="gs-remote"><div class="gs-sec">全市场联想</div><div class="gs-empty" style="padding:10px;">⏳ 正在全市场联想…</div></div>';

    loadScript('https://smartbox.gtimg.cn/s3/?v=2&t=all&q=' + encodeURIComponent(q)).then(function(res){
      if (myId !== reqId) return;
      var holder = document.getElementById('gs-remote');
      if (!holder) return;
      if (!res.ok) {
        holder.innerHTML = '<div class="gs-sec">全市场联想</div><div class="gs-empty">联想服务暂不可用。可按回车直接尝试，或到首页「即时诊股」输入代码。</div>';
        return;
      }
      var remote = parseRemote(res.hint);
      var rows = [], seen = {};
      remote.forEach(function(c){
        if (shown[c.key] || seen[c.key]) return;
        seen[c.key] = 1;
        var hit = poolMap[c.key];
        rows.push(hit ? rowPool(hit) : rowRemote(c));
      });
      if (!rows.length) {
        holder.innerHTML = '<div class="gs-sec">全市场联想</div><div class="gs-empty">未找到「' + esc(q) + '」的其他标的。<br>可尝试输入完整代码（A股 6 位 / 港股 5 位 / 美股代码）。</div>';
      } else {
        holder.innerHTML = '<div class="gs-sec">全市场联想（' + rows.length + '）</div>' + rows.join('');
      }
    });
  }

  function gotoQa(qa){
    if (typeof window.__asQuickAnalyze === 'function') {
      mask.classList.remove('gs-on');
      window.__asQuickAnalyze(qa);
      return;
    }
    location.href = BASE + 'index.html?qa=' + encodeURIComponent(qa);
  }
  function goRow(row){
    var href = row.getAttribute('data-href');
    if (href) { location.href = href; return; }
    var qa = row.getAttribute('data-qa');
    if (qa) gotoQa(qa);
  }

  body.addEventListener('click', function(e){
    var t = e.target;
    if (!t || !t.closest) return;
    var chip = t.closest('[data-fill]');
    if (chip) {
      input.value = chip.getAttribute('data-fill') || '';
      input.focus();
      doQuery(input.value);
      return;
    }
    var row = t.closest('.gs-row');
    if (row) goRow(row);
  });

  input.addEventListener('input', function(){
    clearTimeout(timer);
    var v = input.value;
    timer = setTimeout(function(){ doQuery(v); }, 220);
  });
  input.addEventListener('keydown', function(e){
    if (e.key !== 'Enter') return;
    e.preventDefault();
    var first = body.querySelector('.gs-row');
    if (first) { goRow(first); return; }
    var q = input.value.trim();
    if (q) gotoQa(q);
  });

  var lastFocus = null;
  function openStockSearch(q){
    lastFocus = document.activeElement;
    mask.classList.add('gs-on');
    if (q !== undefined && q !== null) input.value = q;
    setTimeout(function(){
      try { input.focus(); input.select(); } catch (e) {}
    }, 30);
    doQuery(input.value);
  }
  function closeStockSearch(){
    mask.classList.remove('gs-on');
    if (lastFocus && lastFocus.focus) { try { lastFocus.focus(); } catch (e) {} }
  }
  window.openStockSearch = openStockSearch;
  window.closeStockSearch = closeStockSearch;

  mask.addEventListener('click', function(e){ if (e.target === mask) closeStockSearch(); });
  var closeBtn = document.getElementById('gs-close');
  if (closeBtn) closeBtn.addEventListener('click', closeStockSearch);
  document.addEventListener('keydown', function(e){
    if ((e.ctrlKey || e.metaKey) && (e.key === 'k' || e.key === 'K')) { e.preventDefault(); openStockSearch(); }
    else if (e.key === 'Escape' && mask.classList.contains('gs-on')) { e.preventDefault(); closeStockSearch(); }
  });
  var openBtn = document.getElementById('gs-open');
  if (openBtn) openBtn.addEventListener('click', function(){ openStockSearch(); });

  renderDefault();
})();
</script>
"""


def build_pool_search(stocks: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """把 manifest 里的 stocks 精简成搜索浮层需要的最小字段（控制内联 JSON 体积）。"""
    items: List[Dict[str, Any]] = []
    for s in stocks or []:
        href = str(s.get("report_href") or "")
        if not href or not s.get("name"):
            continue
        try:
            score = round(float(s.get("overall_score") or 0), 1)
        except Exception:
            score = 0.0
        items.append(
            {
                "n": str(s.get("name") or ""),
                "s": str(s.get("symbol") or ""),
                "m": str(s.get("market") or ""),
                "h": href,
                "r": str(s.get("rating") or ""),
                "sc": score,
            }
        )
    return items


def render_search_overlay(pool: Sequence[Dict[str, Any]], base: str = "") -> str:
    """生成可注入页面的搜索浮层片段（CSS + HTML + JS）。base 为页面到站点根的前缀（"" 或 "../"）。"""
    pool_json = json.dumps(list(pool), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    script = (
        _JS.replace("__AS_POOL_JSON__", pool_json)
        .replace("__AS_BASE_JSON__", json.dumps(base))
    )
    # 把池数据与 base 以变量形式放在脚本最前（_JS 内用 window.__AS_POOL / window.__AS_BASE 读取）
    prelude = (
        "<script>window.__AS_POOL=" + pool_json + ";window.__AS_BASE=" + json.dumps(base) + ";</script>\n"
    )
    return _CSS + _HTML + "\n" + prelude + script


def apply_search_overlay(out_root: Path, stocks: Sequence[Dict[str, Any]]) -> int:
    """构建末尾把 `<!--AS_SEARCH-->` 占位符替换成搜索浮层，返回注入页数。"""
    pool = build_pool_search(stocks)
    cache: Dict[str, str] = {}
    count = 0
    targets = sorted(out_root.glob("*.html"))
    sec_dir = out_root / "sectors"
    if sec_dir.is_dir():
        targets += sorted(sec_dir.glob("*.html"))
    for path in targets:
        try:
            txt = path.read_text(encoding="utf-8")
        except Exception:
            continue
        if SEARCH_PLACEHOLDER not in txt:
            continue
        base = "../" if path.parent == sec_dir else ""
        if base not in cache:
            cache[base] = render_search_overlay(pool, base)
        path.write_text(txt.replace(SEARCH_PLACEHOLDER, cache[base], 1), encoding="utf-8")
        count += 1
    return count