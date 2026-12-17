"""策略验证与实盘闸门页面（validation.html）。"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from .sector_site import _esc, _header, _page

_CSS_EXTRA = """
<style>
.vt-hero .hero-title{font-size:27px}
.vt-alert{margin-top:16px;padding:14px 16px;border-radius:12px;border:1px solid #fde68a;background:#fffbeb;color:#92400e;font-size:13px;line-height:1.75}
.vt-alert.red{border-color:#fecaca;background:#fef2f2;color:#991b1b}
.vt-alert.blue{border-color:#bfdbfe;background:#eff6ff;color:#1e40af}
.vt-alert b{font-weight:800}
@media (prefers-color-scheme: dark){
  .vt-alert{background:#2c2312;color:#fde68a;border-color:#5b4518}
  .vt-alert.red{background:#331416;color:#fca5a5;border-color:#5c2226}
  .vt-alert.blue{background:#12233d;color:#bfdbfe;border-color:#1e3a63}
}
.vt-stats{grid-template-columns:repeat(6,1fr)}
@media(max-width:980px){.vt-stats{grid-template-columns:repeat(3,1fr)}}
@media(max-width:540px){.vt-stats{grid-template-columns:repeat(2,1fr)}}
.vt-steps{display:grid;grid-template-columns:repeat(2,1fr);gap:12px}
@media(max-width:820px){.vt-steps{grid-template-columns:1fr}}
.vt-step{background:var(--surface);border:1px solid var(--line);border-radius:13px;padding:14px 16px;box-shadow:var(--shadow);display:flex;gap:12px;align-items:flex-start}
.vt-num{flex:0 0 30px;width:30px;height:30px;border-radius:10px;display:grid;place-items:center;background:var(--brand-soft);color:var(--brand);font-weight:800;font-size:13px}
.vt-step-title{font-size:13.5px;font-weight:800;line-height:1.4}
.vt-step-txt{font-size:12.2px;color:var(--ink-2);line-height:1.65;margin-top:5px}
.vt-step-gap{font-size:11.8px;color:var(--muted);line-height:1.6;margin-top:6px;border-top:1px dashed var(--line);padding-top:6px}
.vt-badge{display:inline-flex;align-items:center;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:800;white-space:nowrap}
.vt-pass{background:#ecfdf5;color:#047857}
.vt-watch{background:#eff6ff;color:#1d4ed8}
.vt-weak{background:#fffbeb;color:#b45309}
.vt-drop{background:#fef2f2;color:#b91c1c}
.vt-na{background:#f1f5f9;color:#475569}
.vt-done{background:#ecfdf5;color:#047857}
.vt-partial{background:#fffbeb;color:#b45309}
.vt-blocked{background:#f1f5f9;color:#475569}
@media (prefers-color-scheme: dark){
  .vt-pass,.vt-done{background:#0f2f26;color:#34d399}
  .vt-watch{background:#13233d;color:#93c5fd}
  .vt-weak,.vt-partial{background:#2c2312;color:#fbbf24}
  .vt-drop{background:#331416;color:#fca5a5}
  .vt-na,.vt-blocked{background:#1e293b;color:#cbd5e1}
}
.vt-grid2{display:grid;grid-template-columns:1.05fr .95fr;gap:14px}
.vt-grid2>*{min-width:0}
.card{min-width:0}
@media(max-width:900px){.vt-grid2{grid-template-columns:minmax(0,1fr)}}
.vt-kv{display:grid;grid-template-columns:repeat(2,1fr);gap:8px}
.vt-kv .it{background:var(--surface-2);border:1px solid var(--line-soft);border-radius:10px;padding:9px 11px}
.vt-kv .k{font-size:11px;color:var(--muted);font-weight:700}
.vt-kv .v{font-size:15px;font-weight:800;margin-top:2px}
.vt-note{font-size:12px;color:var(--ink-2);line-height:1.72}
.vt-note ul{margin:6px 0 0;padding-left:18px}
.vt-note li{margin:3px 0}
.vt-wrap{overflow-x:auto;max-width:100%;border:1px solid var(--line);border-radius:12px;background:var(--surface)}
.vt{width:100%;border-collapse:collapse;font-size:12.4px;min-width:1120px;table-layout:fixed}
.vt th{position:sticky;top:0;background:var(--surface-2);color:var(--muted);font-size:11.5px;font-weight:800;text-align:left;padding:9px 8px;border-bottom:1px solid var(--line);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.vt td{padding:9px 8px;border-bottom:1px solid var(--line-soft);vertical-align:top;word-break:break-word}
.vt tr:last-child td{border-bottom:none}
.vt tr:hover td{background:var(--surface-2)}
.vt .name{font-weight:800;font-size:12.8px;line-height:1.4}
.vt .sub{font-size:11px;color:var(--muted);margin-top:2px;line-height:1.5}
.vt .num{font-variant-numeric:tabular-nums;white-space:nowrap}
.pos{color:var(--up);font-weight:800}
.neg{color:var(--down);font-weight:800}
.flat{color:var(--muted)}
.vt-modal-btn{border:1px solid var(--line);background:var(--surface);color:var(--brand);font-family:inherit;font-weight:800;font-size:11.5px;border-radius:7px;padding:4px 8px;cursor:pointer;white-space:nowrap}
.vt-modal-btn:hover{border-color:var(--brand);background:var(--brand-soft)}
.vt-modal{display:none;position:fixed;inset:0;z-index:999;background:rgba(15,23,42,.58);backdrop-filter:blur(2px);align-items:flex-start;justify-content:center;padding:6vh 12px;overflow-y:auto}
.vt-modal.open{display:flex}
.vt-modal-card{background:var(--surface);color:var(--ink);width:min(760px,96vw);max-height:86vh;overflow:auto;border-radius:15px;border:1px solid var(--line);box-shadow:0 24px 70px rgba(2,6,23,.4);padding:18px 20px;position:relative}
.vt-modal-close{position:absolute;top:10px;right:12px;border:none;background:var(--surface-2);color:var(--ink-2);width:28px;height:28px;border-radius:8px;font-size:15px;font-weight:800;cursor:pointer}
.vt-modal-title{font-size:16px;font-weight:800;padding-right:30px}
.vt-modal-body{font-size:12.4px;color:var(--ink-2);line-height:1.75;margin-top:8px}
.vt-modal-body table{width:100%;border-collapse:collapse;margin-top:4px}
.vt-modal-body td,.vt-modal-body th{border-bottom:1px dashed var(--line);padding:4px 5px;font-size:11.6px;text-align:left}
.vt-modal-body .yrs{width:100%}
.vt-flag{display:inline-block;font-size:10.8px;font-weight:800;padding:1px 6px;border-radius:5px;margin:2px 3px 0 0;white-space:nowrap}
.vt-flag.ok{background:#ecfdf5;color:#047857}
.vt-flag.no{background:#fef2f2;color:#b91c1c}
@media (prefers-color-scheme: dark){
 .vt-flag.ok{background:#0f2f2a;color:#34d399}
 .vt-flag.no{background:#331416;color:#fca5a5}
}
.vt-cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(255px,1fr));gap:11px}
.vt-card{border:1px solid var(--line);border-radius:12px;padding:13px 14px;background:var(--surface);box-shadow:var(--shadow)}
.vt-role{font-size:10.8px;color:var(--muted);font-weight:700}
.vt-cname{font-size:14px;font-weight:800;margin-top:3px}
.vt-metrics{display:flex;gap:12px;flex-wrap:wrap;margin-top:8px;font-size:11.5px;color:var(--ink-2)}
.vt-metrics b{display:block;font-size:13px;color:var(--ink);font-variant-numeric:tabular-nums}
.vt-list{font-size:11.8px;color:var(--muted);line-height:1.65;margin-top:8px}
.vt-corr{width:100%;border-collapse:collapse;font-size:11.6px;min-width:520px}
.vt-corr th,.vt-corr td{border:1px solid var(--line-soft);padding:7px 6px;text-align:center;font-variant-numeric:tabular-nums}
.vt-corr th{background:var(--surface-2);font-weight:800;color:var(--ink-2)}
.vt-corr td.hot{background:#fef2f2;color:#b91c1c;font-weight:800}
.vt-ladder{display:grid;grid-template-columns:repeat(4,1fr);gap:11px}
@media(max-width:960px){.vt-ladder{grid-template-columns:repeat(2,1fr)}}
@media(max-width:560px){.vt-ladder{grid-template-columns:1fr}}
.vt-stage{border:1px solid var(--line);border-radius:13px;padding:13px 14px;background:var(--surface);position:relative}
.vt-stage.on{border-color:var(--brand);box-shadow:0 0 0 2px var(--brand-soft)}
.vt-stage .s-cap{font-size:18px;font-weight:800;margin-top:4px}
.vt-stage .s-gate{font-size:11.8px;color:var(--ink-2);line-height:1.6;margin-top:8px}
.vt-stage .s-kill{font-size:11.3px;color:var(--muted);line-height:1.55;margin-top:6px;border-top:1px dashed var(--line);padding-top:6px}
.vt-stagelabel{position:absolute;top:10px;right:10px;font-size:10px;font-weight:800;color:var(--brand)}
.vt-scrollwide{overflow-x:auto}
.vt-blk{border-left:3px solid #f59e0b;background:var(--surface-2);border-radius:10px;padding:12px 14px;font-size:12.3px;line-height:1.7;color:var(--ink-2)}
.vt-block-title{font-weight:800;color:var(--ink);margin-bottom:3px}
.vt-muted{color:var(--muted);font-size:11.8px}
.vt-mini{width:100%;border-collapse:collapse;font-size:12px}
.vt-mini th,.vt-mini td{border-bottom:1px solid var(--line-soft);padding:7px 8px;text-align:left}
.vt-mini th{color:var(--muted);font-size:11px;font-weight:800;background:var(--surface-2)}
.vt-link{color:var(--brand);font-weight:800;text-decoration:underline;text-underline-offset:2px}
</style>
"""


def _pct(v: Any, digits: int = 2) -> str:
    try:
        x = float(v)
    except Exception:
        return '<span class="flat">—</span>'
    cls = "pos" if x > 0 else ("neg" if x < 0 else "flat")
    sign = "+" if x > 0 else ""
    return f'<span class="{cls} num">{sign}{x:.{digits}f}%</span>'


def _num(v: Any, digits: int = 2, suffix: str = "") -> str:
    try:
        return f'{float(v):,.{digits}f}{suffix}'
    except Exception:
        return "—"


def _badge(code: str, text: str = "") -> str:
    mp = {
        "pass": ("vt-pass", "通过"),
        "watch": ("vt-watch", "候选观察"),
        "weak_watch": ("vt-weak", "弱观察"),
        "drop": ("vt-drop", "淘汰"),
        "untestable": ("vt-na", "仅前向"),
        "biased": ("vt-na", "有偏不可测"),
        "done": ("vt-done", "已完成"),
        "partial": ("vt-partial", "部分完成"),
        "blocked": ("vt-blocked", "阻塞"),
    }
    cls, default = mp.get(code, ("vt-na", code or "—"))
    return f'<span class="vt-badge {cls}">{_esc(text or default)}</span>'


def _verdict_badge(row: Dict[str, Any]) -> str:
    code = row.get("verdict_code") or "untestable"
    if code == "weak_watch":
        return _badge("weak_watch", "弱观察")
    if code == "watch":
        return _badge("watch", "候选观察")
    if code == "drop":
        return _badge("drop", "淘汰")
    if code == "pass":
        return _badge("pass", "通过")
    if code == "biased":
        return _badge("na", "有偏不可测")
    return _badge("na", "仅前向")


def _flag(ok: bool, text: str) -> str:
    return f'<span class="vt-flag {"ok" if ok else "no"}">{"✓" if ok else "✗"} {_esc(text)}</span>'


def _money(v: Any) -> str:
    try:
        x = float(v)
    except Exception:
        return "—"
    if x >= 10000:
        return f"{x / 10000:,.0f}万"
    return f"{x:,.0f}元"


def _fmt_group(row: Dict[str, Any]) -> str:
    group = str(row.get("group") or "")
    hmap = {"short": "短线", "mid": "中线", "long": "长线"}
    hz = hmap.get(str(row.get("horizon") or ""), "")
    return f"{_esc(group)}" + (f" · {hz}" if hz and hz not in group else "")


def _render_hero(s: Dict[str, Any]) -> str:
    sm = s.get("summary") or {}
    audit = s.get("data_audit") or {}
    ladder = s.get("funding_ladder") or {}
    stats = [
        ("策略总数", f'{sm.get("total", 0)} 套', f'{sm.get("total", 0)} 套全量纳入验证'),
        ("通过", f'{sm.get("pass", 0)} 套', "全部门槛同时满足"),
        ("弱观察", f'{sm.get("weak_watch", 0)} 套', "成本后为正但有多项未过"),
        ("淘汰", f'{sm.get("drop", 0)} 套', "10年成本后仍跑不赢"),
        ("不可验证", f'{sm.get("untestable", 0)} 套', "有偏/无PIT/仅前向"),
        ("当前可投", _money(ladder.get("current_capital", 0)), f'阶段 {ladder.get("current_stage", 0)} · 前向 {sm.get("forward_days", 0)}/60 日'),
    ]
    stat_html = "".join(
        f'<div class="stat"><div class="stat-k">{_esc(k)}</div><div class="stat-v num">{v}</div><div class="vt-muted" style="margin-top:3px;">{_esc(n)}</div></div>'
        for k, v, n in stats
    )
    alert = (
        f'<div class="vt-alert red"><b>结论：现在不能按 3000 万直接实盘。</b>'
        f'{sm.get("total", 0)} 套策略里 {sm.get("pass", 0)} 套通过全部门槛；当前资金放大阶段为 {ladder.get("current_stage", 0)}（{_esc(ladder.get("current_stage_name", ""))}），'
        f'可投金额 <b>{_money(ladder.get("current_capital", 0))}</b>。前向模拟仅 {sm.get("forward_days", 0)}/60 个交易日；'
        f'同时股票池仍有幸存者偏差、财务类策略缺少 PIT 数据、做 T 缺少分钟线（已硬性关闭）。'
        f' 详细规则见 <a class="vt-link" href="#ladder">资金放大阶梯</a> 与 <a class="vt-link" href="#capital">3000万压力测试</a>。</div>'
    )
    links = (
        '<div style="margin-top:14px;display:flex;gap:10px;flex-wrap:wrap;font-size:12.5px;">'
        '<a class="vt-link" href="quant_center.html">← 返回量化模拟中心</a>'
        f'<a class="vt-link" href="paper.html">← 回 {sm.get("total", 0)} 套模拟盘看前向表现</a>'
        '<a class="vt-link" href="capital.html">看原 3000 万建仓方案</a>'
        '<a class="vt-link" href="strategies.html">策略规则库</a>'
        '</div>'
    )
    return f"""
<section class="hero vt-hero">
  <div class="hero-top">
    <div style="flex:1;min-width:260px;">
      <div class="pill pill-good" style="margin-bottom:9px;">六步验证 · 真实历史数据 · 不伪造回填</div>
      <h1 class="hero-title">策略验证与实盘闸门</h1>
      <div class="hero-tag">把「能不能投、怎么放大资金」变成可检查的门槛：2015–2026 长周期价格回测、2 倍成本压力、参数扰动、显著性/稳健性/容量检验，以及 3000 万组合的历史压力测试。</div>
      <div class="vt-muted" style="margin-top:8px;">数据截至 {_esc(s.get("asof") or "—")} · 策略回测窗口 {_esc(audit.get("backtest_start") or "2016-01")} ~ {_esc(audit.get("end") or "—")}（约 {_esc(audit.get("years") or "—")} 年价格数据，回测约 10.9 年） · 基准 {_esc((s.get("benchmark") or {}).get("name") or "沪深300ETF")} · 生成于 {_esc(s.get("generated_at") or "")}</div>
    </div>
  </div>
  <div class="stat-row vt-stats">{stat_html}</div>
  {alert}
  {links}
</section>
"""


def _render_steps(s: Dict[str, Any]) -> str:
    cards = []
    for st in s.get("steps") or []:
        status = st.get("status") or "partial"
        cards.append(
            f"""<div class="vt-step">
  <div class="vt-num">{_esc(st.get("n"))}</div>
  <div style="min-width:0;flex:1;">
    <div style="display:flex;gap:8px;align-items:flex-start;justify-content:space-between;flex-wrap:wrap;">
      <div class="vt-step-title">{_esc(st.get("title"))}</div>
      {_badge(status)}
    </div>
    <div class="vt-step-txt">{_esc(st.get("done"))}</div>
    <div class="vt-step-gap"><b>缺口/限制：</b>{_esc(st.get("gap"))}</div>
  </div>
</div>"""
        )
    return f"""
<section class="sec" id="steps">
  <div class="sec-head"><div class="sec-dot"></div><h2 class="sec-title">六步完成情况</h2><div class="sec-note">已完成 3 步 · 部分完成 3 步 · 0 项被悄悄跳过</div></div>
  <div class="vt-steps">{"".join(cards)}</div>
</section>
"""


def _render_audit(s: Dict[str, Any]) -> str:
    a = s.get("data_audit") or {}
    limits = "".join(f"<li>{_esc(x)}</li>" for x in (a.get("limitations") or []))
    kvs = [
        ("长历史起点", a.get("requested_start") or "2015-01"),
        ("策略回测起点", a.get("backtest_start") or "2016-01"),
        ("最新日期", a.get("end") or "—"),
        ("交易日数", f'{a.get("trading_days", 0)} 日'),
        ("覆盖 A 股数", f'{a.get("a_share_codes", 0)} 只（当前池）'),
        ("2016 前已有行情", f'{a.get("codes_covering_2016", 0)} 只'),
        ("≥2400 根日线", f'{a.get("codes_ge_2400_bars", 0)} 只'),
        ("行情来源", a.get("source") or "—"),
    ]
    kv_html = "".join(f'<div class="it"><div class="k">{_esc(k)}</div><div class="v">{_esc(v)}</div></div>' for k, v in kvs)
    return f"""
<section class="sec" id="audit">
  <div class="sec-head"><div class="sec-dot"></div><h2 class="sec-title">数据体检：哪些真做了，哪些还缺</h2><div class="sec-note">数据合规最高只能判「部分通过」</div></div>
  <div class="vt-grid2">
    <div class="card">
      <div class="vt-kv">{kv_html}</div>
      <div class="vt-note" style="margin-top:10px;color:var(--muted);">缓存更新时间：{_esc(a.get("cache_updated_at") or "—")} · 分红口径：{_esc(a.get("dividends_in_price") or "—")}</div>
    </div>
    <div class="card">
      <div class="vt-note"><b>为什么不能算完全通过：</b><ul>{limits}</ul></div>
    </div>
  </div>
</section>
"""


def _render_future_leak(s: Dict[str, Any]) -> str:
    le = s.get("future_leak_audit") or {}
    if not le:
        return ""
    ok = bool(le.get("ok"))
    cuts = le.get("cutoffs") or []
    strategies_n = len(le.get("strategies_checked") or [])
    rows_html = []
    for c in cuts:
        diffs = c.get("diffs") or []
        if diffs:
            diff_html = "".join(
                f'<div class="sub" style="color:#b91c1c;">{_esc(d.get("name"))}（{_esc(",".join(d.get("fields") or []))}）：{_esc(d.get("detail") or "")}</div>'
                for d in diffs[:6]
            )
        else:
            diff_html = '<span class="vt-muted">无差异</span>'
        rows_html.append(
            f'<tr><td>{_esc(c.get("cutoff"))}</td><td class="num">{_esc(c.get("strategies_checked"))}</td>'
            f'<td class="num">{_esc(c.get("passed"))}</td><td class="num">{_esc(c.get("failed"))}</td><td>{diff_html}</td></tr>'
        )
    failed_list = le.get("failed_strategies") or []
    fail_note = ""
    if failed_list:
        items = "".join(
            f'<li>{_esc(f.get("cutoff"))} · {_esc(f.get("name"))} · 差异字段：{_esc("、".join(f.get("fields") or []))}</li>'
            for f in failed_list[:10]
        )
        fail_note = f'<div class="vt-alert" style="margin-top:10px;"><b>已阻止上线：</b>发现未来数据泄漏，先修复以下策略再发布：<ul>{items}</ul></div>'
    return f"""
<section class="sec" id="future-leak">
  <div class="sec-head"><div class="sec-dot"></div><h2 class="sec-title">未来数据自动检查（三截点）</h2><div class="sec-note">{'通过 · 0 差异' if ok else '未通过 · 已阻止上线'}</div></div>
  <div class="vt-alert {'blue' if ok else ''}" style="margin-top:0;margin-bottom:12px;">
    <b>怎么检查：</b>{_esc(le.get("method") or "")}
    共检查 <b>{_esc(le.get("total_checks", 0))}</b> 项（{strategies_n} 套可回测策略 × {len(cuts)} 个截点），
    通过 <b>{_esc(le.get("passed_checks", 0))}</b> 项，失败 <b>{_esc(le.get("failed_checks", 0))}</b> 项。
    <div class="vt-muted" style="margin-top:6px;">{_esc(le.get("scope_note") or "")}</div>
  </div>
  <div class="vt-wrap">
    <table class="vt">
      <thead><tr><th>截点</th><th>检查策略数</th><th>通过</th><th>有差异</th><th>差异股票 / 字段</th></tr></thead>
      <tbody>{"".join(rows_html) or '<tr><td colspan="5">暂无检查结果</td></tr>'}</tbody>
    </table>
  </div>
  {fail_note}
</section>
"""


def _render_scorecard(s: Dict[str, Any], rows: List[Dict[str, Any]]) -> str:
    sm = s.get("summary") or {}
    # 可回测：按 验证分 降序，其次 2 倍成本超额降序
    testable = [r for r in rows if r.get("metrics")]
    testable.sort(key=lambda r: (-(r.get("score") or 0), -(r["metrics"].get("cost_excess") or -999)))
    trs = []
    modals = []
    for r in testable:
        m = r["metrics"]
        g = r.get("gates") or {}
        fails = []
        gate_labels = {
            "sample": "样本不足",
            "cost_25bp": "25bp成本档",
            "cost": "2倍成本压力",
            "significance": "不显著",
            "half_consistency": "前后半段不一致",
            "drawdown": "回撤超限",
            "drop_top": "依赖Top10%",
            "delay": "延迟失效",
            "param": "参数不稳",
            "capacity": "容量不够",
        }
        for k in ["sample", "cost_25bp", "cost", "significance", "half_consistency", "drawdown", "drop_top", "delay", "param", "capacity"]:
            gg = g.get(k) or {}
            if not gg.get("ok"):
                fails.append(gate_labels[k])
        fail_txt = "、".join(fails) or "无"
        variants = (g.get("param") or {}).get("variants") or []
        var_txt = "；".join(f'{_esc(v.get("label"))}: 年化 {_pct(v.get("ann_ret"))} / 超额 {_pct(v.get("excess_ann"))}' for v in variants)
        yearly = m.get("yearly") or []
        yearly_rows = "".join(
            f'<tr><td>{_esc(y.get("year"))}</td><td>{_pct(y.get("strat_ret"))}</td><td>{_pct(y.get("bench_ret"))}</td><td>{_pct(y.get("excess"))}</td></tr>'
            for y in yearly
        )
        mid = f"m-{_esc(r.get('id'))}"
        modal_body = f"""
<div class="vt-modal-title">{_esc(r.get("name"))} · {_verdict_badge(r)} <span class="vt-muted">验证分 {_esc(r.get("score"))}/100</span></div>
<div class="vt-modal-body">
  <div><b>结论：</b>{_esc(r.get("verdict_note") or "")}</div>
  <div><b>数据：</b>{_esc((r.get("data") or {}).get("label"))} · {_esc((r.get("data") or {}).get("note"))}</div>
  <div style="margin-top:6px;"><b>收益风险：</b>10年年化 {_pct(m.get("ann_ret"))}（基准 {_pct(m.get("bench_ann"))}，超额 {_pct(m.get("excess_ann"))}）· 年化波动 {_num(m.get("vol"), 1)}% · Sharpe {_num(m.get("sharpe"), 2)} · 最大回撤 {_pct(m.get("max_dd"))}</div>
  <div><b>统计检验：</b>t={_num(m.get("t_stat"), 3)} · p原始={_esc(m.get("p_raw"))} · p校正（{sm.get("total", 0)}套Bonferroni）={_esc(m.get("p_adj"))} · bootstrap 95% 超额区间 [{_pct(m.get("ci_low"))}, {_pct(m.get("ci_high"))}]</div>
  <div><b>2倍成本压力：</b>年化 {_pct(m.get("cost_ann"))} · 超额 {_pct(m.get("cost_excess"))} · 最大回撤 {_pct(m.get("cost_max_dd"))}</div>
  <div><b>额外单边25bp成本档：</b>年化 {_pct(m.get("cost25_ann"))} · 超额 {_pct(m.get("cost25_excess"))} · 最大回撤 {_pct(m.get("cost25_max_dd"))}</div>
  <div><b>前后半段一致性：</b>前半超额 {_pct(m.get("first_half_excess"))} · 后半超额 {_pct(m.get("second_half_excess"))}</div>
  <div><b>回撤与单笔风险：</b>路径最大回撤 {_pct(m.get("max_dd"))} · 最大单笔亏损 {_pct(m.get("worst_trade_pct"))}{('（' + _esc(str(m.get("worst_trade_code") or '')) + ' ' + _esc(str(m.get("worst_trade_date") or '')) + '）') if m.get("worst_trade_code") else ''}</div>
  <div><b>参数扰动：</b>{var_txt or "—"}（最差超额 {_pct(m.get("param_worst_excess"))}）</div>
  <div><b>延迟1日近似：</b>超额 {_pct(m.get("excess_lag"))} · <b>剔除最赚10%平仓交易：</b>剩余已实现盈亏 {_num(m.get("drop_top_remaining_pnl"), 0)} 元（Top10%占已实现盈利 {_num(m.get("top10_share_pct"), 0)}%）</div>
  <div><b>容量（按3000万单策略估算）：</b>中位参与率 {_num(m.get("capacity_median_pct"), 2)}% · p95 {_num(m.get("capacity_p95_pct"), 2)}% · <b>未过门槛：</b>{_esc(fail_txt)}</div>
  <div><b>逐项未过原因：</b>{'；'.join(_esc(x.get('label') or '') for x in (r.get('failed_gates') or [])) or '无'}</div>
  <div style="margin-top:8px;"><b>年度收益 vs 沪深300ETF：</b></div>
  <table class="yrs"><thead><tr><th>年份</th><th>策略</th><th>沪深300ETF</th><th>超额</th></tr></thead><tbody>{yearly_rows}</tbody></table>
  <div class="vt-muted" style="margin-top:6px;">注：延迟为收益序列错位1日保守近似；参数扰动为持仓数-1与调仓周期×1.5；Top10%为平仓交易笔数前10%的盈利交易。前向当前 {_esc((g.get("forward") or {}).get("days", 0))}/60 个交易日。</div>
</div>"""
        modals.append(f'<div class="vt-modal" id="{mid}" aria-hidden="true"><div class="vt-modal-card"><button type="button" class="vt-modal-close" onclick="closeVtModal()" aria-label="关闭">×</button>{modal_body}</div></div>')
        trs.append(
            f"""<tr>
  <td><div class="name">{_esc(r.get("name"))}</div><div class="sub">{_fmt_group(r)}</div></td>
  <td>{_verdict_badge(r)}<div class="sub">核心门槛 {_esc(r.get("core_pass", 0))}/{_esc(r.get("core_total", 7))}</div></td>
  <td class="num"><b>{_esc(r.get("score"))}</b><div class="sub">/100</div></td>
  <td class="num">{_pct(m.get("ann_ret"))}<div class="sub">基准 {_pct(m.get("bench_ann"))}<br>超额 {_pct(m.get("excess_ann"))}</div></td>
  <td class="num">{_pct(m.get("cost_ann"))}<div class="sub">超额 {_pct(m.get("cost_excess"))}</div></td>
  <td class="num">{_pct(m.get("max_dd"))}<div class="sub">波动 {_num(m.get("vol"), 1)}%</div></td>
  <td>
    {_flag(bool((g.get("cost_25bp") or {}).get("ok")), "25bp成本")}
    {_flag(bool((g.get("significance") or {}).get("ok")), "显著")}
    {_flag(bool((g.get("half_consistency") or {}).get("ok")), "前后一致")}
    {_flag(bool((g.get("drawdown") or {}).get("ok")), "回撤")}
    {_flag(bool((g.get("drop_top") or {}).get("ok")), "剔Top10%")}
    {_flag(bool((g.get("delay") or {}).get("ok")), "延迟1日")}
    {_flag(bool((g.get("param") or {}).get("ok")), "参数扰动")}
    <div class="sub">未过：{_esc(fail_txt)}</div>
  </td>
  <td class="num">{_num(m.get("capacity_p95_pct"), 1)}%<div class="sub">中位 {_num(m.get("capacity_median_pct"), 2)}%</div></td>
  <td class="num">{_esc((g.get("forward") or {}).get("days", 0))}/60<div class="sub">日</div></td>
  <td><button type="button" class="vt-modal-btn" onclick="openVtModal('{mid}')">明细</button></td>
</tr>"""
        )

    untest = [r for r in rows if not r.get("metrics")]
    biased = [r for r in untest if r.get("verdict_code") == "biased"]
    forward = [r for r in untest if r.get("verdict_code") != "biased"]

    def _simple_cards(items: List[Dict[str, Any]]) -> str:
        out = []
        for r in items:
            note = ((r.get("data") or {}).get("note") or r.get("verdict_note") or "")
            out.append(
                f'<div class="vt-card" style="padding:11px 13px;box-shadow:none;"><div style="display:flex;justify-content:space-between;gap:8px;align-items:flex-start;"><div><div class="vt-cname" style="font-size:13px;margin-top:0;">{_esc(r.get("name"))}</div><div class="vt-role">{_fmt_group(r)}</div></div>{_verdict_badge(r)}</div><div class="vt-list">{_esc(note)}</div></div>'
            )
        return "".join(out)

    js = """
<script>
function openVtModal(id){var m=document.getElementById(id); if(m){m.classList.add('open');m.setAttribute('aria-hidden','false');document.body.style.overflow='hidden';}}
function closeVtModal(){document.querySelectorAll('.vt-modal.open').forEach(function(m){m.classList.remove('open');m.setAttribute('aria-hidden','true');});document.body.style.overflow='';}
document.addEventListener('click',function(e){if(e.target&&e.target.classList&&e.target.classList.contains('vt-modal'))closeVtModal();});
document.addEventListener('keydown',function(e){if(e.key==='Escape')closeVtModal();});
</script>"""
    return f"""
<section class="sec" id="scorecard">
  <div class="sec-head"><div class="sec-dot"></div><h2 class="sec-title">逐策略评分卡（{sm.get("total", 0)} 套全量）</h2><div class="sec-note">通过 {sm.get("pass", 0)} · 候选观察 {sm.get("watch", 0)} · 弱观察 {sm.get("weak_watch", 0)} · 淘汰 {sm.get("drop", 0)} · 不可验证 {sm.get("untestable", 0)}</div></div>
  <div class="vt-alert blue" style="margin-top:0;margin-bottom:12px;"><b>门槛定义：</b>通过 = 数据合规 + ≥5年且≥30笔平仓样本 + 额外单边25bp成本档为正 + 2倍成本后正收益且正超额 + 多重检验显著 + 前后半段超额方向一致 + 路径最大回撤≤50%且最大单笔亏损≤20% + 剔除Top10%交易仍正 + 延迟1日仍正 + 参数扰动全部为正 + 容量达标 + 前向≥60日；缺一项都不能标「通过」。验证分满分 100 只是排序工具，不等于可投资。</div>
  <div class="vt-wrap">
    <table class="vt">
      <colgroup><col style="width:15%;"><col style="width:10%;"><col style="width:5%;"><col style="width:13%;"><col style="width:12%;"><col style="width:8%;"><col style="width:18%;"><col style="width:9%;"><col style="width:5%;"><col style="width:5%;"></colgroup>
      <thead><tr><th>策略</th><th>结论</th><th>验证分</th><th>10年化 / 基准</th><th>2倍成本年化</th><th>最大回撤</th><th>稳健性</th><th>容量 p95</th><th>前向</th><th>明细</th></tr></thead>
      <tbody>{"".join(trs)}</tbody>
    </table>
  </div>
  <div class="vt-grid2" style="margin-top:14px;">
    <div class="card">
      <div style="font-size:13.5px;font-weight:800;margin-bottom:8px;">有偏、不能做历史回测（{len(biased)} 套）</div>
      <div class="vt-cards">{_simple_cards(biased)}</div>
    </div>
    <div class="card">
      <div style="font-size:13.5px;font-weight:800;margin-bottom:8px;">仅前向模拟、无 PIT 历史（{len(forward)} 套）</div>
      <div class="vt-cards">{_simple_cards(forward)}</div>
      <div class="vt-muted" style="margin-top:9px;">这 {len(forward)} 套已纳入模拟盘各 100 万，但从 2026-12-16 才开始，不能把今日评分回填成历史收益。</div>
    </div>
  </div>
  {"".join(modals)}
  {js}
</section>
"""


def _render_shortlist(s: Dict[str, Any], rows_by: Dict[str, Dict[str, Any]]) -> str:
    shortlist = s.get("shortlist") or []
    cards = []
    for it in shortlist:
        r = rows_by.get(it["id"]) or {}
        m = r.get("metrics") or {}
        g = r.get("gates") or {}
        missing = []
        for key, lab in [
            ("sample", "样本不足"),
            ("cost_25bp", "25bp成本档未过"),
            ("significance", "显著性未过"),
            ("half_consistency", "前后半段方向不一致"),
            ("drawdown", "回撤超限"),
            ("drop_top", "依赖Top10%交易"),
            ("delay", "延迟1日失效"),
            ("param", "参数不稳"),
            ("capacity", "容量不足"),
            ("forward", "前向未满60日"),
        ]:
            if not (g.get(key) or {}).get("ok"):
                missing.append(lab)
        missing_txt = "、".join(missing)
        cards.append(
            f"""<div class="vt-card">
  <div class="vt-role">{_fmt_group(r)} · 验证分 {_esc(it.get("score"))}/100</div>
  <div class="vt-cname">{_esc(it.get("name"))}</div>
  <div class="vt-metrics">
    <div>年化<b>{_pct(m.get("ann_ret"))}</b></div>
    <div>2倍成本超额<b>{_pct(m.get("cost_excess"))}</b></div>
    <div>最大回撤<b>{_pct(m.get("max_dd"))}</b></div>
    <div>p校正<b>{_esc(m.get("p_adj"))}</b></div>
  </div>
  <div class="vt-list"><b>未过门槛：</b>{_esc(missing_txt or "无")}<br><b>定性：</b>弱观察，成本后仍为正但证据不足，禁止当实盘名单。</div>
</div>"""
        )
    if not cards:
        cards.append('<div class="vt-blk">当前没有策略达到候选/弱观察门槛，观察池为空；不凑数。</div>')

    # 相关性矩阵
    corr = s.get("correlation") or {}
    cids = corr.get("ids") or []
    mat = corr.get("matrix") or []
    corr_html = ""
    show_ids = [it["id"] for it in shortlist if it["id"] in cids]
    if len(show_ids) >= 2 and mat:
        idxs = [cids.index(x) for x in show_ids]
        head = "".join(f'<th>{_esc(rows_by.get(cids[i], {}).get("name", cids[i]))}</th>' for i in idxs)
        body_rows = []
        for i in idxs:
            cells = []
            for j in idxs:
                try:
                    v = float(mat[i][j])
                except Exception:
                    v = 0.0
                hot = " hot" if i != j and abs(v) > 0.85 else ""
                cells.append(f'<td class="num{hot}">{v:.2f}</td>')
            body_rows.append(f'<tr><th>{_esc(rows_by.get(cids[i], {}).get("name", cids[i]))}</th>{"".join(cells)}</tr>')
        corr_html = f"""<div class="card" style="margin-top:12px;">
  <div style="font-size:13.5px;font-weight:800;margin-bottom:8px;">观察池日收益相关性（两两 ≤0.85 才同时保留）</div>
  <div class="vt-scrollwide"><table class="vt-corr"><thead><tr><th>策略</th>{head}</tr></thead><tbody>{"".join(body_rows)}</tbody></table></div>
  <div class="vt-muted" style="margin-top:8px;">相关性用 2016–2026 对齐后的日收益计算；高相关不代表同方向，负相关也会被剔除。</div>
</div>"""
    skipped = s.get("shortlist_skipped") or []
    skip_txt = ""
    if skipped:
        skip_txt = '<div class="vt-muted" style="margin-top:8px;">因高相关被剔除：' + "；".join(
            f'{_esc(x.get("name"))}（{_esc("、".join(x.get("reasons") or []))}）' for x in skipped
        ) + "</div>"
    fi = s.get("factor_incremental") or {}
    design = "".join(f"<li>{_esc(x)}</li>" for x in (fi.get("validation_design") or []))
    return f"""
<section class="sec" id="shortlist">
  <div class="sec-head"><div class="sec-dot"></div><h2 class="sec-title">低相关观察池与评分增量验证</h2><div class="sec-note">当前仅 {len(shortlist)} 套弱观察 · 不足 3–5 套合格策略</div></div>
  <div class="vt-alert" style="margin-top:0;margin-bottom:12px;"><b>注意：</b>{_esc(s.get("shortlist_note") or "")} 现在 4 套都只是「弱观察」，均未通过显著性、剔除Top10%交易和前向≥60日，不能作为实盘推荐。</div>
  <div class="vt-cards">{''.join(cards)}</div>
  {corr_html}
  {skip_txt}
  <div class="vt-blk" style="margin-top:14px;">
    <div class="vt-block-title">{_esc(fi.get("title") or "三视角评分/财务安全度增量验证")} {_badge(fi.get("status") or "blocked")}</div>
    <div><b>为什么现在测不了：</b>{_esc(fi.get("reason") or "")}</div>
    <div style="margin-top:4px;"><b>已有：</b>{_esc(fi.get("what_is_available") or "")}</div>
    <div style="margin-top:4px;"><b>补齐后的检验设计：</b><ul>{design}</ul></div>
  </div>
</section>
"""


def _render_capital(s: Dict[str, Any]) -> str:
    cv = s.get("capital_validation") or {}
    orig = cv.get("original_plan") or {}
    div = cv.get("diversified_plan") or {}
    ost = orig.get("stats") or {}
    d_same = div.get("same_window_stats") or {}
    d_long = div.get("long_window_stats") or {}
    dca = div.get("dca_vs_lump") or {}
    dca_orig = orig.get("dca_vs_lump") or {}
    tst = cv.get("t_strategy_validation") or {}
    rules = "".join(f"<li>{_esc(x)}</li>" for x in (cv.get("hard_rules") or []))

    def compare_row(label: str, st: Dict[str, Any], note: str) -> str:
        met = "是" if st.get("target_10pct_met") else "否"
        return f"""<tr>
  <td><b>{_esc(label)}</b><div class="sub">{_esc(note)}</div></td>
  <td class="num">{_pct(st.get("ann_ret"))}</td>
  <td class="num">{_pct(st.get("max_dd"))}</td>
  <td class="num">{_pct(st.get("rolling_1y_loss_prob_pct"))}</td>
  <td class="num">{_pct(st.get("rolling_1y_worst_pct"))}</td>
  <td class="num">{_pct(st.get("rolling_1y_p5_pct"))}</td>
  <td>{_badge("pass" if st.get("target_10pct_met") else "drop", "达标" if st.get("target_10pct_met") else "未达")}</td>
</tr>"""

    comp_rows = (
        compare_row(orig.get("label") or "原约束方案", ost, orig.get("window_note") or "共同史区间")
        + compare_row("分散模板·同窗口", d_same, "10股80% + 现金20%，同 2022-04 起点")
        + compare_row("分散模板·10年", d_long, "10股80% + 现金20%，2016-01 起")
    )

    def dca_row(title: str, d: Dict[str, Any]) -> str:
        if not d:
            return ""
        lum = d.get("lump") or {}
        dca_o = d.get("dca") or {}
        return f"""<tr>
  <td><b>{_esc(title)}</b><div class="sub">滚动窗口 {_esc(d.get("windows"))} 个</div></td>
  <td class="num">{_pct(lum.get("avg_1y_ret_pct"))} / {_pct(lum.get("loss_prob_pct"))}</td>
  <td class="num">{_pct(dca_o.get("avg_1y_ret_pct"))} / {_pct(dca_o.get("loss_prob_pct"))}</td>
  <td class="num">{_pct(lum.get("p5_pct"))} → {_pct(dca_o.get("p5_pct"))}</td>
  <td class="num">{_pct(lum.get("worst_pct"))} → {_pct(dca_o.get("worst_pct"))}</td>
</tr>"""

    stocks = div.get("stocks") or []
    stock_rows = "".join(
        f'<tr><td>{_esc(x.get("code"))}</td><td>{_esc(x.get("name"))}</td><td>{_esc(x.get("sector"))}</td><td class="num">{_num(x.get("target_pct"), 0)}%</td></tr>' for x in stocks
    )
    return f"""
<section class="sec" id="capital">
  <div class="sec-head"><div class="sec-dot"></div><h2 class="sec-title">3000万方案：历史压力测试与硬性规则</h2><div class="sec-note">目标「年化10%且持有期间不亏损」不能保证</div></div>
  <div class="vt-alert red" style="margin-top:0;margin-bottom:12px;"><b>先说结论：</b>没有任何权益组合能保证「持有期间不亏损」。10 年分散模板年化 {_pct(d_long.get("ann_ret"))} 看似达标，但最大回撤 {_pct(d_long.get("max_dd"))}、滚动 1 年亏损概率 {_pct(d_long.get("rolling_1y_loss_prob_pct"))}；原四股约束方案（2022-04 起）年化 {_pct(ost.get("ann_ret"))}，最大回撤 {_pct(ost.get("max_dd"))}，同样没达到 10%。</div>
  <div class="vt-wrap">
    <table class="vt" style="min-width:920px;">
      <colgroup><col style="width:31%;"><col style="width:11%;"><col style="width:11%;"><col style="width:14%;"><col style="width:11%;"><col style="width:11%;"><col style="width:11%;"></colgroup>
      <thead><tr><th>方案</th><th>年化收益</th><th>最大回撤</th><th>滚动1年亏损概率</th><th>最差滚动1年</th><th>滚动1年5%分位</th><th>10%目标</th></tr></thead>
      <tbody>{comp_rows}</tbody>
    </table>
  </div>
  <div class="vt-note" style="margin-top:8px;color:var(--muted);">口径：前复权日线（隐含分红调整）、每 20 个交易日调回目标权重、单边成本 0.1%；原四股从中国海油上市后的 2022-04-21 起才有完整共同区间。分散模板为静态压力测试名单（按今日大盘蓝筹选定，仍有选择偏差），不是最终推荐。</div>

  <div class="vt-grid2" style="margin-top:14px;">
    <div class="card">
      <div style="font-size:13.5px;font-weight:800;margin-bottom:8px;">分批建仓 vs 一次性投入（历史滚动1年窗口）</div>
      <div class="vt-wrap"><table class="vt-mini">
        <thead><tr><th>样本</th><th>一次性：平均收益 / 亏损概率</th><th>分5批：平均收益 / 亏损概率</th><th>5%分位：一次→分批</th><th>最差：一次→分批</th></tr></thead>
        <tbody>
          {dca_row("分散模板·10年", dca)}
          {dca_row("原约束四股·2022起", dca_orig)}
        </tbody>
      </table></div>
      <div class="vt-note" style="margin-top:8px;"><b>真实结果：</b>分批没有消除亏损，在这组样本里平均收益还更低、亏损概率未下降，只略微改善了 5% 分位尾部；它能降低「一次性买在山顶」的后悔，不是保本工具。</div>
    </div>
    <div class="card">
      <div style="font-size:13.5px;font-weight:800;margin-bottom:8px;">做 T 验证：{_badge("blocked", "硬性关闭")}</div>
      <div class="vt-note"><b>{_esc(tst.get("label") or "做T模块")}：</b>{_esc(tst.get("reason") or "")}</div>
      <div class="vt-note" style="margin-top:6px;"><b>补齐条件：</b>{_esc(tst.get("needed") or "")}</div>
      <div class="vt-block-title" style="margin-top:12px;">硬性止损与仓位规则</div>
      <div class="vt-note"><ul>{rules}</ul></div>
    </div>
  </div>
  <details style="margin-top:12px;background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:12px 14px;">
    <summary style="cursor:pointer;font-weight:800;font-size:13px;">展开：10 股压力测试模板名单（8%×10 + 现金 20%）</summary>
    <div class="vt-wrap" style="margin-top:10px;"><table class="vt-mini"><thead><tr><th>代码</th><th>名称</th><th>行业</th><th>目标权重</th></tr></thead><tbody>{stock_rows}</tbody></table></div>
    <div class="vt-muted" style="margin-top:6px;">{_esc(div.get("note") or "")}</div>
  </details>
</section>
"""


def _render_ladder(s: Dict[str, Any]) -> str:
    l = s.get("funding_ladder") or {}
    cur = int(l.get("current_stage") or 0)
    stages = []
    for st in l.get("stages") or []:
        sn = int(st.get("stage") or 0)
        on = " on" if sn == cur else ""
        cap = _money(st.get("capital")) if st.get("capital") else "0 元"
        stages.append(
            f"""<div class="vt-stage{on}">
  {f'<div class="vt-stagelabel">当前阶段</div>' if sn == cur else ''}
  <div class="vt-role">阶段 {sn} · 资金 {_num(st.get("capital_pct"), 0)}%</div>
  <div class="s-cap">{_esc(st.get("name"))}</div>
  <div class="s-cap" style="font-size:15px;color:var(--brand);">{cap}</div>
  <div class="s-gate"><b>进入闸门：</b>{_esc(st.get("gate"))}</div>
  <div class="s-kill"><b>降级/止损：</b>{_esc(st.get("kill"))}</div>
</div>"""
        )
    reasons = "".join(f"<li>{_esc(x)}</li>" for x in (l.get("blocked_reasons") or []))
    return f"""
<section class="sec" id="ladder">
  <div class="sec-head"><div class="sec-dot"></div><h2 class="sec-title">资金放大阶梯：0 → 5% → 20% → 3000万</h2><div class="sec-note">当前：阶段 {cur} · {_money(l.get("current_capital"))} · 前向 {l.get("forward_days")}/{l.get("forward_days_needed")} 日</div></div>
  <div class="vt-ladder">{"".join(stages)}</div>
  <div class="vt-blk" style="margin-top:12px;">
    <div class="vt-block-title">当前为什么停在阶段 {cur}：</div>
    <ul style="margin:4px 0 0;padding-left:18px;">{reasons}</ul>
    <div class="vt-muted" style="margin-top:6px;">即使交易日达到门槛，系统也只给「可进入下一阶段复核」的提示；必须人工核对前向超额、回撤与滑点后，才允许投入下一档资金。</div>
  </div>
</section>
"""


def render_validation_page(snapshot: Dict[str, Any]) -> str:
    rows = snapshot.get("strategies") or []
    rows_by = {r.get("id"): r for r in rows}
    body = (
        _header("quant_center.html", "返回量化中心", "策略验证与实盘闸门")
        + _CSS_EXTRA
        + '<main class="wrap">'
        + _render_hero(snapshot)
        + _render_steps(snapshot)
        + _render_audit(snapshot)
        + _render_future_leak(snapshot)
        + _render_scorecard(snapshot, rows)
        + _render_shortlist(snapshot, rows_by)
        + _render_capital(snapshot)
        + _render_ladder(snapshot)
        + f'<div class="vt-muted" style="margin-top:18px;line-height:1.7;">{_esc(snapshot.get("limits_note") or "")}</div>'
        + "</main>"
    )
    html = _page("策略验证与实盘闸门 · AlphaScope", body)
    html = html.replace(
        "本页由本地量化引擎静态生成，驱动指标来自新浪财经外盘合约实时报价，个股数据来自已生成的研报快照。<br />\n    板块研究框架为规则化知识沉淀，不构成投资建议；如指标显示「人工跟踪」，说明该变量暂无自动数据源，需人工核对。",
        "本页由本地量化引擎基于 2015–2026 真实日线缓存离线生成；验证通过不等于未来不亏损，不构成投资建议。<br />\n    缺少 PIT 财务、历史退市/ST 与分钟级数据的地方已明确标注，不用当前快照或日线伪造验证结果。",
    )
    return html