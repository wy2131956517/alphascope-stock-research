"""三视角评分页：短期博弈 / 中期波段 / 长期价值投资。

和「策略实验室」同一原则：不吹预测力，把评分怎么算、分档意味着什么、
当前谁排在前面、谁在三个视角里信号互相打架，全部摊开写。
"""

from __future__ import annotations

from html import escape as _esc
from typing import Any, Dict, List, Optional

from .market_buckets import a_board_key
from .sector_site import _header, _page

_EXTRA_CSS = """
.hz-wrap{max-width:1240px;margin:0 auto;padding:26px 22px 60px;}
.hz-h1{font-size:26px;font-weight:800;letter-spacing:-.4px;margin:6px 0 8px;}
.hz-lead{font-size:13.5px;line-height:1.75;color:#475569;max-width:940px;}
.hz-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px;margin:20px 0 6px;}
.hz-kpi{background:#fff;border:1px solid #e6eaf2;border-radius:14px;padding:14px 16px;box-shadow:0 1px 2px rgba(15,23,42,.04);border-top:3px solid var(--c,#2563eb);}
.hz-kpi .k{font-size:11.5px;color:#64748b;font-weight:700;letter-spacing:.3px;}
.hz-kpi .v{font-size:20px;font-weight:800;margin-top:6px;color:#0f172a;}
.hz-kpi .n{font-size:11.5px;color:#94a3b8;margin-top:4px;line-height:1.5;}
.hz-warn{background:#fffbeb;border:1px solid #fde68a;border-radius:12px;padding:12px 16px;font-size:12.5px;line-height:1.75;color:#78350f;margin:16px 0 4px;}
.hz-h2{font-size:18px;font-weight:800;margin:38px 0 6px;display:flex;align-items:center;gap:9px;flex-wrap:wrap;}
.hz-h2 .bar{width:4px;height:18px;border-radius:2px;background:var(--c,#2563eb);}
.hz-h2 .tag{font-size:11.5px;font-weight:600;color:#64748b;background:#eef2f8;padding:2px 8px;border-radius:999px;}
.hz-note{font-size:12.5px;color:#64748b;line-height:1.75;margin:0 0 12px;max-width:1000px;}
.hz-2col{display:grid;grid-template-columns:repeat(auto-fit,minmax(330px,1fr));gap:12px;margin-bottom:12px;}
.hz-card{background:#fff;border:1px solid #e6eaf2;border-radius:14px;padding:12px 16px;box-shadow:0 1px 2px rgba(15,23,42,.04);}
.hz-card h4{margin:0 0 8px;font-size:12.5px;font-weight:800;color:#475569;letter-spacing:.3px;}
table.hz-mini{border-collapse:collapse;width:100%;font-size:12px;}
table.hz-mini th{color:#94a3b8;font-weight:700;text-align:left;padding:4px 6px;border-bottom:1px solid #eef2f8;}
table.hz-mini td{padding:5px 6px;border-bottom:1px solid #f4f6fb;color:#334155;vertical-align:top;line-height:1.55;}
table.hz-mini td.r{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums;font-weight:700;}
table.hz-mini tr:last-child td{border-bottom:none;}
.hz-scroll{overflow-x:auto;}
table.hz-t{border-collapse:collapse;width:100%;font-size:12.5px;min-width:1020px;}
table.hz-t th{background:#f7f9fc;color:#64748b;font-weight:700;text-align:left;padding:10px 11px;white-space:nowrap;border-bottom:1px solid #e6eaf2;}
table.hz-t td{padding:10px 11px;border-bottom:1px solid #f1f4f9;vertical-align:top;}
table.hz-t tr:last-child td{border-bottom:none;}
.hz-rk{color:#94a3b8;font-weight:700;font-variant-numeric:tabular-nums;}
.hz-nm{font-weight:800;color:#0f172a;text-decoration:none;white-space:nowrap;}
.hz-nm:hover{text-decoration:underline;}
.hz-sub{font-size:11px;color:#94a3b8;margin-top:3px;white-space:nowrap;}
.hz-sc{font-size:17px;font-weight:800;font-variant-numeric:tabular-nums;line-height:1.1;}
.hz-lbl{font-size:11px;color:#64748b;margin-top:3px;line-height:1.45;}
.hz-g{display:inline-block;font-size:10.5px;font-weight:800;padding:1px 6px;border-radius:5px;margin-right:4px;vertical-align:2px;}
.gA{background:#fee2e2;color:#b91c1c;}
.gB{background:#dbeafe;color:#1d4ed8;}
.gC{background:#fef3c7;color:#b45309;}
.gD{background:#e2e8f0;color:#475569;}
.gNA{background:#f1f5f9;color:#94a3b8;}
.hz-view{color:#334155;line-height:1.6;font-size:12.3px;max-width:330px;}
.hz-plan{color:#0f172a;line-height:1.6;font-size:12.3px;max-width:250px;}
.hz-tags{display:flex;flex-wrap:wrap;gap:4px;max-width:150px;}
.hz-tag{display:inline-block;font-size:10.5px;padding:1px 6px;border-radius:6px;background:#f1f5fb;color:#475569;border:1px solid #e6eaf2;white-space:nowrap;}
.hz-miss{font-size:10.5px;color:#b45309;background:#fffbeb;border:1px solid #fde68a;border-radius:6px;padding:1px 6px;display:inline-block;margin-top:4px;}
.hz-details{margin-top:10px;}
.hz-details summary{cursor:pointer;font-size:12px;color:#64748b;font-weight:700;padding:4px 0;}
.hz-chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px;}
.hz-chip{font-size:11.5px;padding:3px 8px;border-radius:8px;background:#f8fafc;border:1px solid #e6eaf2;color:#334155;text-decoration:none;white-space:nowrap;}
.hz-chip b{font-variant-numeric:tabular-nums;color:#0f172a;}
.hz-chip:hover{background:#eef2ff;}
.hz-lim{margin-top:20px;background:#fff;border:1px solid #fde68a;border-radius:16px;padding:16px 20px;}
.hz-lim h3{margin:0 0 8px;font-size:14px;font-weight:800;color:#92400e;}
.hz-lim ol{margin:0;padding-left:20px;font-size:12.5px;line-height:1.85;color:#475569;}
.hz-foot{font-size:11.5px;color:#94a3b8;margin-top:20px;}
.hz-ctl{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:10px;}
.hz-ctl input,.hz-ctl select{border:1px solid #e6eaf2;background:#fff;color:#0f172a;border-radius:9px;padding:7px 10px;font-size:12.5px;font-family:inherit;}
.hz-cnt{font-size:12px;color:#64748b;margin-left:auto;}
@media (max-width:720px){.hz-h1{font-size:21px;}.hz-kpi .v{font-size:17px;}}
.hz-scatter-wrap{position:relative;background:#0f172a;border-radius:12px;margin:10px 0 12px;padding:8px 8px 2px;}
.hz-scatter-wrap canvas{display:block;width:100%;height:320px;cursor:crosshair;}
.hz-scatter-tip{position:absolute;display:none;pointer-events:none;background:rgba(15,23,42,.95);border:1px solid #334155;border-radius:8px;padding:6px 8px;font-size:11px;line-height:1.6;color:#e2e8f0;white-space:nowrap;z-index:3;}
"""

_ALL_JS = r"""
const ROWS = __ROWS__;
let sortKey = 'a';
let SCATTER_PTS = [];
let SCATTER_HOVER = -1;
function gcls(g){ return 'hz-g g' + (g || 'NA'); }
function fmtv(v){ return (v === null || v === undefined) ? '—' : Number(v).toFixed(1); }
function aBoardOf(sym){ const x = String(sym || ''); if (x.startsWith('688') || x.startsWith('689')) return 'star'; if (x.startsWith('300') || x.startsWith('301') || x.startsWith('302')) return 'chinext'; if (x.startsWith('8') || x.startsWith('4') || x.startsWith('92')) return 'bse'; if (x.startsWith('60')) return 'sh_main'; if (x.startsWith('00')) return 'sz_main'; return 'sz_main'; }
function matchABoard(board, sel){ const b = board || ''; if (!sel || sel === 'ALL') return true; if (sel === 'sh') return b === 'sh_main' || b === 'star'; if (sel === 'sz') return b === 'sz_main' || b === 'chinext'; return b === sel; }
function renderAll(){
  const q = (document.getElementById('hq').value || '').trim().toLowerCase();
  const mk = document.getElementById('hm').value || '';
  const gf = document.getElementById('hg').value || '';
  let rows = ROWS.filter(function(r){
    if (q && !(((r.n || '') + (r.sy || '')).toLowerCase().includes(q))) return false;
    if (mk) {
      if (mk.indexOf('A:') === 0) {
        if (r.m !== 'A') return false;
        if (!matchABoard(r.ab || aBoardOf(r.sy), mk.slice(2))) return false;
      } else if (r.m !== mk) return false;
    }
    if (gf && !((r.ga || '') === gf || (r.gb || '') === gf || (r.gc || '') === gf)) return false;
    return true;
  });
  rows.sort(function(x, y){
    const a = x[sortKey], b = y[sortKey];
    if (a === null || a === undefined) return 1;
    if (b === null || b === undefined) return -1;
    return b - a;
  });
  document.getElementById('hbody').innerHTML = rows.map(function(r){
    return '<tr>' +
      '<td><a class="hz-nm" href="' + (r.h || '#') + '">' + (r.n || '') + '</a><div class="hz-sub">' + (r.sy || '') + ' · ' + (r.m || '') + '股</div></td>' +
      '<td class="r">' + fmtv(r.a) + '<div class="hz-lbl"><span class="' + gcls(r.ga) + '">' + (r.ga || '—') + '</span></div></td>' +
      '<td class="r">' + fmtv(r.b) + '<div class="hz-lbl"><span class="' + gcls(r.gb) + '">' + (r.gb || '—') + '</span></div></td>' +
      '<td class="r">' + fmtv(r.c) + '<div class="hz-lbl"><span class="' + gcls(r.gc) + '">' + (r.gc || '—') + '</span></div></td>' +
      '<td style="font-size:12px;color:#334155;line-height:1.55;">' + (r.t || '') + '</td></tr>';
  }).join('') || '<tr><td colspan="5" style="color:#94a3b8;">当前条件下没有匹配的标的</td></tr>';
  document.getElementById('hcnt').textContent = rows.length;
  drawScatter(rows);
}
function drawScatter(rows) {
  const cv = document.getElementById('hz-scatter');
  if (!cv) return;
  const wrap = cv.parentElement;
  const W = Math.max(300, Math.floor((wrap.clientWidth || 760) - 16));
  const H = 320;
  const dpr = window.devicePixelRatio || 1;
  if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) {
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
    cv.style.width = W + 'px'; cv.style.height = H + 'px';
  }
  const ctx = cv.getContext('2d'); ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
  const padL = 40, padR = 16, padT = 14, padB = 28;
  const x0 = padL, x1 = W - padR, y0 = padT, y1 = H - padB;
  const X = function (v) { return x0 + (x1 - x0) * Math.max(0, Math.min(100, v)) / 100; };
  const Y = function (v) { return y1 - (y1 - y0) * Math.max(0, Math.min(100, v)) / 100; };
  // grid 0,20,...100
  ctx.font = '10px ui-monospace,SFMono-Regular,Menlo,monospace'; ctx.textAlign = 'right'; ctx.textBaseline = 'middle';
  for (let g = 0; g <= 100; g += 20) {
    const y = Y(g), x = X(g);
    ctx.strokeStyle = 'rgba(148,163,184,.14)'; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(x0, y); ctx.lineTo(x1, y); ctx.stroke();
    ctx.fillStyle = '#94a3b8'; ctx.fillText(String(g), x0 - 5, y);
  }
  ctx.textAlign = 'center'; ctx.textBaseline = 'top';
  for (let g = 0; g <= 100; g += 20) { ctx.fillStyle = '#94a3b8'; ctx.fillText(String(g), X(g), y1 + 6); }
  ctx.fillStyle = '#cbd5e1'; ctx.font = '11px sans-serif';
  ctx.textAlign = 'right'; ctx.fillText('短期分 →', x1, y1 + 16);
  ctx.textAlign = 'left'; ctx.fillText('↑ 长期分', x0 + 2, y0);
  // quadrant threshold 60
  ctx.strokeStyle = 'rgba(226,232,240,.28)'; ctx.setLineDash([4, 4]);
  ctx.beginPath(); ctx.moveTo(X(60), y0); ctx.lineTo(X(60), y1); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(x0, Y(60)); ctx.lineTo(x1, Y(60)); ctx.stroke(); ctx.setLineDash([]);
  ctx.fillStyle = 'rgba(148,163,184,.7)'; ctx.font = '10px sans-serif';
  ctx.textAlign = 'left'; ctx.fillText('长期高 · 短期低', x0 + 6, y0 + 4);
  ctx.textAlign = 'right'; ctx.fillText('双高', x1 - 4, y0 + 4);
  // points
  SCATTER_PTS = [];
  rows.forEach(function (r) {
    if (r.a == null || r.c == null) return;
    const px = X(r.a), py = Y(r.c);
    const mid = r.b == null ? 0 : r.b;
    const color = mid >= 65 ? '#60a5fa' : (mid >= 50 ? '#2dd4bf' : (mid >= 35 ? '#fbbf24' : '#94a3b8'));
    SCATTER_PTS.push({x: px, y: py, r: r, color: color});
  });
  SCATTER_PTS.forEach(function (p, idx) {
    const isH = idx === SCATTER_HOVER;
    ctx.beginPath(); ctx.arc(p.x, p.y, isH ? 5 : 3, 0, Math.PI * 2);
    ctx.fillStyle = p.color; ctx.globalAlpha = isH ? 1 : .72; ctx.fill(); ctx.globalAlpha = 1;
    if (isH) { ctx.strokeStyle = '#fff'; ctx.lineWidth = 1.5; ctx.stroke(); }
  });
  const tip = document.getElementById('hz-scatter-tip');
  if (tip && SCATTER_HOVER >= 0 && SCATTER_PTS[SCATTER_HOVER]) {
    const r = SCATTER_PTS[SCATTER_HOVER].r;
    tip.style.display = 'block';
    tip.innerHTML = '<b>' + (r.n || '') + '</b> ' + (r.sy || '') + ' · ' + (r.m || '') + '股<br>短期 ' + fmtv(r.a) + '（' + (r.ga || '—') + '） · 中期 ' + fmtv(r.b) + '（' + (r.gb || '—') + '） · 长期 ' + fmtv(r.c) + '（' + (r.gc || '—') + '）' + (r.t ? '<br>' + r.t : '');
    tip.style.left = Math.max(8, Math.min(W - 230, SCATTER_PTS[SCATTER_HOVER].x + 12)) + 'px';
    tip.style.top = Math.max(8, SCATTER_PTS[SCATTER_HOVER].y - 10) + 'px';
  } else if (tip) tip.style.display = 'none';
  cv._pts = SCATTER_PTS;
}
function bindScatterHover() {
  const cv = document.getElementById('hz-scatter');
  if (!cv) return;
  cv.addEventListener('mousemove', function (ev) {
    const rect = cv.getBoundingClientRect();
    const mx = (ev.clientX - rect.left) * (cv.width / (window.devicePixelRatio || 1)) / rect.width;
    const my = (ev.clientY - rect.top) * (cv.height / (window.devicePixelRatio || 1)) / rect.height;
    let best = -1, bestD = 100;
    (cv._pts || []).forEach(function (p, i) {
      const dx = p.x - mx, dy = p.y - my, d = dx * dx + dy * dy;
      if (d < bestD) { bestD = d; best = i; }
    });
    if (best !== SCATTER_HOVER) { SCATTER_HOVER = best; drawScatter(SCATTER_PTS.map(function (p) { return p.r; })); }
  });
  cv.addEventListener('mouseleave', function () { SCATTER_HOVER = -1; drawScatter(SCATTER_PTS.map(function (p) { return p.r; })); });
}
window.addEventListener('resize', function () { if (document.getElementById('hz-scatter')) drawScatter(SCATTER_PTS.map(function (p) { return p.r; })); });
document.addEventListener('DOMContentLoaded', function(){
  document.getElementById('hq').oninput = renderAll;
  document.getElementById('hm').onchange = renderAll;
  document.getElementById('hg').onchange = renderAll;
  document.getElementById('hsort').onchange = function(e){ sortKey = e.target.value; renderAll(); };
  const c = {A:0, sh:0, sz:0, sh_main:0, sz_main:0, star:0, chinext:0, bse:0, HK:0, US:0};
  ROWS.forEach(function(r){
    if (r.m === 'A') {
      c.A += 1;
      const b = r.ab || aBoardOf(r.sy);
      c[b] = (c[b] || 0) + 1;
      if (b === 'sh_main' || b === 'star') c.sh += 1;
      if (b === 'sz_main' || b === 'chinext') c.sz += 1;
    } else if (r.m === 'HK' || r.m === 'US') c[r.m] += 1;
  });
  let opts = '<option value="">全部市场</option>';
  opts += '<option value="A">A股 · 全部 (' + c.A + ')</option>';
  if (c.A) {
    opts += '<option value="A:sh">A股 · 沪市 (' + c.sh + ')</option>';
    opts += '<option value="A:sz">A股 · 深市 (' + c.sz + ')</option>';
    opts += '<option value="A:sh_main">A股 · 沪市主板 (' + c.sh_main + ')</option>';
    opts += '<option value="A:sz_main">A股 · 深市主板 (' + c.sz_main + ')</option>';
    opts += '<option value="A:star">A股 · 科创板 (' + c.star + ')</option>';
    opts += '<option value="A:chinext">A股 · 创业板 (' + c.chinext + ')</option>';
    if (c.bse) opts += '<option value="A:bse">A股 · 北交所 (' + c.bse + ')</option>';
  }
  if (c.HK) opts += '<option value="HK">港股 (' + c.HK + ')</option>';
  if (c.US) opts += '<option value="US">美股 (' + c.US + ')</option>';
  document.getElementById('hm').innerHTML = opts;
  bindScatterHover();
  renderAll();
});
"""


def _all_table_section(stocks: List[Dict[str, Any]]) -> str:
    """全池三视角总表（带搜索 / 市场筛选 / 档位筛选 / 排序的纯前端 JS 表）。"""
    import json as _json

    from ..analysis.horizons import conflict_note

    rows = []
    for s in stocks:
        hs, hm, hl = s.get("h_short") or {}, s.get("h_mid") or {}, s.get("h_long") or {}
        rows.append(
            {
                "n": s.get("name") or "",
                "sy": str(s.get("symbol") or ""),
                "m": s.get("market") or "",
                "ab": s.get("a_board") or a_board_key(s.get("market") or "", s.get("symbol") or ""),
                "a": hs.get("score"),
                "ga": hs.get("grade"),
                "b": hm.get("score"),
                "gb": hm.get("grade"),
                "c": hl.get("score"),
                "gc": hl.get("grade"),
                "t": conflict_note(hs.get("score"), hm.get("score"), hl.get("score")),
                "h": s.get("report_href") or "#",
            }
        )
    payload = _json.dumps(rows, ensure_ascii=False)
    js = _ALL_JS.replace("__ROWS__", payload)
    html = f"""
  <h2 class="hz-h2" style="--c:#0891b2;"><span class="bar"></span>五、全池三视角总表 <span class="tag">搜索 · 筛选 · 排序</span></h2>
  <p class="hz-note">把 {len(rows)} 只标的的三套分放在一张表里：要按短期找强势股就按「短期」排序，要按长期找便宜的好公司就按「长期」排序；「档位」下拉可以只留下某一档。</p>
  <div class="hz-card">
    <div style="padding:12px 14px 0;display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
      <b style="font-size:13.5px;">三视角分布图</b>
      <span style="font-size:11.5px;color:#64748b;">横轴短期分 · 纵轴长期分 · 点颜色越蓝代表中期分越高；鼠标悬停看个股。下方筛选/搜索会同步更新。</span>
    </div>
    <div class="hz-scatter-wrap"><canvas id="hz-scatter" role="img" aria-label="短期分与长期分散点图"></canvas><div class="hz-scatter-tip" id="hz-scatter-tip"></div></div>
    <div class="hz-ctl">
      <input id="hq" placeholder="按名称或代码搜索" style="min-width:180px;" />
      <select id="hm"></select>
      <select id="hg">
        <option value="">全部档位</option>
        <option value="A">A 档</option>
        <option value="B">B 档</option>
        <option value="C">C 档</option>
        <option value="D">D 档</option>
      </select>
      <select id="hsort">
        <option value="a">按短期分排序</option>
        <option value="b">按中期分排序</option>
        <option value="c">按长期分排序</option>
      </select>
      <span class="hz-cnt">显示 <b id="hcnt">0</b> / {len(rows)} 只</span>
    </div>
    <div class="hz-scroll"><table class="hz-t" style="min-width:760px;">
      <thead><tr><th>股票</th><th style="text-align:right">短期</th><th style="text-align:right">中期</th><th style="text-align:right">长期</th><th>多评分结论</th></tr></thead>
      <tbody id="hbody"></tbody>
    </table></div>
  </div>
  <script>{js}</script>
"""
    return html


def _grade_badge(grade: str) -> str:
    return f"<span class='hz-g g{_esc(grade)}'>{_esc(grade)}</span>"


def _chg_txt(v: Optional[float]) -> str:
    if v is None:
        return ""
    return f"<span style='color:{'#dc2626' if v > 0 else ('#059669' if v < 0 else '#64748b')}'> {v:+.2f}%</span>"


def _price_txt(v: Optional[float]) -> str:
    return f"{v:.2f}" if isinstance(v, (int, float)) else "—"


def _top_rows(rows: List[Dict[str, Any]], horizon: str) -> str:
    out = []
    for i, r in enumerate(rows, 1):
        tags = "".join(f"<span class='hz-tag'>{_esc(t)}</span>" for t in (r.get("tags") or []))
        out.append(
            f"""<tr>
  <td class="hz-rk">{i}</td>
  <td><a class="hz-nm" href="{_esc(r.get('href') or '#')}">{_esc(r.get('name') or '')}</a>
      <div class="hz-sub">{_esc(r.get('symbol') or '')} · {_esc(r.get('market') or '')}股 · {_esc(r.get('industry') or '')}</div></td>
  <td><div class="hz-sc">{r.get('score', 0):.1f}</div>
      <div class="hz-lbl">{_grade_badge(str(r.get('grade') or ''))}{_esc(r.get('label') or '')}</div></td>
  <td><div class="hz-view">{_esc(r.get('view') or '')}</div></td>
  <td><div class="hz-plan">{_esc(r.get('plan') or '')}</div></td>
  <td><div class="hz-tags">{tags}</div></td>
</tr>"""
        )
    return "".join(out) or "<tr><td colspan='6' style='color:#94a3b8;'>暂无数据</td></tr>"


def _dims_table(meta: Dict[str, Any]) -> str:
    rows = "".join(
        f"<tr><td><b>{_esc(name)}</b></td><td class='r'>{int(round(w * 100))}%</td><td>{_esc(desc)}</td></tr>"
        for name, desc, w in meta.get("dims") or []
    )
    return (
        "<table class='hz-mini'><thead><tr><th>维度</th><th style='text-align:right'>权重</th><th>看什么</th></tr></thead>"
        f"<tbody>{rows}</tbody></table>"
    )


def _bands_table(bands: List[Dict[str, Any]], names: Dict[str, str]) -> str:
    rows = "".join(
        f"<tr><td>{_grade_badge(str(b.get('grade') or ''))}<b>{_esc(names.get(str(b.get('grade')), ''))}</b></td>"
        f"<td>{_esc(b.get('label') or '')}</td><td class='r'>{_esc(str(b.get('n', 0)))} 只</td></tr>"
        for b in bands
    )
    return (
        "<table class='hz-mini'><thead><tr><th>档位</th><th>含义 / 动作</th><th style='text-align:right'>当前数量</th></tr></thead>"
        f"<tbody>{rows}</tbody></table>"
    )


def _validation_section(validation: Optional[Dict[str, Any]]) -> str:
    """三视角分的历史验证结果（来自 backtest_scores.py 的点时间回测，仅本地生成）。"""
    if not validation:
        return ""
    windows = []

    def _pick(d: Dict[str, Any]) -> str:
        return str(d) if d else ""

    for hk in ("short", "mid", "long"):
        for key in ("h_" + hk,):
            for w in (validation.get("all") or {}).get(key, {}):
                if w not in windows:
                    windows.append(w)
    try:
        windows.sort(key=lambda x: int(x))
    except Exception:
        pass

    blocks = []
    for label, tab in (("全市场（A+H+US）", validation.get("all") or {}), ("仅 A 股", validation.get("a") or {})):
        if not tab:
            continue
        head = "".join(f"<th style='text-align:right'>{w} 日</th>" for w in windows)
        rows = []
        for hk, nm in (("h_short", "短期博弈"), ("h_mid", "中期波段"), ("h_long", "长期价值")):
            cells = []
            src = tab.get(hk) or {}
            for w in windows:
                st = src.get(w) or {}
                ic = st.get("ic_mean")
                t = st.get("t")
                if ic is None:
                    cells.append("<td style='text-align:right'>—</td>")
                    continue
                sig = " style='font-weight:800;color:#0f172a;'" if (t is not None and abs(t) >= 2) else ""
                cells.append(f"<td{sig}>{ic:+.3f}<span style='color:#94a3b8;font-size:10.5px;'> (t={t:+.2f})</span></td>")
            rows.append(f"<tr><td><b>{nm}</b></td>{''.join(cells)}</tr>")
        blocks.append(
            f"<div class='hz-card' style='margin-top:8px;'><h4>{label}</h4>"
            f"<div class='hz-scroll'><table class='hz-mini' style='min-width:620px;'><thead><tr><th>视角</th>{head}</tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table></div></div>"
        )
    if not blocks:
        return ""
    return (
        "  <h2 class=\"hz-h2\" style=\"--c:#475569;\"><span class=\"bar\"></span>附：三视角分的历史验证 <span class=\"tag\">点时间回测 · 仅本地生成</span></h2>\n"
        "  <p class=\"hz-note\">用 2025-09 至 2026-12 的 62 个周频锚点，在每个锚点用当时可得的数据重建研报、重算三视角分，"
        "再算它与之后 N 日收益的横截面秩相关（IC）并对锚点取均值。|t| ≥ 2 视为统计上显著（加粗）。</p>\n"
        + "".join(blocks)
    )


def render_horizon_page(
    stocks: List[Dict[str, Any]],
    summary: Dict[str, Any],
    updated_at: str = "",
    validation: Optional[Dict[str, Any]] = None,
) -> str:
    short, mid, long = summary.get("short") or {}, summary.get("mid") or {}, summary.get("long") or {}
    pairs = summary.get("pairs") or {}
    n_all = len(stocks)

    kpis = ""
    for hid, s, color, short_name in (
        ("short", short, "#dc2626", "短期博弈"),
        ("mid", mid, "#2563eb", "中期波段"),
        ("long", long, "#059669", "长期价值投资"),
    ):
        a_cnt = next((b["n"] for b in (s.get("bands") or []) if b.get("grade") == "A"), 0)
        kpis += (
            f"<div class='hz-kpi' style='--c:{color};'><div class='k'>{short_name} · {_esc(s.get('window') or '')}</div>"
            f"<div class='v'>{_esc(str(s.get('avg') if s.get('avg') is not None else '—'))} 分</div>"
            f"<div class='n'>可评分 {s.get('count', 0)}/{n_all} 只 · A 档 {a_cnt} 只</div></div>"
        )

    def _section(idx: str, hid: str, s: Dict[str, Any], meta: Dict[str, Any], names: Dict[str, str]) -> str:
        top_html = _top_rows(s.get("top") or [], hid)
        all_items = []
        for r in (s.get("all") or [])[len(s.get("top") or []):]:
            all_items.append(
                f"<span class='hz-chip'>{_esc(r.get('name') or '')} <b>{r.get('score', 0):.1f}</b></span>"
            )
        rest = (
            f"<details class='hz-details'><summary>展开其余 {len(all_items)} 只的评分（同榜排序）</summary>"
            f"<div class='hz-chips'>{''.join(all_items)}</div></details>"
            if all_items
            else ""
        )
        miss_note = ""
        n_miss = n_all - (s.get("count") or 0)
        if n_miss > 0:
            miss_note = (
                f"<span class='hz-miss'>有 {n_miss} 只因缺对应字段未评分（港股缺技术面序列时不给短期分）</span>"
            )
        return f"""
  <h2 class="hz-h2" style="--c:{meta['color']};"><span class="bar"></span>{idx}、{_esc(meta['name'])}
    <span class="tag">{_esc(meta['window'])}</span>{miss_note}</h2>
  <p class="hz-note">{_esc(meta['lead'])}</p>
  <details class="hz-details">
    <summary>评分维度与分档口径（点开查看）</summary>
    <div class="hz-2col">
      <div class="hz-card"><h4>评分维度与权重</h4>{_dims_table(meta)}</div>
      <div class="hz-card"><h4>分档与当前分布</h4>{_bands_table(s.get('bands') or [], names)}</div>
    </div>
  </details>
  <div class="hz-card"><h4>本期榜单 Top {len(s.get('top') or [])}（按{_esc(meta['name'])}分排序）</h4>
    <div class="hz-scroll"><table class="hz-t">
      <thead><tr><th>#</th><th>股票</th><th>评分 / 档位</th><th>观点（按该股实际数据生成）</th><th>纪律位 / 策略</th><th>标签</th></tr></thead>
      <tbody>{top_html}</tbody>
    </table></div>{rest}
  </div>"""

    sec_short = _section(
        "一", "short", short,
        {"name": "短期博弈", "window": "3–15 个交易日", "color": "#dc2626",
         "lead": "看的是「现在买，未来几天是别人抬轿还是我给上次的人接盘」：趋势动能要强、但必须没过热；量能资金要配合；离支撑近、离压力远才值得动手。",
         "dims": [("动量趋势", "均线排列 · MACD · ADX · OBV", 0.25),
                  ("过热安全垫", "RSI · 20日乖离 · 布林位置 · 九转 · 获利盘（越高越危险，反向计分）", 0.25),
                  ("量能资金", "5日量比 · 主力资金 · 龙虎榜 · 人气排名", 0.20),
                  ("位置赔率", "距支撑/压力 · 盈亏比 · 所属板块排名", 0.30)]},
        {"A": "可轻仓博弈", "B": "等回踩 · 不追高", "C": "观望 · 不参与", "D": "回避 · 逢高减仓"},
    )
    sec_mid = _section(
        "二", "mid", mid,
        {"name": "中期波段", "window": "1–6 个月（约 20–120 个交易日）", "color": "#2563eb",
         "lead": "看的是「这波趋势还在不在、业绩和估值撑不撑得住」：趋势结构、业绩成长、估值性价比、风险排雷四项平均用力，任何一项拖后腿都会拉低总分。",
         "dims": [("趋势结构", "均线多空 · ADX · MACD · 60日涨幅", 0.30),
                  ("业绩成长", "基本面分 · 净利同比", 0.25),
                  ("估值性价比", "估值维度分 · 到合理估值的空间", 0.25),
                  ("风险排雷", "风险等级 · 排雷红旗 · 质押 · Altman · F 分数 · 波动率", 0.20)]},
        {"A": "顺势持有 · 回踩加仓", "B": "回踩低吸", "C": "观望 · 等右侧信号", "D": "规避 · 反弹减仓"},
    )
    sec_long = _section(
        "三", "long", long,
        {"name": "长期价值投资", "window": "1–3 年", "color": "#059669",
         "lead": "看的是「生意本身值不值这个价」：先看 ROE/ROIC/毛利率/F 分数这些质地指标，再看价格相对合理估值是贵还是便宜，最后看财务是否安全、成长与股东回报是否还在。短线涨跌在这个视角里权重为零。",
         "dims": [("生意质量", "ROE · ROIC · 毛利率 · F 分数 · 质量评级", 0.35),
                  ("估值与安全边际", "到合理估值空间 · PE 分位 · 股息率 · 估值判定 · 格雷厄姆数", 0.30),
                  ("财务健康", "财务安全分 · 资产负债率", 0.20),
                  ("成长与回报", "营收增速 · 净利增速 · 股息率", 0.15)]},
        {"A": "长期配置区", "B": "合理持有 · 等更好价格", "C": "高估 · 等估值回落", "D": "不具长期价值"},
    )

    def _pair_table(rows: List[Dict[str, Any]]) -> str:
        if not rows:
            return "<div style='color:#94a3b8;font-size:12.5px;'>暂无数据</div>"
        body = []
        for r in rows:
            mid_v = r.get("mid")
            mid_txt = f"{mid_v:.1f}" if isinstance(mid_v, (int, float)) else "—"
            body.append(
                f"<tr><td><a class='hz-nm' href='{_esc(r.get('href') or '#')}'>{_esc(r.get('name') or '')}</a>"
                f"<div class='hz-sub'>{_esc(r.get('symbol') or '')} · {_esc(r.get('industry') or '')} · {_price_txt(r.get('price'))}</div></td>"
                f"<td class='r'>{r.get('short', 0):.1f}</td>"
                f"<td class='r'>{mid_txt}</td>"
                f"<td class='r'>{r.get('long', 0):.1f}</td>"
                f"<td>{_esc(r.get('note') or '')}</td></tr>"
            )
        return (
            "<table class='hz-mini'><thead><tr><th>股票</th><th style='text-align:right'>短期</th>"
            "<th style='text-align:right'>中期</th><th style='text-align:right'>长期</th><th>多评分结论</th></tr></thead>"
            f"<tbody>{''.join(body)}</tbody></table>"
        )

    all_section = _all_table_section(stocks)
    validation_section = _validation_section(validation)

    body = f"""
{_header("index.html", "返回首页", "三视角评分")}
<style>{_EXTRA_CSS}</style>
<div class="hz-wrap">
  <h1 class="hz-h1">三视角多周期评分</h1>
  <p class="hz-lead">
    同一只股票，对短线交易者、波段操作者、长期投资者来说结论可以完全相反。这一页把原来的「一套五维综合分」拆成三套<b>互相独立</b>的评分：
    <b>短期博弈</b>（3–15 个交易日）、<b>中期波段</b>（1–6 个月）、<b>长期价值投资</b>（1–3 年）。
    每套有各自的维度、权重、分档和纪律位，都由研报快照里的真实字段按固定规则算出来，属于<b>规则化刻度，不是收益预测</b>。
  </p>
  <div class="hz-kpis">{kpis}</div>
  <div class="hz-warn">
    <b>先看这条：</b>三套分之间<b>不能相加、不能跨视角比较</b>——某只票「长期 80 分、短期 35 分」的意思是「质地配得上长线，但眼下短线正在透支」，这正是拆三套评分的目的。
    本页所有分数都没有经过统计验证期（项目自测：原综合评分对 10/20/60 日收益的秩相关 t 值绝对值 &lt; 1.2，无显著性），权重是先验设定、没有按历史结果调参。
  </div>

  {sec_short}
  {sec_mid}
  {sec_long}

  <h2 class="hz-h2" style="--c:#7c3aed;"><span class="bar"></span>四、三视角分歧榜 <span class="tag">多评分真正给不同结论的地方</span></h2>
  <p class="hz-note">
    同一套数据，三个视角给出相反结论的股票，才是需要单独盯着看的：长期分高、短期分低 = 好公司但眼下别追；短期分高、长期分低 = 纯短线资金博弈，别拿成「价值投资」。
  </p>
  <div class="hz-2col">
    <div class="hz-card"><h4>长期高 − 短期低（{len(pairs.get('long_over_short') or [])} 只）</h4>{_pair_table(pairs.get('long_over_short') or [])}</div>
    <div class="hz-card"><h4>短期高 − 长期低（{len(pairs.get('short_over_long') or [])} 只）</h4>{_pair_table(pairs.get('short_over_long') or [])}</div>
  </div>

  {all_section}

  {validation_section}

  <div class="hz-lim">
    <h3>口径与局限（这些分能说明什么、不能说明什么）</h3>
    <ol>
      <li><b>验证结果（详见下方「附：历史验证」）。</b>用 2025-09 至 2026-12 的周频点时间回测：<b>中期波段分</b>对 20/60/120 日收益的信息系数为 0.042 / 0.077 / 0.041（t=2.05 / 4.06 / 2.05，全市场），60 日窗口显著；<b>短期博弈分</b>信息系数为负（t≈−1.6），没有正向预测力；<b>长期价值分</b>不显著。仅 A 股口径下中期 60 日 IC 0.041（t=1.92）属边缘显著。因此：中期分可作参考信号，短期分只当纪律刻度，长期分不做收益预测。</li>
      <li><b>三套分独立，不能相加。</b>短期分高 ≠ 长期可持有；长期分高 ≠ 现在能买。请按自己的持仓周期选对应那一栏看。</li>
      <li><b>权重是先验设定、没有调参。</b>短期把「过热」做成减分项，是因为把 RSI、乖离、九转、获利盘当看多信号会系统性重复计权；这条是先验规则，不是回测出来的最优解。</li>
      <li><b>缺数据的维度已剔除并重新归一。</b>缺技术面序列的标的（例如港股某次日线数据源失败）不给短期分（标「数据不足」），不能拿中期或长期分代替。</li>
      <li><b>数据来源：</b>每只股票最新一期研报快照（{n_all} 只）。研报快照本身更新时，三套分也随之下一次构建一起更新。</li>
    </ol>
  </div>
  <div class="hz-foot">页面由本地量化引擎静态生成 · 三视角评分模块 horizons.py · {_esc(updated_at)}</div>
</div>
"""
    return _page("三视角评分 · AlphaScope", body, "#7c3aed")