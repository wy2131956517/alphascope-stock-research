"""可插拔扩展接口（Finnhub / Tushare / OpenAI兼容大模型深度研报点评）。"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any, Dict, List

import requests

from ..config import AppConfig
from ..models import NewsItem, ResearchReport, ResolvedTicker


def fetch_finnhub_news(cfg: AppConfig, ticker: ResolvedTicker, limit: int = 6) -> List[NewsItem]:
    """若配置了 FINNHUB_API_KEY，补充美股实时财经新闻。"""
    if not cfg.finnhub_api_key or ticker.market != "US":
        return []
    end_dt = datetime.now().strftime("%Y-%m-%d")
    start_dt = (datetime.now() - timedelta(days=14)).strftime("%Y-%m-%d")
    try:
        resp = requests.get(
            "https://finnhub.io/api/v1/company-news",
            params={
                "symbol": ticker.symbol,
                "from": start_dt,
                "to": end_dt,
                "token": cfg.finnhub_api_key,
            },
            timeout=cfg.timeout,
        )
        if resp.status_code != 200:
            return []
        items = resp.json() or []
        results: List[NewsItem] = []
        for it in items[:limit]:
            headline = str(it.get("headline") or "").strip()
            if not headline:
                continue
            dt = ""
            if it.get("datetime"):
                dt = datetime.fromtimestamp(int(it["datetime"])).strftime("%Y-%m-%d")
            results.append(
                NewsItem(
                    title=headline,
                    date=dt,
                    source=str(it.get("source") or "Finnhub"),
                    category="news",
                    url=str(it.get("url") or ""),
                    sentiment="neutral",
                )
            )
        return results
    except Exception:
        return []


def generate_llm_commentary(cfg: AppConfig, report: ResearchReport) -> str:
    """若配置了 LLM_API_KEY 并开启 --ai，调用任意 OpenAI 兼容接口生成买方投资委员会深度点评。"""
    if not cfg.llm_api_key:
        return ""

    context_payload: Dict[str, Any] = {
        "ticker": f"{report.ticker.name} ({report.ticker.symbol}, {report.ticker.market})",
        "price": report.quote.price,
        "currency": report.ticker.currency,
        "overall_score": report.overall_score,
        "rating": report.rating,
        "pillar_scores": report.pillar_scores,
        "fundamental": {
            "roe_pct": report.fundamental.roe_pct,
            "gross_margin_pct": report.fundamental.gross_margin_pct,
            "net_margin_pct": report.fundamental.net_margin_pct,
            "revenue_yoy_pct": report.fundamental.revenue_yoy_pct,
            "profit_yoy_pct": report.fundamental.profit_yoy_pct,
            "piotroski_f_score": f"{report.fundamental.piotroski_f_score}/{report.fundamental.piotroski_max_available}",
            "red_flags": report.fundamental.red_flags,
        },
        "valuation": {
            "status": report.valuation.status,
            "pe_ttm": report.valuation.pe_ttm,
            "pb": report.valuation.pb,
            "pe_percentile": report.valuation.pe_percentile,
            "fair_value_mid": report.valuation.fair_value_mid,
            "upside_pct": report.valuation.upside_pct,
        },
        "technical": {
            "trend": report.technical.trend_status,
            "bias20_pct": report.technical.bias20_pct,
            "rsi14": report.technical.rsi14,
            "macd_signal": report.technical.macd_signal,
        },
        "masters": [
            {"name": m.master_name, "signal": m.signal, "score": m.score, "summary": m.summary}
            for m in report.masters
        ],
        "bull_case": report.bull_case[:4],
        "bear_case": report.bear_case[:4],
        "action_plan": {
            "action": report.action_plan.action_label,
            "buy_zone": report.action_plan.ideal_buy_zone,
            "stop_loss": report.action_plan.stop_loss_price,
            "target": report.action_plan.target_price_conservative,
        },
    }

    system_prompt = (
        "你是一位资深买方投研总监。请严格基于提供的结构化量化事实数据（禁止编造任何未给出的财务数字），"
        "用中文撰写一段 250-350 字的投资委员会综合研判：包含（1）核心投资逻辑与商业本质判断，"
        "（2）当前估值与技术节奏的错配/共振点，（3）未来3-6个月最关键的跟踪指标与证伪条件。"
    )

    try:
        resp = requests.post(
            f"{cfg.llm_base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {cfg.llm_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": cfg.llm_model,
                "temperature": 0.3,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": json.dumps(context_payload, ensure_ascii=False)},
                ],
            },
            timeout=30,
        )
        if resp.status_code == 200:
            data = resp.json()
            return str(data["choices"][0]["message"]["content"]).strip()
    except Exception:
        return ""
    return ""
