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
from .live_stock import inject_live_stock_script, write_live_assets
from .readability import inject_readability_scripts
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


def _report_kline_trade_date(data: Dict[str, Any]) -> str:
    """从研报审计记录提取最新 K 线交易日；提取不到时返回空字符串。"""
    for chk in ((data.get("data_audit") or {}).get("checks") or []):
        m = re.search(r"最新至\s*(\d{4}-\d{2}-\d{2})", str(chk.get("detail") or ""))
        if m:
            return m.group(1)
    return ""


def _report_trade_date(data: Dict[str, Any], fallback: str = "") -> str:
    """优先使用 K 线交易日；旧研报缺少审计记录时才退回生成日期。"""
    kline_date = _report_kline_trade_date(data)
    if kline_date:
        return kline_date
    m2 = re.match(r"(\d{4}-\d{2}-\d{2})", str(fallback or data.get("generated_at") or ""))
    return m2.group(1) if m2 else ""


def _market_data_trade_date(stocks: List[Dict[str, Any]]) -> str:
    """从多只股票中取可信的最新 K 线交易日。"""
    dates = [
        str(s.get("trade_date") or "")
        for s in stocks
        if s.get("trade_date_source") == "kline_audit"
        and re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(s.get("trade_date") or ""))
    ]
    return max(dates) if dates else ""


def _rewrite_report_hrefs(html_text: str, report_file_by_key: Dict[str, str]) -> str:
    """把研报正文里指向旧日期快照的链接改成对应标的最新版报告文件，避免删除旧报告后 404。"""
    def _repl(m: re.Match[str]) -> str:
        key = f"{m.group(2)}:{m.group(1)}"
        latest = report_file_by_key.get(key)
        return f'href="{_esc(latest)}"' if latest else m.group(0)

    return re.sub(r'href="([A-Za-z0-9._-]+)_(A|HK|US)_\d{8}\.html"', _repl, html_text)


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
        linked = re.findall(r'href="([A-Za-z0-9._-]+)_(A|HK|US)_\d{8}\.html"', ctxt)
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
                sym_s = str(tk["symbol"])
                tc = ("bj" if sym_s.startswith(("92", "8", "4")) else ("sh" if sym_s.startswith(("6", "9")) else "sz")) + sym_s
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
                "trade_date_source": (
                    "kline_audit" if _report_kline_trade_date(data) else "generated_at_fallback"
                ),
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


def build_static_site(
    cfg: AppConfig,
    site_dir: Optional[Path] = None,
    *,
    full_rebuild: bool = False,
) -> Path:
    """将 reports/ 中所有研报编译为静态门户 docs/，并在 A+H 个股研报内原生嵌入跨市场对比分栏。

    安全增量合并保护：由于 reports/ 不再提交到 Git，在干净 CI runner 上仅新生成 1~2 只标的时，
    若 docs/manifest.json 已有完整研究池（且未指定 full_rebuild=True），则以既有 manifest["stocks"]
    为基线合并新增/更新标的，防止云端研报任务误清空全站 600+ 股票数据。
    """
    reports_dir = cfg.output_dir
    out_root = site_dir or (cfg.root_dir / "docs")
    out_reports = out_root / "reports"
    out_reports.mkdir(parents=True, exist_ok=True)

    (out_root / ".nojekyll").write_text("", encoding="utf-8")

    existing_manifest: Dict[str, Any] = {}
    existing_manifest_path = out_root / "manifest.json"
    if existing_manifest_path.exists():
        try:
            loaded = json.loads(existing_manifest_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                existing_manifest = loaded
        except Exception:
            existing_manifest = {}

    comparisons = _collect_comparison_pages(reports_dir)
    cross_file_by_sym: Dict[str, str] = {}
    for c in comparisons:
        if c["file"].startswith("cross_"):
            parts = c["file"].split("_")
            if len(parts) >= 2:
                cross_file_by_sym[parts[1]] = c["file"]

    stocks, sibling_key_map, cross_file_by_key, market_snapshot = _dedupe_latest_stock_jsons(reports_dir, cross_file_by_sym)
    old_stocks = existing_manifest.get("stocks") if isinstance(existing_manifest.get("stocks"), list) else []
    if not full_rebuild and old_stocks and (
        len(stocks) == 0 or len(stocks) < max(5, int(len(old_stocks) * 0.5))
    ):
        merged_by_key: Dict[str, Dict[str, Any]] = {}
        for item in old_stocks:
            if isinstance(item, dict) and item.get("key"):
                merged_by_key[str(item["key"])] = dict(item)
        fresh_cnt = len(stocks)
        for item in stocks:
            if isinstance(item, dict) and item.get("key"):
                merged_by_key[str(item["key"])] = item
        stocks = sorted(
            merged_by_key.values(),
            key=lambda x: float(x.get("overall_score") or 0.0),
            reverse=True,
        )
        if not market_snapshot and isinstance(existing_manifest.get("market_snapshot"), dict):
            market_snapshot = dict(existing_manifest["market_snapshot"])
        print(
            f"[site_builder] 增量合并模式：在现有 {len(old_stocks)} 只基线上合并 {fresh_cnt} 只新研报，共 {len(stocks)} 只"
        )
    # 全局数据日期只采信 K 线审计日期。缺少 K 线的个股可能在周末生成报告，
    # 若用 generated_at 兜底取最大值，会把非交易日误标成“收盘”。
    data_trade_date = _market_data_trade_date(stocks)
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
    # 注意：不删除 out_reports 里不在 needed_files 的历史研报文件——旧逻辑会把非最新快照的研报
    # （例如 600519_A_20261216.html）整站重建时误删，违反“保留历史研报”的约束。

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
        from ..web.export_tools import build_sectors_payload, write_tool_json

        write_tool_json(
            out_root,
            "sectors",
            build_sectors_payload(stocks, sector_summary, data_asof or datetime.now().strftime("%Y-%m-%d %H:%M")),
        )
        sector_build = {"sector_count": len(sector_summary), "pages": 0, "mode": "nuxt-json"}
    except Exception as exc:  # 板块层失败不得阻断门户主流程
        sector_build = {"sector_count": 0, "pages": 0, "error": f"{type(exc).__name__}: {exc}"}

    # 市场情绪（akshare 桥接）：两融、涨停池、龙虎榜、南向资金
    # （该块已挪到研报注入之前，见上方）

    # 组合层与筛选器：借鉴 qlib/zvt 的组合评估与 OpenBB 的 screener 思路
    portfolio_result: Dict[str, Any] = {"ok": False, "reason": "未生成"}
    try:
        from ..portfolio import build_portfolio
        from ..web.export_tools import write_tool_json

        portfolio_result = build_portfolio(cfg, market="A", href_map={str(s["symbol"]): s.get("report_href") or "" for s in stocks})
        write_tool_json(
            out_root,
            "portfolio",
            {"updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"), "report": portfolio_result},
        )
        # screener.html 已由 Nuxt /screener 接管，不再生成旧 HTML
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
        # strategies.html 已由 Nuxt /strategies 接管，不再生成旧 HTML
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

        horizon_summary = summarize_horizons(stocks)
        # horizons.html 已由 Nuxt /horizons 接管，不再生成旧 HTML
        horizon_result = horizon_summary
    except Exception as exc:  # 三视角页失败不得阻断门户
        horizon_result = {"ok": False, "reason": f"{type(exc).__name__}: {exc}"}

    # 质量×估值全景矩阵（独立投研工具页，不再占首页一级 tab）
    valuation_map_result: Dict[str, Any] = {"ok": False, "reason": "未生成"}
    try:
        from .valuation_map_site import _compact_stock
        from ..web.export_tools import write_tool_json

        rows = [_compact_stock(s) for s in stocks]
        write_tool_json(
            out_root,
            "valuation-map",
            {"updated_at": data_asof or datetime.now().strftime("%Y-%m-%d %H:%M"), "count": len(rows), "rows": rows},
        )
        valuation_map_result = {"ok": True, "count": len(stocks)}
    except Exception as exc:
        valuation_map_result = {"ok": False, "reason": f"{type(exc).__name__}: {exc}"}

    # 策略优化实验室：用点时间回测明细回答「收益最大 / 胜率最大 / 长期投资」怎么配
    optimizer_result: Dict[str, Any] = {"ok": False, "reason": "未生成"}
    try:
        from ..strategies.optimizer import build_optimizer_report
        from ..web.export_tools import write_tool_json

        opt_report = build_optimizer_report(stocks, reports_dir)
        write_tool_json(
            out_root,
            "optimizer",
            {"updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"), "report": opt_report},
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

        capital_report = build_capital_plan(stocks, reports_dir)
        # capital.html 已由 Nuxt /capital 接管，不再生成旧 HTML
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
        from .stock_calc_site import _payload as _stock_calc_payload
        from ..web.export_tools import slim_stock_calc, write_stock_calc_payload

        stock_calc_report = build_all_stock_plans(stocks, reports_dir, cfg.root_dir)
        write_stock_calc_payload(out_root, slim_stock_calc(_stock_calc_payload(stock_calc_report)), mirror=False)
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
        from .ai_plan_site import render_ai_plan_page

        plan_calc = stock_calc_report if stock_calc_result.get("ok") else None
        plan_payload = build_plan_universe(stocks, reports_dir, cfg.root_dir, plan_calc)
        (out_root / "ai_plan.html").write_text(
            render_ai_plan_page(
                plan_payload,
                datetime.now().strftime("%Y-%m-%d %H:%M"),
                docs_dir=out_root,
            ),
            encoding="utf-8",
        )
        # 旧 build_plan.html 已由 Nuxt /build-plan 路由接管，不再生成旧 HTML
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

    # 单股「收益最大操作」历史回测：逐股走步样本外 + 全样本规则 + 可信度分级
    stock_opt_result: Dict[str, Any] = {"ok": False, "reason": "未生成"}
    try:
        from ..strategies.per_stock_opt import optimize_all
        from .stock_opt_site import _payload as _stock_opt_payload
        from ..web.export_tools import slim_stock_opt, write_stock_opt_payload

        stock_opt_report = optimize_all(stocks, cfg.root_dir, use_cache=True, jobs=1)
        write_stock_opt_payload(out_root, slim_stock_opt(_stock_opt_payload(stock_opt_report)), mirror=False)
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
        from ..web.export_tools import build_lhb_payload, write_tool_json

        lhb_report = build_lhb_report(cfg.root_dir, refresh=False)
        if lhb_report.get("ok") and not lhb_report.get("degraded") and lhb_report.get("has_backtest"):
            try:
                write_snapshot(lhb_report, cfg.root_dir)
            except Exception:
                pass
        write_tool_json(out_root, "lhb", build_lhb_payload(lhb_report))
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

        paper_report = build_paper_report(cfg.root_dir, refresh=False)
        if paper_report.get("ok") and not paper_report.get("degraded"):
            try:
                write_paper_snapshot(paper_report, cfg.root_dir)
            except Exception:
                pass
        # paper.html 已由 Nuxt /paper-trading 接管，不再生成旧 HTML
        paper_result = paper_manifest_summary(paper_report)
    except Exception as exc:  # 模拟盘失败不得阻断门户
        paper_result = {"ok": False, "reason": f"{type(exc).__name__}: {exc}"}

    # 历史快照：每次构建把当天综合分 + 三视角分写进 docs/history/YYYY-MM-DD.json，
    # 再拿历史档位对最新价格做「事后对账」——这是判断评分有没有用的唯一办法
    history_result: Dict[str, Any] = {"ok": False, "reason": "未生成"}
    try:
        from ..history.store import build_history_summary, load_history, row_from_item, save_snapshot
        from ..web.export_tools import write_tool_json

        hist_dir = out_root / "history"
        hist_rows = [row_from_item(s) for s in stocks]
        # 日期用真实行情交易日而非构建日：午间/盘前构建不会生成“假当天”快照
        save_snapshot(hist_dir, hist_rows, date_str=data_trade_date or None)
        history_data = load_history(hist_dir)
        history_summary = build_history_summary(history_data)
        write_tool_json(
            out_root,
            "history",
            {"updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"), "summary": history_summary},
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
    # 保留由其它流程单独维护的 manifest 块（validation / quant_center / realtime_paper / broker_entry）；
    # 整站重建只刷新本函数负责的字段，不能把它们冲掉。
    manifest_path = out_root / "manifest.json"
    if manifest_path.exists():
        try:
            old_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            for _preserved_key in ("validation", "quant_center", "realtime_paper", "broker_entry"):
                if _preserved_key not in manifest and _preserved_key in old_manifest:
                    manifest[_preserved_key] = old_manifest[_preserved_key]
        except Exception:
            pass
    from ..utils.fs import atomic_write_json

    atomic_write_json(manifest_path, manifest, indent=None)

    # 前端数据契约（Nuxt 页面消费）：把已生成的门户数据导出为 docs/data/<page>.json
    try:
        from ..web.export_json import export_all as _export_web_json

        _export_web_json(out_root)
    except Exception as exc:  # 导出失败不得阻断旧门户
        print(f"[web-export] JSON 导出失败: {exc}")

    index_path = out_root / "index.html"
    # 「基准日线」用研报里最新 K 线交易日（收盘口径），不再用构建时间或估值模型重算时间冒充数据时间
    if not data_asof:
        data_asof = manifest.get("data_asof") or manifest["generated_at"]
    # 门户首页 index.html 由 Nuxt 构建后 sync-to-docs 同步；这里不再生成旧版整站首页。
    # 云端完整研报已迁移到 Nuxt /cloud-report；量化中心由 Nuxt /quant-center 接管。
    # 全站搜索浮层：把剩余旧页 <!--AS_SEARCH--> 占位符替换成浮层（Nuxt 页面无占位符时跳过）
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
