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
from ..sectors.dual_listing import enrich_items
from ..sectors.engine import summarize_sectors
from ..sectors.taxonomy import classify_sector, sector_meta
from .cloud_report_site import render_cloud_report_page
from .live_stock import inject_live_stock_script, write_live_assets
from .readability import inject_readability_scripts
from .sector_site import build_sector_pages
from .search_overlay import apply_search_overlay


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
    "drug manufacturers - specialty & generic": "医药·化学制药",
    "biotechnology": "医药·生物科技",
    "diagnostics & research": "医药·医疗服务",
    "medical devices": "医药·医疗器械",
    "medical instruments & supplies": "医药·医疗器械",
    "internet retail": "科技·互联网电商",
    "computer hardware": "电子·存储与硬件",
    "communication equipment": "通信·通信设备",
    "semiconductor equipment & materials": "电子·半导体设备",
    "scientific & technical instruments": "电子·仪器仪表",
    "electronic gaming & multimedia": "传媒·游戏互联网",
    "entertainment": "传媒·文娱潮玩",
    "leisure": "轻工·潮玩消费",
    "specialty retail": "商贸·新消费",
    "utilities - independent power producers": "公用事业·电力",
    "utilities - renewable": "公用事业·清洁能源",
    "utilities - regulated electric": "公用事业·电力",
    "gold": "有色金属·贵金属",
    "copper": "有色金属·工业金属",
    "aluminum": "有色金属·工业金属",
    "steel": "钢铁·特钢",
    "building materials": "建筑材料·水泥",
    "engineering & construction": "建筑装饰·基建",
    "advertising agencies": "传媒·广告营销",
    "credit services": "非银金融·多元金融",
    "capital markets": "非银金融·证券",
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
    if symbol.startswith(("688", "689")):
        return "科"
    if symbol.startswith(("300", "301", "302")):
        return "创"
    if symbol.startswith(("8", "4", "92")):
        return "北"
    if symbol.startswith("6"):
        return "沪"
    return "深"


def _a_board_key(market: str, symbol: str) -> str:
    """A股细分板块键：sh_main=沪市主板, sz_main=深市主板, star=科创板, chinext=创业板, bse=北交所。"""
    from .market_buckets import a_board_key

    return a_board_key(market, symbol)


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
    action_bar = (
        f'<div class="card" style="padding:14px 20px;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;background:#f8fbff;border-color:#dbeafe;">'
        f'<div style="font-size:13.5px;color:#1e3a8a;font-weight:700;">⚖️ 已自动关联同公司跨市场标的，同页完成 A/H 折溢价、税后股息与真实市值口径核对</div>'
        f''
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


def _horizon_card_html(s: Dict[str, Any]) -> str:
    """个股研报页顶部注入的三视角评分卡片（短线 / 中线 / 长线各给结论与纪律位）。"""
    hs, hm, hl = s.get("h_short") or {}, s.get("h_mid") or {}, s.get("h_long") or {}
    if not (hs or hm or hl):
        return ""
    cols = [
        ("短期博弈", "3–15 交易日", "#dc2626", hs),
        ("中期波段", "1–6 个月", "#2563eb", hm),
        ("长期价值", "1–3 年", "#059669", hl),
    ]

    def _col(name: str, win: str, color: str, h: Dict[str, Any]) -> str:
        sc = h.get("score")
        grade = h.get("grade") or "NA"
        sc_txt = f"{float(sc):.1f}" if sc is not None else "—"
        gcls = {"A": "background:#fee2e2;color:#b91c1c;", "B": "background:#dbeafe;color:#1d4ed8;",
                "C": "background:#fef3c7;color:#b45309;", "D": "background:#e2e8f0;color:#475569;"}.get(grade, "background:#f1f5f9;color:#94a3b8;")
        return (
            f'<div style="border:1px solid #e6eaf2;border-radius:10px;padding:9px 11px;background:#fff;min-width:0;">'
            f'<div style="font-size:11.5px;font-weight:800;color:{color};letter-spacing:.2px;">{name} <span style="color:#94a3b8;font-weight:600;">· {win}</span></div>'
            f'<div style="display:flex;align-items:baseline;gap:6px;margin:4px 0 2px;">'
            f'<span style="font-size:19px;font-weight:800;color:#0f172a;font-variant-numeric:tabular-nums;">{sc_txt}</span>'
            f'<span style="font-size:11px;font-weight:800;{gcls}padding:1px 6px;border-radius:5px;">{grade}</span>'
            f'<span style="font-size:11.5px;color:#475569;font-weight:700;">{_esc(str(h.get("label") or ""))}</span></div>'
            f'<div style="font-size:11.5px;color:#475569;line-height:1.55;">{_esc(str(h.get("view") or ""))}</div>'
            f'<div style="font-size:11.5px;color:#0f172a;line-height:1.55;margin-top:2px;">纪律位：{_esc(str(h.get("plan") or "—"))}</div>'
            f'</div>'
        )

    parts = "".join(_col(n, w, c, h) for n, w, c, h in cols)
    return (
        '<div id="alphascope-horizon-card" style="max-width:1240px;margin:12px auto 0;padding:0 16px;">'
        '<div style="background:#f8fafc;border:1px solid #e6eaf2;border-radius:14px;padding:10px 12px;'
        'font-family:-apple-system,BlinkMacSystemFont,\'PingFang SC\',\'Microsoft YaHei\',sans-serif;">'
        '<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:8px;">'
        '<b style="font-size:12.5px;color:#0f172a;">三视角多周期评分</b>'
        '<a href="../horizons.html" style="font-size:11.5px;color:#2563eb;text-decoration:none;font-weight:700;">三视角说明与排行 ›</a></div>'
        f'<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:8px;">{parts}</div>'
        '</div></div>'
    )


def _inject_back_bar(
    raw_html: str,
    home_href: str = "../index.html",
    title_hint: str = "",
    sibling: Optional[Dict[str, Any]] = None,
    has_cross_tab: bool = False,
    extra_html: str = "",
) -> str:
    """在静态站点研报顶部注入统一返回导航条，并在 A+H 标的页提供一键跨市场切换按钮。"""
    if 'id="alphascope-portal-nav"' in raw_html:
        return raw_html

    right_actions = []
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
    return re.sub(r"(<body[^>]*>)", lambda m: m.group(1) + bar + extra_html, raw_html, count=1, flags=re.IGNORECASE)


def _extract_html_title(html_text: str, fallback: str) -> str:
    m = re.search(r"<title>(.*?)</title>", html_text, flags=re.IGNORECASE | re.S)
    if m:
        return html.unescape(m.group(1)).replace(" · AlphaScope", "").strip()
    return fallback


def _report_trade_date(data: Dict[str, Any], fallback: str = "") -> str:
    """从研报审计记录提取最新 K 线交易日；缺失时退回 generated_at 的日期部分。"""
    for chk in ((data.get("data_audit") or {}).get("checks") or []):
        m = re.search(r"最新至\s*(\d{4}-\d{2}-\d{2})", str(chk.get("detail") or ""))
        if m:
            return m.group(1)
    m2 = re.match(r"(\d{4}-\d{2}-\d{2})", str(fallback or data.get("generated_at") or ""))
    return m2.group(1) if m2 else ""


def _rewrite_report_hrefs(html_text: str, report_file_by_key: Dict[str, str]) -> str:
    """把研报正文里指向旧日期快照的链接改成对应标的最新版报告文件，避免删除旧报告后 404。"""
    def _repl(m: re.Match[str]) -> str:
        key = f"{m.group(2)}:{m.group(1)}"
        latest = report_file_by_key.get(key)
        return f'href="{_esc(latest)}"' if latest else m.group(0)

    return re.sub(r'href="([A-Za-z0-9]+)_(A|HK|US)_\d{8}\.html"', _repl, html_text)


def _dedupe_latest_stock_jsons(
    reports_dir: Path, cross_file_by_sym: Dict[str, str]
) -> Tuple[List[Dict[str, Any]], Dict[str, str], Dict[str, str], Dict[str, Any]]:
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
        if tk["market"] == "A":
            a_cn = cn_ind_map.get(tk["symbol"]) or (
                tk.get("industry") if re.search(r"[\u4e00-\u9fff]", str(tk.get("industry") or "")) else ""
            )
            norm = re.sub(r"(股份|集团|控股|有限公司|海洋|石油|-W|W)$", "", tk["name"] or "").strip()
            if norm and a_cn:
                name_ind_map[norm] = re.sub(r"[ⅠⅡⅢⅣ]+$", "", str(a_cn)).strip()

    # 从 ths_top30_audit.json 与 cross_*.html 双向解析 A↔H 配对关系
    watchlist_order: Dict[str, int] = {}
    sibling_key_map: Dict[str, str] = {}      # "A:600938" -> "HK:00883", "HK:00883" -> "A:600938"
    cross_file_by_key: Dict[str, str] = {}    # "A:600938" -> "cross_600938_20261214_1516.html"

    audit_path = reports_dir / "ths_top30_audit.json"
    if audit_path.exists():
        try:
            ad = json.loads(audit_path.read_text(encoding="utf-8"))
            for row in ad.get("stocks") or []:
                a_key = f"{row.get('market', 'A')}:{row['symbol']}"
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
        if len(keys) >= 2:
            sibling_key_map.setdefault(keys[0], keys[1])
            sibling_key_map.setdefault(keys[1], keys[0])
            for extra_k in keys[2:]:
                sibling_key_map.setdefault(extra_k, keys[0])

    items: List[Dict[str, Any]] = []
    market_snapshot: Dict[str, Any] = {}
    for key, (_gen, data, html_peer) in latest_by_key.items():
        tk = data["ticker"]
        q = data["quote"]
        f = data["fundamental"]
        v = data["valuation"]
        t = data["technical"]
        r = data["risk"]
        p = data["action_plan"]
        takeaways = data.get("quick_takeaways") or []
        sf_ex_snap = (data.get("sentiment_flow") or {}).get("extras") or {}
        if not market_snapshot and sf_ex_snap.get("sector_rotation"):
            srot = sf_ex_snap["sector_rotation"]
            b_list = sorted((srot.get("boards") or {}).values(), key=lambda x: float(x.get("chg_pct") or 0), reverse=True)
            market_snapshot = {
                "breadth": sf_ex_snap.get("market_breadth") or {},
                "top_sectors": b_list[:8],
                "bottom_sectors": list(reversed(b_list[-8:])) if len(b_list) >= 8 else [],
                "top_concepts": (srot.get("top_concepts") or [])[:8],
                "all_boards": [{"n": x["name"], "c": x.get("chg_pct"), "r": x.get("rank_inflow"), "t": x.get("total_boards")} for x in b_list],
                "total_boards": srot.get("total_boards") or len(b_list),
            }

        raw_ind = tk.get("industry") or q.get("industry") or ""
        cn_ind = _normalize_industry(raw_ind, tk["market"], tk["symbol"], cn_ind_map, name_ind_map, tk["name"])
        sector_id = classify_sector(cn_ind, tk["name"], tk["market"], tk["symbol"])
        sector_info = sector_meta(sector_id)
        buy_zone = str(p.get("ideal_buy_zone") or "—").replace(" CNY", "").replace(" HKD", "").replace(" USD", "")
        mcap_yi = round(float(q["market_cap"]) / 1e8, 1) if q.get("market_cap") else None
        has_cross = key in cross_file_by_key

        sf_data = data.get("sentiment_flow") or {}
        sf_ex = sf_data.get("extras") or {}
        pats = [
            pt for pt in (t.get("patterns_detected") or [])
            if pt.get("name") and pt.get("name") != "常态震荡运行"
        ]
        top_pat = pats[0]["name"] if pats else "常态震荡"
        top_pat_sig = pats[0].get("signal", "中性") if pats else "中性"
        pat_summary = " · ".join(pt["name"] for pt in pats[:2]) if pats else "常态震荡"
        sup_list = t.get("support_levels") or []
        res_list = t.get("resistance_levels") or []
        td_lbl = (t.get("td_sequential") or {}).get("label", "")
        tc = tk.get("tencent_code") or ""
        if not tc:
            if tk["market"] == "A":
                tc = ("sh" if str(tk["symbol"]).startswith(("6", "9")) else ("bj" if str(tk["symbol"]).startswith(("8", "4", "92")) else "sz")) + str(tk["symbol"])
            elif tk["market"] == "HK":
                tc = "hk" + str(tk["symbol"]).zfill(5)
            elif tk["market"] == "US":
                tc = "us" + str(tk["symbol"]).upper()

        st_p = p.get("short_term_plan") or {}
        bt = t.get("signal_backtest") or {}
        buy_nums = re.findall(r"\d+(?:\.\d+)?", buy_zone)
        buy_low_num = float(buy_nums[0]) if len(buy_nums) >= 1 else None
        buy_high_num = float(buy_nums[1]) if len(buy_nums) >= 2 else buy_low_num

        items.append(
            {
                "key": key,
                "symbol": tk["symbol"],
                "tencent_code": tc,
                "name": tk["name"],
                "market": tk["market"],
                "board": _board_tag(tk["market"], tk["symbol"]),
                "a_board": _a_board_key(tk["market"], tk["symbol"]),
                "currency": tk["currency"],
                "industry": cn_ind,
                "sector_id": sector_id,
                "sector_name": sector_info["name"],
                "sector_color": sector_info["color"],
                "watchlist_order": watchlist_order.get(key, 999),
                "price": q["price"],
                "base_price": q["price"],
                "base_pe_ttm": v.get("pe_ttm"),
                "fair_value_mid": v.get("fair_value_mid"),
                "ma20": t.get("ma20"),
                "change_pct": q.get("change_pct"),
                "market_cap_yi": mcap_yi,
                "overall_score": data["overall_score"],
                "rating": data["rating"],
                "action_label": p.get("action_label", ""),
                "ideal_buy_zone": buy_zone,
                "buy_low": buy_low_num,
                "buy_high": buy_high_num,
                "stop_loss_price": p.get("stop_loss_price"),
                "target_price_base": p.get("target_price_base"),
                "target_price_cons": p.get("target_price_conservative"),
                "st_signal": st_p.get("signal", ""),
                "st_pos": st_p.get("position_pct", ""),
                "st_stop": st_p.get("stop_loss_price"),
                "st_tp": st_p.get("take_profit_price"),
                "st_entry": st_p.get("entry_trigger", ""),
                "st_sector": st_p.get("sector_basis", ""),
                "matched_board": st_p.get("matched_board", ""),
                "bt_strategy": bt.get("best_strategy", ""),
                "bt_win_10d": bt.get("best_win_10d_pct"),
                "bt_avg_10d": bt.get("best_avg_10d_pct"),
                "bt_cnt": bt.get("best_count", 0),
                "bt_oh_drop": bt.get("overheat_drop_5d_prob_pct"),
                "risk_reward_ratio": p.get("risk_reward_ratio"),
                "risk_level": r.get("risk_level", ""),
                "fund_score": f.get("score"),
                "val_score": v.get("score"),
                "tech_score": t.get("score"),
                "tech_signal": t.get("signal", ""),
                "roe_pct": f.get("roe_pct"),
                "profit_yoy_pct": f.get("profit_yoy_pct"),
                "pe_ttm": v.get("pe_ttm"),
                "pb": v.get("pb"),
                "dividend_yield_pct": v.get("dividend_yield_pct"),
                "upside_pct": v.get("upside_pct"),
                "pe_percentile": v.get("pe_percentile"),
                "main_flow_5d": sf_data.get("main_flow_5d"),
                "turnover_rate": q.get("turnover_rate"),
                "amount": q.get("amount"),
                "volume": q.get("volume"),
                "cyclical_status": v.get("cyclical_status") or "",
                "pledge_ratio_pct": sf_ex.get("pledge_ratio_pct"),
                "hot_rank": sf_ex.get("hot_rank"),
                "event_alerts": sf_data.get("event_alerts") or [],
                "bias20_pct": t.get("bias20_pct"),
                "cyq_winner_pct": (t.get("chip_profile") or {}).get("winner_ratio_pct"),
                "trend_status": t.get("trend_status", ""),
                "candle_desc": t.get("candle_desc", ""),
                "macd_signal": t.get("macd_signal", ""),
                "macd_hist_trend": t.get("macd_hist_trend", ""),
                "macd_cross_days": t.get("macd_cross_days", 0),
                "macd_dif": t.get("macd_dif"),
                "macd_dea": t.get("macd_dea"),
                "macd_hist": t.get("macd_hist"),
                "kdj_signal": t.get("kdj_signal", ""),
                "kdj_k": t.get("kdj_k"),
                "kdj_d": t.get("kdj_d"),
                "kdj_j": t.get("kdj_j"),
                "rsi14": t.get("rsi14"),
                "rsi_status": t.get("rsi_status", ""),
                "cci14": t.get("cci14"),
                "wr14": t.get("wr14"),
                "boll_pos_pct": t.get("boll_pos_pct"),
                "boll_width_pct": t.get("boll_width_pct"),
                "boll_status": t.get("boll_status", ""),
                "adx14": t.get("adx14"),
                "adx_status": t.get("adx_status", ""),
                "obv_status": t.get("obv_status", ""),
                "vwap20": t.get("vwap20"),
                "volume_ratio_5d": t.get("volume_ratio_5d"),
                "top_pattern": top_pat,
                "top_pattern_sig": top_pat_sig,
                "pattern_summary": pat_summary,
                "td_label": td_lbl,
                "support_1": sup_list[0] if sup_list else None,
                "resistance_1": res_list[0] if res_list else None,
                "red_flags_cnt": len(f.get("red_flags") or []),
                "has_cross": has_cross,
                # 点击首页 A+H 徽标直接打开该股研报内置的『跨市场 A+H 对比』分栏！
                "cross_href": f"reports/{html_peer.name}#cross" if has_cross else "",
                "summary": takeaways[0] if takeaways else data.get("executive_summary", ""),
                "generated_at": data.get("generated_at", ""),
                "trade_date": _report_trade_date(data, data.get("generated_at", "")),
                "report_file": html_peer.name,
                "report_href": f"reports/{html_peer.name}",
            }
        )
        # 三视角多周期评分：短期博弈 / 中期波段 / 长期价值投资（各自独立权重与分档）
        # 注：在 build_static_site 里、拿到龙虎榜情绪数据之后再统一计算（见 horizon 块），
        # 这里不再提前算，避免 lhb_times_15d 还没写进来导致「量能资金」维度少一个因子。
    items.sort(key=lambda x: x["overall_score"], reverse=True)
    return items, sibling_key_map, cross_file_by_key, market_snapshot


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

    stocks, sibling_key_map, cross_file_by_key, market_snapshot = _dedupe_latest_stock_jsons(reports_dir, cross_file_by_sym)
    _trade_dates = [
        str(s.get("trade_date") or "")
        for s in stocks
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(s.get("trade_date") or ""))
    ]
    data_trade_date = max(_trade_dates) if _trade_dates else ""
    data_asof = (
        f"{data_trade_date} 收盘"
        if data_trade_date
        else max((str(s.get("generated_at") or "") for s in stocks), default="")
    )
    stock_by_key = {s["key"]: s for s in stocks}
    report_file_by_key = {s["key"]: s["report_file"] for s in stocks}

    # 股息率补丁：研报快照里 A 股股息率长期为空（只有港股有），用东财分红送配表重建后写回，
    # 否则「高股息」筛选、长期价值的股息项对 A 股永远无效
    try:
        from ..providers.dividend_bridge import fetch_dividend_yield

        need = {
            str(s["symbol"]): float(s.get("price") or 0)
            for s in stocks
            if s.get("market") == "A" and s.get("dividend_yield_pct") in (None, "") and s.get("price")
        }
        if need:
            dy_map = fetch_dividend_yield(cfg, need)
            for s in stocks:
                v = dy_map.get(str(s.get("symbol")))
                if v is not None and s.get("dividend_yield_pct") in (None, ""):
                    s["dividend_yield_pct"] = v
                    s["dividend_yield_src"] = "东财分红送配表估算"
    except Exception:
        pass

    # 商誉占比补丁：A 股取东财合并资产负债表 GOODWILL ÷ 归母净资产，供长期价值「生意质量」使用
    try:
        from ..providers.goodwill_bridge import fetch_goodwill_map

        a_syms = [str(s["symbol"]) for s in stocks if s.get("market") == "A"]
        if a_syms:
            gw_map = fetch_goodwill_map(cfg, a_syms)
            for s in stocks:
                if s.get("market") == "A":
                    v = gw_map.get(str(s.get("symbol")))
                    if v is not None:
                        s["goodwill_ratio_pct"] = v
    except Exception:
        pass

    # A+H 双口径：还原公司整体市值与 PE/PB，并计算 A/H 溢价
    try:
        dual_info = enrich_items(stocks, sibling_key_map, cfg)
    except Exception as exc:
        dual_info = {"error": f"{type(exc).__name__}: {exc}"}

    # 预先缓存每份 cross_*.html 提取出的核心卡片与图表数据
    cross_embed_cache: Dict[str, Tuple[str, Optional[Dict[str, Any]]]] = {}
    for cfile in set(cross_file_by_key.values()):
        cpath = reports_dir / cfile
        if cpath.exists():
            cross_embed_cache[cfile] = _extract_cross_embed(cpath.read_text(encoding="utf-8"))

    # 市场情绪（akshare 桥接）：两融、涨停池、龙虎榜、南向资金
    # 放在研报页注入之前：龙虎榜的 lhb_times_15d 要先写进 stocks，三视角的「量能资金」维度才算得全
    sentiment: Dict[str, Any] = {}
    try:
        from ..providers.akshare_bridge import fetch_market_sentiment

        sentiment = fetch_market_sentiment(cfg)
        lhb_symbols = ((sentiment.get("lhb") or {}).get("symbols") or {})
        for stk in stocks:
            item = lhb_symbols.get(str(stk.get("symbol") or ""))
            stk["lhb_times_15d"] = item["times"] if item else 0
            stk["lhb_net_buy_yi"] = item["net_buy_yi"] if item else None
            stk["lhb_last_date"] = item["last_date"] if item else None
    except Exception as exc:  # 情绪层失败不得阻断门户主流程
        sentiment = {"error": f"{type(exc).__name__}: {exc}"}

    # 三视角多周期评分（在研报页注入、板块页、筛选器之前算好，后面所有页面共用同一套数）
    try:
        from ..analysis.horizons import compute_horizons

        for s in stocks:
            try:
                stem = Path(str(s.get("report_file") or "")).stem
                jp = reports_dir / f"{stem}.json"
                rep_data = json.loads(jp.read_text(encoding="utf-8")) if stem and jp.exists() else {}
                s.update(compute_horizons(s, rep_data))
            except Exception:
                continue
    except Exception:
        pass

    # 仅在 docs/reports/ 输出纯净的个股深度研报（A+H 跨市场对比已全部内嵌进对应个股页内，不再额外堆叠对比专题页）
    needed_files = {s["report_file"] for s in stocks}
    for old_f in out_reports.glob("*.html"):
        if old_f.name not in needed_files:
            old_f.unlink(missing_ok=True)

    try:
        write_live_assets(out_root, stocks)
    except Exception as exc:
        print(f"[live-stock] 实时浮窗资源生成失败: {exc}")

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
                txt = _inject_cross_market_tab(txt, cards_html, chart_data, sib, "")
                has_cross = True

        injected = _inject_back_bar(
            txt,
            home_href="../index.html",
            title_hint=f"{s['name']} ({s['symbol']} · {s['market']}股 · {s['industry']})",
            sibling=sib,
            has_cross_tab=has_cross,
            extra_html=_horizon_card_html(s),
        )
        injected = _rewrite_report_hrefs(injected, report_file_by_key)
        injected = inject_live_stock_script(injected)
        (out_reports / s["report_file"]).write_text(injected, encoding="utf-8")

    sector_summary = summarize_sectors(stocks)
    try:
        sector_build = build_sector_pages(cfg, stocks, out_root)
    except Exception as exc:  # 板块层失败不得阻断门户主流程
        sector_build = {"sector_count": 0, "pages": 0, "error": f"{type(exc).__name__}: {exc}"}

    # 市场情绪（akshare 桥接）：两融、涨停池、龙虎榜、南向资金
    # （该块已挪到研报注入之前，见上方）

    # 组合层与筛选器：借鉴 qlib/zvt 的组合评估与 OpenBB 的 screener 思路
    portfolio_result: Dict[str, Any] = {"ok": False, "reason": "未生成"}
    try:
        from ..portfolio import build_portfolio
        from .portfolio_site import render_portfolio_page
        from .screener_site import render_screener_page

        portfolio_result = build_portfolio(cfg, market="A", href_map={str(s["symbol"]): s.get("report_href") or "" for s in stocks})
        (out_root / "portfolio.html").write_text(
            render_portfolio_page(portfolio_result, datetime.now().strftime("%Y-%m-%d %H:%M")),
            encoding="utf-8",
        )
        (out_root / "screener.html").write_text(
            render_screener_page(stocks, datetime.now().strftime("%Y-%m-%d %H:%M")),
            encoding="utf-8",
        )
    except Exception as exc:  # 组合层失败不得阻断门户主流程
        portfolio_result = {"ok": False, "reason": f"{type(exc).__name__}: {exc}"}

    # 策略层：把开源项目里的规则化选股策略落成可执行代码（价格类真回测，信号类只出命中）
    strategy_result: Dict[str, Any] = {"ok": False, "reason": "未生成"}
    try:
        from ..strategies import (
            PRICE_STRATEGIES,
            SIGNAL_STRATEGIES,
            enrich_with_sentiment,
            load_universe,
            run_all_price,
            run_signal_strategies,
        )
        from ..portfolio import load_price_matrix
        from .strategy_site import render_strategy_page

        universe = load_universe(cfg)
        universe = enrich_with_sentiment(universe, sentiment)
        px, _px_meta = load_price_matrix(
            cfg, market="A", href_map={str(s["symbol"]): s.get("report_href") or "" for s in stocks}
        )
        # 指数基准：让每条策略既能看「池内相对强弱」，也能看「相对大盘的绝对水平」
        index_ret = None
        try:
            from ..providers.index_bridge import DEFAULT_BENCHMARK, fetch_index_close

            _idx = fetch_index_close(cfg, DEFAULT_BENCHMARK)
            if not _idx.empty:
                index_ret = _idx.pct_change().dropna()
        except Exception:
            index_ret = None
        price_rows = (
            run_all_price(px, PRICE_STRATEGIES, top_n=10, rebalance=5, min_history=61, index_ret=index_ret)
            if not px.empty
            else []
        )
        # 股息率补丁：研报快照里该字段基本为空，高股息类策略需要它才有意义
        if not universe.empty and not px.empty:
            try:
                from ..providers.dividend_bridge import fetch_dividend_yield

                last_px = {
                    str(sym): float(px[sym].dropna().iloc[-1])
                    for sym in px.columns
                    if px[sym].notna().any()
                }
                dy = fetch_dividend_yield(cfg, last_px)
                if dy:
                    universe["dividend_yield_pct"] = [
                        dy.get(str(sym), row.get("dividend_yield_pct"))
                        for sym, row in universe.iterrows()
                    ]
                    universe["dividend_source"] = [
                        "分红表重建" if str(sym) in dy else "" for sym in universe.index
                    ]
            except Exception:
                pass
        signal_blocks = run_signal_strategies(universe, SIGNAL_STRATEGIES) if not universe.empty else []
        name_map = {
            str(sym): {"name": str(row.get("name") or ""), "href": str(row.get("report_href") or "")}
            for sym, row in universe.iterrows()
        } if not universe.empty else {}
        (out_root / "strategies.html").write_text(
            render_strategy_page(
                price_rows,
                signal_blocks,
                name_map,
                {"universe": int(px.shape[1]) if not px.empty else 0},
                datetime.now().strftime("%Y-%m-%d %H:%M"),
            ),
            encoding="utf-8",
        )
        strategy_result = {
            "ok": True,
            "price_count": len(price_rows),
            "signal_count": len(signal_blocks),
            "rows": [
                {
                    "name": r.get("name"),
                    "total_return_pct": (r.get("strategy") or {}).get("total_return_pct"),
                    "excess_pct": r.get("excess_pct"),
                    "index_total_pct": r.get("index_total_pct"),
                    "vs_index_pct": r.get("vs_index_pct"),
                    "periods": (r.get("strategy") or {}).get("periods"),
                    "win_rate_pct": (r.get("strategy") or {}).get("win_rate_pct"),
                    "max_drawdown_pct": (r.get("strategy") or {}).get("max_drawdown_pct"),
                }
                for r in price_rows
                if r.get("ok")
            ],
            "signals": [
                {"id": b.get("id"), "name": b.get("name"), "total": b.get("total")}
                for b in signal_blocks
            ],
        }
    except Exception as exc:  # 策略层失败同样不得阻断门户
        strategy_result = {"ok": False, "reason": f"{type(exc).__name__}: {exc}"}

    # 三视角多周期评分：短期博弈 / 中期波段 / 长期价值投资（各自独立权重、分档与纪律位）
    horizon_result: Dict[str, Any] = {"ok": False, "reason": "未生成"}
    try:
        from ..analysis.horizons import summarize_horizons
        from .horizon_site import render_horizon_page

        horizon_summary = summarize_horizons(stocks)
        validation = None
        try:
            _val_path = Path(__file__).resolve().parents[2] / "backtest" / "summary.json"
            if _val_path.exists():
                _vs = json.loads(_val_path.read_text(encoding="utf-8"))
                validation = {
                    "all": _vs.get("horizon_validation") or {},
                    "a": _vs.get("horizon_validation_a") or {},
                }
        except Exception:
            validation = None
        (out_root / "horizons.html").write_text(
            render_horizon_page(
                stocks,
                horizon_summary,
                (data_asof or datetime.now().strftime("%Y-%m-%d %H:%M"))[:16],
                validation=validation,
            ),
            encoding="utf-8",
        )
        horizon_result = horizon_summary
    except Exception as exc:  # 三视角页失败不得阻断门户
        horizon_result = {"ok": False, "reason": f"{type(exc).__name__}: {exc}"}

    # 质量×估值全景矩阵（独立投研工具页，不再占首页一级 tab）
    valuation_map_result: Dict[str, Any] = {"ok": False, "reason": "未生成"}
    try:
        from .valuation_map_site import render_valuation_map_page

        (out_root / "valuation_map.html").write_text(
            render_valuation_map_page(stocks, data_asof or datetime.now().strftime("%Y-%m-%d %H:%M")),
            encoding="utf-8",
        )
        valuation_map_result = {"ok": True, "count": len(stocks)}
    except Exception as exc:
        valuation_map_result = {"ok": False, "reason": f"{type(exc).__name__}: {exc}"}

    # 策略优化实验室：用点时间回测明细回答「收益最大 / 胜率最大 / 长期投资」怎么配
    optimizer_result: Dict[str, Any] = {"ok": False, "reason": "未生成"}
    try:
        from ..strategies.optimizer import build_optimizer_report
        from .optimizer_site import render_optimizer_page

        opt_report = build_optimizer_report(stocks, reports_dir)
        (out_root / "optimizer.html").write_text(
            render_optimizer_page(opt_report, datetime.now().strftime("%Y-%m-%d %H:%M")),
            encoding="utf-8",
        )
        if opt_report.get("ok"):
            optimizer_result = {
                "ok": True,
                "sample": opt_report.get("sample"),
                "objectives": [
                    {
                        "id": o.get("id"),
                        "title": o.get("title"),
                        "sub": o.get("sub"),
                        "rule_name": o.get("rule_name"),
                        "factor": o.get("factor"),
                        "horizon": o.get("horizon"),
                        "top_n": o.get("top_n"),
                        "mean_pct": (o.get("stats") or {}).get("mean_pct"),
                        "win_rate_pct": (o.get("stats") or {}).get("win_rate_pct"),
                        "half1_mean_pct": (o.get("stats") or {}).get("half1_mean_pct"),
                        "half2_mean_pct": (o.get("stats") or {}).get("half2_mean_pct"),
                        "picks": [p.get("symbol") for p in (o.get("picks") or [])],
                    }
                    for o in (opt_report.get("objectives") or [])
                ],
            }
        else:
            optimizer_result = {"ok": False, "reason": opt_report.get("reason") or "未生成"}
    except Exception as exc:  # 策略优化页失败不得阻断门户
        optimizer_result = {"ok": False, "reason": f"{type(exc).__name__}: {exc}"}

    # 大资金建仓与做T策略：3000 万 · 茅台/中海油/光大/邮储 · 单票 ≤20% · 分红再投资 · 目标年化 10%
    capital_result: Dict[str, Any] = {"ok": False, "reason": "未生成"}
    try:
        from ..strategies.capital_plan import build_capital_plan
        from .capital_site import render_capital_page

        capital_report = build_capital_plan(stocks, reports_dir)
        (out_root / "capital.html").write_text(
            render_capital_page(capital_report, datetime.now().strftime("%Y-%m-%d %H:%M")),
            encoding="utf-8",
        )
        if capital_report.get("ok"):
            capital_result = {
                "ok": True,
                "summary": capital_report.get("summary"),
                "assumptions": capital_report.get("assumptions"),
                "stocks": [
                    {
                        "symbol": p.get("symbol"),
                        "name": p.get("name"),
                        "price": p.get("price"),
                        "total_lots": p.get("total_lots"),
                        "dividend_yield_pct": p.get("dividend_yield_pct"),
                        "stop_loss": p.get("stop_loss"),
                        "batches": [
                            {"name": b.get("name"), "price": b.get("price"), "lots": b.get("lots")}
                            for b in (p.get("batches") or []) if not b.get("skipped")
                        ],
                        "t": p.get("t"),
                    }
                    for p in (capital_report.get("stocks") or [])
                ],
                "t_scenarios": capital_report.get("t_scenarios"),
            }
        else:
            capital_result = {"ok": False, "reason": capital_report.get("reason") or "未生成"}
    except Exception as exc:  # 建仓策略页失败不得阻断门户
        capital_result = {"ok": False, "reason": f"{type(exc).__name__}: {exc}"}

    # 单股建仓与做T计算器：自选股全部（A 股 / 港股 / 美股）逐只单独计算（总资金/仓位/做T次数/动用比例可调，前端即时重算）
    stock_calc_result: Dict[str, Any] = {"ok": False, "reason": "未生成"}
    try:
        from ..strategies.capital_plan import build_all_stock_plans
        from .stock_calc_site import render_stock_calc_page

        stock_calc_report = build_all_stock_plans(stocks, reports_dir, cfg.root_dir)
        (out_root / "stock_calc.html").write_text(
            render_stock_calc_page(stock_calc_report, datetime.now().strftime("%Y-%m-%d %H:%M")),
            encoding="utf-8",
        )
        stock_calc_result = {
            "ok": bool(stock_calc_report.get("ok")),
            "count": stock_calc_report.get("count"),
            "market_counts": stock_calc_report.get("market_counts") or {},
            "failed": stock_calc_report.get("failed") or [],
            "assumptions": stock_calc_report.get("assumptions"),
            "top": [
                {
                    "symbol": p.get("symbol"),
                    "name": p.get("name"),
                    "market": p.get("market"),
                    "currency": p.get("currency"),
                    "price": p.get("price"),
                    "rating": p.get("rating"),
                    "total_lots": p.get("total_lots"),
                    "t_net": (p.get("t") or {}).get("net"),
                }
                for p in (stock_calc_report.get("plans") or [])[:5]
            ],
        }
        if not stock_calc_result["ok"]:
            stock_calc_result["reason"] = stock_calc_report.get("reason") or "股票池为空"
    except Exception as exc:  # 单股计算页失败不得阻断门户
        stock_calc_result = {"ok": False, "reason": f"{type(exc).__name__}: {exc}"}

    # AI 建仓测算器（P0 阶梯建仓 + 分红再投 + 7% 达标时间 + 四条回撤红线 + P2/P3 语音/大模型可选）
    build_plan_result: Dict[str, Any] = {"ok": False, "reason": "未生成"}
    try:
        from ..strategies.build_plan import build_plan_universe
        from .ai_plan_site import render_ai_plan_page, render_legacy_redirect

        plan_calc = stock_calc_report if stock_calc_result.get("ok") else None
        plan_payload = build_plan_universe(stocks, reports_dir, cfg.root_dir, plan_calc)
        (out_root / "ai_plan.html").write_text(
            render_ai_plan_page(plan_payload, datetime.now().strftime("%Y-%m-%d %H:%M")),
            encoding="utf-8",
        )
        # 旧地址保留兼容，自动跳到独立新版页面
        (out_root / "build_plan.html").write_text(render_legacy_redirect("ai_plan.html"), encoding="utf-8")
        build_plan_result = {"ok": bool(plan_payload.get("plans")), "count": (plan_payload.get("meta") or {}).get("count") or 0}
        # 历史分红再投回测：全市场前复权日线压缩包（失败不阻断建仓页）
        try:
            from .hist_backtest_data import write_hist_data_js
            hist_meta = write_hist_data_js(out_root, plan_payload.get("plans") or [], cfg.root_dir)
            print(f"[hist-backtest] {hist_meta.get('stocks')} 只 / {hist_meta.get('days')} 交易日 / 截至 {hist_meta.get('asof')}")
        except Exception as exc:
            print(f"[hist-backtest] 历史回测数据生成失败: {exc}")
    except Exception as exc:  # 建仓测算页失败不得阻断门户
        build_plan_result = {"ok": False, "reason": f"{type(exc).__name__}: {exc}"}
        try:
            msg = (
                '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
                '<title>AI 建仓测算器</title></head><body style="font-family:sans-serif;padding:24px;line-height:1.8;">'
                '<h1>AI 建仓测算器</h1><p>页面生成失败：' + str(exc) + '</p><p><a href="index.html">返回首页</a></p></body></html>'
            )
            (out_root / "build_plan.html").write_text(msg, encoding="utf-8")
        except Exception:
            pass

    # 单股「收益最大操作」历史回测：逐股走步样本外 + 全样本规则 + 可信度分级
    stock_opt_result: Dict[str, Any] = {"ok": False, "reason": "未生成"}
    try:
        from ..strategies.per_stock_opt import optimize_all
        from .stock_opt_site import render_stock_opt_page, write_stock_opt_details

        stock_opt_report = optimize_all(stocks, cfg.root_dir, use_cache=True, jobs=1)
        write_stock_opt_details(stock_opt_report, out_root)
        (out_root / "stock_opt.html").write_text(
            render_stock_opt_page(stock_opt_report, datetime.now().strftime("%Y-%m-%d %H:%M")),
            encoding="utf-8",
        )
        results = stock_opt_report.get("results") or []
        stock_opt_result = {
            "ok": bool(stock_opt_report.get("ok")),
            "count": stock_opt_report.get("count") or 0,
            "a": sum(1 for r in results if (r.get("trust") or {}).get("tier") == "A"),
            "b": sum(1 for r in results if (r.get("trust") or {}).get("tier") == "B"),
            "c": sum(1 for r in results if (r.get("trust") or {}).get("tier") == "C"),
            "skipped": [s.get("symbol") for s in (stock_opt_report.get("skipped") or [])][:30],
            "assumptions": stock_opt_report.get("assumptions"),
            "top_a": [
                {
                    "symbol": r.get("symbol"),
                    "name": r.get("name"),
                    "tier": (r.get("trust") or {}).get("tier"),
                    "best_strategy": (r.get("best") or {}).get("label"),
                    "best_ann_pct": ((r.get("best") or {}).get("oos") or {}).get("ann_pct"),
                    "best_mdd_pct": ((r.get("best") or {}).get("oos") or {}).get("max_drawdown_pct"),
                    "best_exposure_pct": ((r.get("best") or {}).get("oos") or {}).get("exposure_pct"),
                    "best_return_strategy": (r.get("best_return") or {}).get("label"),
                    "best_return_ann_pct": ((r.get("best_return") or {}).get("oos") or {}).get("ann_pct"),
                    "buyhold_ann_pct": ((r.get("buy_hold") or {}).get("oos") or {}).get("ann_pct"),
                    "current_action": ((r.get("best") or {}).get("current") or {}).get("action"),
                    "current_weight_pct": ((r.get("best") or {}).get("current") or {}).get("position_weight_pct"),
                }
                for r in results
                if (r.get("trust") or {}).get("tier") == "A"
            ][:10],
        }
        if not stock_opt_result["ok"]:
            stock_opt_result["reason"] = stock_opt_report.get("reason") or "长历史日线或回测缓存不足"
    except Exception as exc:  # 单股回测页失败不得阻断门户
        stock_opt_result = {"ok": False, "reason": f"{type(exc).__name__}: {exc}"}

    # 龙虎榜跟单模拟：历史复盘 + 100万模拟账户 + 每日精英席位动作
    lhb_result: Dict[str, Any] = {"ok": False, "reason": "未生成"}
    try:
        from ..strategies.lhb_follow import build_lhb_report, write_snapshot
        from .lhb_site import render_lhb_page

        lhb_report = build_lhb_report(cfg.root_dir, refresh=False)
        if lhb_report.get("ok") and not lhb_report.get("degraded") and lhb_report.get("has_backtest"):
            try:
                write_snapshot(lhb_report, cfg.root_dir)
            except Exception:
                pass
        (out_root / "lhb.html").write_text(render_lhb_page(lhb_report), encoding="utf-8")
        lhb_summary = lhb_report.get("summary") or {}
        lhb_result = {
            "ok": bool(lhb_report.get("ok")),
            "reason": lhb_report.get("reason"),
            "latest_date": lhb_report.get("latest_date"),
            "window": lhb_report.get("window") or {},
            "elite_seats": lhb_summary.get("elite_seats"),
            "top_seats": lhb_summary.get("top_seats"),
            "elite_main": lhb_summary.get("elite_main"),
            "baseline_open": lhb_summary.get("baseline_open"),
            "elite_portfolio": lhb_summary.get("elite_portfolio"),
            "today_elite_signals": lhb_summary.get("today_elite_signals"),
            "today_count": lhb_summary.get("today_count"),
            "has_backtest": bool(lhb_report.get("has_backtest")),
            "degraded": bool(lhb_report.get("degraded")),
            "generated_at": lhb_report.get("generated_at"),
        }
    except Exception as exc:  # 龙虎榜页失败不得阻断门户
        lhb_result = {"ok": False, "reason": f"{type(exc).__name__}: {exc}"}

    # 量化模拟盘：全部可执行策略各 100 万虚拟资金；历史回测 + 仅前向 + 次日委托
    paper_result: Dict[str, Any] = {"ok": False, "reason": "未生成"}
    try:
        from ..strategies.paper_trading import build_paper_report, paper_manifest_summary, write_paper_snapshot
        from .paper_site import render_paper_page

        paper_report = build_paper_report(cfg.root_dir, refresh=False)
        if paper_report.get("ok") and not paper_report.get("degraded"):
            try:
                write_paper_snapshot(paper_report, cfg.root_dir)
            except Exception:
                pass
        (out_root / "paper.html").write_text(render_paper_page(paper_report), encoding="utf-8")
        paper_result = paper_manifest_summary(paper_report)
    except Exception as exc:  # 模拟盘失败不得阻断门户
        paper_result = {"ok": False, "reason": f"{type(exc).__name__}: {exc}"}

    # 历史快照：每次构建把当天综合分 + 三视角分写进 docs/history/YYYY-MM-DD.json，
    # 再拿历史档位对最新价格做「事后对账」——这是判断评分有没有用的唯一办法
    history_result: Dict[str, Any] = {"ok": False, "reason": "未生成"}
    try:
        from ..history.store import build_history_summary, load_history, row_from_item, save_snapshot
        from .history_site import render_history_page

        hist_dir = out_root / "history"
        hist_rows = [row_from_item(s) for s in stocks]
        # 日期用真实行情交易日而非构建日：午间/盘前构建不会生成“假当天”快照
        save_snapshot(hist_dir, hist_rows, date_str=data_trade_date or None)
        history_data = load_history(hist_dir)
        history_summary = build_history_summary(history_data)
        (out_root / "history.html").write_text(
            render_history_page(history_data, history_summary, datetime.now().strftime("%Y-%m-%d %H:%M")),
            encoding="utf-8",
        )
        history_result = {
            "ok": True,
            "days": len(history_summary.get("dates") or []),
            "dates": [t.get("date") for t in (history_summary.get("dates") or [])][-12:],
            "reconcile": [
                {"date": r.get("date"), "to": r.get("to")} for r in (history_summary.get("reconcile") or [])[:8]
            ],
        }
    except Exception as exc:  # 历史页失败不得阻断门户
        history_result = {"ok": False, "reason": f"{type(exc).__name__}: {exc}"}

    manifest = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "data_trade_date": data_trade_date or None,
        "data_asof": data_asof,
        "stock_count": len(stocks),
        "comparison_count": 0,
        "market_snapshot": market_snapshot,
        "sector_build": sector_build,
        "dual_caliber": dual_info,
        "sentiment": {
            "margin": sentiment.get("margin") or {},
            "limit_up": sentiment.get("limit_up") or {},
            "south": sentiment.get("south") or {},
            "lhb_total_rows": (sentiment.get("lhb") or {}).get("total_rows"),
            "lhb_symbol_count": len(((sentiment.get("lhb") or {}).get("symbols") or {})),
            "gaps": sentiment.get("gaps") or [],
            "error": sentiment.get("error") or "",
        },
        "portfolio": {
            "ok": portfolio_result.get("ok"),
            "reason": portfolio_result.get("reason"),
            "symbol_count": portfolio_result.get("symbol_count"),
            "days": portfolio_result.get("days"),
            "start": portfolio_result.get("start"),
            "end": portfolio_result.get("end"),
            "benchmark": [
                {
                    k: b.get(k)
                    for k in (
                        "code", "name", "days", "portfolio_total_pct", "benchmark_total_pct",
                        "excess_total_pct", "beta", "alpha_ann_pct", "corr",
                        "tracking_error_pct", "information_ratio",
                    )
                }
                for b in (portfolio_result.get("benchmark_records") or [])
            ],
            "attribution": [
                {
                    k: a.get(k)
                    for k in ("label", "scheme", "portfolio_return_pct", "benchmark_return_pct",
                              "active_return_pct", "allocation_pct", "selection_pct", "interaction_pct")
                }
                for a in (portfolio_result.get("attribution") or [])
            ],
            "schemes": [
                {k: s.get(k) for k in ("scheme", "label", "total_return_pct", "ann_vol_pct", "sharpe", "max_drawdown_pct")}
                for s in (portfolio_result.get("schemes") or [])
            ],
        },
        "strategies": {
            "ok": strategy_result.get("ok"),
            "reason": strategy_result.get("reason"),
            "price_count": strategy_result.get("price_count"),
            "signal_count": strategy_result.get("signal_count"),
            "top": sorted(
                [r for r in (strategy_result.get("rows") or []) if r.get("excess_pct") is not None],
                key=lambda r: r["excess_pct"],
                reverse=True,
            )[:3],
            "signals": strategy_result.get("signals") or [],
        },
        "horizons": {
            "ok": horizon_result.get("ok"),
            "reason": horizon_result.get("reason"),
            "short": {
                "name": (horizon_result.get("short") or {}).get("name"),
                "window": (horizon_result.get("short") or {}).get("window"),
                "count": (horizon_result.get("short") or {}).get("count"),
                "avg": (horizon_result.get("short") or {}).get("avg"),
                "bands": (horizon_result.get("short") or {}).get("bands"),
                "top": (horizon_result.get("short") or {}).get("top", [])[:5],
            },
            "mid": {
                "name": (horizon_result.get("mid") or {}).get("name"),
                "window": (horizon_result.get("mid") or {}).get("window"),
                "count": (horizon_result.get("mid") or {}).get("count"),
                "avg": (horizon_result.get("mid") or {}).get("avg"),
                "bands": (horizon_result.get("mid") or {}).get("bands"),
                "top": (horizon_result.get("mid") or {}).get("top", [])[:5],
            },
            "long": {
                "name": (horizon_result.get("long") or {}).get("name"),
                "window": (horizon_result.get("long") or {}).get("window"),
                "count": (horizon_result.get("long") or {}).get("count"),
                "avg": (horizon_result.get("long") or {}).get("avg"),
                "bands": (horizon_result.get("long") or {}).get("bands"),
                "top": (horizon_result.get("long") or {}).get("top", [])[:5],
            },
        },
        "history": history_result,
        "valuation_map": valuation_map_result,
        "optimizer": {
            "ok": optimizer_result.get("ok"),
            "reason": optimizer_result.get("reason"),
            "sample": optimizer_result.get("sample"),
            "objectives": optimizer_result.get("objectives") or [],
        },
        "capital_plan": {
            "ok": capital_result.get("ok"),
            "reason": capital_result.get("reason"),
            "summary": capital_result.get("summary"),
            "assumptions": capital_result.get("assumptions"),
            "stocks": capital_result.get("stocks") or [],
            "t_scenarios": capital_result.get("t_scenarios") or [],
        },
        "stock_calc": {
            "ok": stock_calc_result.get("ok"),
            "reason": stock_calc_result.get("reason"),
            "count": stock_calc_result.get("count"),
            "market_counts": stock_calc_result.get("market_counts") or {},
            "failed": [f.get("symbol") for f in (stock_calc_result.get("failed") or [])][:20],
            "assumptions": stock_calc_result.get("assumptions"),
            "top": stock_calc_result.get("top") or [],
        },
        "stock_opt": {
            "ok": stock_opt_result.get("ok"),
            "reason": stock_opt_result.get("reason"),
            "count": stock_opt_result.get("count"),
            "a": stock_opt_result.get("a"),
            "b": stock_opt_result.get("b"),
            "c": stock_opt_result.get("c"),
            "skipped": stock_opt_result.get("skipped") or [],
            "assumptions": stock_opt_result.get("assumptions"),
            "top_a": stock_opt_result.get("top_a") or [],
        },
        "lhb_follow": lhb_result,
        "paper_trading": paper_result,
        "sectors": [
            {
                "id": s["id"],
                "name": s["name"],
                "color": s["color"],
                "count": s["count"],
                "avg_score": s["avg_score"],
                "buy_cnt": s["buy_cnt"],
                "grade": s["grade"],
                "href": s["href"],
            }
            for s in sector_summary
        ],
        "stocks": stocks,
        "comparisons": [],
    }
    (out_root / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    index_path = out_root / "index.html"
    # 「基准日线」用研报里最新 K 线交易日（收盘口径），不再用构建时间或估值模型重算时间冒充数据时间
    if not data_asof:
        data_asof = manifest.get("data_asof") or manifest["generated_at"]
    index_path.write_text(
        _render_portal_index(stocks, comparisons, data_asof, market_snapshot),
        encoding="utf-8",
    )
    # 云端完整研报：纯前端入口页，点击后由 GitHub Actions 在云端生成任意股票完整研报
    try:
        (out_root / "cloud_report.html").write_text(render_cloud_report_page(), encoding="utf-8")
    except Exception as exc:
        print(f"[cloud-report] 页面生成失败: {exc}")
    # 量化模拟中心独立窗口页：集中承接模拟盘、策略验证与实盘接入入口
    try:
        from .quant_center_site import write_quant_center

        write_quant_center(cfg.root_dir, docs_dir=out_root, inject_search=False, update_manifest=False)
    except Exception as exc:
        print(f"[quant-center] 页面生成失败: {exc}")
    # 全站搜索浮层：把各页 <!--AS_SEARCH--> 占位符替换成 池内直达研报 + 池外现场诊股 的浮层
    overlay_pages = apply_search_overlay(out_root, stocks)
    if overlay_pages:
        print(f"[search-overlay] 已注入 {overlay_pages} 个页面")
    try:
        readable_pages = inject_readability_scripts(out_root)
        if readable_pages:
            print(f"[readability] 已注入 {readable_pages} 个页面")
    except Exception as exc:
        print(f"[readability] 页面脚本注入失败: {exc}")
    return index_path


def _render_portal_index(
    stocks: List[Dict[str, Any]],
    comparisons: List[Dict[str, str]],
    updated_at: str,
    market_snapshot: Optional[Dict[str, Any]] = None,
) -> str:
    avg_score = round(sum(s["overall_score"] for s in stocks) / len(stocks), 1) if stocks else 0.0
    buy_cnt = sum(1 for s in stocks if s["rating"] in ("强烈推荐", "建议买入"))
    watch_cnt = sum(1 for s in stocks if s["rating"] == "逢低关注")
    hold_cnt = sum(1 for s in stocks if s["rating"] == "中性观望")
    sell_cnt = sum(1 for s in stocks if s["rating"] in ("谨慎减持", "回避"))

    a_cnt = sum(1 for s in stocks if s["market"] == "A")
    hk_cnt = sum(1 for s in stocks if s["market"] == "HK")
    us_cnt = sum(1 for s in stocks if s["market"] == "US")
    a_main_cnt = sum(1 for s in stocks if s.get("a_board") == "sh_main")
    a_sz_main_cnt = sum(1 for s in stocks if s.get("a_board") == "sz_main")
    a_star_cnt = sum(1 for s in stocks if s.get("a_board") == "star")
    a_chi_cnt = sum(1 for s in stocks if s.get("a_board") == "chinext")
    a_bse_cnt = sum(1 for s in stocks if s.get("a_board") == "bse")
    a_sh_cnt = a_main_cnt + a_star_cnt
    a_sz_cnt = a_sz_main_cnt + a_chi_cnt
    ah_cnt = sum(1 for s in stocks if s.get("has_cross"))
    ah_pairs = ah_cnt // 2

    cmp_rows = "".join(
        f"""<a class="cmp-card" href="{_esc(c['href'])}">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
            <span class="pill {'pill-blue' if 'A+H' in c['kind'] else 'pill-purple'}">{_esc(c['kind'])}</span>
            <span class="muted num" style="font-size:12px;">{_esc(c['updated'])}</span>
          </div>
          <div class="cmp-title">{_esc(c['title'])}</div>
          <div class="cmp-cta">进入对比看板 →</div>
        </a>"""
        for c in comparisons
    ) or '<div class="empty-box">暂无对比看板</div>'

    bse_btn = (
        f'<button class="sub-pill" data-aboard="bse">北交所 <span class="num">{a_bse_cnt}</span></button>'
        if a_bse_cnt > 0
        else ""
    )

    sector_rows = summarize_sectors(stocks)
    sector_cards = "".join(
        f"""<a class="cmp-card" href="{_esc(s['href'])}" style="border-left:4px solid {_esc(s['color'])};gap:7px;">
          <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;">
            <div>
              <div class="cmp-title">{_esc(s['name'])}</div>
              <div class="muted" style="font-size:11.5px;margin-top:3px;">{s['count']} 只 · 建议买入 {s['buy_cnt']}</div>
            </div>
            <span class="pill {'pill-blue' if s['grade']['tone'] in ('strong', 'good') else 'pill-purple'}">{_esc(s['grade']['label'])}</span>
          </div>
          <div style="display:flex;gap:16px;margin-top:2px;">
            <div><div class="muted" style="font-size:11px;">板块均分</div><div class="num" style="font-size:16px;font-weight:800;">{s['avg_score']:.1f}</div></div>
            <div><div class="muted" style="font-size:11px;">均 PE</div><div class="num" style="font-size:16px;font-weight:800;">{('%.1f' % s['avg_pe']) if s['avg_pe'] else '—'}</div></div>
            <div><div class="muted" style="font-size:11px;">均估值空间</div><div class="num" style="font-size:16px;font-weight:800;">{('%.1f%%' % s['avg_upside']) if s['avg_upside'] is not None else '—'}</div></div>
          </div>
          <div class="cmp-cta">查看板块研究 ›</div>
        </a>"""
        for s in sector_rows
    ) or '<div class="empty-box">暂无板块数据</div>'

    sector_panel = f"""<div id="pp-sector" class="ppanel">
    <section class="panel" style="margin-top:14px;">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;">
        <div>
          <div style="font-size:18px;font-weight:800;">🧭 板块研究</div>
          <div class="muted" style="font-size:12.5px;margin-top:4px;">按驱动因子归并的同源板块，点开即看该行业的驱动指标、分析框架与估值口径。</div>
        </div>
        <a class="go-btn" href="sectors/index.html">打开完整板块总览 ›</a>
      </div>
      <div class="cmp-grid" style="grid-template-columns:repeat(auto-fill,minmax(285px,1fr));margin-top:16px;">{sector_cards}</div>
    </section>
  </div>"""

    tool_groups = [
        ("找股票", "🔎", [
            ("screener.html", "条件筛选器", "按估值、质量、股息、技术等条件筛出候选；不知道选什么先用预设。"),
            ("valuation_map.html", "质量×估值矩阵", "在同一张图上看谁是好公司、又有好价格，避开又贵又差。"),
        ]),
        ("看个股", "🎯", [
            ("ai_plan.html", "AI建仓测算器", "独立工具：说一句话或填数字，自动算阶梯建仓、分红再投、7%达标时间与回撤红线。"),
            ("stock_calc.html", "建仓与做T", "输入一只股票，自动算分批买入区、止损位、做T价位和股数。"),
        ]),
    ]
    more_tools = []

    def _tool_card(href, title, desc, tag):
        return (
            f'<a class="cmp-card" href="{href}" style="gap:8px;">'
            f'<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">'
            f'<span class="pill pill-blue">{tag}</span><span class="cmp-cta" style="margin-top:0;">打开 ›</span></div>'
            f'<div class="cmp-title" style="font-size:15px;">{title}</div>'
            f'<div class="muted" style="font-size:12px;line-height:1.65;min-height:40px;">{desc}</div>'
            f'</a>'
        )

    tools_html = ""
    for gname, gicon, items in tool_groups:
        cards = "".join(_tool_card(href, title, desc, gname) for href, title, desc in items)
        tools_html += (
            f'<div class="tools-group">'
            f'<div class="tools-group-head"><span class="tools-icon">{gicon}</span>'
            f'<span class="tools-group-title">{gname}</span></div>'
            f'<div class="cmp-grid" style="grid-template-columns:repeat(auto-fill,minmax(275px,1fr));gap:11px;">{cards}</div>'
            f'</div>'
        )
    more_links = "".join(
        f'<a href="{href}"><b>{title}</b><span>{desc}</span></a>'
        for title, href, desc in more_tools
    )

    quant_entry = """<section class="quant-entry" aria-label="量化模拟中心入口">
      <div class="qe-main">
        <span class="qe-badge">独立工作窗口</span>
        <b>📈 量化模拟中心</b>
        <span class="qe-desc">多套策略 · 盘中实时模拟 · 日频模拟盘 · 策略验证闸门 · 券商实盘接入准备</span>
      </div>
      <a class="qe-btn" href="quant_center.html" target="_blank" rel="noopener">打开量化模拟窗口 ↗</a>
    </section>"""

    tools_panel = f"""<div id="pp-tools" class="ppanel">
    <section class="panel" style="margin-top:14px;">
      <div style="font-size:18px;font-weight:800;">🧰 投研工具</div>
      <div class="muted" style="font-size:12.5px;margin-top:4px;line-height:1.7;">首页只保留最常用的「找股票 → 看个股」；策略回测、组合方案、验证闸门和模拟盘已统一收进上方的「量化模拟中心」独立窗口。</div>
      <div class="tools-hero">
        <div><b>不知道用哪个？</b> 想<b>找股票</b>用筛选器 / 质量估值；想<b>研究一只</b>用建仓做T / AI建仓测算；想看量化策略和模拟盘，点上方<b>量化模拟中心</b>。</div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <a class="xl-btn primary" href="ai_plan.html" style="text-decoration:none;">🧮 AI 建仓测算</a>
          <button type="button" class="xl-btn primary" onclick="window.openStockSearch && window.openStockSearch()">🔎 搜索股票</button>
        </div>
      </div>
      {tools_html}
    </section>
  </div>"""

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>AlphaScope · 智能跨市场投研工作台</title>
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js" charset="utf-8"></script>
<style>
:root {{
  --bg: #f8fafc;
  --surface: #ffffff;
  --surface-2: #f8fafc;
  --surface-hover: #f1f5ff;
  --th-bg: #f8fafc;
  --ink: #0f172a;
  --ink-2: #334155;
  --muted: #64748b;
  --muted-2: #94a3b8;
  --line: #e2e8f0;
  --line-soft: #f1f5f9;
  --brand: #2563eb;
  --brand-soft: #eff6ff;
  --brand-border: #bfdbfe;
  --up: #dc2626;
  --up-soft: #fef2f2;
  --down: #059669;
  --down-soft: #ecfdf5;
  --amber: #d97706;
  --amber-soft: #fffbeb;
  --purple: #7c3aed;
  --purple-soft: #f5f3ff;
  --radius: 12px;
  --shadow: 0 1px 2px rgba(15,23,42,0.03), 0 4px 16px rgba(15,23,42,0.03);
  --pop-shadow: 0 16px 40px rgba(15,23,42,0.14), 0 2px 8px rgba(15,23,42,0.06);
}}
body.dark {{
  --bg: #0b0f17;
  --surface: #111827;
  --surface-2: #161f30;
  --surface-hover: #1b263b;
  --th-bg: #141c2c;
  --ink: #f8fafc;
  --ink-2: #cbd5e1;
  --muted: #8b9bb4;
  --muted-2: #64748b;
  --line: #1f293d;
  --line-soft: #172033;
  --brand: #3b82f6;
  --brand-soft: rgba(59,130,246,0.16);
  --brand-border: rgba(59,130,246,0.35);
  --up: #ff4d4f;
  --up-soft: rgba(255,77,79,0.14);
  --down: #00d26a;
  --down-soft: rgba(0,210,106,0.14);
  --amber: #fbbf24;
  --amber-soft: rgba(251,191,36,0.14);
  --purple: #a78bfa;
  --purple-soft: rgba(167,139,250,0.16);
  --shadow: 0 2px 12px rgba(0,0,0,0.35);
  --pop-shadow: 0 18px 44px rgba(0,0,0,0.7);
}}
* {{ box-sizing: border-box; }}
body {{
  margin: 0; background: var(--bg); color: var(--ink);
  font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Segoe UI", sans-serif;
  font-size: 13.5px; line-height: 1.5; -webkit-font-smoothing: antialiased;
}}
.num {{ font-variant-numeric: tabular-nums; font-family: "Inter", -apple-system, ui-monospace, Menlo, Consolas, "Microsoft YaHei", sans-serif; }}
.muted {{ color: var(--muted); }}
.wrap {{ max-width: 1400px; margin: 0 auto; padding: 0 20px; }}

/* 1. 大厂单行全局顶栏（富途 / Linear / TradingView 融合） */
.topbar {{
  position: sticky; top: 0; z-index: 120;
  background: rgba(255,255,255,0.88); backdrop-filter: blur(12px);
  border-bottom: 1px solid var(--line);
}}
body.dark .topbar {{ background: rgba(17,24,39,0.9); }}
.topbar-in {{
  display: flex; align-items: center; justify-content: space-between; gap: 16px; height: 56px;
}}
.tb-brand {{ display: flex; align-items: center; gap: 18px; flex: 1 1 0; min-width: 0; overflow: hidden; }}
.logo {{ display: inline-flex; align-items: center; gap: 9px; font-weight: 800; font-size: 16px; letter-spacing: -0.02em; color: var(--ink); white-space: nowrap; flex: none; }}
.logo-mark {{
  width: 28px; height: 28px; border-radius: 8px;
  background: linear-gradient(135deg, #2563eb, #1d4ed8); color: #fff;
  display: inline-flex; align-items: center; justify-content: center; font-size: 14px; font-weight: 900;
  box-shadow: 0 2px 6px rgba(37,99,235,0.28);
}}
.nav-tabs {{ display: flex; align-items: center; gap: 2px; overflow-x: auto; scrollbar-width: none; min-width: 0; flex: 1 1 auto; }}
.nav-tabs::-webkit-scrollbar {{ display: none; }}
.ntab {{
  border: none; background: transparent; color: var(--muted); font-family: inherit;
  font-size: 13.5px; font-weight: 600; padding: 7px 12px; border-radius: 8px;
  cursor: pointer; white-space: nowrap; transition: all .14s;
}}
.ntab:hover {{ color: var(--ink); background: var(--surface-2); }}
.ntab.active {{ color: var(--brand); background: var(--brand-soft); font-weight: 700; }}

.tb-search {{
  flex: 1 1 260px; max-width: 330px; min-width: 200px; position: relative; display: flex; align-items: center;
}}
.tb-search input {{
  width: 100%; height: 36px; padding: 0 38px 0 34px; border-radius: 10px;
  border: 1px solid var(--line); background: var(--surface-2); color: var(--ink);
  font-size: 13px; outline: none; transition: all .15s;
}}
.tb-search input:focus {{ border-color: var(--brand); background: var(--surface); box-shadow: 0 0 0 3px var(--brand-soft); }}
.tb-search-ic {{ position: absolute; left: 11px; color: var(--muted-2); font-size: 13px; pointer-events: none; }}
.tb-kbd {{
  position: absolute; right: 10px; font-size: 11px; color: var(--muted-2);
  border: 1px solid var(--line); border-radius: 5px; padding: 0 5px; line-height: 18px;
  pointer-events: none; background: var(--surface);
}}

.tb-actions {{ display: flex; align-items: center; gap: 8px; flex-shrink: 0; }}
.seg {{
  display: inline-flex; padding: 3px; border-radius: 9px; background: var(--surface-2);
  border: 1px solid var(--line); gap: 2px;
}}
.seg-item {{
  border: none; background: transparent; color: var(--muted); font-family: inherit;
  font-size: 12.5px; font-weight: 600; padding: 4px 10px; border-radius: 6px;
  cursor: pointer; white-space: nowrap; transition: all .14s;
}}
.seg-item:hover {{ color: var(--ink); }}
.seg-item.active {{ background: var(--surface); color: var(--ink); font-weight: 700; box-shadow: 0 1px 3px rgba(15,23,42,0.08); }}
body.dark .seg-item.active {{ background: var(--brand); color: #fff; }}

.icon-btn {{
  height: 34px; padding: 0 11px; border-radius: 9px; border: 1px solid var(--line);
  background: var(--surface); color: var(--ink-2); font-family: inherit;
  font-size: 12.5px; font-weight: 600; cursor: pointer; white-space: nowrap; transition: all .14s;
}}
.icon-btn:hover {{ border-color: var(--brand); color: var(--brand); }}
.idx-tools {{ margin-left: auto; display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }}
.idx-tools .icon-btn {{ height: 30px; padding: 0 9px; font-size: 12px; }}
.idx-tools .seg {{ padding: 2px; }}
.idx-tools .seg-item {{ font-size: 12px; padding: 3px 8px; }}

/* 2. 先选持有周期，再看建议分类 */
.hz-pick {{ background: var(--surface); border: 1px solid var(--line); border-radius: 16px; padding: 14px 16px 12px; margin: 14px 0 12px; box-shadow: var(--shadow); }}
.hz-pick-head {{ display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin-bottom: 10px; }}
.hz-pick-title {{ font-size: 15.5px; font-weight: 800; color: var(--ink); }}
.hz-pick-sub {{ font-size: 12px; color: var(--muted); margin-top: 3px; line-height: 1.65; }}
.hz-opts {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }}
.hz-opt {{ --hzc: var(--brand); --hzcbg: var(--brand-soft); display: flex; align-items: center; gap: 10px; width: 100%; padding: 11px 12px; border: 1px solid var(--line); border-radius: 12px; background: var(--surface-2); color: var(--ink); cursor: pointer; font-family: inherit; text-align: left; transition: all .15s; }}
.hz-opt[data-horizon="short"] {{ --hzc: #dc2626; --hzcbg: #fef2f2; }}
.hz-opt[data-horizon="mid"] {{ --hzc: #2563eb; --hzcbg: #eff6ff; }}
.hz-opt[data-horizon="long"] {{ --hzc: #059669; --hzcbg: #ecfdf5; }}
.hz-opt:hover {{ border-color: var(--hzc); transform: translateY(-1px); }}
.hz-opt.active {{ border-color: var(--hzc); background: var(--hzcbg); box-shadow: 0 0 0 1px var(--hzc); }}
.hz-opt-ic {{ width: 32px; height: 32px; border-radius: 10px; display: inline-flex; align-items: center; justify-content: center; background: var(--surface); font-size: 16px; flex: none; }}
.hz-opt-tx {{ display: flex; flex-direction: column; gap: 1px; min-width: 0; flex: 1; }}
.hz-opt-tx b {{ font-size: 13.5px; color: var(--ink); }}
.hz-opt-tx small {{ font-size: 11px; color: var(--muted); line-height: 1.45; }}
.hz-opt-go {{ font-size: 11.5px; font-weight: 800; color: var(--muted); white-space: nowrap; }}
.hz-opt.active .hz-opt-go {{ color: var(--hzc); }}
.hz-wait {{ display: flex; align-items: center; gap: 6px; margin-top: 10px; padding: 10px 12px; border: 1px dashed var(--line); border-radius: 10px; background: var(--surface-2); color: var(--muted); font-size: 12.5px; line-height: 1.6; }}
.hz-wait b {{ color: var(--ink); }}
body.dark .hz-opt {{ background: #1e293b; }}
body.dark .hz-opt.active {{ background: rgba(59,130,246,.15); }}
body.dark .hz-opt-tx b {{ color: #f1f5f9; }}
@media (max-width: 760px) {{ .hz-opts {{ grid-template-columns: 1fr; }} .hz-opt-go {{ display: none; }} }}

/* 3. 组合决策信号卡（点哪格筛哪梯队） */
.pulse-grid {{
  display: grid; grid-template-columns: repeat(5, 1fr); gap: 12px; margin: 16px 0 14px;
}}
.pulse-card {{
  background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius);
  padding: 13px 16px; cursor: pointer; text-align: left; font-family: inherit; color: inherit;
  transition: all .15s; position: relative; overflow: hidden; box-shadow: var(--shadow);
}}
.pulse-card:hover {{ border-color: var(--brand-border); transform: translateY(-1px); }}
.pulse-card.active {{ border-color: var(--brand); background: var(--brand-soft); box-shadow: 0 0 0 1px var(--brand); }}
.pulse-top {{ display: flex; align-items: center; justify-content: space-between; font-size: 12px; font-weight: 600; color: var(--muted); }}
.pulse-dot {{ width: 8px; height: 8px; border-radius: 50%; }}
.pulse-val {{ font-size: 24px; font-weight: 800; line-height: 1.2; margin: 4px 0 2px; letter-spacing: -0.02em; }}
.pulse-sub {{ font-size: 11.5px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}

/* 买卖监控：清晰工具栏、搜索与分类快捷入口 */
.mon-head {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }}
.mon-sub {{ font-size: 12.5px; margin-top: 3px; line-height: 1.6; }}
.mon-tools {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }}
.mon-param {{ font-size: 12px; display: inline-flex; align-items: center; gap: 4px; }}
.mon-search-row {{ display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 10px; }}
.mon-search {{ position: relative; flex: 1 1 320px; max-width: 580px; display: flex; align-items: center; }}
.mon-search input {{
  width: 100%; height: 38px; padding: 0 36px 0 34px; border-radius: 10px;
  border: 1px solid var(--line); background: var(--surface-2); color: var(--ink);
  font-size: 13px; outline: none; transition: all .15s;
}}
.mon-search input:focus {{ border-color: var(--brand); background: var(--surface); box-shadow: 0 0 0 3px var(--brand-soft); }}
.mon-search-ic {{ position: absolute; left: 11px; color: var(--muted-2); font-size: 13px; pointer-events: none; }}
#mon-search-clear {{
  position: absolute; right: 7px; width: 24px; height: 24px; border: none; border-radius: 7px;
  background: transparent; color: var(--muted); font-size: 16px; line-height: 1; cursor: pointer;
}}
#mon-search-clear:hover {{ background: var(--line-soft); color: var(--ink); }}
.mon-quick {{ display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 14px; }}
.mon-quick:empty {{ display: none; }}
.mon-kpi {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-bottom: 16px; }}
@media (max-width: 760px) {{
  .mon-kpi {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  .mon-search {{ max-width: none; }}
}}

.ppanel {{ display: none; }}
.ppanel.active {{ display: block; }}
.tools-group {{ margin-top:18px; }}
.tools-group-head {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 9px; }}
.tools-icon {{ width: 24px; height: 24px; border-radius: 8px; display: inline-flex; align-items: center; justify-content: center; background: var(--brand-soft); font-size: 13px; }}
.tools-group-title {{ font-size: 14px; font-weight: 800; color: var(--ink); }}
.tools-hero {{ display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap; margin-top:12px; padding:11px 14px; border-radius:11px; background:var(--brand-soft); border:1px solid var(--brand-border); font-size:12.5px; line-height:1.7; color:var(--ink-2); }}
.quant-entry {{ display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap; margin:12px 0 2px; padding:12px 16px; border-radius:14px; background:linear-gradient(135deg,#071b34 0%,#0b3b5e 55%,#0f766e 100%); color:#fff; box-shadow:0 8px 22px rgba(15,23,42,.14); }}
.quant-entry .qe-main {{ display:flex; align-items:center; gap:9px; flex-wrap:wrap; min-width:0; }}
.quant-entry .qe-badge {{ display:inline-flex; align-items:center; font-size:10.5px; font-weight:800; padding:2px 8px; border-radius:999px; background:rgba(52,211,153,.18); border:1px solid rgba(52,211,153,.35); color:#a7f3d0; white-space:nowrap; }}
.quant-entry b {{ font-size:15px; font-weight:800; color:#fff; white-space:nowrap; }}
.quant-entry .qe-desc {{ font-size:12px; color:#cbd5e1; line-height:1.6; }}
.quant-entry .qe-btn {{ display:inline-flex; align-items:center; justify-content:center; gap:5px; padding:8px 14px; border-radius:9px; font-size:12.5px; font-weight:800; background:#10b981; color:#052e16; text-decoration:none; white-space:nowrap; flex:none; }}
.quant-entry .qe-btn:hover {{ background:#34d399; }}
@media(max-width:760px) {{ .quant-entry {{ padding:11px 12px; align-items:flex-start; }} .quant-entry .qe-main {{ gap:5px 8px; }} .quant-entry .qe-desc {{ flex-basis:100%; font-size:11.5px; }} .quant-entry .qe-btn {{ width:100%; }} }}
.tools-more {{ margin-top:18px; border:1px solid var(--line); border-radius:12px; background:var(--surface-2); padding:0 14px; }}
.tools-more summary {{ cursor:pointer; padding:11px 0; font-size:13px; font-weight:700; color:var(--muted); }}
.tools-more-grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(230px,1fr)); gap:8px; padding:0 0 12px; }}
.tools-more-grid a {{ display:flex; flex-direction:column; gap:2px; text-decoration:none; color:inherit; padding:8px 10px; border-radius:9px; background:var(--surface); border:1px solid var(--line); }}
.tools-more-grid a:hover {{ border-color:var(--brand); }}
.tools-more-grid b {{ font-size:12.5px; color:var(--ink); }}
.tools-more-grid span {{ font-size:11.5px; color:var(--muted); line-height:1.5; }}

/* 3. 克制清晰的筛选控制带（无重复、层级分明） */
.filter-bar {{
  background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius);
  padding: 12px 16px; margin-bottom: 12px; box-shadow: var(--shadow);
  display: flex; flex-direction: column; gap: 10px;
}}
.fb-row {{ display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }}
.fb-left, .fb-right {{ display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }}

/* 市场主选择 + A股板块二级联动 */
.mkt-group {{ display: flex; flex-direction: column; gap: 7px; }}
.mkt-pills {{ display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }}
.mpill {{
  border: 1px solid var(--line); background: var(--surface); color: var(--ink-2);
  padding: 5px 12px; border-radius: 8px; font-size: 12.5px; font-weight: 600;
  cursor: pointer; transition: all .13s; white-space: nowrap;
}}
.mpill:hover {{ border-color: var(--brand-border); color: var(--brand); }}
.mpill.active {{ background: var(--ink); color: #fff; border-color: var(--ink); }}
body.dark .mpill.active {{ background: var(--brand); border-color: var(--brand); }}
.mpill-ah.active {{ background: var(--brand-soft); color: var(--brand); border-color: var(--brand); }}

.aboard-strip {{
  display: inline-flex; align-items: center; gap: 5px; flex-wrap: wrap;
  padding: 4px 8px; border-radius: 8px; background: var(--brand-soft);
  border: 1px solid var(--brand-border); transition: opacity .15s;
}}
.aboard-strip.dimmed {{ opacity: 0.45; background: var(--surface-2); border-color: var(--line); }}
.aboard-title {{ font-size: 11.5px; font-weight: 700; color: var(--brand); margin-right: 2px; }}
.aboard-strip.dimmed .aboard-title {{ color: var(--muted); }}
.sub-pill {{
  border: none; background: transparent; color: var(--ink-2);
  padding: 3px 9px; border-radius: 6px; font-size: 12px; font-weight: 600;
  cursor: pointer; transition: all .12s; white-space: nowrap;
}}
.sub-pill:hover {{ background: rgba(37,99,235,0.1); color: var(--brand); }}
.sub-pill.active {{ background: var(--brand); color: #fff; }}

/* 打分区间 + 排序 + 列密度 */
.score-pill {{
  display: inline-flex; align-items: center; gap: 5px; flex-wrap: wrap;
  padding: 4px 10px; border-radius: 9px; background: var(--surface-2); border: 1px solid var(--line);
}}
.score-inp {{
  width: 48px; height: 24px; padding: 0 6px; border-radius: 6px; border: 1px solid var(--line);
  background: var(--surface); color: var(--ink); font-size: 12px; text-align: center; outline: none;
}}
.score-inp:focus {{ border-color: var(--brand); }}
.sp-btn {{
  border: none; background: transparent; color: var(--muted); padding: 3px 7px;
  border-radius: 6px; font-size: 11.5px; font-weight: 600; cursor: pointer;
}}
.sp-btn:hover {{ color: var(--brand); background: var(--brand-soft); }}
.sp-btn.active {{ background: var(--brand); color: #fff; }}

.sort-sel {{
  height: 32px; padding: 0 10px; border-radius: 8px; border: 1px solid var(--line);
  background: var(--surface); color: var(--ink); font-size: 12.5px; font-weight: 600; cursor: pointer; outline: none;
}}

/* 已启用筛选条件栏 */
.chips-bar {{
  display: none; align-items: center; gap: 6px; flex-wrap: wrap;
  padding-top: 8px; border-top: 1px solid var(--line-soft);
}}
.chips-bar.show {{ display: flex; }}
.fchip {{
  display: inline-flex; align-items: center; gap: 5px; padding: 2px 9px; border-radius: 999px;
  font-size: 11.5px; font-weight: 600; background: var(--brand-soft); color: var(--brand);
  border: 1px solid var(--brand-border);
}}
.fchip button {{ border: none; background: transparent; color: inherit; cursor: pointer; font-weight: 800; padding: 0 2px; font-size: 13px; line-height: 1; }}
.reset-btn {{ border: none; background: transparent; color: var(--up); font-size: 12px; font-weight: 700; cursor: pointer; padding: 2px 6px; }}
.reset-btn:hover {{ text-decoration: underline; }}

/* 4. 列表工作区（精简决策模式 vs 同花顺全列模式） */
.table-card {{
  background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius);
  box-shadow: var(--shadow); overflow: hidden;
}}
.table-meta {{
  display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap;
  padding: 9px 16px; border-bottom: 1px solid var(--line-soft); background: var(--surface);
  font-size: 12px; color: var(--muted);
}}
.table-scroll {{ overflow-x: auto; max-height: 74vh; overflow-y: auto; }}
table.fin-table {{ width: 100%; border-collapse: separate; border-spacing: 0; font-size: 13px; }}
table.fin-table thead th {{
  position: sticky; top: 0; z-index: 20; background: var(--th-bg);
  color: var(--muted); font-weight: 700; font-size: 12px; padding: 10px 12px;
  border-bottom: 1px solid var(--line); white-space: nowrap; text-align: right; user-select: none;
}}
table.fin-table.dense thead th {{ padding: 8px 8px; }}
table.fin-table thead th.left {{ text-align: left; }}
table.fin-table thead th.center {{ text-align: center; }}

.th-in {{ display: inline-flex; align-items: center; gap: 3px; }}
.th-sort {{ cursor: pointer; display: inline-flex; align-items: center; gap: 2px; }}
.th-sort:hover {{ color: var(--ink); }}
th.sort-active .th-sort {{ color: var(--brand); }}
.sort-arrow {{ font-size: 10px; }}

/* Excel 下拉漏斗按钮 */
.xf-btn {{
  display: inline-flex; align-items: center; justify-content: center;
  width: 18px; height: 18px; border-radius: 5px; border: 1px solid transparent;
  background: transparent; color: var(--muted-2); cursor: pointer; font-size: 10px; padding: 0;
  transition: all .12s;
}}
.xf-btn:hover {{ background: var(--surface); border-color: var(--line); color: var(--ink); }}
.xf-btn.filtered {{ background: var(--brand); color: #fff; border-color: var(--brand); }}

/* 全列模式冻结左侧 */
table.fin-table.dense .st-1 {{ position: sticky; left: 0; z-index: 10; background: inherit; width: 38px; min-width: 38px; }}
table.fin-table.dense .st-2 {{ position: sticky; left: 38px; z-index: 10; background: inherit; width: 90px; min-width: 90px; }}
table.fin-table.dense .st-3 {{ position: sticky; left: 128px; z-index: 10; background: inherit; width: 130px; min-width: 130px; box-shadow: 2px 0 6px -2px rgba(15,23,42,0.08); }}
table.fin-table.dense thead th.st-1,
table.fin-table.dense thead th.st-2,
table.fin-table.dense thead th.st-3 {{ z-index: 30; background: var(--th-bg); }}

table.fin-table tbody tr {{ background: var(--surface); cursor: pointer; transition: background .1s; }}
table.fin-table tbody tr:hover {{ background: var(--surface-hover); }}
table.fin-table.dense tbody tr:nth-child(even) {{ background: var(--surface-2); }}
table.fin-table.dense tbody tr:hover {{ background: var(--surface-hover); }}

table.fin-table tbody td {{
  padding: 12px 12px; border-bottom: 1px solid var(--line-soft);
  white-space: nowrap; text-align: right; vertical-align: middle;
}}
table.fin-table.dense tbody td {{ padding: 8px 8px; }}
table.fin-table tbody tr:last-child td {{ border-bottom: none; }}
table.fin-table tbody td.left {{ text-align: left; }}
table.fin-table tbody td.center {{ text-align: center; }}

/* 富途/雪球式两行层次排版 */
.cell-main {{ font-weight: 700; color: var(--ink); line-height: 1.3; }}
.cell-sub {{ font-size: 11.5px; color: var(--muted); line-height: 1.3; margin-top: 2px; }}

.stock-title {{ display: inline-flex; align-items: center; gap: 6px; }}
.stock-name {{ font-size: 14px; font-weight: 800; color: var(--ink); text-decoration: none; }}
.stock-name:hover {{ color: var(--brand); }}
.btag {{
  display: inline-flex; align-items: center; justify-content: center;
  padding: 0 4px; height: 16px; border-radius: 4px; font-size: 10px; font-weight: 800;
  background: var(--amber-soft); color: var(--amber);
}}
.btag-star {{ background: rgba(234,88,12,0.13); color: #ea580c; }}
.btag-chi {{ background: rgba(2,132,199,0.13); color: #0284c7; }}
.btag-hk {{ background: var(--purple-soft); color: var(--purple); }}
.btag-us {{ background: var(--brand-soft); color: var(--brand); }}

.ah-tag {{
  font-size: 10px; font-weight: 800; padding: 1px 5px; border-radius: 4px;
  background: var(--brand-soft); color: var(--brand); text-decoration: none;
  border: 1px solid var(--brand-border);
}}
.ah-tag:hover {{ background: var(--brand); color: #fff; }}

.ind-tag {{
  display: inline-block; max-width: 122px; overflow: hidden; text-overflow: ellipsis;
  font-size: 12px; font-weight: 500; color: var(--ink-2);
  padding: 3px 8px; border-radius: 6px; background: var(--surface-2); border: 1px solid var(--line);
}}

/* 价格与涨跌柔和徽章 */
.up {{ color: var(--up); font-weight: 700; }}
.down {{ color: var(--down); font-weight: 700; }}
.flat {{ color: var(--muted); }}
.chg-badge {{
  display: inline-block; padding: 1px 6px; border-radius: 5px; font-size: 11.5px; font-weight: 700;
}}
.chg-up {{ background: var(--up-soft); color: var(--up); }}
.chg-down {{ background: var(--down-soft); color: var(--down); }}
.chg-flat {{ background: var(--surface-2); color: var(--muted); }}

/* 可视化综合评分条（大厂核心可读性设计） */
.score-box {{ display: inline-flex; align-items: center; gap: 10px; }}
.score-col {{ text-align: right; }}
.score-num {{ font-size: 15.5px; font-weight: 800; line-height: 1.1; }}
.score-bar {{ width: 48px; height: 5px; border-radius: 99px; background: var(--line); overflow: hidden; margin-top: 4px; margin-left: auto; }}
.score-fill {{ height: 100%; border-radius: 99px; }}
.r-pill {{
  display: inline-flex; align-items: center; padding: 3px 8px; border-radius: 6px;
  font-size: 11.5px; font-weight: 700; white-space: nowrap;
}}

/* 直白中文风险小标（替代晦涩纯emoji） */
.risk-tag {{
  display: inline-flex; align-items: center; padding: 1px 6px; border-radius: 4px;
  font-size: 10.5px; font-weight: 700; margin-left: 5px; vertical-align: middle;
}}
.risk-hot {{ background: var(--amber-soft); color: var(--amber); }}
.risk-rf {{ background: var(--up-soft); color: var(--up); }}

/* 技术面多空微标签（遵循 A/港股红涨看多、绿跌看空惯例） */
.t-pill {{
  display: inline-flex; align-items: center; padding: 2px 6px; border-radius: 5px;
  font-size: 11px; font-weight: 700; white-space: nowrap; line-height: 1.35;
}}
.t-bull {{ background: var(--up-soft); color: var(--up); }}
.t-bear {{ background: var(--down-soft); color: var(--down); }}
.t-warn {{ background: var(--amber-soft); color: var(--amber); }}
.t-neu  {{ background: var(--surface-2); color: var(--ink-2); border: 1px solid var(--line); }}

.go-btn {{
  display: inline-flex; align-items: center; gap: 2px; padding: 5px 10px; border-radius: 7px;
  font-size: 12px; font-weight: 700; color: var(--brand); background: var(--brand-soft);
  text-decoration: none; transition: all .13s;
}}
.go-btn:hover {{ background: var(--brand); color: #fff; }}

/* 5. 精致卡片视图（大厂 3 列布局） */
.card-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; }}
.s-card {{
  background: var(--surface); border: 1px solid var(--line); border-radius: 14px;
  padding: 16px 18px; display: flex; flex-direction: column; gap: 12px;
  box-shadow: var(--shadow); cursor: pointer; transition: all .15s;
}}
.s-card:hover {{ border-color: var(--brand); transform: translateY(-2px); }}
.s-card-metrics {{
  display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px;
  padding: 10px 12px; border-radius: 10px; background: var(--surface-2); border: 1px solid var(--line-soft);
}}
.sm-k {{ font-size: 11px; color: var(--muted); }}
.sm-v {{ font-size: 13px; font-weight: 700; margin-top: 2px; }}

/* 对比专题与四象限 */
.cmp-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; margin-top: 14px; }}
.cmp-card {{
  display: flex; flex-direction: column; gap: 8px; text-decoration: none; color: inherit;
  background: var(--surface); border: 1px solid var(--line); border-radius: 14px;
  padding: 18px 20px; box-shadow: var(--shadow); transition: all .15s;
}}
.cmp-card:hover {{ border-color: var(--brand); transform: translateY(-2px); }}
.pill {{ display: inline-flex; padding: 2px 8px; border-radius: 999px; font-size: 11.5px; font-weight: 700; }}
.pill-blue {{ background: var(--brand-soft); color: var(--brand); }}
.pill-purple {{ background: var(--purple-soft); color: var(--purple); }}
.cmp-title {{ font-size: 15px; font-weight: 800; color: var(--ink); }}
.cmp-cta {{ font-size: 12.5px; font-weight: 700; color: var(--brand); margin-top: auto; }}
.panel {{ background: var(--surface); border: 1px solid var(--line); border-radius: 14px; padding: 20px 22px; box-shadow: var(--shadow); margin-top: 14px; }}

/* Excel 浮动列筛选弹窗 */
.xl-pop {{
  display: none; position: fixed; z-index: 300; width: 270px;
  background: var(--surface); border: 1px solid var(--line); border-radius: 12px;
  box-shadow: var(--pop-shadow); padding: 11px; color: var(--ink);
}}
.xl-pop.open {{ display: block; }}
.xl-head {{ display: flex; justify-content: space-between; align-items: center; padding-bottom: 8px; margin-bottom: 8px; border-bottom: 1px solid var(--line-soft); font-weight: 800; font-size: 13px; }}
.xl-sort-row {{ display: grid; grid-template-columns: 1fr 1fr; gap: 6px; margin-bottom: 8px; }}
.xl-btn {{ border: 1px solid var(--line); background: var(--surface-2); color: var(--ink-2); padding: 5px 8px; border-radius: 7px; font-size: 12px; font-weight: 600; cursor: pointer; }}
.xl-btn:hover {{ border-color: var(--brand); color: var(--brand); }}
.xl-btn.primary {{ background: var(--brand); color: #fff; border-color: var(--brand); }}
.xl-search {{ width: 100%; padding: 6px 9px; border-radius: 7px; border: 1px solid var(--line); background: var(--surface-2); color: var(--ink); font-size: 12.5px; outline: none; margin-bottom: 6px; }}
.xl-search:focus {{ border-color: var(--brand); background: var(--surface); }}
.xl-tools {{ display: flex; gap: 10px; font-size: 11.5px; margin-bottom: 6px; }}
.xl-link {{ border: none; background: transparent; color: var(--brand); cursor: pointer; padding: 0; font-weight: 600; }}
.xl-list {{ max-height: 210px; overflow-y: auto; border: 1px solid var(--line-soft); border-radius: 8px; padding: 4px; background: var(--surface-2); }}
.xl-item {{ display: flex; align-items: center; justify-content: space-between; gap: 6px; padding: 5px 6px; border-radius: 6px; font-size: 12px; cursor: pointer; }}
.xl-item:hover {{ background: var(--surface-hover); }}
.xl-item label {{ display: flex; align-items: center; gap: 6px; cursor: pointer; flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
.xl-num-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 6px; margin: 6px 0 8px; }}
.xl-num-inp {{ width: 100%; padding: 6px 8px; border-radius: 7px; border: 1px solid var(--line); background: var(--surface-2); color: var(--ink); font-size: 12.5px; outline: none; }}
.xl-num-inp:focus {{ border-color: var(--brand); }}
.xl-presets {{ display: flex; flex-wrap: wrap; gap: 5px; margin-bottom: 8px; }}
.xl-chip {{ border: 1px solid var(--line); background: var(--surface-2); color: var(--ink-2); padding: 3px 8px; border-radius: 999px; font-size: 11.5px; font-weight: 600; cursor: pointer; }}
.xl-chip:hover {{ border-color: var(--brand); color: var(--brand); background: var(--brand-soft); }}
.xl-foot {{ display: flex; justify-content: space-between; align-items: center; gap: 6px; padding-top: 8px; margin-top: 8px; border-top: 1px solid var(--line-soft); }}

.empty-box {{ padding: 48px 20px; text-align: center; color: var(--muted); }}
.footer {{
  margin: 18px 0 36px; padding: 13px 18px; background: var(--surface); border: 1px solid var(--line);
  border-radius: var(--radius); font-size: 12px; color: var(--muted); line-height: 1.75;
}}
@media (max-width: 1120px) {{
  .pulse-grid {{ grid-template-columns: repeat(3, 1fr); }}
  .card-grid, .cmp-grid {{ grid-template-columns: repeat(2, 1fr); }}
  .topbar-in {{ gap: 10px; }}
  .tb-search {{ max-width: 230px; min-width: 170px; }}
}}
@media (max-width: 760px) {{
  .topbar-in {{ height: auto; padding: 10px 0; flex-wrap: wrap; }}
  .tb-brand {{ flex: 1 1 100%; overflow: visible; }}
  .nav-tabs {{ width: 100%; }}
  .tb-actions {{ order: 2; margin-left: auto; }}
  .tb-search {{ order: 3; flex-basis: 100%; max-width: 100%; min-width: 0; }}
  .pulse-grid {{ grid-template-columns: repeat(2, 1fr); }}
  .card-grid, .cmp-grid {{ grid-template-columns: 1fr; }}
}}
</style>
</head>
<body>

<!-- 1. 大厂单行全局顶栏（导航 + 搜索 + 列表/卡片视图 + 深浅盘面） -->
<header class="topbar">
  <div class="wrap topbar-in">
    <div class="tb-brand">
      <div class="logo"><span class="logo-mark">A</span>AlphaScope</div>
      <nav class="nav-tabs" role="tablist">
        <button class="ntab active" data-ptab="stocks">自选看盘</button>
        <button class="ntab" data-ptab="monitor">📡 买卖监控 <span id="mon-badge" class="ah-tag" style="margin-left:3px;">0</span></button>
        <button class="ntab" data-ptab="tools">🧰 投研工具</button>
        <button class="ntab" data-ptab="sector">🧭 板块研究</button>
      </nav>
    </div>

    <div class="tb-search">
      <span class="tb-search-ic">🔍</span>
      <input id="search-box" type="search" placeholder="搜索股票：名称 / 6位代码；回车查全市场" title="输入即筛选当前自选池；按回车或点击右侧「搜索股票」可查询任意 A/港/美股（Ctrl/⌘+K）" />
      <span class="tb-kbd">/</span>
    </div>

    <div class="tb-actions">
      <a class="icon-btn" href="cloud_report.html" style="text-decoration:none;" title="输入任意 A/港/美股，云端自动生成完整研报并更新门户">☁️ 云端研报</a>
      <a class="icon-btn" href="quant_center.html" target="_blank" rel="noopener" style="text-decoration:none;color:#065f46;border-color:#a7f3d0;background:#ecfdf5;" title="打开独立的量化模拟中心窗口：模拟盘、策略验证与实盘接入">📈 量化模拟</a>
      <button id="gs-open" class="icon-btn" type="button" title="搜索股票：本地全A目录，池内直达研报，池外任意 A/港/美股现场诊股（Ctrl/⌘+K）">🔎 搜索股票</button>
    </div>
  </div>
</header>

<main class="wrap">
  {quant_entry}
  {tools_panel}
  {sector_panel}
  <!-- 面板 1：自选看盘主工作台 -->
  <div id="pp-stocks" class="ppanel active">
    <!-- 1.5 全球主要指数实时温度条（随8秒行情同步） -->
    <div id="idx-bar" style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin:12px 0 0;padding:8px 14px;border-radius:10px;background:var(--surface);border:1px solid var(--line);font-size:12px;box-shadow:var(--shadow);">
      <span class="muted" style="font-weight:700;">🌍 实时大盘：</span>
      <span id="idx-items" class="num" style="display:flex;gap:14px;flex-wrap:wrap;">加载中...</span>
      <div class="idx-tools">
        <button id="live-toggle" class="icon-btn" type="button" title="每8秒自动拉取腾讯实盘实时行情（A/港/美股，0 Token）">🟢 实时: 开</button>
        <button id="live-refresh" class="icon-btn" type="button" title="立即刷新最新实盘股价">🔄</button>
        <div class="seg" id="view-switch" title="切换列表或卡片视图（自动记忆）">
          <button class="seg-item active" data-view="table">📋 列表</button>
          <button class="seg-item" data-view="cards">🃏 卡片</button>
        </div>
        <button id="theme-toggle" class="icon-btn" type="button" title="切换浅色与同花顺深黑盘面">🌙 深黑盘面</button>
      </div>
    </div>
    <!-- 2. 先选持有周期，再看建议分类（未选周期前不显示买入/卖出建议） -->
    <section class="hz-pick" id="horizon-panel">
      <div class="hz-pick-head">
        <div>
          <div class="hz-pick-title">🎯 先选持有周期，再看操作建议</div>
          <div class="hz-pick-sub">同一只股票，<b>短期博弈、中期波段、长期价值</b>的结论可能完全不同。先点选一个周期，下方才会出现对应的建议分类和数量。</div>
        </div>
        <a class="go-btn" href="horizons.html" style="flex:none;">评分规则与完整榜单 ›</a>
      </div>
      <div class="hz-opts" id="horizon-switch" role="tablist" aria-label="持有周期">
        <button type="button" class="hz-opt" data-horizon="short" role="tab">
          <span class="hz-opt-ic">⚡</span>
          <span class="hz-opt-tx"><b>短期博弈</b><small>3–15 个交易日 · 看动能、量能、回踩点</small></span>
          <span class="hz-opt-go">选这个 ›</span>
        </button>
        <button type="button" class="hz-opt" data-horizon="mid" role="tab">
          <span class="hz-opt-ic">🌊</span>
          <span class="hz-opt-tx"><b>中期波段</b><small>1–6 个月 · 看趋势、业绩、估值</small></span>
          <span class="hz-opt-go">选这个 ›</span>
        </button>
        <button type="button" class="hz-opt" data-horizon="long" role="tab">
          <span class="hz-opt-ic">🏛️</span>
          <span class="hz-opt-tx"><b>长期价值</b><small>1–3 年 · 看质地、安全边际、回报</small></span>
          <span class="hz-opt-go">选这个 ›</span>
        </button>
      </div>
      <div class="hz-wait" id="horizon-wait">👆 请先选择 <b>短期 / 中期 / 长期</b>，选择后这里会出现该周期下的「建议买入 / 等回踩 / 观望 / 回避」分类。</div>
      <div class="pulse-grid" id="rating-cards" style="display:none;margin-top:12px;margin-bottom:2px;"></div>
    </section>

    <!-- 2.5 今日盘中买卖监控速报条（随8秒实时行情动态刷新） -->
    <div id="mon-strip" style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;padding:9px 14px;margin-bottom:12px;border-radius:10px;background:var(--surface);border:1px solid var(--line);box-shadow:var(--shadow);font-size:12.5px;">
      <div id="mon-strip-text" style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;min-width:0;">正在计算今日买卖监控信号...</div>
      <button type="button" class="go-btn" onclick="document.querySelector('.ntab[data-ptab=&quot;monitor&quot;]').click()" style="border:none;cursor:pointer;font-family:inherit;">打开完整监控器 ›</button>
    </div>

    <!-- 3. 市场 + A股板块细分 + 打分区间 + 排序与列模式 -->
    <section class="filter-bar">
      <div class="fb-row">
        <div class="mkt-group">
          <div class="mkt-pills" id="mkt-tabs">
            <button class="mpill active" data-mkt="ALL">全部 <span class="num">{len(stocks)}</span></button>
            <button class="mpill" data-mkt="A">A股 <span class="num">{a_cnt}</span></button>
            <button class="mpill" data-mkt="HK">港股 <span class="num">{hk_cnt}</span></button>
            <button class="mpill" data-mkt="US">美股 <span class="num">{us_cnt}</span></button>
            <button id="ah-only-btn" class="mpill mpill-ah" type="button">⚖️ 仅 A+H <span class="num">{ah_cnt}</span></button>
            <button id="fav-only-btn" class="mpill" type="button" title="只看网页端收藏的自选股（点击列表左侧 ★ 收藏）">⭐ 我的自选 <span id="fav-cnt" class="num">0</span></button>
          </div>
          <div id="aboard-strip" class="aboard-strip">
            <span class="aboard-title">└ A股细分：</span>
            <button class="sub-pill active" data-aboard="ALL">全部A股 <span class="num">{a_cnt}</span></button>
            <button class="sub-pill" data-aboard="sh">沪市 <span class="num">{a_sh_cnt}</span></button>
            <button class="sub-pill" data-aboard="sz">深市 <span class="num">{a_sz_cnt}</span></button>
            <button class="sub-pill" data-aboard="sh_main">沪市主板 <span class="num">{a_main_cnt}</span></button>
            <button class="sub-pill" data-aboard="sz_main">深市主板 <span class="num">{a_sz_main_cnt}</span></button>
            <button class="sub-pill" data-aboard="star">科创板 <span class="num">{a_star_cnt}</span></button>
            <button class="sub-pill" data-aboard="chinext">创业板 <span class="num">{a_chi_cnt}</span></button>
            {bse_btn}
          </div>
        </div>

        <div class="fb-right">
          <div class="score-pill">
            <span class="muted" style="font-size:12px;font-weight:700;">打分</span>
            <input id="score-min" class="score-inp num" type="number" min="0" max="100" placeholder="最低" />
            <span class="muted">–</span>
            <input id="score-max" class="score-inp num" type="number" min="0" max="100" placeholder="最高" />
            <button class="sp-btn active" data-smin="" data-smax="">不限</button>
            <button class="sp-btn" data-smin="70" data-smax="">≥70</button>
            <button class="sp-btn" data-smin="60" data-smax="">≥60</button>
            <button class="sp-btn" data-smin="" data-smax="50">&lt;50</button>
          </div>

          <select id="preset-sort" class="sort-sel" aria-label="快捷排序">
            <option value="overall_score:desc">综合评分 ↓</option>
            <option value="h_short:desc">短期评分 ↓</option>
            <option value="h_mid:desc">中期评分 ↓</option>
            <option value="h_long:desc">长期评分 ↓</option>
            <option value="overall_score:asc">综合评分 ↑</option>
            <option value="tech_score:desc">技术面评分 ↓</option>
            <option value="watchlist_order:asc">自选原顺序 ↑</option>
            <option value="change_pct:desc">今日涨幅 ↓</option>
            <option value="volume_ratio_5d:desc">5日量比异动 ↓</option>
            <option value="rsi14:asc">RSI超卖低位 ↑</option>
            <option value="upside_pct:desc">估值空间 ↓</option>
            <option value="dividend_yield_pct:desc">股息率 ↓</option>
            <option value="roe_pct:desc">ROE ↓</option>
            <option value="pe_ttm:asc">低 PE ↑</option>
          </select>

          <div class="seg" id="density-switch" title="切换精简决策、技术看盘或同花顺全列模式">
            <button class="seg-item active" data-density="clean">精简决策</button>
            <button class="seg-item" data-density="tech">📈 技术看盘</button>
            <button class="seg-item" data-density="dense">同花顺全列</button>
          </div>
        </div>
      </div>

      <!-- 已启用筛选条件汇总条 -->
      <div id="active-chips" class="chips-bar"></div>
    </section>

    <!-- 4A. 列表视图（默认精简决策 9 列零滚动；一键切 16 列同花顺全列） -->
    <section id="table-view" class="table-card">
      <div class="table-meta">
        <span id="count-hint" class="num">共显示 {len(stocks)} 只 · 点击整行进入深度研报，点击列头 <strong>▾</strong> 按 Excel 筛选</span>
        <span id="live-status" class="num">🟢 8s实盘：现价/涨跌/动态PE/空间/持仓盈亏 ｜ 📅 基准日线：{_esc(updated_at)}</span>
      </div>
      <div class="table-scroll">
        <table id="main-table" class="fin-table">
          <thead id="fin-thead"></thead>
          <tbody id="fin-tbody"></tbody>
        </table>
      </div>
    </section>

    <!-- 4B. 卡片视图 -->
    <section id="card-view" class="card-grid" style="display:none;"></section>

    <!-- 4C. 分页条：每页 20 只，避免 644 行一次铺满页面 -->
    <div id="list-pager" class="as-pager"></div>
  </div>

  <!-- 面板 2：今日盘中买卖监控器（随 8s 实时行情动态重算） -->
  <div id="pp-monitor" class="ppanel">
    <div class="panel" style="margin-top:16px;">
      <div class="mon-head">
        <div style="min-width:0;">
          <strong style="font-size:17px;">📡 今日买卖监控</strong>
          <div class="muted mon-sub">8 秒随实盘刷新 · 默认只看重点信号（止损 / 持仓 / 精选买点 / 止盈）｜ 日线基准：{_esc(updated_at)}</div>
        </div>
        <div class="mon-tools">
          <button id="mon-sound-btn" class="icon-btn" type="button" title="触发买入或止损预警时播放提示音">🔇 提示音: 关</button>
          <button id="mon-notify-btn" class="icon-btn" type="button" title="开启后，当有新标的触及买入区间或跌破止损位时弹出浏览器桌面通知">🔔 桌面提醒: 关</button>
          <span id="mon-time" class="muted num" style="font-size:12px;">—</span>
        </div>
      </div>

      <div class="mon-search-row">
        <div class="mon-search">
          <span class="mon-search-ic">🔍</span>
          <input id="mon-search" type="search" placeholder="搜索监控里的股票：名称 / 代码 / 行业 / 信号，例如 招商银行、600036、银行、止损" title="输入即筛选下方全部信号；清空后恢复重点信号" />
          <button id="mon-search-clear" type="button" title="清空搜索" aria-label="清空搜索" style="display:none;">×</button>
        </div>
        <span id="mon-search-summary" class="muted num" style="font-size:12px;"></span>
      </div>

      <div class="mon-control-row">
        <div id="mon-quick" class="mon-quick" role="tablist" aria-label="信号分类"></div>
        <div class="mon-actions">
          <select id="mon-sort" class="mon-sel" title="排序方式" aria-label="排序方式">
            <option value="priority">优先级排序</option>
            <option value="score">综合评分高→低</option>
            <option value="chg">今日涨幅高→低</option>
            <option value="name">股票名称</option>
          </select>
          <select id="mon-pagesize" class="mon-sel" title="每页显示数量" aria-label="每页显示数量">
            <option value="15">每页 15 只</option>
            <option value="30">每页 30 只</option>
            <option value="50">每页 50 只</option>
          </select>
          <details class="mon-thres" id="mon-thres">
            <summary>⚙️ 阈值</summary>
            <div class="mon-thres-body">
              <label class="muted mon-param" title="综合评分达到该分数才进入买入候选（默认 58）">买入评分≥<input id="mon-min-sc" type="number" value="58" min="30" max="90" class="score-inp num" style="width:52px;"></label>
              <label class="muted mon-param" title="20 日乖离率超过该值视为短线过热，不追高（默认 14%）">追高警戒≥<input id="mon-max-b20" type="number" value="14" min="5" max="35" class="score-inp num" style="width:52px;">%</label>
            </div>
          </details>
        </div>
      </div>

      <div id="mon-kpi" class="mon-kpi"></div>
      <div id="mon-count-hint" class="mon-count-hint"></div>
      <div id="mon-boards"></div>
      <div id="mon-pager" class="as-pager mon-pager"></div>

      <!-- 行业板块轮动热力榜：默认折叠，避免干扰信号列表 -->
      <details class="mon-more">
        <summary>🔄 板块轮动参考（领涨 / 热门概念 / 走弱）</summary>
        <div id="sector-rot-box" style="margin-top:10px;"></div>
      </details>
    </div>
  </div>

  <!-- 面板 3：🔍 网页端任意股票即时诊股（0 Token 直连K线与指标计算） -->
  <div id="pp-analyze" class="ppanel">
    <div class="panel" style="margin-top:16px;">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:14px;">
        <div>
          <strong style="font-size:16.5px;">🔍 任意股票即时诊股（A股 / 港股 / 美股）</strong>
          <div class="muted" style="font-size:12.5px;margin-top:2px;">输入代码或中文股名（如 <code>招商银行</code>、<code>300750</code>、<code>01810</code>、<code>NVDA</code>），即时生成 150 日 K 线、技术指标与短线参考。</div>
        </div>
        <button type="button" class="icon-btn" onclick="document.querySelector('.ntab[data-ptab=&quot;stocks&quot;]').click()">← 返回自选看盘</button>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px;">
        <input id="qa-input" type="search" placeholder="输入股票代码或名称，例如：招商银行 / 宁德时代 / 01810 / NVDA" style="flex:1;min-width:240px;height:38px;padding:0 12px;border-radius:9px;border:1px solid var(--line);background:var(--surface-2);color:var(--ink);font-size:13.5px;outline:none;" />
        <button id="qa-run-btn" type="button" class="xl-btn primary" style="padding:0 18px;height:38px;font-size:13.5px;">立即诊股</button>
        <button type="button" class="xl-btn" onclick="runQuickAnalyze('600036')" style="height:38px;">示例：招商银行</button>
        <button type="button" class="xl-btn" onclick="runQuickAnalyze('01810')" style="height:38px;">示例：小米集团</button>
      </div>
      <div id="qa-result">
        <div class="empty-box" style="padding:32px;">输入上方任意股票代码或名称，即可实时生成 150 日 K线+MACD 图表、技术参数与短线买卖点。</div>
      </div>
    </div>
  </div>

  <footer class="footer">
    <strong>看盘说明与免责声明：</strong>涨跌遵循 A/港股红涨绿跌惯例；<strong>A+H</strong> 徽标可直达个股研报内置的「跨市场 A+H 对比」分栏；<strong>防追高</strong> 表示短线 20 日乖离率 ≥ 15%，<strong>排雷×N</strong> 表示触发多项财务风险提示。全部数据源自公开市场接口确定性计算，仅供投研参考，不构成任何投资建议。
  </footer>
</main>

<!-- Excel 风格浮动列头筛选弹窗 -->
<div id="xl-pop" class="xl-pop" role="dialog" aria-label="Excel列筛选器"></div>

<!-- 💼 持仓成本与自定义板块编辑弹窗（本地浏览器存储） -->
<div id="hold-modal" style="display:none;position:fixed;inset:0;z-index:400;background:rgba(15,23,42,0.55);align-items:center;justify-content:center;padding:16px;">
  <div style="width:100%;max-width:410px;background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:18px 20px;box-shadow:var(--pop-shadow);">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
      <strong id="hm-title" style="font-size:15.5px;">💼 录入持仓成本与跟踪板块</strong>
      <button type="button" onclick="closeHoldModal()" style="border:none;background:transparent;font-size:18px;cursor:pointer;color:var(--muted);">×</button>
    </div>
    <div style="display:flex;flex-direction:column;gap:10px;font-size:13px;">
      <label>持仓股数（填 0 或留空则清除持仓）<input id="hm-shares" type="number" min="0" step="100" class="xl-search num" placeholder="例如：1000" style="margin:4px 0 0;" /></label>
      <label>买入均价 / 成本价<input id="hm-cost" type="number" min="0" step="0.01" class="xl-search num" placeholder="例如：215.50" style="margin:4px 0 0;" /></label>
      <label>自定义所属板块/概念（可选，覆盖默认板块轮动口径）
        <select id="hm-sector" class="sort-sel" style="width:100%;margin-top:4px;"><option value="">沿用默认识别板块</option></select>
      </label>
    </div>
    <div style="display:flex;justify-content:space-between;gap:8px;margin-top:16px;">
      <button type="button" class="xl-btn" onclick="clearHoldingItem()">清除持仓</button>
      <div style="display:flex;gap:8px;">
        <button type="button" class="xl-btn" onclick="closeHoldModal()">取消</button>
        <button type="button" class="xl-btn primary" onclick="saveHoldingItem()">保存生效</button>
      </div>
    </div>
  </div>
</div>

<script>
const STOCKS = {json.dumps(stocks, ensure_ascii=False)};
const MARKET_SNAP = {json.dumps(market_snapshot or {}, ensure_ascii=False)};

const COL_META = {{
  board: {{ label: '板块', type: 'cat', sortKey: 'symbol' }},
  name: {{ label: '股票名称', type: 'cat', sortKey: 'name' }},
  industry: {{ label: '行业领域', type: 'cat', sortKey: 'industry' }},
  rating: {{ label: '综合评级', type: 'cat', sortKey: 'rating' }},
  trend_status: {{ label: '技术趋势', type: 'cat', sortKey: 'trend_status' }},
  action_label: {{ label: '操作策略', type: 'cat', sortKey: 'action_label' }},
  price: {{ label: '现价', type: 'num', presets: [['≤20', '', 20], ['20~100', 20, 100], ['≥100', 100, '']] }},
  change_pct: {{ label: '涨跌幅(%)', type: 'num', presets: [['今日上涨 >0', 0.001, ''], ['涨幅≥2%', 2, ''], ['今日下跌 <0', '', -0.001]] }},
  overall_score: {{ label: '综合评分', type: 'num', presets: [['≥70 精选', 70, ''], ['≥60 关注+', 60, ''], ['50~60', 50, 60], ['<50 弱势', '', 50]] }},
  pe_ttm: {{ label: 'PE-TTM', type: 'num', presets: [['0~15 低估', 0.01, 15], ['0~30 合理', 0.01, 30], ['>50 高估', 50, '']] }},
  dividend_yield_pct: {{ label: '股息率(%)', type: 'num', presets: [['≥4% 高息', 4, ''], ['≥2% 稳健', 2, ''], ['<1%', '', 1]] }},
  upside_pct: {{ label: '估值空间(%)', type: 'num', presets: [['≥20% 低估', 20, ''], ['>0% 有空间', 0, ''], ['<0% 溢价', '', 0]] }},
  roe_pct: {{ label: 'ROE(%)', type: 'num', presets: [['≥15% 优质', 15, ''], ['≥10% 达标', 10, ''], ['<5% 偏弱', '', 5]] }},
  profit_yoy_pct: {{ label: '净利同比(%)', type: 'num', presets: [['≥30% 高增', 30, ''], ['>0% 正增长', 0, ''], ['<0% 下滑', '', 0]] }},
  tech_score: {{ label: '技术面评分', type: 'num', presets: [['≥70 强势多头', 70, ''], ['≥55 偏强趋势', 55, ''], ['<45 弱势破位', '', 45]] }},
  top_pattern: {{ label: 'K线形态信号', type: 'cat', sortKey: 'top_pattern' }},
  macd_signal: {{ label: 'MACD状态', type: 'cat', sortKey: 'macd_signal' }},
  kdj_signal: {{ label: 'KDJ状态', type: 'cat', sortKey: 'kdj_signal' }},
  rsi14: {{ label: 'RSI(14)', type: 'num', presets: [['≤35 超卖低位', '', 35], ['40~65 温和强势', 40, 65], ['≥70 超买过热', 70, '']] }},
  boll_status: {{ label: '布林通道', type: 'cat', sortKey: 'boll_status' }},
  bias20_pct: {{ label: '20日乖离率(%)', type: 'num', presets: [['≤-8% 超跌乖离', '', -8], ['-5%~+8% 安全区', -5, 8], ['≥15% 防追高', 15, '']] }},
  volume_ratio_5d: {{ label: '5日量比', type: 'num', presets: [['≥1.5 显著放量', 1.5, ''], ['0.7~1.3 常态量能', 0.7, 1.3], ['≤0.7 缩量地量', '', 0.7]] }},
  obv_status: {{ label: 'OBV能量潮', type: 'cat', sortKey: 'obv_status' }},
  cyq_winner_pct: {{ label: 'CYQ获利盘(%)', type: 'num', presets: [['≥80% 高获利盘', 80, ''], ['25%~75% 良性换手', 25, 75], ['≤15% 超跌筹码', '', 15]] }}
}};

let activeMarket = 'ALL';
let activeABoard = 'ALL';
let activeRating = 'ALL';
let activeHorizon = '';       // '' | 'short' | 'mid' | 'long'：未选择周期前不显示买卖建议
let activeHorizonGrade = 'ALL'; // 'ALL' | 'A' | 'B' | 'C' | 'D'
let activeAHOnly = false;
let activeFavOnly = false;
let activeHoldOnly = false;
let activeView = 'table';
let activeDensity = 'clean';   // 'clean' = 9列精简决策（默认）, 'dense' = 16列同花顺全列
let sortCol = 'overall_score';
let sortDir = 'desc';
let currentPage = 1;
let pageSize = 20;
let lastFilterKey = '';
const colFilters = {{}};
let openPopCol = null;
const favSet = new Set((() => {{ try {{ return JSON.parse(localStorage.getItem('alphascope_favs') || '[]'); }} catch (e) {{ return []; }} }})());
function saveFavs() {{ try {{ localStorage.setItem('alphascope_favs', JSON.stringify(Array.from(favSet))); }} catch (e) {{}} }}
function toggleFav(key, ev) {{
  if (ev) ev.stopPropagation();
  if (favSet.has(key)) favSet.delete(key); else favSet.add(key);
  saveFavs(); renderAll();
}}

// 💼 持仓成本管理 & 自定义细分板块覆盖 (localStorage 持久化)
const holdingsMap = (() => {{ try {{ return JSON.parse(localStorage.getItem('alphascope_holdings') || '{{}}'); }} catch (e) {{ return {{}}; }} }})();
const customSecMap = (() => {{ try {{ return JSON.parse(localStorage.getItem('alphascope_custom_sectors') || '{{}}'); }} catch (e) {{ return {{}}; }} }})();
let editingHoldKey = null;

function saveHoldings() {{
  try {{
    localStorage.setItem('alphascope_holdings', JSON.stringify(holdingsMap));
    localStorage.setItem('alphascope_custom_sectors', JSON.stringify(customSecMap));
  }} catch (e) {{}}
}}

function openHoldModal(key, ev) {{
  if (ev) ev.stopPropagation();
  const s = STOCKS.find(x => x.key === key);
  if (!s) return;
  editingHoldKey = key;
  document.getElementById('hm-title').textContent = `💼 ${{s.name}} (${{s.symbol}}) · 持仓与板块设置`;
  const h = holdingsMap[key] || {{}};
  document.getElementById('hm-shares').value = h.shares || '';
  document.getElementById('hm-cost').value = h.cost || '';
  const sel = document.getElementById('hm-sector');
  if (sel.options.length <= 1 && MARKET_SNAP) {{
    (MARKET_SNAP.all_boards || []).forEach(b => {{
      const o = document.createElement('option');
      o.value = 'B:' + b.n;
      o.textContent = `[行业] ${{b.n}} (${{fmt(b.c,'%',2,true)}})`;
      sel.appendChild(o);
    }});
    (MARKET_SNAP.top_concepts || []).forEach(c => {{
      const o = document.createElement('option');
      o.value = 'C:' + c.name;
      o.textContent = `[热门概念] ${{c.name}} (${{fmt(c.chg_pct,'%',2,true)}})`;
      sel.appendChild(o);
    }});
  }}
  sel.value = customSecMap[key] || '';
  document.getElementById('hold-modal').style.display = 'flex';
}}
function closeHoldModal() {{ document.getElementById('hold-modal').style.display = 'none'; editingHoldKey = null; }}
function saveHoldingItem() {{
  if (!editingHoldKey) return;
  const sh = parseNumInput(document.getElementById('hm-shares').value);
  const co = parseNumInput(document.getElementById('hm-cost').value);
  const sec = document.getElementById('hm-sector').value;
  if (sh && sh > 0 && co && co > 0) holdingsMap[editingHoldKey] = {{ shares: sh, cost: co }};
  else delete holdingsMap[editingHoldKey];
  if (sec) customSecMap[editingHoldKey] = sec;
  else delete customSecMap[editingHoldKey];
  saveHoldings(); closeHoldModal(); renderAll();
}}
function clearHoldingItem() {{
  if (!editingHoldKey) return;
  delete holdingsMap[editingHoldKey];
  delete customSecMap[editingHoldKey];
  saveHoldings(); closeHoldModal(); renderAll();
}}

const ratingLight = {{
  '强烈推荐': 'background:#ecfdf5;color:#059669;',
  '建议买入': 'background:#f0fdf4;color:#15803d;',
  '逢低关注': 'background:#eff6ff;color:#1d4ed8;',
  '中性观望': 'background:#fffbeb;color:#b45309;',
  '谨慎减持': 'background:#fff7ed;color:#c2410c;',
  '回避':     'background:#fef2f2;color:#dc2626;'
}};
const ratingDark = {{
  '强烈推荐': 'background:rgba(16,185,129,0.2);color:#34d399;',
  '建议买入': 'background:rgba(34,197,94,0.2);color:#4ade80;',
  '逢低关注': 'background:rgba(59,130,246,0.2);color:#60a5fa;',
  '中性观望': 'background:rgba(245,158,11,0.2);color:#fbbf24;',
  '谨慎减持': 'background:rgba(249,115,22,0.2);color:#fb923c;',
  '回避':     'background:rgba(239,68,68,0.2);color:#f87171;'
}};
const ratingRank = {{'强烈推荐':6,'建议买入':5,'逢低关注':4,'中性观望':3,'谨慎减持':2,'回避':1}};

// 三视角建议映射：与后端 horizons.py 的 A/B/C/D 分档完全一致
const HORIZON_CFG = {{
  short: {{
    name: '短期博弈', key: 'h_short', win: '3–15 个交易日', color: '#dc2626',
    grades: [
      {{code: 'A', title: '可轻仓博弈', sub: 'A档 · 逢回踩低吸，不追高', color: '#15803d', bg: '#dcfce7'}},
      {{code: 'B', title: '等回踩关注', sub: 'B档 · 等缩量企稳再考虑', color: '#1d4ed8', bg: '#dbeafe'}},
      {{code: 'C', title: '观望不参与', sub: 'C档 · 信号不足，等右侧', color: '#b45309', bg: '#fef3c7'}},
      {{code: 'D', title: '回避 / 减仓', sub: 'D档 · 逢高降低仓位', color: '#b91c1c', bg: '#fee2e2'}}
    ]
  }},
  mid: {{
    name: '中期波段', key: 'h_mid', win: '1–6 个月', color: '#2563eb',
    grades: [
      {{code: 'A', title: '顺势持有', sub: 'A档 · 回踩可加仓', color: '#15803d', bg: '#dcfce7'}},
      {{code: 'B', title: '回踩低吸', sub: 'B档 · 等回踩支撑再买', color: '#1d4ed8', bg: '#dbeafe'}},
      {{code: 'C', title: '观望等待', sub: 'C档 · 等右侧信号', color: '#b45309', bg: '#fef3c7'}},
      {{code: 'D', title: '规避 / 减仓', sub: 'D档 · 反弹降低仓位', color: '#b91c1c', bg: '#fee2e2'}}
    ]
  }},
  long: {{
    name: '长期价值', key: 'h_long', win: '1–3 年', color: '#059669',
    grades: [
      {{code: 'A', title: '长期配置', sub: 'A档 · 质地与价格都合适', color: '#15803d', bg: '#dcfce7'}},
      {{code: 'B', title: '合理持有', sub: 'B档 · 等更好价格再买', color: '#1d4ed8', bg: '#dbeafe'}},
      {{code: 'C', title: '等待回落', sub: 'C档 · 估值偏高，不追', color: '#b45309', bg: '#fef3c7'}},
      {{code: 'D', title: '不具长期价值', sub: 'D档 · 不建议长期持有', color: '#b91c1c', bg: '#fee2e2'}}
    ]
  }}
}};
function hzOf(s, hz) {{ return (s && s['h_' + (hz || activeHorizon)]) || {{}}; }}
function hzGradeOf(s, hz) {{ return String(hzOf(s, hz).grade || 'NA'); }}
function hzGradeCfg(hz, code) {{
  const cfg = HORIZON_CFG[hz] || HORIZON_CFG.mid;
  return (cfg.grades || []).filter(g => g.code === code)[0] || null;
}}
function hzPillHtml(s, isDark) {{
  if (!activeHorizon) return '<span class="r-pill" style="background:var(--surface-2);color:var(--muted);">先选周期</span>';
  const h = hzOf(s, activeHorizon);
  const g = String(h.grade || 'NA');
  const gd = hzGradeCfg(activeHorizon, g);
  if (!gd) return '<span class="r-pill" style="background:var(--surface-2);color:var(--muted);">数据不足</span>';
  const bg = isDark ? 'rgba(148,163,184,.16)' : gd.bg;
  return `<span class="r-pill" style="background:${{bg}};color:${{gd.color}};">${{g}}档 · ${{esc(gd.title)}}</span>`;
}}
function hzActionText(s) {{
  const h = activeHorizon ? hzOf(s, activeHorizon) : null;
  return (h && h.plan) ? h.plan : (s.action_label || '—');
}}
function renderHorizonCards() {{
  const wrap = document.getElementById('rating-cards');
  const wait = document.getElementById('horizon-wait');
  if (!wrap || !wait) return;
  document.querySelectorAll('#horizon-switch .hz-opt').forEach(b => {{
    const on = b.dataset.horizon === activeHorizon;
    b.classList.toggle('active', on);
    b.setAttribute('aria-selected', on ? 'true' : 'false');
  }});
  if (!activeHorizon) {{
    wrap.style.display = 'none';
    wrap.innerHTML = '';
    wait.style.display = 'flex';
    return;
  }}
  const cfg = HORIZON_CFG[activeHorizon] || HORIZON_CFG.mid;
  const rows = STOCKS.map(s => hzOf(s, activeHorizon)).filter(h => h && h.score !== null && h.score !== undefined && !Number.isNaN(Number(h.score)));
  const nAll = rows.length;
  const avg = nAll ? rows.reduce((a, h) => a + Number(h.score), 0) / nAll : 0;
  let html = `<button type="button" class="pulse-card ${{activeHorizonGrade === 'ALL' ? 'active' : ''}}" data-grade="ALL">`
    + `<div class="pulse-top"><span>${{cfg.name}} · 全部</span><span class="pulse-dot" style="background:${{cfg.color}};"></span></div>`
    + `<div class="pulse-val num" style="color:${{cfg.color}};">${{nAll}} <span style="font-size:13px;font-weight:600;color:var(--muted);">只</span></div>`
    + `<div class="pulse-sub num">平均 ${{avg.toFixed(1)}} 分 · 点下方分类筛选</div></button>`;
  cfg.grades.forEach(g => {{
    const cnt = rows.filter(h => String(h.grade || 'NA') === g.code).length;
    const on = activeHorizonGrade === g.code;
    html += `<button type="button" class="pulse-card ${{on ? 'active' : ''}}" data-grade="${{g.code}}" title="${{esc(g.sub)}}">`
      + `<div class="pulse-top"><span>${{g.code}}档 · ${{g.title}}</span><span class="pulse-dot" style="background:${{g.color}};"></span></div>`
      + `<div class="pulse-val num" style="color:${{g.color}};">${{cnt}} <span style="font-size:13px;font-weight:600;color:var(--muted);">只</span></div>`
      + `<div class="pulse-sub">${{esc(g.sub)}}</div></button>`;
  }});
  wrap.innerHTML = html;
  wrap.style.display = 'grid';
  wait.style.display = 'none';
  wrap.querySelectorAll('.pulse-card').forEach(btn => {{
    btn.addEventListener('click', () => {{
      activeHorizonGrade = btn.dataset.grade || 'ALL';
      renderHorizonCards();
      renderAll();
    }});
  }});
}}
function setHorizon(hz) {{
  activeHorizon = (hz && HORIZON_CFG[hz]) ? hz : '';
  activeHorizonGrade = 'ALL';
  const ps = document.getElementById('preset-sort');
  if (activeHorizon) {{
    sortCol = 'h_' + activeHorizon;
    sortDir = 'desc';
    if (ps) ps.value = sortCol + ':desc';
  }} else {{
    sortCol = 'overall_score';
    sortDir = 'desc';
    if (ps) ps.value = 'overall_score:desc';
  }}
  renderHorizonCards();
  renderAll();
}}

function esc(str) {{
  return String(str ?? '').replace(/[&<>"']/g, m => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[m]));
}}
function fmt(v, suf='', d=1, signed=false) {{
  if (v === null || v === undefined || Number.isNaN(Number(v))) return '—';
  const n = Number(v);
  return (signed && n > 0 ? '+' : '') + n.toFixed(d) + suf;
}}
function parseNumInput(val) {{
  const s = String(val ?? '').trim();
  if (!s) return null;
  const n = Number(s);
  return Number.isNaN(n) ? null : n;
}}
function matchRating(r) {{
  if (activeRating === 'ALL') return true;
  if (activeRating === 'BUY') return r === '强烈推荐' || r === '建议买入';
  if (activeRating === 'SELL') return r === '谨慎减持' || r === '回避';
  return r === activeRating;
}}
function scoreHex(sc, dark) {{
  if (sc >= 67) return dark ? '#4ade80' : '#16a34a';
  if (sc >= 56) return dark ? '#60a5fa' : '#2563eb';
  if (sc >= 45) return dark ? '#fbbf24' : '#d97706';
  return dark ? '#f87171' : '#dc2626';
}}
function boardCls(s) {{
  if (s.board === '科') return 'btag btag-star';
  if (s.board === '创') return 'btag btag-chi';
  if (s.market === 'HK') return 'btag btag-hk';
  if (s.market === 'US') return 'btag btag-us';
  return 'btag';
}}
function aBoardOf(sym) {{
  const x = String(sym || '');
  if (x.startsWith('688') || x.startsWith('689')) return 'star';
  if (x.startsWith('300') || x.startsWith('301') || x.startsWith('302')) return 'chinext';
  if (x.startsWith('8') || x.startsWith('4') || x.startsWith('92')) return 'bse';
  if (x.startsWith('60')) return 'sh_main';
  if (x.startsWith('00')) return 'sz_main';
  return 'sz_main';
}}
function matchABoard(board, sel) {{
  const b = board || '';
  if (!sel || sel === 'ALL') return true;
  if (sel === 'sh') return b === 'sh_main' || b === 'star';
  if (sel === 'sz') return b === 'sz_main' || b === 'chinext';
  return b === sel;
}}

function passesColFilters(s, skipCol = null) {{
  for (const [col, flt] of Object.entries(colFilters)) {{
    if (col === skipCol || !flt) continue;
    if (flt.type === 'cat') {{
      if (!flt.selected.has(String(s[col] || '—'))) return false;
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
  const qrev = q.length >= 2 ? q.split('').reverse().join('') : q;
  const sMin = parseNumInput(document.getElementById('score-min').value);
  const sMax = parseNumInput(document.getElementById('score-max').value);

  let list = STOCKS.filter(s => {{
    if (activeMarket !== 'ALL' && s.market !== activeMarket) return false;
    if (activeMarket === 'A' && activeABoard !== 'ALL' && !matchABoard(s.a_board || aBoardOf(s.symbol), activeABoard)) return false;
    if (activeAHOnly && !s.has_cross) return false;
    if (activeFavOnly && !favSet.has(s.key)) return false;
    if (activeHoldOnly && !holdingsMap[s.key]) return false;
    if (activeHorizon && activeHorizonGrade !== 'ALL' && hzGradeOf(s, activeHorizon) !== activeHorizonGrade) return false;
    if (sMin !== null && Number(s.overall_score) < sMin) return false;
    if (sMax !== null && Number(s.overall_score) > sMax) return false;
    if (!passesColFilters(s, skipCol)) return false;
    if (!q) return true;
    const _hz = activeHorizon ? hzOf(s, activeHorizon) : {{}};
    const blob = (
      s.name + ' ' + s.symbol + ' ' + s.industry + ' ' + s.rating + ' ' +
      s.action_label + ' ' + s.trend_status + ' ' + s.board + ' ' +
      (s.macd_signal || '') + ' ' + (s.kdj_signal || '') + ' ' +
      (s.top_pattern || '') + ' ' + (s.candle_desc || '') + ' ' +
      (s.boll_status || '') + ' ' + (s.obv_status || '') + ' ' +
      (_hz.label || '') + ' ' + (_hz.plan || '') + ' ' + (_hz.view || '') + ' ' + ((_hz.tags || []).join(' '))
    ).toLowerCase();
    return blob.includes(q) || (qrev !== q && blob.includes(qrev));
  }});

  function stockSortVal(s, col) {{
    if (col === 'h_short' || col === 'h_mid' || col === 'h_long') {{
      const h = s[col] || {{}};
      return (h.score === null || h.score === undefined) ? null : Number(h.score);
    }}
    return s[col];
  }}
  list.sort((a, b) => {{
    let va = stockSortVal(a, sortCol), vb = stockSortVal(b, sortCol);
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
  document.querySelectorAll('#mkt-tabs .mpill[data-mkt]').forEach(b => b.classList.toggle('active', b.dataset.mkt === activeMarket));
  const strip = document.getElementById('aboard-strip');
  strip.classList.toggle('dimmed', activeMarket === 'HK' || activeMarket === 'US');
  document.querySelectorAll('#aboard-strip .sub-pill').forEach(b => {{
    const isAct = (activeMarket === 'A' && b.dataset.aboard === activeABoard) || (activeMarket === 'ALL' && b.dataset.aboard === 'ALL');
    b.classList.toggle('active', isAct);
  }});
}}

function buildTableHead() {{
  const tbl = document.getElementById('main-table');
  const thead = document.getElementById('fin-thead');
  tbl.classList.toggle('dense', activeDensity === 'dense');

  function th(label, col, align='', fcol='', stCls='') {{
    const isSort = col && col === sortCol;
    const arrow = isSort ? `<span class="sort-arrow">${{sortDir === 'asc' ? '▲' : '▼'}}</span>` : '';
    const fBtn = fcol ? `<button class="xf-btn ${{colFilters[fcol] ? 'filtered' : ''}}" data-fcol="${{fcol}}" title="Excel 筛选：${{label}}">▾</button>` : '';
    const sSpan = col ? `<span class="th-sort" data-col="${{col}}">${{label}}${{arrow}}</span>` : `<span>${{label}}</span>`;
    return `<th class="${{align}} ${{stCls}} ${{isSort ? 'sort-active' : ''}}"><span class="th-in">${{sSpan}}${{fBtn}}</span></th>`;
  }}

  if (activeDensity === 'clean') {{
    thead.innerHTML = `<tr>
      ${{th('#', 'watchlist_order', 'center')}}
      ${{th('股票 / 代码', 'name', 'left', 'name')}}
      ${{th('领域', 'industry', 'left', 'industry')}}
      ${{th('现价 / 涨跌', 'change_pct', '', 'change_pct')}}
      ${{th('综合评分 / 评级', 'overall_score', '', 'overall_score')}}
      ${{th('PE / 股息', 'pe_ttm', '', 'pe_ttm')}}
      ${{th('估值空间', 'upside_pct', '', 'upside_pct')}}
      ${{th('ROE / 净利同比', 'roe_pct', '', 'roe_pct')}}
      ${{th('操作策略 / 理想买区 & 技术', 'action_label', 'left', 'action_label')}}
      <th class="center">研报</th>
    </tr>`;
  }} else if (activeDensity === 'tech') {{
    thead.innerHTML = `<tr>
      ${{th('#', 'watchlist_order', 'center')}}
      ${{th('股票 / 代码', 'name', 'left', 'name')}}
      ${{th('现价 / 涨跌', 'change_pct', '', 'change_pct')}}
      ${{th('技术分 / 均线趋势', 'tech_score', '', 'tech_score')}}
      ${{th('K线解构 & 形态信号', 'top_pattern', 'left', 'top_pattern')}}
      ${{th('MACD 状态 / 柱动能', 'macd_hist', 'left', 'macd_signal')}}
      ${{th('KDJ 状态 / J值', 'kdj_j', 'left', 'kdj_signal')}}
      ${{th('RSI(14) / 布林带', 'rsi14', '', 'rsi14')}}
      ${{th('量比 / OBV & ADX', 'volume_ratio_5d', 'left', 'volume_ratio_5d')}}
      ${{th('获利盘 / 支撑·阻力', 'cyq_winner_pct', '', 'cyq_winner_pct')}}
      <th class="center">技术图</th>
    </tr>`;
  }} else {{
    thead.innerHTML = `<tr>
      ${{th('#', 'watchlist_order', 'center', '', 'st-1')}}
      ${{th('代码', 'symbol', 'left', 'board', 'st-2')}}
      ${{th('名称', 'name', 'left', 'name', 'st-3')}}
      ${{th('领域', 'industry', 'left', 'industry')}}
      ${{th('现价', 'price', '', 'price')}}
      ${{th('涨幅', 'change_pct', '', 'change_pct')}}
      ${{th('综合分', 'overall_score', '', 'overall_score')}}
      ${{th('评级', 'rating', 'center', 'rating')}}
      ${{th('PE-TTM', 'pe_ttm', '', 'pe_ttm')}}
      ${{th('股息率', 'dividend_yield_pct', '', 'dividend_yield_pct')}}
      ${{th('估值空间', 'upside_pct', '', 'upside_pct')}}
      ${{th('ROE', 'roe_pct', '', 'roe_pct')}}
      ${{th('净利同比', 'profit_yoy_pct', '', 'profit_yoy_pct')}}
      ${{th('趋势', 'trend_status', 'center', 'trend_status')}}
      ${{th('MACD', 'macd_signal', 'center', 'macd_signal')}}
      ${{th('K线形态', 'top_pattern', 'center', 'top_pattern')}}
      <th class="left">理想买区</th>
      ${{th('操作策略', 'action_label', 'left', 'action_label')}}
      <th class="center">研报</th>
    </tr>`;
  }}

  thead.querySelectorAll('.th-sort').forEach(el => {{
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
  thead.querySelectorAll('.xf-btn').forEach(btn => {{
    btn.addEventListener('click', ev => {{
      ev.stopPropagation();
      openExcelFilter(btn.dataset.fcol, btn);
    }});
  }});
}}

function renderActiveChips() {{
  const box = document.getElementById('active-chips');
  const chips = [];
  const boardNames = {{ sh: '沪市', sz: '深市', sh_main: '沪市主板', sz_main: '深市主板', star: '科创板', chinext: '创业板', bse: '北交所', main: '沪市主板' }};
  if (activeMarket !== 'ALL') {{
    const mLabel = activeMarket === 'A' ? (activeABoard === 'ALL' ? 'A股' : 'A股·' + boardNames[activeABoard]) : (activeMarket + '股');
    chips.push({{ text: '市场: ' + mLabel, clear: () => {{ activeMarket = 'ALL'; activeABoard = 'ALL'; syncMarketUI(); }} }});
  }}
  if (activeAHOnly) chips.push({{ text: '仅 A+H 标的', clear: () => {{ activeAHOnly = false; document.getElementById('ah-only-btn').classList.remove('active'); }} }});
  if (activeFavOnly) chips.push({{ text: '仅我的收藏', clear: () => {{ activeFavOnly = false; document.getElementById('fav-only-btn')?.classList.remove('active'); }} }});
  if (activeHoldOnly) chips.push({{ text: '仅我的持仓', clear: () => {{ activeHoldOnly = false; document.getElementById('hold-only-btn')?.classList.remove('active'); }} }});
  if (activeHorizon && HORIZON_CFG[activeHorizon]) {{
    const hcfg = HORIZON_CFG[activeHorizon];
    chips.push({{ text: '持有周期: ' + hcfg.name, clear: () => {{ setHorizon(''); }} }});
    if (activeHorizonGrade !== 'ALL') {{
      const gd = hzGradeCfg(activeHorizon, activeHorizonGrade);
      chips.push({{ text: '建议: ' + (gd ? (activeHorizonGrade + '档 · ' + gd.title) : activeHorizonGrade), clear: () => {{ activeHorizonGrade = 'ALL'; renderHorizonCards(); }} }});
    }}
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

  if (!chips.length) {{ box.classList.remove('show'); box.innerHTML = ''; return; }}
  box.classList.add('show');
  box.innerHTML = '<span class="muted" style="font-size:11.5px;font-weight:700;">当前筛选：</span>';
  chips.forEach(c => {{
    const sp = document.createElement('span');
    sp.className = 'fchip';
    sp.innerHTML = `${{esc(c.text)}} <button type="button" title="移除">×</button>`;
    sp.querySelector('button').addEventListener('click', () => {{ c.clear(); renderAll(); }});
    box.appendChild(sp);
  }});
  const clr = document.createElement('button');
  clr.className = 'reset-btn';
  clr.type = 'button';
  clr.textContent = '重置全部';
  clr.addEventListener('click', resetAllFilters);
  box.appendChild(clr);
}}

function resetAllFilters() {{
  activeMarket = 'ALL'; activeABoard = 'ALL'; activeRating = 'ALL'; activeAHOnly = false; activeFavOnly = false; activeHoldOnly = false;
  activeHorizon = ''; activeHorizonGrade = 'ALL'; sortCol = 'overall_score'; sortDir = 'desc';
  const ps = document.getElementById('preset-sort'); if (ps) ps.value = 'overall_score:desc';
  document.getElementById('ah-only-btn').classList.remove('active');
  document.getElementById('fav-only-btn')?.classList.remove('active');
  document.getElementById('hold-only-btn')?.classList.remove('active');
  document.getElementById('search-box').value = '';
  setScoreRange('', '', false);
  Object.keys(colFilters).forEach(k => delete colFilters[k]);
  syncMarketUI();
  renderHorizonCards();
  renderAll();
}}

function buildRiskTags(s) {{
  let out = '';
  if (s.bias20_pct !== null && s.bias20_pct >= 15) {{
    out += `<span class="risk-tag risk-hot" title="20日乖离率 ${{fmt(s.bias20_pct,'%',1,true)}}，严防短线追高">防追高</span>`;
  }}
  if (s.pledge_ratio_pct !== null && s.pledge_ratio_pct !== undefined && s.pledge_ratio_pct >= 30) {{
    out += `<span class="risk-tag risk-rf" title="大股东股权质押比例 ${{Number(s.pledge_ratio_pct).toFixed(1)}}%">高质押${{Math.round(s.pledge_ratio_pct)}}%</span>`;
  }}
  if (s.cyclical_status === '高点警惕') {{
    out += `<span class="risk-tag risk-hot" title="低PE叠加高PB分位，警惕强周期盈利顶">周期高点</span>`;
  }}
  if (s.red_flags_cnt >= 3) {{
    out += `<span class="risk-tag risk-rf" title="触发 ${{s.red_flags_cnt}} 项财务/治理排雷">排雷×${{s.red_flags_cnt}}</span>`;
  }}
  return out;
}}

function macdPillCls(sig) {{
  const t = String(sig || '');
  if (t.includes('金叉') || t.includes('多头')) return 't-pill t-bull';
  if (t.includes('死叉') || t.includes('空头')) return 't-pill t-bear';
  return 't-pill t-neu';
}}
function kdjPillCls(sig) {{
  const t = String(sig || '');
  if (t.includes('超卖') || t.includes('金叉') || t.includes('多头')) return 't-pill t-bull';
  if (t.includes('超买')) return 't-pill t-warn';
  if (t.includes('死叉') || t.includes('空头')) return 't-pill t-bear';
  return 't-pill t-neu';
}}
function patPillCls(sig, name) {{
  if (!name || name === '常态震荡') return 't-pill t-neu';
  if (sig === '偏多') return 't-pill t-bull';
  if (sig === '偏空') return 't-pill t-bear';
  return 't-pill t-warn';
}}
function shortMacd(sig) {{
  const t = String(sig || '');
  if (!t) return '';
  return t.replace('零轴上方', '零轴上').replace('零轴下方', '零轴下').replace('（强势）', '').replace('（弱势）', '').replace('（弱反弹）', '').replace('（回调整理）', '');
}}

function emptySearchBtn() {{
  const el = document.getElementById('search-box');
  const q = el ? String(el.value || '').trim() : '';
  if (!q || typeof window.openStockSearch !== 'function') return '';
  return ` <button type="button" class="go-btn" style="margin-left:6px;" onclick="window.openStockSearch(document.getElementById('search-box').value)">🔎 在全市场搜索「${{esc(q)}}」›</button>`;
}}

function renderAll() {{
  const list = getFilteredSorted();
  const fKey = JSON.stringify([
    (document.getElementById('search-box') || {{}}).value || '',
    (document.getElementById('score-min') || {{}}).value || '',
    (document.getElementById('score-max') || {{}}).value || '',
    activeMarket, activeABoard, activeRating, activeHorizon, activeHorizonGrade,
    activeAHOnly, activeFavOnly, activeHoldOnly, activeView, activeDensity,
    sortCol, sortDir, colFilters, favSet.size, Object.keys(holdingsMap).length
  ]);
  if (fKey !== lastFilterKey) {{ lastFilterKey = fKey; currentPage = 1; }}
  const total = list.length;
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  if (currentPage > totalPages) currentPage = totalPages;
  if (currentPage < 1) currentPage = 1;
  const pageStart = (currentPage - 1) * pageSize;
  const pageList = list.slice(pageStart, pageStart + pageSize);
  const isDark = document.body.classList.contains('dark');
  const rStyles = isDark ? ratingDark : ratingLight;
  const modeHint = activeDensity === 'tech' ? '当前为「📈 技术看盘」：点击整行直达个股四联 K线 / MACD / KDJ 图表' : '点击整行进研报，点击列头 <strong>▾</strong> 按 Excel 筛选';
  document.getElementById('count-hint').innerHTML = `共显示 <strong>${{list.length}}</strong> / ${{STOCKS.length}} 只 · 第 <strong>${{total ? currentPage : 0}}</strong> / ${{total ? totalPages : 1}} 页 · ${{modeHint}}`;

  if (activeView === 'table') {{
    buildTableHead();
    const tbody = document.getElementById('fin-tbody');
    const colSpan = activeDensity === 'clean' ? 10 : (activeDensity === 'tech' ? 11 : 19);
    if (!list.length) {{
      tbody.innerHTML = `<tr><td colspan="${{colSpan}}" class="empty-box">暂无符合条件的标的，可点击上方「重置全部」恢复查看。${{emptySearchBtn()}}</td></tr>`;
    }} else if (activeDensity === 'clean') {{
      tbody.innerHTML = pageList.map((s, idx) => {{
        const chg = Number(s.change_pct || 0);
        const chgCls = chg > 0 ? 'up' : (chg < 0 ? 'down' : 'flat');
        const badgeCls = chg > 0 ? 'chg-badge chg-up' : (chg < 0 ? 'chg-badge chg-down' : 'chg-badge chg-flat');
        const curPrefix = s.currency === 'HKD' ? 'HK$' : (s.currency === 'USD' ? '$' : '');
        const hzObj = activeHorizon ? hzOf(s, activeHorizon) : null;
        const dispScoreVal = activeHorizon ? ((hzObj && hzObj.score != null) ? Number(hzObj.score) : null) : Number(s.overall_score);
        const scBasis = dispScoreVal != null ? dispScoreVal : Number(s.overall_score || 0);
        const scColor = scoreHex(scBasis, isDark);
        const upVal = s.upside_pct;
        const upBadge = upVal === null || upVal === undefined ? 'chg-badge chg-flat' : (upVal >= 15 ? 'chg-badge chg-up' : (upVal < -10 ? 'chg-badge chg-down' : 'chg-badge chg-flat'));
        const profVal = s.profit_yoy_pct;
        const profCls = profVal === null || profVal === undefined ? 'flat' : (profVal > 0 ? 'up' : (profVal < 0 ? 'down' : ''));
        const ahTag = s.cross_href ? `<a class="ah-tag" href="${{esc(s.cross_href)}}" onclick="event.stopPropagation()" title="直达个股研报内置『跨市场 A+H 对比』">A+H</a>` : '';
        const riskTags = buildRiskTags(s);
        const rowNum = sortCol === 'watchlist_order' && s.watchlist_order < 999 ? s.watchlist_order : (pageStart + idx + 1);
        const smMacd = shortMacd(s.macd_signal);
        const patHint = (s.top_pattern && s.top_pattern !== '常态震荡') ? ` · ${{s.top_pattern}}` : '';
        const isFav = favSet.has(s.key);
        const starBtn = `<button type="button" onclick="toggleFav('${{esc(s.key)}}',event)" title="收藏到我的自选" style="border:none;background:transparent;cursor:pointer;padding:0 2px;font-size:13px;color:${{isFav ? '#f59e0b' : 'var(--muted-2)'}};">${{isFav ? '★' : '☆'}}</button>`;
        const hInfo = holdingsMap[s.key];
        const hPnlPct = (hInfo && hInfo.cost > 0) ? ((Number(s.price) - hInfo.cost) / hInfo.cost * 100) : null;
        const holdBtn = `<button type="button" onclick="openHoldModal('${{esc(s.key)}}',event)" title="录入持仓成本或修改所属板块" style="border:1px solid ${{hInfo ? 'var(--amber)' : 'var(--line)'}};background:${{hInfo ? 'var(--amber-soft)' : 'transparent'}};color:${{hInfo ? 'var(--amber)' : 'var(--muted)'}};border-radius:4px;font-size:10px;padding:0 4px;cursor:pointer;margin-left:3px;">${{hInfo ? `持 ${{hPnlPct >= 0 ? '+' : ''}}${{hPnlPct.toFixed(1)}}%` : '+仓'}}</button>`;

        return `<tr onclick="window.location.href='${{esc(s.report_href)}}'">
          <td class="center num muted">${{starBtn}}${{rowNum}}</td>
          <td class="left">
            <div class="stock-title"><a class="stock-name" href="${{esc(s.report_href)}}" onclick="event.stopPropagation()">${{esc(s.name)}}</a>${{ahTag}}${{holdBtn}}</div>
            <div class="cell-sub num" style="display:flex;align-items:center;gap:5px;"><span class="${{boardCls(s)}}">${{esc(s.board)}}</span>${{esc(s.symbol)}}</div>
          </td>
          <td class="left"><span class="ind-tag" title="${{esc(s.industry)}}">${{esc(s.industry)}}</span></td>
          <td class="num">
            <div class="cell-main ${{chgCls}}" style="font-size:14px;">${{curPrefix}}${{Number(s.price).toFixed(2)}}</div>
            <div class="cell-sub"><span class="${{badgeCls}}">${{fmt(s.change_pct, '%', 2, true)}}</span></div>
          </td>
          <td>
            <div class="score-box">
              <div class="score-col">
                <div class="score-num num" style="color:${{scColor}};">${{dispScoreVal != null ? dispScoreVal.toFixed(1) : '—'}}</div>
                <div class="score-bar"><div class="score-fill" style="width:${{Math.min(100, Math.max(8, scBasis))}}%;background:${{scColor}};"></div></div>
              </div>
              ${{hzPillHtml(s, isDark)}}
            </div>
            <div class="cell-sub num" style="margin-top:3px;">短 ${{s.h_short && s.h_short.score != null ? Number(s.h_short.score).toFixed(0) : '—'}} · 中 ${{s.h_mid && s.h_mid.score != null ? Number(s.h_mid.score).toFixed(0) : '—'}} · 长 ${{s.h_long && s.h_long.score != null ? Number(s.h_long.score).toFixed(0) : '—'}}</div>
          </td>
          <td class="num">
            <div class="cell-main">${{fmt(s.pe_ttm, 'x', 1)}}</div>
            <div class="cell-sub">息 ${{fmt(s.dividend_yield_pct, '%', 2)}}</div>
          </td>
          <td class="num"><span class="${{upBadge}}">${{fmt(s.upside_pct, '%', 1, true)}}</span></td>
          <td class="num">
            <div class="cell-main">${{fmt(s.roe_pct, '%', 1)}}</div>
            <div class="cell-sub ${{profCls}}">利 ${{fmt(s.profit_yoy_pct, '%', 1, true)}}</div>
          </td>
          <td class="left">
            <div class="cell-main" style="font-size:13px;">${{esc(hzActionText(s))}}${{riskTags}}</div>
            <div class="cell-sub num">买区 ${{esc(s.ideal_buy_zone || '—')}} · ${{esc(s.trend_status || '—')}}${{smMacd ? ' · ' + esc(smMacd) : ''}}${{esc(patHint)}}</div>
          </td>
          <td class="center"><a class="go-btn" href="${{esc(s.report_href)}}" onclick="event.stopPropagation()">研报 ›</a></td>
        </tr>`;
      }}).join('');
    }} else if (activeDensity === 'tech') {{
      // 📈 技术看盘专业模式（K线形态 / MACD柱动能 / KDJ / RSI / 布林 / 量比 / OBV / ADX / 筹码支撑）
      tbody.innerHTML = pageList.map((s, idx) => {{
        const chg = Number(s.change_pct || 0);
        const chgCls = chg > 0 ? 'up' : (chg < 0 ? 'down' : 'flat');
        const badgeCls = chg > 0 ? 'chg-badge chg-up' : (chg < 0 ? 'chg-badge chg-down' : 'chg-badge chg-flat');
        const curPrefix = s.currency === 'HKD' ? 'HK$' : (s.currency === 'USD' ? '$' : '');
        const tSc = Number(s.tech_score ?? 50);
        const tColor = scoreHex(tSc, isDark);
        const trendCls = s.trend_status === '多头排列' ? 'up' : (s.trend_status === '空头排列' ? 'down' : '');
        const rsiVal = Number(s.rsi14 ?? 50);
        const rsiCls = rsiVal >= 70 ? 'risk-hot' : (rsiVal <= 32 ? 'up' : '');
        const vr = Number(s.volume_ratio_5d ?? 1);
        const vrCls = vr >= 1.5 ? 'up' : (vr <= 0.7 ? 'muted' : '');
        const ahTag = s.cross_href ? `<a class="ah-tag" href="${{esc(s.cross_href)}}" onclick="event.stopPropagation()">A+H</a>` : '';
        const rowNum = sortCol === 'watchlist_order' && s.watchlist_order < 999 ? s.watchlist_order : (pageStart + idx + 1);
        const techHref = `${{s.report_href}}#technical`;
        const crossDays = s.macd_cross_days ? ` · ${{Math.abs(s.macd_cross_days)}}日` : '';
        const tdShort = (s.td_label && (s.td_label.includes('9') || s.td_label.includes('8') || s.td_label.includes('7'))) ? ` · ${{s.td_label.split('（')[0]}}` : '';

        return `<tr onclick="window.location.href='${{esc(techHref)}}'">
          <td class="center num muted">${{rowNum}}</td>
          <td class="left">
            <div class="stock-title"><a class="stock-name" href="${{esc(techHref)}}" onclick="event.stopPropagation()">${{esc(s.name)}}</a>${{ahTag}}</div>
            <div class="cell-sub num" style="display:flex;align-items:center;gap:5px;"><span class="${{boardCls(s)}}">${{esc(s.board)}}</span>${{esc(s.symbol)}}</div>
          </td>
          <td class="num">
            <div class="cell-main ${{chgCls}}">${{curPrefix}}${{Number(s.price).toFixed(2)}}</div>
            <div class="cell-sub"><span class="${{badgeCls}}">${{fmt(s.change_pct, '%', 2, true)}}</span></div>
          </td>
          <td>
            <div class="cell-main num" style="color:${{tColor}};font-size:14.5px;">${{tSc.toFixed(1)}} <span class="${{trendCls}}" style="font-size:12px;">${{esc(s.trend_status || '—')}}</span></div>
            <div class="cell-sub num">BIAS20 ${{fmt(s.bias20_pct, '%', 1, true)}}</div>
          </td>
          <td class="left">
            <div><span class="${{patPillCls(s.top_pattern_sig, s.top_pattern)}}">${{esc(s.top_pattern || '常态震荡')}}</span><span class="muted num" style="font-size:11px;">${{esc(tdShort)}}</span></div>
            <div class="cell-sub" title="${{esc(s.candle_desc || '')}}">${{esc(s.candle_desc || '—')}}</div>
          </td>
          <td class="left">
            <div><span class="${{macdPillCls(s.macd_signal)}}">${{esc(shortMacd(s.macd_signal) || '—')}}${{esc(crossDays)}}</span></div>
            <div class="cell-sub num">${{esc(s.macd_hist_trend || '—')}} (${{fmt(s.macd_hist, '', 3, true)}})</div>
          </td>
          <td class="left">
            <div><span class="${{kdjPillCls(s.kdj_signal)}}">${{esc(s.kdj_signal || '—')}}</span></div>
            <div class="cell-sub num">J ${{fmt(s.kdj_j, '', 1)}} · CCI ${{fmt(s.cci14, '', 0)}}</div>
          </td>
          <td class="num">
            <div class="cell-main ${{rsiCls}}">RSI ${{fmt(s.rsi14, '', 1)}}</div>
            <div class="cell-sub">${{esc(s.boll_status || '布林中轨')}} (${{s.boll_status === '极度收口变盘区' ? '宽' + fmt(s.boll_width_pct, '%', 1) : fmt(s.boll_pos_pct, '%', 0)}})</div>
          </td>
          <td class="left">
            <div class="cell-main num"><span class="${{vrCls}}">量比 ${{fmt(s.volume_ratio_5d, 'x', 2)}}</span> · <span class="muted" style="font-weight:600;font-size:11.5px;">ADX ${{fmt(s.adx14, '', 0)}}</span></div>
            <div class="cell-sub">${{esc(s.obv_status || '—')}}</div>
          </td>
          <td class="num">
            <div class="cell-main">获利 ${{fmt(s.cyq_winner_pct, '%', 1)}}</div>
            <div class="cell-sub">支 ${{fmt(s.support_1, '', 2)}} / 阻 ${{fmt(s.resistance_1, '', 2)}}</div>
          </td>
          <td class="center"><a class="go-btn" href="${{esc(techHref)}}" onclick="event.stopPropagation()">K线 ›</a></td>
        </tr>`;
      }}).join('');
    }} else {{
      // 同花顺全列模式（19 列紧凑盘面，含趋势 + MACD + K线形态）
      tbody.innerHTML = pageList.map((s, idx) => {{
        const chg = Number(s.change_pct || 0);
        const chgCls = chg > 0 ? 'up' : (chg < 0 ? 'down' : 'flat');
        const curPrefix = s.currency === 'HKD' ? 'HK$' : (s.currency === 'USD' ? '$' : '');
        const hdz = activeHorizon ? hzOf(s, activeHorizon) : null;
        const denseScoreVal = activeHorizon ? ((hdz && hdz.score != null) ? Number(hdz.score) : null) : Number(s.overall_score);
        const scColor = scoreHex(denseScoreVal != null ? denseScoreVal : Number(s.overall_score || 0), isDark);
        const upVal = s.upside_pct;
        const upCls = upVal === null || upVal === undefined ? 'flat' : (upVal >= 15 ? 'up' : (upVal < -10 ? 'down' : ''));
        const profVal = s.profit_yoy_pct;
        const profCls = profVal === null || profVal === undefined ? 'flat' : (profVal > 0 ? 'up' : (profVal < 0 ? 'down' : ''));
        const trendCls = s.trend_status === '多头排列' ? 'up' : (s.trend_status === '空头排列' ? 'down' : 'muted');
        const ahTag = s.cross_href ? `<a class="ah-tag" href="${{esc(s.cross_href)}}" onclick="event.stopPropagation()">A+H</a>` : '';
        const riskTags = buildRiskTags(s);
        const rowNum = sortCol === 'watchlist_order' && s.watchlist_order < 999 ? s.watchlist_order : (pageStart + idx + 1);

        return `<tr onclick="window.location.href='${{esc(s.report_href)}}'">
          <td class="center num muted st-1">${{rowNum}}</td>
          <td class="left num st-2"><span style="display:inline-flex;align-items:center;gap:5px;font-weight:700;"><span class="${{boardCls(s)}}">${{esc(s.board)}}</span>${{esc(s.symbol)}}</span></td>
          <td class="left st-3"><span class="stock-title"><a class="stock-name" style="font-size:13px;" href="${{esc(s.report_href)}}" onclick="event.stopPropagation()">${{esc(s.name)}}</a>${{ahTag}}</span></td>
          <td class="left"><span class="ind-tag">${{esc(s.industry)}}</span></td>
          <td class="num ${{chgCls}}">${{curPrefix}}${{Number(s.price).toFixed(2)}}</td>
          <td class="num ${{chgCls}}">${{fmt(s.change_pct, '%', 2, true)}}</td>
          <td class="num" style="font-weight:800;color:${{scColor}};">${{denseScoreVal != null ? denseScoreVal.toFixed(1) : '—'}}</td>
          <td class="center">${{hzPillHtml(s, isDark)}}</td>
          <td class="num">${{fmt(s.pe_ttm, 'x', 1)}}</td>
          <td class="num">${{fmt(s.dividend_yield_pct, '%', 2)}}</td>
          <td class="num ${{upCls}}">${{fmt(s.upside_pct, '%', 1, true)}}</td>
          <td class="num">${{fmt(s.roe_pct, '%', 1)}}</td>
          <td class="num ${{profCls}}">${{fmt(s.profit_yoy_pct, '%', 1, true)}}</td>
          <td class="center ${{trendCls}}" style="font-size:12px;font-weight:600;">${{esc(s.trend_status || '—')}}</td>
          <td class="center"><span class="${{macdPillCls(s.macd_signal)}}">${{esc(shortMacd(s.macd_signal) || '—')}}</span></td>
          <td class="center"><span class="${{patPillCls(s.top_pattern_sig, s.top_pattern)}}">${{esc(s.top_pattern || '常态震荡')}}</span></td>
          <td class="left num muted" style="font-size:12px;">${{esc(s.ideal_buy_zone || '—')}}</td>
          <td class="left" style="font-size:12.5px;font-weight:600;">${{esc(hzActionText(s))}}${{riskTags}}</td>
          <td class="center"><a class="go-btn" href="${{esc(s.report_href)}}" onclick="event.stopPropagation()">详情</a></td>
        </tr>`;
      }}).join('');
    }}
  }} else {{
    // 卡片视图
    const cardEl = document.getElementById('card-view');
    cardEl.innerHTML = pageList.map(s => {{
      const chg = Number(s.change_pct || 0);
      const chgCls = chg > 0 ? 'up' : (chg < 0 ? 'down' : 'flat');
      const badgeCls = chg > 0 ? 'chg-badge chg-up' : (chg < 0 ? 'chg-badge chg-down' : 'chg-badge chg-flat');
      const curPrefix = s.currency === 'HKD' ? 'HK$' : (s.currency === 'USD' ? '$' : '');
      const cardHz = activeHorizon ? hzOf(s, activeHorizon) : null;
      const cardScoreVal = activeHorizon ? ((cardHz && cardHz.score != null) ? Number(cardHz.score) : null) : Number(s.overall_score);
      const cardScBasis = cardScoreVal != null ? cardScoreVal : Number(s.overall_score || 0);
      const scColor = scoreHex(cardScBasis, isDark);
      const upVal = s.upside_pct;
      const upCls = upVal === null || upVal === undefined ? 'flat' : (upVal >= 15 ? 'up' : (upVal < -10 ? 'down' : ''));
      const profVal = s.profit_yoy_pct;
      const profCls = profVal === null || profVal === undefined ? 'flat' : (profVal > 0 ? 'up' : (profVal < 0 ? 'down' : ''));
      const ahTag = s.cross_href ? `<a class="ah-tag" href="${{esc(s.cross_href)}}" onclick="event.stopPropagation()">A+H</a>` : '';
      const riskTags = buildRiskTags(s);

      return `<article class="s-card" onclick="window.location.href='${{esc(s.report_href)}}'">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;">
          <div style="min-width:0;">
            <div class="stock-title">
              <span class="${{boardCls(s)}}">${{esc(s.board)}}</span>
              <span class="stock-name" style="font-size:15.5px;">${{esc(s.name)}}</span>
              <span class="num muted" style="font-size:12px;">${{esc(s.symbol)}}</span>
              ${{ahTag}}
            </div>
            <div style="margin-top:6px;display:flex;align-items:center;gap:5px;flex-wrap:wrap;">
              <span class="ind-tag">${{esc(s.industry)}}</span>
              <span class="${{macdPillCls(s.macd_signal)}}">${{esc(shortMacd(s.macd_signal) || s.trend_status)}}</span>
              ${{s.top_pattern && s.top_pattern !== '常态震荡' ? `<span class="${{patPillCls(s.top_pattern_sig, s.top_pattern)}}">${{esc(s.top_pattern)}}</span>` : ''}}
            </div>
          </div>
          <div style="text-align:right;flex-shrink:0;">
            <div class="num" style="font-size:22px;font-weight:800;line-height:1.1;color:${{scColor}};">${{cardScoreVal != null ? cardScoreVal.toFixed(1) : '—'}}</div>
            <div class="score-bar" style="width:54px;"><div class="score-fill" style="width:${{Math.min(100, Math.max(8, cardScBasis))}}%;background:${{scColor}};"></div></div>
            <div style="margin-top:5px;">${{hzPillHtml(s, isDark)}}</div>
          </div>
        </div>

        <div class="num" style="display:flex;align-items:center;gap:8px;">
          <span class="${{chgCls}}" style="font-size:20px;">${{curPrefix}}${{Number(s.price).toFixed(2)}}</span>
          <span class="${{badgeCls}}">${{fmt(s.change_pct,'%',2,true)}}</span>
          <span class="muted" style="margin-left:auto;font-size:11.5px;">买区 ${{esc(s.ideal_buy_zone || '—')}}</span>
        </div>

        <div class="s-card-metrics num">
          <div><div class="sm-k">PE-TTM</div><div class="sm-v">${{fmt(s.pe_ttm,'x',1)}}</div></div>
          <div><div class="sm-k">股息率</div><div class="sm-v">${{fmt(s.dividend_yield_pct,'%',2)}}</div></div>
          <div><div class="sm-k">估值空间</div><div class="sm-v ${{upCls}}">${{fmt(s.upside_pct,'%',1,true)}}</div></div>
          <div><div class="sm-k">ROE</div><div class="sm-v">${{fmt(s.roe_pct,'%',1)}}</div></div>
          <div><div class="sm-k">净利同比</div><div class="sm-v ${{profCls}}">${{fmt(s.profit_yoy_pct,'%',1,true)}}</div></div>
          <div><div class="sm-k">RSI / 获利盘</div><div class="sm-v">${{fmt(s.rsi14,'',0)}} / ${{fmt(s.cyq_winner_pct,'%',0)}}</div></div>
        </div>

        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding-top:8px;border-top:1px solid var(--line-soft);margin-top:auto;">
          <span style="font-size:12.5px;font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${{esc(hzActionText(s))}}${{riskTags}}</span>
          <a class="go-btn" href="${{esc(s.report_href)}}" onclick="event.stopPropagation()">研报 ›</a>
        </div>
      </article>`;
    }}).join('') || `<div class="empty-box" style="grid-column:1/-1;">暂无符合条件的标的，可点击上方「重置全部」恢复查看。${{emptySearchBtn()}}</div>`;
  }}

  renderListPager(total, totalPages);
  renderActiveChips();
  renderMonitor();
  const fc = document.getElementById('fav-cnt');
  if (fc) fc.textContent = String(favSet.size);
  const hc = document.getElementById('hold-cnt');
  if (hc) hc.textContent = String(Object.keys(holdingsMap).length);
}}

function renderListPager(total, totalPages) {{
  const el = document.getElementById('list-pager');
  if (!el) return;
  if (!total) {{ el.style.display = 'none'; el.innerHTML = ''; return; }}
  el.style.display = 'flex';
  let nums = [];
  const push = n => nums.push(`<button type="button" class="as-pg-btn${{n === currentPage ? ' on' : ''}}" onclick="goListPage(${{n}})">${{n}}</button>`);
  if (totalPages <= 7) {{
    for (let n = 1; n <= totalPages; n++) push(n);
  }} else {{
    push(1);
    let from = Math.max(2, currentPage - 1), to = Math.min(totalPages - 1, currentPage + 1);
    if (from > 2) nums.push('<span class="as-pg-dots">…</span>');
    for (let n = from; n <= to; n++) push(n);
    if (to < totalPages - 1) nums.push('<span class="as-pg-dots">…</span>');
    push(totalPages);
  }}
  const sizes = [20, 50, 100].map(n => `<option value="${{n}}"${{pageSize === n ? ' selected' : ''}}>${{n}}</option>`).join('');
  el.innerHTML = `<span class="as-pg-info">共 <strong>${{total}}</strong> 只 · 第 <strong>${{currentPage}}</strong> / ${{totalPages}} 页 · 每页 <select onchange="setListPageSize(this.value)" aria-label="每页显示数量">${{sizes}}</select> 只</span><span class="as-pg-btns"><button type="button" class="as-pg-btn" onclick="goListPage(1)" ${{currentPage===1?'disabled':''}}>« 首页</button><button type="button" class="as-pg-btn" onclick="goListPage(${{currentPage-1}})" ${{currentPage===1?'disabled':''}}>‹ 上一页</button>${{nums.join('')}}<button type="button" class="as-pg-btn" onclick="goListPage(${{currentPage+1}})" ${{currentPage===totalPages?'disabled':''}}>下一页 ›</button><button type="button" class="as-pg-btn" onclick="goListPage(${{totalPages}})" ${{currentPage===totalPages?'disabled':''}}>末页 »</button></span>`;
}}
function goListPage(n) {{
  if (!Number.isFinite(n) || n < 1) return;
  currentPage = Math.round(n);
  renderAll();
  try {{
    const anchor = document.getElementById('table-view') || document.getElementById('card-view');
    if (anchor && anchor.getBoundingClientRect().top < 0) anchor.scrollIntoView({{ behavior: 'smooth', block: 'start' }});
  }} catch (e) {{}}
}}
function setListPageSize(v) {{
  const n = parseInt(v, 10);
  if (n > 0) {{ pageSize = n; currentPage = 1; renderAll(); }}
}}

/* ================= Excel 列头筛选弹窗 ================= */
const pop = document.getElementById('xl-pop');
function closePop() {{ pop.classList.remove('open'); openPopCol = null; }}

function openExcelFilter(col, anchorBtn) {{
  if (openPopCol === col && pop.classList.contains('open')) {{ closePop(); return; }}
  openPopCol = col;
  const meta = COL_META[col] || {{ label: col, type: 'cat', sortKey: col }};
  const sortKey = meta.sortKey || col;
  const existing = colFilters[col];

  let bodyHtml = `
    <div class="xl-head">
      <span>Excel 筛选 · ${{esc(meta.label)}}</span>
      <button type="button" class="xl-link" id="xl-close" style="color:var(--muted);font-size:16px;">×</button>
    </div>
    <div class="xl-sort-row">
      <button type="button" class="xl-btn" id="xl-sort-asc">↑ 升序排列</button>
      <button type="button" class="xl-btn" id="xl-sort-desc">↓ 降序排列</button>
    </div>`;

  if (meta.type === 'cat') {{
    const baseList = getFilteredSorted(col);
    const counts = new Map();
    baseList.forEach(s => {{ const v = String(s[col] || '—'); counts.set(v, (counts.get(v) || 0) + 1); }});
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
      closePop(); renderAll();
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
      closePop(); renderAll();
    }});
  }}

  document.getElementById('xl-close').addEventListener('click', closePop);
  document.getElementById('xl-clear').addEventListener('click', () => {{ delete colFilters[col]; closePop(); renderAll(); }});
  document.getElementById('xl-sort-asc').addEventListener('click', () => {{ sortCol = sortKey; sortDir = 'asc'; closePop(); renderAll(); }});
  document.getElementById('xl-sort-desc').addEventListener('click', () => {{ sortCol = sortKey; sortDir = 'desc'; closePop(); renderAll(); }});

  const rect = anchorBtn.getBoundingClientRect();
  pop.classList.add('open');
  pop.style.left = Math.min(window.innerWidth - 284, Math.max(10, rect.left - 110)) + 'px';
  pop.style.top = Math.min(window.innerHeight - 340, rect.bottom + 6) + 'px';
}}

document.addEventListener('click', ev => {{ if (pop.classList.contains('open') && !pop.contains(ev.target)) closePop(); }});
document.addEventListener('keydown', ev => {{
  if (ev.key === 'Escape') closePop();
  if (ev.key === '/' && document.activeElement.tagName !== 'INPUT' && document.activeElement.tagName !== 'TEXTAREA') {{
    const _gsm = document.getElementById('gs-mask');
    if (_gsm && _gsm.classList.contains('gs-on')) return;
    ev.preventDefault();
    const _ap = document.querySelector('.ppanel.active');
    const _ms = document.getElementById('mon-search');
    if (_ap && _ap.id === 'pp-monitor' && _ms) {{ _ms.focus(); return; }}
    document.getElementById('search-box').focus();
  }}
}});

/* ================= 事件绑定 ================= */
function setScoreRange(mn, mx, doRender = true) {{
  document.getElementById('score-min').value = mn;
  document.getElementById('score-max').value = mx;
  document.querySelectorAll('.sp-btn').forEach(b => b.classList.toggle('active', b.dataset.smin === String(mn) && b.dataset.smax === String(mx)));
  if (doRender) renderAll();
}}
document.querySelectorAll('.sp-btn').forEach(btn => btn.addEventListener('click', () => setScoreRange(btn.dataset.smin, btn.dataset.smax)));
['score-min', 'score-max'].forEach(id => document.getElementById(id).addEventListener('input', () => {{
  document.querySelectorAll('.sp-btn').forEach(b => b.classList.remove('active'));
  renderAll();
}}));

document.querySelectorAll('#mkt-tabs .mpill[data-mkt]').forEach(btn => {{
  btn.addEventListener('click', () => {{
    activeMarket = btn.dataset.mkt;
    if (activeMarket !== 'A') activeABoard = 'ALL';
    syncMarketUI(); renderAll();
  }});
}});
document.querySelectorAll('#aboard-strip .sub-pill').forEach(btn => {{
  btn.addEventListener('click', () => {{
    activeMarket = 'A'; activeABoard = btn.dataset.aboard;
    syncMarketUI(); renderAll();
  }});
}});
document.getElementById('ah-only-btn').addEventListener('click', function() {{
  activeAHOnly = !activeAHOnly;
  this.classList.toggle('active', activeAHOnly);
  renderAll();
}});
const favBtn = document.getElementById('fav-only-btn');
if (favBtn) {{
  favBtn.addEventListener('click', function() {{
    activeFavOnly = !activeFavOnly;
    this.classList.toggle('active', activeFavOnly);
    renderAll();
  }});
}}
const holdBtnEl = document.getElementById('hold-only-btn');
if (holdBtnEl) {{
  holdBtnEl.addEventListener('click', function() {{
    activeHoldOnly = !activeHoldOnly;
    this.classList.toggle('active', activeHoldOnly);
    renderAll();
  }});
}}

document.querySelectorAll('#horizon-switch .hz-opt').forEach(btn => {{
  btn.addEventListener('click', () => {{
    const hz = btn.dataset.horizon;
    setHorizon(activeHorizon === hz ? '' : hz);
  }});
}});
renderHorizonCards();

const _searchBoxEl = document.getElementById('search-box');
let _searchComposing = false;
function _onSearchInput() {{
  if (_searchComposing) return;
  const q = _searchBoxEl.value.trim();
  if (q) {{
    const stockPanel = document.getElementById('pp-stocks');
    const stockTab = document.querySelector('.ntab[data-ptab="stocks"]');
    if (stockTab && stockPanel && !stockPanel.classList.contains('active')) stockTab.click();
  }}
  renderAll();
}}
['input', 'search'].forEach(evt => _searchBoxEl.addEventListener(evt, _onSearchInput));
_searchBoxEl.addEventListener('compositionstart', () => {{ _searchComposing = true; }});
_searchBoxEl.addEventListener('compositionend', () => {{ _searchComposing = false; _onSearchInput(); }});
_searchBoxEl.addEventListener('keydown', ev => {{
  if (ev.key !== 'Enter' || ev.isComposing || _searchComposing) return;
  const q = _searchBoxEl.value.trim();
  if (!q) return;
  ev.preventDefault();
  if (typeof window.openStockSearch === 'function') window.openStockSearch(q);
}});
document.getElementById('preset-sort').addEventListener('change', e => {{
  const [c, d] = e.target.value.split(':');
  sortCol = c; sortDir = d; renderAll();
}});

document.querySelectorAll('.ntab').forEach(btn => {{
  btn.addEventListener('click', () => {{
    const target = btn.dataset.ptab;
    document.querySelectorAll('.ntab').forEach(b => b.classList.toggle('active', b === btn));
    document.querySelectorAll('.ppanel').forEach(p => p.classList.toggle('active', p.id === 'pp-' + target));
  }});
}});

function applyView(v, save = true) {{
  activeView = v === 'cards' ? 'cards' : 'table';
  document.querySelectorAll('#view-switch .seg-item').forEach(b => b.classList.toggle('active', b.dataset.view === activeView));
  document.getElementById('table-view').style.display = activeView === 'table' ? 'block' : 'none';
  document.getElementById('card-view').style.display = activeView === 'cards' ? 'grid' : 'none';
  document.getElementById('density-switch').style.display = activeView === 'table' ? 'inline-flex' : 'none';
  if (save) {{ try {{ localStorage.setItem('alphascope_view', activeView); }} catch (e) {{}} }}
  renderAll();
}}
document.querySelectorAll('#view-switch .seg-item').forEach(btn => {{
  btn.addEventListener('click', () => {{
    document.querySelector('.ntab[data-ptab="stocks"]').click();
    applyView(btn.dataset.view, true);
  }});
}});

function applyDensity(d, save = true) {{
  activeDensity = (d === 'dense' || d === 'tech') ? d : 'clean';
  document.querySelectorAll('#density-switch .seg-item').forEach(b => b.classList.toggle('active', b.dataset.density === activeDensity));
  if (save) {{ try {{ localStorage.setItem('alphascope_density', activeDensity); }} catch (e) {{}} }}
  renderAll();
}}
document.querySelectorAll('#density-switch .seg-item').forEach(btn => {{
  btn.addEventListener('click', () => applyDensity(btn.dataset.density, true));
}});

const themeBtn = document.getElementById('theme-toggle');
function applyTheme(dark) {{
  document.body.classList.toggle('dark', dark);
  themeBtn.textContent = dark ? '☀️ 浅色盘面' : '🌙 深黑盘面';
  try {{ localStorage.setItem('alphascope_theme', dark ? 'dark' : 'light'); }} catch (e) {{}}
  renderAll();
}}
themeBtn.addEventListener('click', () => applyTheme(!document.body.classList.contains('dark')));

syncMarketUI();
try {{
  const sv = localStorage.getItem('alphascope_view');
  if (sv === 'cards' || sv === 'table') activeView = sv;
  const sd = localStorage.getItem('alphascope_density');
  if (sd === 'dense' || sd === 'tech' || sd === 'clean') activeDensity = sd;
  if (localStorage.getItem('alphascope_theme') === 'dark') {{
    document.body.classList.add('dark');
    themeBtn.textContent = '☀️ 浅色盘面';
  }}
}} catch (e) {{}}
let monNotifyOn = false;
let monSoundOn = false;
let monQuery = '';
let monSection = 'FOCUS';
let monPage = 1;
let monSort = 'priority';
let monPageSize = 15;
let monLastKey = '';
const notifiedKeys = new Set();

function playBeep() {{
  try {{
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = 'sine';
    osc.frequency.value = 880;
    gain.gain.value = 0.08;
    osc.connect(gain); gain.connect(ctx.destination);
    osc.start();
    setTimeout(() => {{ osc.stop(); ctx.close(); }}, 180);
  }} catch (e) {{}}
}}

function evaluateMonitorSignals() {{
  const heldAdvice = [];
  const buyNow = [];
  const watchNear = [];
  const sellTp = [];
  const stopAlert = [];
  const minBuySc = parseNumInput(document.getElementById('mon-min-sc')?.value) ?? 58;
  const maxB20 = parseNumInput(document.getElementById('mon-max-b20')?.value) ?? 14;

  function getStockSectorText(s) {{
    const custom = customSecMap[s.key];
    if (custom && MARKET_SNAP) {{
      const nm = custom.slice(2);
      if (custom.startsWith('B:')) {{
        const b = (MARKET_SNAP.all_boards || []).find(x => x.n === nm);
        if (b) return `自定义板块「${{b.n}}」${{fmt(b.c,'%',2,true)}}（第${{b.r}}/${{b.t}}名）`;
      }} else {{
        const c = (MARKET_SNAP.top_concepts || []).find(x => x.name === nm);
        if (c) return `自定义概念「${{c.name}}」${{fmt(c.chg_pct,'%',2,true)}}`;
      }}
      return `已绑定「${{nm}}」`;
    }}
    return s.matched_board ? `细分板块「${{s.matched_board}}」` : s.industry;
  }}

  STOCKS.forEach(s => {{
    const px = Number(s.price || 0);
    if (!px) return;
    const b20 = s.bias20_pct !== null && s.bias20_pct !== undefined ? Number(s.bias20_pct) : 0;
    const rsi = s.rsi14 !== null && s.rsi14 !== undefined ? Number(s.rsi14) : 50;
    const j = s.kdj_j !== null && s.kdj_j !== undefined ? Number(s.kdj_j) : 50;
    const sc = Number(s.overall_score || 0);
    const stStop = s.st_stop ? Number(s.st_stop) : (s.stop_loss_price ? Number(s.stop_loss_price) : null);
    const stTp = s.st_tp ? Number(s.st_tp) : null;
    const bh = s.buy_high ? Number(s.buy_high) : null;
    const bl = s.buy_low ? Number(s.buy_low) : null;
    const isGoodRating = (s.rating === '强烈推荐' || s.rating === '建议买入' || s.rating === '逢低关注' || sc >= minBuySc);
    const isSellRating = (s.rating === '谨慎减持' || s.rating === '回避');
    const secHint = getStockSectorText(s);
    const btHint = (s.bt_win_10d !== null && s.bt_win_10d !== undefined && s.bt_cnt >= 3)
      ? ` · 回测「${{s.bt_strategy}}」10日胜率 ${{s.bt_win_10d}}%` : '';

    // 0. 💼 我的持仓卖出 / 持有专属体检（有成本才算得准）
    const h = holdingsMap[s.key];
    if (h && h.cost > 0 && h.shares > 0) {{
      const pnlPct = (px - h.cost) / h.cost * 100;
      const pnlAmt = (px - h.cost) * h.shares;
      const pnlStr = `${{pnlPct >= 0 ? '+' : ''}}${{pnlPct.toFixed(1)}}% (${{pnlAmt >= 0 ? '+' : ''}}${{pnlAmt.toFixed(0)}})`;
      let hTag = '持有观察', hReason = `成本 ${{h.cost.toFixed(2)}} / 盈亏 ${{pnlStr}} · ${{secHint}}`;
      if (stStop && px <= stStop) {{
        hTag = '触发止损清仓';
        hReason = `成本 ${{h.cost.toFixed(2)}}（盈亏 ${{pnlStr}}），现价跌破止损 ${{stStop.toFixed(2)}}，建议优先止损控制回撤`;
      }} else if ((pnlPct >= 12 && (b20 >= maxB20 || rsi >= 72)) || (stTp && px >= stTp)) {{
        hTag = '持仓高抛止盈';
        hReason = `持仓浮盈 ${{pnlStr}} 且触及短线过热/目标位 ${{fmt(stTp,'',2)}}，建议分批落袋锁盈`;
      }} else if (isSellRating && pnlPct > -5) {{
        hTag = '建议逢高置换';
        hReason = `盈亏 ${{pnlStr}}，但基本面/估值走弱（${{sc.toFixed(1)}}分），建议趁反抽调仓换强`;
      }} else if (pnlPct > 0) {{
        hTag = '移动止盈持有';
        hReason = `浮盈 ${{pnlStr}} · 上移止盈线至 MA20/第一支撑（${{fmt(s.support_1 || stStop,'',2)}}）继续持股`;
      }} else if (isGoodRating && bh && px <= bh) {{
        hTag = '被套近买区·可做T降本';
        hReason = `浮亏 ${{pnlStr}}，现价已回落至低估买区（${{sc.toFixed(1)}}分），可底仓不动+日内差价降本`;
      }}
      heldAdvice.push({{ s, tag: hTag, reason: hReason, pnlPct }});
    }}

    // 1. 触发止损警报（优先级最高）
    if (stStop && px <= stStop) {{
      const pct = ((px - stStop) / stStop * 100).toFixed(1);
      stopAlert.push({{ s, tag: '跌破止损线', reason: `现价低于短线止损位 ${{stStop.toFixed(2)}}（${{pct}}%），建议严格执行止损` }});
      return;
    }}

    // 2. 今日建议止盈 / 过热防追高 / 减持评级
    if (isSellRating) {{
      sellTp.push({{ s, tag: s.rating, reason: `基本面/估值综合偏弱（${{sc.toFixed(1)}}分），建议逢反抽减仓置换` }});
      return;
    }}
    if (stTp && px >= stTp * 0.992) {{
      sellTp.push({{ s, tag: '触及短线止盈', reason: `现价接近/突破短线目标 ${{stTp.toFixed(2)}} · ${{secHint}}，建议分批落袋` }});
      return;
    }}
    if (b20 >= maxB20 || rsi >= 74.0 || j >= 100) {{
      const ohRisk = s.bt_oh_drop !== null && s.bt_oh_drop !== undefined ? `（历史过热后5日回撤概率 ${{s.bt_oh_drop}}%）` : '';
      sellTp.push({{ s, tag: '短线过热高抛', reason: `BIAS20 ${{fmt(b20,'%',1,true)}} / RSI ${{rsi.toFixed(0)}} / J ${{j.toFixed(0)}}${{ohRisk}}` }});
      return;
    }}

    // 3. 今日建议买入 / 触及买区（计算精选优先级分，只推最强 Top 5 为精选）
    const btBonus = (s.bt_win_10d !== null && s.bt_win_10d !== undefined) ? (Number(s.bt_win_10d) * 0.35) : 15;
    const upVal = s.upside_pct !== null && s.upside_pct !== undefined ? Math.min(45, Math.max(-10, Number(s.upside_pct))) : 0;
    if (isGoodRating && bh && px <= bh * 1.015) {{
      const dist = ((px - bh) / bh * 100).toFixed(1);
      const inZone = bl && px >= bl * 0.985 && px <= bh * 1.005;
      const tag = inZone ? '已进理想买区' : `贴近买区(${{Number(dist) >= 0 ? '+' : ''}}${{dist}}%)`;
      const extra = j <= 10 ? ' + KDJ极度超卖' : (s.top_pattern && s.top_pattern !== '常态震荡' ? ` + ${{s.top_pattern}}` : '');
      const conv = sc * 0.45 + upVal * 0.25 + btBonus + (inZone ? 14 : 7) + (j <= 10 ? 5 : 0);
      buyNow.push({{ s, tag, reason: `${{s.rating}}(${{sc.toFixed(1)}}分) · 空间 ${{fmt(s.upside_pct,'%',1,true)}}${{extra}}${{btHint}}`, sortScore: conv }});
      return;
    }}
    if (isGoodRating && (String(s.st_signal || '').includes('右侧趋势低吸') || (s.top_pattern_sig === '偏多' && b20 < 10))) {{
      const conv = sc * 0.45 + upVal * 0.25 + btBonus + 5;
      buyNow.push({{ s, tag: '右侧多头低吸', reason: `${{s.st_signal || s.trend_status}} · ${{s.top_pattern !== '常态震荡' ? s.top_pattern : s.macd_signal}}${{btHint}}`, sortScore: conv }});
      return;
    }}

    // 4. 临近观察 / 变盘埋伏
    if (isGoodRating && bh && px <= bh * 1.065) {{
      const dist = ((px - bh) / bh * 100).toFixed(1);
      watchNear.push({{ s, tag: `距买区+${{dist}}%`, reason: `再回踩约 ${{dist}}% 即进买区（${{esc(s.ideal_buy_zone)}}）${{btHint}}` }});
    }} else if (String(s.boll_status || '').includes('收口') || (j <= 8 && sc >= 55)) {{
      watchNear.push({{ s, tag: j <= 8 ? '超跌待企稳' : '布林收口变盘', reason: `${{s.boll_status}} · 等待放量阳线确认${{btHint}}` }});
    }}
  }});

  buyNow.sort((a, b) => b.sortScore - a.sortScore);
  return {{ heldAdvice, buyNow, watchNear, sellTp, stopAlert }};
}}

function setMonSection(k) {{
  monSection = k || 'FOCUS';
  renderMonitor();
  try {{
    const el = document.getElementById('mon-count-hint');
    if (el && el.getBoundingClientRect().top < 0) el.scrollIntoView({{ behavior: 'smooth', block: 'start' }});
  }} catch (e) {{}}
}}
function goMonPage(n) {{
  if (!Number.isFinite(n) || n < 1) return;
  monPage = Math.round(n);
  renderMonitor();
}}
function renderMonitor() {{
  const res = evaluateMonitorSignals();
  const {{ heldAdvice, buyNow, watchNear, sellTp, stopAlert }} = res;
  const top5Buy = buyNow.slice(0, 5);
  const totalAction = top5Buy.length + sellTp.length + stopAlert.length;
  const badge = document.getElementById('mon-badge');
  if (badge) badge.textContent = String(totalAction);

  const q = (monQuery || '').trim().toLowerCase();
  const isSearching = !!q;
  const matchMon = (item) => {{
    if (!q) return true;
    const s = item.s || {{}};
    const hzLabels = [s.h_short, s.h_mid, s.h_long].map(h => (h && h.label) || '').join(' ');
    const txt = [
      s.name, s.symbol, s.industry, s.board, s.matched_board, s.rating, s.action_label,
      s.ideal_buy_zone, item.tag, item.reason, hzLabels
    ].join(' ').toLowerCase();
    return txt.includes(q);
  }};
  const toNum = (v) => {{ const n = Number(v); return Number.isFinite(n) ? n : 0; }};

  const rawStop = stopAlert.map(x => Object.assign({{}}, x, {{ cat: 'STOP', prio: 0 }}));
  const rawHeld = heldAdvice.map(x => Object.assign({{}}, x, {{ cat: 'HELD', prio: 1 }}));
  const rawBuy = buyNow.map((x, i) => Object.assign({{}}, x, {{ cat: 'BUY', prio: i < 5 ? 2 : 4, top: i < 5 }}));
  const rawSell = sellTp.map(x => Object.assign({{}}, x, {{ cat: 'SELL', prio: 3 }}));
  const rawSellTop = rawSell.slice().sort((a, b) => toNum(b.sortScore) - toNum(a.sortScore) || toNum(b.s.overall_score) - toNum(a.s.overall_score)).slice(0, 5);
  const rawWatch = watchNear.map(x => Object.assign({{}}, x, {{ cat: 'WATCH', prio: 5 }}));
  const dedupe = (items) => {{
    const m = new Map();
    items.forEach(it => {{
      const k = it.s && it.s.key;
      const prev = m.get(k);
      if (!prev || (it.prio || 9) < (prev.prio || 9) || ((it.prio || 9) === (prev.prio || 9) && toNum(it.sortScore) > toNum(prev.sortScore))) m.set(k, it);
    }});
    return Array.from(m.values());
  }};

  const focusRaw = dedupe([...rawStop, ...rawHeld, ...rawBuy.filter(x => x.top), ...rawSellTop]);
  const allRaw = dedupe([...rawStop, ...rawHeld, ...rawBuy, ...rawSell, ...rawWatch]);

  const fStop = rawStop.filter(matchMon);
  const fHeld = rawHeld.filter(matchMon);
  const fBuy = rawBuy.filter(matchMon);
  const fSell = rawSell.filter(matchMon);
  const fWatch = rawWatch.filter(matchMon);
  const fSellTop = rawSellTop.filter(matchMon);
  const fFocus = dedupe([...fStop, ...fHeld, ...fBuy.filter(x => x.top), ...fSellTop]);
  const fAll = dedupe([...fStop, ...fHeld, ...fBuy, ...fSell, ...fWatch]);

  const catMap = {{ FOCUS: fFocus, HELD: fHeld, STOP: fStop, BUY: fBuy, SELL: fSell, WATCH: fWatch, ALL: fAll }};
  let items = (catMap[monSection] || fFocus).slice();

  if (monSort === 'score') {{
    items.sort((a, b) => toNum(b.s.overall_score) - toNum(a.s.overall_score));
  }} else if (monSort === 'chg') {{
    items.sort((a, b) => toNum(b.s.change_pct) - toNum(a.s.change_pct));
  }} else if (monSort === 'name') {{
    items.sort((a, b) => String(a.s.name || '').localeCompare(String(b.s.name || ''), 'zh'));
  }} else {{
    items.sort((a, b) => (a.prio - b.prio) || (toNum(b.sortScore) - toNum(a.sortScore)) || (toNum(b.s.overall_score) - toNum(a.s.overall_score)));
  }}

  const monClearBtn = document.getElementById('mon-search-clear');
  if (monClearBtn) monClearBtn.style.display = q ? 'block' : 'none';
  const monSumEl = document.getElementById('mon-search-summary');
  if (monSumEl) {{
    if (isSearching) {{
      const hitSet = new Set([...fHeld, ...fBuy, ...fSell, ...fStop, ...fWatch].map(x => x.s.key));
      monSumEl.textContent = `搜索「${{monQuery.trim()}}」命中 ${{hitSet.size}} 只标的 · 当前显示 ${{items.length}} 条`;
    }} else {{
      monSumEl.textContent = '';
    }}
  }}

  const rawCounts = {{
    FOCUS: focusRaw.length, HELD: rawHeld.length, STOP: rawStop.length,
    BUY: rawBuy.length, SELL: rawSell.length, WATCH: rawWatch.length, ALL: allRaw.length
  }};
  const quickEl = document.getElementById('mon-quick');
  if (quickEl) {{
    const tabs = [
      ['FOCUS', '重点', focusRaw.length, '止损 / 持仓 / 精选买点 / 止盈'],
      ['HELD', '持仓', rawHeld.length, '我的持仓体检'],
      ['STOP', '止损', rawStop.length, '跌破止损预警'],
      ['BUY', '买点', rawBuy.length, '买点候选（Top 5 优先）'],
      ['SELL', '止盈', rawSell.length, '止盈 / 过热 / 减持'],
      ['WATCH', '观察', rawWatch.length, '临近买区 / 变盘观察'],
      ['ALL', '全部', allRaw.length, '全部信号（已按股票去重）']
    ];
    quickEl.innerHTML = tabs.map(([k, label, cnt, tip]) =>
      `<button type="button" class="mpill ${{monSection === k ? 'active' : ''}}" data-monsec="${{k}}" role="tab" aria-selected="${{monSection === k ? 'true' : 'false'}}" title="${{tip}}">${{label}} <span class="num">${{cnt}}</span></button>`
    ).join('');
    quickEl.querySelectorAll('[data-monsec]').forEach(btn => {{
      btn.addEventListener('click', () => setMonSection(btn.dataset.monsec || 'FOCUS'));
    }});
  }}

  const strip = document.getElementById('mon-strip-text');
  if (strip) {{
    const buyNames = top5Buy.slice(0, 4).map(x => `<a href="${{esc(x.s.report_href)}}" style="color:var(--up);font-weight:700;text-decoration:none;">${{esc(x.s.name)}}</a>`).join('、') || '暂无';
    const sellNames = [...stopAlert, ...sellTp].slice(0, 3).map(x => `<a href="${{esc(x.s.report_href)}}" style="color:var(--down);font-weight:700;text-decoration:none;">${{esc(x.s.name)}}</a>`).join('、') || '暂无';
    strip.innerHTML = `<span class="t-pill t-bull">🏆 今日精选买点 Top${{top5Buy.length}}</span><span>${{buyNames}}</span><span class="muted">|</span><span class="t-pill t-bear">高抛/止损预警 (${{sellTp.length + stopAlert.length}})</span><span>${{sellNames}}</span>`;
  }}

  [...top5Buy.slice(0, 3), ...stopAlert].forEach(item => {{
    const k = item.s.key + ':' + item.tag;
    if (!notifiedKeys.has(k)) {{
      notifiedKeys.add(k);
      if (monSoundOn) playBeep();
      if (monNotifyOn && 'Notification' in window && Notification.permission === 'granted') {{
        try {{ new Notification(`AlphaScope 监控提醒：${{item.s.name}}`, {{ body: `${{item.tag}} · 现价 ${{item.s.price}} | ${{item.reason}}` }}); }} catch (e) {{}}
      }}
    }}
  }});
  const monTime = document.getElementById('mon-time');
  if (monTime) monTime.textContent = '8s实盘刷新：' + new Date().toTimeString().slice(0, 8);

  const kpiEl = document.getElementById('mon-kpi');
  const boardsEl = document.getElementById('mon-boards');
  if (!kpiEl || !boardsEl) return;
  const kpiCards = [
    {{ key: 'BUY', title: '🏆 今日精选买点', val: `${{top5Buy.length}} <span style="font-size:13px;color:var(--muted);">/ ${{buyNow.length}} 只</span>`, sub: '综合分 × 空间 × 回测胜率', valStyle: 'color:var(--up);', border: '' }},
    {{ key: 'HELD', title: '💼 我的持仓体检', val: `${{heldAdvice.length}} <span style="font-size:13px;color:var(--muted);">只</span>`, sub: heldAdvice.length ? '基于持仓成本与实盘价测算' : '可在首页点 +仓 录入成本', valStyle: 'color:var(--amber);', border: '' }},
    {{ key: 'SELL', title: '🔴 高抛止盈 / 减持', val: `${{sellTp.length}} <span style="font-size:13px;color:var(--muted);">只</span>`, sub: '触及止盈/过热/评级走弱', valStyle: 'color:var(--down);', border: '' }},
    {{ key: 'STOP', title: '🚨 跌破止损预警', val: `${{stopAlert.length}} <span style="font-size:13px;color:var(--muted);">只</span>`, sub: '实时价跌破预设止损位', valStyle: `color:${{stopAlert.length ? '#dc2626' : 'var(--muted)'}};`, border: stopAlert.length ? 'var(--up)' : '' }}
  ];
  kpiEl.innerHTML = kpiCards.map(c => `<button type="button" class="pulse-card${{monSection === c.key ? ' active' : ''}}" style="width:100%;${{c.border ? 'border-color:' + c.border + ';' : ''}}" title="点击只看这一类"><div class="pulse-top"><span>${{c.title}}</span></div><div class="pulse-val num" style="${{c.valStyle}}">${{c.val}}</div><div class="pulse-sub">${{c.sub}}</div></button>`).join('');
  kpiEl.querySelectorAll('button.pulse-card').forEach((btn, idx) => btn.addEventListener('click', () => setMonSection(kpiCards[idx].key)));

  const monKey = [q, monSection, monSort, monPageSize,
    (document.getElementById('mon-min-sc') || {{}}).value || '',
    (document.getElementById('mon-max-b20') || {{}}).value || ''].join('|');
  if (monKey !== monLastKey) {{ monLastKey = monKey; monPage = 1; }}
  const total = items.length;
  const totalPages = Math.max(1, Math.ceil(total / monPageSize));
  if (monPage > totalPages) monPage = totalPages;
  if (monPage < 1) monPage = 1;
  const pageStart = (monPage - 1) * monPageSize;
  const pageItems = items.slice(pageStart, pageStart + monPageSize);

  const catLabel = {{ FOCUS: '重点信号', HELD: '持仓体检', STOP: '止损预警', BUY: '买点候选', SELL: '止盈 / 减持', WATCH: '观察池', ALL: '全部信号' }}[monSection] || '信号';
  const hintEl = document.getElementById('mon-count-hint');
  if (hintEl) hintEl.innerHTML = `显示 <strong>${{total}}</strong> 条 · ${{catLabel}} · 第 <strong>${{total ? monPage : 0}}</strong> / ${{total ? totalPages : 1}} 页${{monSort === 'priority' ? ' · 按优先级排序' : ''}}`;

  const catPill = {{ STOP: 't-bear', HELD: 't-warn', BUY: 't-bull', SELL: 't-warn', WATCH: 't-neu' }};
  if (!total) {{
    if (isSearching) {{
      const qTxt = esc(monQuery.trim());
      boardsEl.innerHTML = `<div class="empty-box" style="padding:26px 16px;text-align:center;line-height:1.8;">监控池里没有找到匹配「${{qTxt}}」的标的。<div style="margin-top:10px;"><button type="button" class="xl-btn primary" data-q="${{qTxt}}" onclick="window.openStockSearch(this.dataset.q)">去全市场搜索「${{qTxt}}」›</button></div></div>`;
    }} else {{
      boardsEl.innerHTML = `<div class="empty-box" style="padding:24px 16px;text-align:center;">当前分类暂无符合条件的标的。</div>`;
    }}
  }} else {{
    const rows = pageItems.map(({{ s, tag, reason, cat, top }}) => {{
      const chg = Number(s.change_pct || 0);
      const chgCls = chg > 0 ? 'up' : (chg < 0 ? 'down' : 'flat');
      const curPrefix = s.currency === 'HKD' ? 'HK$' : (s.currency === 'USD' ? '$' : '');
      const sc = toNum(s.overall_score);
      const tagText = top ? `精选 · ${{tag}}` : tag;
      return `<tr onclick="window.location.href='${{esc(s.report_href)}}'">
        <td class="left"><div class="stock-title"><span class="${{boardCls(s)}}">${{esc(s.board)}}</span><a class="stock-name" href="${{esc(s.report_href)}}" onclick="event.stopPropagation()">${{esc(s.name)}}</a><span class="muted num" style="font-size:11.5px;">${{esc(s.symbol)}}</span></div><div class="cell-sub num">综合 ${{sc.toFixed(1)}}${{s.rating ? ' · ' + esc(s.rating) : ''}}</div></td>
        <td class="num"><span class="${{chgCls}}" style="font-weight:800;">${{curPrefix}}${{Number(s.price || 0).toFixed(2)}}</span> <span class="muted">(${{fmt(s.change_pct, '%', 2, true)}})</span></td>
        <td class="left"><span class="t-pill ${{catPill[cat] || 't-neu'}}">${{esc(tagText)}}</span></td>
        <td class="left mon-reason">${{esc(reason)}}</td>
        <td class="num" style="font-size:12px;">${{esc(s.ideal_buy_zone || '—')}}</td>
        <td class="num" style="font-size:12px;"><span style="color:#dc2626;">止损 ${{fmt(s.st_stop || s.stop_loss_price, '', 2)}}</span> / <span style="color:#059669;">目标 ${{fmt(s.st_tp || s.target_price_cons, '', 2)}}</span></td>
      </tr>`;
    }}).join('');
    boardsEl.innerHTML = `<div class="mon-table-card"><div class="mon-table-head"><strong>${{catLabel}}（${{total}} 条）</strong><span class="muted">第 ${{pageStart + 1}}-${{Math.min(pageStart + monPageSize, total)}} 条 · 点击任意行看研报</span></div><div style="overflow-x:auto;"><table class="fin-table mon-table" data-no-fold="1"><thead><tr><th class="left">股票</th><th>实时价 / 涨跌</th><th class="left">信号</th><th class="left">触发依据</th><th>理想买区</th><th>止损 / 目标</th></tr></thead><tbody>${{rows}}</tbody></table></div></div>`;
  }}

  const pg = document.getElementById('mon-pager');
  if (pg) {{
    if (total <= monPageSize) {{
      pg.style.display = 'none';
      pg.innerHTML = '';
    }} else {{
      pg.style.display = 'flex';
      let nums = [];
      const push = n => nums.push(`<button type="button" class="as-pg-btn${{n === monPage ? ' on' : ''}}" onclick="goMonPage(${{n}})">${{n}}</button>`);
      if (totalPages <= 7) {{
        for (let n = 1; n <= totalPages; n++) push(n);
      }} else {{
        push(1);
        let from = Math.max(2, monPage - 1), to = Math.min(totalPages - 1, monPage + 1);
        if (from > 2) nums.push('<span class="as-pg-dots">…</span>');
        for (let n = from; n <= to; n++) push(n);
        if (to < totalPages - 1) nums.push('<span class="as-pg-dots">…</span>');
        push(totalPages);
      }}
      pg.innerHTML = `<span class="as-pg-info">共 <strong>${{total}}</strong> 条 · 第 <strong>${{monPage}}</strong> / ${{totalPages}} 页</span><span class="as-pg-btns"><button type="button" class="as-pg-btn" onclick="goMonPage(${{monPage - 1}})" ${{monPage === 1 ? 'disabled' : ''}}>‹ 上一页</button>${{nums.join('')}}<button type="button" class="as-pg-btn" onclick="goMonPage(${{monPage + 1}})" ${{monPage === totalPages ? 'disabled' : ''}}>下一页 ›</button></span>`;
    }}
  }}

  const srotEl = document.getElementById('sector-rot-box');
  if (srotEl && MARKET_SNAP && (MARKET_SNAP.top_sectors || []).length) {{
    const topB = (MARKET_SNAP.top_sectors || []).map(x => `<span class="t-pill t-bull" style="margin:2px;">${{esc(x.name)}} ${{fmt(x.chg_pct, '%', 2, true)}} (领涨:${{esc(x.leader_name || '—')}})</span>`).join('');
    const botB = (MARKET_SNAP.bottom_sectors || []).map(x => `<span class="t-pill t-bear" style="margin:2px;">${{esc(x.name)}} ${{fmt(x.chg_pct, '%', 2, true)}}</span>`).join('');
    const topC = (MARKET_SNAP.top_concepts || []).map(x => `<span class="t-pill t-warn" style="margin:2px;">${{esc(x.name)}} ${{fmt(x.chg_pct, '%', 2, true)}}</span>`).join('');
    srotEl.innerHTML = `<div style="border:1px solid var(--line);border-radius:12px;padding:12px 14px;background:var(--surface-2);font-size:12px;line-height:1.9;">
      <div style="margin-bottom:6px;"><strong style="color:var(--up);">🔥 领涨行业前8：</strong>${{topB}}</div>
      ${{topC ? `<div style="margin-bottom:6px;"><strong style="color:var(--amber);">⚡ 热门概念前8：</strong>${{topC}}</div>` : ''}}
      <div><strong style="color:var(--down);">❄️ 轮动走弱前8：</strong>${{botB}}</div>
    </div>`;
  }}
}}

const monSortEl = document.getElementById('mon-sort');
if (monSortEl) monSortEl.addEventListener('change', () => {{ monSort = monSortEl.value || 'priority'; renderMonitor(); }});
const monPageSizeEl = document.getElementById('mon-pagesize');
if (monPageSizeEl) monPageSizeEl.addEventListener('change', () => {{ monPageSize = parseInt(monPageSizeEl.value, 10) || 15; monPage = 1; renderMonitor(); }});
document.addEventListener('click', function (ev) {{
  const d = document.getElementById('mon-thres');
  if (d && d.open && !d.contains(ev.target)) d.open = false;
}});


const monSoundBtn = document.getElementById('mon-sound-btn');
if (monSoundBtn) {{
  monSoundBtn.addEventListener('click', () => {{
    monSoundOn = !monSoundOn;
    monSoundBtn.textContent = monSoundOn ? '🔊 提示音: 开' : '🔇 提示音: 关';
    if (monSoundOn) playBeep();
  }});
}}
['mon-min-sc', 'mon-max-b20'].forEach(id => {{
  const el = document.getElementById(id);
  if (el) el.addEventListener('input', renderMonitor);
}});

const monSearchEl = document.getElementById('mon-search');
if (monSearchEl) {{
  let _monSearchTimer = null;
  const applyMonSearch = () => {{
    monQuery = monSearchEl.value || '';
    monSection = 'ALL';
    renderMonitor();
  }};
  monSearchEl.addEventListener('input', () => {{
    clearTimeout(_monSearchTimer);
    _monSearchTimer = setTimeout(applyMonSearch, 100);
  }});
  monSearchEl.addEventListener('search', applyMonSearch);
  monSearchEl.addEventListener('keydown', ev => {{
    if (ev.key === 'Enter') {{ clearTimeout(_monSearchTimer); applyMonSearch(); }}
    if (ev.key === 'Escape') {{ monSearchEl.value = ''; applyMonSearch(); }}
  }});
}}
const monSearchClear = document.getElementById('mon-search-clear');
if (monSearchClear) {{
  monSearchClear.addEventListener('click', () => {{
    const el = document.getElementById('mon-search');
    if (el) {{ el.value = ''; el.focus(); }}
    monQuery = '';
    monSection = 'FOCUS';
    renderMonitor();
  }});
}}

const monNotifyBtn = document.getElementById('mon-notify-btn');
if (monNotifyBtn) {{
  monNotifyBtn.addEventListener('click', async () => {{
    if (!('Notification' in window)) {{ alert('当前浏览器不支持桌面通知'); return; }}
    if (!monNotifyOn) {{
      const perm = Notification.permission === 'granted' ? 'granted' : await Notification.requestPermission();
      if (perm === 'granted') {{
        monNotifyOn = true;
        monNotifyBtn.textContent = '🔔 桌面提醒: 开';
        renderMonitor();
      }} else {{
        alert('浏览器未授予通知权限。请在地址栏左侧的网站设置里允许通知后再打开。');
      }}
    }} else {{
      monNotifyOn = false;
      monNotifyBtn.textContent = '🔔 桌面提醒: 关';
    }}
  }});
}}

document.querySelectorAll('#density-switch .seg-item').forEach(b => b.classList.toggle('active', b.dataset.density === activeDensity));
applyView(activeView, false);

/* ================= 网页端 0-Token 盘中实时行情自动刷新 ================= */
let liveAuto = true;
let liveTimer = null;
const LIVE_BASE_TIME = {json.dumps(updated_at)};

function loadQtBatch(codes) {{
  return new Promise(resolve => {{
    if (!codes.length) {{ resolve(); return; }}
    const sc = document.createElement('script');
    sc.charset = 'gbk';
    sc.src = 'https://qt.gtimg.cn/q=' + codes.join(',') + '&_t=' + Date.now();
    sc.onload = () => {{ sc.remove(); resolve(); }};
    sc.onerror = () => {{ sc.remove(); resolve(); }};
    document.head.appendChild(sc);
  }});
}}

async function fetchLiveQuotes(manual = false) {{
  const statusEl = document.getElementById('live-status');
  const codes = Array.from(new Set(STOCKS.map(s => s.tencent_code).filter(Boolean).concat(['sh000001','sz399001','sz399006','hkHSI','usIXIC'])));
  if (!codes.length) return;
  if (manual && statusEl) statusEl.textContent = '⏳ 正在拉取实盘最新报价...';

  const batches = [];
  for (let i = 0; i < codes.length; i += 60) batches.push(codes.slice(i, i + 60));
  await Promise.all(batches.map(loadQtBatch));

  let updatedCnt = 0;
  STOCKS.forEach(s => {{
    const raw = window['v_' + s.tencent_code];
    if (!raw || typeof raw !== 'string') return;
    const p = raw.split('~');
    const livePx = parseFloat(p[3]);
    const prevClose = parseFloat(p[4]);
    if (!livePx || livePx <= 0 || Number.isNaN(livePx)) return;
    s.price = livePx;
    if (prevClose && prevClose > 0 && !Number.isNaN(prevClose)) {{
      s.change_pct = Number((((livePx - prevClose) / prevClose) * 100).toFixed(2));
    }}
    if (s.fair_value_mid && s.fair_value_mid > 0) {{
      s.upside_pct = Number((((s.fair_value_mid - livePx) / livePx) * 100).toFixed(1));
    }}
    if (s.base_pe_ttm && s.base_price && s.base_price > 0) {{
      s.pe_ttm = Number((s.base_pe_ttm * (livePx / s.base_price)).toFixed(2));
    }}
    if (s.ma20 && s.ma20 > 0) {{
      s.bias20_pct = Number((((livePx - s.ma20) / s.ma20) * 100).toFixed(2));
    }}
    updatedCnt += 1;
  }});

  if (updatedCnt > 0) {{
    renderAll();
    const nowStr = new Date().toTimeString().slice(0, 8);
    if (statusEl) {{
      statusEl.innerHTML = `<span style="color:var(--down);font-weight:700;">🟢 8s实盘同步(${{updatedCnt}}只) · ${{nowStr}}</span>（现价/涨跌/PE/空间/持仓盈亏）｜ <span class="muted">📅 日线基准：${{esc(LIVE_BASE_TIME)}}</span>`;
    }}
  }}
  const idxDefs = [['sh000001','上证'],['sz399001','深成'],['sz399006','创业板'],['hkHSI','恒生'],['usIXIC','纳指']];
  const idxEl = document.getElementById('idx-items');
  if (idxEl) {{
    idxEl.innerHTML = idxDefs.map(([c, nm]) => {{
      const raw = window['v_' + c];
      if (!raw) return `<span class="muted">${{nm}} —</span>`;
      const p = raw.split('~');
      const px = parseFloat(p[3]); const prev = parseFloat(p[4]);
      const chg = prev > 0 ? ((px - prev) / prev * 100) : 0;
      const cls = chg > 0 ? 'up' : (chg < 0 ? 'down' : 'flat');
      return `<span><strong>${{nm}}</strong> <span class="${{cls}}">${{px.toFixed(2)}} (${{chg > 0 ? '+' : ''}}${{chg.toFixed(2)}}%)</span></span>`;
    }}).join('');
  }}
}}

function syncLiveTimer() {{
  if (liveTimer) {{ clearInterval(liveTimer); liveTimer = null; }}
  const btn = document.getElementById('live-toggle');
  if (btn) btn.textContent = liveAuto ? '🟢 实时: 开' : '⏸️ 实时: 关';
  if (liveAuto) {{
    liveTimer = setInterval(() => {{
      if (!document.hidden) fetchLiveQuotes(false);
    }}, 8000);
  }}
}}

const liveToggleBtn = document.getElementById('live-toggle');
if (liveToggleBtn) {{
  liveToggleBtn.addEventListener('click', () => {{
    liveAuto = !liveAuto;
    try {{ localStorage.setItem('alphascope_live', liveAuto ? '1' : '0'); }} catch (e) {{}}
    syncLiveTimer();
    if (liveAuto) fetchLiveQuotes(true);
  }});
}}
const liveRefBtn = document.getElementById('live-refresh');
if (liveRefBtn) liveRefBtn.addEventListener('click', () => fetchLiveQuotes(true));

try {{
  if (localStorage.getItem('alphascope_live') === '0') liveAuto = false;
}} catch (e) {{}}
syncLiveTimer();
if (liveAuto) setTimeout(() => fetchLiveQuotes(false), 300);

/* ================= 网页端即时诊股（任意股票 0-Token） ================= */
function loadScriptVar(src) {{
  return new Promise(resolve => {{
    const sc = document.createElement('script');
    sc.charset = 'gbk';
    sc.src = src + (src.includes('?') ? '&' : '?') + '_t=' + Date.now();
    sc.onload = () => {{ sc.remove(); resolve(true); }};
    sc.onerror = () => {{ sc.remove(); resolve(false); }};
    document.head.appendChild(sc);
  }});
}}

function calcEMA(arr, period) {{
  const k = 2 / (period + 1);
  const out = [];
  let prev = arr[0];
  for (let i = 0; i < arr.length; i++) {{
    prev = i === 0 ? arr[0] : (arr[i] * k + prev * (1 - k));
    out.push(prev);
  }}
  return out;
}}

function calcSMA(arr, period) {{
  return arr.map((_, i) => {{
    if (i + 1 < period) return null;
    let s = 0;
    for (let j = i - period + 1; j <= i; j++) s += arr[j];
    return s / period;
  }});
}}

window.runQuickAnalyze = async function(overrideQ = null) {{
  const inp = document.getElementById('qa-input');
  const q = (overrideQ || (inp ? inp.value : '') || '').trim();
  const box = document.getElementById('qa-result');
  if (!q || !box) return;
  if (overrideQ && inp) inp.value = overrideQ;
  box.innerHTML = `<div class="empty-box">⏳ 正在直连行情与 150 日 K 线计算「${{esc(q)}}」...</div>`;

  let tc = '';
  let dispName = q;
  if (/^(sh|sz|hk|us)[A-Za-z0-9.]+$/i.test(q)) {{
    const pfx = q.slice(0, 2).toLowerCase();
    let body = q.slice(2);
    if (pfx === 'us') {{
      // 美股行情接口只认大写且不接受交易所后缀（usAAPL 可以，usapl / usAAPL.OQ 都会被判无匹配）
      body = body.toUpperCase().replace(/\\.(OQ|N|A|AM|PK|US)$/, '');
    }}
    tc = pfx + body;
  }} else {{
    await loadScriptVar('https://smartbox.gtimg.cn/s3/?v=2&t=all&q=' + encodeURIComponent(q));
    const hint = String(window.v_hint || '');
    // 候选里混着指数、权证、分级、ETF，按类型与名称匹配度挑选，避免「腾讯」被解析成腾讯济安指数
    const cands = hint.split('^').map(s => s.split('~')).filter(p => p.length >= 5 && p[1]);
    let best = null, bestScore = -1e9;
    for (const p of cands) {{
      const type = String(p[4] || ''); const nm = String(p[2] || '');
      let sc = 0;
      if (type.indexOf('GP') === 0) sc += 100;
      if (type === 'ZS' || type === 'QZ' || type === 'LOF' || type === 'FJ') sc -= 60;
      if (nm === q) sc += 40; else if (nm.indexOf(q) >= 0) sc += 10;
      if (/etf|购|沽|牛证|熊证|adr/i.test(nm)) sc -= 30;
      if (sc > bestScore) {{ bestScore = sc; best = p; }}
    }}
    if (best) {{
      const mkt = best[0]; const rawCode = best[1]; const code = rawCode.split('.')[0];
      dispName = best[2] || code;
      if (mkt === 'sh' || mkt === 'sz' || mkt === 'bj') tc = mkt + code;
      else if (mkt === 'hk') tc = 'hk' + code.padStart(5, '0');
      else if (mkt === 'us') tc = 'us' + code.toUpperCase();
    }}
  }}
  if (!tc) {{
    if (/^\\d{{6}}$/.test(q)) tc = (q.startsWith('6') || q.startsWith('9') ? 'sh' : 'sz') + q;
    else if (/^\\d{{5}}$/.test(q)) tc = 'hk' + q;
    else if (/^[A-Za-z]{{1,5}}$/.test(q)) tc = 'us' + q.toUpperCase();
  }}
  if (!tc) {{
    box.innerHTML = `<div class="empty-box">未找到「${{esc(q)}}」，请尝试输入 6 位 A 股代码、5 位港股代码或美股代码。</div>`;
    return;
  }}

  window.__qa_kline = null;
  // 先取行情：美股 K 线必须用行情返回的带后缀代码（如 AAPL.OQ）才能拿到完整日线
  await loadScriptVar('https://qt.gtimg.cn/q=' + tc);
  const qraw = String(window['v_' + tc] || '').split('~');
  let ktc = tc;
  if (tc.indexOf('us') === 0 && qraw[2] && qraw[2].indexOf('.') > 0) ktc = 'us' + qraw[2].toUpperCase();
  // K 线多源兜底：腾讯镜像 → 腾讯主站 → 主站不复权（主站 fqkline 会间歇返回 501，必须有退路）
  const kcands = [];
  if (ktc.indexOf('us') === 0) {{
    kcands.push(['proxy.finance.qq.com/ifzqgtimg/appstock/app/usfqkline/get', ktc]);
    kcands.push(['ifzq.gtimg.cn/appstock/app/usfqkline/get', ktc]);
  }} else if (ktc.indexOf('hk') === 0) {{
    kcands.push(['proxy.finance.qq.com/ifzqgtimg/appstock/app/hkfqkline/get', ktc]);
    kcands.push(['ifzq.gtimg.cn/appstock/app/hkfqkline/get', ktc]);
  }} else {{
    kcands.push(['proxy.finance.qq.com/ifzqgtimg/appstock/app/fqkline/get', ktc]);
    kcands.push(['ifzq.gtimg.cn/appstock/app/fqkline/get', ktc]);
    kcands.push(['ifzq.gtimg.cn/appstock/app/kline/kline', ktc]);
  }}
  let krows = [];
  for (let ci = 0; ci < kcands.length && !krows.length; ci++) {{
    window.__qa_kline = null;
    await loadScriptVar('https://' + kcands[ci][0] + '?param=' + kcands[ci][1] + ',day,,,150,qfq&_var=__qa_kline');
    const kroot = (window.__qa_kline && window.__qa_kline.data && window.__qa_kline.data[kcands[ci][1]]) || {{}};
    krows = kroot.qfqday || kroot.day || [];
  }}
  if (!krows.length) {{
    box.innerHTML = `<div class="empty-box">未能拉取到 ${{esc(tc)}} 的历史 K 线数据（部分海外/退市代码不支持）。</div>`;
    return;
  }}

  const name = (qraw[1] && qraw[1] !== '1') ? qraw[1] : dispName;
  const sym = tc.slice(2);
  const mkt = tc.startsWith('hk') ? 'HK' : (tc.startsWith('us') ? 'US' : 'A');
  const dates = krows.map(r => r[0]);
  const opens = krows.map(r => parseFloat(r[1]));
  const closes = krows.map(r => parseFloat(r[2]));
  const highs = krows.map(r => parseFloat(r[3]));
  const lows = krows.map(r => parseFloat(r[4]));
  const vols = krows.map(r => parseFloat(r[5] || 0));

  const livePx = parseFloat(qraw[3]) || closes[closes.length - 1];
  const prevClose = parseFloat(qraw[4]) || closes[closes.length - 2] || livePx;
  const chgPct = prevClose > 0 ? ((livePx - prevClose) / prevClose * 100) : 0;

  const ma5 = calcSMA(closes, 5); const ma10 = calcSMA(closes, 10); const ma20 = calcSMA(closes, 20); const ma60 = calcSMA(closes, 60);
  const ema12 = calcEMA(closes, 12); const ema26 = calcEMA(closes, 26);
  const dif = ema12.map((v, i) => v - ema26[i]);
  const dea = calcEMA(dif, 9);
  const hist = dif.map((v, i) => (v - dea[i]) * 2);

  // RSI14 & KDJ9
  let avgG = 0, avgL = 0;
  for (let i = 1; i <= Math.min(14, closes.length - 1); i++) {{
    const d = closes[i] - closes[i - 1];
    if (d > 0) avgG += d; else avgL -= d;
  }}
  avgG /= 14; avgL /= 14;
  for (let i = 15; i < closes.length; i++) {{
    const d = closes[i] - closes[i - 1];
    avgG = (avgG * 13 + Math.max(0, d)) / 14;
    avgL = (avgL * 13 + Math.max(0, -d)) / 14;
  }}
  const rsi14 = avgL === 0 ? 100 : (100 - 100 / (1 + avgG / avgL));

  let k = 50, d = 50;
  for (let i = 0; i < closes.length; i++) {{
    const lo9 = Math.min(...lows.slice(Math.max(0, i - 8), i + 1));
    const hi9 = Math.max(...highs.slice(Math.max(0, i - 8), i + 1));
    const rsv = hi9 > lo9 ? ((closes[i] - lo9) / (hi9 - lo9) * 100) : 50;
    k = 2 / 3 * k + 1 / 3 * rsv;
    d = 2 / 3 * d + 1 / 3 * k;
  }}
  const j = 3 * k - 2 * d;

  const n = closes.length - 1;
  const m5 = ma5[n], m10 = ma10[n], m20 = ma20[n], m60 = ma60[n];
  const bias20 = m20 ? ((livePx - m20) / m20 * 100) : 0;
  const sup20 = Math.min(...lows.slice(-20));
  const res20 = Math.max(...highs.slice(-20));
  const trend = (m5 && m10 && m20 && m5 > m10 && m10 > m20 && livePx >= m20) ? '多头排列' : ((m5 && m10 && m20 && m5 < m10 && m10 < m20 && livePx <= m20) ? '空头排列' : '震荡整理');
  const macdTxt = dif[n] >= 0 ? (dif[n] >= dea[n] ? '零轴上方多头区' : '高位回调死叉区') : (dif[n] >= dea[n] ? '零轴下方反弹金叉区' : '零轴下方空头区');
  const advice = bias20 >= 14 ? '短线乖离过高（防追高）' : (trend === '多头排列' ? '顺势低吸（回踩MA10参考）' : (j < 10 ? '极度超卖（轻仓博弈反弹）' : '震荡区间高抛低吸'));

  const chgCls = chgPct > 0 ? 'up' : (chgPct < 0 ? 'down' : 'flat');
  box.innerHTML = `
    <div style="border:1px solid var(--line);border-radius:12px;padding:16px;background:var(--surface-2);margin-bottom:14px;">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:12px;">
        <div>
          <strong style="font-size:18px;">${{esc(name)}}</strong> <span class="muted num">${{esc(sym)}} · ${{mkt}}股</span>
          <span class="${{chgCls}} num" style="font-size:20px;font-weight:800;margin-left:12px;">${{livePx.toFixed(2)}} (${{chgPct > 0 ? '+' : ''}}${{chgPct.toFixed(2)}}%)</span>
        </div>
        <button id="qa-add-btn" type="button" class="xl-btn primary">⭐ 加入我的监控列表</button>
      </div>
      <div style="display:grid;grid-template-columns:repeat(6,1fr);gap:10px;">
        <div class="pulse-card" style="cursor:default;padding:10px 12px;"><div class="pulse-top">均线趋势</div><div style="font-weight:800;margin-top:4px;">${{trend}}</div><div class="pulse-sub num">BIAS20 ${{fmt(bias20,'%',1,true)}}</div></div>
        <div class="pulse-card" style="cursor:default;padding:10px 12px;"><div class="pulse-top">MACD状态</div><div style="font-weight:800;margin-top:4px;">${{macdTxt}}</div><div class="pulse-sub num">柱 ${{hist[n].toFixed(3)}}</div></div>
        <div class="pulse-card" style="cursor:default;padding:10px 12px;"><div class="pulse-top">KDJ (9,3,3)</div><div style="font-weight:800;margin-top:4px;">J = ${{j.toFixed(1)}}</div><div class="pulse-sub num">K=${{k.toFixed(1)}} D=${{d.toFixed(1)}}</div></div>
        <div class="pulse-card" style="cursor:default;padding:10px 12px;"><div class="pulse-top">RSI(14)</div><div style="font-weight:800;margin-top:4px;">${{rsi14.toFixed(1)}}</div><div class="pulse-sub">${{rsi14 >= 70 ? '超买偏热' : (rsi14 <= 35 ? '超卖低位' : '中性区')}}</div></div>
        <div class="pulse-card" style="cursor:default;padding:10px 12px;"><div class="pulse-top">20日支撑/阻力</div><div class="num" style="font-weight:800;margin-top:4px;">${{sup20.toFixed(2)}} / ${{res20.toFixed(2)}}</div><div class="pulse-sub num">MA20 ${{m20 ? m20.toFixed(2) : '—'}}</div></div>
        <div class="pulse-card" style="cursor:default;padding:10px 12px;"><div class="pulse-top">短线策略</div><div style="font-weight:800;margin-top:4px;color:var(--brand);">${{advice}}</div><div class="pulse-sub">0-Token 即时计算</div></div>
      </div>
    </div>
    <div id="qa-chart" style="width:100%;height:500px;"></div>
  `;

  document.getElementById('qa-add-btn').addEventListener('click', () => {{
    const key = `${{mkt}}:${{sym}}`;
    if (!STOCKS.some(s => s.key === key)) {{
      STOCKS.unshift({{
        key, symbol: sym, tencent_code: tc, name, market: mkt, board: mkt === 'HK' ? '港' : (mkt === 'US' ? '美' : 'A'),
        a_board: mkt === 'A' ? aBoardOf(sym) : '', currency: mkt === 'HK' ? 'HKD' : (mkt === 'US' ? 'USD' : 'CNY'), industry: '自选即时加入',
        watchlist_order: 0, price: livePx, base_price: livePx, ma20: m20, change_pct: Number(chgPct.toFixed(2)),
        overall_score: 60.0, rating: '逢低关注', action_label: advice, ideal_buy_zone: `${{sup20.toFixed(2)}} ~ ${{(m20 || livePx).toFixed(2)}}`,
        buy_low: sup20, buy_high: m20 || livePx, stop_loss_price: Number((sup20 * 0.96).toFixed(2)),
        st_stop: Number((sup20 * 0.96).toFixed(2)), st_tp: Number(res20.toFixed(2)),
        tech_score: 60.0, trend_status: trend, macd_signal: macdTxt, kdj_j: Number(j.toFixed(1)),
        rsi14: Number(rsi14.toFixed(1)), bias20_pct: Number(bias20.toFixed(1)), top_pattern: '即时诊股',
        report_href: '#qa-added'
      }});
    }}
    favSet.add(key);
    saveFavs(); renderAll();
    document.getElementById('qa-add-btn').textContent = '✓ 已加入监控与自选';
  }});

  if (typeof Plotly !== 'undefined') {{
    const isDark = document.body.classList.contains('dark');
    Plotly.newPlot('qa-chart', [
      {{type:'candlestick', name:'日K', x:dates, open:opens, high:highs, low:lows, close:closes, increasing:{{line:{{color:'#dc2626'}}}}, decreasing:{{line:{{color:'#059669'}}}}, xaxis:'x', yaxis:'y'}},
      {{type:'scatter', mode:'lines', name:'MA5', x:dates, y:ma5, line:{{color:'#f59e0b', width:1.2}}, xaxis:'x', yaxis:'y'}},
      {{type:'scatter', mode:'lines', name:'MA20', x:dates, y:ma20, line:{{color:'#2563eb', width:1.5}}, xaxis:'x', yaxis:'y'}},
      {{type:'scatter', mode:'lines', name:'MA60', x:dates, y:ma60, line:{{color:'#7c3aed', width:1.3}}, xaxis:'x', yaxis:'y'}},
      {{type:'bar', name:'成交量', x:dates, y:vols, marker:{{color:closes.map((c,i) => c >= opens[i] ? 'rgba(220,38,38,0.45)' : 'rgba(5,150,105,0.45)')}}, xaxis:'x', yaxis:'y2'}},
      {{type:'bar', name:'MACD柱', x:dates, y:hist, marker:{{color:hist.map(v => v >= 0 ? '#dc2626' : '#059669')}}, xaxis:'x', yaxis:'y3'}},
      {{type:'scatter', mode:'lines', name:'DIF', x:dates, y:dif, line:{{color:'#2563eb', width:1.3}}, xaxis:'x', yaxis:'y3'}},
      {{type:'scatter', mode:'lines', name:'DEA', x:dates, y:dea, line:{{color:'#f59e0b', width:1.3}}, xaxis:'x', yaxis:'y3'}}
    ], {{
      xaxis:{{rangeslider:{{visible:false}}, type:'category', nticks:8}},
      yaxis:{{domain:[0.44, 1], title:'价格'}},
      yaxis2:{{domain:[0.24, 0.40], title:'量'}},
      yaxis3:{{domain:[0.0, 0.20], title:'MACD'}},
      margin:{{t:24, b:32, l:50, r:16}}, legend:{{orientation:'h', y:1.06}},
      paper_bgcolor:'transparent', plot_bgcolor: isDark ? '#141c2c' : '#fafbfd',
      font:{{family:'PingFang SC, Microsoft YaHei, sans-serif', size:11.5, color: isDark ? '#cbd5e1' : '#334155'}}
    }}, {{responsive:true, displaylogo:false}});
  }}
}};

const qaBtn = document.getElementById('qa-run-btn');
if (qaBtn) qaBtn.addEventListener('click', () => runQuickAnalyze());
const qaInp = document.getElementById('qa-input');
if (qaInp) qaInp.addEventListener('keydown', ev => {{ if (ev.key === 'Enter') runQuickAnalyze(); }});

/* ================= 全市场搜索深链：index.html?qa=<腾讯代码或关键词> ================= */
window.__asQuickAnalyze = function(q) {{
  try {{
    document.querySelectorAll('.ntab').forEach(t => t.classList.remove('active'));
    document.querySelectorAll('.ppanel').forEach(p => p.classList.remove('active'));
    const panel = document.getElementById('pp-analyze');
    if (panel) panel.classList.add('active');
    const inp = document.getElementById('qa-input');
    if (inp) inp.value = q || '';
    const m = document.getElementById('gs-mask');
    if (m) m.classList.remove('gs-on');
    if (typeof window.runQuickAnalyze === 'function') window.runQuickAnalyze(q || null);
  }} catch (e) {{}}
}};
(function() {{
  try {{
    const qa = new URLSearchParams(location.search).get('qa');
    if (!qa) return;
    setTimeout(function() {{
      window.__asQuickAnalyze(qa);
      try {{ if (history.replaceState) history.replaceState(null, '', location.pathname + location.hash); }} catch (e) {{}}
    }}, 150);
  }} catch (e) {{}}
}})();
</script>
<!--AS_SEARCH-->
</body>
</html>"""
