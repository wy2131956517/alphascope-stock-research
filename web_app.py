#!/usr/bin/env python3
"""AlphaScope 动态网页版工作台（FastAPI + Uvicorn）。

支持在浏览器中直接输入任意 A股/港股/美股 名称或代码，一键实时深度调研、
自动联动 A+H/港美多地上市、查看交互图表，并自动同步更新 docs/ 静态发布站点。

启动命令：
    python web_app.py
    # 浏览器访问 http://localhost:8000
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List

import uvicorn
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from stock_research.analysis import ResearchSynthesizer
from stock_research.config import AppConfig
from stock_research.models import ResearchReport, ResolvedTicker
from stock_research.providers import DataAggregator
from stock_research.providers.fx import fetch_fx_rates_to_cny
from stock_research.reporting import (
    render_comparison_html,
    render_comparison_markdown,
    render_html_report,
    render_markdown_report,
)
from stock_research.reporting.site_builder import _inject_back_bar, build_static_site

cfg = AppConfig.load()
aggregator = DataAggregator(cfg)
synthesizer = ResearchSynthesizer(cfg)

# 启动时先确保 docs/ 已构建
build_static_site(cfg)

app = FastAPI(title="AlphaScope 股票深度调研工作台", version="1.1.0")
app.mount("/reports", StaticFiles(directory=str(cfg.output_dir)), name="reports")


class ResearchRequest(BaseModel):
    query: str
    include_cross: bool = True
    no_cache: bool = False


def _save_report_files(report: ResearchReport) -> Dict[str, str]:
    out_dir = cfg.output_dir
    stamp = datetime.now().strftime("%Y%m%d")
    safe_sym = report.ticker.symbol.replace("/", "_").replace(".", "_")
    stem = f"{safe_sym}_{report.ticker.market}_{stamp}"

    html_name = f"{stem}.html"
    md_name = f"{stem}.md"
    json_name = f"{stem}.json"

    (out_dir / html_name).write_text(render_html_report(report), encoding="utf-8")
    (out_dir / md_name).write_text(render_markdown_report(report), encoding="utf-8")
    (out_dir / json_name).write_text(
        json.dumps(report.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return {"html": html_name, "md": md_name, "json": json_name}


@app.get("/api/manifest")
def get_manifest() -> JSONResponse:
    manifest_path = cfg.root_dir / "docs" / "manifest.json"
    if not manifest_path.exists():
        build_static_site(cfg)
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    return JSONResponse(data)


@app.get("/api/search")
def api_search(q: str = Query(..., min_length=1)) -> JSONResponse:
    cands = aggregator.resolver.search_candidates(q, limit=8)
    return JSONResponse(
        [
            {"symbol": c.symbol, "name": c.name, "market": c.market, "currency": c.currency}
            for c in cands
        ]
    )


@app.post("/api/research")
def api_research(req: ResearchRequest) -> JSONResponse:
    raw_items = [x.strip() for x in re.split(r"[\s,，;；]+", req.query.strip()) if x.strip()]
    if not raw_items:
        raise HTTPException(status_code=400, detail="请输入至少一个股票代码或中文简称")

    queue: List[ResolvedTicker] = []
    seen = set()
    same_company_label = ""
    tag = "compare"

    for raw in raw_items:
        try:
            sibs = (
                aggregator.resolver.resolve_with_siblings(raw)
                if req.include_cross
                else [aggregator.resolver.resolve(raw)]
            )
        except Exception as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

        if len(sibs) > 1 and len(raw_items) == 1:
            same_company_label = sibs[0].name
            tag = f"cross_{sibs[0].symbol}"

        for tk in sibs:
            key = (tk.market, tk.symbol.upper())
            if key not in seen:
                seen.add(key)
                queue.append(tk)

    reports: List[ResearchReport] = []
    html_links: Dict[str, str] = {}
    items_out = []

    for tk in queue:
        bundle = aggregator.fetch_bundle_for_ticker(tk, use_cache=not req.no_cache)
        rep = synthesizer.analyze(bundle)
        saved = _save_report_files(rep)
        reports.append(rep)
        html_links[f"{rep.ticker.market}:{rep.ticker.symbol}"] = saved["html"]
        items_out.append(
            {
                "name": rep.ticker.name,
                "symbol": rep.ticker.symbol,
                "market": rep.ticker.market,
                "price": rep.quote.price,
                "currency": rep.ticker.currency,
                "overall_score": rep.overall_score,
                "rating": rep.rating,
                "report_url": f"/view/{saved['html']}",
            }
        )

    primary_url = items_out[0]["report_url"]
    if len(reports) >= 2:
        fx = fetch_fx_rates_to_cny(timeout=cfg.timeout)
        stamp = datetime.now().strftime("%Y%m%d_%H%M")
        cmp_html = f"{tag}_{stamp}.html"
        cmp_md = f"{tag}_{stamp}.md"
        (cfg.output_dir / cmp_html).write_text(
            render_comparison_html(
                reports,
                report_links=html_links,
                fx_to_cny=fx,
                same_company_label=same_company_label,
            ),
            encoding="utf-8",
        )
        (cfg.output_dir / cmp_md).write_text(
            render_comparison_markdown(reports, fx_to_cny=fx, same_company_label=same_company_label),
            encoding="utf-8",
        )
        primary_url = f"/view/{cmp_html}"

    # 同步刷新 docs/ 静态站点
    build_static_site(cfg)
    return JSONResponse(
        {
            "ok": True,
            "primary_url": primary_url,
            "count": len(items_out),
            "items": items_out,
        }
    )


@app.get("/view/{filename}", response_class=HTMLResponse)
def view_report(filename: str) -> HTMLResponse:
    safe_name = Path(filename).name
    target = cfg.output_dir / safe_name
    if not target.exists() or target.suffix.lower() != ".html":
        raise HTTPException(status_code=404, detail="研报文件不存在")
    raw = target.read_text(encoding="utf-8")
    # 将同目录对比链接修正为 /view/... 以便始终携带返回首页栏
    raw = re.sub(r'href="([^"/]+\.html)"', r'href="/view/\1"', raw)
    return HTMLResponse(_inject_back_bar(raw, home_href="/", title_hint=safe_name))


@app.get("/", response_class=HTMLResponse)
def workbench_home() -> HTMLResponse:
    """在静态门户基础上增强“在线实时输入股票调研”交互表单。"""
    index_path = cfg.root_dir / "docs" / "index.html"
    if not index_path.exists():
        build_static_site(cfg)
    raw = index_path.read_text(encoding="utf-8")
    # 指向动态查看路由 /view/
    raw = raw.replace('"reports/', '"/view/').replace('href="reports/', 'href="/view/')

    live_bar = """
    <section class="section" style="margin-top:-6px;">
      <div class="panel" style="background:linear-gradient(135deg,#eff6ff 0%,#f8fafc 100%);border:1px solid #bfdbfe;">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px;">
          <strong style="font-size:16px;color:#1e3a8a;">⚡ 实时在线调研工作台（动态模式）</strong>
          <span style="font-size:12.5px;color:#475569;">支持输入中文简称或代码，多个标的用空格隔开可自动对比</span>
        </div>
        <form id="live-form" style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;">
          <input id="live-query" type="text" required placeholder="例如：中国海油、宁德时代、阿里巴巴、NVDA 或 600519 00700 AAPL"
            style="flex:1;min-width:260px;padding:11px 14px;border-radius:10px;border:1px solid #93c5fd;font-size:14.5px;outline:none;" />
          <label style="display:inline-flex;align-items:center;gap:6px;font-size:13px;color:#334155;cursor:pointer;">
            <input id="live-cross" type="checkbox" checked /> 自动联动 A+H / 港美多地上市
          </label>
          <button id="live-btn" type="submit"
            style="background:#1d4ed8;color:#fff;border:none;border-radius:10px;padding:11px 20px;font-size:14px;font-weight:700;cursor:pointer;">
            立即深度调研
          </button>
        </form>
        <div id="live-status" style="margin-top:10px;font-size:13px;color:#1e40af;display:none;"></div>
      </div>
    </section>
    <script>
    document.getElementById('live-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const q = document.getElementById('live-query').value.trim();
      const cross = document.getElementById('live-cross').checked;
      const btn = document.getElementById('live-btn');
      const st = document.getElementById('live-status');
      if (!q) return;
      btn.disabled = true; btn.textContent = '调研计算中...';
      st.style.display = 'block';
      st.textContent = '正在跨市场拉取实时行情、多期财报、估值分位与机构研报（约 8~20 秒），请稍候...';
      try {
        const res = await fetch('/api/research', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({query: q, include_cross: cross, no_cache: false})
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || '调研失败');
        st.innerHTML = `调研完成（共 ${{data.count}} 个标的）！正在打开可视化研报... <a href="${{data.primary_url}}" style="font-weight:700;">点击直接进入 →</a>`;
        window.location.href = data.primary_url;
      } catch (err) {
        st.style.color = '#dc2626';
        st.textContent = '调研失败：' + err.message;
      } finally {
        btn.disabled = false; btn.textContent = '立即深度调研';
      }
    });
    </script>
    """
    raw = raw.replace('<main class="main">\n  <div class="wrap">', '<main class="main">\n  <div class="wrap">' + live_bar, 1)
    return HTMLResponse(raw)


if __name__ == "__main__":
    print("AlphaScope 动态投研网页已启动：http://localhost:8000")
    uvicorn.run(app, host="0.0.0.0", port=8000)
