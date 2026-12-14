"""静态投研门户站点生成器 v3.3（同花顺列表 + Excel列头多选/数值筛选 + 打分区间 + A股板块细分 + 个股研报内嵌A+H跨市场分栏）。"""

from __future__ import annotations

import html
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

from ..config import AppConfig


# 英文行业名 → 简洁中文领域映射（兜底港/美股及缓存未命中的标的）
_EN_INDUSTRY_MAP: Dict[str, str] = {
    "insurance - life": "非银金融·保险",
    "insurance - diversified": "非银金融·保险",
    "insurance - property & casualty": "非银金融·保险",
    "insurance": "非银金融·保险",
    "oil & gas e&p": "石油石化·油气开采",
    "oil & gas integrated": "石油石化·油气开采",
    "thermal coal": "煤炭·煤炭开采",
    "coal": "煤炭·煤炭开采",
    "electrical equipment & parts": "电力设备·电机",
    "specialty industrial machinery": "机械设备·自动化设备",
    "farm & heavy construction machinery": "机械设备·工程机械",
    "aerospace & defense": "国防军工·航空装备",
    "semiconductors": "电子·半导体",
    "electronic components": "电子·元件",
    "consumer electronics": "电子·消费电子",
    "beverages - wineries & distilleries": "食品饮料·白酒",
    "packaged foods": "食品饮料·休闲食品",
    "furnishings, fixtures & appliances": "家用电器·小家电",
    "household & personal products": "家用电器·小家电",
    "software - infrastructure": "计算机·软件开发",
    "software - application": "计算机·软件开发",
    "specialty chemicals": "化工·新材料",
    "other industrial metals & mining": "有色金属·金属新材料",
    "farm products": "农林牧渔·种植业",
    "banks - regional": "金融·银行",
    "banks - diversified": "金融·银行",
    "internet content & information": "科技·互联网",
    "auto parts": "汽车·零部件",
    "auto manufacturers": "汽车·整车",
    "drug manufacturers - general": "医药·创新药",
    "biotechnology": "医药·生物科技",
}


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""))


def _fetch_cn_industries(symbols_a: List[str]) -> Dict[str, str]:
    """批量从东方财富 datacenter 获取 A 股官方申万一/二级中文行业（单次请求，稳定极快）。"""
    if not symbols_a:
        return {}
    uniq = sorted({s for s in symbols_a if s})
    out: Dict[str, str] = {}
    for i in range(0, len(uniq), 80):
        batch = uniq[i : i + 80]
        filt = "(SECURITY_CODE in (" + ",".join(f'"{c}"' for c in batch) + "))"
        try:
            resp = requests.get(
                "https://datacenter.eastmoney.com/securities/api/data/v1/get",
                params={
                    "reportName": "RPT_F10_ORG_BASICINFO",
                    "columns": "SECURITY_CODE,BOARD_NAME_1LEVEL,BOARD_NAME_2LEVEL",
                    "filter": filt,
                    "pageSize": str(len(batch) + 10),
                },
                headers={"User-Agent": "Mozilla/5.0", "Connection": "close"},
                timeout=8,
            )
            rows = (((resp.json() or {}).get("result") or {}).get("data")) or []
            for row in rows:
                code = str(row.get("SECURITY_CODE") or "").strip()
                l1 = str(row.get("BOARD_NAME_1LEVEL") or "").strip()
                l2 = str(row.get("BOARD_NAME_2LEVEL") or "").strip()
                l2_clean = re.sub(r"[ⅠⅡⅢⅣ]+$", "", l2).strip()
                if code and l1:
                    out[code] = f"{l1}·{l2_clean}" if (l2_clean and l2_clean != l1) else l1
        except Exception:
            continue
    return out


def _normalize_industry(
    raw: str, market: str, symbol: str, cn_map: Dict[str, str], name_ind_map: Dict[str, str], name: str
) -> str:
    """将行业统一规范为简洁中文领域，彻底消除英文行业混排。"""
    if market == "A" and symbol in cn_map:
        return cn_map[symbol]
    norm_name = re.sub(r"(股份|集团|控股|有限公司|海洋|石油|-W|W)$", "", name or "").strip()
    if norm_name and norm_name in name_ind_map:
        return name_ind_map[norm_name]
    low = (raw or "").strip().lower()
    if low in _EN_INDUSTRY_MAP:
        return _EN_INDUSTRY_MAP[low]
    for k, v in _EN_INDUSTRY_MAP.items():
        if k in low:
            return v
    if raw and re.search(r"[\u4e00-\u9fff]", raw):
        return re.sub(r"[ⅠⅡⅢⅣ]+$", "", raw).strip()
    return "综合行业"


def _board_tag(market: str, symbol: str) -> str:
    """生成类似同花顺行情列表的极简板块标识。"""
    if market == "HK":
        return "港"
    if market == "US":
        return "美"
    if symbol.startswith("688"):
        return "科"
    if symbol.startswith(("300", "301")):
        return "创"
    if symbol.startswith(("8", "4", "92")):
        return "北"
    if symbol.startswith("6"):
        return "沪"
    return "深"


def _a_board_key(market: str, symbol: str) -> str:
    """A股细分板块键：main=沪深主板, star=科创板, chinext=创业板, bse=北交所。"""
    if market != "A":
        return ""
    if symbol.startswith("688"):
        return "star"
    if symbol.startswith(("300", "301")):
        return "chinext"
    if symbol.startswith(("8", "4", "92")):
        return "bse"
    return "main"


def _extract_cross_embed(cross_html: str) -> Tuple[str, Optional[Dict[str, Any]]]:
    """从 cross_*.html 中提取跨市场对比核心卡片（A/H溢价、市值口径对账、综合排名表）及图表 JSON。"""
    body_match = re.search(
        r"</header>(.*?)<div class=\"grid-2\">\s*<div class=\"card\">\s*<div class=\"sec-head\">\s*<h2 class=\"sec-title\"><span class=\"sec-dot\"></span>基本面质量",
        cross_html,
        flags=re.S,
    )
    cards_html = body_match.group(1).strip() if body_match else ""
    c_match = re.search(r"const\s+C\s*=\s*(\{.*?\});", cross_html)
    chart_data: Optional[Dict[str, Any]] = None
    if c_match:
        try:
            chart_data = json.loads(c_match.group(1))
        except Exception:
            chart_data = None
    return cards_html, chart_data


def _inject_cross_market_tab(
    raw_html: str,
    cross_cards_html: str,
    cross_chart_data: Optional[Dict[str, Any]],
    sibling: Optional[Dict[str, Any]],
    cross_standalone_file: str,
) -> str:
    """在个股深度研报 HTML 中原生无缝嵌入第 6 个分栏『⚖️ 跨市场 A+H 对比』。"""
    if not cross_cards_html or 'data-tab="cross"' in raw_html:
        return raw_html

    # 1. 在吸顶 Tab 栏末尾插入『⚖️ 跨市场 A+H 对比』按钮
    tab_btn_anchor = '<button class="tab-btn" data-tab="risk">🛡️ 风险体检与资讯</button>'
    cross_tab_btn = (
        tab_btn_anchor
        + '\n        <button class="tab-btn" data-tab="cross" style="color:#1d4ed8;">⚖️ 跨市场 A+H 对比</button>'
    )
    if tab_btn_anchor in raw_html:
        raw_html = raw_html.replace(tab_btn_anchor, cross_tab_btn, 1)

    # 2. 构造第 6 分栏面板（复用个股研报完全一致的 CSS 设计系统）
    sib_btn = ""
    if sibling:
        sib_mkt = "港股" if sibling["market"] == "HK" else ("美股" if sibling["market"] == "US" else "A股")
        sib_btn = (
            f'<a href="{_esc(sibling["report_file"])}" '
            'style="display:inline-flex;align-items:center;gap:6px;padding:7px 14px;border-radius:9px;'
            'background:#0f172a;color:#fff;text-decoration:none;font-size:13px;font-weight:700;">'
            f'切换阅读 {sib_mkt}完整研报：{ _esc(sibling["name"]) } ({_esc(sibling["symbol"])} · {sibling["overall_score"]:.1f}分) →</a>'
        )
    standalone_btn = (
        f'<a href="{_esc(cross_standalone_file)}" '
        'style="display:inline-flex;align-items:center;gap:5px;padding:7px 13px;border-radius:9px;'
        'background:#eff6ff;color:#1d4ed8;text-decoration:none;font-size:13px;font-weight:700;border:1px solid #bfdbfe;">'
        '打开独立全景对比页 ↗</a>'
        if cross_standalone_file
        else ""
    )
    action_bar = (
        f'<div class="card" style="padding:14px 20px;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;background:#f8fbff;border-color:#dbeafe;">'
        f'<div style="font-size:13.5px;color:#1e3a8a;font-weight:700;">⚖️ 已自动关联同公司跨市场标的，同页完成 A/H 折溢价、税后股息与真实市值口径核对</div>'
        f'<div style="display:flex;gap:8px;flex-wrap:wrap;">{sib_btn}{standalone_btn}</div>'
        f'</div>'
    )

    chart_card = ""
    if cross_chart_data:
        chart_card = """
    <div class="card">
      <div class="sec-head">
        <h2 class="sec-title"><span class="sec-dot"></span>A+H 四维量化评分横向对比</h2>
        <span class="sec-sub">基本面 / 估值 / 技术面 / 财务安全 同台对标</span>
      </div>
      <div id="chart-embedded-cross" class="chart-box" style="height:310px;"></div>
    </div>
"""

    panel_html = f"""
  <!-- ================= TAB 6: 跨市场 A+H 对比（原生嵌入） ================= -->
  <div class="panel-divider">⚖️ 跨市场 A+H 对比</div>
  <section id="panel-cross" class="tab-panel">
    {action_bar}
    {cross_cards_html}
    {chart_card}
  </section>

"""
    if '<footer class="footer">' in raw_html:
        raw_html = raw_html.replace('<footer class="footer">', panel_html + '<footer class="footer">', 1)

    # 3. 注入懒加载跨市场柱状图 + #cross 锚点自动跳转脚本（独立作用域，零污染）
    chart_json = json.dumps(cross_chart_data, ensure_ascii=False) if cross_chart_data else "null"
    cross_script = f"""
<script>
(function() {{
  const CROSS_C = {chart_json};
  let crossRendered = false;
  function renderEmbeddedCrossChart() {{
    if (crossRendered || !CROSS_C || typeof Plotly === 'undefined') return;
    const el = document.getElementById('chart-embedded-cross');
    if (!el) return;
    crossRendered = true;
    Plotly.newPlot(el, [
      {{type:'bar', name:'基本面', x:CROSS_C.names, y:CROSS_C.fund, marker:{{color:'#1d4ed8'}}}},
      {{type:'bar', name:'估值性价比', x:CROSS_C.names, y:CROSS_C.val, marker:{{color:'#059669'}}}},
      {{type:'bar', name:'技术趋势', x:CROSS_C.names, y:CROSS_C.tech, marker:{{color:'#d97706'}}}},
      {{type:'bar', name:'财务安全', x:CROSS_C.names, y:CROSS_C.health, marker:{{color:'#7c3aed'}}}}
    ], {{
      barmode:'group', yaxis:{{range:[0,104], title:'得分'}}, legend:{{orientation:'h', y:1.14}},
      margin:{{t:36, b:46, l:46, r:16}}, paper_bgcolor:'transparent', plot_bgcolor:'transparent',
      font:{{family:'PingFang SC, Microsoft YaHei, sans-serif', size:12}}
    }}, {{responsive:true, displaylogo:false}});
  }}
  const crossBtn = document.querySelector('.tab-btn[data-tab="cross"]');
  if (crossBtn) {{
    crossBtn.addEventListener('click', () => requestAnimationFrame(renderEmbeddedCrossChart));
  }}
  const expBtn = document.getElementById('btn-toggle-all');
  if (expBtn) {{
    expBtn.addEventListener('click', () => {{
      if (document.body.classList.contains('show-all')) requestAnimationFrame(renderEmbeddedCrossChart);
    }});
  }}
  window.__openCrossTab = function() {{
    if (typeof activateTab === 'function') activateTab('cross');
    requestAnimationFrame(renderEmbeddedCrossChart);
    const bar = document.querySelector('.tab-bar-wrap');
    if (bar) bar.scrollIntoView({{behavior:'smooth', block:'start'}});
  }};
  if (window.location.hash === '#cross') {{
    setTimeout(() => {{
      if (typeof activateTab === 'function') activateTab('cross');
      renderEmbeddedCrossChart();
    }}, 40);
  }}
}})();
</script>
"""
    raw_html = raw_html.replace("</body>", cross_script + "\n</body>", 1)
    return raw_html


def _inject_back_bar(
    raw_html: str,
    home_href: str = "../index.html",
    title_hint: str = "",
    sibling: Optional[Dict[str, Any]] = None,
    has_cross_tab: bool = False,
) -> str:
    """在静态站点研报顶部注入统一返回导航条，并在 A+H 标的页提供一键跨市场切换按钮。"""
    if 'id="alphascope-portal-nav"' in raw_html:
        return raw_html

    right_actions = []
    if has_cross_tab:
        right_actions.append(
            '<button type="button" onclick="window.__openCrossTab && window.__openCrossTab()" '
            'style="border:1px solid #bfdbfe;background:#eff6ff;color:#1d4ed8;font-weight:700;font-size:12.5px;'
            'padding:4px 10px;border-radius:7px;cursor:pointer;font-family:inherit;">⚖️ 跨市场 A+H 对比</button>'
        )
    if sibling:
        sib_mkt = "港股" if sibling["market"] == "HK" else ("美股" if sibling["market"] == "US" else "A股")
        right_actions.append(
            f'<a href="{_esc(sibling["report_file"])}" '
            'style="color:#0f172a;text-decoration:none;font-weight:700;font-size:12.5px;padding:4px 10px;'
            'border-radius:7px;background:#f1f5f9;border:1px solid #e2e8f0;white-space:nowrap;">'
            f'切换{sib_mkt} {_esc(sibling["symbol"])} ({sibling["overall_score"]:.1f}分) →</a>'
        )
    right_html = (
        f'<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">{"".join(right_actions)}</div>'
        if right_actions
        else f'<span style="color:#64748b;font-size:12.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">{_esc(title_hint)}</span>'
    )

    bar = f"""
<div id="alphascope-portal-nav" style="position:sticky;top:0;z-index:999;min-height:44px;background:rgba(255,255,255,0.94);backdrop-filter:blur(10px);border-bottom:1px solid #e5e9f0;padding:6px 20px;display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif;">
  <div style="display:flex;align-items:center;gap:10px;min-width:0;">
    <a href="{_esc(home_href)}" style="color:#0f172a;text-decoration:none;font-weight:700;font-size:13px;display:inline-flex;align-items:center;gap:6px;padding:5px 11px;border-radius:8px;background:#f1f5f9;white-space:nowrap;">← 返回自选股列表</a>
    <span style="color:#64748b;font-size:12.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">{_esc(title_hint)}</span>
  </div>
  {right_html if right_actions else ""}
</div>
"""
    return re.sub(r"(<body[^>]*>)", r"\1" + bar, raw_html, count=1, flags=re.IGNORECASE)


def _extract_html_title(html_text: str, fallback: str) -> str:
    m = re.search(r"<title>(.*?)</title>", html_text, flags=re.IGNORECASE | re.S)
    if m:
        return html.unescape(m.group(1)).replace(" · AlphaScope", "").strip()
    return fallback


def _dedupe_latest_stock_jsons(
    reports_dir: Path, cross_file_by_sym: Dict[str, str]
) -> Tuple[List[Dict[str, Any]], Dict[str, str], Dict[str, str]]:
    """读取 reports/ 下每个标的最新 JSON 研报快照，并构建 A+H 配对关系与中文领域。"""
    latest_by_key: Dict[str, tuple[str, Dict[str, Any], Path]] = {}
    for jp in sorted(reports_dir.glob("*.json")):
        if jp.name.endswith("_audit.json"):
            continue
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

    a_syms = [data["ticker"]["symbol"] for (_g, data, _p) in latest_by_key.values() if data["ticker"]["market"] == "A"]
    cn_ind_map = _fetch_cn_industries(a_syms)
    name_ind_map: Dict[str, str] = {}
    for (_g, data, _p) in latest_by_key.values():
        tk = data["ticker"]
        if tk["market"] == "A" and tk["symbol"] in cn_ind_map:
            norm = re.sub(r"(股份|集团|控股|有限公司|海洋|石油|-W|W)$", "", tk["name"] or "").strip()
            if norm:
                name_ind_map[norm] = cn_ind_map[tk["symbol"]]

    # 从 ths_top30_audit.json 与 cross_*.html 双向解析 A↔H 配对关系
    watchlist_order: Dict[str, int] = {}
    sibling_key_map: Dict[str, str] = {}      # "A:600938" -> "HK:00883", "HK:00883" -> "A:600938"
    cross_file_by_key: Dict[str, str] = {}    # "A:600938" -> "cross_600938_20261214_1516.html"

    audit_path = reports_dir / "ths_top30_audit.json"
    if audit_path.exists():
        try:
            ad = json.loads(audit_path.read_text(encoding="utf-8"))
            for row in ad.get("stocks") or []:
                a_key = f"A:{row['symbol']}"
                watchlist_order[a_key] = int(row.get("order", 999))
                hs = row.get("h_sibling")
                if hs and hs.get("symbol"):
                    h_key = f"HK:{hs['symbol']}"
                    watchlist_order[h_key] = int(row.get("order", 999))
                    sibling_key_map[a_key] = h_key
                    sibling_key_map[h_key] = a_key
                    if row["symbol"] in cross_file_by_sym:
                        cross_file_by_key[a_key] = cross_file_by_sym[row["symbol"]]
                        cross_file_by_key[h_key] = cross_file_by_sym[row["symbol"]]
        except Exception:
            pass

    # 兜底扫描 cross_*.html 中链接的标的，确保即使不在 audit json 里的 A+H/HK+US 也能配对
    for sym, cfile in cross_file_by_sym.items():
        cpath = reports_dir / cfile
        if not cpath.exists():
            continue
        ctxt = cpath.read_text(encoding="utf-8")
        linked = re.findall(r'href="([A-Za-z0-9]+)_(A|HK|US)_\d{8}\.html"', ctxt)
        keys = []
        for s_code, s_mkt in linked:
            k = f"{s_mkt}:{s_code}"
            if k in latest_by_key and k not in keys:
                keys.append(k)
        for k in keys:
            cross_file_by_key.setdefault(k, cfile)
        if len(keys) == 2:
            sibling_key_map.setdefault(keys[0], keys[1])
            sibling_key_map.setdefault(keys[1], keys[0])

    items: List[Dict[str, Any]] = []
    for key, (_gen, data, html_peer) in latest_by_key.items():
        tk = data["ticker"]
        q = data["quote"]
        f = data["fundamental"]
        v = data["valuation"]
        t = data["technical"]
        r = data["risk"]
        p = data["action_plan"]
        takeaways = data.get("quick_takeaways") or []

        raw_ind = tk.get("industry") or q.get("industry") or ""
        cn_ind = _normalize_industry(raw_ind, tk["market"], tk["symbol"], cn_ind_map, name_ind_map, tk["name"])
        buy_zone = str(p.get("ideal_buy_zone") or "—").replace(" CNY", "").replace(" HKD", "").replace(" USD", "")
        mcap_yi = round(float(q["market_cap"]) / 1e8, 1) if q.get("market_cap") else None
        has_cross = key in cross_file_by_key

        items.append(
            {
                "key": key,
                "symbol": tk["symbol"],
                "name": tk["name"],
                "market": tk["market"],
                "board": _board_tag(tk["market"], tk["symbol"]),
                "a_board": _a_board_key(tk["market"], tk["symbol"]),
                "currency": tk["currency"],
                "industry": cn_ind,
                "watchlist_order": watchlist_order.get(key, 999),
                "price": q["price"],
                "change_pct": q.get("change_pct"),
                "market_cap_yi": mcap_yi,
                "overall_score": data["overall_score"],
                "rating": data["rating"],
                "action_label": p.get("action_label", ""),
                "ideal_buy_zone": buy_zone,
                "stop_loss_price": p.get("stop_loss_price"),
                "target_price_base": p.get("target_price_base"),
                "risk_reward_ratio": p.get("risk_reward_ratio"),
                "risk_level": r.get("risk_level", ""),
                "fund_score": f.get("score"),
                "val_score": v.get("score"),
                "tech_score": t.get("score"),
                "roe_pct": f.get("roe_pct"),
                "profit_yoy_pct": f.get("profit_yoy_pct"),
                "pe_ttm": v.get("pe_ttm"),
                "pb": v.get("pb"),
                "dividend_yield_pct": v.get("dividend_yield_pct"),
                "upside_pct": v.get("upside_pct"),
                "bias20_pct": t.get("bias20_pct"),
                "cyq_winner_pct": t.get("cyq_winner_pct"),
                "trend_status": t.get("trend_status", ""),
                "red_flags_cnt": len(f.get("red_flags") or []),
                "has_cross": has_cross,
                # 点击首页 A+H 徽标直接打开该股研报内置的『跨市场 A+H 对比』分栏！
                "cross_href": f"reports/{html_peer.name}#cross" if has_cross else "",
                "summary": takeaways[0] if takeaways else data.get("executive_summary", ""),
                "generated_at": data.get("generated_at", ""),
                "report_file": html_peer.name,
                "report_href": f"reports/{html_peer.name}",
            }
        )
    items.sort(key=lambda x: x["overall_score"], reverse=True)
    return items, sibling_key_map, cross_file_by_key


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
    """将 reports/ 中所有研报编译为静态门户 docs/，并在 A+H 个股研报内原生嵌入跨市场对比分栏。"""
    reports_dir = cfg.output_dir
    out_root = site_dir or (cfg.root_dir / "docs")
    out_reports = out_root / "reports"
    out_reports.mkdir(parents=True, exist_ok=True)

    (out_root / ".nojekyll").write_text("", encoding="utf-8")

    comparisons = _collect_comparison_pages(reports_dir)
    cross_file_by_sym: Dict[str, str] = {}
    for c in comparisons:
        if c["file"].startswith("cross_"):
            parts = c["file"].split("_")
            if len(parts) >= 2:
                cross_file_by_sym[parts[1]] = c["file"]

    stocks, sibling_key_map, cross_file_by_key = _dedupe_latest_stock_jsons(reports_dir, cross_file_by_sym)
    stock_by_key = {s["key"]: s for s in stocks}

    # 预先缓存每份 cross_*.html 提取出的核心卡片与图表数据
    cross_embed_cache: Dict[str, Tuple[str, Optional[Dict[str, Any]]]] = {}
    for cfile in set(cross_file_by_key.values()):
        cpath = reports_dir / cfile
        if cpath.exists():
            cross_embed_cache[cfile] = _extract_cross_embed(cpath.read_text(encoding="utf-8"))

    needed_files = {s["report_file"] for s in stocks} | {c["file"] for c in comparisons}
    for old_f in out_reports.glob("*.html"):
        if old_f.name not in needed_files:
            old_f.unlink(missing_ok=True)

    # 输出所有个股研报（对具备 A+H 关联的标的，直接在页面内无缝嵌入第 6 分栏『跨市场 A+H 对比』）
    for s in stocks:
        src = reports_dir / s["report_file"]
        if not src.exists():
            continue
        txt = src.read_text(encoding="utf-8")
        key = s["key"]
        sib = stock_by_key.get(sibling_key_map.get(key, ""))
        cfile = cross_file_by_key.get(key, "")
        has_cross = False
        if cfile and cfile in cross_embed_cache:
            cards_html, chart_data = cross_embed_cache[cfile]
            if cards_html:
                txt = _inject_cross_market_tab(txt, cards_html, chart_data, sib, cfile)
                has_cross = True

        injected = _inject_back_bar(
            txt,
            home_href="../index.html",
            title_hint=f"{s['name']} ({s['symbol']} · {s['market']}股 · {s['industry']})",
            sibling=sib,
            has_cross_tab=has_cross,
        )
        (out_reports / s["report_file"]).write_text(injected, encoding="utf-8")

    # 输出对比专题页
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
    buy_cnt = sum(1 for s in stocks if s["rating"] in ("强烈推荐", "建议买入"))
    watch_cnt = sum(1 for s in stocks if s["rating"] == "逢低关注")
    hold_cnt = sum(1 for s in stocks if s["rating"] == "中性观望")
    sell_cnt = sum(1 for s in stocks if s["rating"] in ("谨慎减持", "回避"))

    a_cnt = sum(1 for s in stocks if s["market"] == "A")
    hk_cnt = sum(1 for s in stocks if s["market"] == "HK")
    us_cnt = sum(1 for s in stocks if s["market"] == "US")
    a_main_cnt = sum(1 for s in stocks if s["a_board"] == "main")
    a_star_cnt = sum(1 for s in stocks if s["a_board"] == "star")
    a_chi_cnt = sum(1 for s in stocks if s["a_board"] == "chinext")
    a_bse_cnt = sum(1 for s in stocks if s["a_board"] == "bse")
    ah_cnt = sum(1 for s in stocks if s.get("has_cross"))

    cmp_rows = "".join(
        f"""<a class="cmp-card" href="{_esc(c['href'])}">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
            <span class="badge {'badge-blue' if 'A+H' in c['kind'] else 'badge-purple'}">{_esc(c['kind'])}</span>
            <span class="muted num" style="font-size:12px;">{_esc(c['updated'])}</span>
          </div>
          <div class="cmp-title">{_esc(c['title'])}</div>
          <div class="cmp-cta">进入对比看板 →</div>
        </a>"""
        for c in comparisons
    ) or '<div class="empty-box">暂无对比看板</div>'

    bse_btn = (
        f'<button class="sub-btn" data-aboard="bse">北交所 <span class="num">({a_bse_cnt})</span></button>'
        if a_bse_cnt > 0
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>AlphaScope · 同花顺风格自选股投研列表</title>
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js" charset="utf-8"></script>
<style>
:root {{
  --bg: #f4f6f9;
  --surface: #ffffff;
  --surface-alt: #f8fafc;
  --surface-hover: #eff6ff;
  --th-bg: #f1f5f9;
  --ink: #0f172a;
  --ink-2: #334155;
  --muted: #64748b;
  --line: #e2e8f0;
  --line-soft: #eef2f6;
  --brand: #1d4ed8;
  --brand-soft: #eff6ff;
  --up: #dc2626;
  --down: #059669;
  --warn: #d97706;
  --shadow: 0 1px 2px rgba(15,23,42,0.04), 0 4px 14px rgba(15,23,42,0.04);
  --pop-shadow: 0 12px 32px rgba(15,23,42,0.16), 0 2px 6px rgba(15,23,42,0.08);
  --tag-bg: #fef3c7;
  --tag-fg: #b45309;
}}
body.dark {{
  --bg: #0b0e14;
  --surface: #111622;
  --surface-alt: #161c2b;
  --surface-hover: #1d273b;
  --th-bg: #182032;
  --ink: #f1f5f9;
  --ink-2: #cbd5e1;
  --muted: #8b9bb4;
  --line: #232d42;
  --line-soft: #1b2436;
  --brand: #3b82f6;
  --brand-soft: rgba(59,130,246,0.16);
  --up: #ff4d4f;
  --down: #00d26a;
  --warn: #fbbf24;
  --shadow: 0 4px 18px rgba(0,0,0,0.45);
  --pop-shadow: 0 14px 36px rgba(0,0,0,0.65);
  --tag-bg: rgba(250,204,21,0.18);
  --tag-fg: #facc15;
}}
* {{ box-sizing: border-box; }}
body {{
  margin: 0; background: var(--bg); color: var(--ink);
  font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", "Segoe UI", sans-serif;
  font-size: 13.5px; line-height: 1.45; -webkit-font-smoothing: antialiased;
}}
.num {{ font-variant-numeric: tabular-nums; font-family: ui-monospace, "SFMono-Regular", Menlo, Consolas, "Microsoft YaHei", monospace; }}
.muted {{ color: var(--muted); }}
.wrap {{ max-width: 1440px; margin: 0 auto; padding: 0 16px; }}

/* 顶部导航 */
.top-nav {{
  background: var(--surface); border-bottom: 1px solid var(--line);
  position: sticky; top: 0; z-index: 120;
}}
.top-nav-in {{
  display: flex; justify-content: space-between; align-items: center; height: 48px; gap: 12px; flex-wrap: wrap;
}}
.brand {{ display: inline-flex; align-items: center; gap: 8px; font-weight: 800; font-size: 15.5px; color: var(--ink); }}
.brand-mark {{
  width: 24px; height: 24px; border-radius: 7px; background: var(--brand); color: #fff;
  display: inline-flex; align-items: center; justify-content: center; font-size: 12.5px; font-weight: 800;
}}
.nav-right {{ display: flex; align-items: center; gap: 10px; }}
.nav-meta {{ font-size: 12px; color: var(--muted); }}
.theme-btn {{
  border: 1px solid var(--line); background: var(--surface-alt); color: var(--ink-2);
  padding: 5px 11px; border-radius: 8px; font-size: 12px; font-weight: 600; cursor: pointer;
}}
.theme-btn:hover {{ border-color: var(--brand); color: var(--brand); }}

/* 主标签 + 评级快筛条 */
.header-strip {{
  margin: 10px 0 8px; background: var(--surface); border: 1px solid var(--line);
  border-radius: 12px; padding: 8px 14px; box-shadow: var(--shadow);
  display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap;
}}
.portal-tabs {{ display: flex; gap: 4px; flex-wrap: wrap; }}
.ptab {{
  border: none; background: transparent; color: var(--muted); font-family: inherit;
  font-size: 13.5px; font-weight: 700; padding: 6px 13px; border-radius: 8px; cursor: pointer;
  white-space: nowrap; transition: all .15s ease;
}}
.ptab:hover {{ background: var(--surface-alt); color: var(--ink); }}
.ptab.active {{ background: var(--brand); color: #fff; }}

.kpi-pills {{ display: flex; align-items: center; gap: 5px; flex-wrap: wrap; font-size: 12px; }}
.kpi-pill {{
  border: 1px solid var(--line); background: var(--surface-alt); color: var(--ink-2);
  padding: 4px 9px; border-radius: 999px; cursor: pointer; font-weight: 600;
  display: inline-flex; align-items: center; gap: 5px; transition: all .12s;
}}
.kpi-pill:hover, .kpi-pill.active {{ border-color: var(--brand); background: var(--brand-soft); color: var(--brand); }}
.dot {{ width: 7px; height: 7px; border-radius: 50%; display: inline-block; }}

.ppanel {{ display: none; }}
.ppanel.active {{ display: block; }}

/* 筛选控制台（两行：市场+A股细分板块 / 搜索+打分区间+视图） */
.filter-dock {{
  margin-bottom: 10px; padding: 10px 14px; background: var(--surface);
  border: 1px solid var(--line); border-radius: 12px; box-shadow: var(--shadow);
  display: flex; flex-direction: column; gap: 9px;
}}
.dock-row {{
  display: flex; flex-wrap: wrap; gap: 10px; align-items: center; justify-content: space-between;
}}
.dock-group {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}

.market-stack {{ display: flex; flex-direction: column; gap: 6px; }}
.seg-group {{ display: inline-flex; border: 1px solid var(--line); border-radius: 8px; overflow: hidden; background: var(--surface-alt); }}
.seg-btn {{
  border: none; background: transparent; color: var(--ink-2); padding: 6px 12px;
  font-size: 12.5px; font-weight: 700; cursor: pointer; white-space: nowrap;
}}
.seg-btn + .seg-btn {{ border-left: 1px solid var(--line); }}
.seg-btn:hover {{ background: var(--surface-hover); }}
.seg-btn.active {{ background: var(--brand); color: #fff; }}

/* A股下方板块细分条（沪深主板 / 科创板 / 创业板） */
.aboard-bar {{
  display: flex; align-items: center; gap: 6px; flex-wrap: wrap;
  padding: 5px 10px; border-radius: 8px; background: var(--surface-alt);
  border: 1px dashed var(--line); transition: opacity .15s;
}}
.aboard-bar.dimmed {{ opacity: 0.55; }}
.aboard-label {{ font-size: 11.5px; font-weight: 700; color: var(--muted); white-space: nowrap; }}
.sub-btn {{
  border: 1px solid var(--line); background: var(--surface); color: var(--ink-2);
  padding: 3px 10px; border-radius: 6px; font-size: 12px; font-weight: 600; cursor: pointer;
  white-space: nowrap; transition: all .12s;
}}
.sub-btn:hover {{ border-color: var(--brand); color: var(--brand); }}
.sub-btn.active {{ background: var(--brand); color: #fff; border-color: var(--brand); }}

/* 打分筛选组 */
.score-filter-box {{
  display: inline-flex; align-items: center; gap: 5px; flex-wrap: wrap;
  padding: 4px 9px; border-radius: 8px; background: var(--surface-alt); border: 1px solid var(--line);
}}
.score-inp {{
  width: 54px; padding: 3px 6px; border-radius: 6px; border: 1px solid var(--line);
  background: var(--surface); color: var(--ink); font-size: 12px; text-align: center; outline: none;
}}
.score-inp:focus {{ border-color: var(--brand); }}
.spreset {{
  border: 1px solid transparent; background: transparent; color: var(--ink-2);
  padding: 3px 7px; border-radius: 5px; font-size: 11.5px; font-weight: 600; cursor: pointer;
}}
.spreset:hover {{ background: var(--surface-hover); color: var(--brand); }}
.spreset.active {{ background: var(--brand-soft); color: var(--brand); border-color: var(--brand); }}

.search-input {{
  width: 240px; padding: 6px 11px; border-radius: 8px; border: 1px solid var(--line);
  font-size: 13px; background: var(--surface-alt); color: var(--ink); outline: none;
}}
.search-input:focus {{ border-color: var(--brand); background: var(--surface); }}
.sel-ctrl {{
  padding: 6px 10px; border-radius: 8px; border: 1px solid var(--line);
  font-size: 12.5px; background: var(--surface-alt); color: var(--ink); outline: none; cursor: pointer;
}}
.ah-only-btn {{
  border: 1px solid var(--line); background: var(--surface-alt); color: var(--ink-2);
  padding: 5px 10px; border-radius: 8px; font-size: 12px; font-weight: 700; cursor: pointer;
}}
.ah-only-btn.active {{ background: var(--brand-soft); border-color: var(--brand); color: var(--brand); }}

/* 已启用筛选条件标签条（Excel 风格） */
.active-chips {{
  display: none; align-items: center; gap: 6px; flex-wrap: wrap;
  padding-top: 6px; border-top: 1px solid var(--line-soft);
}}
.active-chips.show {{ display: flex; }}
.fchip {{
  display: inline-flex; align-items: center; gap: 5px; padding: 2px 9px; border-radius: 999px;
  font-size: 11.5px; font-weight: 600; background: var(--brand-soft); color: var(--brand);
  border: 1px solid rgba(29,78,216,0.22);
}}
.fchip button {{
  border: none; background: transparent; color: inherit; cursor: pointer; font-weight: 800;
  padding: 0 2px; font-size: 13px; line-height: 1;
}}
.clear-all-btn {{
  border: none; background: transparent; color: var(--up); font-size: 12px; font-weight: 700;
  cursor: pointer; padding: 2px 6px;
}}
.clear-all-btn:hover {{ text-decoration: underline; }}

/* 同花顺风格高密度行情+策略数据表 + Excel 表头漏斗按钮 */
.table-shell {{
  background: var(--surface); border: 1px solid var(--line); border-radius: 12px;
  box-shadow: var(--shadow); overflow: hidden;
}}
.table-scroll {{ overflow-x: auto; max-height: 72vh; overflow-y: auto; }}
table.ths-table {{
  width: 100%; border-collapse: separate; border-spacing: 0; font-size: 13px;
}}
table.ths-table thead th {{
  position: sticky; top: 0; z-index: 20; background: var(--th-bg);
  color: var(--muted); font-weight: 700; font-size: 12px; padding: 8px 8px;
  border-bottom: 1px solid var(--line); white-space: nowrap; text-align: right; user-select: none;
}}
table.ths-table thead th.left {{ text-align: left; }}
table.ths-table thead th.center {{ text-align: center; }}
.th-in {{ display: inline-flex; align-items: center; gap: 3px; }}
.th-sort {{ cursor: pointer; display: inline-flex; align-items: center; gap: 2px; padding: 1px 2px; border-radius: 4px; }}
.th-sort:hover {{ color: var(--ink); }}
th.sort-active .th-sort {{ color: var(--brand); }}
.sort-arrow {{ font-size: 10px; }}

/* Excel 列头下拉筛选小按钮 */
.xf-btn {{
  display: inline-flex; align-items: center; justify-content: center;
  width: 18px; height: 18px; border-radius: 4px; border: 1px solid transparent;
  background: transparent; color: var(--muted); cursor: pointer; font-size: 10px; padding: 0;
  transition: all .12s;
}}
.xf-btn:hover {{ background: var(--surface); border-color: var(--line); color: var(--ink); }}
.xf-btn.filtered {{ background: var(--brand); color: #fff; border-color: var(--brand); }}

/* 冻结左侧 3 列 */
.sticky-c1 {{ position: sticky; left: 0; z-index: 10; background: inherit; width: 40px; min-width: 40px; }}
.sticky-c2 {{ position: sticky; left: 40px; z-index: 10; background: inherit; width: 92px; min-width: 92px; }}
.sticky-c3 {{ position: sticky; left: 132px; z-index: 10; background: inherit; width: 134px; min-width: 134px; box-shadow: 2px 0 6px -2px rgba(15,23,42,0.08); }}
table.ths-table thead th.sticky-c1,
table.ths-table thead th.sticky-c2,
table.ths-table thead th.sticky-c3 {{ z-index: 30; background: var(--th-bg); }}

table.ths-table tbody tr {{ background: var(--surface); cursor: pointer; transition: background .08s; }}
table.ths-table tbody tr:nth-child(even) {{ background: var(--surface-alt); }}
table.ths-table tbody tr:hover {{ background: var(--surface-hover); }}
table.ths-table tbody td {{
  padding: 8px 8px; border-bottom: 1px solid var(--line-soft);
  white-space: nowrap; text-align: right; vertical-align: middle;
}}
table.ths-table tbody td.left {{ text-align: left; }}
table.ths-table tbody td.center {{ text-align: center; }}

.code-cell {{ display: inline-flex; align-items: center; gap: 5px; font-weight: 700; color: var(--ink-2); }}
.btag {{
  display: inline-flex; align-items: center; justify-content: center;
  width: 17px; height: 17px; border-radius: 4px; font-size: 10.5px; font-weight: 800;
  background: var(--tag-bg); color: var(--tag-fg); flex-shrink: 0;
}}
.btag-star {{ background: rgba(234,88,12,0.16); color: #ea580c; }}
body.dark .btag-star {{ background: rgba(251,146,60,0.22); color: #fb923c; }}
.btag-chi {{ background: rgba(14,165,233,0.16); color: #0284c7; }}
body.dark .btag-chi {{ background: rgba(56,189,248,0.22); color: #38bdf8; }}
.btag-hk {{ background: rgba(124,58,237,0.15); color: #7c3aed; }}
body.dark .btag-hk {{ background: rgba(167,139,250,0.22); color: #c4b5fd; }}
.btag-us {{ background: rgba(29,78,216,0.15); color: #1d4ed8; }}
body.dark .btag-us {{ background: rgba(96,165,250,0.22); color: #93c5fd; }}

.name-wrap {{ display: inline-flex; align-items: center; gap: 5px; }}
.stock-link {{ color: var(--ink); text-decoration: none; font-weight: 700; font-size: 13.5px; }}
.stock-link:hover {{ color: var(--brand); text-decoration: underline; }}
.ah-mini {{
  font-size: 10px; font-weight: 800; padding: 1px 5px; border-radius: 4px;
  background: var(--brand-soft); color: var(--brand); text-decoration: none;
}}
.ah-mini:hover {{ background: var(--brand); color: #fff; }}

.ind-pill {{
  display: inline-block; max-width: 120px; overflow: hidden; text-overflow: ellipsis;
  font-size: 12px; color: var(--ink-2); padding: 2px 7px; border-radius: 6px;
  background: var(--surface-alt); border: 1px solid var(--line);
}}
body.dark .ind-pill {{ background: #1a2234; }}

.score-val {{ font-size: 14px; font-weight: 800; }}
.r-badge {{
  display: inline-flex; align-items: center; justify-content: center;
  padding: 2px 8px; border-radius: 6px; font-size: 11.5px; font-weight: 700; white-space: nowrap;
}}
.up {{ color: var(--up); font-weight: 700; }}
.down {{ color: var(--down); font-weight: 700; }}
.flat {{ color: var(--muted); }}
.trend-tag {{ font-size: 12px; font-weight: 600; }}
.buy-cell {{ font-size: 12px; color: var(--ink-2); }}
.strat-cell {{ max-width: 155px; overflow: hidden; text-overflow: ellipsis; font-size: 12.5px; font-weight: 600; color: var(--ink-2); }}
.warn-dot {{ display: inline-block; margin-left: 3px; font-size: 11px; }}
.open-mini {{
  display: inline-block; padding: 3px 9px; border-radius: 6px; font-size: 12px; font-weight: 700;
  background: var(--brand-soft); color: var(--brand); text-decoration: none;
}}
.open-mini:hover {{ background: var(--brand); color: #fff; }}

/* Excel 浮动筛选弹窗 */
.xl-pop {{
  display: none; position: fixed; z-index: 300; width: 266px;
  background: var(--surface); border: 1px solid var(--line); border-radius: 12px;
  box-shadow: var(--pop-shadow); padding: 10px; color: var(--ink);
}}
.xl-pop.open {{ display: block; }}
.xl-head {{
  display: flex; justify-content: space-between; align-items: center;
  padding-bottom: 7px; margin-bottom: 7px; border-bottom: 1px solid var(--line-soft);
  font-weight: 800; font-size: 12.5px;
}}
.xl-sort-row {{ display: grid; grid-template-columns: 1fr 1fr; gap: 6px; margin-bottom: 8px; }}
.xl-btn {{
  border: 1px solid var(--line); background: var(--surface-alt); color: var(--ink-2);
  padding: 5px 8px; border-radius: 7px; font-size: 12px; font-weight: 600; cursor: pointer;
}}
.xl-btn:hover {{ border-color: var(--brand); color: var(--brand); }}
.xl-btn.primary {{ background: var(--brand); color: #fff; border-color: var(--brand); }}
.xl-search {{
  width: 100%; padding: 6px 9px; border-radius: 7px; border: 1px solid var(--line);
  background: var(--surface-alt); color: var(--ink); font-size: 12.5px; outline: none; margin-bottom: 6px;
}}
.xl-search:focus {{ border-color: var(--brand); background: var(--surface); }}
.xl-tools {{ display: flex; gap: 10px; font-size: 11.5px; margin-bottom: 6px; }}
.xl-link {{ border: none; background: transparent; color: var(--brand); cursor: pointer; padding: 0; font-weight: 600; }}
.xl-list {{
  max-height: 210px; overflow-y: auto; border: 1px solid var(--line-soft);
  border-radius: 8px; padding: 4px; background: var(--surface-alt);
}}
.xl-item {{
  display: flex; align-items: center; justify-content: space-between; gap: 6px;
  padding: 4px 6px; border-radius: 5px; font-size: 12px; cursor: pointer;
}}
.xl-item:hover {{ background: var(--surface-hover); }}
.xl-item label {{ display: flex; align-items: center; gap: 6px; cursor: pointer; flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
.xl-num-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 6px; margin: 6px 0 8px; }}
.xl-num-inp {{
  width: 100%; padding: 6px 8px; border-radius: 7px; border: 1px solid var(--line);
  background: var(--surface-alt); color: var(--ink); font-size: 12.5px; outline: none;
}}
.xl-num-inp:focus {{ border-color: var(--brand); }}
.xl-presets {{ display: flex; flex-wrap: wrap; gap: 5px; margin-bottom: 8px; }}
.xl-chip {{
  border: 1px solid var(--line); background: var(--surface-alt); color: var(--ink-2);
  padding: 3px 8px; border-radius: 999px; font-size: 11.5px; font-weight: 600; cursor: pointer;
}}
.xl-chip:hover {{ border-color: var(--brand); color: var(--brand); background: var(--brand-soft); }}
.xl-foot {{
  display: flex; justify-content: space-between; align-items: center; gap: 6px;
  padding-top: 8px; margin-top: 8px; border-top: 1px solid var(--line-soft);
}}

/* 卡片与专题 */
.stock-grid, .cmp-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }}
.stock-card, .cmp-card {{
  display: flex; flex-direction: column; text-decoration: none; color: inherit;
  background: var(--surface); border: 1px solid var(--line); border-radius: 12px;
  padding: 15px 17px; gap: 10px; box-shadow: var(--shadow); transition: border-color .12s, transform .12s;
}}
.stock-card:hover, .cmp-card:hover {{ border-color: var(--brand); transform: translateY(-1px); }}
.badge {{ display: inline-flex; padding: 2px 8px; border-radius: 999px; font-size: 11.5px; font-weight: 700; }}
.badge-blue {{ background: var(--brand-soft); color: var(--brand); }}
.badge-purple {{ background: rgba(124,58,237,0.12); color: #7c3aed; }}
.cmp-title {{ font-size: 15px; font-weight: 800; color: var(--ink); }}
.cmp-cta {{ font-size: 12.5px; font-weight: 700; color: var(--brand); }}
.panel {{ background: var(--surface); border: 1px solid var(--line); border-radius: 12px; padding: 18px 20px; box-shadow: var(--shadow); }}
.empty-box {{ padding: 42px; text-align: center; color: var(--muted); }}
.footer {{
  margin: 12px 0 32px; padding: 11px 16px; background: var(--surface); border: 1px solid var(--line);
  border-radius: 10px; font-size: 12px; color: var(--muted); line-height: 1.7;
}}
@media (max-width: 1024px) {{ .stock-grid, .cmp-grid {{ grid-template-columns: repeat(2, 1fr); }} }}
@media (max-width: 680px) {{ .stock-grid, .cmp-grid {{ grid-template-columns: 1fr; }} .search-input {{ width: 100%; }} }}
</style>
</head>
<body>

<nav class="top-nav">
  <div class="wrap top-nav-in">
    <div class="brand">
      <span class="brand-mark">A</span>
      AlphaScope 投研看盘
      <span class="muted" style="font-size:12px;font-weight:500;">· {len(stocks)} 只 · 均分 {avg_score:.1f}</span>
    </div>
    <div class="nav-right">
      <div class="seg-group" id="nav-view-tabs" title="切换列表或卡片视图（自动记忆偏好）">
        <button class="seg-btn active" data-view="table">📋 列表视图</button>
        <button class="seg-btn" data-view="cards">🃏 卡片视图</button>
      </div>
      <button id="theme-toggle" class="theme-btn" type="button">🌙 同花顺深黑</button>
      <span class="nav-meta num">更新：{_esc(updated_at)}</span>
    </div>
  </div>
</nav>

<main class="wrap">
  <div class="header-strip">
    <div class="portal-tabs" role="tablist">
      <button class="ptab active" data-ptab="stocks">📊 自选股列表（{len(stocks)}）</button>
      <button class="ptab" data-ptab="compare">⚖️ A+H / 对比专题（{len(comparisons)}）</button>
      <button class="ptab" data-ptab="quad">🗺️ 质量×估值四象限</button>
    </div>
    <div class="kpi-pills" id="rating-pills">
      <button class="kpi-pill active" data-rating="ALL">全部 <span class="num">{len(stocks)}</span></button>
      <button class="kpi-pill" data-rating="BUY"><span class="dot" style="background:#16a34a;"></span>买入 <span class="num">{buy_cnt}</span></button>
      <button class="kpi-pill" data-rating="逢低关注"><span class="dot" style="background:#2563eb;"></span>关注 <span class="num">{watch_cnt}</span></button>
      <button class="kpi-pill" data-rating="中性观望"><span class="dot" style="background:#d97706;"></span>观望 <span class="num">{hold_cnt}</span></button>
      <button class="kpi-pill" data-rating="SELL"><span class="dot" style="background:#dc2626;"></span>减持 <span class="num">{sell_cnt}</span></button>
    </div>
  </div>

  <!-- 面板 1：同花顺风格自选股列表 + Excel 级筛选系统 -->
  <div id="pp-stocks" class="ppanel active">
    <div class="filter-dock">
      <!-- 行 1：市场主切换 + 下方 A股细分板块按钮（沪深主板 / 科创板 / 创业板） -->
      <div class="dock-row">
        <div class="market-stack">
          <div class="dock-group">
            <div class="seg-group" id="mkt-tabs">
              <button class="seg-btn active" data-mkt="ALL">全部 <span class="num">({len(stocks)})</span></button>
              <button class="seg-btn" data-mkt="A">A股 <span class="num">({a_cnt})</span></button>
              <button class="seg-btn" data-mkt="HK">港股 <span class="num">({hk_cnt})</span></button>
              <button class="seg-btn" data-mkt="US">美股 <span class="num">({us_cnt})</span></button>
            </div>
            <button id="ah-only-btn" class="ah-only-btn" type="button" title="仅显示含 A+H 跨市场联动的标的">⚖️ 仅看 A+H ({ah_cnt})</button>
          </div>
          <div id="aboard-bar" class="aboard-bar">
            <span class="aboard-label">└ A股板块：</span>
            <button class="sub-btn active" data-aboard="ALL">全部A股 <span class="num">({a_cnt})</span></button>
            <button class="sub-btn" data-aboard="main">沪深主板 <span class="num">({a_main_cnt})</span></button>
            <button class="sub-btn" data-aboard="star">科创板 <span class="num">({a_star_cnt})</span></button>
            <button class="sub-btn" data-aboard="chinext">创业板 <span class="num">({a_chi_cnt})</span></button>
            {bse_btn}
          </div>
        </div>

        <!-- 右侧：打分区间筛选 + 快捷排序 -->
        <div class="dock-group">
          <div class="score-filter-box">
            <span style="font-size:12px;font-weight:700;color:var(--muted);">打分筛选：</span>
            <input id="score-min" class="score-inp num" type="number" min="0" max="100" step="1" placeholder="最低" />
            <span class="muted">~</span>
            <input id="score-max" class="score-inp num" type="number" min="0" max="100" step="1" placeholder="最高" />
            <button class="spreset active" data-smin="" data-smax="">不限</button>
            <button class="spreset" data-smin="70" data-smax="">≥70</button>
            <button class="spreset" data-smin="60" data-smax="70">60~70</button>
            <button class="spreset" data-smin="50" data-smax="60">50~60</button>
            <button class="spreset" data-smin="" data-smax="50">&lt;50</button>
          </div>
        </div>
      </div>

      <!-- 行 2：全局搜索 + 快捷排序 + 显示计数 + 列表/卡片切换 -->
      <div class="dock-row">
        <div class="dock-group">
          <input id="search-box" class="search-input" type="search" placeholder="🔍 搜索 股名 / 代码 / 领域 / 策略..." />
          <select id="preset-sort" class="sel-ctrl">
            <option value="overall_score:desc">排序：综合评分 从高到低 ↓</option>
            <option value="overall_score:asc">排序：综合评分 从低到高 ↑</option>
            <option value="watchlist_order:asc">排序：同花顺自选原顺序 ↑</option>
            <option value="change_pct:desc">排序：今日涨幅 ↓</option>
            <option value="upside_pct:desc">排序：估值空间 ↓</option>
            <option value="dividend_yield_pct:desc">排序：股息率 ↓</option>
            <option value="roe_pct:desc">排序：ROE ↓</option>
            <option value="pe_ttm:asc">排序：低 PE-TTM ↑</option>
          </select>
        </div>
        <div class="dock-group">
          <span id="count-hint" class="muted num" style="font-size:12px;">显示 {len(stocks)} 只 · 表头点文字排序 / 点 ▾ 像 Excel 筛选</span>
          <div class="seg-group" id="view-tabs">
            <button class="seg-btn active" data-view="table">📋 列表</button>
            <button class="seg-btn" data-view="cards">🃏 卡片</button>
          </div>
        </div>
      </div>

      <!-- 行 3：已启用筛选条件汇总条（有筛选时自动展开） -->
      <div id="active-chips" class="active-chips"></div>
    </div>

    <!-- 同花顺风格高密度表格（带 Excel 列头下拉漏斗筛选） -->
    <div id="table-view" class="table-shell">
      <div class="table-scroll">
        <table class="ths-table">
          <thead>
            <tr>
              <th class="center sticky-c1" data-col="watchlist_order"><span class="th-in"><span class="th-sort" data-col="watchlist_order" title="按自选顺序">#</span></span></th>
              <th class="left sticky-c2" data-col="symbol"><span class="th-in"><span class="th-sort" data-col="symbol">代码</span><button class="xf-btn" data-fcol="board" data-ftype="cat" title="按板块筛选">▾</button></span></th>
              <th class="left sticky-c3" data-col="name"><span class="th-in"><span class="th-sort" data-col="name">名称</span><button class="xf-btn" data-fcol="name" data-ftype="cat" title="Excel 搜索勾选股票">▾</button></span></th>
              <th class="left" data-col="industry"><span class="th-in"><span class="th-sort" data-col="industry">领域</span><button class="xf-btn" data-fcol="industry" data-ftype="cat" title="Excel 搜索多选领域">▾</button></span></th>
              <th data-col="price"><span class="th-in"><span class="th-sort" data-col="price">现价</span><button class="xf-btn" data-fcol="price" data-ftype="num" title="按现价区间筛选">▾</button></span></th>
              <th data-col="change_pct"><span class="th-in"><span class="th-sort" data-col="change_pct">涨幅</span><button class="xf-btn" data-fcol="change_pct" data-ftype="num" title="按涨跌幅筛选">▾</button></span></th>
              <th class="sort-active" data-col="overall_score"><span class="th-in"><span class="th-sort" data-col="overall_score">综合分<span class="sort-arrow">▼</span></span><button class="xf-btn" data-fcol="overall_score" data-ftype="num" title="按综合打分筛选">▾</button></span></th>
              <th class="center" data-col="rating"><span class="th-in"><span class="th-sort" data-col="rating">评级</span><button class="xf-btn" data-fcol="rating" data-ftype="cat" title="多选评级">▾</button></span></th>
              <th data-col="pe_ttm"><span class="th-in"><span class="th-sort" data-col="pe_ttm">PE-TTM</span><button class="xf-btn" data-fcol="pe_ttm" data-ftype="num" title="按 PE 区间筛选">▾</button></span></th>
              <th data-col="dividend_yield_pct"><span class="th-in"><span class="th-sort" data-col="dividend_yield_pct">股息率</span><button class="xf-btn" data-fcol="dividend_yield_pct" data-ftype="num" title="按股息率筛选">▾</button></span></th>
              <th data-col="upside_pct"><span class="th-in"><span class="th-sort" data-col="upside_pct">估值空间</span><button class="xf-btn" data-fcol="upside_pct" data-ftype="num" title="按估值空间筛选">▾</button></span></th>
              <th data-col="roe_pct"><span class="th-in"><span class="th-sort" data-col="roe_pct">ROE</span><button class="xf-btn" data-fcol="roe_pct" data-ftype="num" title="按 ROE 筛选">▾</button></span></th>
              <th data-col="profit_yoy_pct"><span class="th-in"><span class="th-sort" data-col="profit_yoy_pct">净利同比</span><button class="xf-btn" data-fcol="profit_yoy_pct" data-ftype="num" title="按净利增速筛选">▾</button></span></th>
              <th class="center" data-col="trend_status"><span class="th-in"><span class="th-sort" data-col="trend_status">趋势</span><button class="xf-btn" data-fcol="trend_status" data-ftype="cat" title="多选技术趋势">▾</button></span></th>
              <th class="left">理想买区</th>
              <th class="left" data-col="action_label"><span class="th-in"><span class="th-sort" data-col="action_label">操作策略</span><button class="xf-btn" data-fcol="action_label" data-ftype="cat" title="多选操作策略">▾</button></span></th>
              <th class="center">研报</th>
            </tr>
          </thead>
          <tbody id="ths-tbody"></tbody>
        </table>
      </div>
    </div>

    <!-- 备选卡片视图 -->
    <div id="card-view" class="stock-grid" style="display:none;"></div>
  </div>

  <!-- 面板 2：跨市场对比专题 -->
  <div id="pp-compare" class="ppanel">
    <div class="cmp-grid">{cmp_rows}</div>
  </div>

  <!-- 面板 3：全景四象限图 -->
  <div id="pp-quad" class="ppanel">
    <div class="panel">
      <div style="display:flex;justify-content:space-between;align-items:baseline;margin-bottom:10px;flex-wrap:wrap;gap:8px;">
        <strong style="font-size:15px;">基本面质量 × 估值性价比全景矩阵</strong>
        <span class="muted" style="font-size:12px;">右上角 = 质优价廉“黄金击球区” ｜ 点击气泡直达个股研报</span>
      </div>
      <div id="portal-quad" style="width:100%;height:460px;"></div>
    </div>
  </div>

  <footer class="footer">
    <strong>操作提示：</strong>点击任意表头 <strong>▾</strong> 可打开 <strong>Excel 风格搜索多选/数值区间筛选</strong>；带有 <strong style="color:var(--brand);">A+H</strong> 徽标的个股，打开研报后内部已直接内嵌「⚖️ 跨市场 A+H 对比」分栏（点击 A+H 徽标可直达该分栏）。🔥=短线乖离 BIAS20≥15%（防追高），⚠️=≥3项财务排雷提示。数据仅供投研参考，不构成投资建议。
  </footer>
</main>

<!-- 全局唯一 Excel 风格列头下拉筛选弹窗 -->
<div id="xl-pop" class="xl-pop" role="dialog" aria-label="列筛选器"></div>

<script>
const STOCKS = {json.dumps(stocks, ensure_ascii=False)};

const COL_META = {{
  board: {{ label: '板块', type: 'cat', sortKey: 'symbol' }},
  name: {{ label: '名称', type: 'cat', sortKey: 'name' }},
  industry: {{ label: '领域', type: 'cat', sortKey: 'industry' }},
  rating: {{ label: '评级', type: 'cat', sortKey: 'rating' }},
  trend_status: {{ label: '趋势', type: 'cat', sortKey: 'trend_status' }},
  action_label: {{ label: '操作策略', type: 'cat', sortKey: 'action_label' }},
  price: {{ label: '现价', type: 'num', presets: [['≤20', '', 20], ['20~100', 20, 100], ['≥100', 100, '']] }},
  change_pct: {{ label: '涨幅(%)', type: 'num', presets: [['今日上涨 >0', 0.001, ''], ['涨幅≥2%', 2, ''], ['今日下跌 <0', '', -0.001]] }},
  overall_score: {{ label: '综合分', type: 'num', presets: [['≥70 精选', 70, ''], ['≥60 关注+', 60, ''], ['50~60', 50, 60], ['<50 弱势', '', 50]] }},
  pe_ttm: {{ label: 'PE-TTM', type: 'num', presets: [['0~15 低估', 0.01, 15], ['0~30 合理', 0.01, 30], ['>50 高估', 50, '']] }},
  dividend_yield_pct: {{ label: '股息率(%)', type: 'num', presets: [['≥4% 高息', 4, ''], ['≥2% 稳健', 2, ''], ['<1%', '', 1]] }},
  upside_pct: {{ label: '估值空间(%)', type: 'num', presets: [['≥20% 低估', 20, ''], ['>0% 有空间', 0, ''], ['<0% 溢价', '', 0]] }},
  roe_pct: {{ label: 'ROE(%)', type: 'num', presets: [['≥15% 优质', 15, ''], ['≥10% 达标', 10, ''], ['<5% 偏弱', '', 5]] }},
  profit_yoy_pct: {{ label: '净利同比(%)', type: 'num', presets: [['≥30% 高增', 30, ''], ['>0% 正增长', 0, ''], ['<0% 下滑', '', 0]] }}
}};

let activeMarket = 'ALL';
let activeABoard = 'ALL';
let activeRating = 'ALL';
let activeAHOnly = false;
let activeView = 'table';
let sortCol = 'overall_score';
let sortDir = 'desc';
let quadRendered = false;

// Excel 风格列级筛选器状态：
// colFilters[col] = {{ type:'cat', selected: Set(...) }} 或 {{ type:'num', min: number|null, max: number|null, noNeg: boolean }}
const colFilters = {{}};
let openPopCol = null;

const ratingBadgeStyle = {{
  '强烈推荐': 'background:rgba(16,185,129,0.16);color:#059669;',
  '建议买入': 'background:rgba(22,163,74,0.15);color:#15803d;',
  '逢低关注': 'background:rgba(37,99,235,0.14);color:#2563eb;',
  '中性观望': 'background:rgba(217,119,6,0.15);color:#d97706;',
  '谨慎减持': 'background:rgba(234,88,12,0.15);color:#ea580c;',
  '回避':     'background:rgba(220,38,38,0.15);color:#dc2626;'
}};
const ratingDarkStyle = {{
  '强烈推荐': 'background:rgba(16,185,129,0.22);color:#34d399;',
  '建议买入': 'background:rgba(34,197,94,0.20);color:#4ade80;',
  '逢低关注': 'background:rgba(59,130,246,0.22);color:#60a5fa;',
  '中性观望': 'background:rgba(245,158,11,0.20);color:#fbbf24;',
  '谨慎减持': 'background:rgba(249,115,22,0.22);color:#fb923c;',
  '回避':     'background:rgba(239,68,68,0.22);color:#f87171;'
}};
const ratingRank = {{'强烈推荐':6,'建议买入':5,'逢低关注':4,'中性观望':3,'谨慎减持':2,'回避':1}};

function esc(str) {{
  return String(str ?? '').replace(/[&<>"']/g, m => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[m]));
}}

function fmt(v, suf='', d=1, signed=false) {{
  if (v === null || v === undefined || Number.isNaN(Number(v))) return '—';
  const n = Number(v);
  return (signed && n > 0 ? '+' : '') + n.toFixed(d) + suf;
}}

function matchRating(r) {{
  if (activeRating === 'ALL') return true;
  if (activeRating === 'BUY') return r === '强烈推荐' || r === '建议买入';
  if (activeRating === 'SELL') return r === '谨慎减持' || r === '回避';
  return r === activeRating;
}}

function parseNumInput(val) {{
  const s = String(val ?? '').trim();
  if (!s) return null;
  const n = Number(s);
  return Number.isNaN(n) ? null : n;
}}

function passesColFilters(s, skipCol = null) {{
  for (const [col, flt] of Object.entries(colFilters)) {{
    if (col === skipCol || !flt) continue;
    if (flt.type === 'cat') {{
      const val = String(s[col] || '—');
      if (!flt.selected.has(val)) return false;
    }} else if (flt.type === 'num') {{
      const raw = s[col];
      if (raw === null || raw === undefined || Number.isNaN(Number(raw))) return false;
      const n = Number(raw);
      if (flt.noNeg && n <= 0) return false;
      if (flt.min !== null && n < flt.min) return false;
      if (flt.max !== null && n > flt.max) return false;
    }}
  }}
  return true;
}}

function getFilteredSorted(skipCol = null) {{
  const q = (document.getElementById('search-box').value || '').trim().toLowerCase();
  const sMin = parseNumInput(document.getElementById('score-min').value);
  const sMax = parseNumInput(document.getElementById('score-max').value);

  let list = STOCKS.filter(s => {{
    if (activeMarket !== 'ALL' && s.market !== activeMarket) return false;
    if (activeMarket === 'A' && activeABoard !== 'ALL' && s.a_board !== activeABoard) return false;
    if (activeAHOnly && !s.has_cross) return false;
    if (!matchRating(s.rating)) return false;
    if (sMin !== null && Number(s.overall_score) < sMin) return false;
    if (sMax !== null && Number(s.overall_score) > sMax) return false;
    if (!passesColFilters(s, skipCol)) return false;
    if (!q) return true;
    return (s.name + ' ' + s.symbol + ' ' + s.industry + ' ' + s.rating + ' ' + s.action_label + ' ' + s.trend_status + ' ' + s.board).toLowerCase().includes(q);
  }});

  list.sort((a, b) => {{
    let va = a[sortCol], vb = b[sortCol];
    if (sortCol === 'rating') {{ va = ratingRank[va] || 0; vb = ratingRank[vb] || 0; }}
    if (typeof va === 'string' || typeof vb === 'string') {{
      const cmp = String(va || '').localeCompare(String(vb || ''), 'zh-CN');
      return sortDir === 'asc' ? cmp : -cmp;
    }}
    const na = (va === null || va === undefined || Number.isNaN(Number(va))) ? (sortDir === 'asc' ? 1e12 : -1e12) : Number(va);
    const nb = (vb === null || vb === undefined || Number.isNaN(Number(vb))) ? (sortDir === 'asc' ? 1e12 : -1e12) : Number(vb);
    if (sortCol === 'pe_ttm') {{
      const pa = na <= 0 ? (sortDir === 'asc' ? 1e11 : -1e11) : na;
      const pb = nb <= 0 ? (sortDir === 'asc' ? 1e11 : -1e11) : nb;
      return sortDir === 'asc' ? pa - pb : pb - pa;
    }}
    return sortDir === 'asc' ? na - nb : nb - na;
  }});
  return list;
}}

function syncMarketUI() {{
  document.querySelectorAll('#mkt-tabs .seg-btn').forEach(b => b.classList.toggle('active', b.dataset.mkt === activeMarket));
  const abBar = document.getElementById('aboard-bar');
  abBar.classList.toggle('dimmed', activeMarket === 'HK' || activeMarket === 'US');
  document.querySelectorAll('#aboard-bar .sub-btn').forEach(b => {{
    const isAct = (activeMarket === 'A' && b.dataset.aboard === activeABoard) || (activeMarket === 'ALL' && b.dataset.aboard === 'ALL');
    b.classList.toggle('active', isAct);
  }});
}}

function updateHeaderIndicators() {{
  document.querySelectorAll('table.ths-table thead th').forEach(th => {{
    const col = th.dataset.col;
    const sortEl = th.querySelector('.th-sort');
    if (sortEl) {{
      const oldArrow = sortEl.querySelector('.sort-arrow');
      if (oldArrow) oldArrow.remove();
      if (col && col === sortCol) {{
        th.classList.add('sort-active');
        const sp = document.createElement('span');
        sp.className = 'sort-arrow';
        sp.textContent = sortDir === 'asc' ? '▲' : '▼';
        sortEl.appendChild(sp);
      }} else {{
        th.classList.remove('sort-active');
      }}
    }}
  }});
  document.querySelectorAll('.xf-btn').forEach(btn => {{
    const fc = btn.dataset.fcol;
    btn.classList.toggle('filtered', Boolean(colFilters[fc]));
  }});
}}

function renderActiveChips() {{
  const box = document.getElementById('active-chips');
  const chips = [];
  const boardNames = {{ main: '沪深主板', star: '科创板', chinext: '创业板', bse: '北交所' }};
  if (activeMarket !== 'ALL') {{
    const mLabel = activeMarket === 'A' ? (activeABoard === 'ALL' ? 'A股' : 'A股·' + boardNames[activeABoard]) : (activeMarket + '股');
    chips.push({{ text: '市场: ' + mLabel, clear: () => {{ activeMarket = 'ALL'; activeABoard = 'ALL'; syncMarketUI(); }} }});
  }}
  if (activeAHOnly) chips.push({{ text: '仅 A+H 标的', clear: () => {{ activeAHOnly = false; document.getElementById('ah-only-btn').classList.remove('active'); }} }});
  if (activeRating !== 'ALL') {{
    const rMap = {{ BUY: '建议买入', SELL: '谨慎减持' }};
    chips.push({{ text: '评级: ' + (rMap[activeRating] || activeRating), clear: () => {{ activeRating = 'ALL'; document.querySelectorAll('#rating-pills .kpi-pill').forEach(b => b.classList.toggle('active', b.dataset.rating === 'ALL')); }} }});
  }}
  const sMin = parseNumInput(document.getElementById('score-min').value);
  const sMax = parseNumInput(document.getElementById('score-max').value);
  if (sMin !== null || sMax !== null) {{
    const txt = (sMin !== null && sMax !== null) ? `${{sMin}} ~ ${{sMax}}` : (sMin !== null ? `≥ ${{sMin}}` : `≤ ${{sMax}}`);
    chips.push({{ text: '打分: ' + txt, clear: () => {{ setScoreRange('', ''); }} }});
  }}
  const q = (document.getElementById('search-box').value || '').trim();
  if (q) chips.push({{ text: '搜索: ' + q, clear: () => {{ document.getElementById('search-box').value = ''; }} }});

  for (const [col, flt] of Object.entries(colFilters)) {{
    if (!flt) continue;
    const meta = COL_META[col] || {{ label: col }};
    if (flt.type === 'cat') {{
      const vals = Array.from(flt.selected);
      const desc = vals.length <= 2 ? vals.join('、') : `已选 ${{vals.length}} 项`;
      chips.push({{ text: `${{meta.label}}: ${{desc}}`, clear: () => {{ delete colFilters[col]; }} }});
    }} else {{
      const parts = [];
      if (flt.min !== null) parts.push('≥' + flt.min);
      if (flt.max !== null) parts.push('≤' + flt.max);
      if (flt.noNeg) parts.push('排除负值');
      chips.push({{ text: `${{meta.label}}: ${{parts.join(' 且 ')}}`, clear: () => {{ delete colFilters[col]; }} }});
    }}
  }}

  if (!chips.length) {{
    box.classList.remove('show');
    box.innerHTML = '';
    return;
  }}
  box.classList.add('show');
  box.innerHTML = '<span class="muted" style="font-size:11.5px;font-weight:700;">已筛选：</span>';
  chips.forEach(c => {{
    const sp = document.createElement('span');
    sp.className = 'fchip';
    sp.innerHTML = `${{esc(c.text)}} <button type="button" title="移除">×</button>`;
    sp.querySelector('button').addEventListener('click', () => {{ c.clear(); renderAll(); }});
    box.appendChild(sp);
  }});
  const clr = document.createElement('button');
  clr.className = 'clear-all-btn';
  clr.type = 'button';
  clr.textContent = '清空全部筛选';
  clr.addEventListener('click', resetAllFilters);
  box.appendChild(clr);
}}

function resetAllFilters() {{
  activeMarket = 'ALL';
  activeABoard = 'ALL';
  activeRating = 'ALL';
  activeAHOnly = false;
  document.getElementById('ah-only-btn').classList.remove('active');
  document.getElementById('search-box').value = '';
  setScoreRange('', '', false);
  document.querySelectorAll('#rating-pills .kpi-pill').forEach(b => b.classList.toggle('active', b.dataset.rating === 'ALL'));
  Object.keys(colFilters).forEach(k => delete colFilters[k]);
  syncMarketUI();
  renderAll();
}}

function renderAll() {{
  const list = getFilteredSorted();
  const isDark = document.body.classList.contains('dark');
  const rStyles = isDark ? ratingDarkStyle : ratingBadgeStyle;
  document.getElementById('count-hint').textContent = `显示 ${{list.length}} / ${{STOCKS.length}} 只 · 点击表头排序，点 ▾ 按 Excel 筛选`;

  const tbody = document.getElementById('ths-tbody');
  if (!list.length) {{
    tbody.innerHTML = '<tr><td colspan="17" class="empty-box">未匹配到标的，可点击上方“清空全部筛选”恢复。</td></tr>';
  }} else {{
    tbody.innerHTML = list.map((s, idx) => {{
      const chg = Number(s.change_pct || 0);
      const chgCls = chg > 0 ? 'up' : (chg < 0 ? 'down' : 'flat');
      const curPrefix = s.currency === 'HKD' ? 'HK$' : (s.currency === 'USD' ? '$' : '');
      const bCls = s.board === '科' ? 'btag btag-star'
        : (s.board === '创' ? 'btag btag-chi'
        : (s.market === 'HK' ? 'btag btag-hk'
        : (s.market === 'US' ? 'btag btag-us' : 'btag')));
      const rSt = rStyles[s.rating] || '';
      const upVal = s.upside_pct;
      const upCls = upVal === null || upVal === undefined ? 'flat' : (upVal >= 15 ? 'up' : (upVal < -10 ? 'down' : ''));
      const profVal = s.profit_yoy_pct;
      const profCls = profVal === null || profVal === undefined ? 'flat' : (profVal > 0 ? 'up' : (profVal < 0 ? 'down' : ''));
      const trendCls = s.trend_status === '多头排列' ? 'up' : (s.trend_status === '空头排列' ? 'down' : 'muted');
      const scoreColor = s.overall_score >= 67 ? (isDark ? '#4ade80' : '#15803d')
        : (s.overall_score >= 56 ? (isDark ? '#60a5fa' : '#2563eb')
        : (s.overall_score >= 45 ? (isDark ? '#fbbf24' : '#b45309') : (isDark ? '#f87171' : '#dc2626')));
      const hotWarn = (s.bias20_pct !== null && s.bias20_pct >= 15)
        ? `<span class="warn-dot" title="短线乖离偏高 BIAS20=${{fmt(s.bias20_pct,'%',1,true)}}，防追高">🔥</span>` : '';
      const rfWarn = (s.red_flags_cnt >= 3)
        ? `<span class="warn-dot" title="触发 ${{s.red_flags_cnt}} 项财务排雷提示">⚠️</span>` : '';
      const ahTag = s.cross_href
        ? `<a class="ah-mini" href="${{esc(s.cross_href)}}" onclick="event.stopPropagation()" title="直达个股研报内置『跨市场 A+H 对比』分栏">A+H</a>` : '';
      const rowNum = sortCol === 'watchlist_order' && s.watchlist_order < 999 ? s.watchlist_order : (idx + 1);

      return `<tr onclick="window.location.href='${{esc(s.report_href)}}'">
        <td class="center num muted sticky-c1">${{rowNum}}</td>
        <td class="left sticky-c2"><span class="code-cell num"><span class="${{bCls}}">${{esc(s.board)}}</span>${{esc(s.symbol)}}</span></td>
        <td class="left sticky-c3"><span class="name-wrap"><a class="stock-link" href="${{esc(s.report_href)}}" onclick="event.stopPropagation()">${{esc(s.name)}}</a>${{ahTag}}</span></td>
        <td class="left"><span class="ind-pill" title="${{esc(s.industry)}}">${{esc(s.industry)}}</span></td>
        <td class="num ${{chgCls}}">${{curPrefix}}${{Number(s.price).toFixed(2)}}</td>
        <td class="num ${{chgCls}}">${{fmt(s.change_pct, '%', 2, true)}}</td>
        <td class="num score-val" style="color:${{scoreColor}};">${{Number(s.overall_score).toFixed(1)}}</td>
        <td class="center"><span class="r-badge" style="${{rSt}}">${{esc(s.rating)}}</span></td>
        <td class="num">${{fmt(s.pe_ttm, 'x', 1)}}</td>
        <td class="num">${{fmt(s.dividend_yield_pct, '%', 2)}}</td>
        <td class="num ${{upCls}}">${{fmt(s.upside_pct, '%', 1, true)}}</td>
        <td class="num">${{fmt(s.roe_pct, '%', 1)}}</td>
        <td class="num ${{profCls}}">${{fmt(s.profit_yoy_pct, '%', 1, true)}}</td>
        <td class="center trend-tag ${{trendCls}}">${{esc(s.trend_status || '—')}}</td>
        <td class="left num buy-cell">${{esc(s.ideal_buy_zone || '—')}}</td>
        <td class="left strat-cell" title="${{esc(s.action_label)}}">${{esc(s.action_label || '—')}}${{hotWarn}}${{rfWarn}}</td>
        <td class="center"><a class="open-mini" href="${{esc(s.report_href)}}" onclick="event.stopPropagation()">详情</a></td>
      </tr>`;
    }}).join('');
  }}

  if (activeView === 'cards') {{
    const cardEl = document.getElementById('card-view');
    cardEl.innerHTML = list.map(s => {{
      const chg = Number(s.change_pct || 0);
      const chgCls = chg > 0 ? 'up' : (chg < 0 ? 'down' : 'flat');
      const curPrefix = s.currency === 'HKD' ? 'HK$' : (s.currency === 'USD' ? '$' : '');
      const bCls = s.board === '科' ? 'btag btag-star'
        : (s.board === '创' ? 'btag btag-chi'
        : (s.market === 'HK' ? 'btag btag-hk'
        : (s.market === 'US' ? 'btag btag-us' : 'btag')));
      const rSt = rStyles[s.rating] || '';
      const scoreColor = s.overall_score >= 67 ? (isDark ? '#4ade80' : '#15803d')
        : (s.overall_score >= 56 ? (isDark ? '#60a5fa' : '#2563eb')
        : (s.overall_score >= 45 ? (isDark ? '#fbbf24' : '#b45309') : (isDark ? '#f87171' : '#dc2626')));
      const upVal = s.upside_pct;
      const upCls = upVal === null || upVal === undefined ? 'flat' : (upVal >= 15 ? 'up' : (upVal < -10 ? 'down' : ''));
      const profVal = s.profit_yoy_pct;
      const profCls = profVal === null || profVal === undefined ? 'flat' : (profVal > 0 ? 'up' : (profVal < 0 ? 'down' : ''));
      const ahTag = s.cross_href
        ? `<a class="ah-mini" href="${{esc(s.cross_href)}}" onclick="event.stopPropagation()" title="直达跨市场 A+H 对比">A+H</a>` : '';
      const hotWarn = (s.bias20_pct !== null && s.bias20_pct >= 15)
        ? `<span class="warn-dot" title="短线乖离偏高 BIAS20=${{fmt(s.bias20_pct,'%',1,true)}}，防追高">🔥</span>` : '';
      const rfWarn = (s.red_flags_cnt >= 3)
        ? `<span class="warn-dot" title="触发 ${{s.red_flags_cnt}} 项财务排雷提示">⚠️</span>` : '';
      return `<article class="stock-card" style="cursor:pointer;" onclick="window.location.href='${{esc(s.report_href)}}'">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;">
          <div style="min-width:0;">
            <div class="name-wrap">
              <span class="${{bCls}}">${{esc(s.board)}}</span>
              <span style="font-weight:800;font-size:15.5px;">${{esc(s.name)}}</span>
              <span class="num muted" style="font-size:12px;">${{esc(s.symbol)}}</span>
              ${{ahTag}}
            </div>
            <div style="margin-top:5px;display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
              <span class="ind-pill">${{esc(s.industry)}}</span>
              <span class="muted" style="font-size:11.5px;">${{esc(s.trend_status)}}</span>
            </div>
          </div>
          <div style="text-align:right;flex-shrink:0;">
            <div class="num" style="font-size:21px;font-weight:800;line-height:1.1;color:${{scoreColor}};">${{Number(s.overall_score).toFixed(1)}}</div>
            <span class="r-badge" style="${{rSt}}margin-top:3px;">${{esc(s.rating)}}</span>
          </div>
        </div>
        <div class="num" style="display:flex;align-items:baseline;gap:10px;">
          <span class="${{chgCls}}" style="font-size:19px;">${{curPrefix}}${{Number(s.price).toFixed(2)}}</span>
          <span class="${{chgCls}}" style="font-size:13px;">${{fmt(s.change_pct,'%',2,true)}}</span>
          <span class="muted" style="margin-left:auto;font-size:11.5px;">买区 ${{esc(s.ideal_buy_zone || '—')}}</span>
        </div>
        <div class="num" style="display:grid;grid-template-columns:repeat(3,1fr);gap:7px 8px;padding:9px 10px;border-radius:8px;background:var(--surface-alt);border:1px solid var(--line-soft);font-size:12px;">
          <div><div class="muted" style="font-size:11px;">PE-TTM</div><b>${{fmt(s.pe_ttm,'x',1)}}</b></div>
          <div><div class="muted" style="font-size:11px;">股息率</div><b>${{fmt(s.dividend_yield_pct,'%',2)}}</b></div>
          <div><div class="muted" style="font-size:11px;">估值空间</div><b class="${{upCls}}">${{fmt(s.upside_pct,'%',1,true)}}</b></div>
          <div><div class="muted" style="font-size:11px;">ROE</div><b>${{fmt(s.roe_pct,'%',1)}}</b></div>
          <div><div class="muted" style="font-size:11px;">净利同比</div><b class="${{profCls}}">${{fmt(s.profit_yoy_pct,'%',1,true)}}</b></div>
          <div><div class="muted" style="font-size:11px;">获利盘</div><b>${{fmt(s.cyq_winner_pct,'%',0)}}</b></div>
        </div>
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;font-size:12px;padding-top:7px;border-top:1px solid var(--line-soft);margin-top:auto;">
          <span class="muted" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">策略：<strong style="color:var(--ink);">${{esc(s.action_label)}}</strong>${{hotWarn}}${{rfWarn}}</span>
          <a class="open-mini" href="${{esc(s.report_href)}}" onclick="event.stopPropagation()">研报 →</a>
        </div>
      </article>`;
    }}).join('') || '<div class="empty-box" style="grid-column:1/-1;">未匹配到标的，可点击“清空全部筛选”恢复。</div>';
  }}

  updateHeaderIndicators();
  renderActiveChips();
}}

/* ================= Excel 风格列头下拉搜索/筛选弹窗 ================= */
const pop = document.getElementById('xl-pop');

function closePop() {{
  pop.classList.remove('open');
  openPopCol = null;
}}

function openExcelFilter(col, anchorBtn) {{
  if (openPopCol === col && pop.classList.contains('open')) {{
    closePop();
    return;
  }}
  openPopCol = col;
  const meta = COL_META[col] || {{ label: col, type: 'cat', sortKey: col }};
  const sortKey = meta.sortKey || col;
  const existing = colFilters[col];

  let bodyHtml = `
    <div class="xl-head">
      <span>筛选 · ${{esc(meta.label)}}</span>
      <button type="button" class="xl-link" id="xl-close" style="color:var(--muted);font-size:15px;">×</button>
    </div>
    <div class="xl-sort-row">
      <button type="button" class="xl-btn" id="xl-sort-asc">↑ 升序排列</button>
      <button type="button" class="xl-btn" id="xl-sort-desc">↓ 降序排列</button>
    </div>`;

  if (meta.type === 'cat') {{
    // 统计当前其它条件下的可选值与频次（Excel 级联体验）
    const baseList = getFilteredSorted(col);
    const counts = new Map();
    baseList.forEach(s => {{
      const v = String(s[col] || '—');
      counts.set(v, (counts.get(v) || 0) + 1);
    }});
    const entries = Array.from(counts.entries()).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], 'zh-CN'));
    const allVals = entries.map(e => e[0]);
    const checkedSet = existing && existing.type === 'cat' ? new Set(existing.selected) : new Set(allVals);

    bodyHtml += `
      <input type="search" id="xl-search" class="xl-search" placeholder="搜索 ${{esc(meta.label)}}..." />
      <div class="xl-tools">
        <button type="button" class="xl-link" id="xl-all">全选</button>
        <button type="button" class="xl-link" id="xl-none">清空</button>
        <button type="button" class="xl-link" id="xl-inv">反选</button>
      </div>
      <div class="xl-list" id="xl-list">
        ${{entries.map(([v, cnt]) => `
          <div class="xl-item" data-val="${{esc(v)}}">
            <label><input type="checkbox" value="${{esc(v)}}" ${{checkedSet.has(v) ? 'checked' : ''}} /><span>${{esc(v)}}</span></label>
            <span class="muted num" style="font-size:11px;">(${{cnt}})</span>
          </div>`).join('')}}
      </div>
      <div class="xl-foot">
        <button type="button" class="xl-btn" id="xl-clear">清除此列</button>
        <button type="button" class="xl-btn primary" id="xl-apply">确定应用</button>
      </div>`;
    pop.innerHTML = bodyHtml;

    const searchInp = document.getElementById('xl-search');
    searchInp.addEventListener('input', () => {{
      const kw = searchInp.value.trim().toLowerCase();
      document.querySelectorAll('#xl-list .xl-item').forEach(row => {{
        row.style.display = row.dataset.val.toLowerCase().includes(kw) ? 'flex' : 'none';
      }});
    }});
    document.getElementById('xl-all').addEventListener('click', () => {{
      document.querySelectorAll('#xl-list .xl-item').forEach(r => {{ if (r.style.display !== 'none') r.querySelector('input').checked = true; }});
    }});
    document.getElementById('xl-none').addEventListener('click', () => {{
      document.querySelectorAll('#xl-list .xl-item').forEach(r => {{ if (r.style.display !== 'none') r.querySelector('input').checked = false; }});
    }});
    document.getElementById('xl-inv').addEventListener('click', () => {{
      document.querySelectorAll('#xl-list .xl-item').forEach(r => {{ if (r.style.display !== 'none') {{ const cb = r.querySelector('input'); cb.checked = !cb.checked; }} }});
    }});
    document.getElementById('xl-apply').addEventListener('click', () => {{
      const picked = new Set();
      document.querySelectorAll('#xl-list input[type="checkbox"]:checked').forEach(cb => picked.add(cb.value));
      if (picked.size === allVals.length) delete colFilters[col];
      else colFilters[col] = {{ type: 'cat', selected: picked }};
      closePop();
      renderAll();
    }});
    setTimeout(() => searchInp.focus(), 20);
  }} else {{
    const curMin = existing && existing.min !== null && existing.min !== undefined ? existing.min : '';
    const curMax = existing && existing.max !== null && existing.max !== undefined ? existing.max : '';
    const curNoNeg = existing && existing.noNeg ? 'checked' : '';
    const presetsHtml = (meta.presets || []).map(([lbl, mn, mx]) =>
      `<button type="button" class="xl-chip" data-mn="${{mn}}" data-mx="${{mx}}">${{esc(lbl)}}</button>`
    ).join('');

    bodyHtml += `
      <div class="xl-presets">${{presetsHtml}}</div>
      <div class="xl-num-grid">
        <input type="number" step="any" id="xl-min" class="xl-num-inp num" placeholder="最小值 ≥" value="${{curMin}}" />
        <input type="number" step="any" id="xl-max" class="xl-num-inp num" placeholder="最大值 ≤" value="${{curMax}}" />
      </div>
      ${{col === 'pe_ttm' ? `<label style="display:flex;align-items:center;gap:6px;font-size:12px;margin-bottom:6px;cursor:pointer;"><input type="checkbox" id="xl-noneg" ${{curNoNeg}} />排除亏损负 PE 标的</label>` : ''}}
      <div class="xl-foot">
        <button type="button" class="xl-btn" id="xl-clear">清除此列</button>
        <button type="button" class="xl-btn primary" id="xl-apply">确定应用</button>
      </div>`;
    pop.innerHTML = bodyHtml;

    pop.querySelectorAll('.xl-chip').forEach(ch => {{
      ch.addEventListener('click', () => {{
        document.getElementById('xl-min').value = ch.dataset.mn;
        document.getElementById('xl-max').value = ch.dataset.mx;
      }});
    }});
    document.getElementById('xl-apply').addEventListener('click', () => {{
      const mn = parseNumInput(document.getElementById('xl-min').value);
      const mx = parseNumInput(document.getElementById('xl-max').value);
      const noNeg = Boolean(document.getElementById('xl-noneg')?.checked);
      if (mn === null && mx === null && !noNeg) delete colFilters[col];
      else colFilters[col] = {{ type: 'num', min: mn, max: mx, noNeg }};
      closePop();
      renderAll();
    }});
  }}

  document.getElementById('xl-close').addEventListener('click', closePop);
  document.getElementById('xl-clear').addEventListener('click', () => {{
    delete colFilters[col];
    closePop();
    renderAll();
  }});
  document.getElementById('xl-sort-asc').addEventListener('click', () => {{
    sortCol = sortKey; sortDir = 'asc';
    closePop(); renderAll();
  }});
  document.getElementById('xl-sort-desc').addEventListener('click', () => {{
    sortCol = sortKey; sortDir = 'desc';
    closePop(); renderAll();
  }});

  // 智能定位弹窗（防溢出右边缘）
  const rect = anchorBtn.getBoundingClientRect();
  pop.classList.add('open');
  const left = Math.min(window.innerWidth - 280, Math.max(10, rect.left - 110));
  const top = Math.min(window.innerHeight - 340, rect.bottom + 6);
  pop.style.left = left + 'px';
  pop.style.top = top + 'px';
}}

document.querySelectorAll('.xf-btn').forEach(btn => {{
  btn.addEventListener('click', ev => {{
    ev.stopPropagation();
    openExcelFilter(btn.dataset.fcol, btn);
  }});
}});

document.addEventListener('click', ev => {{
  if (pop.classList.contains('open') && !pop.contains(ev.target)) closePop();
}});
document.addEventListener('keydown', ev => {{ if (ev.key === 'Escape') closePop(); }});

/* ================= 打分区间工具 ================= */
function setScoreRange(mn, mx, doRender = true) {{
  document.getElementById('score-min').value = mn;
  document.getElementById('score-max').value = mx;
  document.querySelectorAll('.spreset').forEach(b => {{
    b.classList.toggle('active', b.dataset.smin === String(mn) && b.dataset.smax === String(mx));
  }});
  if (doRender) renderAll();
}}
document.querySelectorAll('.spreset').forEach(btn => {{
  btn.addEventListener('click', () => setScoreRange(btn.dataset.smin, btn.dataset.smax));
}});
['score-min', 'score-max'].forEach(id => {{
  document.getElementById(id).addEventListener('input', () => {{
    document.querySelectorAll('.spreset').forEach(b => b.classList.remove('active'));
    renderAll();
  }});
}});

/* ================= 市场 & A股细分板块（沪深 / 科创 / 创业） ================= */
document.querySelectorAll('#mkt-tabs .seg-btn').forEach(btn => {{
  btn.addEventListener('click', () => {{
    activeMarket = btn.dataset.mkt;
    if (activeMarket !== 'A') activeABoard = 'ALL';
    syncMarketUI();
    renderAll();
  }});
}});
document.querySelectorAll('#aboard-bar .sub-btn').forEach(btn => {{
  btn.addEventListener('click', () => {{
    activeMarket = 'A';
    activeABoard = btn.dataset.aboard;
    syncMarketUI();
    renderAll();
  }});
}});
document.getElementById('ah-only-btn').addEventListener('click', function() {{
  activeAHOnly = !activeAHOnly;
  this.classList.toggle('active', activeAHOnly);
  renderAll();
}});

/* ================= 其它交互绑定 ================= */
document.querySelectorAll('table.ths-table thead .th-sort').forEach(el => {{
  el.addEventListener('click', () => {{
    const col = el.dataset.col;
    if (!col) return;
    if (sortCol === col) sortDir = sortDir === 'desc' ? 'asc' : 'desc';
    else {{
      sortCol = col;
      sortDir = (col === 'watchlist_order' || col === 'symbol' || col === 'pe_ttm') ? 'asc' : 'desc';
    }}
    renderAll();
  }});
}});

document.getElementById('search-box').addEventListener('input', renderAll);
document.getElementById('preset-sort').addEventListener('change', e => {{
  const [c, d] = e.target.value.split(':');
  sortCol = c; sortDir = d;
  renderAll();
}});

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

document.querySelectorAll('#rating-pills .kpi-pill').forEach(btn => {{
  btn.addEventListener('click', () => {{
    document.querySelectorAll('#rating-pills .kpi-pill').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    activeRating = btn.dataset.rating;
    document.querySelector('.ptab[data-ptab="stocks"]').click();
    renderAll();
  }});
}});

function applyView(viewName, save = true) {{
  activeView = (viewName === 'cards') ? 'cards' : 'table';
  document.querySelectorAll('#view-tabs .seg-btn, #nav-view-tabs .seg-btn').forEach(b => {{
    b.classList.toggle('active', b.dataset.view === activeView);
  }});
  document.getElementById('table-view').style.display = activeView === 'table' ? 'block' : 'none';
  document.getElementById('card-view').style.display = activeView === 'cards' ? 'grid' : 'none';
  if (save) {{
    try {{ localStorage.setItem('alphascope_view', activeView); }} catch (e) {{}}
  }}
  renderAll();
}}

document.querySelectorAll('#view-tabs .seg-btn, #nav-view-tabs .seg-btn').forEach(btn => {{
  btn.addEventListener('click', () => {{
    document.querySelector('.ptab[data-ptab="stocks"]').click();
    applyView(btn.dataset.view, true);
  }});
}});

function renderQuad() {{
  if (quadRendered || !STOCKS.length || typeof Plotly === 'undefined') return;
  quadRendered = true;
  const isDark = document.body.classList.contains('dark');
  const el = document.getElementById('portal-quad');
  Plotly.newPlot(el, [{{
    type:'scatter', mode:'markers+text',
    x: STOCKS.map(s => s.val_score), y: STOCKS.map(s => s.fund_score),
    text: STOCKS.map(s => s.market === 'A' ? s.name : `${{s.name}}(${{s.market}})`),
    textposition: 'top center',
    customdata: STOCKS.map(s => [s.symbol, s.industry, s.overall_score, s.rating, fmt(s.pe_ttm,'x',1), fmt(s.dividend_yield_pct,'%',2), fmt(s.upside_pct,'%',1,true), s.report_href]),
    hovertemplate: '<b>%{{text}}</b> (%{{customdata[0]}} · %{{customdata[1]}})<br>综合分: %{{customdata[2]}} (%{{customdata[3]}})<br>PE: %{{customdata[4]}} ｜ 股息: %{{customdata[5]}} ｜ 空间: %{{customdata[6]}}<extra></extra>',
    marker: {{size: STOCKS.map(s => Math.max(12, s.overall_score * 0.30)), color: STOCKS.map(s => s.overall_score), colorscale:'Viridis', showscale:true, colorbar:{{title:'综合分'}}}}
  }}], {{
    xaxis: {{title:'估值性价比得分 →（越右越低估）', range:[0,104], gridcolor: isDark ? '#232d42' : '#e2e8f0'}},
    yaxis: {{title:'基本面质量得分 →（越上越优质）', range:[0,104], gridcolor: isDark ? '#232d42' : '#e2e8f0'}},
    shapes: [
      {{type:'line', x0:55, x1:55, y0:0, y1:104, line:{{color:'#94a3b8', dash:'dot'}}}},
      {{type:'line', x0:0, x1:104, y0:55, y1:55, line:{{color:'#94a3b8', dash:'dot'}}}}
    ],
    annotations: [
      {{x:82, y:99, text:'黄金击球区（好公司 + 好价格）', showarrow:false, font:{{color:'#16a34a', size:12}}}},
      {{x:24, y:99, text:'好公司但估值偏贵', showarrow:false, font:{{color:'#d97706', size:12}}}}
    ],
    margin: {{t:20, b:46, l:54, r:20}},
    paper_bgcolor: 'transparent',
    plot_bgcolor: isDark ? '#141a28' : '#fafbfd',
    font: {{family:'PingFang SC, Microsoft YaHei, sans-serif', size:11.5, color: isDark ? '#cbd5e1' : '#334155'}}
  }}, {{responsive:true, displaylogo:false}});
  el.on('plotly_click', ev => {{
    const href = ev?.points?.[0]?.customdata?.[7];
    if (href) window.location.href = href;
  }});
}}

const themeBtn = document.getElementById('theme-toggle');
function applyTheme(dark) {{
  document.body.classList.toggle('dark', dark);
  themeBtn.textContent = dark ? '☀️ 清爽浅色' : '🌙 同花顺深黑';
  try {{ localStorage.setItem('alphascope_theme', dark ? 'dark' : 'light'); }} catch (e) {{}}
  quadRendered = false;
  if (document.getElementById('pp-quad').classList.contains('active')) renderQuad();
  renderAll();
}}
themeBtn.addEventListener('click', () => applyTheme(!document.body.classList.contains('dark')));
syncMarketUI();
try {{
  const savedView = localStorage.getItem('alphascope_view');
  if (savedView === 'cards' || savedView === 'table') activeView = savedView;
  if (localStorage.getItem('alphascope_theme') === 'dark') {{
    document.body.classList.add('dark');
    themeBtn.textContent = '☀️ 清爽浅色';
  }}
}} catch (e) {{}}
applyView(activeView, false);
</script>
</body>
</html>"""
