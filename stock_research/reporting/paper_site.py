"""量化模拟盘页面（paper.html）。

把 strategies/paper_trading.py 的结果渲染成静态页面：
- 结论先行 + 模拟盘当前状态；
- 下一交易日开盘要执行的模拟委托（直接告诉系统明天会怎么操作）；
- 三套策略历史回测对比与净值曲线（起点归一为 1.0）；
- 每个策略的当前持仓、成交记录、月度收益；
- 每日自动运行流程、规则与局限。
"""

from __future__ import annotations

import html
from typing import Any, Dict, List, Optional

from .capital_site import _EXTRA_CSS
from .sector_site import _header, _page

_PAPER_CSS = """
.pp-hero{background:linear-gradient(135deg,#0b1f3a 0%,#12324a 45%,#0f766e 100%);color:#fff;border-radius:18px;padding:22px 24px;margin:6px 0 16px;}
.pp-hero h1{margin:0 0 6px;font-size:25px;font-weight:800;letter-spacing:-.3px;line-height:1.35;}
.pp-hero .sub{font-size:12.5px;color:#cbd5e1;line-height:1.7;}
.pp-hero .verdict{font-size:13.5px;font-weight:600;line-height:1.85;margin-top:10px;color:#e2e8f0;}
.pp-hero .verdict b{color:#fde68a;}
.pp-kpis{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:10px;margin:12px 0 4px;}
@media(max-width:1080px){.pp-kpis{grid-template-columns:repeat(3,minmax(0,1fr));}}
@media(max-width:640px){.pp-kpis{grid-template-columns:repeat(2,minmax(0,1fr));}}
.pp-kpi{background:#fff;border:1px solid #e2e8f0;border-radius:13px;padding:11px 12px;box-shadow:0 1px 2px rgba(15,23,42,.04);border-top:3px solid var(--c,#2563eb);}
.pp-kpi .k{font-size:11px;color:#64748b;font-weight:700;}
.pp-kpi .v{font-size:19px;font-weight:800;margin-top:4px;color:#0f172a;font-variant-numeric:tabular-nums;line-height:1.35;}
.pp-kpi .n{font-size:11px;color:#94a3b8;margin-top:3px;line-height:1.5;}
.pp-sec{background:#fff;border:1px solid #e6eaf2;border-radius:16px;padding:16px 18px;margin:14px 0;box-shadow:0 1px 2px rgba(15,23,42,.03);}
.pp-sec > h3{margin:0 0 4px;font-size:17px;font-weight:800;color:#0f172a;display:flex;align-items:center;gap:8px;flex-wrap:wrap;}
.pp-sec > .desc{font-size:12.5px;color:#64748b;line-height:1.7;margin:0 0 10px;}
.pp-live-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:10px 0 4px;}
@media(max-width:960px){.pp-live-grid{grid-template-columns:1fr;}}
.pp-live-card{border:1px solid #e2e8f0;border-radius:14px;padding:12px 13px;background:#fbfdff;border-top:3px solid var(--c,#2563eb);}
.pp-live-card .lh{display:flex;justify-content:space-between;align-items:flex-start;gap:8px;}
.pp-live-card .nm{font-size:14px;font-weight:800;color:#0f172a;}
.pp-live-card .tag{font-size:10.5px;color:#64748b;font-weight:600;margin-top:2px;}
.pp-live-card .eq{font-size:21px;font-weight:800;margin-top:8px;color:#0f172a;font-variant-numeric:tabular-nums;}
.pp-live-card .eqs{font-size:11.5px;color:#64748b;margin-top:2px;line-height:1.6;}
.pp-live-card .orders{margin-top:8px;padding-top:8px;border-top:1px dashed #e2e8f0;font-size:11.5px;color:#475569;line-height:1.65;}
.pp-order-buy{display:inline-block;font-size:10.5px;font-weight:800;padding:1px 6px;border-radius:5px;background:#fee2e2;color:#b91c1c;margin-right:4px;}
.pp-order-sell{display:inline-block;font-size:10.5px;font-weight:800;padding:1px 6px;border-radius:5px;background:#dcfce7;color:#166534;margin-right:4px;}
.pp-tools{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:8px 0;}
.pp-legend{display:flex;gap:14px;flex-wrap:wrap;font-size:11.5px;color:#475569;margin:2px 0 4px;}
.pp-dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:4px;vertical-align:-1px;}
.pp-svg{background:#f8fafc;border:1px solid #e2e8f0;border-radius:12px;padding:8px 10px;margin:8px 0;}
.pp-svg svg{width:100%;height:auto;display:block;}
.pp-grid2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;align-items:start;}
@media(max-width:960px){.pp-grid2{grid-template-columns:1fr;}}
.pp-box{background:#fbfdff;border:1px solid #e2e8f0;border-radius:12px;padding:10px 12px;}
.pp-box h4{margin:0 0 7px;font-size:13.5px;font-weight:800;color:#0f172a;display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;}
.pp-box h4 span{font-size:11px;font-weight:600;color:#94a3b8;}
table.pp-mini{border-collapse:collapse;width:100%;font-size:11.5px;}
table.pp-mini th{color:#64748b;font-weight:700;text-align:left;padding:5px;border-bottom:1px solid #e2e8f0;white-space:nowrap;background:#f8fafc;}
table.pp-mini td{padding:5px;border-bottom:1px solid #eef2f8;color:#334155;vertical-align:top;line-height:1.5;}
table.pp-mini tr:last-child td{border-bottom:none;}
table.pp-mini td.r,table.pp-mini th.r{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap;}
table.pp-mini tr.hl td{background:#eff6ff;font-weight:700;}
.pp-empty{font-size:12px;color:#64748b;background:#f8fafc;border:1px dashed #cbd5e1;border-radius:10px;padding:12px;text-align:center;line-height:1.7;}
.pp-warnbox{background:#fef2f2;border:1px solid #fecaca;border-radius:12px;padding:10px 13px;font-size:12px;line-height:1.75;color:#991b1b;margin:8px 0;}
.pp-rule{background:#fffbeb;border:1px solid #fde68a;border-radius:12px;padding:10px 13px;font-size:12px;line-height:1.8;color:#78350f;margin-top:10px;}
.pp-rule b{color:#7c2d12;}
.pp-code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11px;color:#64748b;}
.pp-name{font-weight:800;color:#0f172a;text-decoration:none;}
.pp-name:hover{text-decoration:underline;}
.pp-sub{font-size:10.5px;color:#94a3b8;line-height:1.45;}
.pp-stratum{border-left:4px solid var(--c,#2563eb);}
.pp-stratum .head{display:flex;align-items:flex-start;justify-content:space-between;gap:10px;flex-wrap:wrap;}
.pp-stratum .nm{font-size:17px;font-weight:800;color:#0f172a;}
.pp-stratum .tag{font-size:11.5px;color:#64748b;font-weight:600;margin-top:2px;}
.pp-stratum .rule{font-size:12.5px;color:#475569;line-height:1.75;margin:8px 0 10px;}
.pp-month{display:flex;flex-wrap:wrap;gap:5px;margin-top:6px;}
.pp-month span{font-size:10.5px;padding:2px 6px;border-radius:6px;background:#f1f5f9;color:#475569;font-variant-numeric:tabular-nums;}
.pp-month span.up{background:#fef2f2;color:#b91c1c;}
.pp-month span.down{background:#ecfdf5;color:#047857;}
.pp-details{margin-top:10px;}
.pp-details summary{cursor:pointer;font-size:12px;font-weight:700;color:#475569;padding:4px 0;}
.pp-steps{counter-reset:s;display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;}
@media(max-width:960px){.pp-steps{grid-template-columns:repeat(2,minmax(0,1fr));}}
@media(max-width:600px){.pp-steps{grid-template-columns:1fr;}}
.pp-step{background:#f8fafc;border:1px solid #e2e8f0;border-radius:12px;padding:11px 12px;position:relative;}
.pp-step:before{counter-increment:s;content:counter(s);position:absolute;right:10px;top:8px;font-size:22px;font-weight:800;color:#e2e8f0;}
.pp-step .t{font-size:12px;font-weight:800;color:#0f172a;margin-bottom:4px;}
.pp-step p{margin:0;font-size:12px;line-height:1.7;color:#475569;}
.pp-chips{display:flex;gap:6px;flex-wrap:wrap;margin:4px 0 8px;}
.pp-chip{font-size:11px;font-weight:700;padding:3px 8px;border-radius:999px;background:#eef2f8;color:#475569;}
.pp-chip.buy{background:#fee2e2;color:#b91c1c;}
.pp-chip.ok{background:#dcfce7;color:#166534;}
.pp-group-title{display:flex;align-items:center;gap:8px;margin:14px 0 2px;font-size:13.5px;font-weight:800;color:#334155;}
.pp-group-title:before{content:"";width:4px;height:14px;border-radius:2px;background:#0f766e;display:inline-block;}
.pp-group-title span{font-size:11px;font-weight:600;color:#94a3b8;}
.pp-refs{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin-top:8px;}
@media(max-width:860px){.pp-refs{grid-template-columns:1fr;}}
.pp-ref{background:#fbfdff;border:1px solid #e2e8f0;border-radius:12px;padding:10px 12px;font-size:12px;line-height:1.7;color:#475569;}
.pp-ref a{font-weight:800;color:#0f766e;text-decoration:none;}
.pp-ref a:hover{text-decoration:underline;}
.pp-ref p{margin:4px 0 0;}
.pp-sel-kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:10px 0 12px;}
@media(max-width:900px){.pp-sel-kpis{grid-template-columns:repeat(2,minmax(0,1fr));}}
@media(max-width:560px){.pp-sel-kpis{grid-template-columns:1fr;}}
.pp-sel-kpi{background:#fbfdff;border:1px solid #e2e8f0;border-radius:12px;padding:10px 12px;border-top:3px solid var(--c,#2563eb);}
.pp-sel-kpi .k{font-size:11px;color:#64748b;font-weight:700;}
.pp-sel-kpi .v{font-size:19px;font-weight:800;margin-top:3px;color:#0f172a;font-variant-numeric:tabular-nums;}
.pp-sel-kpi .n{font-size:11px;color:#94a3b8;line-height:1.55;margin-top:3px;}
.pp-sel-grid{display:grid;grid-template-columns:1.05fr .95fr;gap:12px;align-items:start;margin:8px 0 4px;}
@media(max-width:960px){.pp-sel-grid{grid-template-columns:1fr;}}
.pp-sel-latest{background:linear-gradient(135deg,#f0fdfa,#eff6ff);border:1px solid #99f6e4;border-radius:14px;padding:12px 14px;}
.pp-sel-latest h4{margin:0 0 4px;font-size:13.5px;font-weight:800;color:#0f172a;}
.pp-sel-latest .d{font-size:11.5px;color:#475569;line-height:1.7;margin-bottom:8px;}
.pp-sel-picks{display:flex;gap:8px;flex-wrap:wrap;margin:6px 0 8px;}
.pp-sel-picks span{font-size:12px;font-weight:800;color:#115e59;background:#fff;border:1px solid #99f6e4;border-radius:999px;padding:4px 10px;}
.pp-sel-table{overflow-x:auto;}
.pp-sel-tag{display:inline-block;font-size:10.5px;font-weight:800;padding:1px 6px;border-radius:5px;background:#e2e8f0;color:#475569;white-space:nowrap;}
.pp-sel-tag.main{background:#dcfce7;color:#166534;}
.pp-sel-tag.warn{background:#fef3c7;color:#92400e;}
.pp-sel-note{font-size:11.5px;color:#64748b;line-height:1.75;margin:8px 0 0;}
"""


def _esc(v: Any) -> str:
    return html.escape("" if v is None else str(v))


def _num(v: Any, nd: int = 2) -> str:
    if v is None:
        return "—"
    try:
        return f"{float(v):,.{nd}f}"
    except Exception:
        return "—"


def _money(v: Any) -> str:
    if v is None:
        return "—"
    try:
        return f"¥{float(v):,.2f}"
    except Exception:
        return "—"


def _wan(v: Any) -> str:
    if v is None:
        return "—"
    try:
        x = float(v)
        return f"{x / 10000.0:,.2f} 万"
    except Exception:
        return "—"


def _pct(v: Any, nd: int = 2, plus: bool = True, cls: bool = True) -> str:
    if v is None:
        return "—"
    try:
        x = float(v)
    except Exception:
        return "—"
    sign = "+" if (plus and x > 0) else ""
    txt = f"{sign}{x:.{nd}f}%"
    if cls and abs(x) > 1e-9:
        return f'<span class="{"up" if x > 0 else "down"}">{txt}</span>'
    return txt


def _code_link(code: str, name: str, href: str = "") -> str:
    nm = _esc(name or code)
    if href:
        return f'<a class="pp-name" href="{_esc(href)}">{nm}</a><div class="pp-code">{_esc(code)}</div>'
    return f'<span class="pp-name">{nm}</span><div class="pp-code">{_esc(code)}</div>'


def _side_badge(side: str) -> str:
    side = (side or "").upper()
    if side == "BUY":
        return '<span class="pp-order-buy">买入</span>'
    if side == "SELL":
        return '<span class="pp-order-sell">卖出</span>'
    return _esc(side)


def _svg_equity(rep: Dict[str, Any]) -> str:
    strategies = rep.get("strategies") or []
    if not strategies:
        return ""
    eq0 = ((strategies[0].get("history") or {}).get("equity")) or []
    dates = [p.get("date") for p in eq0 if p.get("date")]
    if len(dates) < 2:
        return ""
    series: List[Dict[str, Any]] = []
    for s in strategies:
        vals = {str(p.get("date")): float(p.get("nav") or 0) for p in ((s.get("history") or {}).get("equity") or [])}
        series.append({"name": s.get("name"), "color": s.get("color") or "#2563eb", "map": vals})
    bench_curve = ((rep.get("benchmark") or {}).get("curve")) or []
    bench_map = {str(p.get("date")): float(p.get("nav") or 0) for p in bench_curve}
    series.append({"name": (rep.get("benchmark") or {}).get("name") or "基准", "color": "#94a3b8", "map": bench_map, "dash": True})

    all_vals = [v for s in series for v in s["map"].values() if v and v > 0]
    if not all_vals:
        return ""
    lo = min(all_vals)
    hi = max(all_vals)
    span = max(hi - lo, 0.05)
    lo = lo - span * 0.10
    hi = hi + span * 0.10
    W, H = 1120, 340
    pl, pr, pt, pb = 52, 18, 20, 30
    iw, ih = W - pl - pr, H - pt - pb
    n = len(dates)
    idx = {d: i for i, d in enumerate(dates)}

    def X(i: int) -> float:
        return pl + (i / max(n - 1, 1)) * iw

    def Y(v: float) -> float:
        return pt + (hi - v) / (hi - lo) * ih

    out = [f'<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="量化策略历史净值曲线">']
    # grid + y labels
    for k in range(5):
        val = lo + (hi - lo) * k / 4.0
        yy = Y(val)
        out.append(f'<line x1="{pl}" y1="{yy:.1f}" x2="{W-pr}" y2="{yy:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
        out.append(f'<text x="{pl-6}" y="{yy+4:.1f}" text-anchor="end" font-size="10.5" fill="#94a3b8">{val:.2f}</text>')
    # x labels
    for i in sorted({0, n // 2, n - 1}):
        anchor = "start" if i == 0 else ("end" if i == n - 1 else "middle")
        tx = pl if i == 0 else (W - pr if i == n - 1 else X(i))
        out.append(f'<text x="{tx:.1f}" y="{H-8}" text-anchor="{anchor}" font-size="10.5" fill="#94a3b8">{_esc(dates[i])}</text>')
    # baseline 1.0
    if lo < 1.0 < hi:
        out.append(f'<line x1="{pl}" y1="{Y(1.0):.1f}" x2="{W-pr}" y2="{Y(1.0):.1f}" stroke="#cbd5e1" stroke-dasharray="3 4" stroke-width="1"/>')
    for s in series:
        pts = []
        last = None
        for i, d in enumerate(dates):
            v = s["map"].get(d)
            if v is None:
                v = last
            else:
                last = v
            if v is not None and v > 0:
                pts.append((X(i), Y(v)))
        if not pts:
            continue
        path = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        dash = ' stroke-dasharray="6 4"' if s.get("dash") else ""
        out.append(f'<polyline points="{path}" fill="none" stroke="{s["color"]}" stroke-width="2.4"{dash} stroke-linejoin="round" stroke-linecap="round"/>')
        # 末端标签
        lx, ly = pts[-1]
        out.append(f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="3.2" fill="{s["color"]}"/>')
    out.append(f'<text x="{pl}" y="13" font-size="10.5" fill="#94a3b8">净值（2025-12-16 = 1.00）</text>')
    out.append("</svg>")
    legend = "".join(
        f'<span><i class="pp-dot" style="background:{s["color"]};"></i>{_esc(s["name"])}'
        + (f' <b>{s["map"].get(dates[-1], 0):.2f}</b>' if s["map"].get(dates[-1]) else "")
        + "</span>"
        for s in series
    )
    return f'<div class="pp-svg">{"".join(out)}</div><div class="pp-legend">{legend}</div>'


def _render_kpis(rep: Dict[str, Any]) -> str:
    live = rep.get("live_summary") or {}
    strat = rep.get("strategies") or []
    n_strat = live.get("strategy_count") or len(strat)
    bench = (rep.get("benchmark") or {}).get("metrics") or {}
    hist_best = max(strat, key=lambda s: ((s.get("history") or {}).get("metrics") or {}).get("total_ret") or -999) if strat else {}
    hb = (hist_best.get("history") or {}).get("metrics") or {}
    worst_dd = min([((s.get("history") or {}).get("metrics") or {}).get("max_dd") or 0 for s in strat] or [0])
    pending = live.get("pending_orders") or 0
    cards = [
        ("#2563eb", "模拟盘总权益", _money(live.get("equity")), f"{n_strat} 个策略账户 × 100 万，起始 {(_esc(live.get('created_date') or '—'))}"),
        ("#0f766e", "模拟盘累计收益", _pct(live.get("total_ret")), "前向模拟盘，仅统计启动后的真实行情"),
        ("#dc2626", f"历史回测最佳 · {hist_best.get('name', '—')}", _pct(hb.get("total_ret")), f"年化 {_pct(hb.get('ann_ret'))} · 最大回撤 {_pct(hb.get('max_dd'))}" + (" · ⚠含后视镜偏差" if hist_best.get("bias_note") else "")),
        ("#64748b", "同期沪深300ETF", _pct(bench.get("total_ret")), f"年化 {_pct(bench.get('ann_ret'))} · 最大回撤 {_pct(bench.get('max_dd'))}"),
        ("#b45309", "历史最大回撤（最差）", _pct(worst_dd), f"{n_strat} 套策略中回撤最大的一套；高收益伴随高波动"),
        ("#7c3aed", "下一交易日模拟指令", f"{pending} 单", "每日盘后自动生成，下一交易日开盘按规则执行"),
    ]
    html_cards = "".join(
        f'<div class="pp-kpi" style="--c:{c};"><div class="k">{_esc(k)}</div><div class="v">{v}</div><div class="n">{n}</div></div>'
        for c, k, v, n in cards
    )
    return f'<div class="pp-kpis">{html_cards}</div>'


def _group_strategies(strat: List[Dict[str, Any]]) -> List[tuple]:
    order = ["短期博弈", "中期波段", "长期价值"]
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for s in strat:
        key = str(s.get("horizon_label") or s.get("horizon") or "其他")
        groups.setdefault(key, []).append(s)
    out = [(g, groups[g]) for g in order if g in groups]
    out.extend((g, v) for g, v in groups.items() if g not in order)
    return out


def _render_live_cards(rep: Dict[str, Any]) -> str:
    strat = rep.get("strategies") or []
    live_sum = rep.get("live_summary") or {}
    n_strat = live_sum.get("strategy_count") or len(strat)
    out = ['<div class="pp-sec" id="live">']
    out.append('<h3>模拟盘现在进行到哪一步了</h3>')
    out.append(
        f'<p class="desc">从 {_esc(live_sum.get("created_date") or "2026-12-16")} 收盘建立首批信号，下一交易日开盘成交。'
        f'共 {n_strat} 套策略，每套独立 100 万虚拟资金，按短期/中期/长期分组并行运行；'
        '自动按规则交易、自动扣费，不需要手动下单；后续每个交易日盘后更新净值、持仓和下一日指令。</p>'
    )
    for gname, items in _group_strategies(strat):
        out.append(f'<div class="pp-group-title">{_esc(gname)}<span>{len(items)} 套策略</span></div>')
        out.append('<div class="pp-live-grid">')
        for s in items:
            lv = s.get("live") or {}
            orders = lv.get("pending_orders") or []
            pos = lv.get("positions") or []
            color = s.get("color") or "#2563eb"
            if orders:
                order_items = []
                for o in orders[:5]:
                    order_items.append(
                        f'<div>{_side_badge(o.get("side"))}<b>{_esc(o.get("name"))}</b> '
                        f'{_esc(o.get("code"))} · {(_wan(o.get("amount") or o.get("est_amount")) if o.get("side") == "BUY" else _num(o.get("shares"), 0) + " 股")}</div>'
                    )
                if len(orders) > 5:
                    order_items.append(f'<div class="pp-sub">另有 {len(orders) - 5} 单，详见下方清单</div>')
                order_html = "".join(order_items)
            elif pos:
                order_html = f'<div class="pp-sub">当前持有 {len(pos)} 只；下一交易日无调仓/止损指令，继续持有观察。</div>'
            else:
                order_html = '<div class="pp-sub">当前空仓，等待下一次策略信号。</div>'
            out.append(
                f'<div class="pp-live-card" style="--c:{color};">'
                f'<div class="lh"><div><div class="nm">{_esc(s.get("name"))}</div><div class="tag">{_esc(s.get("tag"))}</div></div>'
                f'<span class="pp-chip" style="background:{color}14;color:{color};">{_esc(s.get("horizon"))}</span></div>'
                f'<div class="eq">{_money(lv.get("equity"))}</div>'
                f'<div class="eqs">累计 {_pct(lv.get("total_ret"))} · 现金 {_wan(lv.get("cash"))} · 持仓 {len(pos)} 只</div>'
                f'<div class="orders"><b>待执行：</b>{len(orders)} 单<br>{order_html}</div>'
                f'</div>'
            )
        out.append("</div>")
    out.append("</div>")
    return "".join(out)


def _render_orders(rep: Dict[str, Any]) -> str:
    rows: List[str] = []
    total_buy = 0.0
    total_sell = 0.0
    for s in rep.get("strategies") or []:
        lv = s.get("live") or {}
        for o in lv.get("pending_orders") or []:
            side = str(o.get("side") or "").upper()
            amt = float(o.get("amount") or o.get("est_amount") or 0)
            if side == "BUY":
                total_buy += amt
                qty = f'买入金额 {_wan(o.get("amount"))}'
                if o.get("gap_max") is not None:
                    rule = f'T+1 开盘涨幅 0~{float(o.get("gap_max") or 0) * 100:.0f}% 且非涨停才成交；不符合则放弃'
                else:
                    rule = "下一交易日开盘价成交；一字涨停买不到则跳过"
            else:
                total_sell += amt
                qty = f'{_num(o.get("shares"), 0)} 股（约 {_wan(o.get("est_amount"))}）'
                rule = "下一交易日开盘价成交；一字跌停卖不出则顺延"
            rows.append(
                f'<tr><td><b style="color:{_esc(s.get("color"))};">{_esc(s.get("name"))}</b></td>'
                f'<td>{_side_badge(side)}</td>'
                f'<td><span class="pp-name">{_esc(o.get("name"))}</span><div class="pp-code">{_esc(o.get("code"))}</div></td>'
                f'<td class="r">{_esc(qty)}</td>'
                f'<td class="r">{_num(o.get("price_hint"))}</td>'
                f'<td>{_esc(o.get("reason"))}</td>'
                f'<td><span class="pp-sub">{_esc(rule)}</span></td></tr>'
            )
    out = ['<div class="pp-sec" id="orders">']
    out.append('<h3>下一交易日开盘操作清单（系统自动模拟执行）</h3>')
    out.append(
        f'<p class="desc">信号日 {_esc((rep.get("asof") or "—"))} 收盘生成，下一交易日 09:30 开盘按前复权开盘价成交'
        f'（买价加 0.05% 滑点、卖价减 0.05% 滑点），并扣佣金、印花税和过户费。'
        f'本批合计：买入约 <b>{_wan(total_buy)}</b>，卖出约 <b>{_wan(total_sell)}</b>。</p>'
    )
    if rows:
        out.append(
            '<div class="cp-scroll"><table class="cp-t" style="min-width:980px;"><thead><tr>'
            '<th>策略账户</th><th>操作</th><th>股票</th><th class="r">委托数量 / 金额</th><th class="r">参考价</th>'
            '<th>触发原因</th><th>执行规则</th></tr></thead><tbody>'
            + "".join(rows)
            + "</tbody></table></div>"
        )
        out.append(
            '<div class="pp-rule"><b>注意：</b>以上全部是模拟盘委托，不是实盘下单。账户保留现金是策略的一部分：'
            '沪深300ETF 跌破某策略对应的均线时，该策略自动把最多持仓数降到 2~3 只；'
            '龙虎榜跟单还必须满足次日高开 0~5%，因此经常只有部分账户出手，并非满仓梭哈；'
            '后续调仓日会重新计算。</div>'
        )
    else:
        out.append('<div class="pp-empty">下一交易日没有待执行委托。持仓按规则继续持有，直到下一次定期调仓或触发止损。</div>')
    out.append("</div>")
    return "".join(out)


def _render_comparison(rep: Dict[str, Any]) -> str:
    strat = rep.get("strategies") or []
    bench = (rep.get("benchmark") or {}).get("metrics") or {}
    rows = []
    for s in strat:
        m = (s.get("history") or {}).get("metrics") or {}
        is_lhb = str(s.get("kind") or "") == "lhb"
        reb = "事件驱动" if is_lhb else f'{int(s.get("rebalance_days") or 0)} 日'
        stop_txt = "不设固定" if not float(s.get("stop_loss") or 0) else f'-{_num(float(s.get("stop_loss") or 0) * 100, 0)}%'
        rows.append(
            f'<tr style="border-left:4px solid {_esc(s.get("color"))};">'
            f'<td><b style="color:{_esc(s.get("color"))};">{_esc(s.get("name"))}</b><div class="pp-sub">{_esc(s.get("horizon_label") or "")} · {_esc(s.get("tag"))}</div></td>'
            f'<td>{reb}</td>'
            f'<td class="r">{stop_txt}</td>'
            f'<td class="r"><b>{_pct(m.get("total_ret"))}</b></td>'
            f'<td class="r">{_pct(m.get("ann_ret"))}</td>'
            f'<td class="r">{_pct(m.get("max_dd"))}</td>'
            f'<td class="r">{_num(m.get("sharpe"))}</td>'
            f'<td class="r">{_num(m.get("win_rate"), 1)}%</td>'
            f'<td class="r">{_num(m.get("trades"), 0)}</td>'
            f'<td class="r">{_num(m.get("profit_factor"))}</td>'
            f'<td class="r">{_money(m.get("final_equity"))}</td></tr>'
        )
    rows.append(
        f'<tr style="border-left:4px solid #94a3b8;background:#f8fafc;">'
        f'<td><b>{_esc((rep.get("benchmark") or {}).get("name") or "沪深300ETF")}（买入持有）</b>'
        f'<div class="pp-sub">{_esc((rep.get("benchmark") or {}).get("code") or "510300")} · 前复权</div></td>'
        f'<td>不调仓</td><td class="r">—</td>'
        f'<td class="r"><b>{_pct(bench.get("total_ret"))}</b></td>'
        f'<td class="r">{_pct(bench.get("ann_ret"))}</td>'
        f'<td class="r">{_pct(bench.get("max_dd"))}</td>'
        f'<td class="r">{_num(bench.get("sharpe"))}</td>'
        f'<td class="r">—</td><td class="r">—</td><td class="r">—</td>'
        f'<td class="r">{_money(bench.get("final_equity"))}</td></tr>'
    )
    win = rep.get("window") or {}
    n_strat = len(strat)
    out = ['<div class="pp-sec" id="history">']
    out.append(f'<h3>历史回测对比：{n_strat} 套规则，同一区间，同一起点</h3>')
    out.append(
        f'<p class="desc">回测区间 {_esc(win.get("start", "—"))} ~ {_esc(win.get("end", "—"))}'
        f'（{win.get("trading_days", "—")} 个交易日），{n_strat} 套策略各从 100 万开始，T+1 开盘成交、扣全部成本。'
        '胜率 = 已平仓交易中盈利笔数占比；夏普按无风险利率 2% 估算。行研精选、红利价值、龙虎榜存在快照/后视镜偏差，'
        '已在下方各自卡片标注；历史回测仅用于验证规则，不代表未来收益。</p>'
    )
    out.append(
        '<div class="cp-scroll"><table class="cp-t" style="min-width:1080px;"><thead><tr>'
        '<th>策略</th><th>调仓周期</th><th class="r">止损</th><th class="r">累计收益</th><th class="r">年化</th>'
        '<th class="r">最大回撤</th><th class="r">夏普</th><th class="r">平仓胜率</th><th class="r">平仓笔数</th>'
        '<th class="r">盈亏比</th><th class="r">期末权益</th></tr></thead><tbody>'
        + "".join(rows)
        + "</tbody></table></div>"
    )
    out.append(f"<h3 style='margin-top:18px;'>{n_strat} 套策略历史净值曲线（归一为 1.0）</h3>")
    out.append(_svg_equity(rep))
    # 结论用实际回测数字动态生成，避免下次更新后文案与数据不一致
    if strat:
        parts = []
        for s in strat:
            mm = (s.get("history") or {}).get("metrics") or {}
            parts.append(
                f"<b>{_esc(s.get('name'))}</b> 累计 {_pct(mm.get('total_ret'))}、最大回撤 {_pct(mm.get('max_dd'))}、"
                f"平仓胜率 {_num(mm.get('win_rate'), 1)}%"
            )
        out.append(
            '<div class="pp-rule"><b>怎么读：</b>'
            + "；".join(parts)
            + f"。收益越高往往回撤越大，没有“全都最好”的策略；模拟盘 {len(strat)} 套策略并行跑，用时间检验，"
            "不要只盯着收益最高的一条曲线就把全部资金押上去。</div>"
        )
    out.append("</div>")
    return "".join(out)


def _render_holdings_table(s: Dict[str, Any], universe_href: Dict[str, str]) -> str:
    pos = ((s.get("live") or {}).get("positions")) or []
    if not pos:
        return '<div class="pp-empty">尚未持仓。首批信号已生成，下一交易日开盘后才会出现持仓。</div>'
    rows = []
    for p in pos:
        href = universe_href.get(str(p.get("code")), "")
        rows.append(
            f'<tr><td>{_code_link(str(p.get("code")), str(p.get("name")), href)}</td>'
            f'<td class="r">{_num(p.get("shares"), 0)}</td>'
            f'<td class="r">{_num(p.get("cost_price"))}</td>'
            f'<td class="r">{_num(p.get("price"))}</td>'
            f'<td class="r">{_wan(p.get("market_value"))}</td>'
            f'<td class="r">{_num(p.get("weight"), 1)}%</td>'
            f'<td class="r">{_pct(p.get("pnl_pct"))}</td>'
            f'<td class="r">{_num(p.get("hold_days"), 0)} 日</td></tr>'
        )
    return (
        '<div class="cp-scroll"><table class="pp-mini" style="min-width:640px;"><thead><tr>'
        '<th>股票</th><th class="r">股数</th><th class="r">成本价</th><th class="r">最新价</th>'
        '<th class="r">市值</th><th class="r">占比</th><th class="r">盈亏</th><th class="r">持有</th></tr></thead><tbody>'
        + "".join(rows)
        + "</tbody></table></div>"
    )


def _render_trades_table(trades: List[Dict[str, Any]], universe_href: Dict[str, str], label: str = "") -> str:
    if not trades:
        return '<div class="pp-empty">暂无成交记录。</div>'
    rows = []
    for t in trades:
        href = universe_href.get(str(t.get("code")), "")
        pnl = f'<span class="{"up" if float(t.get("pnl") or 0) > 0 else "down"}">{_pct(t.get("pnl_pct"))}</span>' if t.get("pnl_pct") is not None else "—"
        rows.append(
            f'<tr><td class="r">{_esc(t.get("date"))}</td>'
            f'<td>{_side_badge(str(t.get("side") or ""))}</td>'
            f'<td>{_code_link(str(t.get("code")), str(t.get("name")), href)}</td>'
            f'<td class="r">{_num(t.get("price"), 3)}</td>'
            f'<td class="r">{_num(t.get("shares"), 0)}</td>'
            f'<td class="r">{pnl}</td>'
            f'<td style="word-break:break-word;"><span class="pp-sub">{_esc(t.get("reason"))}</span></td></tr>'
        )
    return (
        '<div class="cp-scroll"><table class="pp-mini" style="width:100%;">'
        '<thead><tr><th>日期</th><th>方向</th><th>股票</th><th class="r">成交价</th><th class="r">股数</th>'
        '<th class="r">盈亏</th><th>原因</th></tr></thead><tbody>'
        + "".join(rows)
        + "</tbody></table></div>"
    )


def _render_strategies(rep: Dict[str, Any], universe_href: Dict[str, str]) -> str:
    strat = rep.get("strategies") or []
    out: List[str] = []
    for gname, items in _group_strategies(strat):
        out.append(f'<div class="pp-group-title" style="margin-top:18px;">{_esc(gname)}<span>{len(items)} 套策略</span></div>')
        for s in items:
            sid = s.get("id")
            lv = s.get("live") or {}
            hist = s.get("history") or {}
            m = hist.get("metrics") or {}
            color = s.get("color") or "#2563eb"
            out.append(f'<div class="pp-sec pp-stratum" id="s-{_esc(sid)}" style="--c:{color};">')
            out.append(
                f'<div class="head"><div><div class="nm">{_esc(s.get("name"))}</div>'
                f'<div class="tag">{_esc(s.get("tag"))}</div></div>'
                f'<div class="pp-chips"><span class="pp-chip">历史 {_pct(m.get("total_ret"))}</span>'
                f'<span class="pp-chip">年化 {_pct(m.get("ann_ret"))}</span>'
                f'<span class="pp-chip">回撤 {_pct(m.get("max_dd"))}</span>'
                f'<span class="pp-chip">胜率 {_num(m.get("win_rate"), 1)}%</span></div></div>'
            )
            out.append(
                f'<div class="rule"><b>选股/信号：</b>{_esc(s.get("rule"))}<br>'
                f'<b>风控：</b>{_esc(s.get("regime_rule"))} {_esc(s.get("stop_rule"))}</div>'
            )
            if s.get("bias_note"):
                out.append(f'<div class="pp-warnbox"><b>偏差提示：</b>{_esc(s.get("bias_note"))}</div>')
            out.append('<div class="pp-grid2">')
            out.append(
                '<div class="pp-box"><h4>当前模拟持仓<span>'
                + _money(lv.get("equity"))
                + ' · 现金 ' + _wan(lv.get("cash"))
                + '</span></h4>'
                + _render_holdings_table(s, universe_href)
                + "</div>"
            )
            live_trades = lv.get("trades_recent") or []
            if live_trades:
                out.append(
                    '<div class="pp-box"><h4>模拟盘成交记录<span>前向模拟，最近 ' + str(len(live_trades)) + ' 笔</span></h4>'
                    + _render_trades_table(live_trades, universe_href)
                    + "</div>"
                )
            else:
                out.append(
                    '<div class="pp-box"><h4>历史回测最近交易<span>示例，真实模拟盘成交后这里会显示模拟盘记录</span></h4>'
                    + _render_trades_table(hist.get("recent_trades") or [], universe_href)
                    + "</div>"
                )
            out.append("</div>")
            months = hist.get("monthly") or []
            if months:
                chips = "".join(
                    f'<span class="{"up" if float(mo.get("ret") or 0) > 0 else ("down" if float(mo.get("ret") or 0) < 0 else "")}">'
                    f'{_esc(mo.get("month"))} {_pct(mo.get("ret"), 1, plus=False, cls=False)}</span>'
                    for mo in months
                )
                out.append(f'<div class="pp-details"><details><summary>查看历史回测月度收益（{len(months)} 个月）</summary><div class="pp-month">{chips}</div></details></div>')
            out.append("</div>")
    return "".join(out)


def _render_selector_chart(sel: Dict[str, Any]) -> str:
    ports = {p.get("id"): p for p in (sel.get("portfolios") or []) if isinstance(p, dict)}
    specs = [
        ("trusted_top3", "#2563eb", False),
        ("all_top3", "#d97706", True),
        ("equal_trusted", "#0f766e", False),
        ("benchmark", "#94a3b8", True),
    ]
    series = []
    for pid, color, dash in specs:
        p = ports.get(pid) or {}
        curve = p.get("curve") or []
        if not curve:
            continue
        mp = {str(e.get("date")): float(e.get("nav") or 0.0) for e in curve}
        series.append({"name": p.get("name") or pid, "color": color, "dash": dash, "map": mp})
    if not series:
        return ""
    dates = [str(e.get("date")) for e in (ports.get("trusted_top3") or {}).get("curve") or []]
    if len(dates) < 2:
        return ""
    all_vals = [v for s in series for v in s["map"].values() if v and v > 0]
    lo, hi = min(all_vals), max(all_vals)
    span = max(hi - lo, 0.05)
    lo -= span * 0.10
    hi += span * 0.10
    W, H = 1120, 330
    pl, pr, pt, pb = 52, 18, 20, 30
    iw, ih = W - pl - pr, H - pt - pb
    n = len(dates)

    def X(i: int) -> float:
        return pl + (i / max(n - 1, 1)) * iw

    def Y(v: float) -> float:
        return pt + (hi - v) / (hi - lo) * ih

    out = [f'<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="滚动样本外策略优选净值曲线">']
    for k in range(5):
        val = lo + (hi - lo) * k / 4.0
        yy = Y(val)
        out.append(f'<line x1="{pl}" y1="{yy:.1f}" x2="{W-pr}" y2="{yy:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
        out.append(f'<text x="{pl-6}" y="{yy+4:.1f}" text-anchor="end" font-size="10.5" fill="#94a3b8">{val:.2f}</text>')
    for i in sorted({0, n // 2, n - 1}):
        anchor = "start" if i == 0 else ("end" if i == n - 1 else "middle")
        tx = pl if i == 0 else (W - pr if i == n - 1 else X(i))
        out.append(f'<text x="{tx:.1f}" y="{H-8}" text-anchor="{anchor}" font-size="10.5" fill="#94a3b8">{_esc(dates[i])}</text>')
    if lo < 1.0 < hi:
        out.append(f'<line x1="{pl}" y1="{Y(1.0):.1f}" x2="{W-pr}" y2="{Y(1.0):.1f}" stroke="#cbd5e1" stroke-dasharray="3 4" stroke-width="1"/>')
    for s in series:
        pts = []
        last = None
        for i, d in enumerate(dates):
            v = s["map"].get(d, last)
            if v is not None and v > 0:
                last = v
                pts.append((X(i), Y(v)))
        if not pts:
            continue
        path = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        dash = ' stroke-dasharray="6 4"' if s.get("dash") else ""
        out.append(f'<polyline points="{path}" fill="none" stroke="{s["color"]}" stroke-width="2.4"{dash} stroke-linejoin="round" stroke-linecap="round"/>')
        lx, ly = pts[-1]
        out.append(f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="3.2" fill="{s["color"]}"/>')
    out.append(f'<text x="{pl}" y="13" font-size="10.5" fill="#94a3b8">样本外净值（{_esc(sel.get("oos_start") or "起点")} = 1.00）</text>')
    out.append("</svg>")
    legend = "".join(
        f'<span><i class="pp-dot" style="background:{s["color"]};"></i>{_esc(s["name"])}'
        + (f' <b>{s["map"].get(dates[-1], 0):.2f}</b>' if s["map"].get(dates[-1]) else "")
        + "</span>"
        for s in series
    )
    return f'<div class="pp-svg">{"".join(out)}</div><div class="pp-legend">{legend}</div>'


def _render_selector(rep: Dict[str, Any]) -> str:
    sel = rep.get("strategy_selector") or {}
    if not sel.get("ok"):
        return ""
    ports = [p for p in (sel.get("portfolios") or []) if isinstance(p, dict)]
    by_id = {p.get("id"): p for p in ports}
    main = by_id.get("trusted_top3") or {}
    eq_t = by_id.get("equal_trusted") or {}
    bench = by_id.get("benchmark") or {}
    all_top3 = by_id.get("all_top3") or {}
    champ = by_id.get("hindsight_best") or {}
    latest = sel.get("latest") or {}
    picks = latest.get("trusted_picks") or []
    sens = sel.get("sensitivity") or {}
    method = sel.get("method") or {}
    out = ['<div class="pp-sec" id="selector">']
    out.append('<h3>历史数据自动筛选最优策略（滚动样本外优选） <span class="pp-sel-tag main">新增</span></h3>')
    out.append(
        f'<p class="desc">为什么不能直接看“过去一年谁收益最高就买谁”？因为那等于提前看了答案（后视镜）。'
        f'这里按量化平台常用的 walk-forward 做法：每个调仓日只用当时已经发生的 {int(method.get("lookback") or 60)} 个交易日净值给策略打分，'
        f'选前 {int(method.get("top_k") or 3)} 名等权持有，持有 {int(method.get("rebalance_days") or 20)} 个交易日后再按新数据重新打分；'
        f'下一段行情对当时的决策来说是“没见过的样本外数据”。样本外区间 {_esc(sel.get("oos_start"))} ~ {_esc(sel.get("oos_end"))}（{int(sel.get("oos_days") or 0)} 个交易日）。</p>'
    )
    out.append('<div class="pp-sel-kpis">')
    cards = [
        ("#2563eb", "主方案 · 滚动优选可信池 Top3", _pct(main.get("total_ret")),
         f'年化 {_pct(main.get("ann_ret"))} · 最大回撤 {_pct(main.get("max_dd"))} · 夏普 {_num(main.get("sharpe"), 2)}'),
        ("#0f766e", "对照 · 等权持有可信池 7 套", _pct(eq_t.get("total_ret")),
         f'年化 {_pct(eq_t.get("ann_ret"))} · 最大回撤 {_pct(eq_t.get("max_dd"))} · 不淘汰不择时'),
        ("#64748b", "同期基准 · 沪深300ETF", _pct(bench.get("total_ret")),
         f'年化 {_pct(bench.get("ann_ret"))} · 最大回撤 {_pct(bench.get("max_dd"))}'),
        ("#b45309", "事后冠军（不可复制）", _pct(champ.get("total_ret")),
         f'{_esc(champ.get("name") or "—")}；用全期收益倒推，事先无法知道，仅作警示'),
    ]
    for c, k, v, n in cards:
        out.append(f'<div class="pp-sel-kpi" style="--c:{c};"><div class="k">{_esc(k)}</div><div class="v">{v}</div><div class="n">{n}</div></div>')
    out.append("</div>")

    out.append('<div class="pp-sel-grid">')
    out.append(
        f'<div class="pp-box"><h4>样本外净值对比 <span>{_esc(sel.get("oos_start"))} 起归一为 1.00</span></h4>'
        + _render_selector_chart(sel)
        + f'<div class="pp-sel-note">蓝线是主方案（可信池 Top3 滚动优选）；橙虚线是把 3 套含偏差策略也放进候选的对照，收益偏乐观；'
          f'绿线是 7 套可信策略每日等权；灰虚线是沪深300ETF。</div></div>'
    )
    # 最新信号
    out.append('<div class="pp-box pp-sel-latest">')
    out.append(f'<h4>最新信号：下一个持有周期的可信池 Top3 <span>截至 {_esc(latest.get("signal_date"))} 收盘</span></h4>')
    out.append(
        '<div class="d">用截至最新收盘的过去 60 个交易日净值打分，按同一套固定规则给出的下一周期候选；'
        '不是保证赚钱的推荐。历史回测中当前持有周期的选择日期为 '
        f'{_esc(latest.get("active_date"))}：{_esc("、".join(x.get("name", "") for x in latest.get("active_picks") or []))}。</div>'
    )
    if picks:
        out.append('<div class="pp-sel-picks">' + "".join(f'<span>{_esc(p.get("name"))}</span>' for p in picks) + "</div>")
        out.append('<div class="pp-sel-table"><table class="pp-mini"><thead><tr><th>排名</th><th>策略</th><th class="r">近60日收益</th><th class="r">夏普</th><th class="r">最大回撤</th><th class="r">综合分</th></tr></thead><tbody>')
        for i, p in enumerate(picks, 1):
            out.append(
                f'<tr><td>{i}</td><td><b>{_esc(p.get("name"))}</b></td>'
                f'<td class="r">{_pct(p.get("ret"))}</td><td class="r">{_num(p.get("sharpe"), 2)}</td>'
                f'<td class="r">{_pct(p.get("mdd"))}</td><td class="r">{_num(p.get("score"), 2)}</td></tr>'
            )
        out.append("</tbody></table></div>")
    else:
        out.append('<div class="pp-empty">暂无最新信号</div>')
    excluded_names = "、".join(x.get("name", "") for x in (sel.get("pool_excluded") or []))
    out.append(
        f'<p class="pp-sel-note">打分规则：近60日收益排名 40% + 近60日夏普排名 35% + 近60日最大回撤排名 25%；'
        f'主方案只在 {len(sel.get("pool_trusted") or [])} 套无偏差策略里选，'
        f'已剔除：{_esc(excluded_names)}。'
        f'每 {int(method.get("rebalance_days") or 20)} 个交易日调仓一次，换仓按单边 {_num(method.get("switch_cost_bps"), 1)}bp 扣成本。</p>'
    )
    out.append("</div></div>")

    # 全方案对比表
    out.append('<div class="pp-sel-table" style="margin-top:10px;"><table class="pp-mini"><thead><tr>'
               '<th>方案</th><th>角色</th><th class="r">样本外收益</th><th class="r">年化</th>'
               '<th class="r">最大回撤</th><th class="r">夏普</th><th>说明</th></tr></thead><tbody>')
    for p in ports:
        pid = str(p.get("id"))
        role = str(p.get("role") or "")
        tag_cls = "main" if pid == "trusted_top3" else ("warn" if ("偏乐观" in role or "不可复制" in role) else "")
        out.append(
            f'<tr class="{"hl" if pid == "trusted_top3" else ""}">'
            f'<td><b>{_esc(p.get("name"))}</b></td>'
            f'<td><span class="pp-sel-tag {tag_cls}">{_esc(role)}</span></td>'
            f'<td class="r">{_pct(p.get("total_ret"))}</td><td class="r">{_pct(p.get("ann_ret"))}</td>'
            f'<td class="r">{_pct(p.get("max_dd"))}</td><td class="r">{_num(p.get("sharpe"), 2)}</td>'
            f'<td>{_esc(p.get("note") or "")}</td></tr>'
        )
    out.append("</tbody></table></div>")

    # 调仓历史与敏感性
    rebs = sel.get("rebalances") or []
    out.append(f'<div class="pp-details"><details><summary>查看滚动调仓记录（{len(rebs)} 次，从 {_esc(rebs[0].get("date") if rebs else "—")} 开始）</summary>')
    out.append('<div class="pp-sel-table"><table class="pp-mini"><thead><tr><th>决策日</th><th>当时选出的前 3</th><th>持有区间</th><th class="r">换手</th><th class="r">扣成本</th></tr></thead><tbody>')
    for tr in rebs:
        out.append(
            f'<tr><td>{_esc(tr.get("date"))}</td><td>{_esc("、".join(tr.get("names") or []))}</td>'
            f'<td>{_esc(tr.get("hold_from"))} ~ {_esc(tr.get("hold_to"))}</td>'
            f'<td class="r">{_num(tr.get("turnover"), 3)}</td><td class="r">{_num(tr.get("cost_pct"), 4)}%</td></tr>'
        )
    out.append("</tbody></table></div></details></div>")
    out.append(
        f'<div class="pp-rule"><b>参数敏感性：</b>把“回看 40/60/90 日 × 选 2/3/4 套 × 10/20 日调仓”共 {int(sens.get("count") or 0)} 组常见组合都跑一遍，'
        f'有 {int(sens.get("positive") or 0)} 组样本外为正、{int(sens.get("beat_equal") or 0)} 组跑赢同期可信池等权，'
        f'中位收益 {_num(sens.get("median_ret"), 2)}%、中位最大回撤 {_num(sens.get("median_mdd"), 2)}%。'
        f'主方案固定采用 60/3/20，不按回测最优去挑参数；敏感性只用来检查结论是不是只靠一组幸运参数。</div>'
    )
    out.append('<ul style="margin:8px 0 0;padding-left:20px;font-size:12px;line-height:1.8;color:#475569;">')
    for n in sel.get("notes") or []:
        out.append(f"<li>{_esc(n)}</li>")
    out.append("</ul></div>")
    return "".join(out)


def _render_sop(rep: Dict[str, Any]) -> str:
    asof = rep.get("asof") or "—"
    n_strat = len(rep.get("strategies") or [])
    out = ['<div class="pp-sec" id="sop">']
    out.append('<h3>这套量化模拟盘每天怎么运转</h3>')
    out.append('<p class="desc">目标是让每一步都可复现、可复盘：系统只做规则内的动作，不因为盘中的涨跌临时改变计划。</p>')
    steps = [
        ("盘后抓取数据", f"每个交易日收盘后（约 16:40 后）自动抓取 A 股池与龙虎榜扩展标的前复权日线，并增量更新龙虎榜精英信号，更新到最近交易日 {_esc(asof)}。"),
        ("收盘计算信号", f"按 {n_strat} 套策略各自的条件计算排名、目标持仓和止损名单；价量策略只看截至当日收盘的行情，行研/红利使用最新研报快照，龙虎榜使用当日盘后公布数据。"),
        ("生成次日委托", "生成下一交易日开盘的买入/卖出委托：单只上限 20%，各策略按自己的规则最多持 2~5 只；龙虎榜策略额外要求 T+1 开盘涨幅在 0~5%。"),
        ("次日开盘模拟成交", "下一交易日 09:30 按开盘价模拟成交并扣费；一字涨停买不到、一字跌停卖不出会自动跳过；龙虎榜仓位在 T+2 收盘卖出，随后更新净值、持仓与成交记录。"),
    ]
    out.append('<div class="pp-steps">')
    for t, p in steps:
        out.append(f'<div class="pp-step"><div class="t">{_esc(t)}</div><p>{_esc(p)}</p></div>')
    out.append("</div>")
    out.append(
        '<div class="pp-rule"><b>为什么不做“看着涨了就追”：</b>所有策略都是收盘后出信号、次日开盘执行，'
        '回测已经把这部分高开/滑点和交易成本扣掉；模拟盘继续按同样规则跑，才能看出规则未来是否还有效。'
        '如果连续 20 个交易日跑输基准或回撤超过历史最大回撤，先暂停加仓，只记录不下结论。</div>'
    )
    out.append("</div>")
    return "".join(out)


def _render_references(rep: Dict[str, Any]) -> str:
    refs = rep.get("github_references") or []
    if not refs:
        return ""
    out = ['<div class="pp-sec" id="refs">']
    out.append('<h3>借鉴的 GitHub 开源量化项目</h3>')
    out.append(
        '<p class="desc">这次扩展策略前重新检索了 GitHub 上的量化回测/模拟盘项目，'
        '把适合 A 股日线模拟盘的做法整合进来；策略本身仍保持规则公开、参数固定，便于之后复盘。</p>'
    )
    out.append('<div class="pp-refs">')
    for r in refs:
        out.append(
            f'<div class="pp-ref"><a href="{_esc(r.get("url") or "#")}" target="_blank" rel="noopener noreferrer">{_esc(r.get("repo"))}</a>'
            f'<p>{_esc(r.get("learned"))}</p></div>'
        )
    out.append("</div></div>")
    return "".join(out)


def _render_rules(rep: Dict[str, Any]) -> str:
    out = ['<div class="pp-sec" id="rules">']
    out.append('<h3>规则、成本与局限（请先读完再使用）</h3>')
    out.append('<ol style="margin:4px 0 0;padding-left:20px;font-size:12.5px;line-height:1.85;color:#475569;">')
    for a in rep.get("assumptions") or []:
        out.append(f"<li>{_esc(a)}</li>")
    out.append("</ol>")
    extra = [
        "历史回测收益不等于未来收益，也不代表这套规则在实盘一定有效；策略参数（20/60/120 日等）是常用先验值，未按今年数据反复调参。",
        "模拟盘不接券商、不会发真实委托、不构成投资建议。数据源或网络异常时会沿用上一份快照，并在页面顶部显示降级提示。",
        "单只股票上限 20%、多数策略最多 5 只（行业轮动最多 4 只），行业集中度可能偏高；ST 股已从股票池剔除，但若持仓期间被 ST 或停牌，模拟成交可能无法按理想价格完成。",
        "龙虎榜策略按 T+1 开盘买、T+2 收盘卖，不设固定止损；一字跌停卖不出时会在下一交易日收盘继续尝试卖出。",
        "行研精选与红利价值使用当前研报/财务评分回看历史，存在后视镜偏差；它们的未来表现只看前向模拟盘，不要用历史曲线给它们下结论。",
    ]
    out.append('<ul style="margin:8px 0 0;padding-left:20px;font-size:12.5px;line-height:1.85;color:#475569;">')
    for e in extra:
        out.append(f"<li>{_esc(e)}</li>")
    out.append("</ul></div>")
    return "".join(out)


def render_paper_page(rep: Dict[str, Any]) -> str:
    """把 paper_trading.build_paper_report() 的结果渲染成完整 HTML 页面。"""
    if not rep or not rep.get("ok"):
        reason = _esc((rep or {}).get("reason") or "行情数据暂时不可用")
        body = (
            f"<style>{_EXTRA_CSS}{_PAPER_CSS}</style>"
            + _header("index.html", "返回首页", "量化模拟盘")
            + f'<div class="cp-wrap"><div class="pp-sec"><h3>量化模拟盘数据暂时不可用</h3>'
            f'<p class="cp-note">原因：{reason}。本地行情缓存缺失或上游接口临时失败时会出现此提示；'
            f'重新运行一次数据更新即可恢复，门户其他页面不受影响。</p></div></div>'
        )
        return _page("量化模拟盘 · AlphaScope", body, "#0f766e")

    live = rep.get("live_summary") or {}
    win = rep.get("window") or {}
    strat = rep.get("strategies") or []
    best_strategy = max(strat, key=lambda s: ((s.get("history") or {}).get("metrics") or {}).get("total_ret") or -999) if strat else {}
    hb = (best_strategy.get("history") or {}).get("metrics") or {}
    best_name = best_strategy.get("name") if best_strategy else "—"
    best_bias = "（⚠含后视镜/幸存者偏差，见下方标注）" if best_strategy.get("bias_note") else ""
    bench_m = (rep.get("benchmark") or {}).get("metrics") or {}
    asof = rep.get("asof") or "—"
    pending = live.get("pending_orders") or 0
    n_strat = live.get("strategy_count") or len(strat)
    univ = rep.get("universe") or {}
    quote_note = f'{univ.get("used", "—")} 只 A 股'
    if univ.get("quote_codes") and int(univ.get("quote_codes")) > int(univ.get("used") or 0):
        quote_note += f'（含龙虎榜扩展行情共 {univ.get("quote_codes")} 只）'
    lead = (
        f"模拟盘自 {_esc(live.get('created_date') or asof)} 收盘开始，{n_strat} 套策略各 100 万、分别独立记账，"
        f"覆盖短期博弈 / 中期波段 / 长期价值；当前合计权益 <b>{_money(live.get('equity'))}</b>（累计 {_pct(live.get('total_ret'))}），"
        f"下一交易日有 <b>{pending} 单</b>待系统模拟执行。历史回测区间 {_esc(win.get('start', '—'))} ~ {_esc(win.get('end', asof))}："
        f"最佳是 <b>{_esc(best_name)} {_pct(hb.get('total_ret'))}</b>{best_bias}，同期沪深300ETF {_pct(bench_m.get('total_ret'))}；"
        f"历史回测不代表未来，前向模拟盘需要持续跑几个月再判断。"
    )

    # 股票代码 → 研报链接（render_paper_page 不单独读 manifest；占位保留，有链接时自动生效）
    universe_href: Dict[str, str] = {}
    body = [
        f"<style>{_EXTRA_CSS}{_PAPER_CSS}</style>",
        _header("index.html", "返回首页", "量化模拟盘"),
        '<div class="cp-wrap">',
        '<div class="pp-hero">',
        f"<h1>量化模拟盘：{n_strat} 套策略，各 100 万，覆盖短期 / 中期 / 长期</h1>",
        f'<div class="sub">数据截至 {_esc(asof)} · 行情源：腾讯证券前复权日线 · 股票池 {_esc(quote_note)} · '
        f'历史回测 + 前向模拟盘 + 滚动样本外策略优选 · 不接实盘、不构成投资建议</div>',
        f'<div class="verdict">{lead}</div>',
        "</div>",
    ]
    if rep.get("degraded"):
        body.append(f'<div class="pp-warnbox">当前展示的是仓库快照降级版本（原因：{_esc(rep.get("degraded_reason") or "本地行情缓存不可用")}），数据可能不是最新。</div>')
    body.append(_render_kpis(rep))
    body.append('<div class="pp-tools"><a href="#selector" style="font-size:12.5px;font-weight:800;color:#0f766e;text-decoration:none;background:#ecfdf5;border:1px solid #a7f3d0;border-radius:999px;padding:6px 12px;">🔎 历史数据自动筛选最优策略（滚动样本外优选） ↓</a></div>')
    body.append(_render_live_cards(rep))
    body.append(_render_orders(rep))
    body.append(_render_comparison(rep))
    body.append(_render_selector(rep))
    body.append(_render_strategies(rep, universe_href))
    body.append(_render_references(rep))
    body.append(_render_sop(rep))
    body.append(_render_rules(rep))
    body.append(
        f'<div class="cp-foot">页面生成：{_esc(rep.get("generated_at", "—"))} · AlphaScope 量化模拟盘 · '
        f'每个交易日盘后更新 · 历史回测与模拟盘均不构成投资建议。</div>'
    )
    body.append("</div>")
    return _page("量化模拟盘 · AlphaScope", "".join(body), "#0f766e")


def build_paper_html(rep: Dict[str, Any]) -> str:
    return render_paper_page(rep)