"""策略实验室页面：价格类策略的回测结果 + 信号类策略的当前命中清单。

页面刻意把两类策略分开放：能真回测的放一块，不能回测的放另一块并写明原因，
避免把「今天的财务数据」伪装成「过去半年的选股能力」。
"""

from __future__ import annotations

import json as _json
from html import escape as _esc
from typing import Any, Dict, List, Optional

from .sector_site import _header, _page

_EXTRA_CSS = """
.st-wrap{max-width:1240px;margin:0 auto;padding:26px 22px 60px;}
.st-h1{font-size:26px;font-weight:800;letter-spacing:-.4px;margin:6px 0 8px;}
.st-lead{font-size:13.5px;line-height:1.75;color:#475569;max-width:900px;}
.st-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:22px 0 8px;}
.st-kpi{background:#fff;border:1px solid #e6eaf2;border-radius:14px;padding:14px 16px;box-shadow:0 1px 2px rgba(15,23,42,.04);}
.st-kpi .k{font-size:11.5px;color:#64748b;font-weight:700;letter-spacing:.3px;}
.st-kpi .v{font-size:20px;font-weight:800;margin-top:6px;color:#0f172a;}
.st-kpi .n{font-size:11.5px;color:#94a3b8;margin-top:4px;}
.st-h2{font-size:17px;font-weight:800;margin:34px 0 6px;display:flex;align-items:center;gap:9px;}
.st-h2 .bar{width:4px;height:16px;border-radius:2px;background:var(--sector-color,#2563eb);}
.st-h2 .tag{font-size:11.5px;font-weight:600;color:#64748b;background:#eef2f8;padding:2px 8px;border-radius:999px;}
.st-note{font-size:12.5px;color:#64748b;line-height:1.7;margin:0 0 14px;}
.st-card{background:#fff;border:1px solid #e6eaf2;border-radius:16px;overflow:hidden;box-shadow:0 1px 2px rgba(15,23,42,.04);}
.st-scroll{overflow-x:auto;}
table.st-t{border-collapse:collapse;width:100%;font-size:12.5px;min-width:1150px;}
table.st-t th{background:#f7f9fc;color:#64748b;font-weight:700;text-align:right;padding:10px 12px;white-space:nowrap;border-bottom:1px solid #e6eaf2;}
table.st-t th:first-child,table.st-t th:nth-child(2){text-align:left;}
table.st-t td{padding:11px 12px;border-bottom:1px solid #f1f4f9;text-align:right;vertical-align:middle;}
table.st-t td:first-child,table.st-t td:nth-child(2){text-align:left;}
table.st-t tr:last-child td{border-bottom:none;}
.st-nm{font-weight:800;font-size:13.5px;color:#0f172a;}
.st-src{font-size:11px;color:#94a3b8;margin-top:3px;line-height:1.5;max-width:220px;}
.st-num{font-variant-numeric:tabular-nums;font-weight:700;}
.up{color:#dc2626;}
.down{color:#059669;}
.flat{color:#64748b;}
.st-badge{display:inline-block;font-size:11px;font-weight:700;padding:2px 8px;border-radius:999px;}
.st-badge.win{background:#fee2e2;color:#b91c1c;}
.st-badge.lose{background:#d1fae5;color:#047857;}
.st-badge.mid{background:#eef2f8;color:#475569;}
.st-pills{display:flex;flex-wrap:wrap;gap:4px;max-width:250px;}
.st-pill{display:inline-block;font-size:11px;padding:2px 7px;border-radius:7px;background:#f1f5fb;color:#334155;text-decoration:none;white-space:nowrap;border:1px solid #e6eaf2;}
.st-pill:hover{background:#e2e8f5;}
.st-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(330px,1fr));gap:14px;}
.st-sig{background:#fff;border:1px solid #e6eaf2;border-radius:16px;padding:16px 17px;box-shadow:0 1px 2px rgba(15,23,42,.04);}
.st-sig h3{margin:0;font-size:14.5px;font-weight:800;color:#0f172a;display:flex;justify-content:space-between;align-items:baseline;gap:8px;}
.st-sig h3 .cnt{font-size:11.5px;font-weight:700;color:#64748b;background:#eef2f8;padding:2px 8px;border-radius:999px;white-space:nowrap;}
.st-sig .rule{font-size:12px;color:#475569;line-height:1.65;margin:8px 0 0;}
.st-sig .src{font-size:10.5px;color:#94a3b8;margin-top:6px;line-height:1.5;}
.st-sig ul{list-style:none;padding:0;margin:12px 0 0;}
.st-sig li{display:flex;align-items:center;gap:8px;padding:6px 0;border-top:1px dashed #eef2f8;font-size:12px;}
.st-sig li a{color:#1e3a8a;text-decoration:none;font-weight:700;white-space:nowrap;}
.st-sig li .sec{color:#94a3b8;font-size:11px;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
.st-sig li .vals{display:flex;gap:9px;font-variant-numeric:tabular-nums;color:#475569;font-size:11.5px;}
.st-sig li .vals b{color:#0f172a;font-weight:700;}
.st-empty{font-size:12px;color:#94a3b8;padding:12px 0;border-top:1px dashed #eef2f8;}
.st-gap{font-size:11.5px;line-height:1.65;color:#92400e;background:#fffbeb;border:1px solid #fde68a;border-radius:9px;padding:8px 10px;margin-top:9px;}
.st-lim{margin-top:16px;background:#fff;border:1px solid #fde68a;border-radius:16px;padding:16px 20px;}
.st-lim h3{margin:0 0 8px;font-size:14px;font-weight:800;color:#92400e;}
.st-lim ol{margin:0;padding-left:20px;font-size:12.5px;line-height:1.8;color:#475569;}
.st-foot{font-size:11.5px;color:#94a3b8;margin-top:20px;}
/* 策略净值动态对比 */
.st-simcard{background:#fff;border:1px solid #dbeafe;border-radius:16px;padding:14px 16px 12px;margin:18px 0 4px;box-shadow:0 4px 18px rgba(15,23,42,.05);}
.st-simhead{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;}
.st-simhead b{font-size:15px;color:#0f172a;}
.st-simhead span{font-size:11.5px;color:#64748b;margin-left:7px;}
.st-simctl{display:flex;align-items:center;gap:8px;flex-wrap:wrap;}
.st-simctl button{border:1px solid #cbd5e1;background:#fff;border-radius:9px;padding:5px 10px;font-size:12px;font-weight:700;cursor:pointer;font-family:inherit;color:#334155;}
.st-simctl button.primary{background:#7c3aed;border-color:#7c3aed;color:#fff;}
.st-simctl input[type=range]{width:170px;accent-color:#7c3aed;}
.st-simctl .date{font-size:11.5px;font-weight:700;color:#475569;min-width:72px;font-variant-numeric:tabular-nums;}
.st-simwrap{background:#0f172a;border-radius:12px;padding:8px 8px 2px;margin-top:10px;position:relative;}
.st-simwrap canvas{display:block;width:100%;height:260px;cursor:crosshair;}
.st-tip{position:absolute;display:none;pointer-events:none;background:rgba(15,23,42,.94);border:1px solid #334155;border-radius:8px;padding:6px 8px;font-size:11px;line-height:1.55;color:#e2e8f0;white-space:nowrap;z-index:3;}
.st-chips{display:flex;gap:6px;flex-wrap:wrap;margin-top:9px;}
.st-chip{display:inline-flex;align-items:center;gap:6px;border:1px solid #e2e8f0;background:#fff;border-radius:999px;padding:4px 10px;font-size:11.5px;font-weight:700;color:#334155;cursor:pointer;font-family:inherit;}
.st-chip.off{opacity:.4;}
.st-chip .dot{width:8px;height:8px;border-radius:50%;display:inline-block;}
@media (max-width:720px){.st-h1{font-size:21px;}.st-kpi .v{font-size:17px;}.st-simctl input[type=range]{width:110px;}}
"""


_SIM_JS = r"""
const STSIM = __STSIM__;
const ST_COLORS = ['#2dd4bf','#f59e0b','#60a5fa','#f472b6','#a78bfa','#34d399','#f87171','#cbd5e1'];
const STS = {show: {}, frac: 1, playing: false, raf: null, lastTs: 0, hover: null, layout: null, color: {}};
function stColor(i) { return ST_COLORS[i % ST_COLORS.length]; }
function stInit() {
  const rows = STSIM.rows || [];
  const box = document.getElementById('st-chips');
  if (!box) return;
  rows.forEach(function (r, i) { STS.show[i] = true; STS.color[i] = stColor(i); });
  box.innerHTML = rows.map(function (r, i) {
    return '<button type="button" class="st-chip" data-si="' + i + '"><span class="dot" style="background:' + STS.color[i] + ';"></span>' + esc(r.n) + ' <span data-val="' + i + '" style="color:#64748b;font-weight:600;"></span></button>';
  }).join('');
  box.addEventListener('click', function (ev) {
    const b = ev.target.closest('[data-si]'); if (!b) return;
    const i = parseInt(b.getAttribute('data-si'), 10);
    STS.show[i] = !STS.show[i];
    b.classList.toggle('off', !STS.show[i]);
    stDraw();
  });
  const play = document.getElementById('st-play');
  if (play) play.onclick = function () {
    if (STS.playing) { STS.playing = false; if (STS.raf) cancelAnimationFrame(STS.raf); STS.raf = null; stDraw(); return; }
    if (STS.frac >= 0.999) STS.frac = 0;
    STS.playing = true; STS.lastTs = 0; if (play) play.textContent = '⏸ 暂停';
    STS.raf = requestAnimationFrame(stTick);
  };
  const range = document.getElementById('st-range');
  if (range) range.oninput = function () {
    STS.playing = false; if (STS.raf) cancelAnimationFrame(STS.raf); STS.raf = null;
    STS.frac = (parseFloat(range.value) || 0) / 100; stDraw();
    const p = document.getElementById('st-play'); if (p) p.textContent = '▶ 播放';
  };
  const cv = document.getElementById('st-canvas');
  if (cv) {
    cv.addEventListener('mousemove', function (ev) {
      const rect = cv.getBoundingClientRect();
      const lay = STS.layout; if (!lay) return;
      const x = (ev.clientX - rect.left) * (lay.W / rect.width);
      const ratio = Math.max(0, Math.min(1, (x - lay.x0) / Math.max(1, lay.x1 - lay.x0)));
      STS.hover = ratio;
      stDraw();
    });
    cv.addEventListener('mouseleave', function () { STS.hover = null; stDraw(); });
  }
  window.addEventListener('resize', function () { stDraw(); });
  stDraw();
}
function stTick(ts) {
  if (!STS.playing) return;
  if (!STS.lastTs) STS.lastTs = ts;
  const dt = Math.min(90, ts - STS.lastTs); STS.lastTs = ts;
  STS.frac = Math.min(1, STS.frac + dt / 1000 / 4.0);
  const range = document.getElementById('st-range');
  if (range) range.value = String(Math.round(STS.frac * 100));
  stDraw();
  if (STS.frac >= 1) {
    STS.playing = false; STS.raf = null;
    const p = document.getElementById('st-play'); if (p) p.textContent = '▶ 播放';
    return;
  }
  STS.raf = requestAnimationFrame(stTick);
}
function stDraw() {
  const cv = document.getElementById('st-canvas');
  if (!cv) return;
  const wrap = cv.parentElement;
  const W = Math.max(300, Math.floor((wrap.clientWidth || 760) - 16));
  const H = 260;
  const dpr = window.devicePixelRatio || 1;
  if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) {
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
    cv.style.width = W + 'px'; cv.style.height = H + 'px';
  }
  const ctx = cv.getContext('2d'); ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
  const rows = STSIM.rows || [], base = STSIM.base || null;
  const padL = 46, padR = 14, padT = 14, padB = 24;
  const x0 = padL, x1 = W - padR, y0 = padT, y1 = H - padB;
  let lo = 1, hi = 1;
  rows.forEach(function (r, i) {
    if (!STS.show[i]) return;
    r.v.forEach(function (x) { if (x < lo) lo = x; if (x > hi) hi = x; });
  });
  if (base) base.forEach(function (x) { if (x < lo) lo = x; if (x > hi) hi = x; });
  const padv = Math.max(0.025, (hi - lo) * 0.10); lo -= padv; hi += padv;
  const span = (hi - lo) || 1;
  const n = Math.max.apply(null, rows.map(function (r) { return r.v.length; }).concat([base ? base.length : 0, 2]));
  const X = function (frac) { return x0 + (x1 - x0) * frac; };
  const Y = function (v) { return y1 - (y1 - y0) * (v - lo) / span; };
  STS.layout = {W: W, H: H, x0: x0, x1: x1, y0: y0, y1: y1};
  ctx.font = '10px ui-monospace,SFMono-Regular,Menlo,monospace'; ctx.textAlign = 'right'; ctx.textBaseline = 'middle';
  for (let g = 0; g <= 4; g++) {
    const v = lo + (hi - lo) * g / 4, y = Y(v);
    ctx.strokeStyle = 'rgba(148,163,184,.16)'; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(x0, y); ctx.lineTo(x1, y); ctx.stroke();
    ctx.fillStyle = '#94a3b8'; ctx.fillText(v.toFixed(2), x0 - 5, y);
  }
  if (1 >= lo && 1 <= hi) {
    ctx.strokeStyle = 'rgba(148,163,184,.55)'; ctx.setLineDash([4, 4]);
    ctx.beginPath(); ctx.moveTo(x0, Y(1)); ctx.lineTo(x1, Y(1)); ctx.stroke(); ctx.setLineDash([]);
  }
  const drawSeries = function (arr, color, width, alpha, dash) {
    if (!arr || arr.length < 2) return;
    ctx.beginPath(); ctx.strokeStyle = color; ctx.lineWidth = width; ctx.globalAlpha = alpha; ctx.lineJoin = 'round';
    if (dash) ctx.setLineDash(dash);
    const m = arr.length;
    const upto = Math.max(1, Math.floor((m - 1) * STS.frac));
    for (let k = 0; k <= upto; k++) {
      const x = X(k / (m - 1)), y = Y(arr[k]);
      if (k === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    }
    ctx.stroke(); ctx.globalAlpha = 1; ctx.setLineDash([]);
  };
  if (base) drawSeries(base, '#94a3b8', 1.6, 0.85, [5, 4]);
  rows.forEach(function (r, i) {
    if (STS.show[i]) drawSeries(r.v, STS.color[i], 2.1, 0.95, []);
  });
  const hf = STS.hover != null ? STS.hover : STS.frac;
  if (STS.hover != null) {
    ctx.strokeStyle = 'rgba(226,232,240,.35)'; ctx.lineWidth = 1; ctx.setLineDash([3, 3]);
    ctx.beginPath(); ctx.moveTo(X(hf), y0); ctx.lineTo(X(hf), y1); ctx.stroke(); ctx.setLineDash([]);
  }
  // cursor dot for each active series at play fraction
  rows.forEach(function (r, i) {
    if (!STS.show[i]) return;
    const pos = Math.max(0, Math.min(r.v.length - 1, (r.v.length - 1) * (STS.hover != null ? hf : STS.frac)));
    const cx = X(pos / (r.v.length - 1)), cy = Y(r.v[Math.round(pos)]);
    ctx.beginPath(); ctx.arc(cx, cy, 3.2, 0, Math.PI * 2); ctx.fillStyle = STS.color[i]; ctx.fill();
  });
  // labels
  ctx.fillStyle = '#94a3b8'; ctx.font = '10px sans-serif'; ctx.textBaseline = 'top';
  const period = STSIM.periods || n;
  const cur = Math.round(period * (STS.hover != null ? hf : STS.frac));
  ctx.textAlign = 'left'; ctx.fillText(STSIM.start || '起点', x0, y1 + 6);
  ctx.textAlign = 'right'; ctx.fillText((STSIM.end || '终点') + ' · 第 ' + cur + '/' + period + ' 期', x1, y1 + 6);
  // chips values
  rows.forEach(function (r, i) {
    const el = document.querySelector('[data-val="' + i + '"]');
    if (!el) return;
    const pos = Math.max(0, Math.min(r.v.length - 1, (r.v.length - 1) * (STS.hover != null ? hf : STS.frac)));
    const v = r.v[Math.round(pos)];
    el.textContent = (v >= 1 ? '+' : '') + ((v - 1) * 100).toFixed(1) + '%';
  });
  const tip = document.getElementById('st-tip');
  if (tip && STS.hover != null) {
    const lines = [];
    rows.forEach(function (r, i) {
      if (!STS.show[i]) return;
      const pos = Math.max(0, Math.min(r.v.length - 1, (r.v.length - 1) * hf));
      const v = r.v[Math.round(pos)];
      lines.push('<span style="color:' + STS.color[i] + ';">●</span> ' + esc(r.n) + ' ' + ((v - 1) * 100).toFixed(1) + '%');
    });
    tip.style.display = 'block';
    tip.innerHTML = lines.join('<br>');
    tip.style.left = Math.max(8, Math.min(W - 190, X(hf) + 12)) + 'px';
    tip.style.top = '12px';
  } else if (tip) tip.style.display = 'none';
}
function esc(s) { return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', stInit); else stInit();
"""


def _spark(nav: Optional[List[float]]) -> str:
    if not nav or len(nav) < 2:
        return "<span class='flat' style='font-size:11px;'>—</span>"
    w, h = 104.0, 30.0
    lo, hi = min(nav), max(nav)
    span = (hi - lo) or 1e-9
    pts = []
    for i, v in enumerate(nav):
        x = i * w / (len(nav) - 1)
        y = h - 3 - (v - lo) / span * (h - 6)
        pts.append(f"{x:.1f},{y:.1f}")
    up = nav[-1] >= nav[0]
    color = "#dc2626" if up else "#059669"
    base_y = h - 3 - (1 - lo) / span * (h - 6) if lo <= 1 <= hi else None
    baseline = (
        f"<line x1='0' y1='{base_y:.1f}' x2='{w:.0f}' y2='{base_y:.1f}' stroke='#e2e8f0' stroke-width='1' stroke-dasharray='3 3'/>"
        if base_y is not None
        else ""
    )
    return (
        f"<svg viewBox='0 0 {w:.0f} {h:.0f}' width='{w:.0f}' height='{h:.0f}' role='img'>"
        f"{baseline}<polyline points='{' '.join(pts)}' fill='none' stroke='{color}' stroke-width='1.7' "
        f"stroke-linejoin='round' stroke-linecap='round'/></svg>"
    )


def _num_cls(v: Optional[float]) -> str:
    if v is None:
        return "flat"
    return "up" if v > 0 else ("down" if v < 0 else "flat")


def _fmt(v: Optional[float], suffix: str = "%") -> str:
    if v is None:
        return "—"
    return f"{v:+.2f}{suffix}" if v > 0 else f"{v:.2f}{suffix}"


def _price_row(row: Dict[str, Any], name_map: Dict[str, Dict[str, str]]) -> str:
    if not row.get("ok"):
        return (
            f"<tr><td><div class='st-nm'>{_esc(str(row.get('name') or row.get('id') or ''))}</div></td>"
            f"<td colspan='8' class='flat'>回测未完成：{_esc(str(row.get('reason') or ''))}</td></tr>"
        )
    s = row.get("strategy") or {}
    b = row.get("baseline") or {}
    excess = row.get("excess_pct")
    if excess is None:
        badge = "<span class='st-badge mid'>无基准</span>"
    elif excess > 3:
        badge = "<span class='st-badge win'>本期占优</span>"
    elif excess < -3:
        badge = "<span class='st-badge lose'>本期落后</span>"
    else:
        badge = "<span class='st-badge mid'>接近基准</span>"
    holdings = ((row.get("holdings") or {}).get("symbols") or [])[:4]
    pills = "".join(
        f"<a class='st-pill' href='{_esc(name_map.get(sym, {}).get('href', '#'))}'>{_esc(sym)} {_esc(name_map.get(sym, {}).get('name', ''))}</a>"
        for sym in holdings
    ) or "<span class='flat' style='font-size:11px;'>无</span>"
    return f"""<tr>
  <td><div class="st-nm">{_esc(row.get('name') or '')} {badge}</div><div class="st-src">{_esc(row.get('source') or '')}</div></td>
  <td>{_spark(s.get('nav'))}</td>
  <td class="st-num {_num_cls(s.get('total_return_pct'))}">{_esc(_fmt(s.get('total_return_pct')))}</td>
  <td class="st-num flat">{_esc(_fmt(b.get('total_return_pct')))}</td>
  <td class="st-num {_num_cls(excess)}">{_esc(_fmt(excess))}</td>
  <td class="st-num flat">{_esc(_fmt(row.get('index_total_pct')))}</td>
  <td class="st-num {_num_cls(row.get('vs_index_pct'))}">{_esc(_fmt(row.get('vs_index_pct')))}</td>
  <td class="st-num flat">{_esc(_fmt(s.get('ann_vol_pct')))}</td>
  <td class="st-num {_num_cls(s.get('max_drawdown_pct'))}">{_esc(_fmt(s.get('max_drawdown_pct')))}</td>
  <td class="st-num flat">{_esc(f"{s.get('win_rate_pct')}%" if s.get('win_rate_pct') is not None else '—')}</td>
  <td><div class="st-pills">{pills}</div></td>
</tr>"""


def _signal_card(block: Dict[str, Any]) -> str:
    hits = block.get("hits") or []
    gap = ""
    if block.get("data_gap"):
        fields = "、".join(block.get("missing") or [])
        cov = block.get("coverage")
        gap = (
            f"<div class='st-gap'>数据缺口：{_esc(fields)} 在池内覆盖率仅 "
            f"{_esc(f'{cov * 100:.0f}%' if isinstance(cov, (int, float)) else '—')}，"
            f"命中为 0 是缺数据所致，不代表没有符合条件的标的。</div>"
        )
    if block.get("error"):
        body = f"<div class='st-empty'>计算失败：{_esc(block['error'])}</div>"
    elif not hits:
        body = "<div class='st-empty'>当前截面没有标的满足全部条件。</div>"
    else:
        items = []
        for h in hits:
            vals = "".join(
                f"<span>{_esc(v['label'])} <b>{_esc(v['text'])}</b></span>" for v in (h.get("values") or [])
            )
            items.append(
                f"<li><a href='{_esc(h.get('href') or '#')}'>{_esc(h.get('symbol') or '')} {_esc(h.get('name') or '')}</a>"
                f"<span class='sec'>{_esc(h.get('sector') or '')}</span><span class='vals'>{vals}</span></li>"
            )
        body = "<ul>" + "".join(items) + "</ul>"
    return f"""<div class="st-sig">
  <h3>{_esc(block.get('name') or '')}<span class="cnt">命中 {_esc(str(block.get('total', 0)))}{' · 展示前 8' if (block.get('total') or 0) > 8 else ''}</span></h3>
  <p class="rule">{_esc(block.get('rule') or '')}</p>
  <div class="src">借鉴：{_esc(block.get('source') or '')}</div>
  {gap}
  {body}
</div>"""


def render_strategy_page(
    price_rows: List[Dict[str, Any]],
    signal_blocks: List[Dict[str, Any]],
    name_map: Dict[str, Dict[str, str]],
    meta: Dict[str, Any],
    updated_at: str = "",
) -> str:
    ordered = sorted(
        price_rows,
        key=lambda r: (r.get("excess_pct") if r.get("excess_pct") is not None else -999),
        reverse=True,
    )
    rows_html = "".join(_price_row(r, name_map) for r in ordered)

    ok_rows = [r for r in price_rows if r.get("ok")]
    periods = max((r.get("strategy", {}).get("periods") or 0) for r in ok_rows) if ok_rows else 0
    span = ""
    if ok_rows:
        span = f"{ok_rows[0].get('eval_start', '')} → {ok_rows[0].get('eval_end', '')}"

    kpis = [
        ("价格类策略", str(len(price_rows)), "可无前视回测"),
        ("信号类策略", str(len(signal_blocks)), "只出当前命中"),
        ("回测调仓期", str(periods), "每 5 个交易日重排"),
        ("实际评估区间", span or "—", f"取自选池 {meta.get('universe', 0)} 只 A 股日线"),
    ]
    kpi_html = "".join(
        f"<div class='st-kpi'><div class='k'>{_esc(k)}</div><div class='v'>{_esc(v)}</div><div class='n'>{_esc(n)}</div></div>"
        for k, v, n in kpis
    )

    # 策略净值动态对比：把价格类策略的 nav 序列放到同一张可播放/可拖动的图里
    sim_rows = []
    for r in ordered:
        if not r.get("ok"):
            continue
        nav = (r.get("strategy") or {}).get("nav")
        if not nav or len(nav) < 2:
            continue
        base = float(nav[0]) or 1.0
        sim_rows.append({
            "n": r.get("name") or "策略",
            "v": [round(float(x) / base, 4) for x in nav],
            "tr": round((float(nav[-1]) / base - 1) * 100, 2),
            "mdd": (r.get("strategy") or {}).get("max_drawdown_pct"),
            "win": (r.get("strategy") or {}).get("win_rate_pct"),
        })
    base_nav = None
    for r in ordered:
        if r.get("ok"):
            bn = (r.get("baseline") or {}).get("nav")
            if bn and len(bn) > 1:
                b0 = float(bn[0]) or 1.0
                base_nav = [round(float(x) / b0, 4) for x in bn]
                break
    sim_payload = _json.dumps({"rows": sim_rows, "base": base_nav, "start": (ok_rows[0].get("eval_start") if ok_rows else ""), "end": (ok_rows[0].get("eval_end") if ok_rows else ""), "periods": periods}, ensure_ascii=False)
    sim_js = _SIM_JS.replace("__STSIM__", sim_payload.replace("</", "<\\/"))

    body = f"""
{_header("index.html", "返回首页", "选股策略库")}
<style>{_EXTRA_CSS}</style>
<div class="st-wrap">
  <h1 class="st-h1">选股策略库</h1>
  <p class="st-lead">
    这里把常见选股思路整理成规则，告诉你<b>现在有哪些股票命中</b>，以及哪些规则能给出历史表现。
    <b>只用价格与成交量</b>的策略可以按当期数据重算，给出无前视偏差的回测；
    <b>依赖当前财务或事件</b>的策略只展示命中名单，并明确标注「未回测」。
  </p>
  <div style="margin-top:10px;background:#f0fdfa;border:1px solid #99f6e4;border-radius:10px;padding:9px 14px;font-size:12.5px;line-height:1.7;color:#115e59;max-width:900px;">
    🧪 想看「哪些因子真的有效」以及收益、胜率、长期三套方案？
    <a href="optimizer.html" style="font-weight:800;color:#0f766e;">进入因子有效性验证 ›</a>
  </div>
  <div class="st-kpis">{kpi_html}</div>

  <div class="st-simcard">
    <div class="st-simhead">
      <div><b>▶ 策略净值动态对比</b><span>点下方策略名称可显示/隐藏；拖动时间条或播放，看各策略净值如何随时间拉开差距。</span></div>
      <div class="st-simctl">
        <button type="button" class="primary" id="st-play">▶ 播放</button>
        <input id="st-range" type="range" min="0" max="100" value="100" step="1" />
        <span class="date" id="st-date">{_esc(span)}</span>
      </div>
    </div>
    <div class="st-simwrap"><canvas id="st-canvas" role="img" aria-label="策略净值动态对比图"></canvas><div class="st-tip" id="st-tip"></div></div>
    <div class="st-chips" id="st-chips"></div>
  </div>
  <script>{sim_js}</script>

  <div class="st-h2"><span class="bar"></span>一、价格类策略　<span class="tag">无前视回测 · 每期取分数最高 10 只等权</span></div>
  <p class="st-note">
    所有策略统一预热 61 个交易日再开始第一笔，因此期数与基准完全相同，横向可比。
    「同池等权」= 同一时点全池等权持有同样天数，「超额」= 策略累计 − 同池等权；
    「沪深300」是同期指数涨跌，「vs 大盘」= 策略累计 − 指数。前者衡量池内择股，后者衡量绝对水平。
  </p>
  <div class="st-card"><div class="st-scroll">
    <table class="st-t">
      <thead><tr>
        <th>策略 / 来源</th><th>净值曲线</th><th>累计</th><th>同池等权</th><th>超额</th>
        <th>沪深300</th><th>vs 大盘</th><th>年化波动</th><th>最大回撤</th><th>胜率</th><th>最近一期持仓</th>
      </tr></thead>
      <tbody>{rows_html}</tbody>
    </table>
  </div></div>

  <div class="st-h2"><span class="bar"></span>二、财务 / 事件类策略　<span class="tag">只出当前信号 · 不做历史回测</span></div>
  <p class="st-note">
    没有历史财务快照，拿今天的 ROE、PE 去回测过去半年等于偷看答案，所以这一组只输出「按当前数据，谁符合规则」。
    它的价值是筛选口径的标准化，不是收益承诺。
  </p>
  <div class="st-grid">{''.join(_signal_card(b) for b in signal_blocks)}</div>

  <div class="st-lim">
    <h3>口径与局限（这些数字能说明什么、不能说明什么）</h3>
    <ol>
      <li><b>样本只有 {periods} 个调仓期</b>，2026 下半年区间。任何一档超额都在噪声量级，和此前 10/20/60 日窗口的评分检验（|t| &lt; 1.2）是同一个结论：不足以证明预测力。</li>
      <li>没有交易成本、冲击成本、停牌与涨跌停约束，也没有考虑调仓日的成交价偏差，实盘会明显更差。</li>
      <li>池子是自选池（{meta.get('universe', 0)} 只），不是全市场，带有主观选择偏差；小市值、低波动这类因子在自选池里的分布与全市场不同。</li>
      <li>财务与事件类策略（质量价值、格雷厄姆、高股息、F 分数、超跌、量价、小市值、龙虎榜、板块轮动）均<b>未做历史回测</b>，页面上的命中清单是截面筛选结果。</li>
      <li>三因子合成的方向按学术先验固定（动量正、低波动正、突破正），没有按这半年的结果调参。若反过来调，动量也能做成赢家——那是过拟合，不是发现。</li>
      <li>用途：看某条思路在这段时间里是否出现<b>明显反向</b>，用来淘汰坏规则；不是用来挑选「下一个能赚钱的策略」。</li>
    </ol>
  </div>
  <div class="st-foot">页面由本地量化引擎静态生成 · 数据来自已生成的研报快照与 akshare 桥接 · {_esc(updated_at)}</div>
</div>
"""
    return _page("选股策略库 · AlphaScope", body, "#7c3aed")