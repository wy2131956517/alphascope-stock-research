"""同花顺免费数据页面（docs/ths_data.html）。

展示通过 GitHub 公开项目 thsdk 获取的个股研报、7×24 快讯与问财选股结果。
数据在本地脚本刷新时写入静态 JSON，页面本身不保存任何账号或密钥。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List


def _esc(value: Any) -> str:
    return (
        str(value or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def render_ths_page(snapshot: Dict[str, Any], root: Path = Path(".")) -> str:
    """渲染同花顺免费数据页面 HTML。"""
    data = snapshot or {}
    stocks = data.get("stocks") or []
    reports = data.get("reports") or []
    news = data.get("news") or []
    wencai = data.get("wencai") or []
    updated_at = str(data.get("updated_at") or "—")
    generated_at = str(data.get("generated_at") or updated_at)
    covered = len(stocks)
    report_count = len(reports)
    news_count = len(news)
    wencai_count = sum(len((q or {}).get("rows") or []) for q in wencai if isinstance(q, dict))

    stock_options: List[str] = ['<option value="">全部自选股（按最新排序）</option>']
    for s in stocks:
        if not isinstance(s, dict):
            continue
        code = str(s.get("code") or "")
        name = str(s.get("name") or code)
        n = int(s.get("report_count") or 0)
        if not code:
            continue
        stock_options.append(
            f'<option value="{_esc(code)}">{_esc(name)}（{_esc(code)}）· {n} 篇</option>'
        )

    boot = {
        "reports": reports,
        "news": news,
        "wencai": wencai,
        "stocks": stocks,
        "updated_at": updated_at,
    }
    boot_json = json.dumps(boot, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>同花顺免费数据 · 研报 / 快讯 / 问财 · AlphaScope</title>
<style>
:root{{--ink:#0f172a;--muted:#64748b;--line:#e6eaf2;--bg:#f6f8fc;--card:#fff;--teal:#0f766e;--teal2:#115e59;--up:#b91c1c;--down:#15803d;}}
*{{box-sizing:border-box;}}
body{{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;line-height:1.65;}}
a{{color:#1d4ed8;text-decoration:none;}}
a:hover{{text-decoration:underline;}}
.topbar{{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;padding:12px 20px;background:#0f172a;color:#e2e8f0;font-size:13px;}}
.topbar a{{color:#cbd5e1;font-weight:700;}}
.topbar a:hover{{color:#fff;text-decoration:none;}}
.wrap{{max-width:1180px;margin:0 auto;padding:18px 16px 42px;}}
.hero{{background:linear-gradient(120deg,#0f766e 0%,#0f172a 70%);color:#fff;border-radius:18px;padding:22px 24px;box-shadow:0 8px 26px rgba(15,23,42,.16);}}
.hero h1{{margin:0 0 6px;font-size:22px;letter-spacing:.2px;}}
.hero .sub{{color:#cbd5e1;font-size:12.5px;}}
.badge{{display:inline-block;background:rgba(255,255,255,.14);border:1px solid rgba(255,255,255,.24);padding:2px 9px;border-radius:999px;font-size:11px;margin-left:8px;vertical-align:middle;}}
.notice{{margin:12px 0 0;padding:11px 14px;border-radius:12px;background:#fff7ed;border:1px solid #fed7aa;color:#7c2d12;font-size:12.5px;line-height:1.75;}}
.notice b{{color:#9a3412;}}
.kpis{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:14px 0;}}
@media(max-width:720px){{.kpis{{grid-template-columns:repeat(2,minmax(0,1fr));}}}}
.kpi{{background:#fff;border:1px solid var(--line);border-radius:14px;padding:12px 14px;box-shadow:0 1px 2px rgba(15,23,42,.03);}}
.kpi .k{{font-size:11px;color:var(--muted);font-weight:700;}}
.kpi .v{{font-size:21px;font-weight:800;margin-top:2px;color:var(--ink);font-variant-numeric:tabular-nums;}}
.kpi .s{{font-size:11px;color:#94a3b8;margin-top:2px;}}
.tabs{{display:flex;gap:6px;flex-wrap:wrap;margin:12px 0 10px;}}
.tab-btn{{border:1px solid var(--line);background:#fff;color:#475569;border-radius:999px;padding:7px 15px;font-size:13px;font-weight:700;cursor:pointer;}}
.tab-btn.on{{background:var(--teal);border-color:var(--teal);color:#fff;}}
.panel{{background:#fff;border:1px solid var(--line);border-radius:16px;padding:14px 16px;box-shadow:0 1px 2px rgba(15,23,42,.03);}}
.panel[hidden]{{display:none;}}
.controls{{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:10px;}}
.controls input[type=search]{{flex:1;min-width:220px;border:1px solid #dbe3ee;border-radius:10px;padding:8px 12px;font-size:13px;outline:none;}}
.controls input[type=search]:focus{{border-color:#14b8a6;box-shadow:0 0 0 3px rgba(20,184,166,.12);}}
.controls select{{border:1px solid #dbe3ee;border-radius:10px;padding:8px 10px;font-size:13px;background:#fff;max-width:320px;}}
.count{{font-size:12px;color:var(--muted);margin-left:auto;white-space:nowrap;}}
.report-list{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;}}
@media(max-width:860px){{.report-list{{grid-template-columns:1fr;}}}}
.report{{border:1px solid #e8edf5;border-radius:13px;padding:12px 13px;background:#fcfdff;}}
.report .top{{display:flex;gap:6px;align-items:center;flex-wrap:wrap;font-size:11px;color:var(--muted);margin-bottom:5px;}}
.stock-tag{{background:#ecfdf5;color:#047857;border:1px solid #a7f3d0;border-radius:6px;padding:1px 6px;font-weight:800;}}
.org-tag{{color:#475569;font-weight:700;}}
.rating{{background:#fef2f2;color:#b91c1c;border:1px solid #fecaca;border-radius:6px;padding:1px 6px;font-weight:700;}}
.report h3{{margin:0 0 5px;font-size:14px;line-height:1.5;}}
.report h3 a{{color:#0f172a;}}
.report h3 a:hover{{color:#1d4ed8;}}
.report .meta{{font-size:11.5px;color:#64748b;margin-bottom:5px;}}
.report .abstract{{font-size:12px;color:#475569;line-height:1.7;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden;}}
.report .abstract.open{{display:block;-webkit-line-clamp:unset;}}
.more-btn{{display:none;width:100%;margin-top:10px;border:1px dashed #cbd5e1;background:#f8fafc;color:#334155;border-radius:10px;padding:9px;font-size:13px;font-weight:700;cursor:pointer;}}
.more-btn.show{{display:block;}}
.empty{{color:#94a3b8;text-align:center;padding:28px 10px;font-size:13px;}}
.news-list{{display:flex;flex-direction:column;}}
.news-item{{padding:10px 2px;border-bottom:1px solid #eef2f8;}}
.news-item:last-child{{border-bottom:none;}}
.news-item .t{{font-size:11px;color:#94a3b8;font-weight:700;font-variant-numeric:tabular-nums;}}
.news-item h4{{margin:2px 0 4px;font-size:13.5px;line-height:1.5;}}
.news-item h4 a{{color:#0f172a;}}
.news-item p{{margin:0;font-size:12px;color:#64748b;line-height:1.7;}}
.table-wrap{{overflow:auto;}}
table{{width:100%;border-collapse:collapse;font-size:12.5px;}}
th,td{{padding:7px 8px;border-bottom:1px solid #eef2f8;text-align:left;white-space:nowrap;}}
th{{color:#64748b;font-size:11px;font-weight:700;background:#f8fafc;position:sticky;top:0;}}
td.r,th.r{{text-align:right;font-variant-numeric:tabular-nums;}}
.query-block{{margin-bottom:18px;}}
.query-block h3{{margin:0 0 6px;font-size:14px;}}
.note{{font-size:11.5px;color:#94a3b8;line-height:1.7;margin-top:12px;}}
.footer{{margin-top:16px;font-size:11.5px;color:#94a3b8;line-height:1.8;text-align:center;}}
</style>
</head>
<body>
<div class="topbar">
  <div><a href="realtime_paper.html">← 返回盘中实时模拟盘</a> · <a href="company_data.html">全市场公司资料库</a> · <a href="quant_center.html">量化中心</a> · <a href="index.html">门户首页</a></div>
  <div>页面生成 {_esc(generated_at)}</div>
</div>
<div class="wrap">
  <div class="hero">
    <h1>同花顺免费数据 <span class="badge">研报 · 快讯 · 问财</span></h1>
    <div class="sub">通过 GitHub 公开项目 thsdk 的只读查询与临时账号获取，覆盖自选池 {covered} 只 A 股。数据更新时间：{_esc(updated_at)}</div>
  </div>
  <div class="notice">
    <b>免费通道说明：</b>这不是同花顺官方付费接口，使用的是 GitHub 公开项目 <code>panghu11033/thsdk</code> 提供的只读查询与临时账号；无需付费，但可能受频率限制、临时账号过期或上游策略调整影响。页面展示静态快照，刷新需重新运行更新脚本；仅用于研究参考，不构成投资建议。
  </div>
  <div class="kpis">
    <div class="kpi"><div class="k">覆盖自选股</div><div class="v">{covered}</div><div class="s">来自实时模拟盘自选池</div></div>
    <div class="kpi"><div class="k">同花顺研报</div><div class="v">{report_count}</div><div class="s">个股最新券商研报</div></div>
    <div class="kpi"><div class="k">7×24 快讯</div><div class="v">{news_count}</div><div class="s">同花顺财经快讯</div></div>
    <div class="kpi"><div class="k">问财选股结果</div><div class="v">{wencai_count}</div><div class="s">示例条件选股</div></div>
  </div>

  <div class="tabs">
    <button type="button" class="tab-btn on" data-tab="reports">个股研报</button>
    <button type="button" class="tab-btn" data-tab="news">7×24 快讯</button>
    <button type="button" class="tab-btn" data-tab="wencai">问财选股</button>
  </div>

  <div class="panel" id="panel-reports">
    <div class="controls">
      <input type="search" id="report-search" placeholder="搜索股票名称、代码、机构、研报标题…" autocomplete="off" />
      <select id="report-stock">{''.join(stock_options)}</select>
      <span class="count" id="report-count"></span>
    </div>
    <div class="report-list" id="report-list"></div>
    <button type="button" class="more-btn" id="report-more">加载更多研报</button>
    <div class="note">研报摘要与评级来自同花顺公开页面，评级口径以原研报为准；“买入 / 增持”等标签只是原文摘录，不代表本系统推荐。</div>
  </div>

  <div class="panel" id="panel-news" hidden>
    <div class="news-list" id="news-list"></div>
  </div>

  <div class="panel" id="panel-wencai" hidden>
    <div id="wencai-list"></div>
    <div class="note">问财条件由脚本预置（如低市盈率示例），只用于展示免费问财接口可用性；条件选股结果不是实时推荐。</div>
  </div>

  <div class="footer">AlphaScope · 同花顺免费只读数据页 · 数据源：GitHub 公开项目 panghu11033/thsdk（免费临时账号）</div>
</div>
<script>
window.THS_BOOT = {boot_json};
(function(){{
  var B = window.THS_BOOT || {{}};
  var reports = B.reports || [];
  var news = B.news || [];
  var wencai = B.wencai || [];
  var pageSize = 40;
  var shown = 0;
  var current = [];

  function esc(s){{
    return String(s === null || s === undefined ? "" : s)
      .replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;")
      .replace(/"/g,"&quot;").replace(/'/g,"&#39;");
  }}
  function fmtVal(v){{
    if(v === null || v === undefined || v === "") return "—";
    var n = Number(v);
    if(typeof v === "number" || (isFinite(n) && String(v).trim() !== "" && !isNaN(n))){{
      if(Math.abs(n) >= 1000) return n.toFixed(0);
      if(Math.abs(n) >= 100) return n.toFixed(1);
      return n.toFixed(2).replace(/\\.00$/,"");
    }}
    return esc(v);
  }}
  function applyFilter(){{
    var kw = (document.getElementById("report-search").value || "").trim().toLowerCase();
    var code = document.getElementById("report-stock").value || "";
    current = reports.filter(function(r){{
      if(code && r.code !== code) return false;
      if(!kw) return true;
      var hay = [r.code, r.name, r.org, r.title, r.abstract, r.researcher, r.rating].join(" ").toLowerCase();
      return hay.indexOf(kw) >= 0;
    }});
    shown = 0;
    document.getElementById("report-list").innerHTML = "";
    document.getElementById("report-count").textContent = "匹配 " + current.length + " 篇研报";
    renderMore();
  }}
  function renderMore(){{
    var list = document.getElementById("report-list");
    if(!current.length){{
      list.innerHTML = '<div class="empty">没有找到匹配的研报，换一个关键词或清空筛选试试。</div>';
      document.getElementById("report-more").classList.remove("show");
      return;
    }}
    var next = current.slice(shown, shown + pageSize);
    next.forEach(function(r){{
      var card = document.createElement("div");
      card.className = "report";
      var tags = '<span class="stock-tag">' + esc(r.name || r.code) + ' ' + esc(r.code) + '</span>';
      if(r.org) tags += '<span class="org-tag">' + esc(r.org) + '</span>';
      if(r.rating) tags += '<span class="rating">' + esc(r.rating) + '</span>';
      if(r.date) tags += '<span>' + esc(r.date) + '</span>';
      var meta = [];
      if(r.researcher) meta.push("分析师：" + esc(r.researcher));
      if(r.rating_change) meta.push("评级变化：" + esc(r.rating_change));
      if(r.eps) meta.push("预测EPS：" + esc(r.eps));
      if(r.price) meta.push("目标价：" + esc(r.price));
      var title = r.url
        ? '<a href="' + esc(r.url) + '" target="_blank" rel="noopener">' + esc(r.title || "（无标题）") + '</a>'
        : esc(r.title || "（无标题）");
      var abstract = r.abstract ? ('<div class="abstract" title="点击展开/收起摘要">' + esc(r.abstract) + '</div>') : "";
      card.innerHTML = '<div class="top">' + tags + '</div><h3>' + title + '</h3>' +
        (meta.length ? '<div class="meta">' + meta.join(" · ") + '</div>' : "") + abstract;
      var abs = card.querySelector(".abstract");
      if(abs) abs.addEventListener("click", function(){{ abs.classList.toggle("open"); }});
      list.appendChild(card);
    }});
    shown += next.length;
    var more = document.getElementById("report-more");
    if(shown < current.length){{
      more.classList.add("show");
      more.textContent = "加载更多研报（已显示 " + shown + " / " + current.length + "）";
    }} else {{
      more.classList.remove("show");
    }}
  }}

  function renderNews(){{
    var box = document.getElementById("news-list");
    if(!news.length){{
      box.innerHTML = '<div class="empty">暂无快讯数据（免费接口可能临时不可用）。</div>';
      return;
    }}
    box.innerHTML = news.map(function(n){{
      var title = n.url
        ? '<a href="' + esc(n.url) + '" target="_blank" rel="noopener">' + esc(n.title || "（无标题）") + '</a>'
        : esc(n.title || "（无标题）");
      return '<div class="news-item"><div class="t">' + esc(n.time || "") + '</div><h4>' + title + '</h4>' +
        (n.digest ? '<p>' + esc(n.digest) + '</p>' : "") + '</div>';
    }}).join("");
  }}

  function renderWencai(){{
    var box = document.getElementById("wencai-list");
    var blocks = [];
    wencai.forEach(function(q){{
      if(!q || !(q.rows || []).length) return;
      var fields = q.fields || [];
      var head = '<tr><th>代码</th><th>名称</th><th class="r">最新价</th><th class="r">涨跌幅</th>' +
        fields.map(function(f){{ return '<th class="r">' + esc(f) + '</th>'; }}).join("") + '</tr>';
      var body = q.rows.map(function(row){{
        var vals = row.values || [];
        var cells = fields.map(function(f, fi){{
          return '<td class="r">' + fmtVal(vals[fi]) + '</td>';
        }}).join("");
        var pct = Number(row.pct);
        var cls = pct > 0 ? "rt-up" : (pct < 0 ? "rt-down" : "");
        var pctTxt = isFinite(pct) ? ((pct > 0 ? "+" : "") + pct.toFixed(2) + "%") : "—";
        return '<tr><td>' + esc(row.code) + '</td><td>' + esc(row.name || "") + '</td>' +
          '<td class="r">' + (row.price ? fmtVal(row.price) : "—") + '</td>' +
          '<td class="r ' + cls + '">' + pctTxt + '</td>' + cells + '</tr>';
      }}).join("");
      blocks.push('<div class="query-block"><h3>问财条件：' + esc(q.query) + '</h3>' +
        '<div class="table-wrap"><table><thead>' + head + '</thead><tbody>' + body + '</tbody></table></div></div>');
    }});
    box.innerHTML = blocks.length ? blocks.join("") : '<div class="empty">暂无问财选股结果（免费接口可能临时不可用）。</div>';
  }}

  document.querySelectorAll(".tab-btn").forEach(function(btn){{
    btn.addEventListener("click", function(){{
      var target = btn.getAttribute("data-tab");
      document.querySelectorAll(".tab-btn").forEach(function(b){{ b.classList.toggle("on", b === btn); }});
      ["reports","news","wencai"].forEach(function(k){{
        var el = document.getElementById("panel-" + k);
        if(el) el.hidden = (k !== target);
      }});
    }});
  }});
  document.getElementById("report-search").addEventListener("input", applyFilter);
  document.getElementById("report-stock").addEventListener("change", applyFilter);
  document.getElementById("report-more").addEventListener("click", renderMore);

  // 默认按日期倒序；同日期保留接口原始顺序
  reports.sort(function(a,b){{ return String(b.date || "").localeCompare(String(a.date || "")); }});
  applyFilter();
  renderNews();
  renderWencai();
}})();
</script>
</body>
</html>
"""
    return html