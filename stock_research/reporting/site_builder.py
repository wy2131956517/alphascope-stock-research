"""静态投研门户站点生成器 v3.0（克制编辑部美学 + 三分栏清晰结构，适配 GitHub Pages）。"""

from __future__ import annotations

import html
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..config import AppConfig


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""))


def _inject_back_bar(raw_html: str, home_href: str = "../index.html", title_hint: str = "") -> str:
    """在复制进静态站点的研报 HTML 顶部注入与 v3.0 浅色主题统一的轻量返回导航条。"""
    if 'id="alphascope-portal-nav"' in raw_html:
        return raw_html
    bar = f"""
<div id="alphascope-portal-nav" style="position:sticky;top:0;z-index:999;height:44px;background:rgba(255,255,255,0.92);backdrop-filter:blur(10px);border-bottom:1px solid #e5e9f0;padding:0 20px;display:flex;align-items:center;justify-content:space-between;gap:12px;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif;">
  <a href="{_esc(home_href)}" style="color:#0f172a;text-decoration:none;font-weight:700;font-size:13.5px;display:inline-flex;align-items:center;gap:6px;padding:5px 12px;border-radius:8px;background:#f1f5f9;">← 返回 AlphaScope 首页</a>
  <span style="color:#64748b;font-size:12.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">{_esc(title_hint)}</span>
</div>
"""
    return re.sub(r"(<body[^>]*>)", r"\1" + bar, raw_html, count=1, flags=re.IGNORECASE)


def _extract_html_title(html_text: str, fallback: str) -> str:
    m = re.search(r"<title>(.*?)</title>", html_text, flags=re.IGNORECASE | re.S)
    if m:
        return html.unescape(m.group(1)).replace(" · AlphaScope", "").strip()
    return fallback


def _dedupe_latest_stock_jsons(reports_dir: Path) -> List[Dict[str, Any]]:
    """读取 reports/ 下每个标的最新一份 JSON 研报快照。"""
    latest_by_key: Dict[str, tuple[str, Dict[str, Any], Path]] = {}
    for jp in sorted(reports_dir.glob("*.json")):
        try:
            data = json.loads(jp.read_text(encoding="utf-8"))
            tk = data.get("ticker") or {}
            sym = tk.get("symbol")
            mkt = tk.get("market")
            if not sym or not mkt:
                continue
            html_peer = jp.with_suffix(".html")
            if not html_peer.exists():
                continue
            key = f"{mkt}:{sym}"
            gen = str(data.get("generated_at") or "")
            if key not in latest_by_key or gen >= latest_by_key[key][0]:
                latest_by_key[key] = (gen, data, html_peer)
        except Exception:
            continue

    items: List[Dict[str, Any]] = []
    for _key, (_gen, data, html_peer) in latest_by_key.items():
        tk = data["ticker"]
        q = data["quote"]
        f = data["fundamental"]
        v = data["valuation"]
        t = data["technical"]
        r = data["risk"]
        p = data["action_plan"]
        takeaways = data.get("quick_takeaways") or []
        items.append(
            {
                "symbol": tk["symbol"],
                "name": tk["name"],
                "market": tk["market"],
                "currency": tk["currency"],
                "industry": tk.get("industry") or q.get("industry") or "综合行业",
                "price": q["price"],
                "change_pct": q.get("change_pct"),
                "overall_score": data["overall_score"],
                "rating": data["rating"],
                "action_label": p.get("action_label", ""),
                "ideal_buy_zone": p.get("ideal_buy_zone", ""),
                "risk_level": r.get("risk_level", ""),
                "fund_score": f.get("score"),
                "val_score": v.get("score"),
                "tech_score": t.get("score"),
                "roe_pct": f.get("roe_pct"),
                "pe_ttm": v.get("pe_ttm"),
                "dividend_yield_pct": v.get("dividend_yield_pct"),
                "upside_pct": v.get("upside_pct"),
                "trend_status": t.get("trend_status", ""),
                "summary": takeaways[0] if takeaways else data.get("executive_summary", ""),
                "generated_at": data.get("generated_at", ""),
                "report_file": html_peer.name,
                "report_href": f"reports/{html_peer.name}",
            }
        )
    items.sort(key=lambda x: x["overall_score"], reverse=True)
    return items


def _collect_comparison_pages(reports_dir: Path) -> List[Dict[str, str]]:
    """收集跨市场同股对比 (cross_*) 与多股横向对比 (compare_* / watchlist_*) 页面（每组保留最新一份）。"""
    groups: Dict[str, Path] = {}
    for hp in sorted(reports_dir.glob("*.html")):
        name = hp.name
        if name.startswith(("cross_", "compare_", "watchlist_")):
            m = re.match(r"^([a-zA-Z0-9]+_[a-zA-Z0-9]+?)_\d{8}", name)
            group_key = m.group(1) if m else name.split("_")[0]
            if group_key not in groups or hp.stat().st_mtime >= groups[group_key].stat().st_mtime:
                groups[group_key] = hp

    pages: List[Dict[str, str]] = []
    for _gk, hp in sorted(groups.items(), key=lambda kv: kv[1].stat().st_mtime, reverse=True):
        txt = hp.read_text(encoding="utf-8")
        title = _extract_html_title(txt, hp.stem)
        kind = "A+H 跨市场联合对比" if hp.name.startswith("cross_") else "多股横向对比看板"
        pages.append(
            {
                "title": title,
                "kind": kind,
                "file": hp.name,
                "href": f"reports/{hp.name}",
                "updated": datetime.fromtimestamp(hp.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
            }
        )
    return pages


def build_static_site(cfg: AppConfig, site_dir: Optional[Path] = None) -> Path:
    """将 reports/ 中所有研报编译为可发布到 GitHub Pages 的静态门户网站 docs/。"""
    reports_dir = cfg.output_dir
    out_root = site_dir or (cfg.root_dir / "docs")
    out_reports = out_root / "reports"
    out_reports.mkdir(parents=True, exist_ok=True)

    (out_root / ".nojekyll").write_text("", encoding="utf-8")

    stocks = _dedupe_latest_stock_jsons(reports_dir)
    comparisons = _collect_comparison_pages(reports_dir)

    needed_files = {s["report_file"] for s in stocks} | {c["file"] for c in comparisons}
    for old_f in out_reports.glob("*.html"):
        if old_f.name not in needed_files:
            old_f.unlink(missing_ok=True)

    for s in stocks:
        src = reports_dir / s["report_file"]
        if src.exists():
            txt = src.read_text(encoding="utf-8")
            injected = _inject_back_bar(
                txt, home_href="../index.html", title_hint=f"{s['name']} ({s['symbol']} · {s['market']}股)"
            )
            (out_reports / s["report_file"]).write_text(injected, encoding="utf-8")

    for c in comparisons:
        src = reports_dir / c["file"]
        if src.exists():
            txt = src.read_text(encoding="utf-8")
            injected = _inject_back_bar(txt, home_href="../index.html", title_hint=c["title"])
            (out_reports / c["file"]).write_text(injected, encoding="utf-8")

    manifest = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "stock_count": len(stocks),
        "comparison_count": len(comparisons),
        "stocks": stocks,
        "comparisons": comparisons,
    }
    (out_root / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    index_path = out_root / "index.html"
    index_path.write_text(
        _render_portal_index(stocks, comparisons, manifest["generated_at"]),
        encoding="utf-8",
    )
    return index_path


def _render_portal_index(
    stocks: List[Dict[str, Any]],
    comparisons: List[Dict[str, str]],
    updated_at: str,
) -> str:
    avg_score = round(sum(s["overall_score"] for s in stocks) / len(stocks), 1) if stocks else 0.0
    top_stock = stocks[0] if stocks else None
    top_name = f"{top_stock['name']} · {top_stock['overall_score']:.1f}分" if top_stock else "—"

    cmp_cards = "".join(
        f"""<a class="cmp-card" href="{_esc(c['href'])}">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
            <span class="chip {'chip-blue' if 'A+H' in c['kind'] else 'chip-purple'}">{_esc(c['kind'])}</span>
            <span style="font-size:12px;color:var(--muted);">{_esc(c['updated'])}</span>
          </div>
          <div class="cmp-title">{_esc(c['title'])}</div>
          <div class="cmp-cta">进入对比看板 →</div>
        </a>"""
        for c in comparisons
    ) or '<div class="empty-box">暂无对比看板</div>'

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>AlphaScope · 股票深度投研中心</title>
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js" charset="utf-8"></script>
<style>
:root {{
  --bg: #f6f7f9;
  --surface: #ffffff;
  --surface-alt: #f9fafb;
  --ink: #0f172a;
  --ink-2: #334155;
  --muted: #64748b;
  --line: #e5e9f0;
  --brand: #1d4ed8;
  --brand-soft: #eff6ff;
  --green: #047857;
  --red: #be123c;
  --shadow: 0 1px 2px rgba(15,23,42,0.04), 0 6px 20px rgba(15,23,42,0.04);
}}
* {{ box-sizing: border-box; }}
body {{
  margin: 0; background: var(--bg); color: var(--ink);
  font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", "Segoe UI", sans-serif;
  line-height: 1.6; -webkit-font-smoothing: antialiased;
}}
.num {{ font-variant-numeric: tabular-nums; }}
.wrap {{ max-width: 1120px; margin: 0 auto; padding: 0 20px; }}

/* 顶部克制浅色门户页头 */
.top-nav {{
  background: rgba(255,255,255,0.92); backdrop-filter: blur(10px);
  border-bottom: 1px solid var(--line); position: sticky; top: 0; z-index: 100;
}}
.top-nav-in {{
  display: flex; justify-content: space-between; align-items: center; height: 56px; gap: 12px;
}}
.brand {{
  display: inline-flex; align-items: center; gap: 9px; font-weight: 800; font-size: 16.5px; color: var(--ink);
}}
.brand-mark {{
  width: 26px; height: 26px; border-radius: 8px; background: var(--brand); color: #fff;
  display: inline-flex; align-items: center; justify-content: center; font-size: 13px; font-weight: 800;
}}
.nav-meta {{ font-size: 12.5px; color: var(--muted); }}

.hero {{ padding: 30px 0 18px; }}
.hero-box {{
  background: var(--surface); border: 1px solid var(--line); border-top: 4px solid var(--brand);
  border-radius: 16px; padding: 26px 28px; box-shadow: var(--shadow);
}}
.hero h1 {{ margin: 0; font-size: 26px; font-weight: 800; letter-spacing: -0.02em; }}
.hero-sub {{ margin: 8px 0 0; color: var(--muted); font-size: 14px; max-width: 720px; }}
.stat-row {{
  display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-top: 20px;
}}
.stat-tile {{
  background: var(--surface-alt); border: 1px solid var(--line); border-radius: 12px; padding: 13px 16px;
}}
.stat-k {{ font-size: 12px; color: var(--muted); font-weight: 600; }}
.stat-v {{ font-size: 20px; font-weight: 800; color: var(--ink); margin-top: 3px; }}

/* 门户三分栏切换条 */
.main {{ padding: 6px 0 64px; }}
.portal-tabs {{
  display: flex; gap: 6px; background: var(--surface); border: 1px solid var(--line);
  border-radius: 14px; padding: 6px; margin-bottom: 18px; box-shadow: var(--shadow);
  overflow-x: auto;
}}
.ptab {{
  border: none; background: transparent; color: var(--muted); font-family: inherit;
  font-size: 14px; font-weight: 600; padding: 9px 18px; border-radius: 10px; cursor: pointer;
  white-space: nowrap; transition: all .15s ease;
}}
.ptab:hover {{ background: var(--surface-alt); color: var(--ink); }}
.ptab.active {{ background: var(--ink); color: #fff; }}
.ppanel {{ display: none; }}
.ppanel.active {{ display: block; }}

/* 搜索筛选栏 */
.toolbar {{
  display: flex; flex-wrap: wrap; gap: 10px; align-items: center; justify-content: space-between;
  margin-bottom: 16px;
}}
.search-input {{
  flex: 1; min-width: 220px; max-width: 360px; padding: 10px 14px;
  border-radius: 10px; border: 1px solid #cbd5e1; font-size: 14px; background: #fff; outline: none;
}}
.search-input:focus {{ border-color: var(--brand); box-shadow: 0 0 0 3px rgba(29,78,216,0.1); }}
.mkt-group {{ display: flex; gap: 6px; }}
.mkt-btn {{
  border: 1px solid var(--line); background: #fff; color: var(--ink-2);
  padding: 8px 14px; border-radius: 999px; font-size: 13px; font-weight: 600; cursor: pointer;
}}
.mkt-btn.active {{ background: var(--brand); color: #fff; border-color: var(--brand); }}
.sort-sel {{
  padding: 9px 12px; border-radius: 10px; border: 1px solid #cbd5e1; font-size: 13px; background: #fff;
}}

/* 清爽研报卡片 */
.stock-grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 16px; }}
.stock-card {{
  background: var(--surface); border: 1px solid var(--line); border-radius: 16px;
  padding: 20px 22px; display: flex; flex-direction: column; gap: 14px;
  box-shadow: var(--shadow); transition: transform .15s ease, border-color .15s ease;
}}
.stock-card:hover {{ transform: translateY(-2px); border-color: #93c5fd; }}
.sc-top {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }}
.sc-title {{ font-size: 18px; font-weight: 800; color: var(--ink); }}
.sc-sub {{ font-size: 12.5px; color: var(--muted); margin-top: 2px; }}
.sc-score {{ text-align: right; }}
.sc-score-num {{ font-size: 24px; font-weight: 800; line-height: 1.1; }}
.chip {{
  display: inline-flex; align-items: center; padding: 2px 10px; border-radius: 999px;
  font-size: 12px; font-weight: 700; white-space: nowrap;
}}
.chip-blue {{ background: #eff6ff; color: #1d4ed8; }}
.chip-purple {{ background: #f3e8ff; color: #6d28d9; }}
.sc-price-row {{ display: flex; align-items: baseline; gap: 10px; }}
.sc-price {{ font-size: 22px; font-weight: 800; }}
.sc-metrics {{
  display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px;
  padding: 11px 12px; background: var(--surface-alt); border-radius: 11px; border: 1px solid #f1f5f9;
}}
.sm-k {{ font-size: 11.5px; color: var(--muted); }}
.sm-v {{ font-size: 14px; font-weight: 700; margin-top: 2px; }}
.sc-summary {{
  margin: 0; font-size: 13.5px; color: var(--ink-2);
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
}}
.sc-foot {{
  display: flex; justify-content: space-between; align-items: center; gap: 10px;
  padding-top: 12px; border-top: 1px solid #f1f5f9; margin-top: auto;
}}
.btn-open {{
  text-decoration: none; background: var(--ink); color: #fff; font-size: 13px; font-weight: 600;
  padding: 8px 16px; border-radius: 10px; transition: background .15s ease;
}}
.btn-open:hover {{ background: var(--brand); }}

/* 对比专题卡 */
.cmp-grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 16px; }}
.cmp-card {{
  display: block; text-decoration: none; color: inherit;
  background: var(--surface); border: 1px solid var(--line); border-radius: 16px;
  padding: 20px 22px; box-shadow: var(--shadow); transition: transform .15s ease, border-color .15s ease;
}}
.cmp-card:hover {{ transform: translateY(-2px); border-color: #93c5fd; }}
.cmp-title {{ font-size: 16.5px; font-weight: 800; margin: 12px 0 8px; color: var(--ink); }}
.cmp-cta {{ font-size: 13.5px; font-weight: 600; color: var(--brand); }}

.panel {{
  background: var(--surface); border: 1px solid var(--line); border-radius: 16px;
  padding: 22px 24px; box-shadow: var(--shadow);
}}
.empty-box {{ padding: 40px; text-align: center; color: var(--muted); background: var(--surface); border-radius: 14px; border: 1px solid var(--line); }}
.footer {{
  margin-top: 28px; padding: 16px 20px; background: var(--surface); border: 1px solid var(--line);
  border-radius: 14px; font-size: 12.5px; color: var(--muted); line-height: 1.8;
}}
@media (max-width: 820px) {{
  .stat-row {{ grid-template-columns: repeat(2, 1fr); }}
  .stock-grid, .cmp-grid {{ grid-template-columns: 1fr; }}
}}
</style>
</head>
<body>

<nav class="top-nav">
  <div class="wrap top-nav-in">
    <div class="brand"><span class="brand-mark">A</span>AlphaScope 投研中心</div>
    <div class="nav-meta num">最近更新：{_esc(updated_at)}</div>
  </div>
</nav>

<section class="hero">
  <div class="wrap">
    <div class="hero-box">
      <h1>跨市场股票深度调研库</h1>
      <p class="hero-sub">支持 A股 / 港股 / 美股及 A+H 联动分析；点击任意卡片进入五分栏交互研报（结论计划 / 估值情景 / 趋势筹码 / 基本面大师 / 风险体检）。</p>
      <div class="stat-row">
        <div class="stat-tile"><div class="stat-k">已调研个股</div><div class="stat-v num">{len(stocks)} 只</div></div>
        <div class="stat-tile"><div class="stat-k">跨市场对比专题</div><div class="stat-v num">{len(comparisons)} 份</div></div>
        <div class="stat-tile"><div class="stat-k">组合平均评分</div><div class="stat-v num">{avg_score:.1f} / 100</div></div>
        <div class="stat-tile"><div class="stat-k">当前评分领先</div><div class="stat-v" style="font-size:17px;">{_esc(top_name)}</div></div>
      </div>
    </div>
  </div>
</section>

<main class="main">
  <div class="wrap">
    <div class="portal-tabs" role="tablist">
      <button class="ptab active" data-ptab="stocks">📚 个股研报库（{len(stocks)}）</button>
      <button class="ptab" data-ptab="compare">⚖️ 跨市场对比专题（{len(comparisons)}）</button>
      <button class="ptab" data-ptab="quad">🗺️ 质量 × 估值四象限</button>
    </div>

    <!-- 面板 1：个股研报库 -->
    <div id="pp-stocks" class="ppanel active">
      <div class="toolbar">
        <input id="search-box" class="search-input" type="search" placeholder="搜索股票名称、代码或行业..." />
        <div class="mkt-group" id="mkt-tabs">
          <button class="mkt-btn active" data-mkt="ALL">全部</button>
          <button class="mkt-btn" data-mkt="A">A股</button>
          <button class="mkt-btn" data-mkt="HK">港股</button>
          <button class="mkt-btn" data-mkt="US">美股</button>
        </div>
        <select id="sort-sel" class="sort-sel">
          <option value="score">按综合评分</option>
          <option value="upside">按估值空间</option>
          <option value="div">按股息率</option>
          <option value="roe">按 ROE</option>
        </select>
      </div>
      <div id="stock-grid" class="stock-grid"></div>
    </div>

    <!-- 面板 2：跨市场对比专题 -->
    <div id="pp-compare" class="ppanel">
      <div class="cmp-grid">{cmp_cards}</div>
    </div>

    <!-- 面板 3：全景四象限图 -->
    <div id="pp-quad" class="ppanel">
      <div class="panel">
        <div style="display:flex;justify-content:space-between;align-items:baseline;margin-bottom:12px;flex-wrap:wrap;gap:8px;">
          <strong style="font-size:16px;">基本面质量 × 估值性价比全景矩阵</strong>
          <span style="font-size:12.5px;color:var(--muted);">右上角 = 质优价廉“黄金击球区” ｜ 悬停查看指标</span>
        </div>
        <div id="portal-quad" style="width:100%;height:420px;"></div>
      </div>
    </div>

    <footer class="footer">
      <strong>数据来源与声明：</strong>全部数据源自公开市场接口（东方财富 / 腾讯财经 / Yahoo Finance / Baostock）确定性计算，仅供投资研究交流参考，不构成任何证券买卖要约或收益承诺。
    </footer>
  </div>
</main>

<script>
const STOCKS = {json.dumps(stocks, ensure_ascii=False)};
let activeMarket = 'ALL';
let quadRendered = false;

const ratingStyles = {{
  '强烈推荐': {{bg:'#ecfdf5', fg:'#047857'}},
  '建议买入': {{bg:'#f0fdf4', fg:'#15803d'}},
  '逢低关注': {{bg:'#eff6ff', fg:'#1d4ed8'}},
  '中性观望': {{bg:'#fffbeb', fg:'#b45309'}},
  '谨慎减持': {{bg:'#fff7ed', fg:'#c2410c'}},
  '回避': {{bg:'#fff1f2', fg:'#be123c'}}
}};

function fmt(v, suf='', d=1, signed=false) {{
  if (v === null || v === undefined || Number.isNaN(v)) return '—';
  return (signed && v >= 0 ? '+' : '') + Number(v).toFixed(d) + suf;
}}

function renderCards() {{
  const q = (document.getElementById('search-box').value || '').trim().toLowerCase();
  const sortBy = document.getElementById('sort-sel').value;
  let list = STOCKS.filter(s => {{
    if (activeMarket !== 'ALL' && s.market !== activeMarket) return false;
    if (!q) return true;
    return (s.name + ' ' + s.symbol + ' ' + s.industry + ' ' + s.market).toLowerCase().includes(q);
  }});
  list.sort((a, b) => {{
    if (sortBy === 'upside') return (b.upside_pct ?? -999) - (a.upside_pct ?? -999);
    if (sortBy === 'div') return (b.dividend_yield_pct ?? -999) - (a.dividend_yield_pct ?? -999);
    if (sortBy === 'roe') return (b.roe_pct ?? -999) - (a.roe_pct ?? -999);
    return (b.overall_score ?? 0) - (a.overall_score ?? 0);
  }});

  const grid = document.getElementById('stock-grid');
  if (!list.length) {{
    grid.innerHTML = '<div class="empty-box" style="grid-column:1/-1;">未匹配到相关标的，请调整筛选条件。</div>';
    return;
  }}

  grid.innerHTML = list.map(s => {{
    const st = ratingStyles[s.rating] || {{bg:'#f1f5f9', fg:'#334155'}};
    const chgColor = s.market === 'US'
      ? ((s.change_pct || 0) >= 0 ? '#047857' : '#be123c')
      : ((s.change_pct || 0) >= 0 ? '#dc2626' : '#047857');
    return `
      <article class="stock-card">
        <div class="sc-top">
          <div>
            <div class="sc-title">${{s.name}}</div>
            <div class="sc-sub num">${{s.symbol}} · ${{s.market}}股 · ${{s.industry}}</div>
          </div>
          <div class="sc-score">
            <div class="sc-score-num num" style="color:${{st.fg}};">${{s.overall_score.toFixed(1)}}</div>
            <span class="chip" style="background:${{st.bg}};color:${{st.fg}};">${{s.rating}}</span>
          </div>
        </div>

        <div class="sc-price-row num">
          <span class="sc-price">${{Number(s.price).toFixed(2)}} <span style="font-size:13px;font-weight:500;color:#64748b;">${{s.currency}}</span></span>
          <span style="font-weight:700;font-size:14px;color:${{chgColor}};">${{fmt(s.change_pct, '%', 2, true)}}</span>
          <span style="margin-left:auto;font-size:12px;color:#64748b;">${{s.trend_status}}</span>
        </div>

        <div class="sc-metrics num">
          <div><div class="sm-k">PE-TTM</div><div class="sm-v">${{fmt(s.pe_ttm, 'x', 1)}}</div></div>
          <div><div class="sm-k">股息率</div><div class="sm-v">${{fmt(s.dividend_yield_pct, '%', 2)}}</div></div>
          <div><div class="sm-k">估值空间</div><div class="sm-v" style="color:${{(s.upside_pct||0)>=0?'#047857':'#be123c'}};">${{fmt(s.upside_pct, '%', 1, true)}}</div></div>
        </div>

        <p class="sc-summary">${{s.summary}}</p>

        <div class="sc-foot">
          <div style="font-size:12.5px;color:#475569;">策略：<strong>${{s.action_label}}</strong></div>
          <a class="btn-open" href="${{s.report_href}}">阅读深度研报 →</a>
        </div>
      </article>`;
  }}).join('');
}}

function renderQuad() {{
  if (quadRendered || !STOCKS.length || typeof Plotly === 'undefined') return;
  quadRendered = true;
  Plotly.newPlot('portal-quad', [{{
    type:'scatter', mode:'markers+text',
    x: STOCKS.map(s => s.val_score), y: STOCKS.map(s => s.fund_score),
    text: STOCKS.map(s => `${{s.name}}(${{s.market}})`), textposition: 'top center',
    customdata: STOCKS.map(s => [s.symbol, s.overall_score, s.rating, fmt(s.pe_ttm,'x',1), fmt(s.dividend_yield_pct,'%',2), fmt(s.upside_pct,'%',1,true)]),
    hovertemplate: '<b>%{{text}}</b> (%{{customdata[0]}})<br>综合分: %{{customdata[1]}} (%{{customdata[2]}})<br>PE: %{{customdata[3]}} ｜ 股息: %{{customdata[4]}} ｜ 空间: %{{customdata[5]}}<extra></extra>',
    marker: {{size: STOCKS.map(s => Math.max(16, s.overall_score * 0.38)), color: STOCKS.map(s => s.overall_score), colorscale:'Viridis', showscale:true, colorbar:{{title:'综合分'}}}}
  }}], {{
    xaxis: {{title:'估值性价比得分 →（越右越低估）', range:[0,102]}},
    yaxis: {{title:'基本面质量得分 →（越上越优质）', range:[0,102]}},
    shapes: [
      {{type:'line', x0:55, x1:55, y0:0, y1:102, line:{{color:'#cbd5e1', dash:'dot'}}}},
      {{type:'line', x0:0, x1:102, y0:55, y1:55, line:{{color:'#cbd5e1', dash:'dot'}}}}
    ],
    annotations: [
      {{x:82, y:96, text:'黄金击球区（好公司 + 好价格）', showarrow:false, font:{{color:'#047857', size:12}}}},
      {{x:24, y:96, text:'好公司但估值偏贵', showarrow:false, font:{{color:'#b45309', size:12}}}}
    ],
    margin: {{t:22, b:46, l:54, r:20}}, paper_bgcolor:'transparent', plot_bgcolor:'#fafbfd',
    font: {{family:'PingFang SC, Microsoft YaHei, sans-serif', size:12}}
  }}, {{responsive:true, displaylogo:false}});
}}

document.querySelectorAll('.ptab').forEach(btn => {{
  btn.addEventListener('click', () => {{
    const target = btn.dataset.ptab;
    document.querySelectorAll('.ptab').forEach(b => b.classList.toggle('active', b === btn));
    document.querySelectorAll('.ppanel').forEach(p => p.classList.toggle('active', p.id === 'pp-' + target));
    if (target === 'quad') {{
      requestAnimationFrame(() => {{
        renderQuad();
        const el = document.getElementById('portal-quad');
        if (el && el.classList.contains('js-plotly-plot')) Plotly.Plots.resize(el);
      }});
    }}
  }});
}});

document.getElementById('search-box').addEventListener('input', renderCards);
document.getElementById('sort-sel').addEventListener('change', renderCards);
document.querySelectorAll('#mkt-tabs .mkt-btn').forEach(btn => {{
  btn.addEventListener('click', () => {{
    document.querySelectorAll('#mkt-tabs .mkt-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    activeMarket = btn.dataset.mkt;
    renderCards();
  }});
}});

renderCards();
</script>
</body>
</html>"""
