"""策略实验室页面：价格类策略的回测结果 + 信号类策略的当前命中清单。

页面刻意把两类策略分开放：能真回测的放一块，不能回测的放另一块并写明原因，
避免把「今天的财务数据」伪装成「过去半年的选股能力」。
"""

from __future__ import annotations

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
@media (max-width:720px){.st-h1{font-size:21px;}.st-kpi .v{font-size:17px;}}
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

    body = f"""
{_header("index.html", "返回首页", "策略实验室")}
<style>{_EXTRA_CSS}</style>
<div class="st-wrap">
  <h1 class="st-h1">策略实验室</h1>
  <p class="st-lead">
    开源项目里的选股思路，多数是先有规则、后有回测。这一页把两类东西分开摆：
    <b>只用价格与成交量</b>的策略可以严格按「截至当期」的数据重算，因此能给出无前视偏差的历史表现；
    <b>依赖财务快照或事件</b>的策略没有历史数据可用，只给当前命中清单，并在卡片里写明「未回测」。
  </p>
  <div style="margin-top:10px;background:#f0fdfa;border:1px solid #99f6e4;border-radius:10px;padding:9px 14px;font-size:12.5px;line-height:1.7;color:#115e59;max-width:900px;">
    🧪 想看「收益最大 / 胜率最大 / 长期投资」三套目标方案，以及每条规则的 IC、前后半段检验与持股数效应？
    <a href="optimizer.html" style="font-weight:800;color:#0f766e;">进入策略优化实验室 ›</a>
  </div>
  <div class="st-kpis">{kpi_html}</div>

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
    return _page("策略实验室 · AlphaScope", body, "#7c3aed")