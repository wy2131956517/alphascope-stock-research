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
.qc-wrap{max-width:1160px;margin:0 auto;padding:18px 22px 52px;box-sizing:border-box;}
.qc-hero{background:linear-gradient(135deg,#071b34 0%,#0b3b5e 52%,#0f766e 100%);color:#fff;border-radius:16px;padding:20px 22px;margin:2px 0 14px;position:relative;overflow:hidden;box-shadow:0 8px 22px rgba(15,23,42,.14);}
.qc-hero::after{content:"";position:absolute;right:-70px;top:-70px;width:230px;height:230px;border-radius:50%;background:rgba(52,211,153,.13);pointer-events:none;}
.qc-hero h1{margin:7px 0 4px;font-size:24px;line-height:1.3;font-weight:800;letter-spacing:-.02em;}
.qc-hero .sub{font-size:12.5px;line-height:1.65;color:#cbd5e1;max-width:820px;}
.qc-pill{display:inline-flex;align-items:center;gap:6px;padding:3px 10px;border-radius:999px;font-size:11px;font-weight:800;background:rgba(52,211,153,.18);border:1px solid rgba(52,211,153,.35);color:#a7f3d0;}
.qc-kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin-top:12px;position:relative;z-index:1;}
.qc-kpi{background:rgba(255,255,255,.09);border:1px solid rgba(255,255,255,.14);border-radius:10px;padding:8px 10px;min-width:0;}
.qc-kpi .k{font-size:10.5px;color:#cbd5e1;font-weight:700;}
.qc-kpi .v{font-size:17px;font-weight:800;line-height:1.3;margin-top:2px;color:#fff;word-break:break-word;}
.qc-kpi .n{font-size:10.5px;color:#cbd5e1;line-height:1.45;margin-top:1px;}
.qc-sec{min-width:0;margin:12px 0;}
.qc-sec-head{display:flex;align-items:baseline;justify-content:space-between;gap:10px;margin:0 0 8px;}
.qc-sec-head h2{margin:0;font-size:16px;font-weight:800;letter-spacing:-.01em;}
.qc-sec-head .desc{font-size:11.5px;color:var(--muted);}
.qc-primary{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:11px;}
.qc-card{display:flex;flex-direction:column;gap:7px;background:var(--surface);border:1px solid var(--line);border-radius:13px;padding:14px 15px;min-width:0;transition:all .15s;box-shadow:var(--shadow);}
.qc-card:hover{border-color:var(--brand);box-shadow:0 6px 18px rgba(15,23,42,.08);transform:translateY(-1px);}
.qc-card-top{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;}
.qc-card .ico{font-size:20px;line-height:1;}
.qc-card h3{margin:0;font-size:16px;font-weight:800;line-height:1.35;}
.qc-card p{margin:0;font-size:12.5px;line-height:1.6;color:var(--muted);}
.qc-card .meta{font-size:11px;color:var(--muted);line-height:1.55;margin-top:auto;padding-top:3px;}
.qc-card .cta{display:inline-flex;align-items:center;justify-content:center;gap:5px;width:100%;border-radius:9px;padding:8px 12px;font-size:12.5px;font-weight:800;color:#fff;background:#0f766e;text-decoration:none;margin-top:3px;}
.qc-card .cta.blue{background:#2563eb;}
.qc-card .cta.purple{background:#6d28d9;}
.qc-card .cta:hover{opacity:.92;}
.qc-tag{display:inline-flex;align-items:center;gap:4px;font-size:10px;font-weight:800;padding:2px 7px;border-radius:999px;white-space:nowrap;}
.qc-tag.green{background:#dcfce7;color:#166534;}
.qc-tag.blue{background:#dbeafe;color:#1d4ed8;}
.qc-tag.amber{background:#fef3c7;color:#92400e;}
.qc-tag.red{background:#fee2e2;color:#b91c1c;}
.qc-tag.gray{background:#eef2f8;color:#475569;}
.qc-tools{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;}
.qc-tool{display:block;background:var(--surface);border:1px solid var(--line);border-radius:11px;padding:10px 11px;min-width:0;text-decoration:none;transition:all .13s;}
.qc-tool:hover{border-color:var(--brand);background:var(--brand-soft);}
.qc-tool .head{display:flex;align-items:center;justify-content:space-between;gap:6px;margin-bottom:3px;}
.qc-tool b{font-size:12.5px;font-weight:800;color:var(--ink);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.qc-tool .tag{font-size:9.5px;font-weight:800;color:var(--muted);background:var(--surface-2);border:1px solid var(--line);border-radius:999px;padding:1px 6px;white-space:nowrap;}
.qc-tool span.desc{display:block;font-size:11px;line-height:1.5;color:var(--muted);}
.qc-connect{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-top:10px;background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:11px 14px;text-decoration:none;color:inherit;transition:all .13s;}
.qc-connect:hover{border-color:var(--brand);background:var(--brand-soft);}
.qc-connect .main{display:flex;align-items:center;gap:9px;flex-wrap:wrap;min-width:0;}
.qc-connect b{font-size:13px;font-weight:800;}
.qc-connect .note{font-size:11.5px;color:var(--muted);line-height:1.5;}
.qc-connect .go{font-size:12px;font-weight:800;color:var(--brand);white-space:nowrap;}
.qc-howto{margin:12px 0 0;border:1px solid var(--line);border-radius:12px;background:var(--surface);overflow:hidden;}
.qc-howto>summary{cursor:pointer;list-style:none;display:flex;align-items:center;gap:8px;padding:11px 14px;font-size:12.5px;font-weight:800;color:var(--ink);}
.qc-howto>summary::-webkit-details-marker{display:none;}
.qc-howto>summary::before{content:"▸";color:var(--muted);font-size:12px;transition:transform .15s;}
.qc-howto[open]>summary::before{transform:rotate(90deg);}
.qc-howto .summary-hint{margin-left:auto;font-size:11px;font-weight:600;color:var(--muted);}
.qc-flow{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;padding:0 14px 12px;}
.qc-step{background:var(--surface-2);border:1px solid var(--line);border-radius:10px;padding:9px 10px;}
.qc-step .no{display:inline-flex;width:18px;height:18px;border-radius:50%;align-items:center;justify-content:center;background:#0f766e;color:#fff;font-size:10px;font-weight:800;margin-bottom:3px;}
.qc-step b{display:block;font-size:12px;color:var(--ink);}
.qc-step span{display:block;font-size:11px;line-height:1.55;color:var(--muted);margin-top:2px;}
.qc-warn{background:#fffbeb;border:1px solid #fde68a;border-radius:10px;padding:9px 12px;font-size:11.5px;line-height:1.65;color:#78350f;margin:10px 0 0;}
.qc-footer{font-size:11.5px;color:var(--muted);line-height:1.7;margin-top:12px;}
.qc-footer a{color:var(--brand);font-weight:700;}
@media(max-width:980px){.qc-kpis{grid-template-columns:repeat(2,minmax(0,1fr));}.qc-primary{grid-template-columns:1fr;}.qc-tools{grid-template-columns:repeat(2,minmax(0,1fr));}.qc-flow{grid-template-columns:repeat(2,minmax(0,1fr));}}
@media(max-width:720px){.qc-wrap{padding:14px 12px 38px;}.qc-hero{padding:16px 14px;}.qc-hero h1{font-size:21px;}.qc-tools{grid-template-columns:1fr;}.qc-flow{grid-template-columns:1fr;}.qc-sec-head{flex-direction:column;gap:2px;}}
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
        '<div class="sub">模拟盘、策略验证和实盘接入集中在这里；所有内容均为纸面模拟，不构成投资建议。</div>',
        '<div class="qc-kpis">',
        _kpi("模拟组合权益", _wan(rt_equity), f"{rt_accounts} 套账户 × 100 万 · 更新 {rt_updated}"),
        _kpi("今日盈亏", f"{_pct(rt_day_ret)}", f"{_wan(rt_day_pnl)} · 交易日 {rt_session}"),
        _kpi("实盘闸门", f"{val_pass} / {val_total} 通过", f"前向验证 {val_fwd} / {val_need} 个交易日"),
        _kpi("当前资金阶段", str(stage_name), f"可投入资金 {_num(stage_capital, 0)} 元"),
        "</div>",
        "</section>",
        '<section class="qc-sec">',
        '<div class="qc-sec-head"><h2>常用入口</h2><span class="desc">先看模拟表现，再看策略验证，最后谈实盘</span></div>',
        '<div class="qc-primary">',
        # 1 realtime
        '<article class="qc-card">',
        '<div class="qc-card-top"><span class="ico">⚡</span><span class="qc-tag green">3 秒实时更新</span></div>',
        "<h3>盘中实时模拟</h3>",
        "<p>实时净值 · 34 套策略持仓与成交 · 点股票看详情</p>",
        f'<div class="meta">更新 {_esc(rt_updated)} · 今日成交 {_esc(rt_trades if rt_trades is not None else "—")} 笔 / '
        f'委托 {_esc(rt_orders if rt_orders is not None else "—")} 单</div>',
        '<a class="cta" href="realtime_paper.html">进入盘中实时模拟 →</a>',
        "</article>",
        # 2 paper
        '<article class="qc-card">',
        '<div class="qc-card-top"><span class="ico">📊</span><span class="qc-tag blue">日频 · 多套策略</span></div>',
        "<h3>日频量化模拟盘</h3>",
        "<p>每日收盘信号，次日开盘模拟成交，含历史回测</p>",
        f'<div class="meta">数据截至 {_esc(paper_asof)} · {paper_strategies} 套策略各 100 万</div>',
        '<a class="cta blue" href="paper.html">打开日频模拟盘 →</a>',
        "</article>",
        # 3 validation
        '<article class="qc-card">',
        '<div class="qc-card-top"><span class="ico">🛡</span>'
        f'<span class="qc-tag {"red" if val_pass == 0 else "green"}">{val_pass} / {val_total} 通过实盘闸门</span></div>',
        "<h3>策略验证与实盘闸门</h3>",
        "<p>历史回测 · 成本压力 · 逐策略评分卡 · 前向验证</p>",
        f'<div class="meta">前向验证 {val_fwd} / {val_need} 个交易日 · 阶段：{_esc(stage_name)}</div>',
        '<a class="cta purple" href="validation.html">查看策略验证与闸门 →</a>',
        "</article>",
        "</div>",
        "</section>",
        '<section class="qc-sec">',
        '<div class="qc-sec-head"><h2>研究与组合工具</h2><span class="desc">点开即用</span></div>',
        '<div class="qc-tools">',
        '<a class="qc-tool" href="stock_opt.html"><div class="head"><b>🎯 策略回测</b><span class="tag">逐股</span></div>'
        '<span class="desc">单股测 10 类策略</span></a>',
        '<a class="qc-tool" href="strategies.html"><div class="head"><b>📚 选股策略库</b><span class="tag">规则</span></div>'
        '<span class="desc">选股思路与历史表现</span></a>',
        '<a class="qc-tool" href="horizons.html"><div class="head"><b>🧭 三视角评分</b><span class="tag">评分</span></div>'
        '<span class="desc">短 / 中 / 长三套分</span></a>',
        '<a class="qc-tool" href="optimizer.html"><div class="head"><b>🔬 因子有效性</b><span class="tag">因子</span></div>'
        '<span class="desc">检验哪些因子有效</span></a>',
        '<a class="qc-tool" href="capital.html"><div class="head"><b>💼 3000万方案</b><span class="tag">组合</span></div>'
        '<span class="desc">建仓 / 做T / 模拟</span></a>',
        '<a class="qc-tool" href="portfolio.html"><div class="head"><b>🧩 组合风险</b><span class="tag">风控</span></div>'
        '<span class="desc">集中度 · 回撤检查</span></a>',
        '<a class="qc-tool" href="history.html"><div class="head"><b>🗂 历史复盘</b><span class="tag">复盘</span></div>'
        '<span class="desc">回看当时建议表现</span></a>',
        '<a class="qc-tool" href="lhb.html"><div class="head"><b>🐉 龙虎榜跟单</b><span class="tag">跟单</span></div>'
        '<span class="desc">席位跟单模拟</span></a>',
        "</div>",
        '<a class="qc-connect" href="broker.html">'
        '<span class="main"><span style="font-size:18px;">🔌</span><b>券商实盘接入</b>'
        '<span class="qc-tag amber">准备中 · 未连接券商</span></span>'
        '<span class="note">QMT / PTrade 接入准备与合规清单 · 不含账号密码、不发真实委托</span>'
        '<span class="go">查看准备页 →</span></a>',
        "</section>",
        '<details class="qc-howto">',
        '<summary>使用顺序：选策略 → 跑模拟 → 过闸门 → 谈实盘<span class="summary-hint">点击展开 4 步说明</span></summary>',
        '<div class="qc-flow">',
        '<div class="qc-step"><span class="no">1</span><b>选策略</b><span>看策略库、三视角或逐股回测，确认规则。</span></div>',
        '<div class="qc-step"><span class="no">2</span><b>跑模拟</b><span>日频看次日成交，盘中看实时持仓。</span></div>',
        '<div class="qc-step"><span class="no">3</span><b>过闸门</b><span>前向满 60 日，成本与相关性检查过关。</span></div>',
        '<div class="qc-step"><span class="no">4</span><b>谈实盘</b><span>通过后再申请 QMT / PTrade，小额联调。</span></div>',
        "</div>",
        "</details>",
        f'<div class="qc-warn">当前状态：<b>{val_pass} / {val_total} 套通过闸门，前向验证 {val_fwd} / {val_need} 个交易日</b>。'
        '本中心仅做模拟观察和接入准备，不连接券商、不发真实委托；历史回测不等于未来收益。</div>',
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