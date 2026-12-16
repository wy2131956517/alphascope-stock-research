"""三视角评分页：短期博弈 / 中期波段 / 长期价值投资。

和「策略实验室」同一原则：不吹预测力，把评分怎么算、分档意味着什么、
当前谁排在前面、谁在三个视角里信号互相打架，全部摊开写。
"""

from __future__ import annotations

from html import escape as _esc
from typing import Any, Dict, List, Optional

from .sector_site import _header, _page

_EXTRA_CSS = """
.hz-wrap{max-width:1240px;margin:0 auto;padding:26px 22px 60px;}
.hz-h1{font-size:26px;font-weight:800;letter-spacing:-.4px;margin:6px 0 8px;}
.hz-lead{font-size:13.5px;line-height:1.75;color:#475569;max-width:940px;}
.hz-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px;margin:20px 0 6px;}
.hz-kpi{background:#fff;border:1px solid #e6eaf2;border-radius:14px;padding:14px 16px;box-shadow:0 1px 2px rgba(15,23,42,.04);border-top:3px solid var(--c,#2563eb);}
.hz-kpi .k{font-size:11.5px;color:#64748b;font-weight:700;letter-spacing:.3px;}
.hz-kpi .v{font-size:20px;font-weight:800;margin-top:6px;color:#0f172a;}
.hz-kpi .n{font-size:11.5px;color:#94a3b8;margin-top:4px;line-height:1.5;}
.hz-warn{background:#fffbeb;border:1px solid #fde68a;border-radius:12px;padding:12px 16px;font-size:12.5px;line-height:1.75;color:#78350f;margin:16px 0 4px;}
.hz-h2{font-size:18px;font-weight:800;margin:38px 0 6px;display:flex;align-items:center;gap:9px;flex-wrap:wrap;}
.hz-h2 .bar{width:4px;height:18px;border-radius:2px;background:var(--c,#2563eb);}
.hz-h2 .tag{font-size:11.5px;font-weight:600;color:#64748b;background:#eef2f8;padding:2px 8px;border-radius:999px;}
.hz-note{font-size:12.5px;color:#64748b;line-height:1.75;margin:0 0 12px;max-width:1000px;}
.hz-2col{display:grid;grid-template-columns:repeat(auto-fit,minmax(330px,1fr));gap:12px;margin-bottom:12px;}
.hz-card{background:#fff;border:1px solid #e6eaf2;border-radius:14px;padding:12px 16px;box-shadow:0 1px 2px rgba(15,23,42,.04);}
.hz-card h4{margin:0 0 8px;font-size:12.5px;font-weight:800;color:#475569;letter-spacing:.3px;}
table.hz-mini{border-collapse:collapse;width:100%;font-size:12px;}
table.hz-mini th{color:#94a3b8;font-weight:700;text-align:left;padding:4px 6px;border-bottom:1px solid #eef2f8;}
table.hz-mini td{padding:5px 6px;border-bottom:1px solid #f4f6fb;color:#334155;vertical-align:top;line-height:1.55;}
table.hz-mini td.r{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums;font-weight:700;}
table.hz-mini tr:last-child td{border-bottom:none;}
.hz-scroll{overflow-x:auto;}
table.hz-t{border-collapse:collapse;width:100%;font-size:12.5px;min-width:1020px;}
table.hz-t th{background:#f7f9fc;color:#64748b;font-weight:700;text-align:left;padding:10px 11px;white-space:nowrap;border-bottom:1px solid #e6eaf2;}
table.hz-t td{padding:10px 11px;border-bottom:1px solid #f1f4f9;vertical-align:top;}
table.hz-t tr:last-child td{border-bottom:none;}
.hz-rk{color:#94a3b8;font-weight:700;font-variant-numeric:tabular-nums;}
.hz-nm{font-weight:800;color:#0f172a;text-decoration:none;white-space:nowrap;}
.hz-nm:hover{text-decoration:underline;}
.hz-sub{font-size:11px;color:#94a3b8;margin-top:3px;white-space:nowrap;}
.hz-sc{font-size:17px;font-weight:800;font-variant-numeric:tabular-nums;line-height:1.1;}
.hz-lbl{font-size:11px;color:#64748b;margin-top:3px;line-height:1.45;}
.hz-g{display:inline-block;font-size:10.5px;font-weight:800;padding:1px 6px;border-radius:5px;margin-right:4px;vertical-align:2px;}
.gA{background:#fee2e2;color:#b91c1c;}
.gB{background:#dbeafe;color:#1d4ed8;}
.gC{background:#fef3c7;color:#b45309;}
.gD{background:#e2e8f0;color:#475569;}
.gNA{background:#f1f5f9;color:#94a3b8;}
.hz-view{color:#334155;line-height:1.6;font-size:12.3px;max-width:330px;}
.hz-plan{color:#0f172a;line-height:1.6;font-size:12.3px;max-width:250px;}
.hz-tags{display:flex;flex-wrap:wrap;gap:4px;max-width:150px;}
.hz-tag{display:inline-block;font-size:10.5px;padding:1px 6px;border-radius:6px;background:#f1f5fb;color:#475569;border:1px solid #e6eaf2;white-space:nowrap;}
.hz-miss{font-size:10.5px;color:#b45309;background:#fffbeb;border:1px solid #fde68a;border-radius:6px;padding:1px 6px;display:inline-block;margin-top:4px;}
.hz-details{margin-top:10px;}
.hz-details summary{cursor:pointer;font-size:12px;color:#64748b;font-weight:700;padding:4px 0;}
.hz-chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px;}
.hz-chip{font-size:11.5px;padding:3px 8px;border-radius:8px;background:#f8fafc;border:1px solid #e6eaf2;color:#334155;text-decoration:none;white-space:nowrap;}
.hz-chip b{font-variant-numeric:tabular-nums;color:#0f172a;}
.hz-chip:hover{background:#eef2ff;}
.hz-lim{margin-top:20px;background:#fff;border:1px solid #fde68a;border-radius:16px;padding:16px 20px;}
.hz-lim h3{margin:0 0 8px;font-size:14px;font-weight:800;color:#92400e;}
.hz-lim ol{margin:0;padding-left:20px;font-size:12.5px;line-height:1.85;color:#475569;}
.hz-foot{font-size:11.5px;color:#94a3b8;margin-top:20px;}
@media (max-width:720px){.hz-h1{font-size:21px;}.hz-kpi .v{font-size:17px;}}
"""


def _grade_badge(grade: str) -> str:
    return f"<span class='hz-g g{_esc(grade)}'>{_esc(grade)}</span>"


def _chg_txt(v: Optional[float]) -> str:
    if v is None:
        return ""
    return f"<span style='color:{'#dc2626' if v > 0 else ('#059669' if v < 0 else '#64748b')}'> {v:+.2f}%</span>"


def _price_txt(v: Optional[float]) -> str:
    return f"{v:.2f}" if isinstance(v, (int, float)) else "—"


def _top_rows(rows: List[Dict[str, Any]], horizon: str) -> str:
    out = []
    for i, r in enumerate(rows, 1):
        tags = "".join(f"<span class='hz-tag'>{_esc(t)}</span>" for t in (r.get("tags") or []))
        out.append(
            f"""<tr>
  <td class="hz-rk">{i}</td>
  <td><a class="hz-nm" href="{_esc(r.get('href') or '#')}">{_esc(r.get('name') or '')}</a>
      <div class="hz-sub">{_esc(r.get('symbol') or '')} · {_esc(r.get('market') or '')}股 · {_esc(r.get('industry') or '')}</div></td>
  <td><div class="hz-sc">{r.get('score', 0):.1f}</div>
      <div class="hz-lbl">{_grade_badge(str(r.get('grade') or ''))}{_esc(r.get('label') or '')}</div></td>
  <td><div class="hz-view">{_esc(r.get('view') or '')}</div></td>
  <td><div class="hz-plan">{_esc(r.get('plan') or '')}</div></td>
  <td><div class="hz-tags">{tags}</div></td>
</tr>"""
        )
    return "".join(out) or "<tr><td colspan='6' style='color:#94a3b8;'>暂无数据</td></tr>"


def _dims_table(meta: Dict[str, Any]) -> str:
    rows = "".join(
        f"<tr><td><b>{_esc(name)}</b></td><td class='r'>{int(round(w * 100))}%</td><td>{_esc(desc)}</td></tr>"
        for name, desc, w in meta.get("dims") or []
    )
    return (
        "<table class='hz-mini'><thead><tr><th>维度</th><th style='text-align:right'>权重</th><th>看什么</th></tr></thead>"
        f"<tbody>{rows}</tbody></table>"
    )


def _bands_table(bands: List[Dict[str, Any]], names: Dict[str, str]) -> str:
    rows = "".join(
        f"<tr><td>{_grade_badge(str(b.get('grade') or ''))}<b>{_esc(names.get(str(b.get('grade')), ''))}</b></td>"
        f"<td>{_esc(b.get('label') or '')}</td><td class='r'>{_esc(str(b.get('n', 0)))} 只</td></tr>"
        for b in bands
    )
    return (
        "<table class='hz-mini'><thead><tr><th>档位</th><th>含义 / 动作</th><th style='text-align:right'>当前数量</th></tr></thead>"
        f"<tbody>{rows}</tbody></table>"
    )


def render_horizon_page(stocks: List[Dict[str, Any]], summary: Dict[str, Any], updated_at: str = "") -> str:
    short, mid, long = summary.get("short") or {}, summary.get("mid") or {}, summary.get("long") or {}
    pairs = summary.get("pairs") or {}
    n_all = len(stocks)

    kpis = ""
    for hid, s, color, short_name in (
        ("short", short, "#dc2626", "短期博弈"),
        ("mid", mid, "#2563eb", "中期波段"),
        ("long", long, "#059669", "长期价值投资"),
    ):
        a_cnt = next((b["n"] for b in (s.get("bands") or []) if b.get("grade") == "A"), 0)
        kpis += (
            f"<div class='hz-kpi' style='--c:{color};'><div class='k'>{short_name} · {_esc(s.get('window') or '')}</div>"
            f"<div class='v'>{_esc(str(s.get('avg') if s.get('avg') is not None else '—'))} 分</div>"
            f"<div class='n'>可评分 {s.get('count', 0)}/{n_all} 只 · A 档 {a_cnt} 只</div></div>"
        )

    def _section(idx: str, hid: str, s: Dict[str, Any], meta: Dict[str, Any], names: Dict[str, str]) -> str:
        top_html = _top_rows(s.get("top") or [], hid)
        all_items = []
        for r in (s.get("all") or [])[len(s.get("top") or []):]:
            all_items.append(
                f"<span class='hz-chip'>{_esc(r.get('name') or '')} <b>{r.get('score', 0):.1f}</b></span>"
            )
        rest = (
            f"<details class='hz-details'><summary>展开其余 {len(all_items)} 只的评分（同榜排序）</summary>"
            f"<div class='hz-chips'>{''.join(all_items)}</div></details>"
            if all_items
            else ""
        )
        miss_note = ""
        n_miss = n_all - (s.get("count") or 0)
        if n_miss > 0:
            miss_note = (
                f"<span class='hz-miss'>有 {n_miss} 只因缺对应字段未评分（港股缺技术面序列时不给短期分）</span>"
            )
        return f"""
  <h2 class="hz-h2" style="--c:{meta['color']};"><span class="bar"></span>{idx}、{_esc(meta['name'])}
    <span class="tag">{_esc(meta['window'])}</span>{miss_note}</h2>
  <p class="hz-note">{_esc(meta['lead'])}</p>
  <div class="hz-2col">
    <div class="hz-card"><h4>评分维度与权重</h4>{_dims_table(meta)}</div>
    <div class="hz-card"><h4>分档与当前分布</h4>{_bands_table(s.get('bands') or [], names)}</div>
  </div>
  <div class="hz-card"><h4>本期榜单 Top {len(s.get('top') or [])}（按{_esc(meta['name'])}分排序）</h4>
    <div class="hz-scroll"><table class="hz-t">
      <thead><tr><th>#</th><th>股票</th><th>评分 / 档位</th><th>观点（按该股实际数据生成）</th><th>纪律位 / 策略</th><th>标签</th></tr></thead>
      <tbody>{top_html}</tbody>
    </table></div>{rest}
  </div>"""

    sec_short = _section(
        "一", "short", short,
        {"name": "短期博弈", "window": "3–15 个交易日", "color": "#dc2626",
         "lead": "看的是「现在买，未来几天是别人抬轿还是我给上次的人接盘」：趋势动能要强、但必须没过热；量能资金要配合；离支撑近、离压力远才值得动手。",
         "dims": [("动量趋势", "均线排列 · MACD · ADX · OBV", 0.25),
                  ("过热安全垫", "RSI · 20日乖离 · 布林位置 · 九转 · 获利盘（越高越危险，反向计分）", 0.25),
                  ("量能资金", "5日量比 · 主力资金 · 龙虎榜 · 人气排名", 0.20),
                  ("位置赔率", "距支撑/压力 · 盈亏比 · 所属板块排名", 0.30)]},
        {"A": "可轻仓博弈", "B": "等回踩 · 不追高", "C": "观望 · 不参与", "D": "回避 · 逢高减仓"},
    )
    sec_mid = _section(
        "二", "mid", mid,
        {"name": "中期波段", "window": "1–6 个月（约 20–120 个交易日）", "color": "#2563eb",
         "lead": "看的是「这波趋势还在不在、业绩和估值撑不撑得住」：趋势结构、业绩成长、估值性价比、风险排雷四项平均用力，任何一项拖后腿都会拉低总分。",
         "dims": [("趋势结构", "均线多空 · ADX · MACD · 60日涨幅", 0.30),
                  ("业绩成长", "基本面分 · 净利同比", 0.25),
                  ("估值性价比", "估值维度分 · 到合理估值的空间", 0.25),
                  ("风险排雷", "风险等级 · 排雷红旗 · 质押 · Altman · F 分数 · 波动率", 0.20)]},
        {"A": "顺势持有 · 回踩加仓", "B": "回踩低吸", "C": "观望 · 等右侧信号", "D": "规避 · 反弹减仓"},
    )
    sec_long = _section(
        "三", "long", long,
        {"name": "长期价值投资", "window": "1–3 年", "color": "#059669",
         "lead": "看的是「生意本身值不值这个价」：先看 ROE/ROIC/毛利率/F 分数这些质地指标，再看价格相对合理估值是贵还是便宜，最后看财务是否安全、成长与股东回报是否还在。短线涨跌在这个视角里权重为零。",
         "dims": [("生意质量", "ROE · ROIC · 毛利率 · F 分数 · 质量评级", 0.35),
                  ("估值与安全边际", "到合理估值空间 · PE 分位 · 股息率 · 估值判定 · 格雷厄姆数", 0.30),
                  ("财务健康", "财务安全分 · 资产负债率", 0.20),
                  ("成长与回报", "营收增速 · 净利增速 · 股息率", 0.15)]},
        {"A": "长期配置区", "B": "合理持有 · 等更好价格", "C": "高估 · 等估值回落", "D": "不具长期价值"},
    )

    def _pair_table(rows: List[Dict[str, Any]]) -> str:
        if not rows:
            return "<div style='color:#94a3b8;font-size:12.5px;'>暂无数据</div>"
        body = []
        for r in rows:
            mid_v = r.get("mid")
            mid_txt = f"{mid_v:.1f}" if isinstance(mid_v, (int, float)) else "—"
            body.append(
                f"<tr><td><a class='hz-nm' href='{_esc(r.get('href') or '#')}'>{_esc(r.get('name') or '')}</a>"
                f"<div class='hz-sub'>{_esc(r.get('symbol') or '')} · {_esc(r.get('industry') or '')} · {_price_txt(r.get('price'))}</div></td>"
                f"<td class='r'>{r.get('short', 0):.1f}</td>"
                f"<td class='r'>{mid_txt}</td>"
                f"<td class='r'>{r.get('long', 0):.1f}</td>"
                f"<td>{_esc(r.get('note') or '')}</td></tr>"
            )
        return (
            "<table class='hz-mini'><thead><tr><th>股票</th><th style='text-align:right'>短期</th>"
            "<th style='text-align:right'>中期</th><th style='text-align:right'>长期</th><th>多评分结论</th></tr></thead>"
            f"<tbody>{''.join(body)}</tbody></table>"
        )

    body = f"""
{_header("index.html", "返回首页", "三视角评分")}
<style>{_EXTRA_CSS}</style>
<div class="hz-wrap">
  <h1 class="hz-h1">三视角多周期评分</h1>
  <p class="hz-lead">
    同一只股票，对短线交易者、波段操作者、长期投资者来说结论可以完全相反。这一页把原来的「一套五维综合分」拆成三套<b>互相独立</b>的评分：
    <b>短期博弈</b>（3–15 个交易日）、<b>中期波段</b>（1–6 个月）、<b>长期价值投资</b>（1–3 年）。
    每套有各自的维度、权重、分档和纪律位，都由研报快照里的真实字段按固定规则算出来，属于<b>规则化刻度，不是收益预测</b>。
  </p>
  <div class="hz-kpis">{kpis}</div>
  <div class="hz-warn">
    <b>先看这条：</b>三套分之间<b>不能相加、不能跨视角比较</b>——某只票「长期 80 分、短期 35 分」的意思是「质地配得上长线，但眼下短线正在透支」，这正是拆三套评分的目的。
    本页所有分数都没有经过统计验证期（项目自测：原综合评分对 10/20/60 日收益的秩相关 t 值绝对值 &lt; 1.2，无显著性），权重是先验设定、没有按历史结果调参。
  </div>

  {sec_short}
  {sec_mid}
  {sec_long}

  <h2 class="hz-h2" style="--c:#7c3aed;"><span class="bar"></span>四、三视角分歧榜 <span class="tag">多评分真正给不同结论的地方</span></h2>
  <p class="hz-note">
    同一套数据，三个视角给出相反结论的股票，才是需要单独盯着看的：长期分高、短期分低 = 好公司但眼下别追；短期分高、长期分低 = 纯短线资金博弈，别拿成「价值投资」。
  </p>
  <div class="hz-2col">
    <div class="hz-card"><h4>长期高 − 短期低（{len(pairs.get('long_over_short') or [])} 只）</h4>{_pair_table(pairs.get('long_over_short') or [])}</div>
    <div class="hz-card"><h4>短期高 − 长期低（{len(pairs.get('short_over_long') or [])} 只）</h4>{_pair_table(pairs.get('short_over_long') or [])}</div>
  </div>

  <div class="hz-lim">
    <h3>口径与局限（这些分能说明什么、不能说明什么）</h3>
    <ol>
      <li><b>没有预测力验证。</b>三套分都是规则化的打分清单，没有做过历史上「高分组合 vs 低分组合」的收益检验；项目里已经做过的回测结论是评分对 10/20/60 日收益没有统计显著性（|t| &lt; 1.2）。所以它们只能当纪律化的价位与失效条件用。</li>
      <li><b>三套分独立，不能相加。</b>短期分高 ≠ 长期可持有；长期分高 ≠ 现在能买。请按自己的持仓周期选对应那一栏看。</li>
      <li><b>权重是先验设定、没有调参。</b>短期把「过热」做成减分项，是因为把 RSI、乖离、九转、获利盘当看多信号会系统性重复计权；这条是先验规则，不是回测出来的最优解。</li>
      <li><b>缺数据的维度已剔除并重新归一。</b>港股 23 只标的历史技术序列不全，所以不给短期分（标「数据不足」），不能拿中期或长期分代替。</li>
      <li><b>数据来源：</b>每只股票最新一期研报快照（{n_all} 只）。研报快照本身更新时，三套分也随之下一次构建一起更新。</li>
    </ol>
  </div>
  <div class="hz-foot">页面由本地量化引擎静态生成 · 三视角评分模块 horizons.py · {_esc(updated_at)}</div>
</div>
"""
    return _page("三视角评分 · AlphaScope", body, "#7c3aed")