"""静态投研门户站点生成器（生成 docs/ 目录，直接适配 GitHub Pages / Cloudflare Pages 零成本发布）。"""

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


def _fn(v: Optional[float], suf: str = "", digits: int = 1, signed: bool = False) -> str:
    if v is None:
        return "—"
    s = f"{v:+.{digits}f}" if signed else f"{v:.{digits}f}"
    return f"{s}{suf}"


def _inject_back_bar(raw_html: str, home_href: str = "../index.html", title_hint: str = "") -> str:
    """在复制进静态站点的研报 HTML 顶部注入轻量“返回首页”导航条，提升手机与电脑端浏览体验。"""
    if 'id="alphascope-portal-nav"' in raw_html:
        return raw_html
    bar = f"""
<div id="alphascope-portal-nav" style="position:sticky;top:0;z-index:999;background:rgba(15,23,42,0.94);backdrop-filter:blur(8px);border-bottom:1px solid rgba(255,255,255,0.1);padding:10px 20px;display:flex;align-items:center;justify-content:space-between;gap:12px;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif;">
  <a href="{_esc(home_href)}" style="color:#f8fafc;text-decoration:none;font-weight:700;font-size:14px;display:inline-flex;align-items:center;gap:6px;padding:5px 12px;border-radius:8px;background:rgba(255,255,255,0.1);">← 返回 AlphaScope 投研首页</a>
  <span style="color:#94a3b8;font-size:12.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">{_esc(title_hint)}</span>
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
        items.append(
            {
                "symbol": tk["symbol"],
                "name": tk["name"],
                "market": tk["market"],
                "currency": tk["currency"],
                "industry": tk.get("industry") or q.get("industry") or "综合行业",
                "price": q["price"],
                "change_pct": q.get("change_pct"),
                "market_cap": q.get("market_cap"),
                "overall_score": data["overall_score"],
                "rating": data["rating"],
                "action_label": p.get("action_label", ""),
                "ideal_buy_zone": p.get("ideal_buy_zone", ""),
                "stop_loss_price": p.get("stop_loss_price"),
                "target_price_conservative": p.get("target_price_conservative"),
                "risk_reward_ratio": p.get("risk_reward_ratio"),
                "risk_level": r.get("risk_level", ""),
                "fund_score": f.get("score"),
                "val_score": v.get("score"),
                "tech_score": t.get("score"),
                "health_score": f.get("health_score"),
                "roe_pct": f.get("roe_pct"),
                "pe_ttm": v.get("pe_ttm"),
                "pb": v.get("pb"),
                "dividend_yield_pct": v.get("dividend_yield_pct"),
                "upside_pct": v.get("upside_pct"),
                "trend_status": t.get("trend_status", ""),
                "quality_grade": f.get("quality_grade", ""),
                "f_score": f"{f.get('piotroski_f_score', 0)}/{f.get('piotroski_max_available', 0)}",
                "summary": data.get("executive_summary", ""),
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
            # 以时间戳前的前缀归组，保留最新一份
            m = re.match(r"^([a-zA-Z0-9]+_[a-zA-Z0-9]+?)_\d{8}", name)
            group_key = m.group(1) if m else name.split("_")[0]
            if group_key not in groups or hp.stat().st_mtime >= groups[group_key].stat().st_mtime:
                groups[group_key] = hp

    pages: List[Dict[str, str]] = []
    for _gk, hp in sorted(groups.items(), key=lambda kv: kv[1].stat().st_mtime, reverse=True):
        txt = hp.read_text(encoding="utf-8")
        title = _extract_html_title(txt, hp.stem)
        kind = "A+H / 跨市场同股联合" if hp.name.startswith("cross_") else "多股横向对比看板"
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

    # 创建 .nojekyll 防止 GitHub Pages 误处理
    (out_root / ".nojekyll").write_text("", encoding="utf-8")

    stocks = _dedupe_latest_stock_jsons(reports_dir)
    comparisons = _collect_comparison_pages(reports_dir)

    # 清理旧的 docs/reports/*.html 并复制最新报告（注入顶部返回导航条）
    needed_files = {s["report_file"] for s in stocks} | {c["file"] for c in comparisons}
    for old_f in out_reports.glob("*.html"):
        if old_f.name not in needed_files:
            old_f.unlink(missing_ok=True)

    for s in stocks:
        src = reports_dir / s["report_file"]
        if src.exists():
            txt = src.read_text(encoding="utf-8")
            injected = _inject_back_bar(txt, home_href="../index.html", title_hint=f"{s['name']} ({s['symbol']} · {s['market']}股)")
            (out_reports / s["report_file"]).write_text(injected, encoding="utf-8")

    for c in comparisons:
        src = reports_dir / c["file"]
        if src.exists():
            txt = src.read_text(encoding="utf-8")
            injected = _inject_back_bar(txt, home_href="../index.html", title_hint=c["title"])
            (out_reports / c["file"]).write_text(injected, encoding="utf-8")

    # 写出 manifest.json（便于外部读取或前端动态调用）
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

    # 生成高颜值交互门户首页 docs/index.html
    index_html = _render_portal_index(stocks, comparisons, manifest["generated_at"])
    index_path = out_root / "index.html"
    index_path.write_text(index_html, encoding="utf-8")
    return index_path


def _render_portal_index(
    stocks: List[Dict[str, Any]],
    comparisons: List[Dict[str, str]],
    updated_at: str,
) -> str:
    avg_score = round(sum(s["overall_score"] for s in stocks) / len(stocks), 1) if stocks else 0.0
    top_stock = stocks[0] if stocks else None
    markets_covered = sorted({s["market"] for s in stocks})
    mkt_labels = {"A": "A股", "HK": "港股", "US": "美股"}
    mkt_str = " / ".join(mkt_labels.get(m, m) for m in markets_covered) or "A股 / 港股 / 美股"

    cmp_cards = []
    for c in comparisons:
        badge_bg = "#dbeafe" if "跨市场" in c["kind"] else "#ede9fe"
        badge_fg = "#1d4ed8" if "跨市场" in c["kind"] else "#6d28d9"
        cmp_cards.append(
            f"""<a class="cmp-card" href="{_esc(c['href'])}">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
                <span class="pill" style="background:{badge_bg};color:{badge_fg};">{_esc(c['kind'])}</span>
                <span style="font-size:12px;color:#64748b;">{_esc(c['updated'])}</span>
              </div>
              <div class="cmp-title">{_esc(c['title'])}</div>
              <div class="cmp-cta">打开交互式对比看板 →</div>
            </a>"""
        )

    cmp_section = ""
    if cmp_cards:
        cmp_section = f"""
        <section class="section">
          <div class="section-head">
            <h2>跨市场联合对比与专题看板</h2>
            <span>同公司 A+H 溢价对比 / 多股四象限优选</span>
          </div>
          <div class="cmp-grid">{''.join(cmp_cards)}</div>
        </section>"""

    top_name = f"{top_stock['name']} ({top_stock['overall_score']:.1f}分)" if top_stock else "—"

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>AlphaScope · 跨市场股票深度投研中心</title>
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js" charset="utf-8"></script>
<style>
:root {{
  --bg: #f4f6fa;
  --card: #ffffff;
  --ink: #0f172a;
  --muted: #64748b;
  --line: #e2e8f0;
  --primary: #1d4ed8;
  --green: #059669;
  --amber: #d97706;
  --red: #dc2626;
}}
* {{ box-sizing: border-box; }}
body {{
  margin: 0; background: var(--bg); color: var(--ink);
  font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", "Segoe UI", sans-serif;
  line-height: 1.55;
}}
.num {{ font-variant-numeric: tabular-nums; }}
.hero {{
  background: linear-gradient(135deg, #0b1220 0%, #172554 55%, #1e3a8a 100%);
  color: #f8fafc; padding: 36px 20px 44px;
}}
.wrap {{ max-width: 1240px; margin: 0 auto; padding: 0 20px; }}
.hero-top {{ display: flex; justify-content: space-between; align-items: flex-end; gap: 20px; flex-wrap: wrap; }}
.brand-tag {{
  display: inline-flex; align-items: center; gap: 6px; padding: 4px 12px;
  border-radius: 999px; background: rgba(255,255,255,0.12); color: #bfdbfe;
  font-size: 12px; font-weight: 600; margin-bottom: 10px;
}}
.hero h1 {{ margin: 0; font-size: 32px; font-weight: 800; letter-spacing: -0.02em; }}
.hero p {{ margin: 8px 0 0; color: #cbd5e1; font-size: 14.5px; max-width: 720px; }}
.hero-stats {{
  display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-top: 24px;
}}
.stat-box {{
  background: rgba(255,255,255,0.08); border: 1px solid rgba(255,255,255,0.14);
  border-radius: 14px; padding: 14px 18px;
}}
.stat-label {{ font-size: 12px; color: #94a3b8; }}
.stat-val {{ font-size: 22px; font-weight: 800; margin-top: 4px; color: #fff; }}
.main {{ padding: 26px 0 60px; }}
.section {{ margin-bottom: 26px; }}
.section-head {{
  display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap;
  gap: 8px; margin-bottom: 14px;
}}
.section-head h2 {{
  margin: 0; font-size: 18px; font-weight: 800; border-left: 4px solid var(--primary); padding-left: 10px;
}}
.section-head span {{ font-size: 12.5px; color: var(--muted); }}
.cmp-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 14px; }}
.cmp-card {{
  display: block; text-decoration: none; color: inherit;
  background: var(--card); border: 1px solid var(--line); border-radius: 14px;
  padding: 16px 18px; box-shadow: 0 2px 10px rgba(15,23,42,0.04);
  transition: transform .15s ease, box-shadow .15s ease, border-color .15s ease;
}}
.cmp-card:hover {{ transform: translateY(-2px); box-shadow: 0 8px 22px rgba(29,78,216,0.1); border-color: #93c5fd; }}
.cmp-title {{ font-size: 15.5px; font-weight: 700; margin: 10px 0 8px; color: var(--ink); }}
.cmp-cta {{ font-size: 13px; font-weight: 600; color: var(--primary); }}
.panel {{
  background: var(--card); border: 1px solid var(--line); border-radius: 16px;
  padding: 18px 20px; box-shadow: 0 2px 12px rgba(15,23,42,0.04);
}}
.toolbar {{
  display: flex; flex-wrap: wrap; gap: 12px; align-items: center; justify-content: space-between;
  margin-bottom: 16px;
}}
.search-input {{
  flex: 1; min-width: 220px; max-width: 380px;
  padding: 10px 14px; border-radius: 10px; border: 1px solid #cbd5e1;
  font-size: 14px; outline: none; background: #fff;
}}
.search-input:focus {{ border-color: var(--primary); box-shadow: 0 0 0 3px rgba(29,78,216,0.12); }}
.tabs {{ display: flex; gap: 6px; flex-wrap: wrap; }}
.tab-btn {{
  border: 1px solid var(--line); background: #fff; color: #334155;
  padding: 8px 14px; border-radius: 999px; font-size: 13px; font-weight: 600; cursor: pointer;
}}
.tab-btn.active {{ background: var(--primary); color: #fff; border-color: var(--primary); }}
.sort-select {{
  padding: 9px 12px; border-radius: 10px; border: 1px solid #cbd5e1;
  font-size: 13px; background: #fff; color: var(--ink);
}}
.stock-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(340px, 1fr)); gap: 16px; }}
.stock-card {{
  background: var(--card); border: 1px solid var(--line); border-radius: 16px;
  padding: 18px 20px; display: flex; flex-direction: column; gap: 12px;
  box-shadow: 0 2px 12px rgba(15,23,42,0.04);
  transition: transform .15s ease, box-shadow .15s ease, border-color .15s ease;
}}
.stock-card:hover {{ transform: translateY(-2px); box-shadow: 0 10px 26px rgba(15,23,42,0.09); border-color: #93c5fd; }}
.sc-top {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }}
.sc-name {{ font-size: 18px; font-weight: 800; color: var(--ink); }}
.sc-meta {{ font-size: 12.5px; color: var(--muted); margin-top: 2px; }}
.pill {{
  display: inline-flex; align-items: center; padding: 3px 10px;
  border-radius: 999px; font-size: 12px; font-weight: 700; white-space: nowrap;
}}
.score-badge {{
  text-align: right; min-width: 78px;
}}
.score-num {{ font-size: 26px; font-weight: 800; line-height: 1.1; }}
.sc-price {{ display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; }}
.sc-price strong {{ font-size: 22px; font-weight: 800; }}
.mini-grid {{
  display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px;
  background: #f8fafc; border: 1px solid #f1f5f9; border-radius: 10px; padding: 10px;
}}
.mini-item {{ text-align: center; }}
.mini-k {{ font-size: 11px; color: var(--muted); }}
.mini-v {{ font-size: 13.5px; font-weight: 700; margin-top: 2px; }}
.sc-summary {{
  font-size: 13px; color: #475569; margin: 0;
  display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden;
}}
.sc-foot {{
  display: flex; justify-content: space-between; align-items: center; gap: 10px;
  padding-top: 10px; border-top: 1px dashed var(--line); margin-top: auto;
}}
.btn-open {{
  display: inline-flex; align-items: center; gap: 4px; text-decoration: none;
  background: var(--primary); color: #fff; font-size: 13px; font-weight: 600;
  padding: 8px 14px; border-radius: 10px;
}}
.btn-open:hover {{ background: #1e40af; }}
.footer {{
  margin-top: 28px; padding: 18px 20px; background: #fff; border: 1px solid var(--line);
  border-radius: 14px; font-size: 12.5px; color: var(--muted);
}}
@media (max-width: 820px) {{
  .hero-stats {{ grid-template-columns: repeat(2, 1fr); }}
  .stock-grid {{ grid-template-columns: 1fr; }}
}}
</style>
</head>
<body>

<header class="hero">
  <div class="wrap">
    <div class="hero-top">
      <div>
        <div class="brand-tag">AlphaScope · 通用跨市场投研门户</div>
        <h1>股票深度调研可视化中心</h1>
        <p>融合 GitHub 四大开源投研范式（FinRobot 确定性财务 + ai-hedge-fund 大师委员会 + TradingAgents 多空辩论与风控 + daily_stock_analysis 决策清单），支持 A股 / 港股 / 美股及 A+H 自动联动分析。</p>
      </div>
      <div style="font-size:12.5px;color:#94a3b8;">最近更新：{_esc(updated_at)}</div>
    </div>

    <div class="hero-stats">
      <div class="stat-box">
        <div class="stat-label">已覆盖调研标的</div>
        <div class="stat-val num">{len(stocks)} 只</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">覆盖交易市场</div>
        <div class="stat-val">{_esc(mkt_str)}</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">组合平均综合分</div>
        <div class="stat-val num">{avg_score:.1f} / 100</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">当前评分领先标的</div>
        <div class="stat-val" style="font-size:18px;">{_esc(top_name)}</div>
      </div>
    </div>
  </div>
</header>

<main class="main">
  <div class="wrap">
    {cmp_section}

    <section class="section">
      <div class="section-head">
        <h2>基本面质量 × 估值性价比 全景四象限图</h2>
        <span>右上角 = 质优价廉“黄金击球区” ｜ 悬停查看指标</span>
      </div>
      <div class="panel">
        <div id="portal-quad" style="width:100%;min-height:360px;"></div>
      </div>
    </section>

    <section class="section">
      <div class="section-head">
        <h2>个股深度交互研报库</h2>
        <span id="count-hint">共 {len(stocks)} 份深度研报</span>
      </div>

      <div class="toolbar">
        <input id="search-box" class="search-input" type="search" placeholder="搜索股票名称、代码或行业（如：海油、茅台、00883、AAPL）..." />
        <div class="tabs" id="mkt-tabs">
          <button class="tab-btn active" data-mkt="ALL">全部</button>
          <button class="tab-btn" data-mkt="A">A股</button>
          <button class="tab-btn" data-mkt="HK">港股</button>
          <button class="tab-btn" data-mkt="US">美股</button>
        </div>
        <select id="sort-sel" class="sort-select">
          <option value="score">按综合评分排序</option>
          <option value="upside">按估值上涨空间排序</option>
          <option value="div">按股息率排序</option>
          <option value="roe">按 ROE 排序</option>
        </select>
      </div>

      <div id="stock-grid" class="stock-grid"></div>
    </section>

    <footer class="footer">
      <strong>方法论与数据源说明：</strong>本站点全部研报均基于公开市场数据（东方财富 / 腾讯财经 / Yahoo Finance / Baostock）由程序确定性计算生成，支持跨市场 A+H 与港美多地上市联动分析。<br>
      <strong>免责声明：</strong>所有分析结果、评分及价位锚点仅供投资研究与学习交流参考，不构成任何证券买卖要约或收益承诺。股市有风险，决策请独立判断。
    </footer>
  </div>
</main>

<script>
const STOCKS = {json.dumps(stocks, ensure_ascii=False)};
let activeMarket = 'ALL';

const ratingStyles = {{
  '强烈推荐': {{bg:'#ecfdf5', fg:'#047857'}},
  '建议买入': {{bg:'#f0fdf4', fg:'#15803d'}},
  '逢低关注': {{bg:'#eff6ff', fg:'#1d4ed8'}},
  '中性观望': {{bg:'#fffbeb', fg:'#b45309'}},
  '谨慎减持': {{bg:'#fff7ed', fg:'#c2410c'}},
  '回避': {{bg:'#fef2f2', fg:'#b91c1c'}}
}};

function fmt(v, suf='', d=1, signed=false) {{
  if (v === null || v === undefined || Number.isNaN(v)) return '—';
  const s = (signed && v >= 0 ? '+' : '') + Number(v).toFixed(d);
  return s + suf;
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

  document.getElementById('count-hint').textContent = `当前展示 ${{list.length}} / ${{STOCKS.length}} 份研报`;
  const grid = document.getElementById('stock-grid');
  if (!list.length) {{
    grid.innerHTML = '<div class="panel" style="grid-column:1/-1;text-align:center;color:#64748b;padding:36px;">未匹配到相关标的，请调整筛选条件。</div>';
    return;
  }}

  grid.innerHTML = list.map(s => {{
    const st = ratingStyles[s.rating] || {{bg:'#f1f5f9', fg:'#334155'}};
    const chgColor = s.market === 'US'
      ? ((s.change_pct || 0) >= 0 ? '#059669' : '#dc2626')
      : ((s.change_pct || 0) >= 0 ? '#dc2626' : '#059669');
    return `
      <article class="stock-card">
        <div class="sc-top">
          <div>
            <div class="sc-name">${{s.name}}</div>
            <div class="sc-meta num">${{s.symbol}} · ${{s.market}}股 · ${{s.industry}}</div>
          </div>
          <div class="score-badge">
            <div class="score-num num" style="color:${{st.fg}};">${{s.overall_score.toFixed(1)}}</div>
            <span class="pill" style="background:${{st.bg}};color:${{st.fg}};">${{s.rating}}</span>
          </div>
        </div>

        <div class="sc-price num">
          <strong>${{Number(s.price).toFixed(2)}} <span style="font-size:13px;font-weight:500;color:#64748b;">${{s.currency}}</span></strong>
          <span style="font-weight:700;color:${{chgColor}};">${{fmt(s.change_pct, '%', 2, true)}}</span>
          <span class="pill" style="background:#f1f5f9;color:#475569;margin-left:auto;">${{s.trend_status}}</span>
        </div>

        <div class="mini-grid num">
          <div class="mini-item"><div class="mini-k">ROE</div><div class="mini-v">${{fmt(s.roe_pct, '%', 1)}}</div></div>
          <div class="mini-item"><div class="mini-k">PE-TTM</div><div class="mini-v">${{fmt(s.pe_ttm, 'x', 1)}}</div></div>
          <div class="mini-item"><div class="mini-k">股息率</div><div class="mini-v">${{fmt(s.dividend_yield_pct, '%', 2)}}</div></div>
          <div class="mini-item"><div class="mini-k">估值空间</div><div class="mini-v" style="color:${{(s.upside_pct||0)>=0?'#059669':'#dc2626'}};">${{fmt(s.upside_pct, '%', 1, true)}}</div></div>
        </div>

        <p class="sc-summary">${{s.summary}}</p>

        <div class="sc-foot">
          <div style="font-size:12px;color:#475569;">
            <div>策略：<strong>${{s.action_label}}</strong></div>
            <div class="num" style="color:#64748b;">买点：${{s.ideal_buy_zone}}</div>
          </div>
          <a class="btn-open" href="${{s.report_href}}">深度研报 →</a>
        </div>
      </article>`;
  }}).join('');
}}

document.getElementById('search-box').addEventListener('input', renderCards);
document.getElementById('sort-sel').addEventListener('change', renderCards);
document.querySelectorAll('#mkt-tabs .tab-btn').forEach(btn => {{
  btn.addEventListener('click', () => {{
    document.querySelectorAll('#mkt-tabs .tab-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    activeMarket = btn.dataset.mkt;
    renderCards();
  }});
}});

renderCards();

// 四象限全景图
if (STOCKS.length > 0 && typeof Plotly !== 'undefined') {{
  Plotly.newPlot('portal-quad', [{{
    type: 'scatter',
    mode: 'markers+text',
    x: STOCKS.map(s => s.val_score),
    y: STOCKS.map(s => s.fund_score),
    text: STOCKS.map(s => `${{s.name}}(${{s.market}})`),
    textposition: 'top center',
    customdata: STOCKS.map(s => [s.symbol, s.overall_score, s.rating, fmt(s.pe_ttm,'x',1), fmt(s.dividend_yield_pct,'%',2), fmt(s.upside_pct,'%',1,true)]),
    hovertemplate: '<b>%{{text}}</b> (%{{customdata[0]}})<br>综合分: %{{customdata[1]}} (%{{customdata[2]}})<br>PE: %{{customdata[3]}} ｜ 股息率: %{{customdata[4]}} ｜ 估值空间: %{{customdata[5]}}<extra></extra>',
    marker: {{
      size: STOCKS.map(s => Math.max(15, s.overall_score * 0.36)),
      color: STOCKS.map(s => s.overall_score),
      colorscale: 'Viridis',
      showscale: true,
      colorbar: {{title: '综合分'}}
    }}
  }}], {{
    xaxis: {{title: '估值性价比得分 →（越右越低估）', range: [0, 102]}},
    yaxis: {{title: '基本面质量得分 →（越上越优质）', range: [0, 102]}},
    shapes: [
      {{type:'line', x0:55, x1:55, y0:0, y1:102, line:{{color:'#94a3b8', dash:'dot'}}}},
      {{type:'line', x0:0, x1:102, y0:55, y1:55, line:{{color:'#94a3b8', dash:'dot'}}}}
    ],
    annotations: [
      {{x: 82, y: 97, text: '黄金击球区（好公司 + 好价格）', showarrow: false, font: {{color: '#059669', size: 12}}}},
      {{x: 24, y: 97, text: '好公司但估值偏贵', showarrow: false, font: {{color: '#d97706', size: 12}}}},
      {{x: 82, y: 12, text: '低估但基本面弱', showarrow: false, font: {{color: '#64748b', size: 12}}}}
    ],
    margin: {{t: 22, b: 48, l: 55, r: 22}},
    paper_bgcolor: 'transparent',
    plot_bgcolor: '#fcfdff',
    font: {{family: 'PingFang SC, Microsoft YaHei, sans-serif'}}
  }}, {{responsive: true, displaylogo: false}});
}}
</script>
</body>
</html>"""
