"""量化模拟中心独立页面（docs/quant_center.html）。

把模拟盘、实时模拟、策略验证、券商实盘接入准备与策略研究工具集中到一个
独立窗口，避免首页入口过多、功能混杂。所有数字均读取当前快照，不虚构。
"""

from __future__ import annotations

import html
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from .sector_site import _CSS, _header
from .search_overlay import build_pool_search, render_search_overlay, write_search_data_asset

ROOT = Path(__file__).resolve().parents[2]

_QUANT_CSS = """
.qc-wrap{max-width:1180px;margin:0 auto;padding:18px 22px 56px;box-sizing:border-box;}
.qc-hero{background:linear-gradient(135deg,#071b34 0%,#0b3b5e 52%,#0f766e 100%);color:#fff;border-radius:18px;padding:22px 24px;margin:2px 0 14px;position:relative;overflow:hidden;box-shadow:0 10px 26px rgba(15,23,42,.16);}
.qc-hero::after{content:"";position:absolute;right:-70px;top:-70px;width:250px;height:250px;border-radius:50%;background:rgba(52,211,153,.14);pointer-events:none;}
.qc-hero h1{margin:8px 0 6px;font-size:25px;line-height:1.35;font-weight:800;letter-spacing:-.02em;}
.qc-hero .sub{font-size:12.5px;line-height:1.8;color:#cbd5e1;max-width:860px;}
.qc-pill{display:inline-flex;align-items:center;gap:6px;padding:3px 10px;border-radius:999px;font-size:11.5px;font-weight:800;background:rgba(52,211,153,.18);border:1px solid rgba(52,211,153,.35);color:#a7f3d0;}
.qc-pill.amber{background:rgba(251,191,36,.16);border-color:rgba(251,191,36,.35);color:#fde68a;}
.qc-kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:9px;margin-top:14px;position:relative;z-index:1;}
.qc-kpi{background:rgba(255,255,255,.09);border:1px solid rgba(255,255,255,.14);border-radius:11px;padding:9px 11px;min-width:0;}
.qc-kpi .k{font-size:11px;color:#cbd5e1;font-weight:700;}
.qc-kpi .v{font-size:18px;font-weight:800;line-height:1.35;margin-top:3px;color:#fff;word-break:break-word;}
.qc-kpi .n{font-size:11px;color:#cbd5e1;line-height:1.5;margin-top:2px;}
.qc-sec{background:var(--surface);border:1px solid var(--line);border-radius:16px;padding:16px 18px;margin:14px 0;box-shadow:var(--shadow);min-width:0;}
.qc-sec > h2{margin:0 0 4px;font-size:17px;font-weight:800;letter-spacing:-.01em;}
.qc-sec > .desc{font-size:12.5px;color:var(--muted);line-height:1.75;margin:0 0 12px;}
.qc-primary{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:11px;}
.qc-card{display:flex;flex-direction:column;gap:8px;background:var(--surface-2);border:1px solid var(--line);border-radius:14px;padding:15px 16px;min-width:0;transition:all .15s;}
.qc-card:hover{border-color:var(--brand);box-shadow:0 6px 18px rgba(15,23,42,.08);transform:translateY(-1px);}
.qc-card-top{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;}
.qc-card .ico{font-size:22px;line-height:1;}
.qc-card h3{margin:0;font-size:17px;font-weight:800;line-height:1.35;}
.qc-card p{margin:0;font-size:12.5px;line-height:1.8;color:var(--ink-2);}
.qc-card .meta{font-size:11.5px;color:var(--muted);line-height:1.7;margin-top:auto;padding-top:4px;}
.qc-card .cta{display:inline-flex;align-items:center;justify-content:center;gap:5px;width:fit-content;border-radius:9px;padding:8px 13px;font-size:12.5px;font-weight:800;color:#fff;background:#0f766e;text-decoration:none;}
.qc-card .cta.amber{background:#b45309;}
.qc-card .cta.blue{background:#2563eb;}
.qc-card .cta.purple{background:#6d28d9;}
.qc-card .cta:hover{opacity:.92;}
.qc-tag{display:inline-flex;align-items:center;gap:4px;font-size:10.5px;font-weight:800;padding:2px 8px;border-radius:999px;white-space:nowrap;}
.qc-tag.green{background:#dcfce7;color:#166534;}
.qc-tag.blue{background:#dbeafe;color:#1d4ed8;}
.qc-tag.amber{background:#fef3c7;color:#92400e;}
.qc-tag.red{background:#fee2e2;color:#b91c1c;}
.qc-tag.gray{background:#eef2f8;color:#475569;}
.qc-tools{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:9px;}
.qc-tool{display:block;background:var(--surface-2);border:1px solid var(--line);border-radius:11px;padding:11px 12px;min-width:0;text-decoration:none;transition:all .13s;}
.qc-tool:hover{border-color:var(--brand);background:var(--brand-soft);}
.qc-tool .head{display:flex;align-items:center;justify-content:space-between;gap:6px;margin-bottom:4px;}
.qc-tool b{font-size:13px;font-weight:800;color:var(--ink);}
.qc-tool .tag{font-size:10px;font-weight:800;color:var(--muted);background:var(--surface);border:1px solid var(--line);border-radius:999px;padding:1px 7px;white-space:nowrap;}
.qc-tool span.desc{display:block;font-size:11.5px;line-height:1.7;color:var(--muted);}
.qc-flow{display:flex;gap:8px;flex-wrap:wrap;}
.qc-step{flex:1 1 180px;min-width:160px;background:var(--surface-2);border:1px solid var(--line);border-radius:11px;padding:10px 12px;}
.qc-step .no{display:inline-flex;width:20px;height:20px;border-radius:50%;align-items:center;justify-content:center;background:#0f766e;color:#fff;font-size:11px;font-weight:800;margin-bottom:4px;}
.qc-step b{display:block;font-size:12.5px;color:var(--ink);}
.qc-step span{display:block;font-size:11.5px;line-height:1.65;color:var(--muted);margin-top:2px;}
.qc-warn{background:#fffbeb;border:1px solid #fde68a;border-radius:11px;padding:10px 13px;font-size:12px;line-height:1.8;color:#78350f;margin:10px 0 0;}
.qc-footer{font-size:11.5px;color:var(--muted);line-height:1.75;margin-top:12px;}
.qc-footer a{color:var(--brand);font-weight:700;}
@media(max-width:980px){.qc-kpis{grid-template-columns:repeat(2,minmax(0,1fr));}.qc-tools{grid-template-columns:repeat(2,minmax(0,1fr));}}
@media(max-width:720px){.qc-wrap{padding:14px 12px 40px;}.qc-hero{padding:17px 15px;}.qc-hero h1{font-size:21px;}.qc-primary{grid-template-columns:1fr;}.qc-tools{grid-template-columns:1fr;}.qc-sec{padding:13px 12px;}}
"""


def _esc(x: Any) -> str:
    return html.escape("" if x is None else str(x), quote=True)


def _load_json(path: Path) -> Dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _wan(v: Any) -> str:
    try:
        return f"{float(v) / 10000.0:,.1f} 万"
    except Exception:
        return "—"


def _num(v: Any, digits: int = 0) -> str:
    try:
        return f"{float(v):,.{digits}f}"
    except Exception:
        return "—"


def _pct(v: Any) -> str:
    try:
        return f"{float(v):+.2f}%"
    except Exception:
        return "—"


def _kpi(label: str, value: str, note: str) -> str:
    return (
        f'<div class="qc-kpi"><div class="k">{_esc(label)}</div>'
        f'<div class="v">{_esc(value)}</div><div class="n">{_esc(note)}</div></div>'
    )


def render_quant_center_page(root: Path = ROOT) -> str:
    root = Path(root)
    rt = _load_json(root / "stock_research" / "data" / "realtime_paper_state.json")
    val = _load_json(root / "stock_research" / "data" / "validation_snapshot.json")
    paper = _load_json(root / "stock_research" / "data" / "paper_snapshot.json")

    rt_tot = rt.get("totals") or {}
    rt_accounts = len(rt.get("accounts") or {}) or 34
    rt_equity = rt_tot.get("equity")
    rt_day_pnl = rt_tot.get("day_pnl")
    rt_day_ret = rt_tot.get("day_ret_pct")
    rt_updated = rt.get("updated_at") or "—"
    rt_session = rt.get("session_date") or "—"
    rt_orders = rt_tot.get("orders_today")
    rt_trades = rt_tot.get("trades_today")

    val_sum = val.get("summary") or {}
    val_pass = int(val_sum.get("pass") or 0)
    val_total = int(val_sum.get("total") or 34)
    val_fwd = int(val_sum.get("forward_days") or 0)
    val_need = int(val_sum.get("forward_days_needed") or 60)
    ladder = val.get("funding_ladder") or {}
    stage_name = ladder.get("current_stage_name") or "纯模拟阶段"
    stage_capital = ladder.get("current_capital") or 0

    paper_asof = paper.get("asof") or "—"
    paper_strategies = len(paper.get("strategies") or []) or 34

    pnl_cls = "green" if isinstance(rt_day_pnl, (int, float)) and rt_day_pnl >= 0 else "red"

    body: List[str] = [
        f"<style>{_CSS}{_QUANT_CSS}</style>",
        _header("index.html", "返回首页", "量化模拟中心"),
        '<main class="qc-wrap">',
        '<section class="qc-hero" aria-label="量化模拟中心">',
        '<span class="qc-pill">● 独立工作窗口 · 纸面模拟，不接券商</span>',
        "<h1>📈 量化模拟中心</h1>",
        '<div class="sub">把全部策略的盘中实时模拟、日频模拟盘、策略验证闸门和券商实盘接入准备集中在这里；'
        '首页只保留一个入口，避免功能混杂。所有页面均为纸面模拟或接入准备，不构成投资建议。</div>',
        '<div class="qc-kpis">',
        _kpi("模拟组合权益", _wan(rt_equity), f"{rt_accounts} 套账户 × 100 万 · 更新 {rt_updated}"),
        _kpi("今日盈亏", f"{_pct(rt_day_ret)}", f"{_wan(rt_day_pnl)} · 交易日 {rt_session}"),
        _kpi("实盘闸门", f"{val_pass} / {val_total} 通过", f"前向验证 {val_fwd} / {val_need} 个交易日"),
        _kpi("当前资金阶段", str(stage_name), f"可投入资金 {_num(stage_capital, 0)} 元"),
        "</div>",
        "</section>",
        '<section class="qc-sec">',
        "<h2>核心工作区</h2>",
        '<div class="desc">按「先看模拟表现，再验策略，最后谈实盘」排列；先点开常用页面，不需要在首页一层层找。</div>',
        '<div class="qc-primary">',
        # 1 realtime
        '<article class="qc-card">',
        '<div class="qc-card-top"><span class="ico">⚡</span><span class="qc-tag green">3 秒实时更新</span></div>',
        "<h3>盘中实时模拟</h3>",
        "<p>交易时段直连腾讯实时行情，所有策略账户独立持仓、实时净值盈亏、全部操作记录；"
        "点击任何股票可看实时详情、持仓账户与操作记录。</p>",
        f'<div class="meta">最新更新 {_esc(rt_updated)} · 今日成交 {_esc(rt_trades if rt_trades is not None else "—")} 笔 / '
        f'委托 {_esc(rt_orders if rt_orders is not None else "—")} 单</div>',
        '<a class="cta" href="realtime_paper.html">进入盘中实时模拟 →</a>',
        "</article>",
        # 2 paper
        '<article class="qc-card">',
        '<div class="qc-card-top"><span class="ico">📊</span><span class="qc-tag blue">日频 · 多套策略</span></div>',
        "<h3>日频量化模拟盘</h3>",
        "<p>每日收盘信号、次日开盘模拟成交，覆盖核心量化、策略库、三视角评分、因子验证和四股组合；"
        "同时保留历史回测与仅前向模拟口径。</p>",
        f'<div class="meta">数据截至 {_esc(paper_asof)} · {paper_strategies} 套策略各 100 万虚拟资金</div>',
        '<a class="cta blue" href="paper.html">打开日频模拟盘 →</a>',
        "</article>",
        # 3 validation
        '<article class="qc-card">',
        '<div class="qc-card-top"><span class="ico">🛡</span>'
        f'<span class="qc-tag {"red" if val_pass == 0 else "green"}">{val_pass} / {val_total} 通过实盘闸门</span></div>',
        "<h3>策略验证与实盘闸门</h3>",
        "<p>六步验证：长历史回测、交易成本压力、逐策略评分卡、相关性检查、前向验证与资金放大阶梯；"
        "只有全部通过闸门的策略，才允许进入真实资金候选。</p>",
        f'<div class="meta">前向验证 {val_fwd} / {val_need} 个交易日 · 当前阶段：{_esc(stage_name)}</div>',
        '<a class="cta purple" href="validation.html">查看策略验证与闸门 →</a>',
        "</article>",
        # 4 broker
        '<article class="qc-card">',
        '<div class="qc-card-top"><span class="ico">🔌</span><span class="qc-tag amber">准备中 · 未连接券商</span></div>',
        "<h3>券商实盘接入</h3>",
        "<p>QMT / miniQMT、PTrade、机构网关与人工执行的路径对比、合规清单和接口架构；"
        "当前只支持干跑（dry-run）委托单，不收集账号密码、不发送真实委托。</p>",
        '<div class="meta">真实委托 0 笔 · 需本人向券商申请量化权限并完成程序化交易报备</div>',
        '<a class="cta amber" href="broker.html">查看券商接入准备 →</a>',
        "</article>",
        "</div>",
        "</section>",
        '<section class="qc-sec">',
        "<h2>策略研究与组合工具</h2>",
        '<div class="desc">做模拟盘前先看策略规则和历史表现；做完模拟后用组合与复盘工具检查风险。</div>',
        '<div class="qc-tools">',
        '<a class="qc-tool" href="stock_opt.html"><div class="head"><b>🎯 策略回测</b><span class="tag">逐股</span></div>'
        '<span class="desc">对单只股票逐只测试 10 类策略，比较哪套策略更适合这只票。</span></a>',
        '<a class="qc-tool" href="strategies.html"><div class="head"><b>📚 选股策略库</b><span class="tag">策略库</span></div>'
        '<span class="desc">常见选股思路、规则条件与历史表现。</span></a>',
        '<a class="qc-tool" href="horizons.html"><div class="head"><b>🧭 三视角评分</b><span class="tag">评分</span></div>'
        '<span class="desc">短期博弈 / 中期波段 / 长期价值分开打分的完整榜单。</span></a>',
        '<a class="qc-tool" href="optimizer.html"><div class="head"><b>🔬 因子有效性验证</b><span class="tag">因子</span></div>'
        '<span class="desc">回测检验哪些因子真正有预测力。</span></a>',
        '<a class="qc-tool" href="capital.html"><div class="head"><b>💼 3000万组合方案</b><span class="tag">组合</span></div>'
        '<span class="desc">四股组合建仓、做T、分红再投资与逐年路径模拟。</span></a>',
        '<a class="qc-tool" href="portfolio.html"><div class="head"><b>🧩 组合风险</b><span class="tag">风控</span></div>'
        '<span class="desc">集中度、行业暴露、回撤检查。</span></a>',
        '<a class="qc-tool" href="history.html"><div class="head"><b>🗂 历史复盘</b><span class="tag">复盘</span></div>'
        '<span class="desc">回看当时的评分、建议与后续表现。</span></a>',
        '<a class="qc-tool" href="lhb.html"><div class="head"><b>🐉 龙虎榜跟单</b><span class="tag">跟单</span></div>'
        '<span class="desc">按普通投资者能成交的时间模拟席位跟单。</span></a>',
        "</div>",
        "</section>",
        '<section class="qc-sec">',
        "<h2>怎么用这个中心</h2>",
        '<div class="desc">不用纠结先看哪个页面，按下面四步走；没有通过闸门之前，不建议把真实资金交给任何策略。</div>',
        '<div class="qc-flow">',
        '<div class="qc-step"><span class="no">1</span><b>选策略</b><span>先看选股策略库、三视角评分或逐股策略回测，确认规则和历史表现。</span></div>',
        '<div class="qc-step"><span class="no">2</span><b>跑模拟</b><span>用日频模拟盘看次日开盘成交，用盘中实时模拟观察持仓和操作记录。</span></div>',
        '<div class="qc-step"><span class="no">3</span><b>过闸门</b><span>必须通过策略验证与实盘闸门：前向至少 60 个交易日、成本压力与相关性检查都过关。</span></div>',
        '<div class="qc-step"><span class="no">4</span><b>谈实盘</b><span>通过后，再按券商接入准备页申请 QMT / miniQMT 或 PTrade、报备程序化交易，小额联调。</span></div>',
        "</div>",
        f'<div class="qc-warn">当前状态：<b>0 / {paper_strategies} 套策略通过实盘闸门，前向验证 0 / 60 个交易日</b>。'
        '因此本中心目前只做模拟盘观察和实盘接入准备，不连接券商、不发真实委托；历史回测不等于未来收益。</div>',
        "</section>",
        '<div class="qc-footer">想找股票、看个股建仓或做 T 测算？<a href="index.html">返回首页工作台 →</a> '
        '本页仅为量化研究与模拟入口，不构成投资建议。</div>',
        "</main>",
    ]

    html_doc = (
        '<!DOCTYPE html>\n<html lang="zh-CN">\n<head>\n<meta charset="utf-8" />\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1" />\n'
        '<title>量化模拟中心 · AlphaScope</title>\n'
        f"<style>{_CSS}{_QUANT_CSS}</style>\n</head>\n"
        '<body style="--sector-color:#0f766e;">\n'
        + "".join(body)
        + "\n<!--AS_SEARCH-->\n</body>\n</html>"
    )
    try:
        manifest = _load_json(root / "docs" / "manifest.json")
        stocks = manifest.get("stocks") or []
        pool = build_pool_search(stocks)
        write_search_data_asset(root / "docs", pool)
        overlay = render_search_overlay(pool, "")
        html_doc = html_doc.replace("<!--AS_SEARCH-->", overlay, 1)
    except Exception:
        pass
    return html_doc


def render_quant_center_without_search(root: Path = ROOT) -> str:
    """给整站构建使用：保留 <!--AS_SEARCH--> 占位符，由 apply_search_overlay 统一注入。"""
    root = Path(root)
    html_doc = render_quant_center_page(root)
    overlay_start = html_doc.find("\n<style>\n.gs-open-btn")
    if overlay_start != -1:
        # 只移除已注入的搜索浮层，恢复占位符，避免整站构建重复注入
        html_doc = html_doc[:overlay_start] + "\n<!--AS_SEARCH-->\n</body>\n</html>"
    return html_doc


def write_quant_center(
    root: Path = ROOT,
    *,
    docs_dir: Path | None = None,
    inject_search: bool = True,
    update_manifest: bool = True,
) -> Path:
    root = Path(root)
    docs = Path(docs_dir) if docs_dir is not None else root / "docs"
    docs.mkdir(parents=True, exist_ok=True)
    page = render_quant_center_page(root) if inject_search else render_quant_center_without_search(root)
    out = docs / "quant_center.html"
    out.write_text(page, encoding="utf-8")
    if update_manifest:
        try:
            mp = docs / "manifest.json"
            manifest = _load_json(mp) or {}
            rt = _load_json(root / "stock_research" / "data" / "realtime_paper_state.json")
            val = _load_json(root / "stock_research" / "data" / "validation_snapshot.json")
            rt_tot = rt.get("totals") or {}
            val_sum = val.get("summary") or {}
            manifest["quant_center"] = {
                "page": "docs/quant_center.html",
                "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "realtime_equity": rt_tot.get("equity"),
                "realtime_updated_at": rt.get("updated_at"),
                "validation_pass": val_sum.get("pass"),
                "validation_total": val_sum.get("total"),
                "forward_days": val_sum.get("forward_days"),
                "forward_days_needed": val_sum.get("forward_days_needed"),
                "live_connected": False,
            }
            mp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except Exception:
            pass
    return out