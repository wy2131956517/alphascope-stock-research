"""历史评分快照与事后对账页。

回答两个问题：
  1. 系统上次说某只股票短线 80 分、现在 45 分——分变了没有？（评分变迁）
  2. 上次给 A 档的那批，后来到底涨没涨？（按档位对账）
"""

from __future__ import annotations

from html import escape as _esc
from typing import Any, Dict, List, Optional

from .sector_site import _header, _page

_HMETA = {
    "short": {"name": "短期博弈", "color": "#dc2626"},
    "mid": {"name": "中期波段", "color": "#2563eb"},
    "long": {"name": "长期价值", "color": "#059669"},
}
_GRADES = ("A", "B", "C", "D")
_GCLS = {"A": "gA", "B": "gB", "C": "gC", "D": "gD"}

_CSS = """
.hs-wrap{max-width:1240px;margin:0 auto;padding:26px 22px 60px;}
.hs-h1{font-size:26px;font-weight:800;letter-spacing:-.4px;margin:6px 0 8px;}
.hs-lead{font-size:13.5px;line-height:1.75;color:#475569;max-width:960px;}
.hs-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin:20px 0 10px;}
.hs-kpi{background:#fff;border:1px solid #e6eaf2;border-radius:14px;padding:14px 16px;box-shadow:0 1px 2px rgba(15,23,42,.04);border-top:3px solid var(--c,#2563eb);}
.hs-kpi .k{font-size:11.5px;color:#64748b;font-weight:700;letter-spacing:.3px;}
.hs-kpi .v{font-size:20px;font-weight:800;margin-top:6px;color:#0f172a;}
.hs-kpi .n{font-size:11.5px;color:#94a3b8;margin-top:4px;line-height:1.5;}
.hs-warn{background:#fffbeb;border:1px solid #fde68a;border-radius:12px;padding:12px 16px;font-size:12.5px;line-height:1.75;color:#78350f;margin:16px 0 4px;}
.hs-h2{font-size:18px;font-weight:800;margin:34px 0 8px;display:flex;align-items:center;gap:9px;flex-wrap:wrap;}
.hs-h2 .bar{width:4px;height:18px;border-radius:2px;background:var(--c,#2563eb);}
.hs-h2 .tag{font-size:11.5px;font-weight:600;color:#64748b;background:#eef2f8;padding:2px 8px;border-radius:999px;}
.hs-card{background:#fff;border:1px solid #e6eaf2;border-radius:14px;padding:14px 18px;box-shadow:0 1px 2px rgba(15,23,42,.04);margin-bottom:14px;}
.hs-card h4{margin:0 0 10px;font-size:13px;font-weight:800;color:#334155;}
table.hs-t{border-collapse:collapse;width:100%;font-size:12.5px;}
table.hs-t th{background:#f7f9fc;color:#64748b;font-weight:700;text-align:left;padding:9px 10px;white-space:nowrap;border-bottom:1px solid #e6eaf2;}
table.hs-t td{padding:9px 10px;border-bottom:1px solid #f1f4f9;vertical-align:middle;}
table.hs-t tr:last-child td{border-bottom:none;}
table.hs-t td.r{text-align:right;font-variant-numeric:tabular-nums;}
.hs-scroll{overflow-x:auto;}
.hs-g{display:inline-block;font-size:10.5px;font-weight:800;padding:1px 6px;border-radius:5px;margin-right:4px;}
.gA{background:#fee2e2;color:#b91c1c;}
.gB{background:#dbeafe;color:#1d4ed8;}
.gC{background:#fef3c7;color:#b45309;}
.gD{background:#e2e8f0;color:#475569;}
.hs-up{color:#dc2626;font-weight:700;}
.hs-down{color:#059669;font-weight:700;}
.hs-nm{font-weight:800;color:#0f172a;text-decoration:none;}
.hs-sub{font-size:11px;color:#94a3b8;}
.hs-2col{display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:12px;}
.hs-foot{font-size:11.5px;color:#94a3b8;margin-top:22px;}
.hs-pill{display:inline-block;font-size:11.5px;font-weight:700;padding:2px 9px;border-radius:999px;background:#f1f5f9;color:#475569;margin-left:6px;}
"""


def _f(v: Optional[float], d: int = 1) -> str:
    if v is None:
        return "—"
    try:
        return f"{float(v):.{d}f}"
    except (TypeError, ValueError):
        return "—"


def _pct(v: Optional[float]) -> str:
    if v is None:
        return "—"
    s = f"{float(v):+.2f}%"
    cls = "hs-up" if float(v) > 0 else ("hs-down" if float(v) < 0 else "")
    return f'<span class="{cls}">{s}</span>'


def _signed(v: Optional[float]) -> str:
    if v is None:
        return "—"
    x = float(v)
    cls = "hs-up" if x > 0 else ("hs-down" if x < 0 else "")
    return f'<span class="{cls}">{x:+.1f}</span>'


def render_history_page(history: Dict[str, Any], summary: Dict[str, Any], updated_at: str) -> str:
    dates = summary.get("dates") or []
    n_days = len(dates)
    first = dates[0] if dates else None
    last = dates[-1] if dates else None

    kpis = "".join(
        [
            f'<div class="hs-kpi" style="--c:#2563eb;"><div class="k">已存快照</div><div class="v num">{n_days} 天</div>'
            f'<div class="n">{_esc(first["date"]) if first else "—"} → {_esc(last["date"]) if last else "—"}</div></div>',
            f'<div class="hs-kpi" style="--c:#dc2626;"><div class="k">最新快照标的数</div><div class="v num">{last["n"] if last else 0}</div>'
            f'<div class="n">最新更新 {_esc(last["updated_at"] if last else updated_at)}</div></div>',
            f'<div class="hs-kpi" style="--c:#059669;"><div class="k">最新一日三视角均分</div>'
            f'<div class="v num">{_f(last["avg_short"]) if last else "—"} / {_f(last["avg_mid"]) if last else "—"} / {_f(last["avg_long"]) if last else "—"}</div>'
            f'<div class="n">短期 / 中期 / 长期</div></div>',
        ]
    )

    # 时间线
    tl_rows = []
    for t in reversed(dates):
        tl_rows.append(
            "<tr>"
            f'<td><b>{_esc(t["date"])}</b></td>'
            f'<td class="r num">{t["n"]}</td>'
            f'<td class="r num">{_f(t.get("avg_overall"))}</td>'
            f'<td class="r num">{_f(t.get("avg_short"))}</td>'
            f'<td class="r num">{_f(t.get("avg_mid"))}</td>'
            f'<td class="r num">{_f(t.get("avg_long"))}</td>'
            f'<td class="hs-sub">{_esc(str(t.get("updated_at") or ""))}</td>'
            "</tr>"
        )
    timeline = (
        '<div class="hs-card"><h4>每日快照（同一日多次构建只保留最后一次）</h4><div class="hs-scroll">'
        '<table class="hs-t"><thead><tr><th>日期</th><th class="r">标的数</th><th class="r">综合均分</th>'
        '<th class="r">短期均分</th><th class="r">中期均分</th><th class="r">长期均分</th><th>写入时间</th></tr></thead>'
        f'<tbody>{"".join(tl_rows)}</tbody></table></div></div>'
    )

    # 对账
    recon_html = ""
    for r in summary.get("reconcile") or []:
        hz = r.get("horizons") or {}
        cols = [hk for hk in ("short", "mid", "long") if hk in hz]
        head = "".join(
            f'<th class="r" colspan="2">{_HMETA[hk]["name"]}（收益 / 只数）</th>' for hk in cols
        )
        body_rows = []
        for g in _GRADES:
            cells = []
            for hk in cols:
                bb = next((x for x in hz[hk].get("buckets", []) if x["grade"] == g), None)
                if bb and bb.get("n"):
                    cells.append(f'<td class="r num">{_pct(bb["avg_ret"])}</td><td class="r num">{bb["n"]}</td>')
                else:
                    cells.append('<td class="r num">—</td><td class="r num">0</td>')
            body_rows.append(f'<tr><td><span class="hs-g {_GCLS[g]}">{g}</span></td>{"".join(cells)}</tr>')
        spread = "".join(
            f'<td class="r" colspan="2">{("<b>" + _pct(hz[hk]["spread_ad"]) + "</b>") if hz[hk].get("spread_ad") is not None else "—"}</td>'
            for hk in cols
        )
        body_rows.append(f'<tr><td class="hs-sub">A−D 组差</td>{spread}</tr>')
        recon_html += (
            f'<div class="hs-card"><h4>{_esc(r["date"])} 快照 → {_esc(r["to"])} 现价，按当天档位分组</h4>'
            f'<div class="hs-scroll"><table class="hs-t"><thead><tr><th>档位</th>{head}</tr></thead>'
            f'<tbody>{"".join(body_rows)}</tbody></table></div></div>'
        )
    if not recon_html:
        recon_html = '<div class="hs-card hs-sub">只有一天快照，还没有可对账的「之后」；明天之后再来看。</div>'

    # 评分变迁
    movers = summary.get("movers") or {}
    movers_html = '<div class="hs-card hs-sub">需要至少两天快照才能比较评分变化。</div>'
    if movers.get("deltas"):
        def _mv_table(rows: List[Dict[str, Any]]) -> str:
            tr = "".join(
                "<tr>"
                f'<td><a class="hs-nm" href="{_esc(r.get("report_href") or "#")}">{_esc(r.get("name") or "")}</a>'
                f'<div class="hs-sub">{_esc(str(r.get("symbol") or ""))} · {_esc(str(r.get("market") or ""))}</div></td>'
                f'<td class="r num">{_f(r.get("h_short"))}</td>'
                f'<td class="r num">{_signed(r.get("d_short"))}</td>'
                f'<td class="r num">{_signed(r.get("d_mid"))}</td>'
                f'<td class="r num">{_signed(r.get("d_long"))}</td>'
                "</tr>"
                for r in rows
            )
            return (
                '<table class="hs-t"><thead><tr><th>标的</th><th class="r">短期分</th><th class="r">Δ短期</th>'
                '<th class="r">Δ中期</th><th class="r">Δ长期</th></tr></thead>'
                f'<tbody>{tr}</tbody></table>'
            )

        movers_html = (
            f'<div class="hs-2col">'
            f'<div class="hs-card"><h4>短期分上升最多（{_esc(movers.get("prev", ""))} → {_esc(movers.get("date", ""))}）</h4>'
            f'<div class="hs-scroll">{_mv_table(movers.get("up") or [])}</div></div>'
            f'<div class="hs-card"><h4>短期分下降最多（{_esc(movers.get("prev", ""))} → {_esc(movers.get("date", ""))}）</h4>'
            f'<div class="hs-scroll">{_mv_table(movers.get("down") or [])}</div></div></div>'
        )

    body = f"""
{_header("index.html", "返回工作台", "历史复盘")}
<style>{_CSS}</style>
<div class="hs-wrap">
  <h1 class="hs-h1">历史评分快照 · 事后对账</h1>
  <p class="hs-lead">
    每次重建站点，系统把当天的<b>综合分</b>与<b>三视角分（短期博弈 / 中期波段 / 长期价值）</b>按天存档到 <code>docs/history/</code>。
    存档之后才能回答两个问题：一只股票的评分是不是在变；上一次给了 A 档的那批股票，后面到底涨了没有。
    这一页就是拿历史快照的档位去对最新的真实价格。
  </p>
  <div class="hs-kpis">{kpis}</div>
  <div class="hs-warn">
    <b>样本还很少：</b>现在只有 {n_days} 天快照，对账里的收益只是「{_esc(first["date"]) if first else "—"} → {_esc(last["date"]) if last else "—"}」这一段的涨跌，
    样本量与窗口都远不够做统计显著性检验；它的用途是<b>纵向留痕</b>——日子长了，A 档与 D 档的收益差会自己说话。
  </div>

  <h2 class="hs-h2" style="--c:#2563eb;"><span class="bar"></span>一、快照时间线</h2>
  {timeline}

  <h2 class="hs-h2" style="--c:#dc2626;"><span class="bar"></span>二、按档位的事后对账 <span class="tag">说了之后涨没涨</span></h2>
  {recon_html}

  <h2 class="hs-h2" style="--c:#059669;"><span class="bar"></span>三、评分变迁 <span class="tag">最新 vs 上一快照</span></h2>
  {movers_html}

  <div class="hs-foot">页面由本地量化引擎静态生成 · 数据来自 docs/history/ 每日快照 · 更新于 {_esc(updated_at)}</div>
</div>
"""
    return _page("历史复盘 · AlphaScope", body)