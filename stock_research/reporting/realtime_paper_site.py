"""盘中模拟实盘页面（docs/realtime_paper.html）。"""

from __future__ import annotations

import html
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from .sector_site import _CSS, _header
from .search_overlay import build_pool_search, render_search_overlay, write_search_data_asset

_RT_CSS = """
.cp-wrap{width:100%;max-width:100%;min-width:0;overflow-x:hidden;box-sizing:border-box;}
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
.rt-sec{background:#fff;border:1px solid #e6eaf2;border-radius:16px;padding:16px 18px;margin:14px 0;box-shadow:0 1px 2px rgba(15,23,42,.03);min-width:0;max-width:100%;box-sizing:border-box;}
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
[hidden]{display:none !important;}
.rt-acc-layout{display:grid;grid-template-columns:310px minmax(0,1fr);gap:12px;margin-top:10px;min-width:0;width:100%;}
.rt-acc-main{min-width:0;max-width:100%;}
@media(max-width:920px){
  .rt-acc-layout{grid-template-columns:minmax(0,1fr);}
  .rt-acc-side{display:flex;gap:6px;overflow-x:auto;overflow-y:hidden;max-height:none;padding:7px;white-space:nowrap;}
  .rt-acc-item{min-width:205px;flex:0 0 205px;margin-bottom:0;white-space:normal;}
}
.rt-acc-side{border:1px solid #e2e8f0;border-radius:12px;background:#f8fafc;padding:8px;max-height:660px;overflow:auto;}
.rt-acc-item{display:block;width:100%;text-align:left;border:1px solid transparent;border-left:4px solid var(--ac,#2563eb);border-radius:9px;background:#fff;padding:8px 9px;margin-bottom:6px;cursor:pointer;font-family:inherit;color:#334155;}
.rt-acc-item:hover{border-color:#cbd5e1;}
.rt-acc-item.on{background:#ecfdf5;border-color:#0f766e;box-shadow:0 0 0 1px #0f766e inset;}
.rt-acc-item .nm{font-weight:800;font-size:12.5px;color:#0f172a;display:flex;justify-content:space-between;gap:6px;}
.rt-acc-item .meta{font-size:11px;color:#64748b;margin-top:3px;display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;}
.rt-acc-panel{border:1px solid #e2e8f0;border-radius:12px;padding:12px 14px;background:#fff;min-width:0;max-width:100%;overflow:hidden;}
.rt-acc-panel h4{margin:13px 0 5px;font-size:13.5px;font-weight:800;color:#0f172a;display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;}
.rt-acc-kpis{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:8px;margin:8px 0 4px;}
@media(max-width:1100px){.rt-acc-kpis{grid-template-columns:repeat(3,minmax(0,1fr));}}
@media(max-width:560px){.rt-acc-kpis{grid-template-columns:repeat(2,minmax(0,1fr));}}
.rt-acc-kpi{background:#f8fafc;border:1px solid #e2e8f0;border-radius:9px;padding:7px 9px;}
.rt-acc-kpi .k{font-size:10.5px;color:#64748b;font-weight:700;}
.rt-acc-kpi .v{font-size:14px;font-weight:800;color:#0f172a;margin-top:2px;font-variant-numeric:tabular-nums;}
.rt-acc-kpi .s{font-size:10.5px;color:#94a3b8;margin-top:1px;}
.rt-stock-link{background:none;border:none;padding:0;margin:0;text-align:left;cursor:pointer;font-family:inherit;color:#0f172a;font-weight:800;text-decoration:underline;text-decoration-color:#cbd5e1;text-underline-offset:2px;font-size:12px;}
.rt-stock-link:hover{color:#0f766e;text-decoration-color:#0f766e;}
tr.rt-pos-row,tr.rt-ap-row{cursor:pointer;}
.rt-modal{position:fixed;inset:0;z-index:9999;display:flex;align-items:center;justify-content:center;padding:16px;}
.rt-modal-mask{position:absolute;inset:0;background:rgba(15,23,42,.55);}
.rt-modal-card{position:relative;width:min(700px,96vw);max-height:88vh;overflow:auto;background:#fff;border-radius:16px;box-shadow:0 24px 70px rgba(15,23,42,.35);padding:16px 18px;}
.rt-modal-close{position:absolute;top:10px;right:12px;border:none;background:#f1f5f9;color:#475569;width:28px;height:28px;border-radius:50%;font-size:17px;cursor:pointer;line-height:28px;}
.rt-modal-head{display:flex;align-items:baseline;gap:8px;flex-wrap:wrap;margin:0 28px 8px 0;}
.rt-modal-head h3{margin:0;font-size:18px;}
.rt-modal-price{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap;margin:4px 0 10px;}
.rt-modal-price .big{font-size:28px;font-weight:800;font-variant-numeric:tabular-nums;}
.rt-modal-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:7px;margin:8px 0 10px;}
@media(max-width:600px){.rt-modal-grid{grid-template-columns:repeat(2,minmax(0,1fr));}}
.rt-modal-grid .cell{background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:6px 8px;}
.rt-modal-grid .k{font-size:10.5px;color:#64748b;font-weight:700;}
.rt-modal-grid .v{font-size:12.5px;font-weight:800;color:#0f172a;margin-top:1px;font-variant-numeric:tabular-nums;}
.rt-modal h4{margin:10px 0 4px;font-size:12.5px;color:#334155;}
.rt-modal-list{width:100%;border-collapse:collapse;font-size:11.5px;}
.rt-modal-list td,.rt-modal-list th{padding:5px 6px;border-bottom:1px solid #eef2f8;text-align:left;white-space:nowrap;}
.rt-modal-list td.r,.rt-modal-list th.r{text-align:right;}
.rt-modal-list-wrap{max-height:190px;overflow:auto;border:1px solid #e2e8f0;border-radius:8px;}
.rt-flash-up{animation:rtFlashUp .9s ease-out;}
.rt-flash-down{animation:rtFlashDown .9s ease-out;}
@keyframes rtFlashUp{0%{background:#fee2e2;}100%{background:transparent;}}
@keyframes rtFlashDown{0%{background:#dcfce7;}100%{background:transparent;}}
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


def _signed_money(v: Any, digits: int = 2) -> str:
    try:
        x = float(v)
        return ("+" if x >= 0 else "-") + f"{abs(x):,.{digits}f}"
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


def _tencent_code(code: Any) -> str:
    c = str(code or "").strip()
    if not c:
        return ""
    if c.startswith(("sh", "sz", "bj")):
        return c
    if c.startswith(("6", "5", "9")):
        return "sh" + c
    if c.startswith(("0", "2", "3", "1")):
        return "sz" + c
    if c.startswith(("4", "8")):
        return "bj" + c
    return ""


def _order_badge(status: Any) -> str:
    st = str(status or "")
    if st == "FILLED":
        return '<span class="rt-st-fill">已成交</span>'
    if st == "PENDING":
        return '<span class="rt-st-wait">待执行</span>'
    return '<span class="rt-st-skip">已跳过</span>'


def _aggregate_positions(state: Dict[str, Any]) -> List[Dict[str, Any]]:
    quotes = state.get("quotes") or {}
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
                    "tencent_code": pos.get("tencent_code") or _tencent_code(code),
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
        chg = (price / prev - 1.0) * 100.0 if prev else 0.0
        q = quotes.get(item["tencent_code"]) or {}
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
                "open": float(q.get("open") or 0),
                "high": float(q.get("high") or 0),
                "low": float(q.get("low") or 0),
                "chg_pct": chg,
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


def _downsample_curve(points: List[Dict[str, Any]], max_points: int = 140) -> List[List[Any]]:
    """把回测净值曲线压缩为 [[date, nav], ...]，保留首尾点。"""
    clean = []
    for p in points or []:
        if not isinstance(p, dict) or not p.get("date"):
            continue
        try:
            nav = float(p.get("nav"))
        except (TypeError, ValueError):
            continue
        if nav > 0:
            clean.append([str(p["date"]), round(nav, 4)])
    if len(clean) <= max_points:
        return clean
    step = (len(clean) - 1) / (max_points - 1)
    out = [clean[int(round(i * step))] for i in range(max_points)]
    out[0] = clean[0]
    out[-1] = clean[-1]
    return out


def _load_paper_backtest() -> Dict[str, Any]:
    """读取纸面交易快照里的近一年回测指标与净值，供每个策略单独对比算法。"""
    snap_path = Path(__file__).resolve().parents[2] / "stock_research" / "data" / "paper_snapshot.json"
    try:
        snap = json.loads(snap_path.read_text(encoding="utf-8"))
    except Exception:
        return {"by_sid": {}, "benchmark": {}, "asof": "", "window": {}}
    by_sid: Dict[str, Any] = {}
    for s in snap.get("strategies") or []:
        sid = str(s.get("id") or "")
        if not sid:
            continue
        hist = s.get("history") if isinstance(s.get("history"), dict) else {}
        metrics = hist.get("metrics") if isinstance(hist.get("metrics"), dict) else {}
        available = bool(hist.get("available") and metrics)
        item: Dict[str, Any] = {"available": available}
        if available:
            keys = ("total_ret", "ann_ret", "max_dd", "vol", "sharpe", "days", "trades", "win_rate", "profit_factor", "avg_pnl_pct", "avg_hold")
            for k in keys:
                v = metrics.get(k)
                item[k] = float(v) if isinstance(v, (int, float)) else None
            item["curve"] = _downsample_curve(hist.get("equity") or [])
        else:
            item["curve"] = []
        by_sid[sid] = item
    bench = snap.get("benchmark") if isinstance(snap.get("benchmark"), dict) else {}
    bm_metrics = bench.get("metrics") if isinstance(bench.get("metrics"), dict) else {}
    benchmark = {
        "code": bench.get("code") or "510300",
        "name": bench.get("name") or "沪深300ETF",
        "metrics": {k: bm_metrics.get(k) for k in ("total_ret", "ann_ret", "max_dd", "vol", "sharpe", "days") if bm_metrics.get(k) is not None},
        "curve": _downsample_curve(bench.get("curve") or []),
    }
    return {
        "by_sid": by_sid,
        "benchmark": benchmark,
        "asof": snap.get("asof") or "",
        "window": snap.get("window") or {},
    }


def _boot_payload(state: Dict[str, Any], aggregate: List[Dict[str, Any]]) -> Dict[str, Any]:
    """生成实时交易台首屏数据契约（与 /api/v1 同源，网页端再用实时行情覆盖价格）。"""
    backtest = _load_paper_backtest()
    backtest_by_sid = backtest.get("by_sid") or {}
    now_day = state.get("session_date") or ""
    orders_all = state.get("orders") or []
    trades_all = state.get("trades") or []
    orders_today_by_sid: Dict[str, int] = {}
    trades_today_by_sid: Dict[str, int] = {}
    for o in orders_all:
        if o.get("date") == now_day:
            sid = str(o.get("strategy_id") or "")
            orders_today_by_sid[sid] = orders_today_by_sid.get(sid, 0) + 1
    for t in trades_all:
        if t.get("date") == now_day:
            sid = str(t.get("strategy_id") or "")
            trades_today_by_sid[sid] = trades_today_by_sid.get(sid, 0) + 1

    accounts_payload: Dict[str, Any] = {}
    for sid, acc in (state.get("accounts") or {}).items():
        pos_payload: Dict[str, Any] = {}
        for code, pos in (acc.get("positions") or {}).items():
            pos_payload[code] = {
                "tc": pos.get("tencent_code") or _tencent_code(code),
                "name": pos.get("name") or code,
                "shares": int(pos.get("shares") or 0),
                "available_shares": int(pos.get("available_shares") or 0),
                "cost_price": float(pos.get("cost_price") or 0),
                "price": float(pos.get("last_price") or pos.get("cost_price") or 0),
                "prev_close": float(pos.get("prev_close") or pos.get("last_price") or pos.get("cost_price") or 0),
                "entry_date": pos.get("entry_date") or "",
                "signal_date": pos.get("signal_date") or "",
            }
        hist = []
        for h in (acc.get("equity_history") or [])[-250:]:
            if not isinstance(h, dict) or not h.get("date"):
                continue
            hist.append(
                {
                    "date": str(h.get("date")),
                    "equity": float(h.get("equity") or 0),
                    "cash": float(h.get("cash") or 0),
                    "market_value": float(h.get("market_value") or 0),
                    "positions": int(h.get("positions") or 0),
                }
            )
        accounts_payload[sid] = {
            "name": acc.get("name") or sid,
            "horizon_label": acc.get("horizon_label") or "",
            "horizon": acc.get("horizon") or "",
            "group": acc.get("group") or "其他策略",
            "kind": acc.get("kind") or "",
            "color": acc.get("color") or "#2563eb",
            "tag": acc.get("tag") or "",
            "rule": acc.get("rule") or "",
            "stop_rule": acc.get("stop_rule") or "",
            "regime_rule": acc.get("regime_rule") or "",
            "bias_note": acc.get("bias_note") or "",
            "rebalance_days": acc.get("rebalance_days"),
            "stop_loss": acc.get("stop_loss"),
            "cash": float(acc.get("cash") or 0),
            "initial": float(acc.get("initial") or 1_000_000),
            "equity": float(acc.get("equity") or 0),
            "market_value": float(acc.get("market_value") or 0),
            "day_start_equity": float(acc.get("day_start_equity") or acc.get("equity") or 1_000_000),
            "day_pnl": float(acc.get("day_pnl") or 0),
            "day_ret_pct": float(acc.get("day_ret_pct") or 0),
            "total_ret_pct": float(acc.get("total_ret_pct") or 0),
            "last_signal_date": (acc.get("processed_signal_dates") or [""])[-1] if acc.get("processed_signal_dates") else "",
            "orders_today": orders_today_by_sid.get(sid, 0),
            "trades_today": trades_today_by_sid.get(sid, 0),
            "history": hist,
            "positions": pos_payload,
            "backtest": backtest_by_sid.get(sid) or {"available": False, "curve": []},
        }

    orders_payload: List[Dict[str, Any]] = []
    for o in orders_all[-800:]:
        orders_payload.append(
            {
                "order_id": o.get("order_id") or "",
                "date": o.get("date") or "",
                "time": o.get("time") or "",
                "signal_date": o.get("signal_date") or "",
                "sid": o.get("strategy_id") or "",
                "sname": o.get("strategy_name") or o.get("strategy_id") or "",
                "side": o.get("side") or "",
                "code": o.get("code") or "",
                "name": o.get("name") or o.get("code") or "",
                "status": o.get("status") or "",
                "fill_price": o.get("fill_price"),
                "fill_shares": o.get("fill_shares"),
                "order_shares": o.get("order_shares"),
                "amount": o.get("amount"),
                "order_amount": o.get("order_amount"),
                "fee": o.get("fee"),
                "price_hint": o.get("price_hint"),
                "reason": o.get("reason") or "",
                "skip_reason": o.get("skip_reason") or "",
                "price_basis": o.get("price_basis") or "",
                "pnl": o.get("pnl"),
                "pnl_pct": o.get("pnl_pct"),
            }
        )
    trades_payload: List[Dict[str, Any]] = []
    for t in trades_all[-800:]:
        trades_payload.append(
            {
                "trade_id": t.get("trade_id") or "",
                "date": t.get("date") or "",
                "time": t.get("time") or "",
                "signal_date": t.get("signal_date") or "",
                "sid": t.get("strategy_id") or "",
                "sname": t.get("strategy_name") or t.get("strategy_id") or "",
                "side": t.get("side") or "",
                "code": t.get("code") or "",
                "name": t.get("name") or t.get("code") or "",
                "price": t.get("price"),
                "shares": t.get("shares"),
                "amount": t.get("amount"),
                "fee": t.get("fee"),
                "pnl": t.get("pnl"),
                "pnl_pct": t.get("pnl_pct"),
                "reason": t.get("reason") or "",
            }
        )
    day = state.get("day") or {}
    totals = state.get("totals") or {}
    return {
        "schema_version": 2,
        "initial": float(totals.get("initial") or sum(float(a[1].get("initial") or 0) for a in (state.get("accounts") or {}).items())),
        "session_date": state.get("session_date") or "",
        "market_status": state.get("market_status") or "",
        "day": {
            "date": day.get("date") or "",
            "day_start_equity": float(day.get("day_start_equity") or totals.get("day_start_equity") or 0),
            "intraday": day.get("intraday") or [],
            "closed": bool(day.get("closed")),
            "executed_at": day.get("executed_at") or "",
            "high": float(day.get("high") or 0),
            "low": float(day.get("low") or 0),
        },
        "totals": totals,
        "accounts": accounts_payload,
        "aggregate": aggregate,
        "orders": orders_payload,
        "trades": trades_payload,
        "bench": state.get("benchmark") or {},
        "config": state.get("config") or {},
        "daily_history": (state.get("daily_history") or [])[-250:],
        "backtest_asof": backtest.get("asof") or "",
        "backtest_window": backtest.get("window") or {},
        "benchmark_backtest": backtest.get("benchmark") or {},
        "last_quote_time": state.get("last_quote_time") or "",
        "last_cycle_at": state.get("last_cycle_at") or "",
        "last_error": state.get("last_error") or "",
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
            "按今日开盘价模拟成交；成交后这里实时显示全部模拟账户合并持仓与逐笔盈亏。</div>"
        )
    rows = []
    for item in aggregate:
        strategies = "、".join(item.get("strategies") or [])
        price = float(item.get("price") or 0)
        prev = float(item.get("prev_close") or price)
        chg = (price / prev - 1.0) * 100.0 if prev else 0.0
        rows.append(
            f'<tr class="rt-pos-row rt-open-stock" data-code="{_esc(item["code"])}" data-tc="{_esc(item["tencent_code"])}" '
            f'data-shares="{int(item["shares"])}" data-cost="{item["cost_price"]:.4f}" data-prev="{prev:.4f}">'
            f'<td><div class="rt-name">{_esc(item["name"])}</div><div class="rt-sub">{_esc(item["code"])} · 点击看实时详情</div></td>'
            f'<td class="r" data-f="price">{_num(price, 3)}</td>'
            f'<td class="r {_cls(chg)}" data-f="chg">{_pct(chg)}</td>'
            f'<td class="r" data-f="open">{_num(item.get("open"), 3) if item.get("open") else "—"}</td>'
            f'<td class="r" data-f="high">{_num(item.get("high"), 3) if item.get("high") else "—"}</td>'
            f'<td class="r" data-f="low">{_num(item.get("low"), 3) if item.get("low") else "—"}</td>'
            f'<td title="{_esc(strategies)}">{item["strategy_count"]} 套</td>'
            f'<td class="r">{int(item["shares"]):,}</td>'
            f'<td class="r">{_num(item["cost_price"], 3)}</td>'
            f'<td class="r" data-f="mv">{_num(item["market_value"], 2)}</td>'
            f'<td class="r {_cls(item["pnl"])}" data-f="pnl">{_num(item["pnl"], 2)}</td>'
            f'<td class="r {_cls(item["today_pnl"])}" data-f="today">{_num(item["today_pnl"], 2)}</td>'
            "</tr>"
        )
    return (
        '<div class="rt-table-wrap tall"><table class="rt-table" id="rt-pos-table">'
        '<thead><tr><th>代码 / 名称</th><th class="r">现价（实时）</th><th class="r">今日涨跌</th>'
        '<th class="r">今开</th><th class="r">最高</th><th class="r">最低</th><th>持有策略</th>'
        '<th class="r">合计股数</th><th class="r">加权成本</th><th class="r">市值</th>'
        '<th class="r">浮动盈亏</th><th class="r">今日盈亏</th></tr></thead><tbody>'
        + "".join(rows)
        + "</tbody></table></div>"
    )


def _acc_kpi(label: str, field: str, value: str, sub: str = "", sub_field: str = "", value_class: str = "") -> str:
    sub_html = f'<div class="s" data-af="{sub_field}">{sub}</div>' if sub_field else f'<div class="s">{sub}</div>'
    return (
        f'<div class="rt-acc-kpi"><div class="k">{_esc(label)}</div>'
        f'<div class="v {value_class}" data-af="{field}">{value}</div>{sub_html}</div>'
    )


def _render_order_rows(orders: List[Dict[str, Any]]) -> str:
    rows: List[str] = []
    for o in orders:
        side = "卖出" if o.get("side") == "SELL" else "买入"
        side_cls = "rt-side-sell" if o.get("side") == "SELL" else "rt-side-buy"
        status = o.get("status") or "SKIPPED"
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
        code = o.get("code") or ""
        tc = _tencent_code(code)
        rows.append(
            f'<tr class="rt-op-row" data-status="{_esc(status)}" data-code="{_esc(code)}" data-tc="{_esc(tc)}">'
            f'<td><div class="rt-name" style="font-size:11.5px;">{_esc(o.get("time") or "—")}</div>'
            f'<div class="rt-sub">{_esc(o.get("date") or "—")} · 信号日 {_esc(o.get("signal_date") or "—")}</div></td>'
            f'<td><span class="{side_cls}">{side}</span></td>'
            f'<td><button type="button" class="rt-stock-link rt-open-stock" data-code="{_esc(code)}" data-tc="{_esc(tc)}">'
            f'{_esc(o.get("name") or code or "—")}</button><div class="rt-sub">{_esc(code)}</div></td>'
            f'<td class="r">{req_txt}</td>'
            f"<td>{_order_badge(status)}</td>"
            f'<td class="r">{fill_txt}</td>'
            f'<td class="r">{amt_fee}</td>'
            f'<td class="r" data-of="price">—</td>'
            f'<td class="r rt-flat" data-of="chg">—</td>'
            f'<td class="wrap">{reason_html}</td></tr>'
        )
    return "".join(rows)


def _render_account_workspace(state: Dict[str, Any]) -> str:
    accounts = state.get("accounts") or {}
    all_orders = state.get("orders") or []
    today = state.get("session_date") or ""
    orders_by_sid: Dict[str, List[Dict[str, Any]]] = {}
    for o in all_orders:
        orders_by_sid.setdefault(str(o.get("strategy_id") or ""), []).append(o)
    sids = list(accounts.keys())
    if not sids:
        return '<div class="rt-empty">尚未建立策略模拟账户。</div>'
    default_idx = next((i for i, sid in enumerate(sids) if accounts[sid].get("positions")), 0)

    side_buttons: List[str] = []
    panels: List[str] = []
    for idx, sid in enumerate(sids):
        acc = accounts[sid] or {}
        name = acc.get("name") or sid
        horizon = acc.get("horizon_label") or ""
        color = acc.get("color") or "#2563eb"
        pos = acc.get("positions") or {}
        orders = orders_by_sid.get(sid, [])
        today_orders = [o for o in orders if o.get("date") == today]
        n_fill = sum(1 for o in today_orders if o.get("status") == "FILLED")
        eq = float(acc.get("equity") or acc.get("cash") or 0)
        day_ret = float(acc.get("day_ret_pct") or 0)
        total_ret = float(acc.get("total_ret_pct") or 0)
        side_buttons.append(
            f'<button type="button" class="rt-acc-item{" on" if idx == default_idx else ""}" data-acc-btn="{idx}" '
            f'data-sid="{_esc(sid)}" data-horizon="{_esc(horizon)}" data-name="{_esc(name)}" style="--ac:{_esc(color)};">'
            f'<div class="nm"><span>{_esc(name)}</span><span class="{_cls(day_ret)}" data-f="day">{_pct(day_ret)}</span></div>'
            f'<div class="meta"><span>{_esc(horizon or "—")}</span><span><b data-f="equity">{_money(eq, 2)}</b></span></div>'
            f'<div class="meta"><span data-f="cash">现金 {_wan(acc.get("cash"))}</span><span>持仓 {len(pos)} 只 · 成交 {n_fill}/{len(today_orders)}</span></div>'
            f'<div class="meta"><span>累计 <span class="{_cls(total_ret)}" data-f="total">{_pct(total_ret)}</span></span>'
            f'<span>{_esc(acc.get("tag") or "")}</span></div>'
            f"</button>"
        )

        # 独立账户持仓表
        pos_rows: List[str] = []
        for code, p in pos.items():
            shares = int(p.get("shares") or 0)
            if shares <= 0:
                continue
            price = float(p.get("last_price") or p.get("cost_price") or 0)
            prev = float(p.get("prev_close") or price)
            cost = float(p.get("cost_price") or 0)
            avail = int(p.get("available_shares") or 0)
            chg = (price / prev - 1.0) * 100.0 if prev else 0.0
            pnl = (price - cost) * shares
            today_pnl = (price - prev) * shares
            tc = p.get("tencent_code") or _tencent_code(code)
            pos_rows.append(
                f'<tr class="rt-ap-row rt-open-stock" data-sid="{_esc(sid)}" data-code="{_esc(code)}" data-tc="{_esc(tc)}" '
                f'data-shares="{shares}" data-cost="{cost:.4f}" data-prev="{prev:.4f}">'
                f'<td><div class="rt-name">{_esc(p.get("name") or code)}</div><div class="rt-sub">{_esc(code)}</div></td>'
                f'<td class="r">{shares:,}</td><td class="r">{avail:,}</td>'
                f'<td class="r">{_num(cost, 3)}</td>'
                f'<td class="r" data-pf="price">{_num(price, 3)}</td>'
                f'<td class="r {_cls(chg)}" data-pf="chg">{_pct(chg)}</td>'
                f'<td class="r" data-pf="mv">{_num(shares * price, 2)}</td>'
                f'<td class="r {_cls(pnl)}" data-pf="pnl">{_num(pnl, 2)}</td>'
                f'<td class="r {_cls(today_pnl)}" data-pf="today">{_num(today_pnl, 2)}</td>'
                "</tr>"
            )
        if pos_rows:
            pos_html = (
                '<div class="rt-table-wrap"><table class="rt-table" style="min-width:880px;">'
                "<thead><tr><th>代码 / 名称</th><th class=\"r\">持股</th><th class=\"r\">可卖</th><th class=\"r\">成本价</th>"
                "<th class=\"r\">现价（实时）</th><th class=\"r\">今日涨跌</th><th class=\"r\">市值</th>"
                "<th class=\"r\">浮动盈亏</th><th class=\"r\">今日盈亏</th></tr></thead><tbody>"
                + "".join(pos_rows)
                + "</tbody></table></div>"
            )
        else:
            pos_html = '<div class="rt-empty">该账户当前空仓，等待下一个交易日收盘信号。</div>'

        order_html = (
            '<div class="rt-table-wrap tall" style="max-height:360px;"><table class="rt-table" style="min-width:1120px;">'
            '<thead><tr><th>日期 / 时间</th><th>方向</th><th>股票</th><th class="r">委托</th><th>状态</th>'
            '<th class="r">成交价 × 股数</th><th class="r">成交额 / 费用</th><th class="r">现价（实时）</th>'
            '<th class="r">今日涨跌</th><th class="wrap">说明</th></tr></thead><tbody>'
            + _render_order_rows(orders)
            + "</tbody></table></div>"
            if orders
            else '<div class="rt-empty">该账户还没有操作记录。开盘模拟成交后，每笔委托与成交都会记录在这里。</div>'
        )

        panels.append(
            f'<div class="rt-acc-panel" data-panel-idx="{idx}" data-sid="{_esc(sid)}"{" hidden" if idx != default_idx else ""}>'
            '<div style="display:flex;justify-content:space-between;gap:10px;align-items:flex-start;flex-wrap:wrap;">'
            f'<div><div class="rt-name" style="font-size:15px;">{_esc(name)}</div>'
            f'<div class="rt-sub">{_esc(horizon or "—")} · {_esc(acc.get("tag") or sid)}</div></div>'
            f'<div class="rt-sub" style="max-width:430px;text-align:right;">{_esc(acc.get("rule") or "")}</div></div>'
            '<div class="rt-acc-kpis">'
            + _acc_kpi("总权益", "equity", _money(eq, 2), f"初始 {_money(acc.get('initial'), 0)}")
            + _acc_kpi("今日盈亏", "daypnl", _signed_money(acc.get("day_pnl")), _pct(day_ret), "dayret", _cls(acc.get("day_pnl")))
            + _acc_kpi("累计盈亏", "totalpnl", _signed_money(eq - float(acc.get("initial") or 0)), _pct(total_ret), "totalret", _cls(eq - float(acc.get("initial") or 0)))
            + _acc_kpi("持仓市值", "mv", _money(acc.get("market_value")), f"持仓 {len(pos)} 只")
            + _acc_kpi("可用现金", "cash", _money(acc.get("cash")), "模拟可用资金")
            + _acc_kpi("今日成交 / 委托", "trades", f"{n_fill} / {len(today_orders)}", f"该账户累计操作 {len(orders)} 笔")
            + "</div>"
            f'<h4>当前持仓（{len(pos)} 只，独立记账）<span class="rt-sub">点击任意行查看该股票实时行情</span></h4>'
            + pos_html
            + f'<h4>操作记录（该账户全部委托与成交，共 {len(orders)} 笔）<span class="rt-sub">卖出先于买入执行；成交价 = 今日开盘价 ± 滑点</span></h4>'
            + order_html
            + "</div>"
        )

    return (
        '<div class="rt-filter-row">'
        f'<button type="button" class="rt-filter-btn on" data-acc-filter="全部">全部 {len(state.get("accounts") or {})} 套</button>'
        '<button type="button" class="rt-filter-btn" data-acc-filter="短期博弈">短期博弈</button>'
        '<button type="button" class="rt-filter-btn" data-acc-filter="中期波段">中期波段</button>'
        '<button type="button" class="rt-filter-btn" data-acc-filter="长期价值">长期价值</button>'
        '<input class="rt-input" id="rt-acc-q" type="search" placeholder="搜索策略名称或编号…" autocomplete="off">'
        "</div>"
        '<div class="rt-acc-layout">'
        '<div class="rt-acc-side" id="rt-acc-side">' + "".join(side_buttons) + "</div>"
        '<div class="rt-acc-main">' + "".join(panels) + "</div>"
        "</div>"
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


def _render_modal() -> str:
    return (
        '<div class="rt-modal" id="rt-modal" hidden>'
        '<div class="rt-modal-mask" data-close-modal="1"></div>'
        '<div class="rt-modal-card" role="dialog" aria-modal="true" aria-label="股票实时详情">'
        '<button type="button" class="rt-modal-close" data-close-modal="1" aria-label="关闭">×</button>'
        '<div class="rt-modal-head"><h3 id="rt-modal-name">—</h3><span class="rt-tag" id="rt-modal-code">—</span>'
        '<span class="rt-sub" id="rt-modal-time"></span></div>'
        '<div class="rt-modal-price"><span class="big" id="rt-modal-price">—</span>'
        '<span id="rt-modal-chg" class="rt-flat" style="font-weight:800;font-size:15px;">—</span></div>'
        '<div class="rt-modal-grid" id="rt-modal-grid"></div>'
        '<h4>五档盘口 <span class="rt-sub" id="rt-modal-book-src">腾讯公开实时快照 · 每 3 秒刷新</span></h4>'
        '<div class="rt-book-grid">'
        '<div><div class="rt-book-title">卖盘（卖5 → 卖1）</div><table class="rt-book-table" id="rt-modal-asks"></table></div>'
        '<div><div class="rt-book-title">买盘（买1 → 买5）</div><table class="rt-book-table" id="rt-modal-bids"></table></div>'
        '</div>'
        '<h4>同花顺分时 <span class="rt-sub" id="rt-modal-ths-src">同花顺公开分时接口 · 每 15 秒刷新</span></h4>'
        '<div class="rt-ths-chart-wrap"><svg id="rt-modal-ths-chart" viewBox="0 0 680 190" preserveAspectRatio="xMidYMid meet"></svg></div>'
        '<h4>逐笔成交 <span class="rt-sub" id="rt-modal-ticks-time">东方财富公开分笔 · 最近 30 条</span></h4>'
        '<div class="rt-modal-list-wrap"><table class="rt-modal-list" id="rt-modal-ticks"></table></div>'
        '<h4>持仓该股票的模拟账户（实时估值）</h4>'
        '<div class="rt-modal-list-wrap"><table class="rt-modal-list" id="rt-modal-holders"></table></div>'
        '<h4>该股票操作记录</h4>'
        '<div class="rt-modal-list-wrap"><table class="rt-modal-list" id="rt-modal-orders"></table></div>'
        '<div class="rt-footer-note">行情与五档盘口来自腾讯证券公开实时快照，同花顺分时来自同花顺公开分时接口，逐笔成交来自东方财富公开分笔明细，均仅用于模拟盘观察，不构成投资建议。</div>'
        "</div></div>"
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
  var orders = B.orders || [];
  var REFRESH_TRADING_MS = 3000;
  var REFRESH_IDLE_MS = 15000;
  var refreshTimer = null;
  var nextRefreshAt = 0;
  var lastChartPush = 0;
  var fetchSeq = 0;
  var lastFetchAt = "";
  var lastFailInfo = "";
  var modalCode = null;
  var modalTc = null;
  var tickSeq = 0;
  var tickTc = null;
  var tickRows = [];
  var tickTime = "";
  var tickErr = "";
  var lastTickFetch = 0;
  var thsSeq = 0;
  var thsTc = null;
  var thsData = null;
  var thsErr = "";
  var thsScript = null;
  var lastThsFetch = 0;

  function pad2(n){ return String(n).padStart ? String(n).padStart(2,"0") : (n < 10 ? "0" + n : String(n)); }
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
  function signedMoney(v, d){
    var x = Number(v); if(!isFinite(x)) return "--";
    return (x >= 0 ? "+" : "-") + f2(Math.abs(x), d === undefined ? 2 : d);
  }
  function clsOf(v){ var x = Number(v); return x > 0.000001 ? "rt-up" : (x < -0.000001 ? "rt-down" : "rt-flat"); }
  function setText(id, txt, klass){
    var el = document.getElementById(id); if(!el) return;
    el.textContent = txt;
    if(klass){
      el.classList.remove("rt-up","rt-down","rt-flat");
      el.classList.add(klass);
    }
  }
  function setClass(el, klass){
    if(!el || !klass) return;
    el.classList.remove("rt-up","rt-down","rt-flat");
    el.classList.add(klass);
  }
  function flashCell(el, newText, newCls){
    if(!el) return;
    var oldText = el.textContent;
    if(oldText !== newText){
      var oldNum = parseFloat(String(oldText).replace(/,/g, ""));
      var newNum = parseFloat(String(newText).replace(/,/g, ""));
      el.textContent = newText;
      if(isFinite(oldNum) && isFinite(newNum) && oldNum !== newNum){
        var dir = newNum > oldNum ? "rt-flash-up" : "rt-flash-down";
        el.classList.remove("rt-flash-up","rt-flash-down");
        void el.offsetWidth;
        el.classList.add(dir);
        window.setTimeout(function(){ try{el.classList.remove(dir);}catch(e){} }, 950);
      }
    }
    setClass(el, newCls);
  }
  function parseQt(tc){
    var raw = window["v_" + tc]; if(!raw) return null;
    var p = String(raw).split("~"); if(p.length < 50) return null;
    var price = Number(p[3]); if(!(price > 0)) return null;
    var bids = [], asks = [];
    for(var i=0;i<5;i++){
      var bp = Number(p[9 + i*2]) || 0, bv = Number(p[10 + i*2]) || 0;
      var ap = Number(p[19 + i*2]) || 0, av = Number(p[20 + i*2]) || 0;
      if(bp > 0) bids.push({price:bp, volume:bv});
      if(ap > 0) asks.push({price:ap, volume:av});
    }
    return {tc:tc, name:p[1]||"", code:p[2]||"", price:price, prev:Number(p[4])||0, open:Number(p[5])||0,
            volume:Number(p[6])||0, outer:Number(p[7])||0, inner:Number(p[8])||0,
            time:p[30]||"", change:Number(p[31])||0, pct:Number(p[32])||0,
            high:Number(p[33])||0, low:Number(p[34])||0, amount:Number(p[37])||0, turnover:Number(p[38])||0,
            amplitude:Number(p[43])||0, limitUp:Number(p[47])||0, limitDown:Number(p[48])||0,
            volRatio:Number(p[49])||0, avg:Number(p[51])||0, bids:bids, asks:asks};
  }
  function eastSecid(tc){
    var s = String(tc || "").toLowerCase();
    if(s.indexOf("sh") === 0) return "1." + s.slice(2);
    if(s.indexOf("sz") === 0 || s.indexOf("bj") === 0) return "0." + s.slice(2);
    return "0." + s;
  }
  function renderBook(q){
    var askEl = document.getElementById("rt-modal-asks");
    var bidEl = document.getElementById("rt-modal-bids");
    if(!askEl || !bidEl) return;
    function rowsHtml(rows, isAsk){
      var arr = (rows || []).slice();
      if(isAsk) arr.reverse();
      if(!arr.length) return '<tbody><tr><td colspan="3" style="color:#94a3b8;">暂无盘口数据</td></tr></tbody>';
      var html = "<tbody>";
      arr.forEach(function(row, idx){
        var lvl = isAsk ? (5 - idx) : (idx + 1);
        var cls = q && q.prev ? (row.price > q.prev ? "rt-up" : (row.price < q.prev ? "rt-down" : "rt-flat")) : "";
        html += '<tr><td>' + (isAsk ? "卖" : "买") + lvl + '</td><td class="r ' + cls + '">' + f2(row.price, 3) +
          '</td><td class="r">' + fa(row.volume) + '</td></tr>';
      });
      return html + "</tbody>";
    }
    var head = '<thead><tr><th>档位</th><th class="r">价格</th><th class="r">数量(手)</th></tr></thead>';
    askEl.innerHTML = head + rowsHtml(q && q.asks, true);
    bidEl.innerHTML = head + rowsHtml(q && q.bids, false);
  }
  function renderTicks(){
    var tbl = document.getElementById("rt-modal-ticks");
    if(!tbl) return;
    var tEl = document.getElementById("rt-modal-ticks-time");
    if(tEl) tEl.textContent = tickErr ? tickErr : ("东方财富公开分笔 · 最近 30 条" + (tickTime ? " · 更新 " + tickTime : " · 加载中…"));
    if(tickErr && !tickRows.length){
      tbl.innerHTML = '<tbody><tr><td colspan="5" style="color:#94a3b8;">' + tickErr + '</td></tr></tbody>';
      return;
    }
    var rows = tickRows.slice().reverse().slice(0, 30).map(function(x){
      var sideTxt = x.side === "B" ? "买" : (x.side === "S" ? "卖" : "—");
      var sideCls = x.side === "B" ? "rt-up" : (x.side === "S" ? "rt-down" : "rt-flat");
      return '<tr><td>' + String(x.t || "").replace(/[<>&]/g, "") + '</td><td class="' + sideCls + '">' + sideTxt +
        '</td><td class="r">' + f2(x.price, 3) + '</td><td class="r">' + fa(x.vol) +
        '</td><td class="r">' + f2(x.amt / 10000, 2) + ' 万</td></tr>';
    });
    tbl.innerHTML = rows.length
      ? '<thead><tr><th>时间</th><th>方向</th><th class="r">成交价</th><th class="r">成交量(手)</th><th class="r">成交额</th></tr></thead><tbody>' + rows.join("") + '</tbody>'
      : '<tbody><tr><td colspan="5" style="color:#94a3b8;">' + (tickErr || "等待逐笔成交数据…") + '</td></tr></tbody>';
  }
  function fetchTicks(tc){
    if(!tc) return;
    var seq = ++tickSeq;
    tickTc = tc;
    var url = "https://push2.eastmoney.com/api/qt/stock/details/get?secid=" + encodeURIComponent(eastSecid(tc)) +
      "&fields1=f1,f2,f3,f4&fields2=f51,f52,f53,f54,f55&pos=-30&_=" + Date.now();
    fetch(url, {cache:"no-store"}).then(function(r){ return r.json(); }).then(function(j){
      if(seq !== tickSeq || modalTc !== tc) return;
      var d = (j && j.data) || {};
      var arr = [];
      (d.details || []).forEach(function(line){
        var p = String(line).split(",");
        if(p.length < 3) return;
        var px = Number(p[1]) || 0, vol = Number(p[2]) || 0;
        var flag = p.length > 4 ? String(p[4]) : "";
        arr.push({t:p[0], price:px, vol:vol, amt:px * vol * 100,
                  side:(flag === "2" ? "B" : (flag === "1" ? "S" : "M"))});
      });
      tickRows = arr;
      tickErr = "";
      tickTime = pad2(new Date().getHours()) + ":" + pad2(new Date().getMinutes()) + ":" + pad2(new Date().getSeconds());
      renderTicks();
    }).catch(function(){
      if(seq !== tickSeq || modalTc !== tc) return;
      tickErr = "逐笔数据暂不可用（网络或接口限制）";
      renderTicks();
    });
  }
  function maybeFetchTicks(){
    if(!modalTc) return;
    var now = Date.now();
    if(now - lastTickFetch < 2500) return;
    lastTickFetch = now;
    fetchTicks(modalTc);
  }
  function thsDigits(tc){
    var s = String(tc || "").toLowerCase();
    if(s.indexOf("sh") === 0 || s.indexOf("sz") === 0) return s.slice(2);
    return "";
  }
  function renderThsChart(){
    var svg = document.getElementById("rt-modal-ths-chart");
    if(!svg) return;
    svg.setAttribute("viewBox", "0 0 680 190");
    function msg(txt){
      svg.innerHTML = '<text x="340" y="98" text-anchor="middle" fill="#94a3b8" font-size="12.5">' + txt + '</text>';
    }
    if(thsErr){ msg(thsErr); return; }
    if(!thsData || !thsData.rows || !thsData.rows.length){ msg("正在加载同花顺分时…"); return; }
    var rows = thsData.rows;
    var pre = Number(thsData.pre) || 0;
    var W = 680, H = 190, padL = 52, padR = 14, padT = 12, padB = 26;
    var vals = rows.map(function(r){ return Number(r.price) || 0; });
    rows.forEach(function(r){ if(r.avg > 0) vals.push(Number(r.avg) || 0); });
    if(pre > 0) vals.push(pre);
    var mn = Math.min.apply(null, vals), mx = Math.max.apply(null, vals);
    if(!(mx > mn)){ mx = mn + 0.01; }
    var pad = (mx - mn) * 0.08;
    mn -= pad; mx += pad;
    var n = rows.length;
    function X(i){ return n <= 1 ? padL : padL + (W - padL - padR) * i / (n - 1); }
    function Y(v){ return padT + (H - padT - padB) * (1 - (v - mn) / (mx - mn)); }
    var out = "";
    for(var k=0;k<4;k++){
      var v = mn + (mx - mn) * k / 3;
      var y = Y(v);
      out += '<line x1="' + padL + '" y1="' + y.toFixed(1) + '" x2="' + (W - padR) + '" y2="' + y.toFixed(1) + '" stroke="#e2e8f0" stroke-width="1"/>';
      out += '<text x="' + (padL - 6) + '" y="' + (y + 4).toFixed(1) + '" text-anchor="end" font-size="10" fill="#94a3b8">' + f2(v, v < 10 ? 3 : 2) + '</text>';
    }
    if(pre > 0){
      var yp = Y(pre);
      out += '<line x1="' + padL + '" y1="' + yp.toFixed(1) + '" x2="' + (W - padR) + '" y2="' + yp.toFixed(1) + '" stroke="#94a3b8" stroke-width="1" stroke-dasharray="4 4"/>';
      out += '<text x="' + (W - padR - 2) + '" y="' + Math.max(yp - 4, 10).toFixed(1) + '" text-anchor="end" font-size="9.5" fill="#64748b">昨收 ' + f2(pre, pre < 10 ? 3 : 2) + '</text>';
    }
    // 时间分隔（上午 120 分钟 / 下午 120 分钟）
    var xMid = X(Math.min(119, n - 1));
    if(n > 10){
      out += '<line x1="' + xMid.toFixed(1) + '" y1="' + padT + '" x2="' + xMid.toFixed(1) + '" y2="' + (H - padB) + '" stroke="#eef2f8" stroke-width="1"/>';
    }
    var pricePts = rows.map(function(r, i){ return [X(i), Y(Number(r.price) || 0)]; });
    var avgPts = rows.map(function(r, i){ return [X(i), Y(Number(r.avg) || Number(r.price) || 0)]; });
    function pathOf(pts){
      if(!pts.length) return "";
      var d = "M " + pts.map(function(c){ return c[0].toFixed(1) + " " + c[1].toFixed(1); }).join(" L ");
      if(pts.length === 1) d += " L " + (pts[0][0] + 1).toFixed(1) + " " + pts[0][1].toFixed(1);
      return d;
    }
    var last = rows[rows.length - 1];
    var up = pre > 0 ? (Number(last.price) >= pre) : (Number(last.price) >= (Number(rows[0].price) || 0));
    var lineColor = up ? "#b91c1c" : "#15803d";
    var dPrice = pathOf(pricePts);
    if(pricePts.length){
      var first = pricePts[0], end = pricePts[pricePts.length - 1];
      out += '<path d="' + dPrice + ' L ' + end[0].toFixed(1) + ' ' + (H - padB) + ' L ' + first[0].toFixed(1) + ' ' + (H - padB) + ' Z" fill="' + (up ? "rgba(185,28,28,.07)" : "rgba(21,128,61,.07)") + '" stroke="none"/>';
      out += '<path d="' + dPrice + '" fill="none" stroke="' + lineColor + '" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"/>';
      out += '<path d="' + pathOf(avgPts) + '" fill="none" stroke="#d97706" stroke-width="1.2" stroke-dasharray="3 2" stroke-linejoin="round"/>';
      out += '<circle cx="' + end[0].toFixed(1) + '" cy="' + end[1].toFixed(1) + '" r="3" fill="' + lineColor + '" stroke="#fff" stroke-width="1.5"/>';
    }
    out += '<text x="' + padL + '" y="' + (H - 8) + '" font-size="9.5" fill="#94a3b8">09:30</text>';
    out += '<text x="' + (W / 2).toFixed(1) + '" y="' + (H - 8) + '" text-anchor="middle" font-size="9.5" fill="#94a3b8">11:30 / 13:00</text>';
    out += '<text x="' + (W - padR) + '" y="' + (H - 8) + '" text-anchor="end" font-size="9.5" fill="#94a3b8">15:00</text>';
    var pct = pre > 0 ? ((Number(last.price) / pre - 1) * 100) : 0;
    var legend = '<text x="' + padL + '" y="10" font-size="10" fill="' + lineColor + '" font-weight="700">价格 ' + f2(last.price, last.price < 10 ? 3 : 2) + '（' + fpct(pct) + '）</text>';
    legend += '<text x="' + (padL + 150) + '" y="10" font-size="10" fill="#d97706" font-weight="700">均价 ' + f2(last.avg, last.avg < 10 ? 3 : 2) + '</text>';
    if(thsData.date) legend += '<text x="' + (W - padR) + '" y="10" text-anchor="end" font-size="9.5" fill="#94a3b8">' + thsData.date + '</text>';
    svg.innerHTML = legend + out;
  }
  function fetchThsChart(tc){
    var digits = thsDigits(tc);
    var srcEl = document.getElementById("rt-modal-ths-src");
    if(!digits){
      thsErr = "同花顺分时仅支持沪深 A 股";
      thsData = null;
      renderThsChart();
      return;
    }
    var seq = ++thsSeq;
    thsTc = tc;
    var cbName = "quotebridge_v6_time_hs_" + digits + "_last";
    window[cbName] = function(payload){
      if(seq !== thsSeq || modalTc !== tc) return;
      var raw = payload && payload["hs_" + digits];
      if(!raw || !raw.data){
        thsErr = "同花顺分时暂无数据";
        thsData = null;
        renderThsChart();
        return;
      }
      var rows = [];
      String(raw.data).split(";").forEach(function(seg){
        var p = seg.split(",");
        if(p.length < 4) return;
        var px = Number(p[1]) || 0, av = Number(p[3]) || px;
        if(px > 0) rows.push({t:p[0], price:px, avg:av});
      });
      thsData = {rows:rows, pre:Number(raw.pre) || 0, date:String(raw.date || ""), name:String(raw.name || "")};
      thsErr = "";
      renderThsChart();
      if(srcEl) srcEl.textContent = "同花顺公开分时接口 · " + (raw.date || "") + " · 最近刷新 " + pad2(new Date().getHours()) + ":" + pad2(new Date().getMinutes()) + ":" + pad2(new Date().getSeconds());
    };
    if(thsScript){
      try{ thsScript.remove(); }catch(e){}
      thsScript = null;
    }
    var sc = document.createElement("script");
    sc.async = true;
    sc.charset = "utf-8";
    sc.src = "https://d.10jqka.com.cn/v6/time/hs_" + encodeURIComponent(digits) + "/last.js?_=" + Date.now();
    sc.onerror = function(){
      if(seq !== thsSeq || modalTc !== tc) return;
      thsErr = "同花顺分时数据暂不可用（网络或接口限制）";
      thsData = null;
      renderThsChart();
    };
    thsScript = sc;
    document.head.appendChild(sc);
  }
  function maybeFetchThsChart(){
    if(!modalTc) return;
    var now = Date.now();
    if(now - lastThsFetch < 15000) return;
    lastThsFetch = now;
    fetchThsChart(modalTc);
  }
  function fmtQtTime(s){
    s = String(s || "");
    if(s.length >= 14) return s.slice(8,10) + ":" + s.slice(10,12) + ":" + s.slice(12,14);
    return s || "--";
  }
  function quoteFor(tc, fallbackPrice){
    var q = LIVE[tc];
    return q && q.price > 0 ? q.price : Number(fallbackPrice) || 0;
  }
  function loadQuotes(codes, cb){
    var batches = [];
    for(var i=0;i<codes.length;i+=50) batches.push(codes.slice(i,i+50));
    if(!batches.length){ cb(0, 0); return; }
    var left = batches.length, ok = 0, fail = 0, finished = false;
    function doneBatch(success){
      if(success) ok++; else fail++;
      left--;
      if(left === 0 && !finished){ finished = true; cb(ok, fail); }
    }
    batches.forEach(function(batch){
      var sc = document.createElement("script");
      sc.charset = "gbk";
      sc.async = true;
      sc.src = "https://qt.gtimg.cn/q=" + batch.join(",") + "&_r=" + Date.now() + "_" + Math.floor(Math.random()*100000);
      var settled = false;
      function settle(success){
        if(settled) return; settled = true;
        try { sc.remove(); } catch(e){}
        doneBatch(success);
      }
      sc.onload = function(){ settle(true); };
      sc.onerror = function(){ settle(false); };
      window.setTimeout(function(){ settle(false); }, 4500);
      document.head.appendChild(sc);
    });
  }
  function collectCodes(){
    var seen = {}, codes = [];
    function add(tc){ if(tc && !seen[tc]){ seen[tc]=1; codes.push(tc); } }
    add("sh510300");
    document.querySelectorAll("[data-tc]").forEach(function(el){ add(el.getAttribute("data-tc")); });
    aggregate.forEach(function(r){ add(r.tencent_code); });
    Object.keys(accounts).forEach(function(sid){
      var a = accounts[sid] || {};
      Object.keys(a.positions || {}).forEach(function(code){ add(a.positions[code].tc); });
    });
    if(modalTc) add(modalTc);
    return codes;
  }
  function isTradingNow(){
    var d = new Date(); var day = d.getDay();
    if(day === 0 || day === 6) return false;
    var m = d.getHours()*60 + d.getMinutes();
    return m >= 555 && m <= 905;
  }
  function todayStr(){
    var d = new Date();
    return d.getFullYear() + "-" + pad2(d.getMonth()+1) + "-" + pad2(d.getDate());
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
  function updateModalContent(){
    if(!modalCode) return;
    var q = LIVE[modalTc] || {};
    var px = Number(q.price) || 0;
    var code = q.code || modalCode;
    var name = q.name || modalCode;
    (orders || []).some(function(o){ if(o.code === modalCode && o.name){ name = o.name; return true; } return false; });
    if(!name || name === modalCode){
      aggregate.some(function(r){ if(r.code === modalCode){ name = r.name; return true; } return false; });
    }
    var nameEl = document.getElementById("rt-modal-name"); if(nameEl) nameEl.textContent = name;
    var codeEl = document.getElementById("rt-modal-code"); if(codeEl) codeEl.textContent = code;
    var timeEl = document.getElementById("rt-modal-time"); if(timeEl) timeEl.textContent = q.time ? "行情时间 " + fmtQtTime(q.time) : "等待实时行情…";
    var priceEl = document.getElementById("rt-modal-price"); if(priceEl) priceEl.textContent = px ? f2(px, 3) : "--";
    var chgEl = document.getElementById("rt-modal-chg");
    if(chgEl){
      chgEl.textContent = px ? ((q.change >= 0 ? "+" : "") + f2(q.change, 3) + "（" + fpct(q.pct) + "）") : "--";
      chgEl.className = px ? clsOf(q.change) : "rt-flat";
    }
    var grid = document.getElementById("rt-modal-grid");
    if(grid){
      function cell(k, v, cls){ return '<div class="cell"><div class="k">' + k + '</div><div class="v ' + (cls||'') + '">' + v + '</div></div>'; }
      grid.innerHTML =
        cell("今开", px ? f2(q.open, 3) : "--") +
        cell("昨收", px ? f2(q.prev, 3) : "--") +
        cell("最高", px ? f2(q.high, 3) : "--", px ? clsOf(q.high - q.prev) : "") +
        cell("最低", px ? f2(q.low, 3) : "--", px ? clsOf(q.low - q.prev) : "") +
        cell("涨停价", px && q.limitUp ? f2(q.limitUp, 3) : "--", "rt-up") +
        cell("跌停价", px && q.limitDown ? f2(q.limitDown, 3) : "--", "rt-down") +
        cell("成交量", px ? f2(q.volume / 10000, 2) + " 万手" : "--") +
        cell("成交额", px ? f2(q.amount / 10000, 2) + " 亿元" : "--") +
        cell("换手率", px && q.turnover ? f2(q.turnover, 2) + "%" : "--") +
        cell("振幅", px && q.amplitude ? f2(q.amplitude, 2) + "%" : "--") +
        cell("量比", px && q.volRatio ? f2(q.volRatio, 2) : "--") +
        cell("均价", px && q.avg ? f2(q.avg, 3) : "--") +
        cell("外盘", px && q.outer ? f2(q.outer / 10000, 2) + " 万手" : "--", "rt-up") +
        cell("内盘", px && q.inner ? f2(q.inner / 10000, 2) + " 万手" : "--", "rt-down");
    }
    renderBook(q);
    renderTicks();
    var holders = document.getElementById("rt-modal-holders");
    if(holders){
      var hRows = [];
      Object.keys(accounts).forEach(function(sid){
        var a = accounts[sid] || {};
        var p = (a.positions || {})[modalCode];
        if(!p) return;
        var tc = p.tc || modalTc;
        var lq = LIVE[tc] || {};
        var hp = lq.price > 0 ? lq.price : Number(p.price) || 0;
        var shares = Number(p.shares) || 0;
        var cost = Number(p.cost_price) || 0;
        var mv = hp * shares;
        var pnl = (hp - cost) * shares;
        hRows.push('<tr><td>' + a.name + '</td><td class="r">' + fa(shares) + '</td><td class="r">' + f2(cost, 3) +
          '</td><td class="r">' + f2(hp, 3) + '</td><td class="r">' + f2(mv, 2) +
          '</td><td class="r ' + clsOf(pnl) + '">' + signedMoney(pnl, 2) + '（' + fpct(cost ? (hp/cost-1)*100 : 0) + '）</td></tr>');
      });
      holders.innerHTML = hRows.length
        ? '<thead><tr><th>账户</th><th class="r">持股</th><th class="r">成本</th><th class="r">现价</th><th class="r">市值</th><th class="r">浮动盈亏</th></tr></thead><tbody>' + hRows.join("") + '</tbody>'
        : '<tbody><tr><td colspan="6" style="color:#64748b;">当前没有模拟账户持有该股票（可能已被调出或委托被跳过）。</td></tr></tbody>';
    }
    var orderTable = document.getElementById("rt-modal-orders");
    if(orderTable && !orderTable.getAttribute("data-rendered")){
      var oRows = (orders || []).filter(function(o){ return o.code === modalCode; }).slice(-12).reverse().map(function(o){
        var side = o.side === "SELL" ? "卖出" : "买入";
        var st = o.status === "FILLED" ? "已成交" : (o.status === "PENDING" ? "待执行" : "已跳过");
        var fill = o.status === "FILLED" ? (f2(o.fill_price, 3) + " × " + fa(o.fill_shares || 0)) : "—";
        var note = o.status === "SKIPPED" ? (o.skip_reason || "已跳过") : (o.reason || "");
        return '<tr><td>' + (o.date || "") + " " + (o.time || "") + '</td><td>' + (o.sname || o.sid || "") +
          '</td><td>' + side + '</td><td>' + st + '</td><td class="r">' + fill + '</td><td>' + note + '</td></tr>';
      });
      orderTable.innerHTML = oRows.length
        ? '<thead><tr><th>日期 / 时间</th><th>账户</th><th>方向</th><th>状态</th><th class="r">成交</th><th>说明</th></tr></thead><tbody>' + oRows.join("") + '</tbody>'
        : '<tbody><tr><td colspan="6" style="color:#64748b;">暂无该股票的操作记录。</td></tr></tbody>';
      orderTable.setAttribute("data-rendered", "1");
    }
  }
  function openStock(code, tc){
    if(!code) return;
    modalCode = String(code);
    modalTc = tc || "";
    if(!modalTc){
      var el = document.querySelector('[data-code="' + modalCode + '"][data-tc]');
      if(el) modalTc = el.getAttribute("data-tc");
    }
    if(!modalTc) modalTc = (/^[569]/.test(modalCode) ? "sh" : "sz") + modalCode;
    var orderTable = document.getElementById("rt-modal-orders");
    if(orderTable) orderTable.removeAttribute("data-rendered");
    tickSeq++;
    tickRows = [];
    tickErr = "";
    tickTime = "";
    lastTickFetch = 0;
    thsSeq++;
    thsTc = modalTc;
    thsData = null;
    thsErr = "";
    lastThsFetch = 0;
    setText("rt-modal-ths-src", "同花顺公开分时接口 · 加载中…");
    renderThsChart();
    updateModalContent();
    maybeFetchTicks();
    maybeFetchThsChart();
    var modal = document.getElementById("rt-modal");
    if(modal) modal.hidden = false;
    document.body.style.overflow = "hidden";
  }
  function closeStock(){
    tickSeq++;
    tickRows = [];
    tickErr = "";
    tickTime = "";
    thsSeq++;
    thsData = null;
    thsErr = "";
    thsTc = null;
    if(thsScript){ try{ thsScript.remove(); }catch(e){} thsScript = null; }
    modalCode = null; modalTc = null;
    var modal = document.getElementById("rt-modal");
    if(modal) modal.hidden = true;
    document.body.style.overflow = "";
  }
  function updateAll(){
    var totalCash = 0, totalMv = 0, totalEquity = 0;
    Object.keys(accounts).forEach(function(sid){
      var a = accounts[sid] || {};
      var idx = document.querySelector('[data-acc-btn][data-sid="' + sid + '"]');
      var idxVal = idx ? idx.getAttribute("data-acc-btn") : null;
      var cash = Number(a.cash) || 0;
      var mv = 0;
      Object.keys(a.positions || {}).forEach(function(code){
        var p = a.positions[code] || {};
        var px = quoteFor(p.tc, p.price || p.cost_price);
        mv += (Number(p.shares)||0) * px;
      });
      var eq = cash + mv;
      totalCash += cash; totalMv += mv; totalEquity += eq;
      var ds = Number(a.day_start_equity) || Number(a.initial) || 1000000;
      var dayPnl = eq - ds;
      var dayRet = ds ? dayPnl / ds * 100 : 0;
      var init = Number(a.initial) || 0;
      var totalPnl = eq - init;
      var totalRet = init ? totalPnl / init * 100 : 0;
      var side = idxVal !== null ? document.querySelector('[data-acc-btn="' + idxVal + '"]') : null;
      if(side){
        flashCell(side.querySelector('[data-f="equity"]'), f2(eq, 2), null);
        flashCell(side.querySelector('[data-f="day"]'), fpct(dayRet), clsOf(dayRet));
        flashCell(side.querySelector('[data-f="total"]'), fpct(totalRet), clsOf(totalRet));
        var scEl = side.querySelector('[data-f="cash"]');
        if(scEl) scEl.textContent = "现金 " + fwan(cash);
      }
      var panel = idxVal !== null ? document.querySelector('[data-panel-idx="' + idxVal + '"]') : null;
      if(panel){
        function setAF(key, txt, cls){
          panel.querySelectorAll('[data-af="' + key + '"]').forEach(function(el){
            if(el.textContent !== txt) el.textContent = txt;
            setClass(el, cls);
          });
        }
        setAF("equity", f2(eq, 2), null);
        setAF("daypnl", signedMoney(dayPnl, 2), clsOf(dayPnl));
        setAF("dayret", fpct(dayRet), clsOf(dayRet));
        setAF("totalpnl", signedMoney(totalPnl, 2), clsOf(totalPnl));
        setAF("totalret", fpct(totalRet), clsOf(totalRet));
        setAF("mv", f2(mv, 2), null);
        setAF("cash", f2(cash, 2), null);
        panel.querySelectorAll(".rt-ap-row").forEach(function(tr){
          var code = tr.getAttribute("data-code");
          var p = (a.positions || {})[code] || {};
          var tc = tr.getAttribute("data-tc") || p.tc || "";
          var q = LIVE[tc];
          var px = q && q.price > 0 ? q.price : (Number(p.price || p.cost_price) || 0);
          var prev = q && q.prev > 0 ? q.prev : (Number(p.prev_close || p.price) || px);
          var shares = Number(p.shares) || Number(tr.getAttribute("data-shares")) || 0;
          var cost = Number(p.cost_price) || Number(tr.getAttribute("data-cost")) || 0;
          var chg = prev ? (px / prev - 1) * 100 : 0;
          var pnl = (px - cost) * shares;
          var todayPnl = (px - prev) * shares;
          flashCell(tr.querySelector('[data-pf="price"]'), f2(px, 3), null);
          flashCell(tr.querySelector('[data-pf="chg"]'), fpct(chg), clsOf(chg));
          flashCell(tr.querySelector('[data-pf="mv"]'), f2(shares * px, 2), null);
          flashCell(tr.querySelector('[data-pf="pnl"]'), f2(pnl, 2), clsOf(pnl));
          flashCell(tr.querySelector('[data-pf="today"]'), f2(todayPnl, 2), clsOf(todayPnl));
        });
      }
    });

    var start = Number((B.day && B.day.day_start_equity) || (B.totals && B.totals.day_start_equity) || B.initial) || 0;
    var dayPnl = totalEquity - start;
    var dayRet = start ? dayPnl / start * 100 : 0;
    var initial = Number(B.initial) || 0;
    var totalPnl = totalEquity - initial;
    var totalRet = initial ? totalPnl / initial * 100 : 0;
    setText("rt-equity", f2(totalEquity, 2));
    setText("rt-day-pnl", signedMoney(dayPnl, 2), clsOf(dayPnl));
    setText("rt-day-pnl-sub", fpct(dayRet, 3) + " · 开盘前 " + f2(start, 0));
    setText("rt-total-pnl", signedMoney(totalPnl, 2), clsOf(totalPnl));
    setText("rt-total-pnl-sub", fpct(totalRet, 3) + " · 初始 " + f2(initial, 0));
    setText("rt-mv", f2(totalMv, 2));
    setText("rt-mv-sub", f2(Object.keys(accounts).length, 0) + " 套账户 · " + f2(aggregate.length, 0) + " 个持仓标的");
    setText("rt-cash", f2(totalCash, 2));
    setText("rt-cash-sub", "现金占比 " + (totalEquity ? f2(totalCash / totalEquity * 100, 1) : "0") + "%");
    var filledCount = 0, totalOrders = orders.length;
    orders.forEach(function(o){ if(o.status === "FILLED") filledCount++; });
    setText("rt-trades", f2(filledCount, 0) + " / " + f2(totalOrders, 0));
    setText("rt-trades-sub", "已成交 / 委托 · 每 3 秒实时估值");

    aggregate.forEach(function(row){
      var tr = document.querySelector('#rt-pos-table tr[data-code="' + row.code + '"]');
      if(!tr) return;
      var tc = row.tencent_code || tr.getAttribute("data-tc") || ("sh" + row.code);
      var q = LIVE[tc];
      var px = q && q.price > 0 ? q.price : (Number(row.price) || 0);
      var prev = q && q.prev > 0 ? q.prev : (Number(row.prev_close) || px);
      var shares = Number(row.shares) || 0;
      var cost = Number(row.cost_price) || 0;
      var mv = shares * px;
      var pnl = (px - cost) * shares;
      var today = (px - prev) * shares;
      var chg = prev ? (px / prev - 1) * 100 : 0;
      flashCell(tr.querySelector('[data-f="price"]'), f2(px, 3), null);
      flashCell(tr.querySelector('[data-f="chg"]'), fpct(chg), clsOf(chg));
      flashCell(tr.querySelector('[data-f="open"]'), q && q.open > 0 ? f2(q.open, 3) : "—", null);
      flashCell(tr.querySelector('[data-f="high"]'), q && q.high > 0 ? f2(q.high, 3) : "—", null);
      flashCell(tr.querySelector('[data-f="low"]'), q && q.low > 0 ? f2(q.low, 3) : "—", null);
      flashCell(tr.querySelector('[data-f="mv"]'), f2(mv, 2), null);
      flashCell(tr.querySelector('[data-f="pnl"]'), f2(pnl, 2), clsOf(pnl));
      flashCell(tr.querySelector('[data-f="today"]'), f2(today, 2), clsOf(today));
    });

    document.querySelectorAll(".rt-op-row").forEach(function(tr){
      var tc = tr.getAttribute("data-tc"); if(!tc) return;
      var q = LIVE[tc];
      var pEl = tr.querySelector('[data-of="price"]');
      var cEl = tr.querySelector('[data-of="chg"]');
      if(!q || !(q.price > 0)){
        if(pEl && pEl.textContent === "—"){ pEl.textContent = "—"; }
        if(cEl && cEl.textContent === "—"){ cEl.textContent = "—"; }
        return;
      }
      flashCell(pEl, f2(q.price, 3), null);
      flashCell(cEl, fpct(q.pct), clsOf(q.pct));
    });

    var bq = LIVE["sh510300"];
    var bench = document.getElementById("rt-bench");
    if(bench && bq && bq.price > 0){
      bench.textContent = (bq.name || "沪深300ETF") + " " + f2(bq.price, 3) + "（" + fpct(bq.pct) + "）";
      bench.className = clsOf(bq.pct);
    }

    var now = new Date();
    var hh = pad2(now.getHours()), mm = pad2(now.getMinutes()), ss = pad2(now.getSeconds());
    if(B.session_date && totalEquity > 0 && todayStr() === B.session_date){
      var hm = now.getHours() * 100 + now.getMinutes();
      if(hm >= 930 && hm <= 1500 && !(now.getHours() === 11 && now.getMinutes() >= 31 && now.getMinutes() < 59)){
        var shouldPush = !chartPoints.length || (Date.now() - lastChartPush >= 15000);
        if(shouldPush){
          chartPoints.push({t: hh+":"+mm+":"+ss, equity: totalEquity});
          if(chartPoints.length > 1200) chartPoints.shift();
          lastChartPush = Date.now();
        } else if(chartPoints.length){
          chartPoints[chartPoints.length - 1].equity = totalEquity;
          chartPoints[chartPoints.length - 1].t = hh+":"+mm+":"+ss;
        }
        var hi = totalEquity, lo = totalEquity;
        chartPoints.forEach(function(pt){ var e = Number(pt.equity)||0; if(e > hi) hi = e; if(e < lo) lo = e; });
        setText("rt-chart-high", f2(hi, 2));
        setText("rt-chart-low", f2(lo, 2));
        drawChart();
      }
    }
    if(modalCode) updateModalContent();
    maybeFetchTicks();
    maybeFetchThsChart();
  }
  function updateStatus(okCount, failCount){
    var st = document.getElementById("rt-live-status");
    if(!st) return;
    var nq = Object.keys(LIVE).length;
    if(nq > 0){
      var maxTime = "";
      Object.keys(LIVE).forEach(function(tc){
        var t = String(LIVE[tc].time || "");
        if(t > maxTime) maxTime = t;
      });
      var cd = nextRefreshAt ? Math.max(0, Math.ceil((nextRefreshAt - Date.now()) / 1000)) : 0;
      st.innerHTML = '<span class="rt-live-dot"></span>实时行情已连接（' + nq + ' 只）· 行情时间 ' + fmtQtTime(maxTime) +
        ' · 最近抓取 ' + (lastFetchAt || "--") + ' · 每 ' + (isTradingNow() ? "3" : "15") +
        ' 秒自动刷新（<span id="rt-countdown">' + cd + '</span> 秒后）';
    } else {
      st.textContent = "实时行情未连接（批次成功 " + okCount + " / 失败 " + failCount + "）· 显示服务端快照 " +
        (B.last_quote_time || "") + " · 将自动重试";
    }
  }
  function tickCountdown(){
    var el = document.getElementById("rt-countdown");
    if(!el || !nextRefreshAt) return;
    el.textContent = Math.max(0, Math.ceil((nextRefreshAt - Date.now()) / 1000));
  }
  function scheduleNext(ms){
    if(refreshTimer) clearTimeout(refreshTimer);
    nextRefreshAt = Date.now() + ms;
    refreshTimer = setTimeout(function(){
      if(document.hidden){ scheduleNext(ms); return; }
      refreshQuotes();
    }, ms);
  }
  function refreshQuotes(){
    if(refreshTimer) clearTimeout(refreshTimer);
    nextRefreshAt = 0;
    var mySeq = ++fetchSeq;
    var codes = collectCodes();
    var st = document.getElementById("rt-live-status");
    if(st && !Object.keys(LIVE).length) st.textContent = "正在拉取实时行情（" + codes.length + " 只）…";
    loadQuotes(codes, function(okCount, failCount){
      if(mySeq !== fetchSeq) return;
      var n = 0;
      codes.forEach(function(tc){
        var q = parseQt(tc);
        if(q){ LIVE[tc] = q; n++; }
      });
      lastFailInfo = failCount ? ("失败批次 " + failCount) : "";
      if(n === 0){
        scheduleNext(isTradingNow() ? REFRESH_TRADING_MS : REFRESH_IDLE_MS);
        updateStatus(okCount, failCount);
        return;
      }
      var now = new Date();
      lastFetchAt = pad2(now.getHours()) + ":" + pad2(now.getMinutes()) + ":" + pad2(now.getSeconds());
      updateAll();
      scheduleNext(isTradingNow() ? REFRESH_TRADING_MS : REFRESH_IDLE_MS);
      updateStatus(okCount, failCount);
    });
  }

  function selectAccount(idx){
    document.querySelectorAll("[data-acc-btn]").forEach(function(b){
      b.classList.toggle("on", b.getAttribute("data-acc-btn") === String(idx));
    });
    document.querySelectorAll("[data-panel-idx]").forEach(function(p){
      p.hidden = p.getAttribute("data-panel-idx") !== String(idx);
    });
  }
  function filterAccounts(){
    var active = document.querySelector("[data-acc-filter].on");
    var f = active ? active.getAttribute("data-acc-filter") : "全部";
    var qEl = document.getElementById("rt-acc-q");
    var kw = qEl ? qEl.value.trim().toLowerCase() : "";
    document.querySelectorAll("[data-acc-btn]").forEach(function(btn){
      var okH = (f === "全部" || (btn.getAttribute("data-horizon") || "").indexOf(f) >= 0);
      var okQ = !kw || (btn.getAttribute("data-name") || "").toLowerCase().indexOf(kw) >= 0 || (btn.getAttribute("data-sid") || "").toLowerCase().indexOf(kw) >= 0;
      btn.style.display = (okH && okQ) ? "" : "none";
    });
  }

  // 事件绑定
  document.addEventListener("click", function(e){
    var t = e.target;
    if(!t || !t.closest) return;
    var closeBtn = t.closest("[data-close-modal]");
    if(closeBtn){ closeStock(); return; }
    var accBtn = t.closest("[data-acc-btn]");
    if(accBtn){ selectAccount(accBtn.getAttribute("data-acc-btn")); return; }
    var stockEl = t.closest(".rt-open-stock");
    if(stockEl){
      e.preventDefault();
      openStock(stockEl.getAttribute("data-code"), stockEl.getAttribute("data-tc"));
      return;
    }
  });
  document.addEventListener("keydown", function(e){ if(e.key === "Escape" && modalCode) closeStock(); });
  document.querySelectorAll("[data-acc-filter]").forEach(function(btn){
    btn.addEventListener("click", function(){
      document.querySelectorAll("[data-acc-filter]").forEach(function(b){ b.classList.remove("on"); });
      btn.classList.add("on");
      filterAccounts();
    });
  });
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
  window.setInterval(tickCountdown, 500);
  document.addEventListener("visibilitychange", function(){ if(!document.hidden) refreshQuotes(); });
})();
</script>
"""


_RT_SIMPLE_CSS = """
body{overflow-x:hidden}
.rt-hero{background:linear-gradient(135deg,#0b1f3a 0%,#12324a 50%,#0f766e 100%)!important;border-radius:18px!important;padding:18px 20px!important;margin:6px 0 10px!important;}
.rt-hero h1{font-size:22px!important;line-height:1.4;margin:0 0 6px!important;font-weight:800;letter-spacing:-.3px;}
.rt-hero .sub{font-size:12px!important;line-height:1.7;color:#cbd5e1!important;}
.rt-hero .verdict{font-size:12.5px!important;line-height:1.75!important;margin-top:6px!important;color:#e2e8f0!important;}
.rt-warnbox{padding:9px 12px!important;border-radius:11px!important;font-size:11.5px!important;line-height:1.7!important;margin:0 0 10px!important;}
.rt-kpis{grid-template-columns:repeat(4,minmax(0,1fr))!important;gap:10px!important;margin:10px 0 6px!important;}
@media(max-width:760px){.rt-kpis{grid-template-columns:repeat(2,minmax(0,1fr))!important;gap:8px!important;}}
.rt-quickline{display:flex;flex-wrap:wrap;gap:6px 16px;background:#fff;border:1px solid #e2e8f0;border-radius:11px;padding:8px 12px;font-size:12px;color:#64748b;line-height:1.7;margin:0 0 8px;}
.rt-quickline b{color:#0f172a;font-variant-numeric:tabular-nums;}
.rt-quickline .rt-sub{display:inline;font-size:11px;}
.rt-tools{display:flex;flex-wrap:wrap;gap:7px;margin:8px 0 10px!important;}
.rt-tools a{font-size:12px!important;font-weight:700;padding:6px 12px!important;border-radius:999px;background:#fff;border:1px solid #e2e8f0;color:#334155;text-decoration:none;}
.rt-tools a:hover{border-color:#0f766e;color:#0f766e;}
.rt-fold{background:#fff;border:1px solid #e6eaf2;border-radius:14px;padding:0 15px;margin:10px 0;box-shadow:0 1px 2px rgba(15,23,42,.02);}
.rt-fold > summary{cursor:pointer;list-style:none;padding:13px 0;font-size:14px;font-weight:800;color:#334155;display:flex;justify-content:space-between;align-items:center;gap:10px;}
.rt-fold > summary::-webkit-details-marker{display:none;}
.rt-fold > summary:after{content:"展开 ▾";font-size:11px;color:#94a3b8;font-weight:600;white-space:nowrap;}
.rt-fold[open] > summary:after{content:"收起 ▴";}
.rt-fold[open] > summary{border-bottom:1px dashed #e2e8f0;margin-bottom:8px;}
.rt-fold .rt-sec{border:none!important;box-shadow:none!important;padding:0 0 10px!important;margin:0!important;background:transparent!important;}
.rt-fold .rt-sec > h3{font-size:14px!important;}
.rt-book-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin:8px 0 4px;}
@media(max-width:560px){.rt-book-grid{grid-template-columns:1fr;}}
.rt-book-title{font-size:11px;font-weight:700;color:#64748b;margin:0 0 4px;}
.rt-book-table{width:100%;border-collapse:collapse;font-size:11.5px;font-variant-numeric:tabular-nums;}
.rt-book-table th{font-size:10.5px;color:#94a3b8;font-weight:600;padding:3px 6px;border-bottom:1px solid #e2e8f0;text-align:right;}
.rt-book-table th:first-child,.rt-book-table td:first-child{text-align:left;}
.rt-book-table td{padding:4px 6px;border-bottom:1px solid #f1f5f9;}
.rt-ths-chart-wrap{background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:4px 6px;margin:4px 0 4px;}
.rt-ths-chart-wrap svg{width:100%;height:auto;display:block;min-height:150px;}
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
        "source": "腾讯证券实时行情/五档盘口 + 东方财富公开分笔成交",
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

    hero_title = f"盘中模拟盘：{n_accounts} 套策略，实时看虚拟账户怎么走"
    sub = (
        f"交易日 {_esc(session_date or '尚未开盘')} · 行情时间 {_esc(last_quote_time)} · "
        f"{n_accounts} 套账户各 100 万虚拟资金 · 纯纸面模拟，不接实盘"
    )
    verdict = (
        f"今日已成交 <b>{n_filled}</b> 笔 · 持仓 <b>{n_positions}</b> 只 · "
        f"交易时段每 <b>3 秒</b>自动刷新，休市自动降频"
    )

    body: List[str] = [
        _header("quant_center.html", "返回量化中心", "盘中模拟实盘", show_back=False),
        '<div class="cp-wrap">',
        '<div class="rt-hero">',
        f"<h1>{hero_title}<span class=\"rt-pill{' closed' if is_closed else ''}\"><span class=\"dot\"></span>{_esc(phase)}</span></h1>",
        f'<div class="sub">{sub}</div>',
        f'<div class="verdict">{verdict}</div>',
        "</div>",
        '<div class="rt-warnbox"><b>纸面模拟，不是实盘：</b>不接券商、不发真实委托。先看“今天赚没赚、买了什么、谁在领先”，'
        '详细数据和规则都放在下方折叠区。'
        '<a href="validation.html" style="color:#991b1b;font-weight:800;text-decoration:underline;">查看策略验证与实盘闸门 →</a></div>',
        '<div class="rt-kpis">',
        _kpi("组合总权益", _money(equity), f"初始 {_money(initial)} · {n_accounts} 套独立账户", "rt-equity", "#0f766e"),
        _kpi("今日盈亏", _signed_money(day_pnl), f"{_pct(day_ret, 3)} · 开盘前 {_money(day_start)}", "rt-day-pnl", "#2563eb", _cls(day_pnl)),
        _kpi("累计盈亏", _signed_money(total_pnl), f"{_pct(total_ret, 3)} · 初始 {_money(initial)}", "rt-total-pnl", "#7c3aed", _cls(total_pnl)),
        _kpi("持仓市值", _money(totals.get("market_value")), f"{n_accounts} 套账户 · {n_positions} 个持仓标的", "rt-mv", "#d97706"),
        "</div>",
        '<div class="rt-quickline">'
        f'<span>可用现金 <b id="rt-cash">{_money(totals.get("cash"))}</b> <span class="rt-sub" id="rt-cash-sub">模拟账户可用资金</span></span>'
        f'<span>今日成交 <b id="rt-trades">{n_filled} / {n_orders}</b> 笔 <span class="rt-sub" id="rt-trades-sub">已成交 / 委托</span></span>'
        '</div>',
        '<div class="rt-tools">'
        '<a href="paper.html">📊 回日频模拟盘看全部策略 →</a>'
        '<a href="company_data.html">🏢 全市场 5500+ 公司资料库 →</a>'
        '<a href="ths_data.html">📰 同花顺研报 / 7×24 快讯（免费通道） →</a>'
        '</div>',
        '<div class="rt-sec" id="intraday">',
        "<h3>今日实时净值曲线 <span class=\"rt-live-dot\"></span><span style=\"font-size:11.5px;font-weight:600;color:#64748b;\" id=\"rt-live-status\">实时行情准备中…</span></h3>",
        f'<div class="desc">交易时段每 3 秒自动更新一次；图中越往上代表今天赚得越多。当前共 {n_accounts} 套账户合并计算。</div>',
        '<div class="chart-head rt-chart-head">'
        '<div class="rt-chart-meta">今日开盘前权益 <b id="rt-chart-open">' + _money(day_start) + '</b> · 今日高 <b id="rt-chart-high">' + _money(day_high) + '</b> · 今日低 <b id="rt-chart-low">' + _money(day_low) + '</b></div>'
        '<div><button type="button" class="rt-filter-btn" id="rt-refresh-btn">立即刷新行情</button></div>'
        '</div>',
        '<div class="rt-chart-wrap"><svg id="rt-chart" viewBox="0 0 760 240" preserveAspectRatio="xMidYMid meet">' + chart_html + '</svg></div>',
        '<div class="rt-chart-foot">'
        '<span>基准：<b id="rt-bench" class="' + bench_cls + '">' + _esc(bench_text) + '</b></span>'
        '<span>日内采样点：<b>' + str(len(chart_points)) + '</b> 个</span>'
        '<span>成交依据：<b>今日开盘价</b></span>'
        '</div>',
        "</div>",
        '<div class="rt-sec" id="positions">',
        f"<h3>现在我持有哪些股票（{n_accounts} 套账户合并）</h3>",
        '<div class="desc">每只股票一起展示各策略合计持有股数、成本和浮盈。价格每 3 秒更新；点任意一行可以看这只股票的实时详情。</div>',
        '<div class="rt-filter-row"><input class="rt-input" id="rt-pos-q" type="search" placeholder="输入股票名称或代码筛选…" autocomplete="off"></div>',
        _render_positions(aggregate),
        "</div>",
        '<div id="accounts">',
        f'<details class="rt-fold"><summary>🧭 按策略看 {n_accounts} 个账户：各自买了什么、每笔怎么操作</summary>'
        '<div class="rt-sec">'
        f'<h3>分账户持仓与操作记录（{n_accounts} 套）</h3>'
        '<div class="desc">左侧选一套策略，右侧就是它自己的持仓和每一笔模拟委托；想先看整体表现可以先不展开。</div>'
        + _render_account_workspace(state) +
        "</div></details></div>",
        '<div id="daily">',
        '<details class="rt-fold"><summary>🗓 每日结算记录：每个交易日收盘后留下多少</summary>'
        '<div class="rt-sec"><h3>每日结算记录</h3>'
        '<div class="desc">每个交易日收盘后记录开盘前权益、收盘权益和当日盈亏，用来积累真实的前向记录。</div>'
        + _render_daily_history(state) +
        "</div></details></div>",
        '<details class="rt-fold" id="rules"><summary>📚 规则、费用与运行方式（想认真核对再看）</summary>'
        '<div class="rt-sec">'
        "<h3>规则、数据与运行方式</h3>",
        '<div class="rt-grid2">',
        '<div class="rt-card"><h4>行情与刷新</h4><ul>'
        '<li>行情来自腾讯证券公开实时快照与五档盘口，逐笔成交来自东方财富公开分笔成交明细，同花顺分时来自同花顺公开分时接口；交易时段网页每 3 秒更新，休市自动降为 15 秒。同花顺研报与 7×24 快讯看 <a href="ths_data.html" style="color:#0f766e;font-weight:700;">同花顺免费数据页 →</a></li>'
        '<li>如果提示“实时行情未连接”，说明网络暂时访问不到行情接口；页面会保留最后快照，可点“立即刷新行情”。</li>'
        '<li>只做纸面成交：不连接券商、不发送真实委托、不需要资金账户。</li>'
        '</ul></div>',
        '<div class="rt-card"><h4>账户与成交口径</h4><ul>'
        '<li>每套策略初始 100 万虚拟资金，现金、持仓和盈亏独立核算、互不挪用。</li>'
        '<li>昨日收盘出信号，今日开盘价模拟成交；100 股整数手，A 股 T+1。</li>'
        '<li>涨停不买、跌停不卖、停牌跳过；费用按佣金万 2.5（最低 5 元）、卖出印花税万 5、过户费双边十万分之一、单边滑点万 5 计算。</li>'
        '</ul></div>',
        '<div class="rt-card"><h4>为什么和真实成交会有差别</h4><ul>'
        '<li>已接入公开五档盘口和分笔成交明细（Level-1 增强，约 3 秒刷新）；仍不含交易所 Level-2 全量逐笔委托、撤单和排队位置，因此限价单排队与秒级撮合仍只能用滑点近似。</li>'
        '<li>本页按真实成交价（不复权）展示，日频模拟盘使用前复权日线；分红送转期间两者会略有差异。</li>'
        '<li>结果仅用于验证流程和积累前向数据，不构成投资建议。</li>'
        '</ul></div>',
        '<div class="rt-card"><h4>自动运行方式</h4><ul>'
        '<li>本地长循环默认每 5 秒轮询、每 30 秒记录一次日内采样；定时任务在交易日开盘和收盘自动执行。</li>'
        '<li>分账户的“操作记录”同时列出成交和跳过的委托，以及跳过原因。</li>'
        '</ul></div>',
        "</div></div></details>",
        f'<div class="rt-footer-note">AlphaScope 盘中模拟实盘 · 页面生成 {_esc(now)} · 状态更新 {_esc(updated_at)} · '
        '虚拟资金纸面模拟，不接券商，不构成投资建议。</div>',
        "</div>",
        _render_modal(),
    ]

    html_doc = (
        "<!DOCTYPE html>\n<html lang=\"zh-CN\">\n<head>\n<meta charset=\"utf-8\" />\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />\n"
        f"<title>盘中模拟实盘 · AlphaScope</title>\n<style>{_CSS}{_RT_CSS}{_RT_SIMPLE_CSS}</style>\n</head>\n"
        "<body style=\"--sector-color:#0f766e;\">\n"
        + "".join(body)
        + "\n<!--AS_SEARCH-->\n"
        + _RT_JS.replace("__BOOT_JSON__", boot_json)
        + "\n</body>\n</html>"
    )
    try:
        manifest_path = Path(root) / "docs" / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        stocks = manifest.get("stocks") or []
        pool = build_pool_search(stocks)
        write_search_data_asset(Path(root) / "docs", pool)
        overlay = render_search_overlay(pool, "")
        html_doc = html_doc.replace("<!--AS_SEARCH-->", overlay, 1)
    except Exception:
        pass
    return html_doc