"""静态投研门户站点生成器 v3.2（同花顺风格高频信息列表 + 暗/浅双盘面 + 申万中文领域，适配 GitHub Pages）。"""

from __future__ import annotations

import html
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

from ..config import AppConfig


# 英文行业名 → 简洁中文领域映射（兜底港/美股及缓存未命中的标的）
_EN_INDUSTRY_MAP: Dict[str, str] = {
    "insurance - life": "非银·人寿保险",
    "insurance - diversified": "非银·综合保险",
    "insurance - property & casualty": "非银·财产保险",
    "insurance": "非银·保险",
    "oil & gas e&p": "石化·油气开采",
    "oil & gas integrated": "石化·油气综合",
    "thermal coal": "煤炭·煤炭开采",
    "coal": "煤炭·煤炭开采",
    "electrical equipment & parts": "电力设备·电机",
    "specialty industrial machinery": "机械·工业自动化",
    "farm & heavy construction machinery": "机械·工程机械",
    "aerospace & defense": "军工·航空装备",
    "semiconductors": "电子·半导体",
    "electronic components": "电子·元件",
    "consumer electronics": "电子·消费电子",
    "beverages - wineries & distilleries": "消费·白酒",
    "packaged foods": "消费·休闲食品",
    "furnishings, fixtures & appliances": "家电·智能家居",
    "household & personal products": "家电·生活电器",
    "software - infrastructure": "计算机·网络安全",
    "software - application": "计算机·软件开发",
    "specialty chemicals": "化工·新材料",
    "other industrial metals & mining": "有色·金属新材料",
    "farm products": "农林牧渔·种植",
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
    # 分批每批最多 80 只，防止 URL 过长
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
                # 去掉申万二级末尾的 Ⅱ / Ⅲ 罗马数字，显示更简洁
                l2_clean = re.sub(r"[ⅠⅡⅢⅣ]+$", "", l2).strip()
                if code and l1:
                    out[code] = f"{l1}·{l2_clean}" if (l2_clean and l2_clean != l1) else l1
        except Exception:
            continue
    return out


def _normalize_industry(raw: str, market: str, symbol: str, cn_map: Dict[str, str], name_ind_map: Dict[str, str], name: str) -> str:
    """将行业统一规范为简洁中文领域，彻底消除英文行业混排。"""
    if market == "A" and symbol in cn_map:
        return cn_map[symbol]
    # 港股若与已调研 A 股同名或同主体（如中国海洋石油/中国海油），优先复用统一中文申万领域
    norm_name = re.sub(r"(股份|集团|控股|有限公司|海洋|石油|-W|W)$", "", name or "").strip()
    if norm_name and norm_name in name_ind_map:
        return name_ind_map[norm_name]
    low = (raw or "").strip().lower()
    if low in _EN_INDUSTRY_MAP:
        return _EN_INDUSTRY_MAP[low]
    for k, v in _EN_INDUSTRY_MAP.items():
        if k in low:
            return v
    # 若已经是中文且不是空值，直接保留并清理罗马数字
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
    if symbol.startswith("300") or symbol.startswith("301"):
        return "创"
    if symbol.startswith(("8", "4", "92")):
        return "北"
    if symbol.startswith("6"):
        return "沪"
    return "深"


def _inject_back_bar(raw_html: str, home_href: str = "../index.html", title_hint: str = "") -> str:
    """在复制进静态站点的研报 HTML 顶部注入与 v3.0 浅色主题统一的轻量返回导航条。"""
    if 'id="alphascope-portal-nav"' in raw_html:
        return raw_html
    bar = f"""
<div id="alphascope-portal-nav" style="position:sticky;top:0;z-index:999;height:44px;background:rgba(255,255,255,0.92);backdrop-filter:blur(10px);border-bottom:1px solid #e5e9f0;padding:0 20px;display:flex;align-items:center;justify-content:space-between;gap:12px;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif;">
  <a href="{_esc(home_href)}" style="color:#0f172a;text-decoration:none;font-weight:700;font-size:13.5px;display:inline-flex;align-items:center;gap:6px;padding:5px 12px;border-radius:8px;background:#f1f5f9;">← 返回 AlphaScope 列表</a>
  <span style="color:#64748b;font-size:12.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">{_esc(title_hint)}</span>
</div>
"""
    return re.sub(r"(<body[^>]*>)", r"\1" + bar, raw_html, count=1, flags=re.IGNORECASE)


def _extract_html_title(html_text: str, fallback: str) -> str:
    m = re.search(r"<title>(.*?)</title>", html_text, flags=re.IGNORECASE | re.S)
    if m:
        return html.unescape(m.group(1)).replace(" · AlphaScope", "").strip()
    return fallback


def _dedupe_latest_stock_jsons(reports_dir: Path, cross_href_by_sym: Dict[str, str]) -> List[Dict[str, Any]]:
    """读取 reports/ 下每个标的最新一份 JSON 研报快照，并补全中文申万领域与核心策略字段。"""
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

    # 批量获取官方中文申万行业
    a_syms = [data["ticker"]["symbol"] for (_g, data, _p) in latest_by_key.values() if data["ticker"]["market"] == "A"]
    cn_ind_map = _fetch_cn_industries(a_syms)
    name_ind_map: Dict[str, str] = {}
    for (_g, data, _p) in latest_by_key.values():
        tk = data["ticker"]
        if tk["market"] == "A" and tk["symbol"] in cn_ind_map:
            norm = re.sub(r"(股份|集团|控股|有限公司|海洋|石油|-W|W)$", "", tk["name"] or "").strip()
            if norm:
                name_ind_map[norm] = cn_ind_map[tk["symbol"]]

    # 读取可选的自选股原始排序（若存在 ths_top30_audit.json，用于提供“自选顺序”排序维度）
    watchlist_order: Dict[str, int] = {}
    audit_path = reports_dir / "ths_top30_audit.json"
    if audit_path.exists():
        try:
            ad = json.loads(audit_path.read_text(encoding="utf-8"))
            for row in ad.get("stocks") or []:
                watchlist_order[f"A:{row['symbol']}"] = int(row.get("order", 999))
                hs = row.get("h_sibling")
                if hs and hs.get("symbol"):
                    watchlist_order[f"HK:{hs['symbol']}"] = int(row.get("order", 999))
                    if row["symbol"] in cross_href_by_sym:
                        cross_href_by_sym.setdefault(hs["symbol"], cross_href_by_sym[row["symbol"]])
        except Exception:
            pass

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

        items.append(
            {
                "symbol": tk["symbol"],
                "name": tk["name"],
                "market": tk["market"],
                "board": _board_tag(tk["market"], tk["symbol"]),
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
                "cross_href": cross_href_by_sym.get(tk["symbol"], ""),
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

    comparisons = _collect_comparison_pages(reports_dir)
    cross_href_by_sym: Dict[str, str] = {}
    for c in comparisons:
        if c["file"].startswith("cross_"):
            parts = c["file"].split("_")
            if len(parts) >= 2:
                cross_href_by_sym[parts[1]] = c["href"]

    stocks = _dedupe_latest_stock_jsons(reports_dir, cross_href_by_sym)

    needed_files = {s["report_file"] for s in stocks} | {c["file"] for c in comparisons}
    for old_f in out_reports.glob("*.html"):
        if old_f.name not in needed_files:
            old_f.unlink(missing_ok=True)

    for s in stocks:
        src = reports_dir / s["report_file"]
        if src.exists():
            txt = src.read_text(encoding="utf-8")
            injected = _inject_back_bar(
                txt, home_href="../index.html", title_hint=f"{s['name']} ({s['symbol']} · {s['market']}股 · {s['industry']})"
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
    buy_cnt = sum(1 for s in stocks if s["rating"] in ("强烈推荐", "建议买入"))
    watch_cnt = sum(1 for s in stocks if s["rating"] == "逢低关注")
    hold_cnt = sum(1 for s in stocks if s["rating"] == "中性观望")
    sell_cnt = sum(1 for s in stocks if s["rating"] in ("谨慎减持", "回避"))

    industries = sorted({s["industry"] for s in stocks if s.get("industry")})
    ind_options = '<option value="ALL">全部领域</option>' + "".join(
        f'<option value="{_esc(ind)}">{_esc(ind)}</option>' for ind in industries
    )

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
  --up: #dc2626;      /* A股红涨 */
  --down: #059669;    /* A股绿跌 */
  --warn: #d97706;
  --shadow: 0 1px 2px rgba(15,23,42,0.04), 0 4px 14px rgba(15,23,42,0.04);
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
  --up: #ff4d4f;      /* 同花顺高亮红涨 */
  --down: #00d26a;    /* 同花顺高亮绿跌 */
  --warn: #fbbf24;
  --shadow: 0 4px 18px rgba(0,0,0,0.45);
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
.wrap {{ max-width: 1400px; margin: 0 auto; padding: 0 16px; }}

/* 顶部紧凑导航条 */
.top-nav {{
  background: var(--surface); border-bottom: 1px solid var(--line);
  position: sticky; top: 0; z-index: 120;
}}
.top-nav-in {{
  display: flex; justify-content: space-between; align-items: center; height: 50px; gap: 12px; flex-wrap: wrap;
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

/* 首屏紧凑统计 + 标签条（让列表直接出现在首屏上方） */
.header-strip {{
  margin: 12px 0 10px; background: var(--surface); border: 1px solid var(--line);
  border-radius: 12px; padding: 10px 14px; box-shadow: var(--shadow);
  display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap;
}}
.portal-tabs {{ display: flex; gap: 4px; flex-wrap: wrap; }}
.ptab {{
  border: none; background: transparent; color: var(--muted); font-family: inherit;
  font-size: 13.5px; font-weight: 700; padding: 7px 14px; border-radius: 8px; cursor: pointer;
  white-space: nowrap; transition: all .15s ease;
}}
.ptab:hover {{ background: var(--surface-alt); color: var(--ink); }}
.ptab.active {{ background: var(--brand); color: #fff; }}

.kpi-pills {{ display: flex; align-items: center; gap: 6px; flex-wrap: wrap; font-size: 12px; }}
.kpi-pill {{
  border: 1px solid var(--line); background: var(--surface-alt); color: var(--ink-2);
  padding: 4px 10px; border-radius: 999px; cursor: pointer; font-weight: 600;
  display: inline-flex; align-items: center; gap: 5px; transition: all .12s ease;
}}
.kpi-pill:hover, .kpi-pill.active {{ border-color: var(--brand); background: var(--brand-soft); color: var(--brand); }}
.dot {{ width: 7px; height: 7px; border-radius: 50%; display: inline-block; }}

.ppanel {{ display: none; }}
.ppanel.active {{ display: block; }}

/* 筛选工具条 */
.toolbar {{
  display: flex; flex-wrap: wrap; gap: 8px; align-items: center; justify-content: space-between;
  margin-bottom: 10px; padding: 10px 12px; background: var(--surface);
  border: 1px solid var(--line); border-radius: 12px; box-shadow: var(--shadow);
}}
.tb-left, .tb-right {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
.search-input {{
  width: 230px; padding: 6px 11px; border-radius: 8px; border: 1px solid var(--line);
  font-size: 13px; background: var(--surface-alt); color: var(--ink); outline: none;
}}
.search-input:focus {{ border-color: var(--brand); background: var(--surface); }}
.seg-group {{ display: inline-flex; border: 1px solid var(--line); border-radius: 8px; overflow: hidden; background: var(--surface-alt); }}
.seg-btn {{
  border: none; background: transparent; color: var(--ink-2); padding: 6px 11px;
  font-size: 12.5px; font-weight: 600; cursor: pointer;
}}
.seg-btn + .seg-btn {{ border-left: 1px solid var(--line); }}
.seg-btn.active {{ background: var(--brand); color: #fff; }}
.sel-ctrl {{
  padding: 6px 10px; border-radius: 8px; border: 1px solid var(--line);
  font-size: 12.5px; background: var(--surface-alt); color: var(--ink); outline: none; cursor: pointer;
}}
.count-hint {{ font-size: 12px; color: var(--muted); white-space: nowrap; }}

/* 同花顺风格高密度行情+策略数据表 */
.table-shell {{
  background: var(--surface); border: 1px solid var(--line); border-radius: 12px;
  box-shadow: var(--shadow); overflow: hidden;
}}
.table-scroll {{ overflow-x: auto; max-height: 76vh; overflow-y: auto; }}
table.ths-table {{
  width: 100%; border-collapse: separate; border-spacing: 0; font-size: 13px;
}}
table.ths-table thead th {{
  position: sticky; top: 0; z-index: 20; background: var(--th-bg);
  color: var(--muted); font-weight: 700; font-size: 12px; padding: 9px 10px;
  border-bottom: 1px solid var(--line); white-space: nowrap; text-align: right;
  user-select: none;
}}
table.ths-table thead th.left {{ text-align: left; }}
table.ths-table thead th.center {{ text-align: center; }}
table.ths-table thead th.sortable {{ cursor: pointer; transition: color .12s; }}
table.ths-table thead th.sortable:hover {{ color: var(--ink); }}
table.ths-table thead th.sort-active {{ color: var(--brand); }}
.sort-arrow {{ display: inline-block; margin-left: 3px; font-size: 10px; opacity: 0.75; }}

/* 冻结左侧 序号/代码/名称，横向滚动体验如桌面行情软件 */
.sticky-c1 {{ position: sticky; left: 0; z-index: 10; background: inherit; width: 40px; min-width: 40px; }}
.sticky-c2 {{ position: sticky; left: 40px; z-index: 10; background: inherit; width: 88px; min-width: 88px; }}
.sticky-c3 {{ position: sticky; left: 128px; z-index: 10; background: inherit; width: 126px; min-width: 126px; box-shadow: 2px 0 6px -2px rgba(15,23,42,0.08); }}
table.ths-table thead th.sticky-c1,
table.ths-table thead th.sticky-c2,
table.ths-table thead th.sticky-c3 {{ z-index: 30; background: var(--th-bg); }}

table.ths-table tbody tr {{
  background: var(--surface); cursor: pointer; transition: background .1s ease;
}}
table.ths-table tbody tr:nth-child(even) {{ background: var(--surface-alt); }}
table.ths-table tbody tr:hover {{ background: var(--surface-hover); }}
table.ths-table tbody td {{
  padding: 8px 10px; border-bottom: 1px solid var(--line-soft);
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
.btag-hk {{ background: rgba(124,58,237,0.14); color: #7c3aed; }}
body.dark .btag-hk {{ background: rgba(167,139,250,0.2); color: #c4b5fd; }}
.btag-us {{ background: rgba(29,78,216,0.14); color: #1d4ed8; }}
body.dark .btag-us {{ background: rgba(96,165,250,0.2); color: #93c5fd; }}

.name-wrap {{ display: inline-flex; align-items: center; gap: 5px; }}
.stock-link {{ color: var(--ink); text-decoration: none; font-weight: 700; font-size: 13.5px; }}
.stock-link:hover {{ color: var(--brand); text-decoration: underline; }}
.ah-mini {{
  font-size: 10px; font-weight: 800; padding: 1px 5px; border-radius: 4px;
  background: var(--brand-soft); color: var(--brand); text-decoration: none;
}}
.ah-mini:hover {{ background: var(--brand); color: #fff; }}

.ind-pill {{
  display: inline-block; max-width: 118px; overflow: hidden; text-overflow: ellipsis;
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
.strat-cell {{
  max-width: 155px; overflow: hidden; text-overflow: ellipsis;
  font-size: 12.5px; font-weight: 600; color: var(--ink-2);
}}
.warn-dot {{
  display: inline-block; margin-left: 4px; font-size: 11px; color: var(--warn);
  title: "短线乖离偏高/有排雷项";
}}
.open-mini {{
  display: inline-block; padding: 3px 9px; border-radius: 6px; font-size: 12px; font-weight: 700;
  background: var(--brand-soft); color: var(--brand); text-decoration: none;
}}
.open-mini:hover {{ background: var(--brand); color: #fff; }}

/* 备选紧凑卡片视图 */
.stock-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }}
.stock-card {{
  background: var(--surface); border: 1px solid var(--line); border-radius: 12px;
  padding: 14px 16px; display: flex; flex-direction: column; gap: 10px;
  box-shadow: var(--shadow); transition: border-color .15s;
}}
.stock-card:hover {{ border-color: var(--brand); }}

/* 对比专题卡 */
.cmp-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }}
.cmp-card {{
  display: block; text-decoration: none; color: inherit;
  background: var(--surface); border: 1px solid var(--line); border-radius: 12px;
  padding: 16px 18px; box-shadow: var(--shadow); transition: transform .12s, border-color .12s;
}}
.cmp-card:hover {{ transform: translateY(-2px); border-color: var(--brand); }}
.badge {{ display: inline-flex; padding: 2px 8px; border-radius: 999px; font-size: 11.5px; font-weight: 700; }}
.badge-blue {{ background: var(--brand-soft); color: var(--brand); }}
.badge-purple {{ background: rgba(124,58,237,0.12); color: #7c3aed; }}
.cmp-title {{ font-size: 15px; font-weight: 800; margin: 10px 0 6px; color: var(--ink); }}
.cmp-cta {{ font-size: 12.5px; font-weight: 700; color: var(--brand); }}

.panel {{
  background: var(--surface); border: 1px solid var(--line); border-radius: 12px;
  padding: 18px 20px; box-shadow: var(--shadow);
}}
.empty-box {{ padding: 42px; text-align: center; color: var(--muted); }}
.footer {{
  margin: 14px 0 36px; padding: 12px 16px; background: var(--surface); border: 1px solid var(--line);
  border-radius: 10px; font-size: 12px; color: var(--muted); line-height: 1.7;
}}
@media (max-width: 1024px) {{
  .stock-grid, .cmp-grid {{ grid-template-columns: repeat(2, 1fr); }}
}}
@media (max-width: 680px) {{
  .stock-grid, .cmp-grid {{ grid-template-columns: 1fr; }}
  .search-input {{ width: 100%; }}
}}
</style>
</head>
<body>

<nav class="top-nav">
  <div class="wrap top-nav-in">
    <div class="brand">
      <span class="brand-mark">A</span>
      AlphaScope 投研看盘
      <span class="muted" style="font-size:12px;font-weight:500;">· 共 {len(stocks)} 只 · 均分 {avg_score:.1f}</span>
    </div>
    <div class="nav-right">
      <span class="nav-meta num">更新：{_esc(updated_at)}</span>
      <button id="theme-toggle" class="theme-btn" type="button">🌙 同花顺深黑</button>
    </div>
  </div>
</nav>

<main class="wrap">
  <!-- 首屏紧凑标签 + 评级快筛条 -->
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

  <!-- 面板 1：同花顺风格自选股列表 -->
  <div id="pp-stocks" class="ppanel active">
    <div class="toolbar">
      <div class="tb-left">
        <input id="search-box" class="search-input" type="search" placeholder="搜索 股名 / 代码 / 领域 / 策略..." />
        <div class="seg-group" id="mkt-tabs">
          <button class="seg-btn active" data-mkt="ALL">全部</button>
          <button class="seg-btn" data-mkt="A">A股</button>
          <button class="seg-btn" data-mkt="HK">港股</button>
          <button class="seg-btn" data-mkt="US">美股</button>
        </div>
        <select id="ind-sel" class="sel-ctrl">{ind_options}</select>
        <select id="preset-sort" class="sel-ctrl">
          <option value="overall_score:desc">按综合评分 ↓</option>
          <option value="watchlist_order:asc">按自选原顺序 ↑</option>
          <option value="change_pct:desc">按今日涨幅 ↓</option>
          <option value="upside_pct:desc">按估值空间 ↓</option>
          <option value="dividend_yield_pct:desc">按股息率 ↓</option>
          <option value="roe_pct:desc">按 ROE ↓</option>
          <option value="pe_ttm:asc">按低 PE ↑</option>
        </select>
      </div>
      <div class="tb-right">
        <span id="count-hint" class="count-hint num">显示 {len(stocks)} 只 · 点击任意表头排序，点击行打开研报</span>
        <div class="seg-group" id="view-tabs">
          <button class="seg-btn active" data-view="table">📋 列表</button>
          <button class="seg-btn" data-view="cards">🃏 卡片</button>
        </div>
      </div>
    </div>

    <!-- 同花顺风格高密度表格视图（默认） -->
    <div id="table-view" class="table-shell">
      <div class="table-scroll">
        <table class="ths-table">
          <thead>
            <tr>
              <th class="center sticky-c1 sortable" data-col="watchlist_order" title="点击按自选原顺序排序">#</th>
              <th class="left sticky-c2 sortable" data-col="symbol">代码</th>
              <th class="left sticky-c3 sortable" data-col="name">名称</th>
              <th class="left sortable" data-col="industry">领域</th>
              <th class="sortable" data-col="price">现价</th>
              <th class="sortable" data-col="change_pct">涨幅</th>
              <th class="sortable sort-active" data-col="overall_score">综合分<span class="sort-arrow">▼</span></th>
              <th class="center sortable" data-col="rating">评级</th>
              <th class="sortable" data-col="pe_ttm">PE-TTM</th>
              <th class="sortable" data-col="dividend_yield_pct">股息率</th>
              <th class="sortable" data-col="upside_pct">估值空间</th>
              <th class="sortable" data-col="roe_pct">ROE</th>
              <th class="sortable" data-col="profit_yoy_pct">净利同比</th>
              <th class="center sortable" data-col="trend_status">趋势</th>
              <th class="left">理想买区</th>
              <th class="left">操作策略</th>
              <th class="center">研报</th>
            </tr>
          </thead>
          <tbody id="ths-tbody"></tbody>
        </table>
      </div>
    </div>

    <!-- 备选卡片视图（默认隐藏） -->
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
        <span class="muted" style="font-size:12px;">右上角 = 质优价廉“黄金击球区” ｜ 悬停查看指标，点击气泡直达研报</span>
      </div>
      <div id="portal-quad" style="width:100%;height:460px;"></div>
    </div>
  </div>

  <footer class="footer">
    <strong>看盘提示与免责声明：</strong>行情涨跌遵循 A/港股红涨绿跌惯例；⚠️ 表示短线乖离率 BIAS20 ≥ 15%（防追高）或存在 2 项以上财务排雷提示。全部数据源自公开市场接口确定性计算，仅供投研参考，不构成任何投资建议。
  </footer>
</main>

<script>
const STOCKS = {json.dumps(stocks, ensure_ascii=False)};
let activeMarket = 'ALL';
let activeRating = 'ALL';
let activeInd = 'ALL';
let activeView = 'table';
let sortCol = 'overall_score';
let sortDir = 'desc';
let quadRendered = false;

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

function getFilteredSorted() {{
  const q = (document.getElementById('search-box').value || '').trim().toLowerCase();
  let list = STOCKS.filter(s => {{
    if (activeMarket !== 'ALL' && s.market !== activeMarket) return false;
    if (!matchRating(s.rating)) return false;
    if (activeInd !== 'ALL' && s.industry !== activeInd) return false;
    if (!q) return true;
    return (s.name + ' ' + s.symbol + ' ' + s.industry + ' ' + s.rating + ' ' + s.action_label + ' ' + s.trend_status).toLowerCase().includes(q);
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
      // 负 PE（亏损）排到低 PE 排序的末尾，不误排最前
      const pa = na <= 0 ? (sortDir === 'asc' ? 1e11 : -1e11) : na;
      const pb = nb <= 0 ? (sortDir === 'asc' ? 1e11 : -1e11) : nb;
      return sortDir === 'asc' ? pa - pb : pb - pa;
    }}
    return sortDir === 'asc' ? na - nb : nb - na;
  }});
  return list;
}}

function updateSortHeaders() {{
  document.querySelectorAll('table.ths-table thead th.sortable').forEach(th => {{
    const col = th.dataset.col;
    const oldArrow = th.querySelector('.sort-arrow');
    if (oldArrow) oldArrow.remove();
    if (col === sortCol) {{
      th.classList.add('sort-active');
      const sp = document.createElement('span');
      sp.className = 'sort-arrow';
      sp.textContent = sortDir === 'asc' ? '▲' : '▼';
      th.appendChild(sp);
    }} else {{
      th.classList.remove('sort-active');
    }}
  }});
}}

function renderAll() {{
  const list = getFilteredSorted();
  const isDark = document.body.classList.contains('dark');
  const rStyles = isDark ? ratingDarkStyle : ratingBadgeStyle;
  document.getElementById('count-hint').textContent = `显示 ${{list.length}} / ${{STOCKS.length}} 只 · 点击表头排序 · 点击行进研报`;

  // 1. 渲染同花顺列表
  const tbody = document.getElementById('ths-tbody');
  if (!list.length) {{
    tbody.innerHTML = '<tr><td colspan="17" class="empty-box">未匹配到标的，请放宽搜索或筛选条件。</td></tr>';
  }} else {{
    tbody.innerHTML = list.map((s, idx) => {{
      const chg = Number(s.change_pct || 0);
      const chgCls = chg > 0 ? 'up' : (chg < 0 ? 'down' : 'flat');
      const curPrefix = s.currency === 'HKD' ? 'HK$' : (s.currency === 'USD' ? '$' : '');
      const bCls = s.market === 'HK' ? 'btag btag-hk' : (s.market === 'US' ? 'btag btag-us' : 'btag');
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
        ? `<a class="ah-mini" href="${{esc(s.cross_href)}}" onclick="event.stopPropagation()" title="打开 A+H 跨市场比价与市值对账页">A+H</a>` : '';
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

  // 2. 若切到卡片视图才渲染紧凑卡片
  const cardEl = document.getElementById('card-view');
  if (activeView === 'cards') {{
    cardEl.innerHTML = list.map(s => {{
      const chg = Number(s.change_pct || 0);
      const chgCls = chg > 0 ? 'up' : (chg < 0 ? 'down' : 'flat');
      const rSt = rStyles[s.rating] || '';
      return `<article class="stock-card" style="cursor:pointer;" onclick="window.location.href='${{esc(s.report_href)}}'">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;">
          <div>
            <div style="font-weight:800;font-size:15.5px;">${{esc(s.name)}} <span class="num muted" style="font-size:12px;font-weight:600;">${{esc(s.symbol)}}</span></div>
            <div class="muted" style="font-size:12px;margin-top:2px;">${{esc(s.market)}}股 · ${{esc(s.industry)}}</div>
          </div>
          <div style="text-align:right;">
            <div class="num" style="font-size:19px;font-weight:800;">${{Number(s.overall_score).toFixed(1)}}</div>
            <span class="r-badge" style="${{rSt}}">${{esc(s.rating)}}</span>
          </div>
        </div>
        <div class="num" style="display:flex;align-items:baseline;gap:10px;">
          <span class="${{chgCls}}" style="font-size:18px;">${{Number(s.price).toFixed(2)}}</span>
          <span class="${{chgCls}}" style="font-size:13px;">${{fmt(s.change_pct,'%',2,true)}}</span>
          <span class="muted" style="margin-left:auto;font-size:12px;">${{esc(s.trend_status)}}</span>
        </div>
        <div class="num" style="display:grid;grid-template-columns:repeat(3,1fr);gap:6px;padding:8px;border-radius:8px;background:var(--surface-alt);font-size:12px;">
          <div><div class="muted">PE</div><b>${{fmt(s.pe_ttm,'x',1)}}</b></div>
          <div><div class="muted">股息</div><b>${{fmt(s.dividend_yield_pct,'%',2)}}</b></div>
          <div><div class="muted">空间</div><b>${{fmt(s.upside_pct,'%',1,true)}}</b></div>
        </div>
        <div style="display:flex;justify-content:space-between;align-items:center;font-size:12px;padding-top:6px;border-top:1px solid var(--line-soft);">
          <span class="muted">策略：<strong style="color:var(--ink);">${{esc(s.action_label)}}</strong></span>
          <a class="open-mini" href="${{esc(s.report_href)}}" onclick="event.stopPropagation()">研报 →</a>
        </div>
      </article>`;
    }}).join('') || '<div class="empty-box" style="grid-column:1/-1;">无匹配标的</div>';
  }}

  updateSortHeaders();
}}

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

// 事件绑定：门户主 Tab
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

// 事件绑定：顶部评级快筛
document.querySelectorAll('#rating-pills .kpi-pill').forEach(btn => {{
  btn.addEventListener('click', () => {{
    document.querySelectorAll('#rating-pills .kpi-pill').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    activeRating = btn.dataset.rating;
    // 自动切回列表页
    document.querySelector('.ptab[data-ptab="stocks"]').click();
    renderAll();
  }});
}});

// 事件绑定：表头点击排序（同花顺核心交互）
document.querySelectorAll('table.ths-table thead th.sortable').forEach(th => {{
  th.addEventListener('click', () => {{
    const col = th.dataset.col;
    if (sortCol === col) {{
      sortDir = sortDir === 'desc' ? 'asc' : 'desc';
    }} else {{
      sortCol = col;
      sortDir = (col === 'watchlist_order' || col === 'symbol' || col === 'pe_ttm') ? 'asc' : 'desc';
    }}
    renderAll();
  }});
}});

document.getElementById('search-box').addEventListener('input', renderAll);
document.getElementById('ind-sel').addEventListener('change', e => {{ activeInd = e.target.value; renderAll(); }});
document.getElementById('preset-sort').addEventListener('change', e => {{
  const [c, d] = e.target.value.split(':');
  sortCol = c; sortDir = d;
  renderAll();
}});

document.querySelectorAll('#mkt-tabs .seg-btn').forEach(btn => {{
  btn.addEventListener('click', () => {{
    document.querySelectorAll('#mkt-tabs .seg-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    activeMarket = btn.dataset.mkt;
    renderAll();
  }});
}});

document.querySelectorAll('#view-tabs .seg-btn').forEach(btn => {{
  btn.addEventListener('click', () => {{
    document.querySelectorAll('#view-tabs .seg-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    activeView = btn.dataset.view;
    document.getElementById('table-view').style.display = activeView === 'table' ? 'block' : 'none';
    document.getElementById('card-view').style.display = activeView === 'cards' ? 'grid' : 'none';
    renderAll();
  }});
}});

// 亮白 / 同花顺深黑 盘面切换（记忆偏好）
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
try {{
  if (localStorage.getItem('alphascope_theme') === 'dark') applyTheme(true);
  else renderAll();
}} catch (e) {{
  renderAll();
}}
</script>
</body>
</html>"""
