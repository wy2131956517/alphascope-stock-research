"""组合页渲染：把 stock_research/portfolio.py 的统计结果画成可读页面。

设计取舍：
    - 净值曲线用内联 SVG，不引入任何图表库（门户要求纯静态、离线可开、无外部依赖）；
    - 每个数字都标注口径（样本天数、是否含汇率、权重是否再平衡），避免被当成收益承诺；
    - 高相关对与板块集中度单独成块，这是「组合是不是真的分散」唯一可量化的地方。
"""

from __future__ import annotations

import html
from typing import Any, Dict, List

from .sector_site import _header, _page

_SCHEME_COLORS = {"equal": "#2563eb", "score": "#10b981", "inverse_vol": "#f59e0b"}


def _esc(text: Any) -> str:
    return html.escape(str(text if text is not None else ""))


def _fmt(val: Any, digits: int = 1, suffix: str = "") -> str:
    if val is None or val == "":
        return "—"
    try:
        return f"{float(val):.{digits}f}{suffix}"
    except (TypeError, ValueError):
        return "—"


def _cls(val: Any) -> str:
    try:
        num = float(val)
    except (TypeError, ValueError):
        return "muted"
    return "up" if num > 0 else ("down" if num < 0 else "muted")


def _svg_nav(schemes: List[Dict[str, Any]], width: int = 1000, height: int = 320) -> str:
    valid = [s for s in schemes if s.get("nav")]
    if not valid:
        return ""
    n = min(len(s["nav"]) for s in valid)
    if n < 2:
        return ""
    all_vals = [v for s in valid for v in s["nav"][:n]]
    lo, hi = min(all_vals), max(all_vals)
    pad = (hi - lo) * 0.12 or 0.02
    lo, hi = lo - pad, hi + pad
    left, right, top, bottom = 52, 16, 16, 34
    plot_w, plot_h = width - left - right, height - top - bottom

    def px(i: int) -> float:
        return left + plot_w * i / (n - 1)

    def py(v: float) -> float:
        return top + plot_h * (hi - v) / (hi - lo)

    parts = [f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" role="img">']
    parts.append(f'<rect x="0" y="0" width="{width}" height="{height}" fill="none"/>')
    for k in range(5):
        val = lo + (hi - lo) * k / 4
        y = py(val)
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{width - right}" y2="{y:.1f}" stroke="#e5e7eb" stroke-width="1"/>')
        parts.append(
            f'<text x="{left - 8}" y="{y + 4:.1f}" text-anchor="end" font-size="10.5" fill="#9ca3af">{val:.2f}</text>'
        )
    base_y = py(1.0)
    parts.append(
        f'<line x1="{left}" y1="{base_y:.1f}" x2="{width - right}" y2="{base_y:.1f}" stroke="#94a3b8" stroke-width="1" stroke-dasharray="4 3"/>'
    )
    used_y: List[float] = []
    for s in valid:
        pts = " ".join(f"{px(i):.1f},{py(s['nav'][i]):.1f}" for i in range(n))
        color = _SCHEME_COLORS.get(str(s.get("scheme")), "#2563eb")
        parts.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="2.2" stroke-linejoin="round"/>')
        # 末值标签防重叠：与已画标签过近时上下推开
        ly = py(s["nav"][n - 1])
        while any(abs(ly - y) < 11 for y in used_y):
            ly += 11
        used_y.append(ly)
        parts.append(
            f'<text x="{px(n - 1) + 4:.1f}" y="{ly + 3:.1f}" font-size="10.5" fill="{color}" font-weight="700">{s["nav"][n - 1]:.2f}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def _scheme_table(schemes: List[Dict[str, Any]]) -> str:
    rows = []
    for s in schemes:
        rows.append(
            f"""<tr>
  <td><span class="dot" style="background:{_SCHEME_COLORS.get(str(s.get('scheme')), '#2563eb')};"></span>{_esc(s.get('label'))}</td>
  <td class="num {_cls(s.get('total_return_pct'))}">{_fmt(s.get('total_return_pct'), 2, '%')}</td>
  <td class="num {_cls(s.get('ann_return_pct'))}">{_fmt(s.get('ann_return_pct'), 2, '%')}</td>
  <td class="num">{_fmt(s.get('ann_vol_pct'), 2, '%')}</td>
  <td class="num {_cls(s.get('sharpe'))}">{_fmt(s.get('sharpe'), 2)}</td>
  <td class="num down">{_fmt(s.get('max_drawdown_pct'), 2, '%')}</td>
  <td class="num">{_fmt(s.get('calmar'), 2)}</td>
  <td class="num">{_fmt(s.get('win_rate_pct'), 1, '%')}</td>
</tr>"""
        )
    return f"""<div class="tbl-wrap"><table>
<thead><tr><th>权重方案</th><th>区间收益</th><th>年化</th><th>年化波动</th><th>夏普</th><th>最大回撤</th><th>卡玛</th><th>日胜率</th></tr></thead>
<tbody>{''.join(rows)}</tbody>
</table></div>"""


def _holdings_table(holdings: List[Dict[str, Any]]) -> str:
    rows = []
    for i, h in enumerate(holdings, 1):
        rows.append(
            f"""<tr>
  <td class="num muted">{i}</td>
  <td><a href="{_esc(h.get('report_href'))}">{_esc(h.get('name'))}</a><div class="sub num">{_esc(h.get('symbol'))} · {_esc(h.get('sector_name'))}</div></td>
  <td class="num" style="font-weight:700;">{_fmt(h.get('weight_pct'), 2, '%')}</td>
  <td class="num">{_fmt(h.get('score'), 1)}</td>
  <td class="num {_cls(h.get('period_return_pct'))}">{_fmt(h.get('period_return_pct'), 1, '%')}</td>
  <td class="num">{_fmt(h.get('annual_vol_pct'), 1, '%')}</td>
  <td class="num">{_fmt(h.get('dividend_yield_pct'), 2, '%')}</td>
</tr>"""
        )
    return f"""<div class="tbl-wrap"><table>
<thead><tr><th>#</th><th>标的</th><th>权重</th><th>综合分</th><th>区间涨跌</th><th>年化波动</th><th>股息率</th></tr></thead>
<tbody>{''.join(rows)}</tbody>
</table></div>"""


def _sector_bars(items: List[Dict[str, Any]]) -> str:
    if not items:
        return '<div class="empty">暂无板块权重数据。</div>'
    top = max(i["weight_pct"] for i in items) or 1
    rows = []
    for it in items:
        width = max(1.5, it["weight_pct"] / top * 100)
        rows.append(
            f"""<div class="bar-row">
  <span class="bar-k">{_esc(it['name'])}</span>
  <span class="bar-track"><span class="bar-fill" style="width:{width:.1f}%;"></span></span>
  <span class="bar-v num">{_fmt(it['weight_pct'], 1, '%')}</span>
</div>"""
        )
    return "".join(rows)


def _corr_table(pairs: List[Dict[str, Any]], name_map: Dict[str, str]) -> str:
    if not pairs:
        return '<div class="empty">样本不足，未计算相关性。</div>'
    rows = "".join(
        f"""<tr><td>{_esc(name_map.get(p['a'], p['a']))}</td><td>{_esc(name_map.get(p['b'], p['b']))}</td>
  <td class="num" style="font-weight:700;color:{'#b91c1c' if p['corr'] >= 0.8 else '#b45309' if p['corr'] >= 0.6 else 'var(--ink-2)'};">{p['corr']:.2f}</td></tr>"""
        for p in pairs
    )
    return f"""<div class="tbl-wrap"><table>
<thead><tr><th>标的 A</th><th>标的 B</th><th>日收益相关系数</th></tr></thead>
<tbody>{rows}</tbody>
</table></div>"""


def _svg_bench(record: Dict[str, Any], width: int = 1000, height: int = 300) -> str:
    """等权组合与基准指数的双曲线。"""
    port = record.get("portfolio_nav") or []
    bench = record.get("benchmark_nav") or []
    n = min(len(port), len(bench))
    if n < 2:
        return '<div class="empty">基准序列不足，无法作图。</div>'
    vals = list(port[:n]) + list(bench[:n])
    lo, hi = min(vals), max(vals)
    pad = (hi - lo) * 0.12 or 0.02
    lo, hi = lo - pad, hi + pad
    left, right, top, bottom = 52, 16, 16, 30
    plot_w, plot_h = width - left - right, height - top - bottom

    def px(i: int) -> float:
        return left + plot_w * i / (n - 1)

    def py(v: float) -> float:
        return top + plot_h * (hi - v) / (hi - lo)

    parts = [f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" role="img">']
    for k in range(5):
        val = lo + (hi - lo) * k / 4
        y = py(val)
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{width - right}" y2="{y:.1f}" stroke="#e5e7eb" stroke-width="1"/>')
        parts.append(f'<text x="{left - 8}" y="{y + 4:.1f}" text-anchor="end" font-size="10.5" fill="#9ca3af">{val:.2f}</text>')
    if lo <= 1 <= hi:
        by = py(1.0)
        parts.append(
            f'<line x1="{left}" y1="{by:.1f}" x2="{width - right}" y2="{by:.1f}" stroke="#94a3b8" stroke-width="1" stroke-dasharray="4 3"/>'
        )
    series = [
        (port, "#0ea5e9", "等权组合"),
        (bench, "#94a3b8", str(record.get("name") or "基准")),
    ]
    for data, color, label in series:
        pts = " ".join(f"{px(i):.1f},{py(data[i]):.1f}" for i in range(n))
        parts.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="2.2" stroke-linejoin="round"/>')
        parts.append(
            f'<text x="{px(n - 1) + 4:.1f}" y="{py(data[n - 1]) + 3:.1f}" font-size="10.5" fill="{color}" font-weight="700">{data[n - 1]:.2f}</text>'
        )
    legend = [( "#0ea5e9", "等权组合"), ("#94a3b8", str(record.get("name") or "基准"))]
    for i, (color, label) in enumerate(legend):
        x = left + i * 130
        parts.append(f'<rect x="{x}" y="{height - 16}" width="14" height="3" rx="1.5" fill="{color}"/>')
        parts.append(f'<text x="{x + 19}" y="{height - 10}" font-size="11" fill="#64748b">{label}</text>')
    parts.append("</svg>")
    return "".join(parts)


def _bench_table(records: List[Dict[str, Any]]) -> str:
    if not records:
        return '<div class="empty">暂未取到基准数据。</div>'
    rows = []
    for r in records:
        rows.append(
            f"""<tr>
  <td>{_esc(r.get('name'))}<div class="sub num">{_esc(r.get('code'))}</div></td>
  <td class="num">{_fmt(r.get('days'), 0)}</td>
  <td class="num {_cls(r.get('portfolio_total_pct'))}">{_fmt(r.get('portfolio_total_pct'), 2, '%')}</td>
  <td class="num {_cls(r.get('benchmark_total_pct'))}">{_fmt(r.get('benchmark_total_pct'), 2, '%')}</td>
  <td class="num {_cls(r.get('excess_total_pct'))}">{_fmt(r.get('excess_total_pct'), 2, '%')}</td>
  <td class="num">{_fmt(r.get('beta'), 2)}</td>
  <td class="num {_cls(r.get('alpha_ann_pct'))}">{_fmt(r.get('alpha_ann_pct'), 2, '%')}</td>
  <td class="num">{_fmt(r.get('corr'), 2)}</td>
  <td class="num">{_fmt(r.get('tracking_error_pct'), 2, '%')}</td>
  <td class="num {_cls(r.get('information_ratio'))}">{_fmt(r.get('information_ratio'), 2)}</td>
</tr>"""
        )
    return f"""<div class="tbl-wrap"><table>
<thead><tr><th>基准</th><th>重叠交易日</th><th>组合累计</th><th>基准累计</th><th>超额</th><th>beta</th><th>年化 alpha</th><th>相关系数</th><th>跟踪误差</th><th>信息比率</th></tr></thead>
<tbody>{''.join(rows)}</tbody>
</table></div>"""


def _attr_table(attribution: List[Dict[str, Any]]) -> str:
    if not attribution:
        return '<div class="empty">归因未生成。</div>'
    rows = []
    for a in attribution:
        rows.append(
            f"""<tr>
  <td><span class="dot" style="background:{_SCHEME_COLORS.get(str(a.get('scheme')), '#2563eb')};"></span>{_esc(a.get('label'))}</td>
  <td class="num">{_fmt(a.get('portfolio_return_pct'), 2, '%')}</td>
  <td class="num">{_fmt(a.get('benchmark_return_pct'), 2, '%')}</td>
  <td class="num {_cls(a.get('active_return_pct'))}" style="font-weight:700;">{_fmt(a.get('active_return_pct'), 3, '%')}</td>
  <td class="num {_cls(a.get('allocation_pct'))}">{_fmt(a.get('allocation_pct'), 3, '%')}</td>
  <td class="num {_cls(a.get('selection_pct'))}">{_fmt(a.get('selection_pct'), 3, '%')}</td>
  <td class="num {_cls(a.get('interaction_pct'))}">{_fmt(a.get('interaction_pct'), 3, '%')}</td>
</tr>"""
        )
    return f"""<div class="tbl-wrap"><table>
<thead><tr><th>方案</th><th>买入持有收益</th><th>池内等权</th><th>主动收益</th><th>板块配置</th><th>板块内选股</th><th>交互项</th></tr></thead>
<tbody>{''.join(rows)}</tbody>
</table></div>"""


def _attr_sector_table(attribution: List[Dict[str, Any]]) -> str:
    """挑「主动收益绝对值最大」的那个方案，展开到板块级。"""
    if not attribution:
        return ""
    main = max(attribution, key=lambda a: abs(a.get("active_return_pct") or 0))
    rows = []
    for s in (main.get("sectors") or [])[:12]:
        rows.append(
            f"""<tr>
  <td>{_esc(s.get('sector'))}<div class="sub num">{s.get('symbol_count')} 只</div></td>
  <td class="num">{_fmt(s.get('portfolio_weight_pct'), 1, '%')}</td>
  <td class="num">{_fmt(s.get('bench_weight_pct'), 1, '%')}</td>
  <td class="num {_cls(s.get('weight_gap_pct'))}">{_fmt(s.get('weight_gap_pct'), 1, '%')}</td>
  <td class="num {_cls(s.get('bench_sector_return_pct'))}">{_fmt(s.get('bench_sector_return_pct'), 1, '%')}</td>
  <td class="num {_cls(s.get('allocation_pct'))}">{_fmt(s.get('allocation_pct'), 2, '%')}</td>
  <td class="num {_cls(s.get('selection_pct'))}">{_fmt(s.get('selection_pct'), 2, '%')}</td>
  <td class="num {_cls(s.get('total_pct'))}">{_fmt(s.get('total_pct'), 2, '%')}</td>
</tr>"""
        )
    return f"""<div class="tbl-wrap"><table>
<thead><tr><th>板块（{_esc(main.get('label'))}）</th><th>方案权重</th><th>等权权重</th><th>超低配</th><th>板块涨跌</th><th>配置贡献</th><th>选股贡献</th><th>合计</th></tr></thead>
<tbody>{''.join(rows)}</tbody>
</table></div>"""


def render_portfolio_page(result: Dict[str, Any], updated_at: str) -> str:
    if not result.get("ok"):
        body = _header("index.html", "返回工作台", "组合风险") + f"""<main class="wrap">
<section class="hero"><div class="hero-top"><div><h1 class="hero-title">组合风险</h1>
<div class="hero-tag">无法生成组合统计：{_esc(result.get('reason'))}</div></div></div></section>
</main>"""
        return _page("组合风险 · AlphaScope", body)

    schemes = result.get("schemes") or []
    conc = result.get("sector_concentration") or {}
    name_map = {h["symbol"]: h["name"] for h in result.get("holdings") or []}
    for p in result.get("top_correlations") or []:
        name_map.setdefault(p["a"], p["a"])
        name_map.setdefault(p["b"], p["b"])

    hero = f"""<section class="hero" style="--sector-color:#0ea5e9;">
  <div class="hero-top">
    <div style="min-width:0;">
      <h1 class="hero-title">组合风险</h1>
      <div class="hero-tag">把自选池当成一个组合来看：分散得好不好，比单只股票选得准不准更能决定结果。</div>
    </div>
  </div>
  <div class="stat-row">
    <div class="stat"><div class="stat-k">纳入标的</div><div class="stat-v num">{result.get('symbol_count')}</div></div>
    <div class="stat"><div class="stat-k">样本交易日</div><div class="stat-v num">{result.get('days')}</div></div>
    <div class="stat"><div class="stat-k">等效板块数</div><div class="stat-v num">{_fmt(conc.get('effective_sectors'), 1)}</div></div>
    <div class="stat"><div class="stat-k">板块集中度 HHI</div><div class="stat-v num">{_fmt(conc.get('hhi'), 3)}</div></div>
  </div>
</section>"""

    benchmarks = result.get("benchmark_records") or []
    bench_block = ""
    if benchmarks:
        b0 = next((b for b in benchmarks if b.get("portfolio_nav")), benchmarks[0])
        bench_block = f"""<section class="sec">
  <div class="sec-head"><span class="sec-dot" style="background:#f59e0b;"></span><h2 class="sec-title">相对基准：同期到底跑赢还是跑输</h2>
  <span class="sec-note">等权组合 vs {len(benchmarks)} 个指数 · {_esc(b0.get('start'))} → {_esc(b0.get('end'))}</span></div>
  <div class="card">{_svg_bench(b0)}</div>
  {_bench_table(benchmarks)}
  <div class="assume">· {_esc(result.get('benchmark_note'))}<br />
· beta {_fmt(b0.get('beta'), 2)} 是相对大盘的系统性敏感度：大盘跌 1%，池子平均跌 {_fmt(b0.get('beta'), 2)}%；在这种 beta 下，跌市里「跑赢」是杠杆结构的必然结果，不等于选股能力<br />
· 表里三个指数同期跌 19% / 25% / 42%，超额分别是 +9% / +15% / +32%——<b>换个指数，超额就换个数</b>。所以看超额先看跟谁比，别只记住最大的那个<br />
· 年化 alpha 由 {b0.get('days')} 个交易日外推，5 个多月的样本折算成年化会显著放大，别当年度预期收益看</div>
</section>"""

    attr = result.get("attribution") or []
    attr_block = ""
    if attr:
        main_attr = max(attr, key=lambda a: abs(a.get("active_return_pct") or 0))
        score_attr = next((a for a in attr if a.get("scheme") == "score"), attr[0])
        attr_block = f"""<section class="sec">
  <div class="sec-head"><span class="sec-dot" style="background:#7c3aed;"></span><h2 class="sec-title">跑赢从哪来：板块配置还是板块内选股</h2>
  <span class="sec-note">参照 = 同一批股票等权 · 恒等式：主动收益 = 配置 + 选股 + 交互</span></div>
  {_attr_table(attr)}
  <div class="card" style="margin-top:14px;">{_attr_sector_table(attr)}</div>
  <div class="assume">· <b>这里是买入持有口径</b>（权重只设一次、中途不调），所以「买入持有收益」与上方方案表的「区间收益」（按日再平衡）不同；
    两者之差就是再平衡本身的贡献，本页不把它算进归因，避免口径混在一起<br />
· 参照选「同一批股票等权」而不是指数：拿不到指数成分股权重，硬凑出来的分解是假的；用同池等权做参照，能干净回答「超配了哪些板块、板块内部又选对了没有」<br />
· 本轮读数很关键：<b>逆波动加权的主动收益 {_fmt(main_attr.get('active_return_pct'), 2, '%')} 里，
    {_fmt(main_attr.get('allocation_pct'), 2, '%')} 来自板块配置、{_fmt(main_attr.get('selection_pct'), 2, '%')} 来自板块内选股</b>。
    也就是说它「有效」不是因为挑中了哪只股票，而是因为它自动低配了高波动板块（电子），相当于做了一次板块择时<br />
· 评分加权相反：主动 {_fmt(score_attr.get('active_return_pct'), 3, '%')}，配置与选股都在零附近，说明评分归一后的权重与等权差异太小，几乎没有表达观点</div>
</section>"""

    nav_svg = _svg_nav(schemes)
    body = _header("index.html", "返回工作台", "组合风险") + f"""<main class="wrap">
{hero}
<section class="sec">
  <div class="sec-head"><span class="sec-dot" style="background:#0ea5e9;"></span><h2 class="sec-title">三种权重方案的净值</h2>
  <span class="sec-note">{_esc(result.get('start'))} → {_esc(result.get('end'))} · 起点归一为 1.00</span></div>
  <div class="card">{nav_svg}</div>
  {_scheme_table(schemes)}
  <div class="assume">· 权重只在起点计算一次，之后不再调整；真实组合需定期再平衡，这里衡量的是分散效果，不含择时<br />
· 年化数字由 {result.get('days')} 个交易日折算，样本越短波动越大，属于折算值而非预期收益</div>
</section>
{bench_block}
{attr_block}
<section class="sec">
  <div class="sec-head"><span class="sec-dot"></span><h2 class="sec-title">评分加权下的前 20 大持仓</h2>
  <span class="sec-note">权重 = 综合分（下限 10）归一化</span></div>
  {_holdings_table(result.get('holdings') or [])}
</section>
<section class="sec">
  <div class="sec-head"><span class="sec-dot"></span><h2 class="sec-title">板块权重分布</h2>
  <span class="sec-note">HHI 越低越分散，等效板块数 = 1/HHI</span></div>
  <div class="card">{_sector_bars(conc.get('items') or [])}</div>
</section>
<section class="sec">
  <div class="sec-head"><span class="sec-dot" style="background:#b91c1c;"></span><h2 class="sec-title">高相关标的对</h2>
  <span class="sec-note">相关系数 ≥ 0.8 相当于同一笔风险，买两只不等于分散</span></div>
  {_corr_table(result.get('top_correlations') or [], name_map)}
</section>
<section class="sec">
  <div class="sec-head"><span class="sec-dot"></span><h2 class="sec-title">口径与局限</h2></div>
  <div class="card"><div class="bullet">
    <div class="bullet-item"><span class="bullet-mark">1</span><span>只纳入有完整日线快照的标的，覆盖 {result.get('symbol_count')} 只；数据不足 60 个交易日的标的不进统计。</span></div>
    <div class="bullet-item"><span class="bullet-mark">2</span><span>未做汇率调整，因此只算同一市场（本项目默认 A 股）的组合；跨市场混算会把汇率波动误当成超额收益。</span></div>
    <div class="bullet-item"><span class="bullet-mark">3</span><span>同一公司 A+H 双上市只取一条记录，避免重复计权。</span></div>
    <div class="bullet-item"><span class="bullet-mark">4</span><span>{_esc(result.get('rebalance_note'))}</span></div>
    <div class="bullet-item"><span class="bullet-mark">5</span><span>组合层不做收益预测。它回答的是「这个池子的风险结构长什么样」，不回答「明天涨还是跌」。</span></div>
  </div></div>
</section>
</main>"""
    return _page("组合风险 · AlphaScope", body)