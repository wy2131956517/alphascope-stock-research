"""盘中模拟实盘页面（docs/realtime_paper.html）。"""

from __future__ import annotations

import html
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from .sector_site import _CSS, _header
from .search_overlay import build_pool_search, render_search_overlay

_RT_CSS = """
.rt-hero{background:linear-gradient(135deg,#0b1f3a 0%,#144a7a 50%,#0f766e 100%);color:#fff;border-radius:18px;padding:22px 24px;margin:6px 0 14px;}
.rt-hero h1{margin:0 0 8px;font-size:25px;font-weight:800;letter-spacing:-.3px;line-height:1.35;}
.rt-hero .sub{font-size:12.5px;color:#cbd5e1;line-height:1.75;}
.rt-hero .verdict{font-size:13px;line-height:1.8;margin-top:9px;color:#e2e8f0;}
.rt-hero .verdict b{color:#fde68a;}
.rt-pill{display:inline-flex;align-items:center;gap:6px;padding:4px 11px;border-radius:999px;font-size:11.5px;font-weight:800;background:rgba(255,255,255,.14);color:#e2e8f0;border:1px solid rgba(255,255,255,.18);vertical-align:middle;margin-left:6px;}
.rt-pill .dot{width:7px;height:7px;border-radius:50%;background:#34d399;display:inline-block;}
.rt-pill.closed .dot{background:#fbbf24;}
.rt-kpis{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:10px;margin:12px 0 6px;}
@media(max-width:1080px){.rt-kpis{grid-template-columns:repeat(3,minmax(0,1fr));}}
@media(max-width:640px){.rt-kpis{grid-template-columns:repeat(2,minmax(0,1fr));}}
.rt-kpi{background:#fff;border:1px solid #e2e8f0;border-radius:13px;padding:11px 12px;box-shadow:0 1px 2px rgba(15,23,42,.04);border-top:3px solid var(--c,#2563eb);}
.rt-kpi .k{font-size:11px;color:#64748b;font-weight:700;}
.rt-kpi .v{font-size:19px;font-weight:800;margin-top:4px;color:#0f172a;font-variant-numeric:tabular-nums;line-height:1.35;}
.rt-kpi .n{font-size:11px;color:#94a3b8;margin-top:3px;line-height:1.5;}
.rt-sec{background:#fff;border:1px solid #e6eaf2;border-radius:16px;padding:16px 18px;margin:14px 0;box-shadow:0 1px 2px rgba(15,23,42,.03);}
.rt-sec > h3{margin:0 0 4px;font-size:17px;font-weight:800;color:#0f172a;display:flex;align-items:center;gap:8px;flex-wrap:wrap;}
.rt-sec > .desc{font-size:12.5px;color:#64748b;line-height:1.7;margin:0 0 10px;}
.rt-tools{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:8px 0 4px;}
.rt-tools a,.rt-tools button{font-size:12.5px;font-weight:800;text-decoration:none;border-radius:999px;padding:6px 12px;border:1px solid #cbd5e1;background:#f8fafc;color:#334155;cursor:pointer;font-family:inherit;}
.rt-tools a:hover,.rt-tools button:hover{border-color:#0f766e;color:#0f766e;}
.rt-tools .primary{background:#0f766e;border-color:#0f766e;color:#fff;}
.rt-warnbox{background:#fef2f2;border:1px solid #fecaca;border-radius:12px;padding:10px 13px;font-size:12px;line-height:1.75;color:#991b1b;margin:8px 0;}
.rt-warnbox b{color:#7f1d1d;}
.rt-note{background:#fffbeb;border:1px solid #fde68a;border-radius:12px;padding:10px 13px;font-size:12px;line-height:1.75;color:#78350f;margin:8px 0;}
.rt-chart-head{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px;}
.rt-chart-meta{font-size:11.5px;color:#64748b;line-height:1.6;}
.rt-live-dot{display:inline-block;width:8px;height:8px;border-radius:50%;background:#10b981;margin-right:5px;animation:rtPulse 1.8s infinite;}
@keyframes rtPulse{0%{box-shadow:0 0 0 0 rgba(16,185,129,.5);}70%{box-shadow:0 0 0 7px rgba(16,185,129,0);}100%{box-shadow:0 0 0 0 rgba(16,185,129,0);}}
.rt-chart-wrap{background:#f8fafc;border:1px solid #e2e8f0;border-radius:12px;padding:8px 8px 4px;margin:6px 0 4px;}
.rt-chart-wrap svg{width:100%;height:auto;display:block;min-height:190px;}
.rt-chart-foot{display:flex;gap:16px;flex-wrap:wrap;font-size:11.5px;color:#64748b;margin-top:6px;}
.rt-chart-foot b{color:#0f172a;font-variant-numeric:tabular-nums;}
.rt-table-wrap{overflow:auto;max-width:100%;border:1px solid #e2e8f0;border-radius:12px;margin-top:8px;}
.rt-table-wrap.tall{max-height:470px;}
table.rt-table{border-collapse:collapse;width:100%;min-width:980px;font-size:12px;}
table.rt-table th{position:sticky;top:0;z-index:2;background:#f1f5f9;color:#475569;font-weight:800;text-align:left;padding:8px 8px;border-bottom:1px solid #dbe3ee;white-space:nowrap;}
table.rt-table td{padding:7px 8px;border-bottom:1px solid #eef2f8;color:#334155;vertical-align:middle;line-height:1.5;white-space:nowrap;}
table.rt-table tr:last-child td{border-bottom:none;}
table.rt-table tr:hover td{background:#f8fbff;}
table.rt-table td.r,table.rt-table th.r{text-align:right;font-variant-numeric:tabular-nums;}
table.rt-table td.wrap,table.rt-table th.wrap{white-space:normal;min-width:160px;line-height:1.55;}
.rt-up{color:#dc2626 !important;}
.rt-down{color:#059669 !important;}
.rt-flat{color:#475569 !important;}
.rt-name{font-weight:800;color:#0f172a;}
.rt-sub{font-size:10.5px;color:#94a3b8;line-height:1.45;white-space:normal;}
.rt-tag{display:inline-block;font-size:10.5px;font-weight:800;padding:1px 7px;border-radius:999px;background:#eef2f8;color:#475569;}
.rt-tag-short{background:#fef2f2;color:#b91c1c;}
.rt-tag-mid{background:#eff6ff;color:#1d4ed8;}
.rt-tag-long{background:#f0fdf4;color:#15803d;}
.rt-side-buy{display:inline-block;font-size:10.5px;font-weight:800;padding:1px 7px;border-radius:6px;background:#fee2e2;color:#b91c1c;}
.rt-side-sell{display:inline-block;font-size:10.5px;font-weight:800;padding:1px 7px;border-radius:6px;background:#dcfce7;color:#166534;}
.rt-st-fill{display:inline-block;font-size:10.5px;font-weight:800;padding:1px 7px;border-radius:6px;background:#dcfce7;color:#166534;}
.rt-st-skip{display:inline-block;font-size:10.5px;font-weight:800;padding:1px 7px;border-radius:6px;background:#f1f5f9;color:#64748b;}
.rt-st-wait{display:inline-block;font-size:10.5px;font-weight:800;padding:1px 7px;border-radius:6px;background:#fffbeb;color:#b45309;}
.rt-filter-row{display:flex;gap:7px;flex-wrap:wrap;align-items:center;margin:8px 0 2px;}
.rt-filter-btn{font-size:11.5px;font-weight:800;padding:4px 10px;border-radius:999px;border:1px solid #dbe3ee;background:#f8fafc;color:#475569;cursor:pointer;font-family:inherit;}
.rt-filter-btn.on{background:#0f766e;border-color:#0f766e;color:#fff;}
.rt-input{font-size:12px;border:1px solid #dbe3ee;border-radius:8px;padding:5px 9px;color:#334155;background:#fff;font-family:inherit;min-width:160px;}
.rt-empty{font-size:12px;color:#64748b;background:#f8fafc;border:1px dashed #cbd5e1;border-radius:10px;padding:14px;text-align:center;line-height:1.7;}
.rt-grid2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:8px;}
@media(max-width:860px){.rt-grid2{grid-template-columns:1fr;}}
.rt-card{background:#fbfdff;border:1px solid #e2e8f0;border-radius:12px;padding:12px 14px;}
.rt-card h4{margin:0 0 6px;font-size:13.5px;font-weight:800;color:#0f172a;}
.rt-card ul{margin:0;padding-left:19px;font-size:12px;line-height:1.85;color:#475569;}
.rt-card code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:11px;background:#eef2f8;border-radius:4px;padding:1px 5px;color:#334155;white-space:normal;word-break:break-all;}
.rt-footer-note{font-size:11.5px;color:#94a3b8;line-height:1.7;margin-top:8px;}
@media(max-width:720px){.rt-hero{padding:18px 16px;}.rt-hero h1{font-size:21px;}.rt-sec{padding:13px 12px;}}
"""


def _esc(x: Any) -> str:
    return html.escape("" if x is None else str(x), quote=True)


def _money(v: Any, digits: int = 2) -> str:
    try:
        return f"{float(v):,.{digits}f}"
    except Exception:
        return "—"


def _wan(v: Any) -> str:
    try:
        return f"{float(v) / 10000.0:,.2f} 万"
    except Exception:
        return "—"


def _pct(v: Any, digits: int = 2) -> str:
    try:
        x = float(v)
        return f"{x:+.{digits}f}%"
    except Exception:
        return "—"


def _num(v: Any, digits: int = 2) -> str:
    try:
        return f"{float(v):,.{digits}f}"
    except Exception:
        return "—"


def _cls(v: Any) -> str:
    try:
        x = float(v)
        if x > 1e-9:
            return "rt-up"
        if x < -1e-9:
            return "rt-down"
    except Exception:
        pass
    return "rt-flat"


def _horizon_class(label: str) -> str:
    s = label or ""
    if "短" in s:
        return "rt-tag-short"
    if "中" in s:
        return "rt-tag-mid"
    if "长" in s:
        return "rt-tag-long"
    return ""


def _aggregate_positions(state: Dict[str, Any]) -> List[Dict[str, Any]]:
    agg: Dict[str, Dict[str, Any]] = {}
    for sid, acc in (state.get("accounts") or {}).items():
        for code, pos in (acc.get("positions") or {}).items():
            shares = int(pos.get("shares") or 0)
            if shares <= 0:
                continue
            cost_amount = shares * float(pos.get("cost_price") or 0)
            item = agg.setdefault(
                code,
                {
                    "code": code,
                    "tencent_code": pos.get("tencent_code") or "",
                    "name": pos.get("name") or code,
                    "shares": 0,
                    "cost_amount": 0.0,
                    "price": 0.0,
                    "prev_close": 0.0,
                    "strategies": [],
                    "strategy_count": 0,
                },
            )
            item["shares"] += shares
            item["cost_amount"] += cost_amount
            item["price"] = float(pos.get("last_price") or pos.get("cost_price") or 0)
            item["prev_close"] = float(pos.get("prev_close") or item["price"])
            item["strategies"].append(acc.get("name") or sid)
    out: List[Dict[str, Any]] = []
    for item in agg.values():
        shares = item["shares"]
        cost = item["cost_amount"] / shares if shares else 0.0
        price = item["price"]
        prev = item["prev_close"] or price
        mv = shares * price
        out.append(
            {
                "code": item["code"],
                "tencent_code": item["tencent_code"],
                "name": item["name"],
                "shares": shares,
                "cost_price": cost,
                "price": price,
                "prev_close": prev,
                "market_value": mv,
                "pnl": (price - cost) * shares,
                "pnl_pct": (price / cost - 1.0) * 100.0 if cost > 0 else 0.0,
                "today_pnl": (price - prev) * shares,
                "strategy_count": len(item["strategies"]),
                "strategies": item["strategies"][:6],
            }
        )
    out.sort(key=lambda x: x["market_value"], reverse=True)
    return out


def _chart_inner(points: List[Dict[str, Any]], baseline: float) -> str:
    """服务端首屏 SVG 折线（JS 加载后会按实时数据重绘）。"""
    W, H, padL, padR, padT, padB = 760, 240, 64, 18, 16, 28
    if not points:
        return (
            f'<text x="{W / 2:.0f}" y="{H / 2:.0f}" text-anchor="middle" fill="#94a3b8" '
            f'font-size="13">等待盘中实时数据…</text>'
        )
    vals = [float(p.get("equity") or 0) for p in points] + [float(baseline or 0)]
    vmin, vmax = min(vals), max(vals)
    span = max(vmax - vmin, abs(baseline) * 0.0001, 1.0)
    vmin -= span * 0.12
    vmax += span * 0.12
    n = len(points)

    def x_at(i: int) -> float:
        if n <= 1:
            return padL
        return padL + (W - padL - padR) * i / (n - 1)

    def y_at(v: float) -> float:
        return padT + (H - padT - padB) * (1 - (v - vmin) / (vmax - vmin))

    parts: List[str] = []
    # 横向网格
    for k in range(5):
        v = vmin + (vmax - vmin) * k / 4
        y = y_at(v)
        parts.append(
            f'<line x1="{padL}" y1="{y:.1f}" x2="{W - padR}" y2="{y:.1f}" stroke="#e2e8f0" stroke-width="1"/>'
            f'<text x="{padL - 6}" y="{y + 4:.1f}" text-anchor="end" font-size="10.5" fill="#94a3b8">{v / 10000:,.1f}万</text>'
        )
    yb = y_at(float(baseline or 0))
    parts.append(
        f'<line x1="{padL}" y1="{yb:.1f}" x2="{W - padR}" y2="{yb:.1f}" stroke="#94a3b8" stroke-width="1" stroke-dasharray="4 4"/>'
        f'<text x="{W - padR - 2}" y="{max(yb - 5, 11):.1f}" text-anchor="end" font-size="10" fill="#64748b">开盘权益</text>'
    )
    coords = [(x_at(i), y_at(float(p.get("equity") or 0))) for i, p in enumerate(points)]
    if len(coords) == 1:
        x0, y0 = coords[0]
        coords = [(x0, y0), (x0 + 1, y0)]
    path_d = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in coords)
    area_d = path_d + f" L {coords[-1][0]:.1f} {H - padB:.1f} L {coords[0][0]:.1f} {H - padB:.1f} Z"
    parts.append(f'<path d="{area_d}" fill="rgba(37,99,235,.08)" stroke="none"/>')
    parts.append(f'<path d="{path_d}" fill="none" stroke="#2563eb" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/>')
    lx, ly = coords[-1]
    parts.append(f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="3.6" fill="#2563eb" stroke="#fff" stroke-width="2"/>')
    parts.append(
        f'<text x="{min(max(lx - 6, padL + 6), W - padR - 6):.1f}" y="{max(ly - 9, 14):.1f}" '
        f'text-anchor="end" font-size="11" font-weight="700" fill="#1d4ed8">{float(points[-1].get("equity") or 0) / 10000:,.1f}万</text>'
    )
    parts.append(
        f'<text x="{padL}" y="{H - 8}" font-size="10.5" fill="#94a3b8">{_esc(points[0].get("t") or "")}</text>'
    )
    if len(points) > 1:
        parts.append(
            f'<text x="{W - padR}" y="{H - 8}" text-anchor="end" font-size="10.5" fill="#94a3b8">{_esc(points[-1].get("t") or "")}</text>'
        )
    return "".join(parts)


def _boot_payload(state: Dict[str, Any], aggregate: List[Dict[str, Any]]) -> Dict[str, Any]:
    accounts_payload: Dict[str, Any] = {}
    for sid, acc in (state.get("accounts") or {}).items():
        pos_payload: Dict[str, Any] = {}
        for code, pos in (acc.get("positions") or {}).items():
            pos_payload[code] = {
                "tc": pos.get("tencent_code") or "",
                "name": pos.get("name") or code,
                "shares": int(pos.get("shares") or 0),
                "available_shares": int(pos.get("available_shares") or 0),
                "cost_price": float(pos.get("cost_price") or 0),
                "price": float(pos.get("last_price") or pos.get("cost_price") or 0),
            }
        accounts_payload[sid] = {
            "name": acc.get("name") or sid,
            "horizon_label": acc.get("horizon_label") or "",
            "color": acc.get("color") or "#2563eb",
            "cash": float(acc.get("cash") or 0),
            "initial": float(acc.get("initial") or 1_000_000),
            "day_start_equity": float(acc.get("day_start_equity") or acc.get("equity") or 1_000_000),
            "positions": pos_payload,
        }
    day = state.get("day") or {}
    totals = state.get("totals") or {}
    return {
        "initial": float(totals.get("initial") or sum(float(a[1].get("initial") or 0) for a in (state.get("accounts") or {}).items())),
        "session_date": state.get("session_date") or "",
        "market_status": state.get("market_status") or "",
        "day": {
            "date": day.get("date") or "",
            "day_start_equity": float(day.get("day_start_equity") or totals.get("day_start_equity") or 0),
            "intraday": day.get("intraday") or [],
            "closed": bool(day.get("closed")),
            "high": float(day.get("high") or 0),
            "low": float(day.get("low") or 0),
        },
        "totals": totals,
        "accounts": accounts_payload,
        "aggregate": aggregate,
        "bench": state.get("benchmark") or {},
        "last_quote_time": state.get("last_quote_time") or "",
        "updated_at": state.get("updated_at") or "",
    }


def _kpi(label: str, value: str, note: str, vid: str, color: str, value_class: str = "") -> str:
    return (
        f'<div class="rt-kpi" style="--c:{color};">'
        f'<div class="k">{_esc(label)}</div>'
        f'<div class="v {value_class}" id="{vid}">{value}</div>'
        f'<div class="n" id="{vid}-sub">{note}</div></div>'
    )


def _render_positions(aggregate: List[Dict[str, Any]]) -> str:
    if not aggregate:
        return (
            '<div class="rt-empty">当前还没有持仓。每个交易日开盘后，系统会自动读取昨日收盘策略信号，'
            "按今日开盘价模拟成交；成交后这里实时显示 32 套账户合并持仓与逐笔盈亏。</div>"
        )
    rows = []
    for item in aggregate:
        strategies = "、".join(item.get("strategies") or [])
        rows.append(
            f'<tr data-code="{_esc(item["code"])}" data-tc="{_esc(item["tencent_code"])}">'
            f'<td><div class="rt-name">{_esc(item["name"])}</div><div class="rt-sub">{_esc(item["code"])} · 模拟持仓</div></td>'
            f'<td title="{_esc(strategies)}">{item["strategy_count"]} 套</td>'
            f'<td class="r">{int(item["shares"]):,}</td>'
            f'<td class="r">{_num(item["cost_price"], 3)}</td>'
            f'<td class="r" data-f="price">{_num(item["price"], 3)}</td>'
            f'<td class="r {_cls(item["today_pnl"])}" data-f="chg">—</td>'
            f'<td class="r" data-f="mv">{_num(item["market_value"], 2)}</td>'
            f'<td class="r {_cls(item["pnl"])}" data-f="pnl">{_num(item["pnl"], 2)}</td>'
            f'<td class="r {_cls(item["today_pnl"])}" data-f="today">{_num(item["today_pnl"], 2)}</td>'
            "</tr>"
        )
    return (
        '<div class="rt-table-wrap tall"><table class="rt-table" id="rt-pos-table">'
        "<thead><tr><th>代码 / 名称</th><th>持有策略</th><th class=\"r\">合计股数</th><th class=\"r\">加权成本</th>"
        "<th class=\"r\">现价（实时）</th><th class=\"r\">今日涨跌</th><th class=\"r\">市值</th>"
        "<th class=\"r\">浮动盈亏</th><th class=\"r\">今日盈亏</th></tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table></div>"
    )


def _render_accounts(state: Dict[str, Any]) -> str:
    accounts = state.get("accounts") or {}
    today = state.get("session_date") or ""
    orders_today = [o for o in (state.get("orders") or []) if o.get("date") == today] if today else []
    order_by_sid: Dict[str, int] = {}
    fill_by_sid: Dict[str, int] = {}
    for o in orders_today:
        sid = o.get("strategy_id") or ""
        order_by_sid[sid] = order_by_sid.get(sid, 0) + 1
        if o.get("status") == "FILLED":
            fill_by_sid[sid] = fill_by_sid.get(sid, 0) + 1
    rows = []
    for sid, acc in accounts.items():
        horizon = acc.get("horizon_label") or ""
        n_pos = len(acc.get("positions") or {})
        n_ord = order_by_sid.get(sid, 0)
        n_fill = fill_by_sid.get(sid, 0)
        if n_ord:
            note = f'<span class="rt-tag">今日成交 {n_fill}/{n_ord} 单</span>'
        elif n_pos:
            note = '<span class="rt-tag">持仓中</span>'
        else:
            note = '<span class="rt-tag">空仓待信号</span>'
        rows.append(
            f'<tr data-sid="{_esc(sid)}" data-horizon="{_esc(horizon)}" data-name="{_esc(acc.get("name") or sid)}">'
            f'<td><div class="rt-name">{_esc(acc.get("name") or sid)}</div>'
            f'<div class="rt-sub">{_esc(acc.get("tag") or sid)}</div></td>'
            f'<td><span class="rt-tag {_horizon_class(horizon)}">{_esc(horizon or "—")}</span></td>'
            f'<td class="r" data-f="equity">{_money(acc.get("equity"), 2)}</td>'
            f'<td class="r {_cls(acc.get("day_pnl"))}" data-f="day">{_pct(acc.get("day_ret_pct"))}</td>'
            f'<td class="r {_cls(acc.get("total_ret_pct"))}" data-f="total">{_pct(acc.get("total_ret_pct"))}</td>'
            f'<td class="r" data-f="cash">{_wan(acc.get("cash"))} / {n_pos} 只</td>'
            f"<td>{note}</td></tr>"
        )
    return (
        '<div class="rt-filter-row">'
        '<button type="button" class="rt-filter-btn on" data-acc-filter="全部">全部 32 套</button>'
        '<button type="button" class="rt-filter-btn" data-acc-filter="短期博弈">短期博弈</button>'
        '<button type="button" class="rt-filter-btn" data-acc-filter="中期波段">中期波段</button>'
        '<button type="button" class="rt-filter-btn" data-acc-filter="长期价值">长期价值</button>'
        '<input class="rt-input" id="rt-acc-q" type="search" placeholder="搜索策略名称或编号…" autocomplete="off">'
        "</div>"
        '<div class="rt-table-wrap tall"><table class="rt-table" id="rt-acc-table">'
        "<thead><tr><th>策略</th><th>方向</th><th class=\"r\">当前权益</th><th class=\"r\">今日收益</th>"
        "<th class=\"r\">累计收益</th><th class=\"r\">现金 / 持仓</th><th>状态</th></tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table></div>"
    )


def _render_orders(state: Dict[str, Any]) -> str:
    today = state.get("session_date") or ""
    orders = [o for o in (state.get("orders") or []) if o.get("date") == today] if today else []
    if not orders:
        return (
            '<div class="rt-empty">今日还没有执行委托记录。开盘后系统会读取昨日收盘信号，'
            "按今日开盘价模拟成交；每笔委托的成交或跳过原因都会记录在这里。</div>"
        )
    filled = sum(1 for o in orders if o.get("status") == "FILLED")
    skipped = sum(1 for o in orders if o.get("status") == "SKIPPED")
    rows = []
    # 展示顺序：成交在前，其次按策略；保持同一策略的原始顺序
    display = orders
    for o in display:
        side = "卖出" if o.get("side") == "SELL" else "买入"
        side_cls = "rt-side-sell" if o.get("side") == "SELL" else "rt-side-buy"
        status = o.get("status") or "SKIPPED"
        if status == "FILLED":
            st_html = '<span class="rt-st-fill">已成交</span>'
        elif status == "PENDING":
            st_html = '<span class="rt-st-wait">待执行</span>'
        else:
            st_html = '<span class="rt-st-skip">已跳过</span>'
        order_amt = o.get("order_amount")
        order_sh = o.get("order_shares")
        req_txt = f"金额 {_money(order_amt, 0)}" if order_amt is not None else (f"{int(order_sh):,} 股" if order_sh else "—")
        fill_txt = (
            f'{_num(o.get("fill_price"), 3)} × {int(o.get("fill_shares") or 0):,} 股'
            if status == "FILLED"
            else "—"
        )
        amt_fee = (
            f'{_money(o.get("amount"), 2)}<div class="rt-sub">费用 {_money(o.get("fee"), 2)}</div>'
            if status == "FILLED"
            else "—"
        )
        reason = o.get("skip_reason") if status == "SKIPPED" else (o.get("reason") or "")
        if status == "FILLED" and o.get("side") == "SELL" and o.get("pnl") is not None:
            reason_html = (
                f'{_esc(reason)}<div class="rt-sub">已实现盈亏 '
                f'<span class="{_cls(o.get("pnl"))}">{_money(o.get("pnl"), 2)}（{_pct(o.get("pnl_pct"))}）</span></div>'
            )
        else:
            reason_html = _esc(reason or "—")
        rows.append(
            f'<tr data-status="{_esc(status)}">'
            f'<td>{_esc(o.get("time") or "—")}</td>'
            f'<td><div class="rt-name">{_esc(o.get("strategy_name") or o.get("strategy_id") or "—")}</div>'
            f'<div class="rt-sub">信号日 {_esc(o.get("signal_date") or "—")}</div></td>'
            f'<td><span class="{side_cls}">{side}</span></td>'
            f'<td><div class="rt-name">{_esc(o.get("name") or o.get("code") or "—")}</div>'
            f'<div class="rt-sub">{_esc(o.get("code") or "")}</div></td>'
            f'<td class="r">{req_txt}</td>'
            f"<td>{st_html}</td>"
            f'<td class="r">{fill_txt}</td>'
            f'<td class="r">{amt_fee}</td>'
            f'<td class="wrap">{reason_html}</td></tr>'
        )
    return (
        '<div class="rt-filter-row">'
        '<button type="button" class="rt-filter-btn on" data-order-filter="ALL">全部</button>'
        '<button type="button" class="rt-filter-btn" data-order-filter="FILLED">已成交 ' + str(filled) + "</button>"
        '<button type="button" class="rt-filter-btn" data-order-filter="SKIPPED">已跳过 ' + str(skipped) + "</button>"
        "</div>"
        '<div class="rt-table-wrap tall"><table class="rt-table" id="rt-orders-table">'
        "<thead><tr><th>时间</th><th>策略 / 信号日</th><th>方向</th><th>标的</th><th class=\"r\">委托</th>"
        "<th>状态</th><th class=\"r\">成交价 × 股数</th><th class=\"r\">成交额 / 费用</th><th class=\"wrap\">说明</th></tr></thead>"
        "<tbody>"
        + "".join(rows)
        + "</tbody></table></div>"
    )


def _render_daily_history(state: Dict[str, Any]) -> str:
    hist = state.get("daily_history") or []
    if not hist:
        return (
            '<div class="rt-empty">还没有结算记录。每个交易日 15:00 收盘后会生成一条每日结算记录；'
            "前 60 个交易日是策略能否继续验证的关键样本。</div>"
        )
    rows = []
    for h in reversed(hist):
        closed = h.get("closed")
        rows.append(
            f"<tr><td>{_esc(h.get('date') or '—')}</td>"
            f'<td class="r">{_money(h.get("day_start_equity"), 2)}</td>'
            f'<td class="r">{_money(h.get("close_equity"), 2)}</td>'
            f'<td class="r {_cls(h.get("day_pnl"))}">{_money(h.get("day_pnl"), 2)}</td>'
            f'<td class="r {_cls(h.get("day_ret_pct"))}">{_pct(h.get("day_ret_pct"), 3)}</td>'
            f'<td class="r">{int(h.get("trades") or 0)} 笔 / {int(h.get("orders") or 0)} 单</td>'
            f'<td>{"已收盘结算" if closed else "记录中"}</td></tr>'
        )
    return (
        '<div class="rt-table-wrap"><table class="rt-table" id="rt-daily-table">'
        "<thead><tr><th>交易日</th><th class=\"r\">开盘前权益</th><th class=\"r\">收盘权益</th>"
        "<th class=\"r\">当日盈亏</th><th class=\"r\">当日收益率</th><th class=\"r\">成交 / 委托</th><th>状态</th></tr></thead>"
        "<tbody>" + "".join(rows) + "</tbody></table></div>"
    )


_RT_JS = r"""
<script>
window.RT_BOOT = __BOOT_JSON__;
(function(){
  var B = window.RT_BOOT || {};
  var LIVE = {};
  var chartPoints = (B.day && B.day.intraday ? B.day.intraday.slice() : []);
  var aggregate = B.aggregate || [];
  var accounts = B.accounts || {};

  function fa(n){
    try { return String(Math.round(Number(n))).replace(/\B(?=(\d{3})+(?!\d))/g, ","); }
    catch(e){ return "--"; }
  }
  function f2(n, d){
    var v = Number(n); if(!isFinite(v)) return "--";
    var s = v.toFixed(d === undefined ? 2 : d);
    var parts = s.split(".");
    parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ",");
    return parts.join(".");
  }
  function fpct(v, d){
    var x = Number(v); if(!isFinite(x)) return "--";
    return (x > 0 ? "+" : "") + x.toFixed(d === undefined ? 2 : d) + "%";
  }
  function fwan(v){ return f2(Number(v)/10000, 2) + " 万"; }
  function clsOf(v){ var x = Number(v); return x > 0.000001 ? "rt-up" : (x < -0.000001 ? "rt-down" : "rt-flat"); }
  function setText(id, txt, klass){
    var el = document.getElementById(id); if(!el) return;
    el.textContent = txt;
    if(klass){
      el.classList.remove("rt-up","rt-down","rt-flat");
      el.classList.add(klass);
    }
  }
  function parseQt(tc){
    var raw = window["v_" + tc]; if(!raw) return null;
    var p = String(raw).split("~"); if(p.length < 35) return null;
    var price = Number(p[3]); if(!(price > 0)) return null;
    return {tc:tc, name:p[1]||"", price:price, prev:Number(p[4])||0, open:Number(p[5])||0,
            high:Number(p[33])||0, low:Number(p[34])||0, pct:Number(p[32])||0,
            time:p[30]||""};
  }
  function quoteFor(tc, fallbackPrice){
    var q = LIVE[tc];
    return q && q.price > 0 ? q.price : Number(fallbackPrice) || 0;
  }
  function loadQuotes(codes, cb){
    var batches = [];
    for(var i=0;i<codes.length;i+=50) batches.push(codes.slice(i,i+50));
    if(!batches.length){ cb(); return; }
    var left = batches.length;
    batches.forEach(function(batch){
      var sc = document.createElement("script");
      sc.charset = "gbk";
      sc.src = "https://qt.gtimg.cn/q=" + batch.join(",") + "&_t=" + Date.now();
      sc.onload = sc.onerror = function(){ try{sc.remove();}catch(e){} left--; if(left === 0) cb(); };
      document.head.appendChild(sc);
    });
  }
  function collectCodes(){
    var seen = {}, codes = [];
    function add(tc){ if(tc && !seen[tc]){ seen[tc]=1; codes.push(tc); } }
    add("sh510300");
    (B.aggregate || []).forEach(function(r){ add(r.tencent_code); });
    Object.keys(accounts).forEach(function(sid){
      var a = accounts[sid] || {};
      Object.keys(a.positions || {}).forEach(function(code){ add(a.positions[code].tc); });
    });
    return codes;
  }
  function drawChart(){
    var svg = document.getElementById("rt-chart"); if(!svg) return;
    var W = 760, H = 240, padL = 64, padR = 18, padT = 16, padB = 28;
    var base = Number((B.day && B.day.day_start_equity) || (B.totals && B.totals.day_start_equity) || B.initial) || 0;
    var pts = chartPoints || [];
    if(!pts.length){
      svg.innerHTML = '<text x="380" y="120" text-anchor="middle" fill="#94a3b8" font-size="13">等待盘中实时数据…</text>';
      return;
    }
    var vals = pts.map(function(p){ return Number(p.equity)||0; }); vals.push(base);
    var mn = Math.min.apply(null, vals), mx = Math.max.apply(null, vals);
    var span = Math.max(mx - mn, Math.abs(base) * 0.0001, 1);
    mn -= span * 0.12; mx += span * 0.12;
    var n = pts.length;
    function X(i){ return n <= 1 ? padL : padL + (W - padL - padR) * i / (n - 1); }
    function Y(v){ return padT + (H - padT - padB) * (1 - (v - mn) / (mx - mn)); }
    var out = "";
    for(var k=0;k<5;k++){
      var v = mn + (mx - mn) * k / 4;
      var y = Y(v);
      out += '<line x1="'+padL+'" y1="'+y.toFixed(1)+'" x2="'+(W-padR)+'" y2="'+y.toFixed(1)+'" stroke="#e2e8f0" stroke-width="1"/>';
      out += '<text x="'+(padL-6)+'" y="'+(y+4).toFixed(1)+'" text-anchor="end" font-size="10.5" fill="#94a3b8">'+f2(v/10000,1)+'万</text>';
    }
    var yb = Y(base);
    out += '<line x1="'+padL+'" y1="'+yb.toFixed(1)+'" x2="'+(W-padR)+'" y2="'+yb.toFixed(1)+'" stroke="#94a3b8" stroke-width="1" stroke-dasharray="4 4"/>';
    out += '<text x="'+(W-padR-2)+'" y="'+Math.max(yb-5,11).toFixed(1)+'" text-anchor="end" font-size="10" fill="#64748b">开盘权益</text>';
    var coords = pts.map(function(p,i){ return [X(i), Y(Number(p.equity)||0)]; });
    var drawCoords = coords;
    if(coords.length === 1) drawCoords = [coords[0], [coords[0][0]+1, coords[0][1]]];
    var d = "M " + drawCoords.map(function(c){ return c[0].toFixed(1)+" "+c[1].toFixed(1); }).join(" L ");
    var last = drawCoords[drawCoords.length-1];
    var first = drawCoords[0];
    out += '<path d="'+d+' L '+last[0].toFixed(1)+' '+(H-padB)+' L '+first[0].toFixed(1)+' '+(H-padB)+' Z" fill="rgba(37,99,235,.08)" stroke="none"/>';
    out += '<path d="'+d+'" fill="none" stroke="#2563eb" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/>';
    out += '<circle cx="'+last[0].toFixed(1)+'" cy="'+last[1].toFixed(1)+'" r="3.6" fill="#2563eb" stroke="#fff" stroke-width="2"/>';
    var lastEq = Number(pts[pts.length-1].equity)||0;
    out += '<text x="'+Math.min(Math.max(last[0]-6,padL+6),W-padR-6).toFixed(1)+'" y="'+Math.max(last[1]-9,14).toFixed(1)+'" text-anchor="end" font-size="11" font-weight="700" fill="#1d4ed8">'+f2(lastEq/10000,1)+'万</text>';
    if(pts[0].t) out += '<text x="'+padL+'" y="'+(H-8)+'" font-size="10.5" fill="#94a3b8">'+String(pts[0].t)+'</text>';
    if(n > 1 && pts[n-1].t) out += '<text x="'+(W-padR)+'" y="'+(H-8)+'" text-anchor="end" font-size="10.5" fill="#94a3b8">'+String(pts[n-1].t)+'</text>';
    svg.innerHTML = out;
  }
  function updateAll(){
    var totalCash = 0, totalMv = 0, totalEquity = 0;
    Object.keys(accounts).forEach(function(sid){
      var a = accounts[sid] || {};
      var cash = Number(a.cash) || 0;
      var mv = 0;
      var pkeys = Object.keys(a.positions || {});
      pkeys.forEach(function(code){
        var p = a.positions[code] || {};
        var px = quoteFor(p.tc, p.price || p.cost_price);
        mv += (Number(p.shares)||0) * px;
      });
      var eq = cash + mv;
      totalCash += cash; totalMv += mv; totalEquity += eq;
      var row = document.querySelector('#rt-acc-table tr[data-sid="' + sid + '"]');
      if(row){
        var ds = Number(a.day_start_equity) || Number(a.initial) || 1000000;
        var dayRet = ds ? (eq / ds - 1) * 100 : 0;
        var tot = Number(a.initial) ? (eq / Number(a.initial) - 1) * 100 : 0;
        var eqEl = row.querySelector('[data-f="equity"]'); if(eqEl) eqEl.textContent = f2(eq, 2);
        var dayEl = row.querySelector('[data-f="day"]'); if(dayEl){ dayEl.textContent = fpct(dayRet); dayEl.className = "r " + clsOf(dayRet); }
        var totEl = row.querySelector('[data-f="total"]'); if(totEl){ totEl.textContent = fpct(tot); totEl.className = "r " + clsOf(tot); }
      }
    });
    var start = Number((B.day && B.day.day_start_equity) || (B.totals && B.totals.day_start_equity) || B.initial) || 0;
    var dayPnl = totalEquity - start;
    var dayRet = start ? dayPnl / start * 100 : 0;
    var totalRet = B.initial ? (totalEquity / B.initial - 1) * 100 : 0;
    setText("rt-equity", f2(totalEquity, 2));
    setText("rt-day-pnl", (dayPnl >= 0 ? "+" : "-") + f2(Math.abs(dayPnl), 2), clsOf(dayPnl));
    setText("rt-day-pnl-sub", fpct(dayRet, 3) + " · 开盘前 " + f2(start, 0));
    setText("rt-total-pnl", (totalEquity - Number(B.initial||0) >= 0 ? "+" : "-") + f2(Math.abs(totalEquity - Number(B.initial||0)), 2), clsOf(totalEquity - Number(B.initial||0)));
    setText("rt-total-pnl-sub", fpct(totalRet, 3) + " · 初始 " + f2(Number(B.initial||0), 0));
    setText("rt-mv", f2(totalMv, 2));
    setText("rt-mv-sub", f2(Object.keys(accounts).length, 0) + " 套账户 · " + f2(aggregate.length, 0) + " 个持仓标的");
    setText("rt-cash", f2(totalCash, 2));
    setText("rt-cash-sub", "现金占比 " + (totalEquity ? f2(totalCash / totalEquity * 100, 1) : "0") + "%");
    var filledCount = 0, totalOrders = 0;
    try {
      var trs = document.querySelectorAll("#rt-orders-table tbody tr");
      totalOrders = trs.length;
      trs.forEach(function(tr){ if(tr.getAttribute("data-status") === "FILLED") filledCount++; });
    } catch(e){}
    setText("rt-trades", f2(filledCount, 0) + " / " + f2(totalOrders, 0));
    setText("rt-trades-sub", "今日已成交 / 今日委托 · 15 秒实时估值");

    (B.aggregate || []).forEach(function(row){
      var tr = document.querySelector('#rt-pos-table tr[data-code="' + row.code + '"]');
      if(!tr) return;
      var tc = row.tencent_code || ("sh" + row.code);
      var q = LIVE[tc];
      var px = q && q.price > 0 ? q.price : Number(row.price) || 0;
      var prev = q && q.prev > 0 ? q.prev : (Number(row.prev_close) || px);
      var shares = Number(row.shares) || 0;
      var cost = Number(row.cost_price) || 0;
      var mv = shares * px;
      var pnl = (px - cost) * shares;
      var today = (px - prev) * shares;
      var chg = prev ? (px / prev - 1) * 100 : 0;
      var c1 = tr.querySelector('[data-f="price"]'); if(c1) c1.textContent = f2(px, 3);
      var c2 = tr.querySelector('[data-f="chg"]'); if(c2){ c2.textContent = fpct(chg); c2.className = "r " + clsOf(chg); }
      var c3 = tr.querySelector('[data-f="mv"]'); if(c3) c3.textContent = f2(mv, 2);
      var c4 = tr.querySelector('[data-f="pnl"]'); if(c4){ c4.textContent = f2(pnl, 2); c4.className = "r " + clsOf(pnl); }
      var c5 = tr.querySelector('[data-f="today"]'); if(c5){ c5.textContent = f2(today, 2); c5.className = "r " + clsOf(today); }
    });

    // 基准与实时状态
    var bq = LIVE["sh510300"];
    var bench = document.getElementById("rt-bench");
    if(bench && bq && bq.price > 0){
      bench.innerHTML = "沪深300ETF " + f2(bq.price, 3) + "（" + fpct(bq.pct) + "）";
      bench.className = clsOf(bq.pct);
    }
    var st = document.getElementById("rt-live-status");
    if(st){
      var nq = Object.keys(LIVE).length;
      var t = new Date().toLocaleTimeString("zh-CN", {hour12:false});
      if(nq > 0){
        st.innerHTML = '<span class="rt-live-dot"></span>实时行情已连接（' + nq + ' 只）· ' + t + ' · 每 15 秒刷新';
      } else {
        st.textContent = "实时行情未连接，显示服务端快照 " + (B.last_quote_time || "");
      }
    }
    var now = new Date();
    var hh = String(now.getHours()).padStart(2,"0");
    var mm = String(now.getMinutes()).padStart(2,"0");
    var ss = String(now.getSeconds()).padStart(2,"0");
    if(B.session_date && totalEquity > 0){
      chartPoints.push({t: hh+":"+mm+":"+ss, equity: totalEquity});
      if(chartPoints.length > 600) chartPoints.shift();
      var hi = totalEquity, lo = totalEquity;
      chartPoints.forEach(function(pt){ var e = Number(pt.equity)||0; if(e > hi) hi = e; if(e < lo) lo = e; });
      setText("rt-chart-high", f2(hi, 2));
      setText("rt-chart-low", f2(lo, 2));
      drawChart();
    }
  }
  function refreshQuotes(){
    var codes = collectCodes();
    var st = document.getElementById("rt-live-status");
    if(st && !Object.keys(LIVE).length) st.textContent = "正在拉取实时行情…";
    loadQuotes(codes, function(){
      var n = 0;
      codes.forEach(function(tc){
        var q = parseQt(tc);
        if(q){ LIVE[tc] = q; n++; }
      });
      if(n === 0){
        if(st) st.textContent = "实时行情拉取失败，显示服务端快照 " + (B.last_quote_time || "");
        return;
      }
      updateAll();
    });
  }
  // 筛选按钮
  document.querySelectorAll("[data-order-filter]").forEach(function(btn){
    btn.addEventListener("click", function(){
      document.querySelectorAll("[data-order-filter]").forEach(function(b){ b.classList.remove("on"); });
      btn.classList.add("on");
      var f = btn.getAttribute("data-order-filter");
      document.querySelectorAll("#rt-orders-table tbody tr").forEach(function(tr){
        tr.style.display = (f === "ALL" || tr.getAttribute("data-status") === f) ? "" : "none";
      });
    });
  });
  document.querySelectorAll("[data-acc-filter]").forEach(function(btn){
    btn.addEventListener("click", function(){
      document.querySelectorAll("[data-acc-filter]").forEach(function(b){ b.classList.remove("on"); });
      btn.classList.add("on");
      filterAccounts();
    });
  });
  function filterAccounts(){
    var active = document.querySelector("[data-acc-filter].on");
    var f = active ? active.getAttribute("data-acc-filter") : "全部";
    var qEl = document.getElementById("rt-acc-q");
    var kw = qEl ? qEl.value.trim().toLowerCase() : "";
    document.querySelectorAll("#rt-acc-table tbody tr").forEach(function(tr){
      var okH = (f === "全部" || (tr.getAttribute("data-horizon") || "").indexOf(f) >= 0);
      var okQ = !kw || (tr.getAttribute("data-name") || "").toLowerCase().indexOf(kw) >= 0 || (tr.getAttribute("data-sid") || "").toLowerCase().indexOf(kw) >= 0;
      tr.style.display = (okH && okQ) ? "" : "none";
    });
  }
  var accQ = document.getElementById("rt-acc-q");
  if(accQ) accQ.addEventListener("input", filterAccounts);
  var posQ = document.getElementById("rt-pos-q");
  if(posQ) posQ.addEventListener("input", function(){
    var kw = posQ.value.trim().toLowerCase();
    document.querySelectorAll("#rt-pos-table tbody tr[data-code]").forEach(function(tr){
      var hit = !kw || (tr.getAttribute("data-code") || "").toLowerCase().indexOf(kw) >= 0 || tr.textContent.toLowerCase().indexOf(kw) >= 0;
      tr.style.display = hit ? "" : "none";
    });
  });
  var refreshBtn = document.getElementById("rt-refresh-btn");
  if(refreshBtn) refreshBtn.addEventListener("click", refreshQuotes);

  drawChart();
  refreshQuotes();
  setInterval(function(){ if(!document.hidden) refreshQuotes(); }, 15000);
  document.addEventListener("visibilitychange", function(){ if(!document.hidden) refreshQuotes(); });
})();
</script>
"""


def _summary(state: Dict[str, Any]) -> Dict[str, Any]:
    t = state.get("totals") or {}
    return {
        "ok": True,
        "asof": state.get("session_date") or "",
        "generated_at": state.get("updated_at") or "",
        "market_status": state.get("market_status") or "",
        "last_quote_time": state.get("last_quote_time") or "",
        "accounts": len(state.get("accounts") or {}),
        "equity": t.get("equity"),
        "initial": t.get("initial"),
        "day_pnl": t.get("day_pnl"),
        "day_ret_pct": t.get("day_ret_pct"),
        "total_ret_pct": t.get("total_ret_pct"),
        "positions": t.get("positions_count"),
        "trades_today": t.get("trades_today"),
        "orders_today": t.get("orders_today"),
        "forward_days": len(state.get("daily_history") or []),
        "source": "腾讯证券实时行情快照（qt.gtimg.cn）",
        "note": "虚拟资金纸面模拟，不接券商，不构成投资建议",
    }


def realtime_manifest_summary(state: Dict[str, Any]) -> Dict[str, Any]:
    return _summary(state)


def render_realtime_page(state: Dict[str, Any], root: Path = Path(".")) -> str:
    """渲染完整实时模拟盘页面，并注入全站搜索浮层。"""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    totals = state.get("totals") or {}
    aggregate = _aggregate_positions(state)
    day = state.get("day") or {}
    session_date = state.get("session_date") or ""
    market_status = state.get("market_status") or ""
    updated_at = state.get("updated_at") or "—"
    last_quote_time = state.get("last_quote_time") or "—"
    is_closed = bool(day.get("closed")) or ("已收盘" in market_status or "休市" in market_status)
    phase = "已收盘" if is_closed else (market_status or "等待开盘")
    n_accounts = len(state.get("accounts") or {})
    n_positions = int(totals.get("positions_count") or len(aggregate))
    n_filled = sum(1 for o in (state.get("orders") or []) if o.get("date") == session_date and o.get("status") == "FILLED")
    n_orders = sum(1 for o in (state.get("orders") or []) if o.get("date") == session_date)
    initial = float(totals.get("initial") or (n_accounts * 1_000_000.0))
    equity = float(totals.get("equity") or initial)
    day_pnl = float(totals.get("day_pnl") or 0.0)
    day_ret = float(totals.get("day_ret_pct") or 0.0)
    total_pnl = float(totals.get("total_pnl") or (equity - initial))
    total_ret = float(totals.get("total_ret_pct") or 0.0)
    day_start = float(day.get("day_start_equity") or totals.get("day_start_equity") or initial)
    day_high = float(day.get("high") or max(equity, day_start))
    day_low = float(day.get("low") or min(equity, day_start))
    bench = state.get("benchmark") or {}
    bench_text = "等待实时行情"
    bench_cls = "rt-flat"
    if bench.get("price"):
        bench_text = f'{bench.get("name") or "沪深300ETF"} {_num(bench.get("price"), 3)}（{_pct(bench.get("pct"))}）'
        bench_cls = _cls(bench.get("pct"))
    chart_points = day.get("intraday") or []
    chart_html = _chart_inner(chart_points, day_start)
    boot = _boot_payload(state, aggregate)
    boot_json = json.dumps(boot, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    hero_title = "盘中模拟实盘：32 套策略实时纸面交易"
    sub = (
        f"交易日 {_esc(session_date or '尚未开盘')} · 最后刷新 {_esc(updated_at)} · "
        f"行情时间 {_esc(last_quote_time)} · 行情源：腾讯证券实时快照 · "
        f"虚拟资金 {_esc(_wan(initial))}（{n_accounts} 套 × 100 万）· 不接券商、不发真实委托"
    )
    verdict = (
        f"当前阶段：<b>{_esc(phase)}</b> · 今日已成交 <b>{n_filled}</b> 笔 / 委托 <b>{n_orders}</b> 单 · "
        f"持仓 <b>{n_positions}</b> 个标的 · 页面每 15 秒直连实时行情更新净值、持仓与分时曲线；"
        f"开盘成交与每日结算由「盘中模拟实盘」引擎自动完成。"
    )

    body: List[str] = [
        f"<style>{_CSS}{_RT_CSS}</style>",
        _header("index.html", "返回首页", "盘中模拟实盘"),
        '<div class="cp-wrap">',
        '<div class="rt-hero">',
        f"<h1>{hero_title}<span class=\"rt-pill{' closed' if is_closed else ''}\"><span class=\"dot\"></span>{_esc(phase)}</span></h1>",
        f'<div class="sub">{sub}</div>',
        f'<div class="verdict">{verdict}</div>',
        "</div>",
        '<div class="rt-warnbox"><b>这是纸面模拟，不是实盘：</b>系统只用虚拟资金记录交易，不接券商、不下真实委托。'
        '当前策略验证仍是 0 套通过全部实盘门槛，实时模拟用于验证“昨日收盘信号 → 今日开盘成交 → 盘中实时盯市”的完整链路；'
        '<a href="validation.html" style="color:#991b1b;font-weight:800;text-decoration:underline;">查看策略验证与实盘闸门 →</a></div>',
        '<div class="rt-kpis">',
        _kpi("组合总权益", _money(equity), f"初始 {_money(initial)} · 32 套独立账户", "rt-equity", "#0f766e"),
        _kpi("今日盈亏", ("+" if day_pnl >= 0 else "-") + _money(abs(day_pnl)), f"{_pct(day_ret, 3)} · 开盘前 {_money(day_start)}", "rt-day-pnl", "#2563eb", _cls(day_pnl)),
        _kpi("累计盈亏", ("+" if total_pnl >= 0 else "-") + _money(abs(total_pnl)), f"{_pct(total_ret, 3)} · 初始 {_money(initial)}", "rt-total-pnl", "#7c3aed", _cls(total_pnl)),
        _kpi("持仓市值", _money(totals.get("market_value")), f"{n_accounts} 套账户 · {n_positions} 个持仓标的", "rt-mv", "#d97706"),
        _kpi("可用现金", _money(totals.get("cash")), "含今日未成交委托占用前现金", "rt-cash", "#0ea5e9"),
        _kpi("今日成交 / 委托", f"{n_filled} / {n_orders}", "今日已成交 / 今日委托 · 15 秒实时估值", "rt-trades", "#dc2626"),
        "</div>",
        '<div class="rt-tools">'
        '<a href="#positions">📌 当前持仓 ↓</a>'
        '<a href="#accounts">🧭 32 套策略账户 ↓</a>'
        '<a href="#orders">📋 今日委托执行 ↓</a>'
        '<a href="#daily">🗓 每日结算记录 ↓</a>'
        '<a href="paper.html">📊 返回日频模拟盘 →</a>'
        '<a href="validation.html">🛡 策略验证与闸门 →</a>'
        "</div>",
        '<div class="rt-sec" id="intraday">',
        "<h3>今日实时净值曲线 <span class=\"rt-live-dot\"></span><span style=\"font-size:11.5px;font-weight:600;color:#64748b;\" id=\"rt-live-status\">实时行情准备中…</span></h3>",
        '<div class="desc">服务端按 30 秒采样记录，网页加载后每 15 秒拉取腾讯实时行情重算权益并续画；开盘前权益为虚线基准，曲线不含真实资金。</div>',
        '<div class="chart-head rt-chart-head">'
        '<div class="rt-chart-meta">今日开盘前权益 <b id="rt-chart-open">' + _money(day_start) + '</b> · 今日高 <b id="rt-chart-high">' + _money(day_high) + '</b> · 今日低 <b id="rt-chart-low">' + _money(day_low) + '</b></div>'
        '<div><button type="button" class="rt-filter-btn" id="rt-refresh-btn">立即刷新行情</button></div>'
        '</div>',
        '<div class="rt-chart-wrap"><svg id="rt-chart" viewBox="0 0 760 240" preserveAspectRatio="xMidYMid meet">' + chart_html + '</svg></div>',
        '<div class="rt-chart-foot">'
        '<span>基准：<b id="rt-bench" class="' + bench_cls + '">' + _esc(bench_text) + '</b></span>'
        '<span>日内采样点：<b>' + str(len(chart_points)) + '</b> 个</span>'
        '<span>成交依据：<b>今日开盘价（实时行情今开字段）</b></span>'
        '</div>',
        "</div>",
        '<div class="rt-sec" id="positions">',
        "<h3>当前持仓（32 套账户合并）</h3>",
        '<div class="desc">按各策略账户实际模拟成交汇总；买入按 A 股 T+1 当日冻结，不能当日卖出。持仓盈亏随 15 秒行情实时重算。</div>',
        '<div class="rt-filter-row"><input class="rt-input" id="rt-pos-q" type="search" placeholder="筛选持仓代码 / 名称…" autocomplete="off"></div>',
        _render_positions(aggregate),
        "</div>",
        '<div class="rt-sec" id="accounts">',
        "<h3>32 套策略账户实时权益</h3>",
        '<div class="desc">每个策略独立用 100 万虚拟资金从 0 开始记账；今日买入的股份计入持仓但不计入可卖数量。支持按方向筛选和搜索。</div>',
        _render_accounts(state),
        "</div>",
        '<div class="rt-sec" id="orders">',
        "<h3>今日委托执行明细</h3>",
        '<div class="desc">昨日收盘后日频模拟盘生成待执行委托；本引擎在开盘后按今日官方开盘价（加/减滑点）模拟成交，并逐笔记录成交或跳过原因。</div>',
        _render_orders(state),
        "</div>",
        '<div class="rt-sec" id="daily">',
        "<h3>每日结算记录</h3>",
        '<div class="desc">每个交易日收盘后记录开盘前权益、收盘权益和当日盈亏；这些前向记录将用于后续策略验证，不用模拟结果回填历史。</div>',
        _render_daily_history(state),
        "</div>",
        '<div class="rt-sec" id="rules">',
        "<h3>规则、数据与运行方式</h3>",
        '<div class="desc">本页把日频模拟盘的信号执行做成可实时观察的纸面账户；所有假设公开，便于和真实成交逐项比对。</div>',
        '<div class="rt-grid2">',
        '<div class="rt-card"><h4>实时行情与更新频率</h4><ul>'
        '<li>行情来自腾讯证券公开实时快照（<code>qt.gtimg.cn</code>），交易时段通常几秒更新一次；网页每 15 秒直连刷新，不依赖服务器推送。</li>'
        '<li>本地长循环 <code>realtime_paper.py --loop</code> 默认每 5 秒轮询并每 30 秒记录一次日内采样；GitHub Actions 在每个交易日 09:35 与 15:10 自动执行开盘和收盘结算。</li>'
        '<li>只做纸面成交：不连接券商、不发送真实委托、不需要资金账户。</li>'
        '</ul></div>',
        '<div class="rt-card"><h4>模拟撮合规则</h4><ul>'
        '<li>成交基准：昨日收盘信号，今日开盘价成交（开盘成交价来自实时行情「今开」字段），与日频模拟盘一致。</li>'
        '<li>交易单位 100 股整数倍；A 股 T+1：当日买入的股份当日不可卖出；持仓隔夜后才释放可卖数量。</li>'
        '<li>涨停不买、跌停不卖、停牌/无成交跳过；龙虎榜等策略的开盘涨幅区间约束照常检查；资金不足一手跳过。</li>'
        '<li>费用：佣金万 2.5（最低 5 元）、卖出印花税万 5、过户费双边十万分之一、单边滑点万 5；买入成本含费用，卖出扣费用后结算盈亏。</li>'
        '</ul></div>',
        '<div class="rt-card"><h4>为什么和真实成交可能不同</h4><ul>'
        '<li>免费实时快照不是逐笔成交和完整盘口，无法验证限价单排队；本引擎统一按开盘价加固定滑点成交，是近似模拟。</li>'
        '<li>本页使用真实成交价口径（不复权），日频模拟盘使用前复权日线；若期间有分红送转，两者会有差异，纸面账户暂不处理分红入账。</li>'
        '<li>开盘价来自实时行情今开字段，网络延迟时可能晚于 09:30 执行记录，但价格基准仍是当日开盘价；若当天停牌或行情异常则跳过并记录原因。</li>'
        '<li>实时模拟结果仅用于验证流程和积累前向数据，不构成投资建议，也不能替代真实交易前的完整风控和资金管理。</li>'
        '</ul></div>',
        '<div class="rt-card"><h4>本地运行与数据文件</h4><ul>'
        '<li>跑一次：<code>.\\venv\\Scripts\\python.exe realtime_paper.py --once</code>；盘中持续运行：<code>.\\venv\\Scripts\\python.exe realtime_paper.py --loop --interval 5</code>。</li>'
        '<li>状态账本：<code>stock_research/data/realtime_paper_state.json</code>；页面：<code>docs/realtime_paper.html</code>；原始快照（本地长循环）：<code>.cache/realtime/quotes_YYYYMMDD.jsonl</code>。</li>'
        '<li>自动任务：<code>.github/workflows/realtime-open.yml</code> 在每个交易日开盘后与收盘后自动更新状态和页面并提交上线。</li>'
        '</ul></div>',
        "</div>",
        "</div>",
        f'<div class="rt-footer-note">AlphaScope 盘中模拟实盘 · 页面生成 {_esc(now)} · 状态文件更新 {_esc(updated_at)} · '
        '虚拟资金纸面模拟，不接券商，不构成投资建议。</div>',
        "</div>",
    ]

    html_doc = (
        "<!DOCTYPE html>\n<html lang=\"zh-CN\">\n<head>\n<meta charset=\"utf-8\" />\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />\n"
        f"<title>盘中模拟实盘 · AlphaScope</title>\n<style>{_CSS}{_RT_CSS}</style>\n</head>\n"
        "<body style=\"--sector-color:#0f766e;\">\n"
        + "".join(body)
        + "\n<!--AS_SEARCH-->\n"
        + _RT_JS.replace("__BOOT_JSON__", boot_json)
        + "\n</body>\n</html>"
    )
    # 注入全站搜索浮层
    try:
        manifest_path = Path(root) / "docs" / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        stocks = manifest.get("stocks") or []
        pool = build_pool_search(stocks)
        overlay = render_search_overlay(pool, "")
        html_doc = html_doc.replace("<!--AS_SEARCH-->", overlay, 1)
    except Exception:
        pass
    return html_doc