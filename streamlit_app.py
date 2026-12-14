"""AlphaScope 免费云端动态版（Streamlit Community Cloud 入口）。

部署到公网（完全免费、免买域名、朋友可在手机直接输入任意股票实时分析）：
1. 登录 https://share.streamlit.io 并绑定本 GitHub 仓库
2. Main file path 填写: streamlit_app.py
3. 点击 Deploy，即获得 https://<自定义名>.streamlit.app 公网网址！
"""

from __future__ import annotations

import re
from typing import Dict, List

import streamlit as st
import streamlit.components.v1 as components

from stock_research.analysis import ResearchSynthesizer
from stock_research.config import AppConfig
from stock_research.models import ResearchReport, ResolvedTicker
from stock_research.providers import DataAggregator
from stock_research.providers.fx import fetch_fx_rates_to_cny
from stock_research.reporting import render_comparison_html, render_html_report

st.set_page_config(
    page_title="AlphaScope · 跨市场股票深度调研助手",
    page_icon="📊",
    layout="wide",
)


@st.cache_resource
def _init_engine():
    cfg = AppConfig.load()
    return cfg, DataAggregator(cfg), ResearchSynthesizer(cfg)


cfg, aggregator, synthesizer = _init_engine()

st.title("📊 AlphaScope 跨市场股票深度调研助手")
st.caption(
    "融合 FinRobot + ai-hedge-fund + TradingAgents + daily_stock_analysis 四大开源投研范式 ｜ 支持 A股 / 港股 / 美股及 A+H 自动联动"
)

with st.form("research_form"):
    col1, col2 = st.columns([4, 1])
    with col1:
        query_input = st.text_input(
            "输入股票名称或代码（多个用空格分隔可横向对比）",
            value="中国海油",
            placeholder="例如：中国海油、贵州茅台、腾讯、阿里巴巴、NVDA",
        )
    with col2:
        st.write("")
        st.write("")
        submitted = st.form_submit_button("开始深度调研", type="primary", use_container_width=True)

    c_opt1, c_opt2 = st.columns(2)
    with c_opt1:
        auto_cross = st.checkbox("自动联动同公司 A+H / 港美多地上市标的", value=True)
    with c_opt2:
        no_cache = st.checkbox("跳过本地缓存（强制拉取最新行情）", value=False)

if submitted and query_input.strip():
    raw_items = [x.strip() for x in re.split(r"[\s,，;；]+", query_input.strip()) if x.strip()]
    queue: List[ResolvedTicker] = []
    seen = set()
    same_company_label = ""

    with st.spinner("正在跨市场解析标的并识别关联上市信息..."):
        for raw in raw_items:
            try:
                sibs = (
                    aggregator.resolver.resolve_with_siblings(raw)
                    if auto_cross
                    else [aggregator.resolver.resolve(raw)]
                )
                if len(sibs) > 1 and len(raw_items) == 1:
                    same_company_label = sibs[0].name
                for tk in sibs:
                    key = (tk.market, tk.symbol.upper())
                    if key not in seen:
                        seen.add(key)
                        queue.append(tk)
            except Exception as exc:
                st.error(f"标的「{raw}」解析失败：{exc}")

    reports: List[ResearchReport] = []
    if queue:
        progress = st.progress(0.0, text="正在并发拉取多源行情、财报与机构预期...")
        for i, tk in enumerate(queue):
            progress.progress(
                i / len(queue),
                text=f"正在深度分析 {tk.name} ({tk.symbol} · {tk.market}股)...",
            )
            try:
                bundle = aggregator.fetch_bundle_for_ticker(tk, use_cache=not no_cache)
                reports.append(synthesizer.analyze(bundle))
            except Exception as exc:
                st.warning(f"{tk.name}({tk.symbol}) 分析失败：{exc}")
        progress.progress(1.0, text="调研完成！")

    if reports:
        tabs_labels: List[str] = []
        if len(reports) >= 2:
            tabs_labels.append("⚖️ 跨市场联合对比总览")
        tabs_labels.extend([f"📈 {r.ticker.name} ({r.ticker.symbol}·{r.ticker.market})" for r in reports])
        tabs = st.tabs(tabs_labels)

        offset = 0
        if len(reports) >= 2:
            fx = fetch_fx_rates_to_cny(timeout=cfg.timeout)
            cmp_html = render_comparison_html(
                reports,
                report_links={},
                fx_to_cny=fx,
                same_company_label=same_company_label,
            )
            with tabs[0]:
                components.html(cmp_html, height=1100, scrolling=True)
            offset = 1

        for idx, rep in enumerate(reports):
            rep_html = render_html_report(rep)
            with tabs[idx + offset]:
                st.download_button(
                    label=f"下载 {rep.ticker.name} 交互式 HTML 研报",
                    data=rep_html.encode("utf-8"),
                    file_name=f"{rep.ticker.symbol}_{rep.ticker.market}_report.html",
                    mime="text/html",
                )
                components.html(rep_html, height=2800, scrolling=True)
