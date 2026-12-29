"""全站「搜索股票」浮层（手机 / 电脑通用）。

解决的痛点：
1. 原来只有池内 600 多只标的可本地搜索，池外只能依赖腾讯联想脚本，手机浏览器
   （尤其华为浏览器）对 GBK 动态脚本兼容性差时会“搜索为空、找不到股票”；
2. 现在把全 A 股目录（5568 只，含名称 / 代码 / 拼音首字母）直接内嵌到页面，
   离线也能即时搜到任意 A 股；池内标的直达研报，池外 A 股跳首页即时诊股；
   港股/美股仍保留腾讯联想兜底；
3. 处理中文输入法 composition 事件、去掉打开时“全选”导致手机输入法把字倒序的隐患，
   并对“大银行光”这类倒序串做一次反向匹配兜底；
4. 入口统一显示文字「🔎 搜索股票」，老人一眼能看到，不再只有放大镜图标。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Sequence

SEARCH_PLACEHOLDER = "<!--AS_SEARCH-->"
_DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def _load_directory() -> List[List[str]]:
    p = _DATA_DIR / "a_share_directory.json"
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        items = data.get("items") or []
        out: List[List[str]] = []
        for it in items:
            if not isinstance(it, (list, tuple)) or len(it) < 2:
                continue
            code = str(it[0] or "").strip()
            name = str(it[1] or "").strip()
            py = str(it[2] or "").strip().lower() if len(it) > 2 else ""
            if code and name:
                out.append([code, name, py])
        return out
    except Exception:
        return []


def _load_py_map() -> Dict[str, str]:
    return {it[0]: it[2] for it in _load_directory()}


_CSS = r"""
<style>
.gs-open-btn{display:inline-flex;align-items:center;justify-content:center;gap:5px;min-height:38px;padding:8px 13px;border-radius:9px;border:1px solid var(--line,#dbe3ee);background:var(--surface,#fff);color:var(--ink-2,#1e3a5f);font-family:inherit;font-size:13px;font-weight:800;cursor:pointer;white-space:nowrap;flex:none;transition:all .14s;}
.gs-open-btn:hover{border-color:var(--brand,#2563eb);color:var(--brand,#2563eb);background:#eff6ff;}
.gs-open-btn.icon-btn,#gs-open.icon-btn{width:auto!important;height:auto!important;min-height:40px;padding:8px 13px!important;border-radius:9px!important;font-size:13px!important;font-weight:800!important;display:inline-flex;align-items:center;justify-content:center;gap:5px;white-space:nowrap;flex:none;border:1px solid #bfdbfe;background:#eff6ff;color:#1e3a8a;cursor:pointer;font-family:inherit;}
#gs-open.icon-btn:hover{background:#dbeafe;border-color:#60a5fa;}
#gs-mask{display:none;position:fixed;inset:0;z-index:9999;background:rgba(15,23,42,.55);backdrop-filter:blur(3px);align-items:flex-start;justify-content:center;padding:5vh 10px 12px;}
#gs-mask.gs-on{display:flex;}
#gs-panel{width:min(700px,98vw);max-height:88vh;display:flex;flex-direction:column;background:var(--surface,#fff);color:var(--ink,#0f172a);border-radius:16px;box-shadow:0 24px 70px rgba(2,6,23,.45);overflow:hidden;border:1px solid var(--line,#e2e8f0);}
#gs-head{display:flex;align-items:center;gap:8px;padding:11px 12px;border-bottom:1px solid var(--line,#e2e8f0);}
#gs-ic{font-size:17px;flex:none;}
#gs-input{flex:1;min-width:0;height:44px;border:1.5px solid #bfdbfe;border-radius:10px;padding:0 11px;outline:none;background:#fff;color:inherit;font-size:16px;font-family:inherit;font-weight:600;box-sizing:border-box;}
#gs-input:focus{border-color:#2563eb;box-shadow:0 0 0 3px rgba(37,99,235,.15);}
#gs-input::placeholder{color:#94a3b8;font-weight:500;font-size:13px;}
#gs-close{flex:none;border:none;background:var(--surface-2,#f1f5f9);color:inherit;min-width:40px;height:40px;border-radius:9px;cursor:pointer;font-size:14px;font-weight:800;}
#gs-close:hover{background:rgba(239,68,68,.16);color:#ef4444;}
#gs-body{overflow-y:auto;padding:4px 8px 10px;min-height:120px;-webkit-overflow-scrolling:touch;}
.gs-sec{font-size:12px;font-weight:800;color:var(--muted,#64748b);padding:9px 8px 4px;letter-spacing:.02em;}
.gs-row{display:flex;align-items:center;gap:8px;padding:11px 10px;border-radius:10px;cursor:pointer;text-decoration:none;color:inherit;min-height:46px;box-sizing:border-box;}
.gs-row:hover,.gs-row:active{background:rgba(37,99,235,.10);}
.gs-badge{flex:none;font-size:11px;font-weight:800;padding:2px 7px;border-radius:6px;white-space:nowrap;}
.gs-b-in{background:rgba(22,163,74,.15);color:#15803d;}
.gs-b-a{background:rgba(37,99,235,.15);color:#1d4ed8;}
.gs-b-hk{background:rgba(217,119,6,.17);color:#b45309;}
.gs-b-us{background:rgba(124,58,237,.15);color:#6d28d9;}
.gs-name{font-weight:800;font-size:15px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.gs-code{font-size:12.5px;color:var(--muted,#64748b);font-variant-numeric:tabular-nums;white-space:nowrap;}
.gs-meta{font-size:12px;color:var(--muted,#64748b);margin-left:auto;white-space:nowrap;}
.gs-arrow{flex:none;font-size:12.5px;font-weight:800;color:#2563eb;white-space:nowrap;}
.gs-empty{padding:18px 14px;text-align:center;font-size:13px;color:var(--muted,#64748b);line-height:1.8;}
.gs-chips{display:flex;flex-wrap:wrap;gap:7px;padding:4px 8px 6px;}
.gs-chip{border:1px solid #e2e8f0;background:var(--surface-2,#f8fafc);color:inherit;font-family:inherit;font-size:13px;font-weight:700;padding:8px 11px;border-radius:9px;cursor:pointer;min-height:38px;}
.gs-chip:hover,.gs-chip:active{background:rgba(37,99,235,.12);border-color:#93c5fd;color:#1d4ed8;}
.gs-chip .gs-code{margin-left:3px;font-weight:500;}
#gs-foot{padding:9px 14px;border-top:1px solid var(--line,#e2e8f0);font-size:11.5px;color:var(--muted,#64748b);line-height:1.6;}
@media (max-width:640px){
  .gs-meta{display:none;}
  #gs-mask{padding:2vh 6px 8px;}
  #gs-panel{max-height:94vh;border-radius:13px;}
  .gs-name{font-size:15.5px;}
  .gs-row{padding:12px 8px;}
  #gs-foot{display:none;}
  .gs-open-btn{min-height:40px;padding:8px 12px;font-size:13px;}
}
</style>
"""

_HTML = """
<div id="gs-mask" aria-hidden="true">
  <div id="gs-panel" role="dialog" aria-label="搜索股票">
    <div id="gs-head">
      <span id="gs-ic">🔎</span>
      <input id="gs-input" type="search" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false"
             placeholder="输入股票名称 / 6位代码 / 拼音首字母，如 光大银行、601818、邮储银行、茅台" />
      <button id="gs-close" type="button" title="关闭 (Esc)">✕</button>
    </div>
    <div id="gs-body"></div>
    <div id="gs-foot">全部 A 股（5568 只）本地即搜即出：池内标的直达研报，池外 A 股去首页即时诊股；港股/美股自动补充联想 · <a id="gs-cloud-link" href="cloud_report.html" style="font-weight:800;">☁️ 云端生成完整研报</a> · 快捷键 Ctrl / ⌘ + K</div>
  </div>
</div>
"""

_JS = r"""
<script>
(function(){
  if (window.__AS_SEARCH_READY) return; window.__AS_SEARCH_READY = true;
  var POOL = window.__AS_POOL || [];
  var DIR = window.__AS_DIR || [];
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
  function normQ(s){
    s = String(s == null ? '' : s);
    try { s = s.normalize('NFKC'); } catch(e){}
    return s.replace(/[\u200B-\u200D\uFEFF]/g, '').replace(/\s+/g, ' ').trim();
  }
  function qaCode(code){
    code = String(code || '');
    if (/^[69]/.test(code)) return 'sh' + code;
    if (/^[03]/.test(code)) return 'sz' + code;
    if (/^[48]/.test(code)) return 'bj' + code;
    return 'sh' + code;
  }

  var poolMap = {};
  for (var i = 0; i < POOL.length; i++) { poolMap[poolKey(POOL[i].m, POOL[i].s)] = POOL[i]; }
  var topPool = POOL.slice().sort(function(a, b){ return (b.sc || 0) - (a.sc || 0); }).slice(0, 12);

  function rowPool(p){
    var sc = (p.sc == null || p.sc === '') ? '' : Number(p.sc).toFixed(1);
    return '<div class="gs-row" data-href="' + esc(BASE + p.h) + '">'
      + '<span class="gs-badge gs-b-in">池内研报</span>'
      + '<span class="gs-name">' + esc(p.n) + '</span>'
      + '<span class="gs-code">' + esc(p.s) + ' · ' + esc(mktCn(p.m)) + '</span>'
      + '<span class="gs-meta">' + esc(p.r || '') + (sc ? ' · ' + sc + '分' : '') + '</span>'
      + '<span class="gs-arrow">看研报 ›</span></div>';
  }
  function rowDir(d){
    return '<div class="gs-row" data-qa="' + esc(qaCode(d[0])) + '">'
      + '<span class="gs-badge gs-b-a">A股</span>'
      + '<span class="gs-name">' + esc(d[1]) + '</span>'
      + '<span class="gs-code">' + esc(d[0]) + '</span>'
      + '<span class="gs-meta">全市场 · 现场诊股</span>'
      + '<span class="gs-arrow">去诊股 ›</span></div>';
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
    var html = '<div class="gs-sec">常用池内标的（点一下直接看研报）</div><div class="gs-chips">'
      + topPool.map(function(p){
          return '<button type="button" class="gs-chip" data-fill="' + esc(p.n) + '">' + esc(p.n)
            + ' <span class="gs-code">' + esc(p.s) + '</span></button>';
        }).join('')
      + '</div><div class="gs-empty" style="padding-top:4px;">输入股票名称、6 位代码或拼音首字母开始搜索<br>全 A 股都能搜到：本地目录 5568 只，不依赖手机浏览器加载外部脚本。</div>';
    body.innerHTML = html;
  }

  var _scored = {};
  function matchOne(q, rev, name, code, py){
    var n = String(name || '').toLowerCase();
    var c = String(code || '').toLowerCase();
    var p = String(py || '').toLowerCase();
    var ql = q.toLowerCase();
    if (c === ql) return 100;
    if (n === ql || n === rev) return 96;
    if (n.indexOf(ql) === 0 || n.indexOf(rev) === 0) return 88;
    if (c.indexOf(ql) === 0) return 82;
    if (n.indexOf(ql) >= 0 || n.indexOf(rev) >= 0) return 72;
    if (p && p.indexOf(ql) === 0) return 62;
    if (p && p.indexOf(ql) >= 0) return 52;
    // 兜底：手机输入法偶尔把字序弄乱（如“大银行光”），同字异序也判命中
    if (ql.length >= 2 && n.length === ql.length){
      var a = ql.split('').sort().join(''), b = n.split('').sort().join('');
      if (a === b) return 45;
    }
    return -1;
  }
  function localSearch(raw){
    var q = normQ(raw);
    if (!q) return {pool: [], dir: []};
    var rev = q.split('').reverse().join('');
    var poolHits = [], dirHits = [];
    for (var i = 0; i < POOL.length; i++) {
      var p = POOL[i];
      var sc = matchOne(q, rev, p.n, p.s, p.py);
      if (sc >= 0) { _scored[poolKey(p.m, p.s)] = sc + 5; poolHits.push({p: p, sc: sc + 5}); }
    }
    poolHits.sort(function(a, b){ return (b.sc - a.sc) || ((b.p.sc || 0) - (a.p.sc || 0)); });
    var seen = {};
    for (var k = 0; k < poolHits.length; k++) seen[poolKey(poolHits[k].p.m, poolHits[k].p.s)] = 1;
    for (var j = 0; j < DIR.length; j++) {
      var d = DIR[j];
      if (!d || !d[0] || !d[1]) continue;
      if (poolMap[poolKey('A', d[0])] || seen[poolKey('A', d[0])]) continue;
      var sc2 = matchOne(q, rev, d[1], d[0], d[2]);
      if (sc2 >= 0) dirHits.push({d: d, sc: sc2});
    }
    dirHits.sort(function(a, b){ return (b.sc - a.sc) || String(a.d[0]).localeCompare(String(b.d[0])); });
    return {pool: poolHits.slice(0, 16), dir: dirHits.slice(0, 20)};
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
      var code = rawCode, tc = '';
      if (m === 'A') { code = rawCode; tc = mkt + rawCode; }
      else if (m === 'HK') { code = ('00000' + rawCode).slice(-5); tc = 'hk' + code; }
      else { code = rawCode.split('.')[0].toUpperCase(); tc = 'us' + code; }
      out.push({ m: m, code: code, n: nm, tc: tc, type: typ });
    });
    var rank = { A: 0, HK: 1, US: 2 };
    out.sort(function(a, b){ return (rank[a.m] || 0) - (rank[b.m] || 0); });
    return out;
  }

  var remoteSeq = 0;
  function loadRemote(q, myId, holder){
    var token = ++remoteSeq;
    var sc = document.createElement('script');
    var done = false;
    try { window.v_hint = ''; } catch (e) {}
    sc.charset = 'gbk';
    sc.src = 'https://smartbox.gtimg.cn/s3/?v=2&t=all&q=' + encodeURIComponent(q) + '&_t=' + Date.now();
    function finish(ok){
      if (done) return; done = true;
      try { sc.remove(); } catch(e){}
      if (myId !== reqId || token !== remoteSeq) return;
      if (!holder || !document.body.contains(holder)) return;
      if (!ok){
        holder.innerHTML = '<div class="gs-sec">港股 / 美股联想</div><div class="gs-empty">外部联想暂不可用（不影响 A 股搜索）。A 股可直接输入 6 位代码，港股/美股可到首页「即时诊股」输入代码。</div>';
        return;
      }
      var rows = parseRemote(window.v_hint);
      var seen = {};
      for (var k = 0; k < DIR.length; k++) seen[DIR[k][0]] = 1;
      var html = '';
      rows.forEach(function(c){
        if (c.m === 'A' && seen[c.code]) return; // A 股已由本地全目录覆盖
        if (poolMap[poolKey(c.m, c.code)]) { html += rowPool(poolMap[poolKey(c.m, c.code)]); return; }
        html += rowRemote(c);
      });
      holder.innerHTML = html ? ('<div class="gs-sec">港股 / 美股 / 其它</div>' + html) : '';
    }
    sc.onload = function(){ finish(true); };
    sc.onerror = function(){ finish(false); };
    setTimeout(function(){ finish(false); }, 4500);
    document.head.appendChild(sc);
  }

  var reqId = 0, timer = null;
  var cloudLink = document.getElementById('gs-cloud-link');
  function updateCloudLink(){
    if (!cloudLink) return;
    var v = normQ(input.value);
    cloudLink.href = BASE + 'cloud_report.html' + (v ? '?q=' + encodeURIComponent(v) : '');
  }
  // 页面一加载就按当前目录层级（根目录/ sectors/ 子目录）修正静态 href，避免子目录下点进 404
  updateCloudLink();

  function doQuery(raw){
    updateCloudLink();
    var q = normQ(raw);
    if (!q) { renderDefault(); return; }
    var myId = ++reqId;
    var lm = localSearch(q);
    var html = '';
    if (lm.pool.length || lm.dir.length){
      html += '<div class="gs-sec">找到 ' + (lm.pool.length + lm.dir.length) + ' 只股票（点一下打开）</div>';
      html += lm.pool.map(function(x){ return rowPool(x.p); }).join('');
      html += lm.dir.map(function(x){ return rowDir(x.d); }).join('');
    } else {
      html += '<div class="gs-sec">本地 A 股目录没有匹配「' + esc(q) + '」</div>'
        + '<div class="gs-empty" style="padding:8px 12px;">正在查港股 / 美股联想…<br>如果是 A 股，请检查名称或直接输入 6 位代码（例如 601818）。</div>';
    }
    html += '<div id="gs-remote"></div>';
    body.innerHTML = html;
    // 本地 A 股已命中时不再等外部脚本（手机浏览器更稳）；没命中或像英文代码时才查外部联想
    var hasLocal = lm.pool.length || lm.dir.length;
    if (!hasLocal) loadRemote(q, myId, document.getElementById('gs-remote'));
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
      doQuery(input.value);
      return;
    }
    var row = t.closest('.gs-row');
    if (row) goRow(row);
  });

  var composing = false;
  function scheduleQuery(){
    clearTimeout(timer);
    timer = setTimeout(function(){
      if (composing) return;
      doQuery(input.value);
    }, 240);
  }
  input.addEventListener('compositionstart', function(){ composing = true; });
  input.addEventListener('compositionend', function(){ composing = false; scheduleQuery(); });
  input.addEventListener('input', function(){ if (composing) return; scheduleQuery(); });
  input.addEventListener('keydown', function(e){
    if (e.key !== 'Enter' || e.isComposing || composing) return;
    e.preventDefault();
    var first = body.querySelector('.gs-row');
    if (first) { goRow(first); return; }
    var q = normQ(input.value);
    if (q) gotoQa(q);
  });

  var lastFocus = null;
  function openStockSearch(q){
    lastFocus = document.activeElement;
    mask.classList.add('gs-on');
    input.value = (q === undefined || q === null) ? '' : String(q);
    setTimeout(function(){
      try {
        input.focus();
        // 不再 input.select()：手机输入法全选后直接打字容易把字序弄反
        var len = input.value.length;
        if (input.setSelectionRange) input.setSelectionRange(len, len);
      } catch (e) {}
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
    py_map = _load_py_map()
    items: List[Dict[str, Any]] = []
    for s in stocks or []:
        href = str(s.get("report_href") or "")
        if not href or not s.get("name"):
            continue
        try:
            score = round(float(s.get("overall_score") or 0), 1)
        except Exception:
            score = 0.0
        sym = str(s.get("symbol") or "")
        items.append(
            {
                "n": str(s.get("name") or ""),
                "s": sym,
                "m": str(s.get("market") or ""),
                "h": href,
                "r": str(s.get("rating") or ""),
                "sc": score,
                "py": py_map.get(sym, ""),
            }
        )
    return items


def write_search_data_asset(
    out_root: Path,
    pool: Sequence[Dict[str, Any]],
    directory: Sequence[Sequence[str]] | None = None,
) -> Path:
    """把全池搜索数据写到全站共享的静态 JS，避免每页内联约 130KB 重复数据。"""
    if directory is None:
        directory = _load_directory()
    pool_json = json.dumps(list(pool), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    dir_json = json.dumps([list(x) for x in directory], ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    asset = Path(out_root) / "assets" / "as_search_pool.js"
    asset.parent.mkdir(parents=True, exist_ok=True)
    asset.write_text(
        "window.__AS_POOL=" + pool_json + ";window.__AS_DIR=" + dir_json + ";\n",
        encoding="utf-8",
    )
    try:
        from .readability import write_readability_asset

        write_readability_asset(Path(out_root))
    except Exception:
        pass
    return asset


def render_search_overlay(
    pool: Sequence[Dict[str, Any]],
    base: str = "",
    directory: Sequence[Sequence[str]] | None = None,
    external_data: bool = True,
) -> str:
    """生成可注入页面的搜索浮层片段（CSS + HTML + JS）。base 为页面到站点根的前缀（"" 或 "../"）。"""
    if directory is None:
        directory = _load_directory()
    if external_data:
        prelude = (
            "<script>window.__AS_BASE=" + json.dumps(base) + ";</script>\n"
            + '<script src="' + base + 'assets/as_search_pool.js"></script>\n'
            + '<script src="' + base + 'assets/readability.js" defer data-as-readability="1"></script>\n'
        )
    else:
        pool_json = json.dumps(list(pool), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        dir_json = json.dumps([list(x) for x in directory], ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        prelude = (
            "<script>window.__AS_POOL=" + pool_json + ";window.__AS_BASE=" + json.dumps(base)
            + ";window.__AS_DIR=" + dir_json + ";</script>\n"
        )
    return _CSS + _HTML + "\n" + prelude + _JS


def apply_search_overlay(out_root: Path, stocks: Sequence[Dict[str, Any]]) -> int:
    """构建末尾把 `<!--AS_SEARCH-->` 占位符替换成搜索浮层，返回注入页数。"""
    targets = sorted(out_root.glob("*.html"))
    sec_dir = out_root / "sectors"
    if sec_dir.is_dir():
        targets += sorted(sec_dir.glob("*.html"))
    matched: List[Tuple[Path, str]] = []
    for path in targets:
        try:
            txt = path.read_text(encoding="utf-8")
        except Exception:
            continue
        if SEARCH_PLACEHOLDER in txt:
            matched.append((path, txt))
    if not matched:
        return 0
    pool = build_pool_search(stocks)
    directory = _load_directory()
    write_search_data_asset(out_root, pool, directory)
    cache: Dict[str, str] = {}
    count = 0
    for path, txt in matched:
        base = "../" if path.parent == sec_dir else ""
        if base not in cache:
            cache[base] = render_search_overlay(pool, base, directory)
        path.write_text(txt.replace(SEARCH_PLACEHOLDER, cache[base], 1), encoding="utf-8")
        count += 1
    return count


def patch_existing_search_overlay(out_root: Path, stocks: Sequence[Dict[str, Any]]) -> int:
    """把已构建页面里旧的搜索浮层替换为新版（无需整站重建）。

    旧浮层起于 `<style>\n.gs-open-btn`，止于页面末尾 `</body>` 前最后一个 `</script>`。
    """
    import re
    pool = build_pool_search(stocks)
    directory = _load_directory()
    write_search_data_asset(out_root, pool, directory)
    cache: Dict[str, str] = {}
    count = 0
    targets = sorted(out_root.glob("*.html"))
    sec_dir = out_root / "sectors"
    if sec_dir.is_dir():
        targets += sorted(sec_dir.glob("*.html"))
    pat = re.compile(r"\n<style>\n\.gs-open-btn[\s\S]*?renderDefault\(\);\s*\}\)\(\);\s*</script>")
    for path in targets:
        try:
            txt = path.read_text(encoding="utf-8")
        except Exception:
            continue
        if not pat.search(txt):
            continue
        base = "../" if path.parent == sec_dir else ""
        if base not in cache:
            cache[base] = render_search_overlay(pool, base, directory)
        new_txt, n = pat.subn(lambda _m: "\n" + cache[base] + "\n", txt, count=1)
        if n:
            path.write_text(new_txt, encoding="utf-8")
            count += 1
    return count