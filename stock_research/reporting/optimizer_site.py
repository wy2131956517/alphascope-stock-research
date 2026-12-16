"""策略优化实验室页面（optimizer.html）。

把 `strategies/optimizer.py` 算出来的「收益最大 / 胜率最大 / 长期投资」三套目标方案、
因子 IC 体检、完整模拟网格、持股数效应与局限说明渲染成一个静态页。
"""

from __future__ import annotations

import json
from html import escape as _esc
from typing import Any, Dict, List, Optional

from .sector_site import _header, _page

_EXTRA_CSS = """
.op-wrap{max-width:1240px;margin:0 auto;padding:26px 22px 60px;}
.op-h1{font-size:26px;font-weight:800;letter-spacing:-.4px;margin:6px 0 6px;}
.op-sub{font-size:14px;font-weight:700;color:#334155;margin-bottom:8px;}
.op-lead{font-size:13.5px;line-height:1.75;color:#475569;max-width:980px;}
.op-warn{background:#fffbeb;border:1px solid #fde68a;border-radius:12px;padding:12px 16px;font-size:12.5px;line-height:1.75;color:#78350f;margin:16px 0 4px;}
.op-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin:20px 0 6px;}
.op-kpi{background:#fff;border:1px solid #e6eaf2;border-radius:14px;padding:14px 16px;box-shadow:0 1px 2px rgba(15,23,42,.04);border-top:3px solid var(--c,#2563eb);}
.op-kpi .k{font-size:11.5px;color:#64748b;font-weight:700;letter-spacing:.3px;}
.op-kpi .v{font-size:19px;font-weight:800;margin-top:6px;color:#0f172a;font-variant-numeric:tabular-nums;}
.op-kpi .n{font-size:11.5px;color:#94a3b8;margin-top:4px;line-height:1.5;}
.op-h2{font-size:18px;font-weight:800;margin:40px 0 6px;display:flex;align-items:center;gap:9px;flex-wrap:wrap;}
.op-h2 .bar{width:4px;height:18px;border-radius:2px;background:var(--c,#2563eb);}
.op-h2 .tag{font-size:11.5px;font-weight:600;color:#64748b;background:#eef2f8;padding:2px 8px;border-radius:999px;}
.op-note{font-size:12.5px;color:#64748b;line-height:1.75;margin:0 0 12px;max-width:1020px;}
.op-scroll{overflow-x:auto;background:#fff;border:1px solid #e6eaf2;border-radius:14px;}
.op-plan{background:#fff;border:1px solid #e6eaf2;border-radius:18px;padding:20px 22px;margin:16px 0;box-shadow:0 2px 10px rgba(15,23,42,.04);border-left:5px solid var(--c,#2563eb);}
.op-plan-head{display:flex;align-items:flex-start;justify-content:space-between;gap:14px;flex-wrap:wrap;}
.op-plan-title{font-size:20px;font-weight:800;color:#0f172a;display:flex;align-items:center;gap:10px;flex-wrap:wrap;}
.op-plan-badge{font-size:11.5px;font-weight:800;padding:3px 10px;border-radius:999px;background:var(--cbg,#eff6ff);color:var(--c,#2563eb);}
.op-plan-sub{font-size:12.5px;color:#64748b;margin-top:4px;}
.op-rule{font-size:13.5px;font-weight:800;color:#0f172a;margin-top:10px;line-height:1.6;}
.op-tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(128px,1fr));gap:8px;margin-top:14px;}
.op-tile{background:#f8fafc;border:1px solid #eef2f8;border-radius:11px;padding:9px 11px;}
.op-tile .k{font-size:10.5px;color:#64748b;font-weight:700;}
.op-tile .v{font-size:17px;font-weight:800;margin-top:3px;font-variant-numeric:tabular-nums;color:#0f172a;}
.op-tile .n{font-size:10.5px;color:#94a3b8;margin-top:2px;}
.op-vs{font-size:12px;color:#475569;margin-top:10px;line-height:1.7;background:#f8fafc;border-radius:9px;padding:8px 12px;}
.op-vs b{font-variant-numeric:tabular-nums;}
.op-cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(310px,1fr));gap:12px;margin-top:12px;}
.op-box{background:#f8fafc;border:1px solid #eef2f8;border-radius:12px;padding:12px 14px;}
.op-box h4{margin:0 0 6px;font-size:12.5px;font-weight:800;color:#475569;}
.op-box ul,.op-box ol{margin:0;padding-left:18px;font-size:12.5px;line-height:1.8;color:#334155;}
.op-riskn{font-size:12px;color:#92400e;background:#fffbeb;border:1px solid #fde68a;border-radius:9px;padding:7px 12px;margin-top:10px;line-height:1.65;}
.op-picks{margin-top:12px;}
.op-picks-h{font-size:12.5px;font-weight:800;color:#475569;margin-bottom:6px;display:flex;gap:8px;flex-wrap:wrap;align-items:baseline;}
.op-picks-h span{font-weight:600;color:#94a3b8;font-size:11.5px;}
.op-chipgrid{display:flex;flex-wrap:wrap;gap:6px;}
.op-chip{display:inline-flex;align-items:center;gap:5px;font-size:12px;padding:4px 9px;border-radius:9px;background:#f8fafc;border:1px solid #e6eaf2;color:#334155;text-decoration:none;white-space:nowrap;line-height:1.3;}
.op-chip b{font-variant-numeric:tabular-nums;color:#0f172a;}
.op-chip i{font-style:normal;font-size:10.5px;color:#94a3b8;font-variant-numeric:tabular-nums;}
.op-chip:hover{background:#eef2ff;border-color:#c7d2fe;}
.op-details{margin-top:10px;}
.op-details summary{cursor:pointer;font-size:12px;color:#64748b;font-weight:700;padding:4px 0;}
table.op-t{border-collapse:collapse;width:100%;font-size:12.3px;min-width:760px;}
table.op-t th{background:#f7f9fc;color:#64748b;font-weight:700;text-align:left;padding:9px 10px;white-space:nowrap;border-bottom:1px solid #e6eaf2;position:sticky;top:0;}
table.op-t td{padding:8px 10px;border-bottom:1px solid #f1f4f9;vertical-align:middle;color:#334155;line-height:1.5;}
table.op-t td.r,table.op-t th.r{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap;}
table.op-t td.c,table.op-t th.c{text-align:center;}
table.op-t tr:last-child td{border-bottom:none;}
table.op-t tr.base td{background:#f8fafc;font-weight:700;}
table.op-t tr.hl td{background:#f0fdf4;}
tr.rk td{font-weight:700;}
.up{color:#dc2626;} .down{color:#059669;} .muted{color:#94a3b8;}
.op-pill{display:inline-block;font-size:10.5px;font-weight:800;padding:1px 7px;border-radius:999px;white-space:nowrap;}
.p-ok{background:#dcfce7;color:#166534;}
.p-no{background:#f1f5f9;color:#94a3b8;}
.p-sig{background:#fee2e2;color:#b91c1c;}
.p-negsig{background:#d1fae5;color:#065f46;}
.p-info{background:#e0e7ff;color:#3730a3;}
.op-2col{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:14px;}
.op-card{background:#fff;border:1px solid #e6eaf2;border-radius:14px;padding:14px 16px;box-shadow:0 1px 2px rgba(15,23,42,.04);}
.op-card h3{margin:0 0 8px;font-size:14px;font-weight:800;color:#0f172a;}
table.op-mini{border-collapse:collapse;width:100%;font-size:12.3px;}
table.op-mini th{color:#94a3b8;font-weight:700;text-align:left;padding:4px 6px;border-bottom:1px solid #eef2f8;}
table.op-mini td{padding:5px 6px;border-bottom:1px solid #f4f6fb;color:#334155;font-variant-numeric:tabular-nums;}
table.op-mini td.r,table.op-mini th.r{text-align:right;}
table.op-mini tr:last-child td{border-bottom:none;}
.op-find{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:12px;}
.op-find .op-card p{margin:0;font-size:12.5px;line-height:1.8;color:#475569;}
.op-lim{margin-top:24px;background:#fff;border:1px solid #fde68a;border-radius:16px;padding:16px 20px;}
.op-lim h3{margin:0 0 8px;font-size:14px;font-weight:800;color:#92400e;}
.op-lim ol{margin:0;padding-left:20px;font-size:12.5px;line-height:1.85;color:#475569;}
.op-foot{font-size:11.5px;color:#94a3b8;margin-top:20px;line-height:1.7;}
@media (max-width:720px){.op-h1{font-size:21px;}.op-plan{padding:16px 14px;}.op-find{grid-template-columns:1fr;}}
"""


def _pct(v: Optional[float], sign: bool = True) -> str:
    if v is None:
        return "—"
    s = f"{v:+.1f}%" if sign else f"{v:.1f}%"
    return s


def _num(v: Optional[float], digits: int = 1, sign: bool = False) -> str:
    if v is None:
        return "—"
    return f"{v:+.{digits}f}" if sign else f"{v:.{digits}f}"


def _cls(v: Optional[float]) -> str:
    if v is None:
        return "muted"
    return "up" if v > 0 else ("down" if v < 0 else "muted")


def _kpis(rep: Dict[str, Any]) -> str:
    s = rep.get("sample") or {}
    uni = rep.get("universe") or {}
    grid = rep.get("grid") or {}
    n_main = len(grid.get("main") or [])
    n_size = len(grid.get("size") or [])
    main_rows = grid.get("main") or []
    robust_cnt = sum(1 for r in main_rows if r.get("robust"))
    baseline_robust = sum(1 for r in main_rows if r.get("robust") and r.get("signal") == "pool")
    items = [
        ("样本区间", f"{s.get('start', '—')} → {s.get('end', '—')}", f"约 15 个月 · {s.get('checkpoints', '—')} 个检查点（每 {s.get('step_days', 5)} 个交易日）", "#2563eb"),
        ("有效 as-of 记录", f"{s.get('records', 0):,}", f"A 股 {((s.get('markets') or {}).get('A', 0)):,} 条 · 港股 {((s.get('markets') or {}).get('HK', 0)):,} · 美股 {((s.get('markets') or {}).get('US', 0)):,}", "#7c3aed"),
        ("当前 A 股池", f"{uni.get('A', 0)} 只", f"另有港股 {uni.get('HK', 0)} 只、美股 {uni.get('US', 0)} 只（仅作对照）", "#0891b2"),
        ("完成体检的规则", f"{n_main + n_size} 条", f"{len(grid.get('main') or [])} 条主网格 + {n_size} 条持股数扫描（全为样本内）", "#d97706"),
        ("通过前后半段检验", f"{robust_cnt} 条", f"含 {baseline_robust} 条全池基准；11 信号 × 3 期限里前后半段均值都为正且期数 ≥ 20 的规则数", "#059669"),
    ]
    return "<div class='op-kpis'>" + "".join(
        f"<div class='op-kpi' style='--c:{c};'><div class='k'>{_esc(k)}</div><div class='v'>{_esc(v)}</div><div class='n'>{_esc(n)}</div></div>"
        for k, v, n, c in items
    ) + "</div>"


def _picks_html(o: Dict[str, Any], color: str) -> str:
    picks = o.get("picks") or []
    if not picks:
        return ""
    n = o.get("top_n") or len(picks)
    chips = []
    for p in picks:
        href = p.get("href") or "#"
        ch = p.get("change_pct")
        ch_html = f"<i class='{_cls(ch)}'>{_pct(ch) if ch is not None else ''}</i>" if ch is not None else ""
        price = p.get("price")
        price_html = f"<i>{('%.2f' % price) if isinstance(price, (int, float)) else '—'}</i>"
        chips.append(
            f"<a class='op-chip' href='{_esc(href)}' title='{_esc(p.get('name') or '')} {_esc(p.get('symbol') or '')} · 财务安全度 {p.get('safety')} · 长期分 {p.get('h_long')} · 综合分 {p.get('overall_score')} · 评级 {_esc(str(p.get('rating') or ''))}'>"
            f"<b>{p.get('rank')}. {_esc(p.get('name') or '')}</b><i>{_esc(p.get('symbol') or '')}</i>"
            f"<i>安全度 {p.get('safety')}</i>{price_html}{ch_html}</a>"
        )
    head = f"<div class='op-picks-h'>当前 A 股池 · 按「财务安全度」取前 {n} 只（每只权重约 {round(100.0 / n, 1)}%，非历史持仓，是当下快照）<span>点开看研报 · 悬停看综合分/长期分</span></div>"
    body = f"<div class='op-chipgrid'>{''.join(chips)}</div>"

    other = o.get("picks_other") or {}
    det = ""
    if any(other.values()):
        inner = ""
        for mk, label in (("HK", "港股"), ("US", "美股")):
            arr = other.get(mk) or []
            if arr:
                inner += f"<div style='font-size:12px;font-weight:800;color:#475569;margin:6px 0 4px;'>{label}同规则前 {len(arr)} 只（未单独验证，仅供参考）</div><div class='op-chipgrid'>" + "".join(
                    f"<a class='op-chip' href='{_esc(p.get('href') or '#')}'><b>{p.get('rank')}. {_esc(p.get('name') or '')}</b><i>{_esc(p.get('symbol') or '')}</i><i>安全度 {p.get('safety')}</i></a>"
                    for p in arr
                ) + "</div>"
        det = f"<details class='op-details'><summary>展开港股 / 美股同规则名单（未单独验证）</summary>{inner}</details>"
    return f"<div class='op-picks' style='border-top:1px dashed #e2e8f0;padding-top:10px;'>{head}{body}{det}</div>"


def _plan_card(o: Dict[str, Any], color: str, badge_bg: str, idx: int) -> str:
    st = o.get("stats") or {}
    vs = o.get("vs_pool") or {}
    tiles = [
        ("期均收益", _pct(st.get("mean_pct")), f"全池同期 {_pct(vs.get('pool_mean_pct'))}", _cls(st.get("mean_pct"))),
        ("胜率", _pct(st.get("win_rate_pct"), sign=False), f"全池同期 {_pct(vs.get('pool_win_pct'), sign=False)}", ""),
        ("前半段 → 后半段", f"{_pct(st.get('half1_mean_pct'))} → {_pct(st.get('half2_mean_pct'))}", f"胜率 {_num(st.get('half1_win_pct'))}% → {_num(st.get('half2_win_pct'))}%", _cls(st.get("half2_mean_pct"))),
        ("最差单期", _pct(st.get("worst_pct")), f"p10 分位 {_pct(st.get('p10_pct'))}", "down"),
        ("非重叠折算年化", _pct(st.get("nonoverlap_ann_pct")), f"{st.get('nonoverlap_k')} 段独立窗口 · 均值 {_pct(st.get('nonoverlap_mean_pct'))}", ""),
        ("样本检查点数", f"{st.get('k')} 期", f"中位 {_pct(st.get('median_pct'))} · 盈亏比 {_num(st.get('payoff'), 2)}", ""),
    ]
    tile_html = "".join(
        f"<div class='op-tile'><div class='k'>{_esc(k)}</div><div class='v {c}'>{_esc(v)}</div><div class='n'>{_esc(n)}</div></div>"
        for k, v, n, c in tiles
    )
    why = "".join(f"<li>{_esc(w)}</li>" for w in (o.get("why") or []))
    ops = "".join(f"<li>{_esc(w)}</li>" for w in (o.get("ops") or []))
    alt = o.get("alt")
    alt_html = ""
    if alt and alt.get("stats"):
        a = alt["stats"]
        h60 = alt.get("h60") or {}
        alt_html = (
            f"<div class='op-vs'>备选（更看重基本面质量的口径）：<b>基本面质量 Top{a.get('top_n') or 10} 等权 · {a.get('horizon')} 日</b> —— "
            f"期均 <b class='{_cls(a.get('mean_pct'))}'>{_pct(a.get('mean_pct'))}</b>、胜率 <b>{_pct(a.get('win_rate_pct'), sign=False)}</b>、"
            f"前半段 {_pct(a.get('half1_mean_pct'))} / 后半段 {_pct(a.get('half2_mean_pct'))}。"
            f"但它 60 日周期后半段为负（{_pct(h60.get('half2_mean_pct'))}），只适合 120 日长持，不要拿去做季度轮动。</div>"
        )
    note = o.get("note") or ""
    note_html = f"<div class='op-riskn'>⚠ {_esc(note)}</div>" if note else ""
    vs_txt = (
        f"对比全池等权（同期限 {o.get('horizon')} 日）：期均 <b>{_pct(vs.get('pool_mean_pct'))}</b> → 本方案 <b class='{_cls(st.get('mean_pct'))}'>{_pct(st.get('mean_pct'))}</b>（{vs.get('mean_diff'):+.1f} 个百分点）；"
        f"胜率 <b>{_pct(vs.get('pool_win_pct'), sign=False)}</b> → 本方案 <b>{_pct(st.get('win_rate_pct'), sign=False)}</b>（{vs.get('win_diff'):+.1f} 个百分点）。"
    )
    return f"""
<div class="op-plan" style="--c:{color};--cbg:{badge_bg};">
  <div class="op-plan-head">
    <div>
      <div class="op-plan-title"><span class="op-plan-badge">方案 {idx}</span>{_esc(o.get('title') or '')}<span style="font-size:12px;font-weight:600;color:#94a3b8;">{_esc(o.get('sub') or '')}</span></div>
      <div class="op-rule">规则：{_esc(o.get('rule_name') or '')}</div>
    </div>
  </div>
  <div class="op-tiles">{tile_html}</div>
  <div class="op-vs">{vs_txt}</div>
  <div class="op-cols">
    <div class="op-box"><h4>为什么是它（样本内证据）</h4><ul>{why}</ul></div>
    <div class="op-box"><h4>怎么操作（纪律）</h4><ol>{ops}</ol></div>
  </div>
  {alt_html}
  {note_html}
  {_picks_html(o, color)}
</div>"""


def _baseline_tables(rep: Dict[str, Any]) -> str:
    base = rep.get("baseline_curve") or []
    stock = rep.get("stock_curve") or []

    def table(title: str, rows: List[Dict[str, Any]], sub: str) -> str:
        tr = ""
        for r in rows:
            tr += (
                f"<tr><td>{r.get('horizon')} 日</td>"
                f"<td class='r {_cls(r.get('mean_pct'))}'>{_pct(r.get('mean_pct'))}</td>"
                f"<td class='r {_cls(r.get('median_pct'))}'>{_pct(r.get('median_pct'))}</td>"
                f"<td class='r'><b>{_pct(r.get('win_rate_pct'), sign=False)}</b></td>"
                f"<td class='r'>{r.get('n', r.get('k'))}</td></tr>"
            )
        return f"<div class='op-card'><h3>{_esc(title)}</h3><div style='font-size:11.5px;color:#94a3b8;margin-bottom:6px;'>{_esc(sub)}</div><table class='op-mini'><tr><th>持有期</th><th class='r'>均值</th><th class='r'>中位数</th><th class='r'>上涨胜率</th><th class='r'>样本数</th></tr>{tr}</table></div>"

    return "<div class='op-2col'>" + table("全池等权（一篮子持有）", base, "每个检查点买下 A 股池全部标的等权，数日后涨跌") + table("单票（随便挑一只）", stock, "同一批 as-of 记录里，逐只股票单独算") + "</div>"


def _ic_table(rep: Dict[str, Any]) -> str:
    rows = rep.get("ic") or []
    if not rows:
        return ""
    tr = ""
    for r in rows:
        cells = f"<td><b>{_esc(r.get('name') or '')}</b></td>"
        for h in ("20", "60", "120"):
            d = (r.get("by_h") or {}).get(h) or {}
            ic, t, k = d.get("ic"), d.get("t"), d.get("k")
            if ic is None:
                cells += "<td class='r muted'>—</td><td class='r muted'>—</td><td class='r muted'>—</td>"
                continue
            pill = ""
            if t is not None and abs(t) >= 2:
                pill = " <span class='op-pill p-sig'>显著正</span>" if t > 0 else " <span class='op-pill p-negsig'>显著负</span>"
            cells += (
                f"<td class='r {_cls(ic)}'>{ic:+.3f}{pill}</td>"
                f"<td class='r'>{t:+.2f}</td>"
                f"<td class='r muted'>{k}</td>"
            )
        tr += f"<tr>{cells}</tr>"
    return f"""
<div class='op-scroll'><table class='op-t' style='min-width:1080px;'>
<tr><th rowspan='2'>因子</th><th colspan='3' class='c'>20 日</th><th colspan='3' class='c'>60 日</th><th colspan='3' class='c'>120 日</th></tr>
<tr><th class='r'>IC 均值</th><th class='r'>t 值</th><th class='r'>检查点 k</th><th class='r'>IC 均值</th><th class='r'>t 值</th><th class='r'>检查点 k</th><th class='r'>IC 均值</th><th class='r'>t 值</th><th class='r'>检查点 k</th></tr>
{tr}
</table></div>
<p class='op-note'>IC = 每个检查点上「因子分」与「之后涨跌幅」的横截面 Spearman 秩相关，再对时间取均值；|t| ≥ 2 标为统计显著（样本内）。正 IC 表示分越高后续越涨，负 IC 表示分越高后续越跌。k 是有效检查点数（末尾检查点因前瞻窗口未走完而缺失）。</p>"""


def _grid_table(rep: Dict[str, Any]) -> str:
    main = rep.get("grid", {}).get("main") or []
    tr = ""
    for r in main:
        is_base = r.get("signal") == "pool"
        robust = "<span class='op-pill p-ok'>✓ 通过</span>" if r.get("robust") else "<span class='op-pill p-no'>未通过</span>"
        h1 = f"{_pct(r.get('half1_mean_pct'))} / {_pct(r.get('half1_win_pct'), sign=False)}"
        h2 = f"{_pct(r.get('half2_mean_pct'))} / {_pct(r.get('half2_win_pct'), sign=False)}"
        tr += (
            f"<tr class='{'base' if is_base else ''}'>"
            f"<td>{_esc(r.get('signal_name') or '')}</td>"
            f"<td class='c'>{r.get('horizon')} 日</td>"
            f"<td class='c'>{r.get('k')}</td>"
            f"<td class='r {_cls(r.get('mean_pct'))}'>{_pct(r.get('mean_pct'))}</td>"
            f"<td class='r'>{_pct(r.get('win_rate_pct'), sign=False)}</td>"
            f"<td class='r'>{_pct(r.get('median_pct'))}</td>"
            f"<td class='r {_cls(r.get('p10_pct'))}'>{_pct(r.get('p10_pct'))}</td>"
            f"<td class='r {_cls(r.get('worst_pct'))}'>{_pct(r.get('worst_pct'))}</td>"
            f"<td class='r'>{_num(r.get('payoff'), 2)}</td>"
            f"<td class='r'>{h1}</td>"
            f"<td class='r'>{h2}</td>"
            f"<td class='r'>{r.get('nonoverlap_k')} 段 / {_pct(r.get('nonoverlap_ann_pct'))}</td>"
            f"<td class='c'>{robust}</td>"
            f"</tr>"
        )
    return f"""
<div class='op-scroll'><table class='op-t' style='min-width:1180px;'>
<tr><th>信号</th><th class='c'>期限</th><th class='c'>期数</th><th class='r'>期均收益</th><th class='r'>胜率</th><th class='r'>中位</th><th class='r'>p10</th><th class='r'>最差</th><th class='r'>盈亏比</th><th class='r'>前半段 均值 / 胜率</th><th class='r'>后半段 均值 / 胜率</th><th class='r'>非重叠段数 / 折算年化</th><th class='c'>稳健性</th></tr>
{tr}
</table></div>
<p class='op-note'>口径：A 股池；除「全池等权」外，每个检查点按信号分取前 10 只等权，持有对应交易日。期均收益 = 每个检查点这一期组合收益的平均（%）；胜率 = 收益为正的检查点占比；前后半段 = 按检查点数量等分的前半/后半样本；非重叠 = 每隔「期限 / 5」个检查点取一次，避免窗口重叠后再算折算年化。稳健性门槛：检查点 ≥ 20 且前后半段均值都为正。</p>"""


def _size_table(rep: Dict[str, Any]) -> str:
    size = rep.get("grid", {}).get("size") or []
    by_n: Dict[int, Dict[int, Dict[str, Any]]] = {}
    for r in size:
        by_n.setdefault(int(r.get("top_n") or 0), {})[int(r.get("horizon") or 0)] = r

    def cell(r: Optional[Dict[str, Any]], key: str) -> str:
        if not r:
            return "<td class='r muted'>—</td>"
        v = r.get(key)
        if key in ("mean_pct", "half2_mean_pct"):
            return f"<td class='r {_cls(v)}'>{_pct(v)}</td>"
        if key == "win_rate_pct":
            return f"<td class='r'>{_pct(v, sign=False)}</td>"
        if key == "worst_pct":
            return f"<td class='r down'>{_pct(v)}</td>"
        return f"<td class='r'>{_num(v, 1, True)}</td>"

    tr = ""
    for n in (3, 5, 10, 20, 30):
        r60 = by_n.get(n, {}).get(60)
        r120 = by_n.get(n, {}).get(120)
        tr += (
            f"<tr><td><b>{n} 只</b></td>"
            f"{cell(r60, 'k')}{cell(r60, 'mean_pct')}{cell(r60, 'win_rate_pct')}{cell(r60, 'worst_pct')}{cell(r60, 'half2_mean_pct')}"
            f"{cell(r120, 'mean_pct')}{cell(r120, 'win_rate_pct')}{cell(r120, 'worst_pct')}{cell(r120, 'half2_mean_pct')}"
            f"</tr>"
        )
    return f"""
<div class='op-scroll'><table class='op-t'>
<tr><th rowspan='2'>持股数 N（等权）</th><th colspan='5' class='c'>持有 60 个交易日</th><th colspan='4' class='c'>持有 120 个交易日</th></tr>
<tr><th class='r'>期数</th><th class='r'>期均收益</th><th class='r'>胜率</th><th class='r'>最差</th><th class='r'>后半段均值</th><th class='r'>期均收益</th><th class='r'>胜率</th><th class='r'>最差</th><th class='r'>后半段均值</th></tr>
{tr}
</table></div>
<p class='op-note'>全部为「财务安全度」前 N 只等权。N=3 是最反直觉的一行：持股太集中时，60 日期均只剩 +0.1%、胜率 49%，甚至跑输全池等权——单票踩雷的方差会吞掉因子带来的那点优势。</p>"""


def _market_table(rep: Dict[str, Any]) -> str:
    mc = rep.get("market_compare") or {}
    if not mc:
        return ""
    names = {"A": "A 股池", "HK": "港股池", "US": "美股池"}
    tr = ""
    for mk in ("A", "HK", "US"):
        d = mc.get(mk) or {}
        pool, s10 = d.get("pool") or {}, d.get("safety10") or {}
        cells = f"<td><b>{names[mk]}</b></td>"
        for h in ("20", "60", "120"):
            p = pool.get(h) or {}
            s = s10.get(h) or {}
            cells += (
                f"<td class='r'>{_pct(p.get('mean_pct'))} <span class='muted'>/ {_pct(p.get('win_rate_pct'), sign=False)}</span></td>"
                f"<td class='r'><b class='{_cls(s.get('mean_pct'))}'>{_pct(s.get('mean_pct'))}</b> <span class='muted'>/ {_pct(s.get('win_rate_pct'), sign=False)}</span></td>"
            )
        tr += f"<tr>{cells}</tr>"
    return f"""
<div class='op-scroll'><table class='op-t' style='min-width:900px;'>
<tr><th rowspan='2'>市场</th><th colspan='2' class='c'>20 日</th><th colspan='2' class='c'>60 日</th><th colspan='2' class='c'>120 日</th></tr>
<tr><th class='r'>全池等权 均值 / 胜率</th><th class='r'>财务安全度 Top10 均值 / 胜率</th><th class='r'>全池等权 均值 / 胜率</th><th class='r'>财务安全度 Top10 均值 / 胜率</th><th class='r'>全池等权 均值 / 胜率</th><th class='r'>财务安全度 Top10 均值 / 胜率</th></tr>
{tr}
</table></div>
<p class='op-note'>整张页面的三套方案都只在 A 股池上做选择与验证；港股、美股的样本更薄（记录数约为 A 股的 1/4 与 1/5），只作风格对照，不构成对港美股的操作建议。</p>"""


def render_optimizer_page(rep: Dict[str, Any], updated_at: str = "") -> str:
    if not rep.get("ok"):
        body = _header("index.html", "返回首页", "策略优化实验室") + f"""
<style>{_EXTRA_CSS}</style>
<div class="op-wrap"><div class="op-h1">🧪 策略优化实验室</div>
<div class="op-warn">回测明细不可用：{_esc(str(rep.get('reason') or '未知原因'))}。请先运行 backtest_scores.py 生成 backtest/latest.json 后再重建站点。</div></div>"""
        return _page("策略优化实验室 · AlphaScope", body, "#0d9488")

    objectives = rep.get("objectives") or []
    colors = [("#dc2626", "#fee2e2"), ("#2563eb", "#dbeafe"), ("#059669", "#d1fae5")]
    plan_html = ""
    for i, o in enumerate(objectives):
        c, bg = colors[i % len(colors)]
        plan_html += _plan_card(o, c, bg, i + 1)

    findings = "".join(
        f"<div class='op-card'><h3>{_esc(f.get('title') or '')}</h3><p>{_esc(f.get('text') or '')}</p></div>"
        for f in (rep.get("findings") or [])
    )
    caveats = "".join(f"<li>{_esc(x)}</li>" for x in (rep.get("caveats") or []))

    body = _header("index.html", "返回首页", "策略优化实验室 · 收益 / 胜率 / 长期") + f"""
<style>{_EXTRA_CSS}</style>
<div class="op-wrap">
  <div class="op-h1">🧪 策略优化实验室</div>
  <div class="op-sub">用「点时间」真实回测回答三件事：收益最大怎么配、胜率最大怎么配、长期投资怎么配</div>
  <p class="op-lead">页面里的每一个数字，都来自本地回测明细：在 2025-09-01 → 2026-12-14 的 63 个检查点上，站在当天只用当时已公开的数据给每只股票打分，再记录之后 5/10/20/60/120 个交易日的真实涨跌。所以它不是在「用今天的财务数据去预测过去」，而是「当时能看到的东西，后来到底灵不灵」。<b>所有结论都是样本内统计，是筛选规则的依据，不是收益承诺。</b></p>
  <div class="op-warn">⚠ 先说清楚边界：样本只有约 15 个月；检查点每 5 个交易日一个，20/60/120 日的前瞻窗口高度重叠（120 日真正独立的窗口只有 2 段）；没有计交易成本、冲击成本与涨跌停约束；池子是自选池不是全市场。页面底部「口径与局限」把每一条都写明了，看结论前请先看它。</div>
  {_kpis(rep)}

  <div class="op-h2" style="--c:#0d9488;"><span class="bar"></span>🎯 三套目标方案<span class="tag">直接可用 · 含当前池名单</span></div>
  <p class="op-note">三套方案不是三个玄学因子，而是把同一个通过检验的方向（<b>财务安全度</b>：低负债、现金流好、商誉风险低）按「集中度 × 持有期」拆成三种用法：10 只 / 60 日追期望收益，20 只 / 60 日追胜率，30 只 / 120 日做长期低换手。每套都给样本内证据、操作纪律、当前 A 股池按规则选出的名单。</p>
  {plan_html}

  <div class="op-h2" style="--c:#7c3aed;"><span class="bar"></span>🔍 关键发现<span class="tag">数据自己说的</span></div>
  <div class="op-find">{findings}</div>

  <div class="op-h2" style="--c:#2563eb;"><span class="bar"></span>📈 持有期 vs 胜率<span class="tag">为什么劝你拿久一点</span></div>
  <p class="op-note">左边是全池等权（买一篮子）随持有期拉长的胜率；右边是单只股票（随机一只）随持有期拉长的胜率。差别一目了然：拉长期限不会让单只股票变「准」（单票胜率始终 45–47%），但会让一篮子股票的胜率从 55% 一路升到 77%——因为组合收益分布右偏，时间越长正收益的右尾越能兑现。</p>
  {_baseline_tables(rep)}

  <div class="op-h2" style="--c:#0891b2;"><span class="bar"></span>🧮 因子体检：谁真有横截面预测力<span class="tag">Spearman IC</span></div>
  <p class="op-note">把每个分数和它之后真实的涨跌幅逐日做秩相关：横截面排序能力（IC）和统计 t 值。看三件事：<b>综合评分</b> IC≈0（描述性）；<b>财务安全度</b>在 60 日正 IC 最强（+0.025，t=1.46，弱正）；<b>资金与催化</b>是显著负 IC（分越高后续越差）；<b>基本面质量</b>反而是负 IC（高分红/高质量股在这段样本里横截面涨幅靠后），但 120 日 Top10 组合均值仍有 +19.0%（全池 +17.5%）——IC 与组合均值是两个口径，都如实展示。</p>
  {_ic_table(rep)}

  <div class="op-h2" style="--c:#d97706;"><span class="bar"></span>🧾 完整模拟网格（A 股，Top10 等权）<span class="tag">11 信号 × 3 期限</span></div>
  <p class="op-note">这就是三套方案背后那张「考试总表」。重点看三列：<b>胜率</b>、<b>后半段均值</b>（后半段是否还活）、<b>稳健性</b>（期数≥20 且前后半段都为正才打 ✓）。灰色那三行（全池等权）是基准——选股规则如果连基准都跑不赢，就不该被当作选股用。</p>
  {_grid_table(rep)}

  <div class="op-h2" style="--c:#7c3aed;"><span class="bar"></span>🎛 持股数 N 的效应<span class="tag">分散不是口号</span></div>
  <p class="op-note">同样的「财务安全度」因子，只改等权持股数量 N：3 只是灾难，5 只勉强，10–30 只才稳定。这解释了为什么「胜率最大」方案把 10 只换成了 20 只：不是因子变强了，是波动被摊薄了。</p>
  {_size_table(rep)}

  <div class="op-h2" style="--c:#059669;"><span class="bar"></span>🌏 分市场对照<span class="tag">同一规则换个池子灵不灵</span></div>
  {_market_table(rep)}

  <div class="op-lim">
    <h3>⚠ 口径与局限（先看再信）</h3>
    <ol>{caveats}</ol>
  </div>
  <div class="op-foot">数据源：本地 backtest/latest.json（点时间回测明细，{_esc(str((rep.get('sample') or {}).get('start') or ''))} → {_esc(str((rep.get('sample') or {}).get('end') or ''))}）· 当前持仓来自最新一期研报快照 · 页面生成时间 {_esc(updated_at or '')}。<br>本页为量化统计与规则说明，不构成投资建议。历史规律随时可能失效，任何方案都要配合仓位控制与定期复盘。</div>
</div>
"""
    return _page("策略优化实验室 · AlphaScope", body, "#0d9488")