"""龙虎榜跟单模拟页面（lhb.html）。

把 `strategies/lhb_follow.py` 的统计与回测结果渲染成静态页：
- 结论先行：无脑跟榜 vs 精英席位 + 次日开盘规则的对比；
- 今日（最新交易日）盘后看板：精英席位买了什么、明日怎么操作、全部上榜股可筛选；
- 100 万模拟账户：净值曲线、月度收益、滚动 60 笔胜率、最近成交；
- 席位榜（精英 19 席 + 避雷榜）、榜单规律分档表、每日 SOP 与风险声明。
"""

from __future__ import annotations

import json
from html import escape as _html_escape
from typing import Any, Dict, List, Optional


def _esc(s: Any) -> str:
    """HTML 转义（兼容数字 / None）。"""
    return _html_escape("" if s is None else str(s))

from .capital_site import _EXTRA_CSS
from .sector_site import _header, _page

_LHB_CSS = """
.lhb-hero{background:linear-gradient(135deg,#0f172a 0%,#1e293b 55%,#7f1d1d 100%);color:#fff;border-radius:18px;padding:22px 24px;margin:6px 0 16px;}
.lhb-hero h1{margin:0 0 6px;font-size:26px;font-weight:800;letter-spacing:-.3px;}
.lhb-hero .sub{font-size:12.5px;color:#cbd5e1;line-height:1.7;}
.lhb-hero .verdict{font-size:14px;font-weight:700;line-height:1.8;margin-top:10px;color:#fef2f2;}
.lhb-hero .verdict b{color:#fde68a;}
.lhb-kpis{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:10px;margin:12px 0 4px;}
@media(max-width:1080px){.lhb-kpis{grid-template-columns:repeat(3,minmax(0,1fr));}}
@media(max-width:640px){.lhb-kpis{grid-template-columns:repeat(2,minmax(0,1fr));}}
.lhb-kpi{background:#fff;border:1px solid #e2e8f0;border-radius:13px;padding:11px 12px;box-shadow:0 1px 2px rgba(15,23,42,.04);border-top:3px solid var(--c,#2563eb);}
.lhb-kpi .k{font-size:11px;color:#64748b;font-weight:700;}
.lhb-kpi .v{font-size:20px;font-weight:800;margin-top:4px;color:#0f172a;font-variant-numeric:tabular-nums;}
.lhb-kpi .n{font-size:11px;color:#94a3b8;margin-top:3px;line-height:1.5;}
.lhb-sec{background:#fff;border:1px solid #e6eaf2;border-radius:16px;padding:16px 18px;margin:14px 0;box-shadow:0 1px 2px rgba(15,23,42,.03);}
.lhb-kpis.three{grid-template-columns:repeat(3,minmax(0,1fr));}
@media(max-width:760px){.lhb-kpis.three{grid-template-columns:repeat(2,minmax(0,1fr));}}
@media(max-width:460px){.lhb-kpis.three{grid-template-columns:1fr;}}
.lhb-sec > h3{margin:0 0 4px;font-size:17px;font-weight:800;color:#0f172a;display:flex;align-items:center;gap:8px;flex-wrap:wrap;}
.lhb-sec > .desc{font-size:12.5px;color:#64748b;line-height:1.7;margin:0 0 10px;}
.lhb-tag{display:inline-block;font-size:10.5px;font-weight:800;padding:1px 7px;border-radius:999px;background:#eef2f8;color:#475569;margin:2px 3px 0 0;white-space:nowrap;}
.lhb-tag.red{background:#fee2e2;color:#b91c1c;}
.lhb-tag.green{background:#dcfce7;color:#166534;}
.lhb-tag.amber{background:#fef3c7;color:#92400e;}
.lhb-tag.blue{background:#e0e7ff;color:#3730a3;}
.lhb-tag.purple{background:#f3e8ff;color:#6b21a8;}
.lhb-tools{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:8px 0 8px;}
.lhb-tools input[type=search]{flex:0 1 280px;min-width:180px;box-sizing:border-box;border:1px solid #cbd5e1;border-radius:9px;padding:7px 10px;font-size:12.5px;font-family:inherit;}
.lhb-tools button{font-size:12px;font-weight:700;padding:6px 11px;border-radius:999px;border:1px solid #cbd5e1;background:#fff;color:#334155;cursor:pointer;font-family:inherit;}
.lhb-tools button.on{background:#0f172a;border-color:#0f172a;color:#fff;}
.lhb-tools .cnt{font-size:12px;color:#94a3b8;}
.lhb-btns{display:flex;gap:6px;flex-wrap:wrap;}
.lhb-svg{background:#f8fafc;border:1px solid #e2e8f0;border-radius:12px;padding:8px 10px;margin:8px 0;}
.lhb-svg svg{width:100%;height:auto;display:block;}
.lhb-legend{display:flex;gap:14px;flex-wrap:wrap;font-size:11.5px;color:#475569;margin:2px 0 4px;}
.lhb-dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:4px;vertical-align:-1px;}
.lhb-grid2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;}
@media(max-width:960px){.lhb-grid2{grid-template-columns:minmax(0,1fr);}}
.lhb-box{min-width:0;background:#fbfdff;border:1px solid #e2e8f0;border-radius:12px;padding:10px 12px;}
.cp-scroll{max-width:100%;}
.lhb-box h4{margin:0 0 6px;font-size:13.5px;font-weight:800;color:#0f172a;display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;}
.lhb-box h4 span{font-size:11px;font-weight:600;color:#94a3b8;}
table.lhb-mini{border-collapse:collapse;width:100%;font-size:11.5px;}
table.lhb-mini th{color:#64748b;font-weight:700;text-align:left;padding:5px 5px;border-bottom:1px solid #e2e8f0;white-space:nowrap;background:#f8fafc;}
table.lhb-mini td{padding:5px 5px;border-bottom:1px solid #eef2f8;color:#334155;vertical-align:top;line-height:1.5;}
table.lhb-mini tr:last-child td{border-bottom:none;}
table.lhb-mini td.r,table.lhb-mini th.r{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap;}
table.lhb-mini tr.hl td{background:#eff6ff;font-weight:700;}
.lhb-steps{counter-reset:s;display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;}
@media(max-width:960px){.lhb-steps{grid-template-columns:repeat(2,minmax(0,1fr));}}
@media(max-width:600px){.lhb-steps{grid-template-columns:1fr;}}
.lhb-step{background:#f8fafc;border:1px solid #e2e8f0;border-radius:12px;padding:11px 12px;position:relative;}
.lhb-step:before{counter-increment:s;content:counter(s);position:absolute;right:10px;top:8px;font-size:22px;font-weight:800;color:#e2e8f0;}
.lhb-step .t{font-size:12px;font-weight:800;color:#0f172a;margin-bottom:4px;}
.lhb-step .time{font-size:10.5px;font-weight:800;color:#b91c1c;margin-bottom:3px;}
.lhb-step p{margin:0;font-size:12px;line-height:1.7;color:#475569;}
.lhb-rule{background:#fffbeb;border:1px solid #fde68a;border-radius:12px;padding:10px 13px;font-size:12px;line-height:1.8;color:#78350f;margin-top:10px;}
.lhb-rule b{color:#7c2d12;}
.lhb-today-table td{vertical-align:top;}
.lhb-code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11.5px;color:#475569;}
.lhb-name{font-weight:800;color:#0f172a;}
.lhb-sub{font-size:10.5px;color:#94a3b8;line-height:1.45;}
.lhb-backtest-table td{font-size:12px;}
.lhb-warnbox{background:#fef2f2;border:1px solid #fecaca;border-radius:12px;padding:10px 13px;font-size:12px;line-height:1.75;color:#991b1b;margin-top:8px;}
@media(max-width:820px){
  .lhb-stack{overflow-x:visible;border:none;background:transparent;}
  .lhb-stack table{min-width:0!important;width:100%;}
  .lhb-stack thead{display:none;}
  .lhb-stack tbody{display:block;}
  .lhb-stack tr{display:block;background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:8px 10px;margin:0 0 8px;}
  .lhb-stack table.cp-t td{position:relative;display:block;border:none;padding:3px 0 3px 92px;text-align:left!important;white-space:normal!important;min-height:20px;}
  .lhb-stack table.cp-t td:before{content:attr(data-label);position:absolute;left:0;top:3px;width:82px;font-size:10.5px;font-weight:700;color:#94a3b8;}
  .lhb-stack table.cp-t td>div{min-width:0;}
  .lhb-stack .lhb-tag{display:inline-block;}
}
"""

_TODAY_JS = r"""
(function(){
  const ROWS = window.__LHB_TODAY__ || [];
  const esc = function(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});};
  const fmtPct = function(v){ if(v==null||isNaN(v)) return '—'; const s=(v>0?'+':'')+Number(v).toFixed(2)+'%'; return '<span class="'+(v>0?'up':(v<0?'down':''))+'">'+s+'</span>'; };
  const fmtYi = function(v){ if(v==null||isNaN(v)) return '—'; const s=(v>0?'+':'')+Number(v).toFixed(2)+'亿'; return '<span class="'+(v>0?'up':(v<0?'down':''))+'">'+s+'</span>'; };
  let filter = 'all';
  let kw = '';
  function tagHtml(t){
    const cls = t.indexOf('精英')>=0?'red':(t.indexOf('机构净买')>=0||t.indexOf('北向净买')>=0?'blue':(t.indexOf('机构净卖')>=0||t.indexOf('北向净卖')>=0?'green':(t.indexOf('拉萨')>=0||t.indexOf('ST')>=0?'amber':(t.indexOf('净买占比')>=0?'purple':''))));
    return '<span class="lhb-tag '+cls+'">'+esc(t)+'</span>';
  }
  function match(r){
    if(filter==='elite' && !r.is_elite) return false;
    if(filter==='inst' && !(r.tags||[]).some(function(t){return t.indexOf('机构净买')>=0;})) return false;
    if(filter==='nr8' && !((r.net_ratio||0)>=8)) return false;
    if(filter==='up') { if(!(r.chg>=9.5)) return false; }
    if(kw){
      const hay = (r.code+' '+r.name+' '+(r.reason||'')+' '+(r.read||'')+' '+(r.tags||[]).join(' ')+' '+(r.top_buyers_txt||'')).toLowerCase();
      if(hay.indexOf(kw)<0) return false;
    }
    return true;
  }
  function render(){
    const tb = document.getElementById('lhb-today-body');
    if(!tb) return;
    const list = ROWS.filter(match);
    document.getElementById('lhb-today-cnt').textContent = '显示 ' + list.length + ' / ' + ROWS.length + ' 只';
    tb.innerHTML = list.map(function(r){
      const tags = (r.tags||[]).map(tagHtml).join('');
      const buyTxt = r.top_buyers_txt ? esc(r.top_buyers_txt) : '<span class="lhb-sub">未抓到席位明细</span>';
      const sellTxt = r.top_sellers_txt ? esc(r.top_sellers_txt) : '';
      return '<tr>'+
        '<td><div class="lhb-name">'+esc(r.name)+'</div><div class="lhb-code">'+esc(r.code)+'</div></td>'+
        '<td class="r">'+fmtPct(r.chg)+'</td>'+
        '<td>'+(r.cat?('<span class="lhb-tag">'+esc(r.cat)+'</span>'):'')+'<div class="lhb-sub">'+esc(r.reason||'')+'</div></td>'+
        '<td class="r">'+fmtYi(r.net_yi)+'</td>'+
        '<td class="r">'+(r.net_ratio==null?'—':fmtPct(r.net_ratio))+'</td>'+
        '<td class="r">'+(r.turnover==null?'—':Number(r.turnover).toFixed(2)+'%')+'</td>'+
        '<td>'+tags+(r.read?'<div class="lhb-sub">'+esc(r.read)+'</div>':'')+'</td>'+
        '<td><div class="lhb-sub" style="color:#334155;">买：'+buyTxt+'</div>'+(sellTxt?'<div class="lhb-sub" style="margin-top:3px;">卖：'+sellTxt+'</div>':'')+'</td>'+
      '</tr>';
    }).join('');
  }
  document.querySelectorAll('[data-lhb-filter]').forEach(function(btn){
    btn.addEventListener('click', function(){
      filter = btn.getAttribute('data-lhb-filter') || 'all';
      document.querySelectorAll('[data-lhb-filter]').forEach(function(b){b.classList.toggle('on', b===btn);});
      render();
    });
  });
  const inp = document.getElementById('lhb-today-q');
  if(inp){ inp.addEventListener('input', function(){ kw = (inp.value||'').trim().toLowerCase(); render(); }); }
  render();
})();
"""


# ---------------------------------------------------------------------------
# 格式化工具
# ---------------------------------------------------------------------------

def _esc_any(s: Any) -> str:
    return _esc("" if s is None else str(s))


def _pct(v: Any, nd: int = 2, plus: bool = True) -> str:
    if v is None:
        return "—"
    try:
        x = float(v)
    except Exception:
        return "—"
    cls = "up" if x > 0 else ("down" if x < 0 else "")
    sign = "+" if (plus and x > 0) else ""
    txt = f"{sign}{x:.{nd}f}%"
    return f'<span class="{cls}">{txt}</span>' if cls else txt


def _plain_pct(v: Any, nd: int = 2, plus: bool = False) -> str:
    if v is None:
        return "—"
    try:
        x = float(v)
    except Exception:
        return "—"
    return f"{'+' if plus and x > 0 else ''}{x:.{nd}f}%"


def _num(v: Any, nd: int = 2, plus: bool = False) -> str:
    if v is None:
        return "—"
    try:
        x = float(v)
    except Exception:
        return "—"
    return f"{'+' if plus and x > 0 else ''}{x:,.{nd}f}"


def _yuan(v: Any) -> str:
    if v is None:
        return "—"
    try:
        x = float(v)
    except Exception:
        return "—"
    cls = "up" if x > 0 else ("down" if x < 0 else "")
    txt = f"{x:+,.0f}" if x > 0 else f"{x:,.0f}"
    return f'<span class="{cls}">{txt}</span>' if cls else txt


def _wan(v: Any) -> str:
    if v is None:
        return "—"
    try:
        x = float(v) / 10000.0
    except Exception:
        return "—"
    return f"{x:,.1f} 万"


def _metric_chip(m: Optional[Dict[str, Any]], key: str, fmt: str = "pct") -> str:
    if not m or m.get(key) is None:
        return "—"
    v = m.get(key)
    if fmt == "pct":
        return _pct(v)
    if fmt == "pct_plain":
        return _plain_pct(v)
    if fmt == "int":
        return f"{int(v):,}"
    return _esc(str(v))


def _tag(text: str, cls: str = "") -> str:
    return f'<span class="lhb-tag {cls}">{_esc(text)}</span>'


# ---------------------------------------------------------------------------
# SVG 图表
# ---------------------------------------------------------------------------

def _svg_equity(elite_curve: List[Dict[str, Any]], base_curve: List[Dict[str, Any]],
                width: int = 1120, height: int = 340) -> str:
    """两条净值曲线（起点均为 100 万），返回内联 SVG。"""
    if not elite_curve and not base_curve:
        return '<div class="cp-note">暂无净值数据。</div>'
    # 合并日期并前值填充
    all_dates = sorted(set([str(p["date"]) for p in elite_curve] + [str(p["date"]) for p in base_curve]))
    if not all_dates:
        return ""
    em = {str(p["date"]): float(p["equity"]) for p in elite_curve if p.get("equity") is not None}
    bm = {str(p["date"]): float(p["equity"]) for p in base_curve if p.get("equity") is not None}
    # 对齐：两条曲线各自在自己的第一个日期之前用 100 万
    eq_series = []
    bs_series = []
    last_e = 1_000_000.0
    last_b = 1_000_000.0
    first_e = min(em.keys()) if em else ""
    first_b = min(bm.keys()) if bm else ""
    for d in all_dates:
        if em:
            if d in em:
                last_e = em[d]
            elif d < first_e:
                last_e = 1_000_000.0
            eq_series.append((d, last_e))
        if bm:
            if d in bm:
                last_b = bm[d]
            elif d < first_b:
                last_b = 1_000_000.0
            bs_series.append((d, last_b))
    vals = [v for _, v in eq_series] + [v for _, v in bs_series] + [1_000_000.0]
    vmin, vmax = min(vals), max(vals)
    if vmax <= vmin:
        vmax = vmin + 10000
    pad = (vmax - vmin) * 0.08 + 5000
    vmin -= pad
    vmax += pad
    left, right, top, bottom = 66, 18, 16, 30
    w, h = width - left - right, height - top - bottom

    def x_of(i: int) -> float:
        return left + (w * i / max(1, len(all_dates) - 1))

    def y_of(v: float) -> float:
        return top + h - (v - vmin) / (vmax - vmin) * h

    parts = [f'<svg viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="100万模拟账户净值曲线">']
    # grid + y labels
    for k in range(5):
        v = vmin + (vmax - vmin) * k / 4.0
        y = y_of(v)
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
        parts.append(f'<text x="{left-8}" y="{y+4:.1f}" text-anchor="end" font-size="11" fill="#94a3b8">{v/10000:.0f}万</text>')
    # 100万 reference
    y1m = y_of(1_000_000.0)
    parts.append(f'<line x1="{left}" y1="{y1m:.1f}" x2="{width-right}" y2="{y1m:.1f}" stroke="#94a3b8" stroke-width="1" stroke-dasharray="4 4"/>')
    # x labels
    n = len(all_dates)
    tick_idx = sorted(set([0, n // 4, n // 2, (3 * n) // 4, n - 1])) if n > 1 else [0]
    for i in tick_idx:
        x = x_of(i)
        parts.append(f'<line x1="{x:.1f}" y1="{top+h}" x2="{x:.1f}" y2="{top+h+4}" stroke="#94a3b8"/>')
        parts.append(f'<text x="{x:.1f}" y="{height-10}" text-anchor="middle" font-size="11" fill="#94a3b8">{all_dates[i][5:]}</text>')

    def line_pts(series):
        return " ".join(f"{x_of(all_dates.index(d)):.1f},{y_of(v):.1f}" for d, v in series)

    if bs_series:
        parts.append(f'<polyline fill="none" stroke="#64748b" stroke-width="1.8" points="{line_pts(bs_series)}"/>')
    if eq_series:
        parts.append(f'<polyline fill="none" stroke="#dc2626" stroke-width="2.4" points="{line_pts(eq_series)}"/>')
    # endpoints
    def end_label(series, color, label, dy):
        if not series:
            return
        d, v = series[-1]
        x = x_of(all_dates.index(d)); y = y_of(v)
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{color}"/>')
        anchor = "end" if x > width - 130 else "start"
        tx = x - 7 if anchor == "end" else x + 7
        txt = f"{label} {v/10000:.1f}万"
        parts.append(f'<text x="{tx:.1f}" y="{y+dy:.1f}" text-anchor="{anchor}" font-size="11.5" font-weight="700" fill="{color}">{txt}</text>')

    end_label(eq_series, "#dc2626", "精英策略", -8)
    end_label(bs_series, "#64748b", "无脑全榜", 15)
    parts.append('</svg>')
    return "".join(parts)


def _svg_rolling(rolling: List[Dict[str, Any]], width: int = 1120, height: int = 190) -> str:
    if not rolling:
        return ""
    vals = [float(p["win"]) for p in rolling if p.get("win") is not None]
    if not vals:
        return ""
    vmin = min(min(vals), 50.0) - 6
    vmax = max(max(vals), 50.0) + 6
    vmin = max(0.0, vmin)
    left, right, top, bottom = 54, 16, 12, 26
    w, h = width - left - right, height - top - bottom
    n = len(rolling)

    def x_of(i: int) -> float:
        return left + (w * i / max(1, n - 1))

    def y_of(v: float) -> float:
        return top + h - (v - vmin) / max(1e-9, (vmax - vmin)) * h

    parts = [f'<svg viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="滚动胜率曲线">']
    for k in range(4):
        v = vmin + (vmax - vmin) * k / 3.0
        y = y_of(v)
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" stroke="#e2e8f0"/>')
        parts.append(f'<text x="{left-8}" y="{y+4:.1f}" text-anchor="end" font-size="11" fill="#94a3b8">{v:.0f}%</text>')
    y50 = y_of(50.0)
    parts.append(f'<line x1="{left}" y1="{y50:.1f}" x2="{width-right}" y2="{y50:.1f}" stroke="#94a3b8" stroke-dasharray="4 4"/>')
    parts.append(f'<text x="{width-right}" y="{y50-4:.1f}" text-anchor="end" font-size="10.5" fill="#94a3b8">50% 盈亏分界</text>')
    pts = " ".join(f"{x_of(i):.1f},{y_of(float(p['win'])):.1f}" for i, p in enumerate(rolling))
    parts.append(f'<polyline fill="none" stroke="#b45309" stroke-width="2.2" points="{pts}"/>')
    # x labels first/mid/last
    for i in sorted(set([0, n // 2, n - 1])):
        parts.append(f'<text x="{x_of(i):.1f}" y="{height-8}" text-anchor="middle" font-size="10.5" fill="#94a3b8">{_esc(str(rolling[i]["date"]))[5:]}</text>')
    parts.append('</svg>')
    return "".join(parts)


# ---------------------------------------------------------------------------
# 各区块渲染
# ---------------------------------------------------------------------------

def _kpis(rep: Dict[str, Any]) -> str:
    s = rep.get("summary") or {}
    em = s.get("elite_main") or {}
    bm = s.get("baseline_open") or {}
    pm = s.get("elite_portfolio") or {}
    bpm = s.get("baseline_portfolio") or {}
    seats = rep.get("seat_summary") or {}
    today = rep.get("today") or {}
    cards = [
        ("无脑跟全榜\nT+1开盘→T+2收盘", _metric_value(bm.get("mean"), pct=True),
         f"胜率 {bm.get('win', '—')}% · 样本 {bm.get('n', '—')} 次", "#64748b"),
        ("精英主策略\n开盘<5% 且非ST", _metric_value(em.get("mean"), pct=True),
         f"胜率 {em.get('win', '—')}% · 扣费后 {em.get('net_mean', '—')}% · {em.get('n', '—')} 次", "#dc2626"),
        ("100万模拟账户\n主策略近一年", _metric_value(pm.get("total_ret"), pct=True),
         f"期末 {_wan(pm.get('final_equity'))} · 最大回撤 {pm.get('max_dd', '—')}%", "#b45309"),
        ("对照：无脑全榜\n同样仓位规则", _metric_value(bpm.get("total_ret"), pct=True),
         f"期末 {_wan(bpm.get('final_equity'))} · 最大回撤 {bpm.get('max_dd', '—')}%", "#475569"),
        ("正期望席位 / 精英", f"{s.get('top_seats', '—')} / {s.get('elite_seats', '—')}",
         f"总席位 {seats.get('total_seats', '—')} 个 · 大多数席位长期是负收益", "#2563eb"),
        (f"今日精英信号（{today.get('date', '—')}）", f"{s.get('today_elite_signals', '—')} 只",
         f"含ST共 {len(today.get('elite_signals') or [])} 只 · 今日上榜 {s.get('today_count', '—')} 只 · 明早 9:25 执行", "#7c3aed"),
    ]
    out = ['<div class="lhb-kpis">']
    for k, v, n, c in cards:
        out.append(f'<div class="lhb-kpi" style="--c:{c};"><div class="k">{_esc(k).replace(chr(10), "<br/>")}</div><div class="v">{v}</div><div class="n">{_esc(n)}</div></div>')
    out.append('</div>')
    return "".join(out)


def _metric_value(v: Any, pct: bool = True) -> str:
    if v is None:
        return "—"
    try:
        x = float(v)
    except Exception:
        return _esc(str(v))
    cls = "up" if x > 0 else ("down" if x < 0 else "")
    sign = "+" if x > 0 else ""
    txt = f"{sign}{x:.2f}%" if pct else f"{sign}{x:.2f}"
    return f'<span class="{cls}">{txt}</span>' if cls else txt


def _render_today(rep: Dict[str, Any]) -> str:
    today = rep.get("today") or {}
    rows = today.get("rows") or []
    signals = today.get("elite_signals") or []
    active = today.get("active_seats") or []
    meta = today.get("seat_meta") or {}
    date = today.get("date") or rep.get("latest_date") or "—"
    out = [f'<div class="lhb-sec" id="today">']
    out.append(f'<h3>今日盘后看板 · {_esc(date)} <span class="lhb-tag amber">每日自动更新</span></h3>')
    out.append(f'<p class="desc">龙虎榜是 T 日盘后数据，今天买不到；下面这份清单就是给下一个交易日准备的。个股席位明细已抓取 {meta.get("stocks", len(rows))} 只（失败 {len(meta.get("failed") or [])} 只），生成于 {_esc(meta.get("generated", "—"))[:16].replace("T", " ")}。</p>')

    # 1) 精英席位今日买入
    out.append('<div class="lhb-box" style="margin-bottom:12px;"><h4>① 今日精英席位买了什么<span>只列历史正期望席位，ST 已单独标出</span></h4>')
    if signals:
        out.append('<div class="cp-scroll"><table class="cp-t lhb-today-table" style="min-width:760px;"><thead><tr><th>股票</th><th class="r">今日涨跌</th><th class="r">净买占比</th><th>上榜原因</th><th>精英席位（净买卖）</th><th>明日计划操作</th></tr></thead><tbody>')
        for s in signals:
            st_tag = _tag("ST 剔除", "amber") if s.get("is_st") else ""
            seats_txt = "<br/>".join(f"{_esc(x.get('short') or x.get('seat'))} <span class=\"lhb-sub\">({_esc(x.get('net_yi'))}亿)</span>" for x in (s.get("seats") or []))
            out.append(
                f'<tr><td><div class="lhb-name">{_esc(s.get("name"))}</div><div class="lhb-code">{_esc(s.get("code"))} {st_tag}</div></td>'
                f'<td class="r">{_pct(s.get("chg"))}</td><td class="r">{_plain_pct(s.get("net_ratio"))}</td>'
                f'<td>{_esc(s.get("cat") or "—")}</td><td>{seats_txt}</td><td style="font-size:11.5px;line-height:1.6;">{_esc(s.get("action") or "")}</td></tr>'
            )
        out.append('</tbody></table></div>')
    else:
        out.append('<div class="cp-note">今日活跃营业部买入清单里没有精英席位买入记录。空仓也是一种操作，不要为了交易而交易。</div>')
    out.append('</div>')

    # 2) 今日活跃席位净买前 10
    if active:
        out.append('<div class="lhb-box" style="margin-bottom:12px;"><h4>② 今日净买额最大的活跃营业部<span>仅作资金动向参考，不代表明天能买</span></h4><div class="cp-scroll"><table class="cp-t" style="min-width:760px;"><thead><tr><th>营业部</th><th>类型</th><th class="r">净买卖</th><th>买入股票（部分）</th></tr></thead><tbody>')
        for a in active:
            tags = ""
            if a.get("is_elite"):
                tags += _tag("精英", "red")
            elif a.get("is_top"):
                tags += _tag("正收益席位", "blue")
            stocks = "、".join(a.get("stocks") or [])
            more = f' <span class="lhb-sub">等 {a.get("stocks_more")} 只</span>' if a.get("stocks_more") else ""
            out.append(
                f'<tr><td><div class="lhb-name" style="font-size:12px;">{_esc(a.get("short") or a.get("seat_name"))}</div><div class="lhb-sub">{_esc(a.get("seat_name"))}</div></td>'
                f'<td>{_tag(a.get("type") or "—")} {tags}</td><td class="r">{_pct(a.get("net_yi"))}<div class="lhb-sub">单位：亿</div></td>'
                f'<td>{_esc(stocks)}{more}</td></tr>'
            )
        out.append('</tbody></table></div></div>')

    # 3) 今日全部上榜股（JS 筛选）
    out.append('<div class="lhb-box"><h4>③ 今日全部上榜股（可筛选）<span>按净买额占成交比排序，点击标签过滤</span></h4>')
    out.append('<div class="lhb-tools"><input id="lhb-today-q" type="search" placeholder="搜代码 / 名称 / 原因 / 席位" />')
    out.append('<div class="lhb-btns"><button class="on" data-lhb-filter="all">全部</button><button data-lhb-filter="elite">精英席位买入</button><button data-lhb-filter="inst">机构净买</button><button data-lhb-filter="nr8">净买占比≥8%</button><button data-lhb-filter="up">涨停(≥9.5%)</button></div><span class="cnt" id="lhb-today-cnt"></span></div>')
    out.append('<div class="cp-scroll"><table class="cp-t lhb-today-table" style="min-width:1040px;"><thead><tr><th>股票</th><th class="r">涨跌幅</th><th>上榜原因</th><th class="r">龙虎榜净买</th><th class="r">净买占比</th><th class="r">换手率</th><th>标签 / 解读</th><th>主要买方 / 卖方</th></tr></thead><tbody id="lhb-today-body"><tr><td colspan="8" class="lhb-sub">加载中…</td></tr></tbody></table></div>')
    out.append('</div></div>')
    return "".join(out)


def _render_comparisons(rep: Dict[str, Any]) -> str:
    comps = rep.get("comparisons") or []
    if not comps:
        return '<div class="lhb-sec"><h3>可执行收益对比</h3><div class="cp-note">本次构建缺少本地日线缓存（.cache/lhb/kline.pkl），无法计算 T+1 开盘/T+2 收盘 的可执行收益；页面其余模块仍正常展示，缓存恢复后会自动补上。</div></div>'
    out = ['<div class="lhb-sec" id="compare">']
    out.append('<h3>可执行收益对比：盘后出榜，真人最早 T+1 开盘才买得到</h3>')
    out.append('<p class="desc">统一口径：T 日盘后出榜 → T+1 开盘买入 → T+2 收盘卖出（A 股 T+1，买入当天不能卖）。剔除 T+1 开盘接近涨停买不到的事件；净收益=平均收益−双边 0.14% 成本。样本为近一年全部 A 股龙虎榜事件，按真实日线开盘/收盘价计算。</p>')
    out.append('<div class="cp-scroll"><table class="cp-t lhb-backtest-table" style="min-width:1080px;"><thead><tr><th>策略 / 口径</th><th>说明</th><th class="r">样本数</th><th class="r">平均收益</th><th class="r">胜率</th><th class="r">中位数</th><th class="r">扣费后</th><th class="r">持有到T+5</th><th class="r">T+5胜率</th><th class="r">T+1收盘才追</th></tr></thead><tbody>')
    for c in comps:
        m = c.get("metrics") or {}
        hl = ' class="hl"' if c.get("key") == "elite_main" else ""
        name = _esc(c.get("name"))
        if c.get("key") == "elite_main":
            name = "★ " + name.replace("★ ", "")
        out.append(
            f'<tr{hl}><td style="font-weight:800;color:#0f172a;">{name}</td><td style="font-size:11.5px;color:#64748b;">{_esc(c.get("desc") or "")}</td>'
            f'<td class="r">{m.get("n", "—")}</td><td class="r">{_pct(m.get("mean"))}</td><td class="r">{_plain_pct(m.get("win"), 1)}</td>'
            f'<td class="r">{_pct(m.get("median"))}</td><td class="r">{_pct(m.get("net_mean"))}</td>'
            f'<td class="r">{_pct(m.get("mean5"))}</td><td class="r">{_plain_pct(m.get("win5"), 1)}</td><td class="r">{_pct(m.get("mean_close"))}</td></tr>'
        )
    out.append('</tbody></table></div>')
    out.append('<div class="lhb-rule"><b>一句话结论：</b>无脑跟全榜在 T+1 开盘买是亏钱的（平均 −0.22%、胜率 44.6%）；拖到 T+1 收盘追更差（−0.78%）。赚钱效应集中在少数被历史验证过的精英席位、且不能在次日大幅高开时追。即使如此，主策略+1.27% 也是扣费前的统计均值，收益高度依赖少数大牛股，见下方风险声明。</div>')
    out.append('</div>')
    return "".join(out)


def _render_portfolio(rep: Dict[str, Any]) -> str:
    port = rep.get("portfolio") or {}
    elite = port.get("elite") or {}
    base = port.get("baseline") or {}
    if not elite or not elite.get("metrics"):
        return ""
    m = elite.get("metrics") or {}
    bm = base.get("metrics") or {}
    out = ['<div class="lhb-sec" id="portfolio">']
    out.append('<h3>100 万模拟账户：按真人规则逐日走一年</h3>')
    out.append(f'<p class="desc">规则：{_esc(elite.get("rule") or "")}。共出现 {port.get("elite_signals_count", "—")} 个主策略信号；受“最多同时持有 5 只、T+1 买入/次日才能卖”的仓位约束，实际成交 {elite.get("metrics", {}).get("trades", "—")} 笔，放弃 {elite.get("skipped", "—")} 个信号。同日信号多时优先“精英席位共振个数多 → T 日净买占比高”。</p>')
    # metrics cards
    items = [
        ("期末权益", _wan(m.get("final_equity")), f"初始 100 万 · {_esc(m.get('start_date', ''))} ~ {_esc(m.get('end_date', ''))}"),
        ("累计收益", _metric_value(m.get("total_ret")), f"年化 {m.get('ann_ret', '—')}%"),
        ("最大回撤", f"{m.get('max_dd', '—')}%", "账户级，不是单笔"),
        ("已平仓笔数", f"{m.get('trades', '—')} 笔", f"胜率 {m.get('win_rate', '—')}% · 平均每笔 {m.get('avg_trade', '—')}%"),
        ("盈亏比", f"{m.get('profit_factor', '—')}", "总盈利 / 总亏损（扣费后）"),
        ("对照：无脑全榜", _metric_value(bm.get("total_ret")), f"期末 {_wan(bm.get('final_equity'))} · 回撤 {bm.get('max_dd', '—')}%"),
    ]
    out.append('<div class="lhb-kpis three" style="margin:10px 0 12px;">')
    for k, v, n in items:
        out.append(f'<div class="lhb-kpi"><div class="k">{_esc(k)}</div><div class="v">{v}</div><div class="n">{n}</div></div>')
    out.append('</div>')

    # equity SVG
    out.append('<div class="lhb-legend"><span><i class="lhb-dot" style="background:#dc2626;"></i>精英主策略模拟账户</span><span><i class="lhb-dot" style="background:#64748b;"></i>无脑跟全榜（同仓位规则）</span><span>虚线=100 万本金线</span></div>')
    out.append('<div class="lhb-svg">' + _svg_equity(elite.get("curve") or [], base.get("curve") or []) + '</div>')
    # warn
    out.append('<div class="lhb-warnbox"><b>为什么账面翻倍，但别当真：</b>① 已成交 {0} 笔平均每笔只有 {1}%，而全部 {2} 个信号的均值是 {3}%（扣费后 {4}%）——仓位上限逼迫你在同一天的多个信号里挑选，实盘挑选结果未必更好；② 收益高度集中在少数大牛股，剔除最能涨的少数交易后优势会明显缩水；③ 精英席位是用“近一年战绩”倒推筛出来的，存在后视镜与幸存者偏差，未来会衰减；④ 未考虑滑点、封单买不到、停牌，最大回撤达到 {5}%，实盘很难拿住。请把它当“复盘工具 + 纪律训练”，不是稳赚策略。</div>'.format(
        m.get("trades", "—"), m.get("avg_trade", "—"), port.get("elite_signals_count", "—"),
        (rep.get("summary") or {}).get("elite_main", {}).get("mean", "—"),
        (rep.get("summary") or {}).get("elite_main", {}).get("net_mean", "—"), m.get("max_dd", "—")))

    # monthly + rolling in grid2
    monthly = elite.get("monthly") or []
    if monthly:
        out.append('<div class="lhb-grid2" style="margin-top:12px;">')
        out.append('<div class="lhb-box"><h4>主策略分月表现<span>账户收益按月初→月末权益计算</span></h4><div class="cp-scroll"><table class="lhb-mini" style="min-width:460px;"><thead><tr><th>月份</th><th class="r">信号</th><th class="r">成交</th><th class="r">笔胜率</th><th class="r">笔均净收益</th><th class="r">账户当月</th><th class="r">月末权益</th></tr></thead><tbody>')
        for row in monthly:
            out.append(
                f'<tr><td>{_esc(row.get("month"))}</td><td class="r">{row.get("signals", "—")}</td><td class="r">{row.get("trades", "—")}</td>'
                f'<td class="r">{_plain_pct(row.get("win_rate"), 1)}</td><td class="r">{_pct(row.get("avg_ret"))}</td>'
                f'<td class="r">{_pct(row.get("port_ret"))}</td><td class="r">{_wan(row.get("end_equity"))}</td></tr>'
            )
        out.append('</tbody></table></div></div>')
        out.append('<div class="lhb-box"><h4>胜率如何变化<span>滚动窗口胜率，用来判断策略是否失效</span></h4>')
        rolling = elite.get("rolling_win") or []
        if rolling:
            win_n = rolling[0].get("window", 60)
            out.append(f'<div class="lhb-legend"><span>滚动 {win_n} 笔已平仓交易的胜率</span><span>看趋势，不要只看一个月的胜率</span></div>')
            out.append('<div class="lhb-svg" style="padding:4px 6px;">' + _svg_rolling(rolling) + '</div>')
            first_w = rolling[0].get("win"); last_w = rolling[-1].get("win")
            out.append(f'<div class="cp-note">最近一年滚动胜率区间：{min(float(p["win"]) for p in rolling):.1f}% ~ {max(float(p["win"]) for p in rolling):.1f}%；期末（{_esc(rolling[-1].get("date"))}）为 {_esc(str(last_w))}%，期中 {_esc(str(first_w))}%→{_esc(str(last_w))}%。当滚动胜率连续跌破 45%，先减半仓或暂停跟单。</div>')
        else:
            out.append('<div class="cp-note">已平仓笔数不足，暂无滚动胜率。</div>')
        out.append('</div></div>')

    # recent trades
    trades = elite.get("trades_recent") or []
    if trades:
        out.append('<div class="lhb-box" style="margin-top:12px;"><h4>最近平仓记录（按卖出日，最新在前）<span>真实模拟：按开盘价买、收盘价卖、扣双边 0.14%</span></h4><div class="cp-scroll"><table class="cp-t" style="min-width:960px;"><thead><tr><th>信号日</th><th>买入日</th><th>卖出日</th><th>股票</th><th>精英席位</th><th class="r">开盘涨幅</th><th class="r">买入价</th><th class="r">卖出价</th><th class="r">净收益</th><th class="r">盈亏(元)</th></tr></thead><tbody>')
        for t in trades[:10]:
            out.append(
                f'<tr><td>{_esc(t.get("signal_date"))}</td><td>{_esc(t.get("entry_date"))}</td><td>{_esc(t.get("exit_date"))}</td>'
                f'<td><span class="lhb-name" style="font-size:12px;">{_esc(t.get("name"))}</span><div class="lhb-code">{_esc(t.get("code"))}</div></td>'
                f'<td style="font-size:11px;">{_esc(t.get("seats") or "—")}</td><td class="r">{_pct(t.get("gap"))}</td>'
                f'<td class="r">{_num(t.get("entry"), 2)}</td><td class="r">{_num(t.get("exit"), 2)}</td>'
                f'<td class="r">{_pct(t.get("ret_pct"))}</td><td class="r">{_yuan(t.get("pnl"))}</td></tr>'
            )
        out.append('</tbody></table></div></div>')
    out.append('</div>')
    return "".join(out)


def _render_seats(rep: Dict[str, Any]) -> str:
    seats = rep.get("seat_summary") or {}
    rank = rep.get("seat_rank") or []
    avoid = rep.get("avoid_seats") or []
    out = ['<div class="lhb-sec" id="seats">']
    out.append('<h3>席位榜：哪些大佬真能赚，哪些是反向指标</h3>')
    out.append('<p class="desc">口径：东方财富营业部战绩榜“近一年”。5日平均涨幅 = 该营业部历史买入个股上榜后 5 个交易日（从 T 日收盘起算）的平均涨幅；注意这是“上榜后”统计，不等于可成交收益，而且存在幸存者偏差。我们把 5 日平均 ≥3% 且 5 日买入次数 ≥30、1 日买入次数 ≥30 的席位定义为“精英席位”。</p>')
    # summary chips
    chips = [
        ("总席位", f"{seats.get('total_seats', '—')} 个", "近一年"),
        ("5日均≥3% 精英", f"{seats.get('elite_count', '—')} 个", f"≥0% 有 {seats.get('top_count', '—')} 个"),
        ("全席位5日均值中位数", f"{seats.get('median_seat_mean5', '—')}%", f"均值 {seats.get('avg_seat_mean5', '—')}%"),
        ("拉萨系席位", f"{seats.get('lasha_seats', '—')} 个", f"加权5日均 {seats.get('lasha_weighted5', '—')}%"),
        ("机构专用", f"{seats.get('institution_weighted5', '—')}%", "加权5日平均"),
        ("北向(股通专用)", f"{seats.get('north_weighted5', '—')}%", "加权5日平均"),
    ]
    out.append('<div class="lhb-kpis">')
    for k, v, n in chips:
        out.append(f'<div class="lhb-kpi" style="--c:#0f766e;"><div class="k">{_esc(k)}</div><div class="v" style="font-size:16px;">{_esc(v)}</div><div class="n">{_esc(n)}</div></div>')
    out.append('</div>')
    out.append('<div class="lhb-rule"><b>记住这两条：</b>拉萨系（散户大本营）12 个席位加权 5 日平均 {0}%，机构专用 {1}%，北向 {2}%；全市场营业部 5 日均值的中位数是 {3}%。跟着大多数席位买是负期望，只有极少数席位长期为正。</div>'.format(
        _esc(str(seats.get("lasha_weighted5", "—"))), _esc(str(seats.get("institution_weighted5", "—"))),
        _esc(str(seats.get("north_weighted5", "—"))), _esc(str(seats.get("median_seat_mean5", "—")))))

    # elite & positive table
    if rank:
        out.append('<div class="lhb-box" style="margin-top:12px;"><h4>正期望席位榜（精英 19 席 + 其他5日均>0席位，按5日均值排序）<span>红字=近一年5日均≥3%的精英</span></h4><div class="cp-scroll"><table class="cp-t" style="min-width:1050px;"><thead><tr><th>#</th><th>营业部</th><th>类型</th><th class="r">1日均</th><th class="r">1日胜率</th><th class="r">5日均</th><th class="r">5日胜率</th><th class="r">10日均</th><th class="r">10日胜率</th><th class="r">近一月</th><th class="r">近三月</th><th class="r">近六月</th><th>趋势</th></tr></thead><tbody>')
        for i, s in enumerate(rank, 1):
            badge = _tag("精英", "red") if s.get("is_elite") else _tag("正收益", "blue")
            out.append(
                f'<tr><td>{i}</td><td><div class="lhb-name" style="font-size:12px;">{_esc(s.get("seat_name"))}</div><div class="lhb-sub">{_esc(s.get("seat"))}</div>{badge}</td>'
                f'<td>{_esc(s.get("type") or "—")}</td><td class="r">{_pct(s.get("mean1"))}</td><td class="r">{_plain_pct(s.get("win1"), 1)}</td>'
                f'<td class="r" style="font-weight:800;">{_pct(s.get("mean5"))}</td><td class="r">{_plain_pct(s.get("win5"), 1)}</td>'
                f'<td class="r">{_pct(s.get("mean10"))}</td><td class="r">{_plain_pct(s.get("win10"), 1)}</td>'
                f'<td class="r">{_pct(s.get("p1"))}</td><td class="r">{_pct(s.get("p3"))}</td><td class="r">{_pct(s.get("p6"))}</td>'
                f'<td>{_tag(s.get("trend") or "—", "green" if s.get("trend") == "四周期全正" else "" )}</td></tr>'
            )
        out.append('</tbody></table></div><div class="cp-note">只展示了排名靠前的正期望席位；完整 73 个正收益席位请以每日更新的数据为准。“近一月/三月/六月”为该席位在对应周期的 5 日平均涨幅，用来看状态是否还在；四周期全正但近期转负的席位要降权。</div></div>')

    if avoid:
        out.append('<div class="lhb-box" style="margin-top:12px;"><h4>避雷榜：5 日平均最差的活跃席位（买入次数≥100）<span>这些名字出现在买方前五，短期反而是风险信号</span></h4><div class="cp-scroll"><table class="cp-t" style="min-width:760px;"><thead><tr><th>营业部</th><th>类型</th><th class="r">5日买入次数</th><th class="r">1日均</th><th class="r">1日胜率</th><th class="r">5日均</th><th class="r">5日胜率</th><th class="r">10日均</th></tr></thead><tbody>')
        for s in avoid:
            out.append(
                f'<tr><td><div class="lhb-name" style="font-size:12px;">{_esc(s.get("seat_name"))}</div></td><td>{_esc(s.get("type") or "—")}</td>'
                f'<td class="r">{s.get("n5", "—")}</td><td class="r">{_pct(s.get("mean1"))}</td><td class="r">{_plain_pct(s.get("win1"), 1)}</td>'
                f'<td class="r">{_pct(s.get("mean5"))}</td><td class="r">{_plain_pct(s.get("win5"), 1)}</td><td class="r">{_pct(s.get("mean10"))}</td></tr>'
            )
        out.append('</tbody></table></div></div>')
    out.append('</div>')
    return "".join(out)


def _render_seat_profiles(rep: Dict[str, Any]) -> str:
    profiles = rep.get("seat_profiles") or []
    pairs = rep.get("seat_cooccurrence") or []
    meta = rep.get("seat_profile_meta") or {}
    if not profiles:
        return ""
    out = ['<div class="lhb-sec" id="seat-profile">']
    out.append('<h3>席位画像：跟这个大佬买，历史上赚不赚钱、回撤多大</h3>')
    out.append(
        '<p class="desc">口径：把营业部“活跃榜”里的买入股票对齐到龙虎榜事件，按真人可执行的 T+1 开盘买、T+2 收盘卖计算样本；'
        f'样本少于 {meta.get("min_sample", 20)} 笔标记为「小样本」，{meta.get("reliable_sample", 30)} 笔以上才算达标。'
        '最大回撤按逐笔跟随收益复利累计的路径计算；净买入为营业部活跃榜累计净买额；协同席位是同日同股共同买入的关系。只是历史统计，不构成投资建议。</p>'
    )

    def _table(items: List[Dict[str, Any]], limit: int = 12) -> str:
        rows = []
        for i, p in enumerate(items[:limit], 1):
            small = _tag("小样本", "red") if p.get("small_sample") else ""
            elite = _tag("精英", "red") if p.get("is_elite") else (_tag("避雷", "blue") if p.get("is_avoid") else "")
            peers = "、".join(
                f'{_esc(str(c.get("seat_name") or c.get("seat") or "").replace("证券营业部", "").replace("证券股份有限公司", "").replace("有限公司", ""))}({int(c.get("co_count") or 0)}次)'
                for c in (p.get("co_seats") or [])[:2]
            ) or "—"
            rows.append(
                f'<tr><td data-label="序号">{i}</td><td data-label="营业部"><div class="lhb-name" style="font-size:12px;">{_esc(p.get("seat_name"))}</div>'
                f'<div class="lhb-sub">{_esc(p.get("type") or "—")}</div>{elite}{small}</td>'
                f'<td data-label="样本" class="r">{int(p.get("sample_n") or 0)}<div class="lhb-sub">{_esc(p.get("sample_note") or "")}</div></td>'
                f'<td data-label="胜率" class="r">{_plain_pct(p.get("win_rate"), 1)}</td>'
                f'<td data-label="平均跟随收益" class="r"><b>{_pct(p.get("avg_ret"))}</b></td>'
                f'<td data-label="最大回撤" class="r">{_pct(p.get("max_drawdown"))}</td>'
                f'<td data-label="最大单笔亏损" class="r">{_pct(p.get("worst_trade_pct"))}</td>'
                f'<td data-label="累计净买(亿)" class="r">{_num(p.get("net_buy_yi"), 2, plus=True)}</td>'
                f'<td data-label="活跃天数" class="r">{int(p.get("active_days") or 0)}</td>'
                f'<td data-label="协同席位" style="font-size:11.5px;">{peers}</td></tr>'
            )
        return (
            '<div class="cp-scroll lhb-stack"><table class="cp-t" style="min-width:1100px;"><thead><tr>'
            '<th>#</th><th>营业部</th><th class="r">样本</th><th class="r">胜率</th><th class="r">平均跟随收益</th>'
            '<th class="r">最大回撤</th><th class="r">最大单笔亏损</th><th class="r">累计净买(亿)</th><th class="r">活跃天数</th><th>协同席位</th>'
            '</tr></thead><tbody>' + "".join(rows) + '</tbody></table></div>'
        )

    out.append('<div class="lhb-box" style="margin-top:12px;"><h4>重点席位画像（先看前 12 个）<span>样本达标且精英/重点规避优先</span></h4>' + _table(profiles, 12) + '</div>')
    out.append(
        f'<div class="lhb-box" style="margin-top:12px;"><details><summary style="cursor:pointer;font-weight:800;font-size:12.5px;color:#0f172a;">展开全部 {len(profiles)} 个席位画像</summary>'
        + _table(profiles, len(profiles)) + '</details></div>'
    )
    if pairs:
        pair_rows = "".join(
            f'<tr><td data-label="席位 A"><div class="lhb-name" style="font-size:12px;">{_esc(p.get("a_name"))}</div></td>'
            f'<td data-label="席位 B"><div class="lhb-name" style="font-size:12px;">{_esc(p.get("b_name"))}</div></td>'
            f'<td data-label="同现次数" class="r">{int(p.get("co_count") or 0)}</td>'
            f'<td data-label="共同买入胜率" class="r">{_plain_pct(p.get("win_rate"), 1)}</td>'
            f'<td data-label="共同买入平均收益" class="r">{_pct(p.get("avg_ret"))}</td></tr>'
            for p in pairs[:25]
        )
        out.append(
            '<div class="lhb-box" style="margin-top:12px;"><h4>协同席位统计（同日同股共同买入，按同现次数排序）<span>共出现至少 '
            + str(int(meta.get("cooccur_min_days") or 2))
            + ' 次才列入</span></h4><div class="cp-scroll lhb-stack"><table class="cp-t" style="min-width:720px;"><thead><tr>'
            '<th>席位 A</th><th>席位 B</th><th class="r">同现次数</th><th class="r">共同买入胜率</th><th class="r">共同买入平均收益</th></tr></thead><tbody>'
            + pair_rows + '</tbody></table></div></div>'
        )
    out.append('</div>')
    return "".join(out)


def _render_groups(rep: Dict[str, Any]) -> str:
    groups = rep.get("groups") or []
    if not groups:
        return ""
    out = ['<div class="lhb-sec" id="patterns">']
    out.append('<h3>榜单规律：哪些榜能跟、哪些是坑</h3>')
    out.append('<p class="desc">口径：上榜日 T 日收盘 → 之后第 N 个交易日收盘的累计涨跌幅（东方财富官方“上榜后 N 日”字段，复权近似）。这只是“上榜后股价表现”，不是你能买到的收益，但能看清哪些类型的榜单胜率天然更高。</p>')
    out.append('<div class="lhb-grid2">')
    for g in groups:
        out.append(f'<div class="lhb-box"><h4>{_esc(g.get("group"))}<span>官方上榜后N日口径</span></h4><div class="cp-scroll"><table class="lhb-mini" style="min-width:420px;"><thead><tr><th>分档</th><th class="r">样本</th><th class="r">后1日</th><th class="r">1日胜率</th><th class="r">后5日</th><th class="r">5日胜率</th><th class="r">后10日</th><th class="r">10日胜率</th></tr></thead><tbody>')
        for row in g.get("rows") or []:
            out.append(
                f'<tr><td style="font-weight:700;color:#0f172a;">{_esc(row.get("label"))}</td><td class="r">{row.get("n", "—")}</td>'
                f'<td class="r">{_pct(row.get("r1_mean"))}</td><td class="r">{_plain_pct(row.get("r1_win"), 1)}</td>'
                f'<td class="r">{_pct(row.get("r5_mean"))}</td><td class="r">{_plain_pct(row.get("r5_win"), 1)}</td>'
                f'<td class="r">{_pct(row.get("r10_mean"))}</td><td class="r">{_plain_pct(row.get("r10_win"), 1)}</td></tr>'
            )
        out.append('</tbody></table></div></div>')
    out.append('</div>')
    out.append('<div class="lhb-rule"><b>怎么读这些表：</b>“换手率榜 / 振幅榜 / 跌幅榜”上榜后 1 日、5 日胜率普遍偏低，别把上榜当利好；“净买额占成交比 >15%”和“涨停/单日涨幅榜”官方后 1 日胜率高，但我们已经验证：这部分优势在 T+1 开盘买入时会被高开吃掉，必须叠加席位筛选与“开盘涨幅<5%”纪律。</div>')
    out.append('</div>')
    return "".join(out)


def _render_sop(rep: Dict[str, Any]) -> str:
    today = rep.get("today") or {}
    today_n = (rep.get("summary") or {}).get("today_elite_signals", "—")
    out = ['<div class="lhb-sec" id="sop">']
    out.append('<h3>每日操作手册：照着做就行，不靠盘中拍脑袋</h3>')
    out.append('<p class="desc">这套流程把“看龙虎榜”变成固定动作：盘后只做筛选，次日开盘按规则执行，T+2 到点卖出。目标是让每一笔交易都可复盘、胜率可跟踪，而不是每天追热点。</p>')
    out.append('<div class="lhb-steps">')
    steps = [
        ("盘后看榜与更新", "15:30–17:00", "本页每日自动更新：先看 ① 今日精英席位买了哪些票；再看 ② 涨停/净买占比是否配合；最后确认 ③ 席位榜里该席位近一月/三月是否仍为正。今天精英信号 " + str(today_n) + " 只（{0}）。".format(_esc(today.get("date") or "—"))),
        ("次日集合竞价筛选", "09:15–09:25", "只看名单里的票：高开 0%~5% 且不是一字涨停 → 留下；高开≥5% / 一字板 / 大幅低开（<-3%）→ 放弃。开盘涨幅用 9:25 集合竞价价格与 T 日收盘价之比计算，对应“开盘涨幅<5%”规则。"),
        ("开盘下单", "09:30–09:35", "按开盘价附近挂单买入（限价单，不追高）。单票最多 20% 总资金、同时最多 5 只；同日多个信号时优先精英席位共振（≥2 席）→ 净买占比高。ST、科创板/北交所、新股、成交额过小的一律不做。"),
        ("T+2 收盘卖出与复盘", "当日 14:50–15:00", "买入后的下一个交易日（T+2）收盘前无条件卖出，不补仓、不恋战、不因浮亏改计划。收盘后在“最近平仓记录”核对成交价；每月底看一次滚动胜率与最大回撤。"),
    ]
    for t, tm, p in steps:
        out.append(f'<div class="lhb-step"><div class="t">{_esc(t)}</div><div class="time">{_esc(tm)}</div><p>{_esc(p)}</p></div>')
    out.append('</div>')
    out.append('<div class="lhb-rule"><b>三条硬纪律：</b>① 单月账户回撤达到 10% 或连续 5 笔亏损 → 仓位减半，只记录不下单；② 不因为“今天没信号”就随便找一只榜上的票买，空仓是策略的一部分；③ 本页所有收益都是历史统计，实盘前先用小资金或模拟验证 1~2 个月，确认你自己能按纪律执行再放大。</div>')
    out.append('</div>')
    return "".join(out)


def _render_limitations(rep: Dict[str, Any]) -> str:
    assumptions = rep.get("assumptions") or []
    out = ['<div class="lhb-sec" id="limits">']
    out.append('<h3>局限与风险声明（请先读完再造神）</h3>')
    out.append('<ol style="margin:4px 0 0;padding-left:20px;font-size:12.5px;line-height:1.85;color:#475569;">')
    for a in assumptions:
        out.append(f"<li>{_esc(a)}</li>")
    out.append('</ol>')
    extra = [
        "本页只做历史统计与模拟复盘，不构成任何投资建议；龙虎榜数据是公开信息，但盘后公布时价格已定格，任何“跟着买必赚”的说法都不成立。",
        "若某天接口失败或数据未更新，页面会沿用上一份本地缓存并保留更新时间提示；请点击刷新或等待下一次同步。",
    ]
    out.append('<ul style="margin:8px 0 0;padding-left:20px;font-size:12.5px;line-height:1.85;color:#475569;">')
    for e in extra:
        out.append(f"<li>{_esc(e)}</li>")
    out.append('</ul></div>')
    return "".join(out)


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------

def render_lhb_page(rep: Dict[str, Any]) -> str:
    """把 lhb_follow.build_lhb_report() 的结果渲染成完整 HTML 页面。"""
    if not rep or not rep.get("ok"):
        reason = _esc((rep or {}).get("reason") or "龙虎榜数据暂时不可用")
        body = (
            f'<style>{_EXTRA_CSS}{_LHB_CSS}</style>'
            + _header("index.html", "返回首页", "龙虎榜跟单模拟")
            + f'<div class="cp-wrap"><div class="lhb-sec"><h3>龙虎榜数据暂时不可用</h3><p class="cp-note">原因：{reason}。多为上游接口临时限流或网络问题，稍后刷新通常会自动恢复；也可查看下方地址确认线上版本。</p></div></div>'
        )
        return _page("龙虎榜跟单模拟 · AlphaScope", body, "#b91c1c")

    s = rep.get("summary") or {}
    em = s.get("elite_main") or {}
    bm = s.get("baseline_open") or {}
    pm = s.get("elite_portfolio") or {}
    win = rep.get("window") or {}
    degraded = rep.get("degraded")
    latest = rep.get("latest_date") or (rep.get("today") or {}).get("date") or "—"
    lead = (
        f"统计区间 {_esc(win.get('start', '—'))} ~ {_esc(win.get('end', latest))}（{win.get('trading_days', '—')} 个交易日、"
        f"{win.get('events', '—')} 个 A 股上榜事件）。<b>无脑跟全榜</b>：T+1 开盘买→T+2 收盘卖平均 "
        f"<b>{bm.get('mean', '—')}%</b>、胜率 <b>{bm.get('win', '—')}%</b>；<b>只跟精英 19 席 + 开盘涨幅&lt;5% + 非ST</b>：平均 "
        f"<b>{em.get('mean', '—')}%</b>、胜率 <b>{em.get('win', '—')}%</b>；100 万模拟账户累计 "
        f"<b>{pm.get('total_ret', '—')}%</b>（最大回撤 {pm.get('max_dd', '—')}%）。"
    )
    body = [
        f'<style>{_EXTRA_CSS}{_LHB_CSS}</style>',
        _header("index.html", "返回首页", "龙虎榜 · 跟单大佬模拟"),
        '<div class="cp-wrap">',
        '<div class="lhb-hero">',
        '<h1>龙虎榜跟单模拟：跟着大佬抄，到底赚不赚钱？</h1>',
        f'<div class="sub">数据更新：{_esc(rep.get("generated_at", "—"))} · 最新交易日：{_esc(latest)} · 数据源：东方财富龙虎榜（AKShare）· 真实日线开盘/收盘价复盘 · 不构成投资建议</div>',
        f'<div class="verdict">{lead}</div>',
        '</div>',
    ]
    if degraded:
        body.append(f'<div class="lhb-warnbox">本次使用仓库内快照降级展示（原因：{_esc(rep.get("degraded_reason") or "上游接口暂不可用")}），数据可能不是今天最新。</div>')
    body.append(_kpis(rep))
    body.append(_render_today(rep))
    body.append(_render_comparisons(rep))
    body.append(_render_portfolio(rep))
    body.append(_render_seats(rep))
    body.append(_render_seat_profiles(rep))
    body.append(_render_groups(rep))
    body.append(_render_sop(rep))
    body.append(_render_limitations(rep))
    body.append(f'<div class="cp-foot">页面生成：{_esc(rep.get("generated_at", "—"))} · AlphaScope 龙虎榜跟单模拟 · 每个交易日盘后自动更新 · 历史回测不代表未来收益。</div>')
    body.append('</div>')
    # JS 数据与筛选脚本（CSS 已在 body 内，脚本也放 body 末尾）
    today_rows = (rep.get("today") or {}).get("rows") or []
    payload = json.dumps(today_rows, ensure_ascii=False).replace("</", "<\\/")
    body.append(f'<script>window.__LHB_TODAY__ = {payload};</script>')
    body.append(f'<script>{_TODAY_JS}</script>')
    return _page("龙虎榜跟单模拟 · AlphaScope", "".join(body), "#b91c1c")


def build_lhb_html(rep: Dict[str, Any]) -> str:
    return render_lhb_page(rep)