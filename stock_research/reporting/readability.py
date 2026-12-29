"""全站可读性增强：长页面折叠 + 长表格收起 + 首页分页样式。

页面生成后由 `inject_readability_scripts` 幂等地给所有 HTML 注入共享脚本
`assets/readability.js`。脚本只做纯前端渐进增强，不改动数据与计算逻辑。
"""

from __future__ import annotations

from pathlib import Path

_READABILITY_JS = r"""/* AlphaScope 全站可读性增强：长表格折叠 / 长页面分区折叠 / 研报深度卡片折叠 */
(function () {
  'use strict';
  if (window.__AS_READABILITY_LOADED__) return;
  window.__AS_READABILITY_LOADED__ = true;

  var CSS = [
    '.as-pager{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px;padding:12px 4px 4px;font-size:12.5px;color:var(--muted,#475569);}',
    '.as-pager .as-pg-info{font-weight:600;}',
    '.as-pager select{margin:0 4px;padding:3px 6px;border:1px solid var(--line,#cbd5e1);border-radius:7px;background:var(--surface,#fff);color:inherit;font-weight:700;font-size:12px;}',
    '.as-pager .as-pg-btns{display:flex;flex-wrap:wrap;align-items:center;gap:5px;}',
    '.as-pg-btn{min-width:30px;height:30px;padding:0 9px;border:1px solid var(--line,#dbe2ea);border-radius:8px;background:var(--surface,#fff);color:var(--text,#334155);font-weight:700;font-size:12px;cursor:pointer;line-height:1;}',
    '.as-pg-btn:hover:not(:disabled){border-color:#0f766e;color:#0f766e;}',
    '.as-pg-btn.on{background:#0f766e;border-color:#0f766e;color:#fff;}',
    '.as-pg-btn:disabled{opacity:.42;cursor:not-allowed;}',
    '.as-pg-dots{padding:0 3px;color:#94a3b8;font-weight:700;}',
    '.as-fold{margin:10px 0;border:1px solid var(--line,rgba(148,163,184,.35));border-radius:12px;background:var(--surface,#fff);overflow:hidden;}',
    '.as-fold>summary{list-style:none;cursor:pointer;display:flex;align-items:center;gap:8px;padding:11px 14px;font-weight:800;font-size:13.5px;line-height:1.45;color:var(--text,#0f172a);background:var(--surface-2,#f8fafc);}',
    '.as-fold>summary::-webkit-details-marker{display:none;}',
    '.as-fold>summary::before{content:"▸";flex:0 0 auto;color:#64748b;font-size:12px;transition:transform .15s ease;}',
    '.as-fold[open]>summary::before{transform:rotate(90deg);}',
    '.as-fold>summary .as-fold-title{flex:1;min-width:0;}',
    '.as-fold>summary .as-fold-hint{font-size:11px;font-weight:700;color:var(--muted,#64748b);white-space:nowrap;}',
    '.as-fold[open]>summary{border-bottom:1px solid var(--line,#e5e9f0);}',
    '.as-fold>.as-fold-body{padding:12px 14px;}',
    '.as-fold>.as-fold-body>.card{border:0!important;box-shadow:none!important;margin:0!important;padding:0!important;background:transparent!important;}',
    '.as-fold>.as-fold-body>section.sec{margin:0!important;padding:0!important;border:0!important;box-shadow:none!important;background:transparent!important;}',
    '.as-fold>.as-fold-body>section.sec>.sec-head{padding-left:0!important;padding-right:0!important;}',
    '.as-fold-more td{text-align:center!important;padding:10px!important;background:var(--surface-2,#f8fafc)!important;}',
    '.as-fold-more button{border:1px solid var(--line,#cbd5e1);border-radius:8px;background:var(--surface,#fff);padding:5px 14px;font-size:12px;font-weight:700;color:#0f766e;cursor:pointer;}',
    '.as-fold-more button:hover{border-color:#0f766e;}',
    '.mon-control-row{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:10px;}',
    '.mon-control-row .mon-quick{margin-bottom:0;}',
    '.mon-actions{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-left:auto;}',
    '.mon-sel{height:32px;padding:0 8px;border:1px solid var(--line,#cbd5e1);border-radius:8px;background:var(--surface,#fff);color:var(--ink,#334155);font-size:12px;font-weight:600;outline:none;cursor:pointer;}',
    '.mon-thres{position:relative;font-size:12px;}',
    '.mon-thres>summary{cursor:pointer;list-style:none;height:32px;display:inline-flex;align-items:center;gap:4px;padding:0 9px;border:1px solid var(--line,#cbd5e1);border-radius:8px;font-weight:700;background:var(--surface,#fff);color:var(--muted,#475569);}',
    '.mon-thres>summary::-webkit-details-marker{display:none;}',
    '.mon-thres[open]>summary{border-color:var(--brand,#0f766e);color:var(--brand,#0f766e);}',
    '.mon-thres-body{position:absolute;right:0;top:38px;z-index:30;background:var(--surface,#fff);border:1px solid var(--line,#cbd5e1);border-radius:10px;padding:10px 12px;box-shadow:0 8px 24px rgba(15,23,42,.12);display:flex;flex-direction:column;gap:8px;min-width:210px;}',
    '.mon-count-hint{font-size:12px;color:var(--muted,#64748b);margin:0 0 8px;line-height:1.6;}',
    '.mon-table-card{border:1px solid var(--line,#e2e8f0);border-radius:12px;overflow:hidden;background:var(--surface,#fff);}',
    '.mon-table-head{display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;padding:10px 14px;background:var(--th-bg,#f8fafc);border-bottom:1px solid var(--line,#e2e8f0);font-size:13px;font-weight:800;}',
    '.mon-table-head .muted{font-weight:600;font-size:11.5px;}',
    '.mon-reason{white-space:normal;min-width:220px;font-size:12px;line-height:1.55;color:var(--ink-2,#475569);}',
    '.mon-pager{margin-top:10px;display:none;}',
    '.mon-more{margin-top:14px;border:1px solid var(--line,#e2e8f0);border-radius:12px;background:var(--surface,#fff);overflow:hidden;}',
    '.mon-more>summary{cursor:pointer;list-style:none;padding:10px 14px;font-size:12.5px;font-weight:700;color:var(--muted,#475569);}',
    '.mon-more>summary::-webkit-details-marker{display:none;}',
    '.mon-more>summary::before{content:"▸";margin-right:6px;color:#94a3b8;}',
    '.mon-more[open]>summary::before{display:inline-block;transform:rotate(90deg);}',
    '@media (max-width:640px){.mon-actions{margin-left:0;width:100%;}.mon-sel{flex:1;min-width:110px;}.mon-thres-body{right:auto;left:0;}}',
    '@media (max-width:640px){.as-pager{justify-content:center;}.as-pager .as-pg-info{width:100%;text-align:center;}.as-fold>summary{padding:10px 12px;font-size:13px;}.as-fold>.as-fold-body{padding:10px 10px;}}'
  ].join('\n');

  function injectCSS() {
    if (document.getElementById('as-readable-css')) return;
    var st = document.createElement('style');
    st.id = 'as-readable-css';
    st.textContent = CSS;
    (document.head || document.documentElement).appendChild(st);
  }

  function makeFold(title, hint, cls) {
    var d = document.createElement('details');
    d.className = 'as-fold' + (cls ? ' ' + cls : '');
    var s = document.createElement('summary');
    var t = document.createElement('span');
    t.className = 'as-fold-title';
    t.textContent = title;
    var h = document.createElement('span');
    h.className = 'as-fold-hint';
    h.textContent = hint || '点击展开';
    s.appendChild(t);
    s.appendChild(h);
    var b = document.createElement('div');
    b.className = 'as-fold-body';
    d.appendChild(s);
    d.appendChild(b);
    d.addEventListener('toggle', function () {
      if (d.open) {
        setTimeout(function () {
          try {
            if (window.Plotly && Plotly.Plots && Plotly.Plots.resize) {
              Array.prototype.forEach.call(d.querySelectorAll('.js-plotly-plot'), function (el) {
                if (el.offsetWidth > 0) Plotly.Plots.resize(el);
              });
            }
            window.dispatchEvent(new Event('resize'));
          } catch (e) {}
        }, 100);
      }
    });
    return d;
  }

  function cleanText(el, maxLen) {
    if (!el) return '';
    var txt = (el.textContent || '').replace(/\s+/g, ' ').trim();
    if (maxLen && txt.length > maxLen) txt = txt.slice(0, maxLen) + '…';
    return txt;
  }

  /* 1) 研报页：默认只展开前 3 个核心卡片，其余深度模块折叠 */
  function initReportFolding() {
    var panels = document.querySelectorAll('.tab-panel');
    if (!panels.length) return;
    Array.prototype.forEach.call(panels, function (panel) {
      if (panel.dataset.asFolded === '1') return;
      panel.dataset.asFolded = '1';
      var cards = [];
      Array.prototype.forEach.call(panel.children, function (el) {
        if (el && el.classList && el.classList.contains('card') && el.tagName !== 'DETAILS') cards.push(el);
      });
      var keep = panel.id === 'panel-overview' ? 3 : 1;
      cards.forEach(function (card, idx) {
        if (idx < keep) return;
        var heading = card.querySelector('h2,h3,.card-title,.sec-title,.quick-title');
        var title = cleanText(heading, 72) || '展开详情';
        var fold = makeFold(title, '点击展开', 'as-fold-report');
        card.parentNode.insertBefore(fold, card);
        fold.querySelector('.as-fold-body').appendChild(card);
      });
    });
    var toggleAll = document.getElementById('btn-toggle-all');
    if (toggleAll && !toggleAll.dataset.asFoldBound) {
      toggleAll.dataset.asFoldBound = '1';
      toggleAll.addEventListener('click', function () {
        var open = document.body.classList.contains('show-all');
        Array.prototype.forEach.call(document.querySelectorAll('details.as-fold-report'), function (d) { d.open = open; });
      });
    }
  }

  function revealHashTarget() {
    try {
      var id = decodeURIComponent((location.hash || '').slice(1));
      if (!id) return;
      var el = document.getElementById(id);
      if (!el) return;
      var det = el.closest ? el.closest('details.as-fold') : null;
      while (det) {
        det.open = true;
        det = det.parentElement && det.parentElement.closest ? det.parentElement.closest('details.as-fold') : null;
      }
    } catch (e) {}
  }

  /* 2) 按标题分组的长章节折叠（capital / horizons 等） */
  function foldSectionGroups(root, headingSel, foldPredicate, stopSel) {
    if (!root || root.dataset.asSecFolded === '1') return;
    var headings = Array.prototype.slice.call(root.children).filter(function (el) { return el.matches && el.matches(headingSel); });
    if (!headings.length) return;
    root.dataset.asSecFolded = '1';
    var children = Array.prototype.slice.call(root.children);
    var group = [];
    var currentIdx = -1;
    function flush() {
      if (group.length && currentIdx >= 0 && foldPredicate(currentIdx)) {
        var first = group[0];
        var title = cleanText(first, 72) || '展开查看';
        var fold = makeFold(title, '点击展开', 'as-fold-sec');
        root.insertBefore(fold, first);
        var body = fold.querySelector('.as-fold-body');
        group.forEach(function (el) { body.appendChild(el); });
      }
      group = [];
    }
    children.forEach(function (el) {
      if (el.classList && el.classList.contains('as-fold')) return;
      if (stopSel && el.matches && el.matches(stopSel)) { flush(); currentIdx = -1; return; }
      if (el.matches && el.matches(headingSel)) { flush(); currentIdx += 1; group = [el]; return; }
      if (currentIdx >= 0) group.push(el);
    });
    flush();
  }

  function initSectionFolding() {
    // 3000万方案页：保留顶部总览 + 建仓总表，其余执行/做T/分红/模拟/风控章节折叠
    var cp = document.querySelector('.cp-wrap');
    if (cp && cp.querySelector(':scope > .cp-h2')) {
      foldSectionGroups(cp, '.cp-h2', function (idx) { return idx >= 1; }, '.cp-lim,.cp-foot');
    }
    // 三视角页：保留三个视角主榜 + 全池总表，折叠分歧榜与附录历史验证
    var hz = document.querySelector('.hz-wrap');
    if (hz && hz.querySelector(':scope > .hz-h2')) {
      foldSectionGroups(hz, '.hz-h2', function (idx) { return idx === 3 || idx === 5; }, '.hz-lim,.hz-foot');
    }
    // 策略验证页：保留前两节（完成情况 + 数据体检），其余验证明细折叠
    var secs = document.querySelectorAll('main.wrap > section.sec');
    if (secs.length > 2) {
      Array.prototype.forEach.call(secs, function (sec, idx) {
        if (idx < 2 || sec.dataset.asFolded === '1') return;
        sec.dataset.asFolded = '1';
        var head = sec.querySelector('.sec-head');
        var title = cleanText(head, 78) || '展开查看验证明细';
        var fold = makeFold(title, '点击展开', 'as-fold-sec');
        sec.parentNode.insertBefore(fold, sec);
        fold.querySelector('.as-fold-body').appendChild(sec);
      });
    }
  }

  /* 3) 长表格默认只显示前 10 行，其余点击展开 */
  function foldLongTables() {
    var tables = document.querySelectorAll('table');
    Array.prototype.forEach.call(tables, function (table) {
      if (table.id === 'main-table') return;
      if (table.closest && table.closest('.rt-modal,.vt-modal,.modal,[data-no-fold]')) return;
      var tbody = table.tBodies && table.tBodies[0];
      if (!tbody) return;
      if (tbody.dataset.asTableFold === '1' && tbody.querySelector('tr.as-fold-more')) return;
      var rows = Array.prototype.slice.call(tbody.rows).filter(function (r) {
        return !r.classList.contains('as-fold-more') && r.style.display !== 'none';
      });
      if (rows.length <= 12) return;
      var LIMIT = 10;
      rows.forEach(function (r, i) { if (i >= LIMIT) r.style.display = 'none'; });
      var more = document.createElement('tr');
      more.className = 'as-fold-more';
      var td = document.createElement('td');
      td.colSpan = Math.max(1, (table.tHead && table.tHead.rows[0] && table.tHead.rows[0].cells.length) || (rows[0] && rows[0].cells.length) || 1);
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.textContent = '展开全部（共 ' + rows.length + ' 行）';
      btn.addEventListener('click', function () {
        rows.forEach(function (r) { r.style.display = ''; });
        more.style.display = 'none';
        try { window.dispatchEvent(new Event('resize')); } catch (e) {}
      });
      td.appendChild(btn);
      more.appendChild(td);
      tbody.appendChild(more);
      tbody.dataset.asTableFold = '1';
    });
  }

  function watchDynamicTables() {
    var targets = document.querySelectorAll('#hbody');
    if (!targets.length || typeof MutationObserver === 'undefined') return;
    Array.prototype.forEach.call(targets, function (el) {
      if (el.dataset.asWatch === '1') return;
      el.dataset.asWatch = '1';
      var timer = null;
      var obs = new MutationObserver(function () {
        clearTimeout(timer);
        timer = setTimeout(foldLongTables, 60);
      });
      obs.observe(el, { childList: true });
    });
  }

  function init() {
    injectCSS();
    initReportFolding();
    initSectionFolding();
    foldLongTables();
    watchDynamicTables();
    revealHashTarget();
    window.addEventListener('hashchange', revealHashTarget);
    setTimeout(foldLongTables, 450);
    setTimeout(foldLongTables, 1400);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
"""


def write_readability_asset(out_root: Path) -> Path:
    """写入全站共享的可读性增强脚本。"""
    asset = Path(out_root) / "assets" / "readability.js"
    asset.parent.mkdir(parents=True, exist_ok=True)
    asset.write_text(_READABILITY_JS, encoding="utf-8")
    return asset


def inject_readability_scripts(out_root: Path) -> int:
    """只给遗留静态研报页（docs/reports/*.html 与 docs/ai_plan.html）幂等注入可读性脚本，
    绝不修改 Nuxt SSG 预渲染页面，避免 Vue hydration 冲突。
    """
    out_root = Path(out_root)
    write_readability_asset(out_root)
    targets: list[Path] = []
    reports_dir = out_root / "reports"
    if reports_dir.exists():
        targets.extend(sorted(reports_dir.glob("*.html")))
    ai_plan_legacy = out_root / "ai_plan.html"
    if ai_plan_legacy.exists():
        targets.append(ai_plan_legacy)

    count = 0
    for path in targets:
        try:
            txt = path.read_text(encoding="utf-8")
        except Exception:
            continue
        if "assets/readability.js" in txt or "/_nuxt/" in txt:
            continue
        rel = path.relative_to(out_root)
        prefix = "../" * (len(rel.parts) - 1)
        tag = '<script src="' + prefix + 'assets/readability.js" defer data-as-readability="1"></script>\n'
        idx = txt.rfind("</body>")
        if idx >= 0:
            txt = txt[:idx] + tag + txt[idx:]
        else:
            txt += tag
        path.write_text(txt, encoding="utf-8")
        count += 1
    return count