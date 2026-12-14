"""Yahoo Finance 数据接口封装（美股/港股主源 + A股国际机构预期/FCF/新闻补充源）。"""

from __future__ import annotations

from datetime import datetime
import time
from typing import Any, Dict, List, Optional

import pandas as pd
import yfinance as yf

from ..models import FinancialPeriod, NewsItem, QuoteData, ResolvedTicker


def _sf(val: Any, mult: float = 1.0) -> Optional[float]:
    if val is None:
        return None
    try:
        v = float(val)
        if v != v or v in (float("inf"), float("-inf")):
            return None
        return v * mult
    except (TypeError, ValueError):
        return None


def _df_lookup(df: Optional[pd.DataFrame], col: Any, candidates: List[str]) -> Optional[float]:
    if df is None or df.empty or col not in df.columns:
        return None
    index_map = {str(idx).lower(): idx for idx in df.index}
    for name in candidates:
        key = name.lower()
        if key in index_map:
            val = df.loc[index_map[key], col]
            res = _sf(val)
            if res is not None:
                return res
    return None


def _tag_sentiment_en(title: str) -> str:
    low = title.lower()
    pos = ("beat", "surge", "rally", "upgrade", "record", "growth", "profit", "buy", "bullish", "strong", "gain", "outperform", "winner")
    neg = ("miss", "drop", "plunge", "downgrade", "lawsuit", "warning", "cut", "decline", "loss", "bearish", "probe", "slump", "fall", "risk")
    if any(w in low for w in neg):
        return "negative"
    if any(w in low for w in pos):
        return "positive"
    return "neutral"


class YahooProvider:
    """基于 yfinance 的全球金融数据接口。"""

    def __init__(self, timeout: int = 12) -> None:
        self.timeout = timeout

    def fetch_all(
        self, ticker: ResolvedTicker, need_kline: bool = True, need_financials: bool = True
    ) -> Dict[str, Any]:
        """一次性复用 yf.Ticker 实例拉取行情、K线、财报与新闻，减少重复网络请求。"""
        out: Dict[str, Any] = {"quote": None, "kline": [], "financials": [], "news": []}
        try:
            tk = yf.Ticker(ticker.yahoo_symbol)
        except Exception:
            return out

        # 1. Info / Quote (带轻量重试应对 Yahoo 偶发限流)
        info: Dict[str, Any] = {}
        for attempt in range(2):
            try:
                info = tk.info or {}
                if info and (info.get("currentPrice") or info.get("regularMarketPrice") or info.get("previousClose")):
                    break
            except Exception:
                info = {}
            if attempt == 0:
                time.sleep(0.8)

        if info:
            price = _sf(info.get("currentPrice")) or _sf(info.get("regularMarketPrice")) or _sf(info.get("previousClose"))
            if price and price > 0:
                prev_close = _sf(info.get("previousClose")) or _sf(info.get("regularMarketPreviousClose"))
                change = (price - prev_close) if (prev_close and prev_close > 0) else None
                change_pct = (change / prev_close * 100.0) if (change is not None and prev_close) else None

                # dividendYield in newer yfinance may be percentage (e.g. 0.42 -> 0.42%) or decimal (0.0042)
                div_raw = _sf(info.get("dividendYield"))
                div_pct = None
                if div_raw is not None:
                    div_pct = div_raw if div_raw > 0.25 else div_raw * 100.0
                    # Sanity check against dividendRate / price if available
                    div_rate = _sf(info.get("dividendRate"))
                    if div_rate is not None and price > 0:
                        calc = div_rate / price * 100.0
                        if 0 <= calc <= 25:
                            div_pct = calc

                # debtToEquity in yfinance is usually percentage (e.g., 145.0 = 145%)
                dte = _sf(info.get("debtToEquity"))

                if not ticker.name or ticker.name == ticker.symbol:
                    ticker.name = str(info.get("shortName") or info.get("longName") or ticker.symbol)
                if not ticker.industry and info.get("industry"):
                    ticker.industry = str(info.get("industry"))
                if not ticker.sector and info.get("sector"):
                    ticker.sector = str(info.get("sector"))

                out["quote"] = QuoteData(
                    price=price,
                    prev_close=prev_close,
                    open_price=_sf(info.get("open")) or _sf(info.get("regularMarketOpen")),
                    high=_sf(info.get("dayHigh")) or _sf(info.get("regularMarketDayHigh")),
                    low=_sf(info.get("dayLow")) or _sf(info.get("regularMarketDayLow")),
                    change=change,
                    change_pct=change_pct,
                    volume=_sf(info.get("volume")) or _sf(info.get("regularMarketVolume")),
                    market_cap=_sf(info.get("marketCap")),
                    total_shares=_sf(info.get("sharesOutstanding")),
                    pe_ttm=_sf(info.get("trailingPE")),
                    forward_pe=_sf(info.get("forwardPE")),
                    pb=_sf(info.get("priceToBook")),
                    ps_ttm=_sf(info.get("priceToSalesTrailing12Months")),
                    peg=_sf(info.get("trailingPegRatio")) or _sf(info.get("pegRatio")),
                    ev_to_ebitda=_sf(info.get("enterpriseToEbitda")),
                    dividend_yield_pct=div_pct,
                    eps=_sf(info.get("trailingEps")),
                    bps=_sf(info.get("bookValue")),
                    week52_high=_sf(info.get("fiftyTwoWeekHigh")),
                    week52_low=_sf(info.get("fiftyTwoWeekLow")),
                    beta=_sf(info.get("beta")),
                    roe_pct=_sf(info.get("returnOnEquity"), 100.0),
                    roa_pct=_sf(info.get("returnOnAssets"), 100.0),
                    gross_margin_pct=_sf(info.get("grossMargins"), 100.0),
                    net_margin_pct=_sf(info.get("profitMargins"), 100.0),
                    debt_to_equity_pct=dte,
                    current_ratio=_sf(info.get("currentRatio")),
                    quick_ratio=_sf(info.get("quickRatio")),
                    revenue_yoy_pct=_sf(info.get("revenueGrowth"), 100.0),
                    profit_yoy_pct=_sf(info.get("earningsGrowth"), 100.0),
                    operating_cashflow=_sf(info.get("operatingCashflow")),
                    free_cashflow=_sf(info.get("freeCashflow")),
                    total_revenue=_sf(info.get("totalRevenue")),
                    net_income=_sf(info.get("netIncomeToCommon")),
                    target_mean_price=_sf(info.get("targetMeanPrice")),
                    target_high_price=_sf(info.get("targetHighPrice")),
                    target_low_price=_sf(info.get("targetLowPrice")),
                    analyst_count=int(info["numberOfAnalystOpinions"]) if info.get("numberOfAnalystOpinions") else None,
                    analyst_recommendation=str(info.get("recommendationKey") or ""),
                    company_summary=str(info.get("longBusinessSummary") or "")[:500],
                    industry=str(info.get("industry") or ""),
                    sector=str(info.get("sector") or ""),
                    quote_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    source="yahoo",
                )

        # 2. Historical K-line
        if need_kline:
            try:
                hist = tk.history(period="2y", interval="1d", auto_adjust=True)
                if hist is not None and not hist.empty:
                    records: List[Dict[str, Any]] = []
                    prev_c = None
                    for idx, row in hist.iterrows():
                        o = _sf(row.get("Open"))
                        c = _sf(row.get("Close"))
                        h = _sf(row.get("High"))
                        l = _sf(row.get("Low"))
                        v = _sf(row.get("Volume")) or 0.0
                        if None in (o, c, h, l) or c <= 0:
                            continue
                        pct = ((c - prev_c) / prev_c * 100.0) if (prev_c and prev_c > 0) else 0.0
                        records.append(
                            {
                                "date": idx.strftime("%Y-%m-%d"),
                                "open": round(o, 4),
                                "close": round(c, 4),
                                "high": round(h, 4),
                                "low": round(l, 4),
                                "volume": v,
                                "amount": v * c,
                                "pct_change": round(pct, 2),
                                "turnover": 0.0,
                            }
                        )
                        prev_c = c
                    out["kline"] = records
            except Exception:
                pass

        # 3. Multi-year Financial Statements
        if need_financials:
            try:
                fin = tk.financials
                bs = tk.balance_sheet
                cf = tk.cashflow
                if fin is not None and not fin.empty:
                    cols = sorted(list(fin.columns), reverse=True)
                    periods: List[FinancialPeriod] = []
                    for i, col in enumerate(cols[:5]):
                        dt_str = col.strftime("%Y-%m-%d") if hasattr(col, "strftime") else str(col)[:10]
                        rev = _df_lookup(fin, col, ["Total Revenue", "Operating Revenue"])
                        gross_profit = _df_lookup(fin, col, ["Gross Profit"])
                        net_profit = _df_lookup(
                            fin, col, ["Net Income", "Net Income Common Stockholders", "Net Income Continuous Operations"]
                        )
                        eps = _df_lookup(fin, col, ["Diluted EPS", "Basic EPS"])

                        total_assets = _df_lookup(bs, col, ["Total Assets"])
                        total_liab = _df_lookup(
                            bs, col, ["Total Liabilities Net Minority Interest", "Total Liab", "Total Liabilities"]
                        )
                        total_equity = _df_lookup(
                            bs, col, ["Stockholders Equity", "Total Equity Gross Minority Interest", "Common Stock Equity"]
                        )
                        curr_assets = _df_lookup(bs, col, ["Current Assets", "Total Current Assets"])
                        curr_liab = _df_lookup(bs, col, ["Current Liabilities", "Total Current Liabilities"])
                        inventory = _df_lookup(bs, col, ["Inventory"]) or 0.0
                        shares = _df_lookup(bs, col, ["Ordinary Shares Number", "Share Issued"])

                        ocf = _df_lookup(
                            cf, col, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"]
                        )
                        capex = _df_lookup(cf, col, ["Capital Expenditure", "Purchase Of PPE"])
                        fcf = _df_lookup(cf, col, ["Free Cash Flow"])
                        if fcf is None and ocf is not None and capex is not None:
                            fcf = ocf + capex if capex < 0 else ocf - capex

                        # YoY vs next column (previous fiscal year)
                        rev_yoy = None
                        prof_yoy = None
                        if i + 1 < len(cols):
                            prev_col = cols[i + 1]
                            prev_rev = _df_lookup(fin, prev_col, ["Total Revenue", "Operating Revenue"])
                            prev_np = _df_lookup(
                                fin, prev_col, ["Net Income", "Net Income Common Stockholders"]
                            )
                            if rev is not None and prev_rev and prev_rev > 0:
                                rev_yoy = (rev - prev_rev) / prev_rev * 100.0
                            if net_profit is not None and prev_np and abs(prev_np) > 0:
                                prof_yoy = (net_profit - prev_np) / abs(prev_np) * 100.0

                        gross_m = (gross_profit / rev * 100.0) if (gross_profit is not None and rev and rev > 0) else None
                        net_m = (net_profit / rev * 100.0) if (net_profit is not None and rev and rev > 0) else None
                        roe = (net_profit / total_equity * 100.0) if (net_profit is not None and total_equity and total_equity > 0) else None
                        roa = (net_profit / total_assets * 100.0) if (net_profit is not None and total_assets and total_assets > 0) else None
                        debt_asset = (total_liab / total_assets * 100.0) if (total_liab is not None and total_assets and total_assets > 0) else None
                        curr_ratio = (curr_assets / curr_liab) if (curr_assets is not None and curr_liab and curr_liab > 0) else None
                        quick_ratio = ((curr_assets - inventory) / curr_liab) if (curr_assets is not None and curr_liab and curr_liab > 0) else None
                        bps = (total_equity / shares) if (total_equity is not None and shares and shares > 0) else None
                        ocf_np = (ocf / net_profit) if (ocf is not None and net_profit and net_profit > 0) else None

                        if rev is None and net_profit is None and total_assets is None:
                            continue

                        periods.append(
                            FinancialPeriod(
                                period=f"FY{dt_str[:4]}",
                                report_date=dt_str,
                                report_type="annual",
                                revenue=rev,
                                net_profit=net_profit,
                                revenue_yoy_pct=rev_yoy,
                                net_profit_yoy_pct=prof_yoy,
                                eps=eps,
                                bps=bps,
                                roe_pct=roe,
                                roa_pct=roa,
                                gross_margin_pct=gross_m,
                                net_margin_pct=net_m,
                                debt_to_asset_pct=debt_asset,
                                current_ratio=curr_ratio,
                                quick_ratio=quick_ratio,
                                operating_cashflow=ocf,
                                free_cashflow=fcf,
                                ocf_to_net_profit=ocf_np,
                                total_assets=total_assets,
                                total_equity=total_equity,
                            )
                        )
                    out["financials"] = periods
            except Exception:
                pass

        # 4. News
        try:
            raw_news = tk.news or []
            news_list: List[NewsItem] = []
            for item in raw_news[:10]:
                content = item.get("content") if isinstance(item.get("content"), dict) else item
                title = str(content.get("title") or "").strip()
                if not title:
                    continue
                pub_date = str(content.get("pubDate") or "")[:10]
                if not pub_date and item.get("providerPublishTime"):
                    try:
                        pub_date = datetime.fromtimestamp(int(item["providerPublishTime"])).strftime("%Y-%m-%d")
                    except Exception:
                        pub_date = ""
                provider_obj = content.get("provider")
                source = provider_obj.get("displayName", "Yahoo Finance") if isinstance(provider_obj, dict) else str(item.get("publisher") or "Yahoo Finance")
                canon = content.get("canonicalUrl")
                url = canon.get("url", "") if isinstance(canon, dict) else str(item.get("link") or "")
                news_list.append(
                    NewsItem(
                        title=title,
                        date=pub_date,
                        source=source,
                        category="news",
                        url=url,
                        sentiment=_tag_sentiment_en(title),
                    )
                )
            out["news"] = news_list
        except Exception:
            pass

        return out
