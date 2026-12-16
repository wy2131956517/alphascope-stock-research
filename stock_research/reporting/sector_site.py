"""板块视图渲染：生成 docs/sectors/index.html 板块总览与 docs/sectors/<id>.html 板块详情页。

设计要点：
1. 完全静态生成，不依赖门户里的 JS 逻辑，单独打开或从门户跳转都能正常显示。
2. 每个板块页 = 驱动指标 + 分析框架 + 估值方法 + 必看指标 + 风险 + 跟踪清单 + 成分股。
3. 所有数字均来自个股报告 JSON 与实时驱动行情，缺失一律显示「—」，不做任何填充。
"""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from ..sectors.engine import build_sector_snapshots
from ..sectors.news import fetch_sector_feed
from ..sectors.sensitivity import build_for_sector, load_models
from ..sectors.inputs import (
    build_peer_table,
    load_auto_sources,
    load_fundamentals,
    load_manual_inputs,
    load_peer_compare,
    manual_items,
    manual_value,
    missing_manual_count,
)

_CSS = """
*,*::before,*::after{box-sizing:border-box}
:root{
  --bg:#f6f8fb; --surface:#fff; --surface-2:#f8fafc; --line:#e5e9f0; --line-soft:#f1f4f9;
  --ink:#0f172a; --ink-2:#334155; --muted:#64748b; --muted-2:#94a3b8;
  --up:#dc2626; --up-soft:#fef2f2; --down:#059669; --down-soft:#ecfdf5;
  --brand:#2563eb; --brand-soft:#eff6ff;
  --radius:14px; --shadow:0 1px 2px rgba(15,23,42,.04),0 6px 20px rgba(15,23,42,.045);
}
@media (prefers-color-scheme: dark){
  :root{
    --bg:#0b1220; --surface:#111a2b; --surface-2:#0e1626; --line:#1e2a3f; --line-soft:#182234;
    --ink:#e8eef8; --ink-2:#c3cfe2; --muted:#8b9bb4; --muted-2:#6b7b93;
    --up:#f87171; --up-soft:#3b1618; --down:#34d399; --down-soft:#0f2f26;
    --brand:#60a5fa; --brand-soft:#13233d;
    --shadow:0 1px 2px rgba(0,0,0,.3),0 8px 26px rgba(0,0,0,.35);
  }
}
html{-webkit-text-size-adjust:100%}
body{
  margin:0; background:var(--bg); color:var(--ink);
  font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;
  font-size:14px; line-height:1.65; -webkit-font-smoothing:antialiased;
}
a{color:inherit;text-decoration:none}
.wrap{max-width:1260px;margin:0 auto;padding:20px 22px 60px}
.num{font-variant-numeric:tabular-nums;font-feature-settings:"tnum"}
.muted{color:var(--muted)}
.topbar{
  position:sticky;top:0;z-index:50;backdrop-filter:blur(12px);
  background:color-mix(in srgb,var(--bg) 86%,transparent);
  border-bottom:1px solid var(--line);
}
.topbar-in{max-width:1260px;margin:0 auto;padding:10px 22px 8px;display:flex;align-items:center;gap:16px;flex-wrap:wrap}
.brand{display:flex;align-items:center;gap:9px;font-weight:800;letter-spacing:-.01em}
.brand-mark{
  width:26px;height:26px;border-radius:8px;display:grid;place-items:center;color:#fff;font-size:13px;font-weight:800;
  background:linear-gradient(135deg,#2563eb,#7c3aed);
}
.back-btn{
  margin-left:auto;display:inline-flex;align-items:center;gap:6px;padding:6px 12px;border-radius:9px;
  border:1px solid var(--line);background:var(--surface);color:var(--ink-2);font-size:12.5px;font-weight:700;
}
.back-btn:hover{border-color:var(--brand);color:var(--brand)}
/* 统一功能导航：所有子页面共用，避免来回返回首页找入口 */
.subnav{border-top:1px solid var(--line-soft);background:color-mix(in srgb,var(--surface) 72%,transparent)}
.subnav-in{max-width:1260px;margin:0 auto;padding:7px 22px;display:flex;align-items:center;gap:12px;overflow-x:auto;scrollbar-width:none}
.subnav-in::-webkit-scrollbar{display:none}
.subnav-group{display:inline-flex;align-items:center;gap:2px;white-space:nowrap;flex:0 0 auto}
.subnav-k{font-size:10.5px;font-weight:800;color:var(--muted-2);margin-right:3px;letter-spacing:.04em}
.subnav a{display:inline-block;font-size:12px;font-weight:700;color:var(--muted);padding:4px 8px;border-radius:7px;line-height:1.4;transition:all .12s}
.subnav a:hover{background:var(--surface-2);color:var(--ink)}
.subnav a.on{background:var(--brand-soft);color:var(--brand);font-weight:800}
.subnav-sep{width:1px;height:14px;background:var(--line);flex:0 0 auto}
@media(max-width:760px){.topbar-in{padding:9px 14px 7px}.subnav-in{padding:6px 14px;gap:8px}}

/* 详情页 Hero */
.hero{
  position:relative;overflow:hidden;border-radius:18px;padding:26px 28px;margin-top:16px;
  background:var(--surface);border:1px solid var(--line);box-shadow:var(--shadow);
}
.hero::before{content:"";position:absolute;inset:0 0 auto 0;height:5px;background:var(--sector-color,#2563eb)}
.hero-top{display:flex;align-items:flex-start;gap:14px;flex-wrap:wrap}
.hero-title{font-size:26px;font-weight:800;letter-spacing:-.02em;margin:0}
.hero-tag{font-size:13.5px;color:var(--muted);margin-top:6px;max-width:760px}
.pill{
  display:inline-flex;align-items:center;gap:5px;padding:3px 10px;border-radius:999px;
  font-size:11.5px;font-weight:800;white-space:nowrap;
}
.pill-strong{background:var(--up-soft);color:var(--up)}
.pill-good{background:var(--brand-soft);color:var(--brand)}
.pill-neutral{background:var(--surface-2);color:var(--ink-2);border:1px solid var(--line)}
.pill-weak{background:#fffbeb;color:#b45309}
.pill-bad{background:var(--down-soft);color:var(--down)}
@media (prefers-color-scheme: dark){.pill-weak{background:#2c2312;color:#fbbf24}}

.stat-row{display:grid;grid-template-columns:repeat(6,1fr);gap:10px;margin-top:20px}
.stat{background:var(--surface-2);border:1px solid var(--line-soft);border-radius:12px;padding:11px 13px}
.stat-k{font-size:11.5px;color:var(--muted);font-weight:600}
.stat-v{font-size:19px;font-weight:800;line-height:1.3;margin-top:2px}

/* 通用区块 */
.sec{margin-top:22px}
.sec-head{display:flex;align-items:center;gap:9px;margin-bottom:11px}
.sec-dot{width:4px;height:16px;border-radius:2px;background:var(--sector-color,#2563eb)}
.sec-title{font-size:15.5px;font-weight:800;letter-spacing:-.01em;margin:0}
.sec-note{font-size:12px;color:var(--muted);margin-left:auto}
.card{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);padding:18px 20px;box-shadow:var(--shadow)}

/* 驱动指标 */
.driver-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(258px,1fr));gap:12px}
.driver{
  background:var(--surface);border:1px solid var(--line);border-radius:13px;padding:15px 16px;box-shadow:var(--shadow);
  display:flex;flex-direction:column;gap:7px;
}
.driver-head{display:flex;align-items:baseline;justify-content:space-between;gap:8px}
.driver-name{font-size:13px;font-weight:800}
.driver-unit{font-size:11px;color:var(--muted-2)}
.driver-val{display:flex;align-items:baseline;gap:9px}
.driver-price{font-size:23px;font-weight:800;letter-spacing:-.02em}
.driver-chg{font-size:13px;font-weight:800}
.chg-up{color:var(--up)}
.chg-down{color:var(--down)}
.chg-flat{color:var(--muted)}
.driver-why{font-size:12px;color:var(--ink-2);line-height:1.6}
.driver-anchor{font-size:11.5px;color:var(--muted);border-top:1px dashed var(--line);padding-top:7px;line-height:1.55}
.driver-na{
  background:var(--surface-2);border-style:dashed;box-shadow:none;
}
.na-badge{font-size:11px;font-weight:800;color:var(--muted);background:var(--surface);border:1px solid var(--line);border-radius:5px;padding:1px 6px}

/* 分析框架 */
.step-list{display:flex;flex-direction:column;gap:11px}
.step{display:flex;gap:12px}
.step-no{
  flex:0 0 26px;height:26px;border-radius:8px;display:grid;place-items:center;
  font-size:12.5px;font-weight:800;color:#fff;background:var(--sector-color,#2563eb);
}
.step-body{min-width:0}
.step-t{font-size:13.5px;font-weight:800}
.step-d{font-size:12.5px;color:var(--ink-2);margin-top:2px;line-height:1.7}

/* 列表型内容 */
.chip-list{display:flex;flex-wrap:wrap;gap:7px}
.chip{
  display:inline-flex;padding:4px 10px;border-radius:8px;font-size:12px;font-weight:700;
  background:var(--surface-2);border:1px solid var(--line);color:var(--ink-2);
}
.chip-good{background:var(--brand-soft);border-color:transparent;color:var(--brand)}
.chip-warn{background:#fffbeb;border-color:transparent;color:#b45309}
.chip-ok{background:#ecfdf5;border-color:transparent;color:#047857}
.macro-row{display:grid;grid-template-columns:repeat(6,1fr);gap:10px}
.mchip{background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.up{color:#dc2626}
.down{color:#16a34a}
.sub{font-size:11px;color:var(--muted);margin-top:2px}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:7px;vertical-align:1px;}
.bar-row{display:grid;grid-template-columns:110px 1fr 62px;align-items:center;gap:10px;padding:5px 0;font-size:12.5px;}
.bar-k{color:var(--ink-2);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.bar-track{background:var(--surface-2);border-radius:6px;height:10px;overflow:hidden;}
.bar-fill{display:block;height:100%;background:linear-gradient(90deg,#38bdf8,#2563eb);border-radius:6px;}
.bar-v{text-align:right;color:var(--ink-2);font-weight:700;}
.mchip .mk{font-size:11.5px;color:var(--muted);margin-bottom:6px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.mchip .mv{font-size:22px;font-weight:800;letter-spacing:-.02em;line-height:1.1}
.mchip .mu{font-size:11px;font-weight:600;color:var(--muted);margin-left:3px}
.mchip .md{font-size:10.5px;color:var(--muted);margin-top:4px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
@media (max-width:900px){.macro-row{grid-template-columns:repeat(3,1fr)}}
@media (prefers-color-scheme: dark){.chip-warn{background:#2c2312;color:#fbbf24}}
@media (prefers-color-scheme: dark){.chip-ok{background:#12281f;color:#34d399}}
.bullet{display:flex;flex-direction:column;gap:9px}
.bullet-item{display:flex;gap:9px;font-size:12.5px;color:var(--ink-2);line-height:1.7}
.bullet-mark{flex:0 0 auto;font-weight:800;color:var(--sector-color,#2563eb)}
.cols-2{display:grid;grid-template-columns:1fr 1fr;gap:14px}

/* 成分股表 */
.tbl-wrap{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);overflow:hidden;box-shadow:var(--shadow)}
table{width:100%;border-collapse:collapse;font-size:12.5px}
thead th{
  background:var(--surface-2);color:var(--muted);font-weight:700;font-size:11.5px;
  padding:10px 12px;text-align:left;white-space:nowrap;border-bottom:1px solid var(--line);
}
tbody td{padding:10px 12px;border-bottom:1px solid var(--line-soft);white-space:nowrap}
tbody tr:last-child td{border-bottom:none}
tbody tr:hover{background:var(--surface-2)}
.stock-name{font-weight:800}
.stock-code{font-size:11px;color:var(--muted);margin-left:5px}
.score-cell{display:flex;align-items:center;gap:8px}
.score-bar{width:44px;height:5px;border-radius:99px;background:var(--line);overflow:hidden}
.score-fill{height:100%;border-radius:99px;background:var(--brand)}
.go{color:var(--brand);font-weight:800;font-size:12px}

/* 总览卡片 */
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(292px,1fr));gap:14px}
.scard{
  position:relative;overflow:hidden;background:var(--surface);border:1px solid var(--line);border-radius:16px;
  padding:18px 19px 16px;box-shadow:var(--shadow);transition:transform .14s,border-color .14s;
  display:flex;flex-direction:column;gap:11px;
}
.scard:hover{transform:translateY(-2px);border-color:var(--sector-color,#2563eb)}
.scard::before{content:"";position:absolute;left:0;top:0;bottom:0;width:4px;background:var(--sector-color,#2563eb)}
.scard-top{display:flex;align-items:flex-start;justify-content:space-between;gap:10px}
.scard-name{font-size:16.5px;font-weight:800;letter-spacing:-.01em}
.scard-tag{font-size:11.5px;color:var(--muted);margin-top:3px;line-height:1.55}
.scard-stats{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;background:var(--surface-2);border:1px solid var(--line-soft);border-radius:11px;padding:10px 12px}
.sk{font-size:11px;color:var(--muted)}
.sv{font-size:14px;font-weight:800;margin-top:1px}
.scard-drivers{display:flex;flex-wrap:wrap;gap:6px}
.dmini{display:inline-flex;align-items:center;gap:4px;font-size:11.5px;font-weight:700;background:var(--surface-2);border:1px solid var(--line-soft);border-radius:7px;padding:3px 7px}
.scard-foot{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-top:auto;padding-top:3px}
.cta{font-size:12px;font-weight:800;color:var(--brand)}
.empty{padding:46px 20px;text-align:center;color:var(--muted);background:var(--surface);border:1px dashed var(--line);border-radius:var(--radius)}
.footer{margin-top:26px;font-size:11.5px;color:var(--muted-2);line-height:1.8}
@media (max-width:1000px){
  .stat-row{grid-template-columns:repeat(3,1fr)}
  .cols-2{grid-template-columns:1fr}
}
@media (max-width:640px){
  .wrap{padding:14px 13px 40px}
  .stat-row{grid-template-columns:repeat(2,1fr)}
  .hero{padding:20px 18px}
  .hero-title{font-size:22px}
  thead th:nth-child(n+6),tbody td:nth-child(n+6){display:none}
}

/* 资讯流 */
.feed-item{display:flex;flex-direction:column;gap:3px;padding:10px 0;border-bottom:1px dashed var(--line-soft)}
.feed-item:last-child{border-bottom:none;padding-bottom:0}
.feed-item:first-child{padding-top:0}
.feed-title{font-size:12.8px;font-weight:700;color:var(--ink);line-height:1.6}
.feed-title:hover{color:var(--brand)}
.feed-meta{font-size:11px;color:var(--muted-2);display:flex;gap:8px;flex-wrap:wrap}
.tag-mini{background:var(--surface-2);border:1px solid var(--line-soft);border-radius:5px;padding:0 5px;font-size:10.5px;font-weight:700;color:var(--muted)}

/* 敏感性表 */
.sens{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);box-shadow:var(--shadow);margin-bottom:12px;overflow:hidden}
.sens-head{padding:14px 18px;border-bottom:1px solid var(--line-soft);display:flex;align-items:baseline;gap:10px;flex-wrap:wrap}
.sens-name{font-size:14.5px;font-weight:800}
.sens-sub{font-size:11.5px;color:var(--muted)}
.sens-body{padding:12px 18px 16px}
.sens-table{width:100%;border-collapse:collapse;font-size:12px}
.sens-table th{background:transparent;color:var(--muted);font-size:11px;font-weight:700;padding:7px 8px;border-bottom:1px solid var(--line);text-align:right}
.sens-table th:first-child{text-align:left}
.sens-table td{padding:6px 8px;border-bottom:1px solid var(--line-soft);text-align:right;white-space:nowrap}
.sens-table td:first-child{text-align:left;font-weight:700}
.sens-table tr.is-current{background:var(--brand-soft)}
.sens-table tr.is-current td{font-weight:800;color:var(--brand)}
.be-row{display:flex;flex-wrap:wrap;gap:7px;margin-top:11px}
.be-chip{display:inline-flex;flex-direction:column;gap:1px;padding:6px 10px;border-radius:9px;background:var(--surface-2);border:1px solid var(--line)}
.be-k{font-size:10.5px;color:var(--muted)}
.be-v{font-size:13.5px;font-weight:800}
.assume{margin-top:10px;font-size:11px;color:var(--muted-2);line-height:1.7}
.ah-sub{font-size:10.5px;color:var(--muted-2);font-weight:700;margin-top:1px}
/* 全站可读性增强：长说明默认折叠，突出数据与操作 */
.clarity-fold{max-height:5.4em;overflow:hidden;position:relative;transition:max-height .18s ease;line-height:1.75;-webkit-mask-image:linear-gradient(#000 58%,transparent);mask-image:linear-gradient(#000 58%,transparent)}
.clarity-fold.cl-open{max-height:none;-webkit-mask-image:none;mask-image:none}
.clarity-more{display:inline-flex;align-items:center;gap:4px;margin:5px 0 2px;border:1px solid var(--line);background:var(--surface);color:var(--muted);border-radius:999px;padding:3px 11px;font-size:11.5px;font-weight:700;font-family:inherit;cursor:pointer;line-height:1.5}
.clarity-more:hover{color:var(--brand);border-color:var(--brand)}
.clarity-top{position:fixed;right:18px;bottom:18px;z-index:80;width:36px;height:36px;border-radius:50%;border:1px solid var(--line);background:var(--surface);color:var(--ink-2);box-shadow:var(--shadow);cursor:pointer;font-size:15px;display:none;align-items:center;justify-content:center}
.clarity-top.show{display:flex}
@media(max-width:640px){.clarity-fold{max-height:6.4em}}
details.cp-foldbox{margin:8px 0 4px;border:1px solid #dbeafe;border-radius:12px;background:#fbfdff;}
details.cp-foldbox>summary{cursor:pointer;padding:10px 12px;font-size:13px;font-weight:800;color:#0f172a;list-style:none;display:flex;align-items:center;gap:7px;}
details.cp-foldbox>summary::-webkit-details-marker{display:none;}
details.cp-foldbox>summary:before{content:'▸';color:#0f766e;font-weight:900;display:inline-block;width:10px;}
details.cp-foldbox[open]>summary:before{content:'▾';}
details.cp-foldbox>.foldbody{padding:0 12px 12px;}
"""


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""))


def _fmt(val: Any, digits: int = 2, suffix: str = "") -> str:
    if val is None or val == "":
        return "—"
    try:
        num = float(val)
    except (TypeError, ValueError):
        return _esc(val)
    return f"{num:.{digits}f}{suffix}"


def _chg_class(val: Any) -> str:
    try:
        num = float(val)
    except (TypeError, ValueError):
        return "chg-flat"
    if num > 0:
        return "chg-up"
    if num < 0:
        return "chg-down"
    return "chg-flat"


def _chg_text(val: Any) -> str:
    if val is None:
        return "—"
    try:
        num = float(val)
    except (TypeError, ValueError):
        return "—"
    return f"{num:+.2f}%"


_GRADE_CLASS = {
    "strong": "pill-strong",
    "good": "pill-good",
    "neutral": "pill-neutral",
    "weak": "pill-weak",
    "bad": "pill-bad",
}


def _render_drivers(drivers: List[Dict[str, Any]]) -> str:
    if not drivers:
        return '<div class="empty">该板块暂未配置自动驱动指标，可在 sectors/sector_dossiers.yaml 中补充。</div>'
    cards = []
    for drv in drivers:
        name = _esc(drv.get("display_name") or drv.get("label") or "未命名指标")
        unit = _esc(drv.get("unit") or "")
        why = _esc(drv.get("why") or "")
        anchor = _esc(drv.get("anchor") or "")
        if not drv.get("has_data"):
            cards.append(
                f"""<div class="driver driver-na">
  <div class="driver-head"><span class="driver-name">{name}</span><span class="na-badge">人工跟踪</span></div>
  <div class="driver-why">{why}</div>
  {f'<div class="driver-anchor">{anchor}</div>' if anchor else ''}
</div>"""
            )
            continue
        chg = drv.get("change_pct")
        chg5 = drv.get("change_5d_pct")
        extra = (
            f'<span class="driver-chg {_chg_class(chg5)}" style="font-size:11.5px;">5日 {_chg_text(chg5)}</span>'
            if chg5 is not None
            else ""
        )
        cards.append(
            f"""<div class="driver">
  <div class="driver-head"><span class="driver-name">{name}</span><span class="driver-unit">{unit}</span></div>
  <div class="driver-val">
    <span class="driver-price num">{_fmt(drv.get('last'), 2)}</span>
    <span class="driver-chg {_chg_class(chg)}">{_chg_text(chg)}</span>
    {extra}
  </div>
  <div class="driver-why">{why}</div>
  {f'<div class="driver-anchor">参考锚：{anchor}</div>' if anchor else ''}
</div>"""
        )
    return f'<div class="driver-grid">{"".join(cards)}</div>'


def _render_playbook(playbook: List[Dict[str, Any]]) -> str:
    if not playbook:
        return '<div class="empty">该板块尚未建立分析框架。</div>'
    items = []
    for idx, step in enumerate(playbook, 1):
        items.append(
            f"""<div class="step">
  <div class="step-no">{idx}</div>
  <div class="step-body">
    <div class="step-t">{_esc(step.get('title') or f'第{idx}步')}</div>
    <div class="step-d">{_esc(step.get('detail') or '')}</div>
  </div>
</div>"""
        )
    return f'<div class="card"><div class="step-list">{"".join(items)}</div></div>'


def _render_valuation(val: Dict[str, Any]) -> str:
    if not val:
        return ""
    primary = "".join(f'<span class="chip chip-good">{_esc(x)}</span>' for x in (val.get("primary") or []))
    avoid = "".join(f'<span class="chip chip-warn">{_esc(x)}</span>' for x in (val.get("avoid") or []))
    note = _esc(val.get("note") or "")
    body = []
    if primary:
        body.append(f'<div style="margin-bottom:8px;"><span class="muted" style="font-size:12px;font-weight:700;margin-right:8px;">适用</span>{primary}</div>')
    if avoid:
        body.append(f'<div style="margin-bottom:10px;"><span class="muted" style="font-size:12px;font-weight:700;margin-right:8px;">慎用</span>{avoid}</div>')
    if note:
        body.append(f'<div style="font-size:12.5px;color:var(--ink-2);line-height:1.75;">{note}</div>')
    return '<div class="card">' + "".join(body) + "</div>"


def _render_bullets(items: List[str], mark: str = "·") -> str:
    if not items:
        return '<div class="empty">暂无内容</div>'
    rows = "".join(
        f'<div class="bullet-item"><span class="bullet-mark">{_esc(mark)}</span><span>{_esc(x)}</span></div>' for x in items
    )
    return f'<div class="card"><div class="bullet">{rows}</div></div>'


def _render_events(events: List[Dict[str, Any]]) -> str:
    if not events:
        return '<div class="card"><div class="muted" style="font-size:12.5px;">当前板块内未检测到质押、解禁、减持等事件预警。</div></div>'
    rows = []
    for ev in events:
        stocks = "、".join(ev.get("stocks") or [])
        rows.append(
            f"""<div class="bullet-item">
  <span class="bullet-mark" style="color:#b45309;">{int(ev.get('count') or 0)}</span>
  <span><strong>{_esc(ev.get('alert'))}</strong>
  <span class="muted" style="font-size:11.5px;">（{_esc(stocks)}）</span></span>
</div>"""
        )
    return f'<div class="card"><div class="bullet">{"".join(rows)}</div></div>'


def _render_members(members: List[Dict[str, Any]]) -> str:
    if not members:
        return '<div class="empty">该板块暂无已生成研报的标的。</div>'
    rows = []
    for idx, stk in enumerate(members, 1):
        score = float(stk.get("overall_score") or 0)
        rating = str(stk.get("rating") or "")
        rating_cls = "pill-strong" if rating in ("强烈推荐", "建议买入") else (
            "pill-good" if rating == "逢低关注" else ("pill-neutral" if rating == "中性观望" else "pill-bad")
        )
        ah_sub_pe = f'<div class="ah-sub">A+H {stk["pe_ttm_ah"]:.1f}</div>' if stk.get("pe_ttm_ah") else ""
        ah_sub_pb = f'<div class="ah-sub">A+H {stk["pb_ah"]:.2f}</div>' if stk.get("pb_ah") else ""
        prem = stk.get("ah_premium_pct")
        rows.append(
            f"""<tr>
  <td class="num muted">{idx}</td>
  <td><span class="stock-name">{_esc(stk.get('name'))}</span><span class="stock-code num">{_esc(stk.get('symbol'))} · {_esc(stk.get('market'))}</span></td>
  <td class="num">{_fmt(stk.get('price'), 2)}</td>
  <td class="num {_chg_class(stk.get('change_pct'))}">{_chg_text(stk.get('change_pct'))}</td>
  <td><div class="score-cell"><span class="num" style="font-weight:800;">{score:.1f}</span><span class="score-bar"><span class="score-fill" style="width:{max(0, min(100, score))}%;"></span></span></div></td>
  <td><span class="pill {rating_cls}">{_esc(rating)}</span></td>
  <td class="num">{_fmt(stk.get('pe_ttm'), 1)}{ah_sub_pe}</td>
  <td class="num">{_fmt(stk.get('pb'), 2)}{ah_sub_pb}</td>
  <td class="num {_chg_class(stk.get('upside_pct'))}">{_fmt(stk.get('upside_pct'), 1, '%')}</td>
  <td class="num">{_fmt(stk.get('tech_score'), 1)}</td>
  <td class="num">{_fmt(stk.get('dividend_yield_pct'), 2, '%')}</td>
  <td class="num {_chg_class(prem)}">{_fmt(prem, 1, '%')}</td>
  <td class="muted" style="max-width:260px;white-space:normal;font-size:11.5px;">{_esc(stk.get('action_label') or stk.get('st_signal') or '')}</td>
  <td><a class="go" href="../{_esc(stk.get('report_href') or '')}">研报 ›</a></td>
</tr>"""
        )
    return f"""<div class="tbl-wrap"><table>
<thead><tr>
  <th>#</th><th>标的</th><th>现价</th><th>涨跌</th><th>综合分</th><th>评级</th>
  <th>PE</th><th>PB</th><th>估值空间</th><th>技术分</th><th>股息率</th><th>A/H溢价</th><th>操作建议</th><th></th>
</tr></thead>
<tbody>{''.join(rows)}</tbody>
</table></div>"""


def _page(title: str, body: str, sector_color: str = "#2563eb") -> str:
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{_esc(title)}</title>
<style>{_CSS}</style>
</head>
<body style="--sector-color:{sector_color};">
{body}
<footer class="wrap" style="padding-top:0;">
  <div class="footer">
    本页由本地量化引擎静态生成，驱动指标来自新浪财经外盘合约实时报价，个股数据来自已生成的研报快照。<br />
    板块研究框架为规则化知识沉淀，不构成投资建议；如指标显示「人工跟踪」，说明该变量暂无自动数据源，需人工核对。
  </div>
</footer>
<script>
(function(){{
  function enhance(){{
    var sels=['.cp-lead','.cp-warn','.cp-lim','.cp-note','.cp-calc .hint','.st-lead','.st-note','.st-lim','.op-lead','.op-warn','.op-sub','.op-note','.op-lim','.hz-lead','.hz-warn','.hz-note','.hz-lim','.st-gap','.lhb-warnbox','.hs-lead','.hs-warn','.cp-box>.cp-sub'];
    sels.forEach(function(sel){{
      document.querySelectorAll(sel).forEach(function(el){{
        if(el.dataset.clFold || el.closest('details')) return;
        var txt=(el.textContent||'').replace(/\\s+/g,' ').trim();
        if(txt.length < 190) return;
        // 只折叠纯说明文字块，不含表格/按钮/输入控件
        if(el.querySelector('table,button,input,select,canvas,svg')) return;
        el.dataset.clFold='1';
        el.classList.add('clarity-fold');
        var btn=document.createElement('button');
        btn.type='button'; btn.className='clarity-more'; btn.textContent='展开全文 ↓';
        btn.addEventListener('click', function(){{
          var open=el.classList.toggle('cl-open');
          btn.textContent=open?'收起 ↑':'展开全文 ↓';
        }});
        el.parentNode.insertBefore(btn, el.nextSibling);
      }});
    }});
    var top=document.createElement('button');
    top.type='button'; top.className='clarity-top'; top.title='回到顶部'; top.innerHTML='↑';
    top.addEventListener('click', function(){{ window.scrollTo({{top:0,behavior:'smooth'}}); }});
    document.body.appendChild(top);
    window.addEventListener('scroll', function(){{ top.classList.toggle('show', window.scrollY>600); }}, {{passive:true}});
  }}
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded', enhance); else enhance();
}})();
</script>
<!--AS_SEARCH-->
</body>
</html>"""


_NAV_GROUPS = [
    ("选股", [("screener.html", "条件筛选", "screener"), ("valuation_map.html", "质量估值", "valuation_map"), ("strategies.html", "选股策略库", "strategies"), ("horizons.html", "三视角评分", "horizons"), ("pk.html", "多股PK", "pk")]),
    ("单股", [("stock_opt.html", "策略回测", "stock_opt"), ("stock_calc.html", "建仓做T", "stock_calc")]),
    ("组合", [("paper.html", "模拟盘", "paper"), ("capital.html", "3000万方案", "capital"), ("portfolio.html", "组合风险", "portfolio"), ("lhb.html", "龙虎榜", "lhb")]),
    ("研究", [("optimizer.html", "因子验证", "optimizer"), ("history.html", "历史复盘", "history"), ("sectors/index.html", "板块研究", "sectors"), ("index.html", "工作台", "index")]),
]


def _nav_key(subtitle: str) -> str:
    s = subtitle or ""
    if "单股策略" in s:
        return "stock_opt"
    if "单股建仓" in s or "单股计算" in s:
        return "stock_calc"
    if "3000" in s or "大资金建仓" in s:
        return "capital"
    if "龙虎榜" in s:
        return "lhb"
    if "模拟盘" in s:
        return "paper"
    if "历史复盘" in s:
        return "history"
    if "三视角" in s:
        return "horizons"
    if "多股" in s or "PK" in s:
        return "pk"
    if "质量" in s and "估值" in s:
        return "valuation_map"
    if "筛选器" in s:
        return "screener"
    if "组合风险" in s:
        return "portfolio"
    if "策略优化" in s or "因子验证" in s or "因子有效性" in s:
        return "optimizer"
    if "策略实验室" in s or "选股策略" in s:
        return "strategies"
    if "板块" in s:
        return "sectors"
    return ""


def _header(back_href: str, back_text: str, subtitle: str) -> str:
    prefix = "../" if back_href.startswith("../") else ""
    key = _nav_key(subtitle)
    groups = []
    for gi, (label, items) in enumerate(_NAV_GROUPS):
        link_parts = []
        for href, text, k in items:
            cls = ' class="on"' if k == key else ""
            link_parts.append(f'<a href="{prefix}{href}"{cls}>{text}</a>')
        links = "".join(link_parts)
        groups.append(f'<span class="subnav-group"><span class="subnav-k">{_esc(label)}</span>{links}</span>')
        if gi < len(_NAV_GROUPS) - 1:
            groups.append('<span class="subnav-sep"></span>')
    subnav = '<nav class="subnav" aria-label="功能导航"><div class="subnav-in">' + "".join(groups) + "</div></nav>"
    return f"""<header class="topbar">
  <div class="topbar-in">
    <div class="brand"><a href="{_esc(back_href)}" style="display:flex;align-items:center;gap:9px;"><span class="brand-mark">A</span>AlphaScope</a></div>
    <span class="muted" style="font-size:12.5px;font-weight:700;">{_esc(subtitle)}</span>
    <a class="back-btn" href="{_esc(back_href)}">← {_esc(back_text)}</a>
    <button class="gs-open-btn" type="button" onclick="window.openStockSearch&&window.openStockSearch()" title="全市场搜索：池内直达研报，池外任意 A/港/美股现场诊股（Ctrl/⌘+K）">🔎 搜全市场</button>
  </div>
  {subnav}
</header>"""


def _render_feed(feed: Dict[str, Any]) -> str:
    """渲染行业研报与财经新闻（外链，新窗口打开）。"""
    reports = (feed or {}).get("reports") or []
    news = (feed or {}).get("news") or []
    if not reports and not news:
        return ""

    def _block(items: List[Dict[str, Any]], empty_text: str) -> str:
        if not items:
            return f'<div class="muted" style="font-size:12.5px;">{empty_text}</div>'
        rows = []
        for it in items:
            rows.append(
                f"""<div class="feed-item">
  <a class="feed-title" href="{_esc(it.get('url'))}" target="_blank" rel="noopener">{_esc(it.get('title'))}</a>
  <div class="feed-meta"><span class="tag-mini">{_esc(it.get('source') or '—')}</span><span>{_esc(it.get('date') or '')}</span></div>
</div>"""
            )
        return "".join(rows)

    return f"""<div class="cols-2">
  <div class="card">
    <div style="font-size:12.5px;font-weight:800;margin-bottom:4px;">行业研报</div>
    {_block(reports, '近 30 天无匹配研报')}
  </div>
  <div class="card">
    <div style="font-size:12.5px;font-weight:800;margin-bottom:4px;">财经与产业新闻</div>
    {_block(news, '暂无匹配新闻')}
  </div>
</div>"""


def _render_sensitivity(items: List[Dict[str, Any]]) -> str:
    """渲染商品价格敏感性表：各情景下的净利、PE、分红与股息率。"""
    if not items:
        return ""
    blocks = []
    for it in items:
        rows = []
        for row in it.get("rows") or []:
            cls = ' class="is-current"' if row.get("is_current") else ""
            pe = row.get("pe")
            div = row.get("dividend_yi")
            dy = row.get("dividend_yield_pct")
            rows.append(
                f"""<tr{cls}>
  <td class="num">{row.get('price'):.2f}</td>
  <td class="num">{row.get('profit_yi'):.0f}</td>
  <td class="num">{('%.1f' % pe) if pe else '亏损'}</td>
  <td class="num">{('%.0f' % div) if div is not None else '—'}</td>
  <td class="num">{('%.2f%%' % dy) if dy is not None else '—'}</td>
</tr>"""
            )
        chips = "".join(
            f"""<div class="be-chip"><span class="be-k">{_esc(be.get('label'))}</span>
<span class="be-v num">{_fmt(be.get('price'), 2)} {_esc(it.get('unit'))}</span>
<span class="be-k">{_esc(be.get('detail'))}</span></div>"""
            for be in (it.get("breakevens") or [])
        )
        assumptions = "".join(f"· {_esc(a)}<br />" for a in (it.get("assumptions") or []))
        blocks.append(
            f"""<div class="sens">
  <div class="sens-head">
    <span class="sens-name">{_esc(it.get('name'))}</span>
    <span class="sens-sub">{_esc(it.get('symbol'))} · {_esc(it.get('market'))}股 · 总市值 {_fmt(it.get('market_cap_yi'), 0)} 亿 · 当期净利 {_fmt(it.get('net_profit_yi'), 0)} 亿</span>
  </div>
  <div class="sens-body">
    <table class="sens-table">
      <thead><tr><th>{_esc(it.get('label'))}（{_esc(it.get('unit'))}）</th><th>净利(亿)</th><th>PE</th><th>分红(亿)</th><th>股息率</th></tr></thead>
      <tbody>{''.join(rows)}</tbody>
    </table>
    <div class="be-row">{chips}</div>
    <div class="assume">{assumptions}</div>
  </div>
</div>"""
        )
    return "".join(blocks)


def _render_peers(peers: Dict[str, Any]) -> str:
    """渲染同业对比表：自动字段与人工录入字段在同一行但严格分列。"""
    rows_in = peers.get("rows") or []
    if not rows_in and not peers.get("external"):
        return ""
    metric_labels = peers.get("metric_labels") or []
    head = (
        "<th>公司</th><th>总市值(亿)</th><th>当期净利(亿)</th><th>PE</th><th>股息率</th>"
        + "".join(
            f"<th>{_esc(m.get('label') or '')}<br /><span style=\"font-weight:400;color:var(--muted);\">{_esc(m.get('unit') or '')}</span></th>"
            for m in metric_labels
        )
    )
    body = []
    for row in rows_in:
        cells = []
        for mk in row.get("metrics") or []:
            if mk.get("has_value"):
                cells.append(
                    f'<td class="num">{_fmt(mk.get("value"), 2)}'
                    + (f'<br /><span style="font-size:10.5px;color:var(--muted);font-weight:400;">{_esc(mk.get("as_of"))}</span>' if mk.get("as_of") else "")
                    + "</td>"
                )
            else:
                cells.append('<td><span class="chip chip-warn">待录入</span></td>')
        name_cell = f'<a href="../{_esc(row.get("href"))}">{_esc(row.get("name"))}</a>' if row.get("href") else _esc(row.get("name"))
        if not row.get("in_pool"):
            name_cell += ' <span class="muted" style="font-size:11px;">未在自选池</span>'
        body.append(
            f"""<tr>
  <td>{name_cell}</td>
  <td class="num">{_fmt(row.get('market_cap_yi'), 0) if row.get('market_cap_yi') else '—'}</td>
  <td class="num">{_fmt(row.get('net_profit_yi'), 0) if row.get('net_profit_yi') else '—'}</td>
  <td class="num">{_fmt(row.get('pe_ttm'), 1) if row.get('pe_ttm') else '—'}</td>
  <td class="num">{(_fmt(row.get('dividend_yield_pct'), 2) + '%') if row.get('dividend_yield_pct') else '—'}</td>
  {''.join(cells)}
</tr>"""
        )
    ext_rows = []
    for ext in peers.get("external") or []:
        ext_rows.append(
            f"""<tr>
  <td>{_esc(ext.get('name'))} <span class="muted" style="font-size:11px;">（海外/未覆盖）</span></td>
  <td class="num">—</td><td class="num">—</td><td class="num">—</td><td class="num">—</td>
  {''.join('<td><span class="chip chip-warn">待录入</span></td>' for _ in metric_labels)}
</tr>"""
        )
    hints = []
    for row in rows_in:
        for mk in row.get("metrics") or []:
            if not mk.get("has_value") and mk.get("source_hint"):
                hints.append(f"{row.get('name')}·{mk.get('label')}：{mk.get('source_hint')}")
    for ext in peers.get("external") or []:
        if ext.get("note"):
            hints.append(f"{ext.get('name')}：{ext.get('note')}")
    hint_html = ""
    if hints:
        hint_html = '<div class="assume" style="margin-top:10px;">' + "".join(f"· {_esc(h)}<br />" for h in hints) + "</div>"
    note = _esc(peers.get("note") or "")
    return f"""<div class="card">
  <table class="sens-table">
    <thead><tr>{head}</tr></thead>
    <tbody>{''.join(body)}{''.join(ext_rows)}</tbody>
  </table>
  <div class="assume" style="margin-top:10px;">· 市值/净利/PE/股息率取自本系统最新研报，随构建刷新；「待录入」项为需外部口径的行业指标，不填则不显示数值</div>
  {f'<div class="assume" style="margin-top:6px;color:var(--muted);">· {note}</div>' if note else ''}
  {hint_html}
</div>"""


def _render_manual(items: List[Dict[str, Any]]) -> str:
    """渲染人工录入清单：未录入的显示取数指引，不留空也不猜数。"""
    if not items:
        return ""
    rows = []
    for it in items:
        if it.get("has_value"):
            val = f'<span class="num" style="font-weight:800;">{_fmt(it.get("value_num"), 2)}</span>'
            if it.get("from_auto"):
                val += ' <span class="chip chip-ok" style="font-size:10px;">自动</span>'
            meta = " · ".join(x for x in [str(it.get("as_of") or ""), str(it.get("source") or "")] if x)
            meta_html = f'<div style="font-size:11px;color:var(--muted);margin-top:2px;">{_esc(meta)}</div>' if meta else ""
        else:
            val = '<span class="chip chip-warn">待录入</span>'
            meta_html = f'<div style="font-size:11px;color:var(--muted);margin-top:2px;">取数：{_esc(it.get("source_hint") or "—")}</div>'
        rows.append(
            f"""<tr>
  <td>{_esc(it.get('label'))}</td>
  <td class="num" style="color:var(--muted);">{_esc(it.get('unit') or '')}</td>
  <td>{val}{meta_html}</td>
</tr>"""
        )
    return f"""<div class="card">
  <table class="sens-table">
    <thead><tr><th>指标</th><th>单位</th><th>数值 / 状态</th></tr></thead>
    <tbody>{''.join(rows)}</tbody>
  </table>
  <div class="assume" style="margin-top:10px;">· 标「自动」的指标由公开源抓取（CCTD 现货 / 东方财富宏观），抓取失败回落待录入；其余需在 sectors/manual_inputs.yaml 录入，填写时须同时填 as_of 与 source</div>
</div>"""


def _render_sensitivity_missing(missing: List[Dict[str, Any]], unit: str) -> str:
    if not missing:
        return ""
    items = "".join(
        f"· {_esc(m.get('name'))}（{_esc(m.get('symbol'))}）：{'、'.join(_esc(x) for x in (m.get('missing') or []))}<br />"
        for m in missing
    )
    return f'<div class="card"><div style="font-size:12.5px;color:var(--ink-2);line-height:1.85;">缺少参数，暂不出表（不填猜测值）：<br />{items}</div></div>'


def render_sector_detail(snap: Dict[str, Any], updated_at: str) -> str:
    """渲染单个板块详情页。"""
    color = snap.get("color") or "#2563eb"
    grade = snap.get("grade") or {}
    grade_cls = _GRADE_CLASS.get(grade.get("tone", "neutral"), "pill-neutral")
    members = snap.get("members") or []

    stats = [
        ("成分标的", f"{snap.get('count') or 0}", ""),
        ("板块均分", _fmt(snap.get("avg_score"), 1), ""),
        ("建议买入", f"{snap.get('buy_cnt') or 0}", ""),
        ("均 PE", _fmt(snap.get("avg_pe"), 1), ""),
        ("均 PB", _fmt(snap.get("avg_pb"), 2), ""),
        ("均估值空间", _fmt(snap.get("avg_upside"), 1), "%"),
    ]
    stat_html = "".join(
        f'<div class="stat"><div class="stat-k">{_esc(k)}</div><div class="stat-v num">{_esc(v)}</div></div>' for k, v, _s in stats
    )

    hero = f"""<section class="hero">
  <div class="hero-top">
    <div style="min-width:0;">
      <h1 class="hero-title">{_esc(snap.get('name'))}</h1>
      <div class="hero-tag">{_esc(snap.get('tagline') or '该板块尚未建立研究档案')}</div>
    </div>
    <span class="pill {grade_cls}" style="margin-left:auto;">{_esc(grade.get('label') or '—')}</span>
  </div>
  <div class="stat-row">{stat_html}</div>
</section>"""

    drivers_sec = f"""<section class="sec">
  <div class="sec-head"><span class="sec-dot"></span><h2 class="sec-title">驱动指标</h2>
  <span class="sec-note">外盘合约实时报价 · {_esc(updated_at)}</span></div>
  {_render_drivers(snap.get('drivers') or [])}
</section>"""

    sens_sec = ""
    if snap.get("sensitivity") or snap.get("sensitivity_missing") or snap.get("sensitivity_note"):
        inner = _render_sensitivity(snap.get("sensitivity") or [])
        if snap.get("sensitivity_caveat"):
            inner += (
                '<div class="card" style="border-left:3px solid #f59e0b;">'
                f'<div style="font-size:12.5px;color:var(--ink-2);line-height:1.8;">口径提示：{_esc(snap.get("sensitivity_caveat"))}</div></div>'
            )
        inner += _render_sensitivity_missing(snap.get("sensitivity_missing") or [], "")
        if snap.get("sensitivity_note"):
            inner += f'<div class="card"><div style="font-size:12.5px;color:var(--ink-2);line-height:1.8;">{_esc(snap.get("sensitivity_note"))}</div></div>'
        sens_sec = f"""<section class="sec">
  <div class="sec-head"><span class="sec-dot"></span><h2 class="sec-title">价格敏感性</h2>
  <span class="sec-note">按当期财务校准的弹性估算，非盈利预测</span></div>
  {inner}
</section>"""

    peer_sec = ""
    if snap.get("peers"):
        peer_sec = f"""<section class="sec">
  <div class="sec-head"><span class="sec-dot"></span><h2 class="sec-title">{_esc(snap['peers'].get('title') or '同业对比')}</h2>
  <span class="sec-note">横向比较才谈得上贵与便宜</span></div>
  {_render_peers(snap.get('peers') or {})}
</section>"""

    manual_sec = ""
    if snap.get("manual"):
        miss = snap.get("manual_missing") or 0
        manual_sec = f"""<section class="sec">
  <div class="sec-head"><span class="sec-dot"></span><h2 class="sec-title">人工录入数据</h2>
  <span class="sec-note">无免费实时源的指标 · 待录入 {miss} 项</span></div>
  {_render_manual(snap.get('manual') or [])}
</section>"""

    playbook_sec = f"""<section class="sec">
  <div class="sec-head"><span class="sec-dot"></span><h2 class="sec-title">这个行业到底该看什么</h2>
  <span class="sec-note">按顺序走完，再看结论</span></div>
  {_render_playbook(snap.get('playbook') or [])}
</section>"""

    val_sec = ""
    if snap.get("valuation"):
        val_sec = f"""<section class="sec">
  <div class="sec-head"><span class="sec-dot"></span><h2 class="sec-title">估值方法</h2></div>
  {_render_valuation(snap.get('valuation') or {})}
</section>"""

    metrics_sec = f"""<section class="sec">
  <div class="sec-head"><span class="sec-dot"></span><h2 class="sec-title">必看经营指标</h2>
  <span class="sec-note">逐季核验，不看故事看数字</span></div>
  {_render_bullets(snap.get('key_metrics') or [], '✓')}
</section>"""

    cols = f"""<section class="sec">
  <div class="cols-2">
    <div>
      <div class="sec-head"><span class="sec-dot"></span><h2 class="sec-title">结构性风险</h2></div>
      {_render_bullets(snap.get('risks') or [], '!')}
    </div>
    <div>
      <div class="sec-head"><span class="sec-dot"></span><h2 class="sec-title">跟踪清单</h2></div>
      {_render_bullets(snap.get('tracking') or [], '→')}
    </div>
  </div>
</section>"""

    news_sec = ""
    if snap.get("news_watch"):
        news_sec = f"""<section class="sec">
  <div class="sec-head"><span class="sec-dot"></span><h2 class="sec-title">新闻与政策关注点</h2></div>
  {_render_bullets(snap.get('news_watch') or [], '◎')}
</section>"""

    feed_sec = ""
    if snap.get("feed"):
        feed_sec = f"""<section class="sec">
  <div class="sec-head"><span class="sec-dot"></span><h2 class="sec-title">行业研报与资讯</h2>
  <span class="sec-note">按板块关键词自动筛选 · 点击跳转原文</span></div>
  {_render_feed(snap.get('feed') or {})}
</section>"""

    events_sec = f"""<section class="sec">
  <div class="sec-head"><span class="sec-dot"></span><h2 class="sec-title">板块内事件预警</h2>
  <span class="sec-note">来自已生成研报的事件检测</span></div>
  {_render_events(snap.get('events') or [])}
</section>"""

    members_sec = f"""<section class="sec">
  <div class="sec-head"><span class="sec-dot"></span><h2 class="sec-title">板块成分与评分</h2>
  <span class="sec-note">共 {len(members)} 只 · 按综合评分排序</span></div>
  {_render_members(members)}
</section>"""

    body = _header("../index.html", "返回工作台", "板块深度研究") + f'<main class="wrap">{hero}{drivers_sec}{sens_sec}{peer_sec}{playbook_sec}{val_sec}{metrics_sec}{cols}{news_sec}{feed_sec}{manual_sec}{events_sec}{members_sec}</main>'
    return _page(f"{snap.get('name')} · 板块深度研究", body, color)


def _render_sentiment_row(sentiment: Dict[str, Any]) -> str:
    """市场情绪：两融杠杆、涨停温度、炸板率、南向资金。缺数据就整块不显示，不填 0。"""
    margin = (sentiment or {}).get("margin") or {}
    limit_up = (sentiment or {}).get("limit_up") or {}
    south = (sentiment or {}).get("south") or {}
    if not (margin or limit_up):
        return ""

    chips = []
    if margin:
        chg = margin.get("fin_balance_5d_chg_pct")
        chg_html = (
            f'<span class="mu" style="color:{"#dc2626" if (chg or 0) > 0 else "#16a34a"};">5日 {chg:+.2f}%</span>'
            if chg is not None
            else ""
        )
        chips.append(
            f'<div class="mchip"><div class="mk">融资余额</div>'
            f'<div class="mv num">{_fmt(margin.get("fin_balance_yi"), 0)}<span class="mu">亿元</span>{chg_html}</div>'
            f'<div class="md">{_esc(margin.get("as_of") or "")}</div></div>'
        )
        if margin.get("maintain_ratio_pct") is not None:
            chips.append(
                f'<div class="mchip"><div class="mk">平均维持担保比例</div>'
                f'<div class="mv num">{_fmt(margin.get("maintain_ratio_pct"), 1)}<span class="mu">%</span></div>'
                f'<div class="md">低于 130% 触发追保</div></div>'
            )
    if limit_up:
        chips.append(
            f'<div class="mchip"><div class="mk">涨停家数</div>'
            f'<div class="mv num">{_fmt(limit_up.get("count"), 0)}<span class="mu">家</span></div>'
            f'<div class="md">最高 {_esc(limit_up.get("max_streak") or 0)} 连板 · {_esc(limit_up.get("as_of") or "")}</div></div>'
        )
        if limit_up.get("broken_rate_pct") is not None:
            chips.append(
                f'<div class="mchip"><div class="mk">炸板率</div>'
                f'<div class="mv num">{_fmt(limit_up.get("broken_rate_pct"), 1)}<span class="mu">%</span></div>'
                f'<div class="md">{_esc(limit_up.get("broken_count") or 0)} 家炸板</div></div>'
            )
    if south:
        chips.append(
            f'<div class="mchip"><div class="mk">南向净买入</div>'
            f'<div class="mv num">{_fmt(south.get("net_buy_yi"), 1)}<span class="mu">亿元</span></div>'
            f'<div class="md">{_esc(south.get("as_of") or "")} · 北向已停止披露</div></div>'
        )
    if not chips:
        return ""
    sectors = limit_up.get("top_sectors") or []
    sector_line = ""
    if sectors:
        sector_line = (
            '<div class="assume" style="margin-top:10px;">领涨方向：'
            + "、".join(f'{_esc(s["name"])}（{_esc(s["count"])}）' for s in sectors)
            + "</div>"
        )
    return f"""<section class="sec">
  <div class="sec-head"><span class="sec-dot" style="background:#f97316;"></span><h2 class="sec-title">市场情绪</h2>
  <span class="sec-note">akshare 公开接口 · 两融/涨停池/南向</span></div>
  <div class="macro-row">{''.join(chips)}</div>
  {sector_line}
</section>"""


def render_sector_overview(
    snapshots: List[Dict[str, Any]],
    updated_at: str,
    total_stocks: int = 0,
    macro: Optional[List[Dict[str, Any]]] = None,
    sentiment: Optional[Dict[str, Any]] = None,
) -> str:
    """渲染板块总览页：一屏看清每个板块的强弱、驱动与代表标的。"""
    cards = []
    for snap in snapshots:
        color = snap.get("color") or "#2563eb"
        grade = snap.get("grade") or {}
        grade_cls = _GRADE_CLASS.get(grade.get("tone", "neutral"), "pill-neutral")
        drivers = [d for d in (snap.get("drivers") or []) if d.get("has_data")][:3]
        drv_html = ""
        if drivers:
            chips = "".join(
                f'<span class="dmini">{_esc(d.get("display_name") or "")}'
                f'<span class="num {_chg_class(d.get("change_pct"))}">{_fmt(d.get("last"), 1)}</span>'
                f'<span class="num {_chg_class(d.get("change_pct"))}">{_chg_text(d.get("change_pct"))}</span></span>'
                for d in drivers
            )
            drv_html = f'<div class="scard-drivers">{chips}</div>'
        elif snap.get("dossier_ready"):
            drv_html = '<div class="scard-drivers"><span class="dmini muted">该板块驱动指标需人工跟踪</span></div>'
        top = (snap.get("top") or [])
        top_name = _esc(top[0].get("name")) if top else "—"
        top_score = _fmt(top[0].get("overall_score"), 1) if top else "—"
        cards.append(
            f"""<a class="scard" href="{_esc(snap.get('id'))}.html" style="--sector-color:{color};">
  <div class="scard-top">
    <div style="min-width:0;">
      <div class="scard-name">{_esc(snap.get('name'))}</div>
      <div class="scard-tag">{_esc(snap.get('tagline') or '暂无研究档案')}</div>
    </div>
    <span class="pill {grade_cls}">{_esc(grade.get('label') or '—')}</span>
  </div>
  <div class="scard-stats">
    <div><div class="sk">标的</div><div class="sv num">{snap.get('count') or 0}</div></div>
    <div><div class="sk">均分</div><div class="sv num">{_fmt(snap.get('avg_score'), 1)}</div></div>
    <div><div class="sk">均 PE</div><div class="sv num">{_fmt(snap.get('avg_pe'), 1)}</div></div>
  </div>
  {drv_html}
  <div class="scard-foot">
    <span class="muted" style="font-size:11.5px;">代表：{top_name} <span class="num">{top_score}</span></span>
    <span class="cta">板块研究 ›</span>
  </div>
</a>"""
        )

    total_sectors = len(snapshots)
    with_drivers = sum(1 for s in snapshots if s.get("driver_ready"))
    total_drivers = sum(len([d for d in (s.get("drivers") or []) if d.get("has_data")]) for s in snapshots)

    hero = f"""<section class="hero" style="--sector-color:#2563eb;">
  <div class="hero-top">
    <div>
      <h1 class="hero-title">板块深度研究</h1>
      <div class="hero-tag">每个板块一套独立的驱动指标、分析框架与估值口径。先判断行业在哪，再判断个股贵不贵。</div>
    </div>
  </div>
  <div class="stat-row" style="grid-template-columns:repeat(4,1fr);">
    <div class="stat"><div class="stat-k">覆盖板块</div><div class="stat-v num">{total_sectors}</div></div>
    <div class="stat"><div class="stat-k">覆盖标的</div><div class="stat-v num">{total_stocks}</div></div>
    <div class="stat"><div class="stat-k">已接实时驱动</div><div class="stat-v num">{with_drivers}</div></div>
    <div class="stat"><div class="stat-k">在线驱动指标</div><div class="stat-v num">{total_drivers}</div></div>
  </div>
</section>"""

    macro_html = ""
    if macro:
        cells = "".join(
            f'<div class="mchip"><div class="mk">{_esc(m.get("label"))}</div>'
            f'<div class="mv num">{_fmt(m.get("value"), 1 if (m.get("unit") or "") != "%" else 1)}'
            f'<span class="mu">{_esc(m.get("unit") or "")}</span></div>'
            f'<div class="md">{_esc(m.get("as_of") or "")}</div></div>'
            for m in macro
        )
        macro_html = f"""<section class="sec">
  <div class="sec-head"><span class="sec-dot" style="background:#0ea5e9;"></span><h2 class="sec-title">宏观环境</h2>
  <span class="sec-note">东方财富宏观数据中心 · 最新一期</span></div>
  <div class="macro-row">{cells}</div>
</section>"""

    sentiment_html = _render_sentiment_row(sentiment or {})

    body = _header("../index.html", "返回工作台", "板块深度研究") + f"""<main class="wrap">
{hero}
{macro_html}
{sentiment_html}
<section class="sec">
  <div class="sec-head"><span class="sec-dot" style="background:#2563eb;"></span><h2 class="sec-title">全部板块</h2>
  <span class="sec-note">更新于 {_esc(updated_at)}</span></div>
  <div class="grid">{''.join(cards) if cards else '<div class="empty">暂无板块数据，请先生成个股研报。</div>'}</div>
</section>
</main>"""
    return _page("板块深度研究 · AlphaScope", body)


def _load_news_keywords(cfg: Any) -> Dict[str, List[str]]:
    """读取 sectors/news_keywords.yaml，缺失时返回空字典（页面隐藏资讯区块）。"""
    path = Path(getattr(cfg, "root_dir", Path("."))) / "sectors" / "news_keywords.yaml"
    if not path.exists():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(k): [str(x) for x in (v or [])] for k, v in data.items()}


def build_sector_pages(
    cfg: Any,
    stocks: List[Dict[str, Any]],
    out_root: Path,
    ttl: int = 300,
) -> Dict[str, Any]:
    """生成板块总览与各板块详情页，返回构建结果摘要。"""
    from datetime import datetime

    if not stocks:
        return {"sector_count": 0, "pages": 0}

    out_dir = Path(out_root) / "sectors"
    out_dir.mkdir(parents=True, exist_ok=True)

    snapshots = build_sector_snapshots(cfg, stocks, with_drivers=True, ttl=ttl)

    models = load_models(cfg)
    news_kw = _load_news_keywords(cfg)
    manual_raw = load_manual_inputs(cfg)
    peers_raw = load_peer_compare(cfg)
    fundamentals = load_fundamentals(cfg)
    # 公开源补位（现货/宏观）：一次抓取全站复用，失败返回空字典，页面回落「待录入」
    auto_sources = load_auto_sources(cfg)
    # 市场情绪（akshare 桥接，与门户主流程共用同一份缓存）
    try:
        from ..providers.akshare_bridge import fetch_market_sentiment

        sentiment = fetch_market_sentiment(cfg)
    except Exception:
        sentiment = {}
    try:
        from ..sectors.external_sources import macro_strip

        macro_items = macro_strip(auto_sources)
    except Exception:
        macro_items = []
    for snap in snapshots:
        sid = str(snap.get("id") or "")

        # 驱动里没接新浪行情、但公开源能拿到的（如动力煤现货），把自动值注入驱动卡
        for drv in snap.get("drivers") or []:
            if drv.get("has_data"):
                continue
            auto_item = auto_sources.get(str(drv.get("id") or ""))
            if not auto_item or auto_item.get("value") is None:
                continue
            drv["last"] = auto_item["value"]
            drv["change_pct"] = auto_item.get("change_pct")
            drv["unit"] = drv.get("unit") or auto_item.get("unit")
            drv["quote_date"] = auto_item.get("as_of")
            drv["display_name"] = drv.get("label") or auto_item.get("label")
            drv["kind"] = "auto_spot"
            drv["has_data"] = True

        # 价格敏感性：驱动值支持三种来源——板块驱动（hf_/nf_ 实时值）、人工录入值（manual:键名）
        block = models.get(sid) or {}
        driver_code = str(block.get("driver") or "").strip()
        driver_value = None
        if driver_code.startswith("manual:"):
            driver_value = manual_value(cfg, sid, driver_code.split(":", 1)[1], manual_raw, auto_sources)
        elif driver_code:
            for drv in snap.get("drivers") or []:
                if str(drv.get("sina") or "") == driver_code and drv.get("has_data"):
                    driver_value = drv.get("last")
                    break
        try:
            sens = build_for_sector(
                cfg, sid, snap.get("members") or [], driver_value, fundamentals,
                driver_label=str(block.get("label") or driver_code),
            )
            snap["sensitivity"] = sens.get("items") or []
            snap["sensitivity_missing"] = sens.get("missing") or []
            snap["sensitivity_caveat"] = sens.get("caveat") or ""
            # 已建模型但自选池里没有口径适用的公司：说明原因，而不是留白
            if block and not (block.get("companies") or {}):
                snap["sensitivity_note"] = (
                    f"该板块已配置驱动「{block.get('label') or driver_code}」，但自选池内没有口径适用的公司，"
                    "暂不出敏感性表（硬套多业务公司会得出方向错误的结论，原因见 sectors/commodity_models.yaml 注释）"
                )
            else:
                snap["sensitivity_note"] = ""
        except Exception:
            snap["sensitivity"] = []
            snap["sensitivity_missing"] = []
            snap["sensitivity_note"] = ""
            snap["sensitivity_caveat"] = ""

        # 同业对比（自动字段 + 人工录入字段）
        try:
            snap["peers"] = build_peer_table(sid, peers_raw.get(sid) or {}, snap.get("members") or [], peers_raw)
        except Exception:
            snap["peers"] = {}

        # 人工录入清单（无免费实时源的指标）
        try:
            items = manual_items(cfg, sid, manual_raw, auto_sources)
            snap["manual"] = items
            snap["manual_missing"] = missing_manual_count(items)
        except Exception:
            snap["manual"] = []
            snap["manual_missing"] = 0

        # 行业研报与财经新闻：按板块关键词筛选
        kws = news_kw.get(sid) or []
        if kws:
            try:
                snap["feed"] = fetch_sector_feed(cfg, kws)
            except Exception:
                snap["feed"] = {}
        else:
            snap["feed"] = {}

    updated_at = datetime.now().strftime("%Y-%m-%d %H:%M")

    # 清理已不存在的板块页
    valid = {f"{s['id']}.html" for s in snapshots}
    for old in out_dir.glob("*.html"):
        if old.name not in valid and old.name != "index.html":
            old.unlink(missing_ok=True)

    for snap in snapshots:
        (out_dir / f"{snap['id']}.html").write_text(
            render_sector_detail(snap, updated_at), encoding="utf-8"
        )

    (out_dir / "index.html").write_text(
        render_sector_overview(snapshots, updated_at, total_stocks=len(stocks), macro=macro_items, sentiment=sentiment), encoding="utf-8"
    )

    return {
        "sector_count": len(snapshots),
        "pages": len(snapshots) + 1,
        "with_drivers": sum(1 for s in snapshots if s.get("driver_ready")),
        "updated_at": updated_at,
    }