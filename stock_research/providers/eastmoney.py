"""东方财富公开数据接口（实时行情 / 前复权K线 / F10财报 / 主力资金 / 公告 / 券商研报）。"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import requests

from ..models import (
    BrokerReport,
    CapitalFlowItem,
    FinancialPeriod,
    NewsItem,
    QuoteData,
    ResolvedTicker,
)


def _safe_float(val: Any, scale: float = 1.0) -> Optional[float]:
    if val is None or val == "-" or val == "":
        return None
    try:
        v = float(val)
        if v != v:  # NaN check
            return None
        return v / scale
    except (TypeError, ValueError):
        return None


def _tag_sentiment_cn(title: str) -> str:
    pos_kw = ("增长", "预增", "超预期", "突破", "回购", "增持", "分红", "权益分派", "利润分配", "中标", "获批", "盈利", "创新高", "买入", "上调", "利好")
    neg_kw = ("亏损", "预减", "减持", "立案", "处罚", "下调", "违约", "诉讼", "警示", "退市", "暴跌", "下滑", "问询", "风险")
    if any(k in title for k in neg_kw):
        return "negative"
    if any(k in title for k in pos_kw):
        return "positive"
    return "neutral"


class EastmoneyProvider:
    """东方财富免费公开接口封装（带重试与自动市场前缀探测）。"""

    def __init__(self, timeout: int = 10) -> None:
        self.timeout = timeout
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            "Referer": "https://quote.eastmoney.com/",
            "Connection": "close",
        }

    def _get_json(self, url: str, params: Dict[str, Any], retries: int = 2) -> Optional[Dict[str, Any]]:
        last_err = None
        for _ in range(retries + 1):
            try:
                resp = requests.get(url, params=params, headers=self.headers, timeout=self.timeout)
                if resp.status_code == 200:
                    return resp.json()
            except Exception as exc:
                last_err = exc
        _ = last_err
        return None

    def _candidate_secids(self, ticker: ResolvedTicker) -> List[str]:
        if ticker.market == "US":
            primary = ticker.eastmoney_secid
            alts = [f"105.{ticker.symbol}", f"106.{ticker.symbol}", f"107.{ticker.symbol}"]
            return [primary] + [a for a in alts if a != primary]
        return [ticker.eastmoney_secid]

    def fetch_quote(self, ticker: ResolvedTicker) -> Optional[QuoteData]:
        fields = (
            "f57,f58,f59,f43,f44,f45,f46,f47,f48,f60,f84,f85,f92,"
            "f116,f117,f127,f128,f162,f167,f168,f169,f170,f173,"
            "f183,f184,f185,f186,f187,f188"
        )
        data = None
        for secid in self._candidate_secids(ticker):
            payload = self._get_json(
                "https://push2.eastmoney.com/api/qt/stock/get",
                {"secid": secid, "fields": fields},
            )
            if payload and isinstance(payload.get("data"), dict) and payload["data"].get("f43") not in (None, "-"):
                data = payload["data"]
                ticker.eastmoney_secid = secid
                break
        if not data:
            return None

        decimals = int(data.get("f59") or (2 if ticker.market == "A" else 3))
        price_scale = float(10 ** decimals)
        price = _safe_float(data.get("f43"), price_scale)
        if price is None or price <= 0:
            return None

        if data.get("f58") and (not ticker.name or ticker.name == ticker.symbol):
            ticker.name = str(data["f58"])

        pe_raw = _safe_float(data.get("f162"), 100.0)
        pe_val = pe_raw if (pe_raw is not None and pe_raw != 0) else None
        pb_raw = _safe_float(data.get("f167"), 100.0)
        pb_val = pb_raw if (pb_raw is not None and pb_raw > 0) else None

        debt_raw = _safe_float(data.get("f188"))
        # A股 f188 已为百分数 (如 11.90), 港/美股 f188 为小数 (如 0.4469)
        if debt_raw is not None and 0 < debt_raw <= 1.5 and ticker.market in {"HK", "US"}:
            debt_raw *= 100.0

        gross_margin = _safe_float(data.get("f186"))
        net_margin = _safe_float(data.get("f187"))
        rev_yoy = _safe_float(data.get("f184"))
        prof_yoy = _safe_float(data.get("f185"))
        # 港美股接口有时将缺失项填 0.0
        if ticker.market in {"HK", "US"}:
            gross_margin = gross_margin if gross_margin not in (None, 0.0) else None
            net_margin = net_margin if net_margin not in (None, 0.0) else None
            rev_yoy = rev_yoy if rev_yoy not in (None, 0.0) else None
            prof_yoy = prof_yoy if prof_yoy not in (None, 0.0) else None

        industry = str(data.get("f127") or "").strip()
        if industry:
            ticker.industry = industry

        return QuoteData(
            price=price,
            prev_close=_safe_float(data.get("f60"), price_scale),
            open_price=_safe_float(data.get("f46"), price_scale),
            high=_safe_float(data.get("f44"), price_scale),
            low=_safe_float(data.get("f45"), price_scale),
            change=_safe_float(data.get("f169"), price_scale),
            change_pct=_safe_float(data.get("f170"), 100.0),
            volume=_safe_float(data.get("f47")),
            amount=_safe_float(data.get("f48")),
            turnover_rate=_safe_float(data.get("f168"), 100.0),
            market_cap=_safe_float(data.get("f116")),
            float_market_cap=_safe_float(data.get("f117")),
            total_shares=_safe_float(data.get("f84")),
            pe_ttm=pe_val,
            pb=pb_val,
            bps=_safe_float(data.get("f92")),
            roe_pct=_safe_float(data.get("f173")),
            gross_margin_pct=gross_margin,
            net_margin_pct=net_margin,
            debt_to_asset_pct=debt_raw,
            revenue_yoy_pct=rev_yoy,
            profit_yoy_pct=prof_yoy,
            total_revenue=_safe_float(data.get("f183")),
            industry=industry,
            quote_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            source="eastmoney",
        )

    def fetch_kline(self, ticker: ResolvedTicker, limit: int = 380) -> List[Dict[str, Any]]:
        for secid in self._candidate_secids(ticker):
            payload = self._get_json(
                "https://push2his.eastmoney.com/api/qt/stock/kline/get",
                {
                    "secid": secid,
                    "fields1": "f1,f2,f3,f4,f5,f6",
                    "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
                    "klt": "101",
                    "fqt": "1",
                    "end": "20500101",
                    "lmt": str(limit),
                },
            )
            klines = ((payload or {}).get("data") or {}).get("klines") or []
            if klines:
                records: List[Dict[str, Any]] = []
                for line in klines:
                    parts = line.split(",")
                    if len(parts) < 11:
                        continue
                    try:
                        records.append(
                            {
                                "date": parts[0],
                                "open": float(parts[1]),
                                "close": float(parts[2]),
                                "high": float(parts[3]),
                                "low": float(parts[4]),
                                "volume": float(parts[5]),
                                "amount": float(parts[6]),
                                "amplitude": float(parts[7]),
                                "pct_change": float(parts[8]),
                                "change": float(parts[9]),
                                "turnover": float(parts[10]),
                            }
                        )
                    except ValueError:
                        continue
                if records:
                    return records
        return []

    def fetch_financials_a(self, ticker: ResolvedTicker, count: int = 12) -> List[FinancialPeriod]:
        """拉取 A股 F10 主要财务指标（按报告期倒序，涵盖年报/季报）。"""
        if ticker.market != "A":
            return []
        secucode = f"{ticker.symbol}.{ticker.exchange}"
        payload = self._get_json(
            "https://datacenter.eastmoney.com/securities/api/data/v1/get",
            {
                "reportName": "RPT_F10_FINANCE_MAINFINADATA",
                "columns": "ALL",
                "filter": f'(SECUCODE="{secucode}")',
                "pageNumber": "1",
                "pageSize": str(count),
                "sortColumns": "REPORT_DATE",
                "sortTypes": "-1",
            },
        )
        rows = (((payload or {}).get("result") or {}).get("data")) or []
        periods: List[FinancialPeriod] = []
        for row in rows:
            rep_date = str(row.get("REPORT_DATE") or "")[:10]
            rep_name = str(row.get("REPORT_DATE_NAME") or rep_date)
            rep_type_cn = str(row.get("REPORT_TYPE") or "")
            rep_type = "annual" if "年报" in rep_type_cn else ("interim" if "中报" in rep_type_cn else "quarterly")

            ocf = _safe_float(row.get("NETCASH_OPERATE_PK"))
            # 自由现金流近似：优先用 FCFF_FORWARD / 否则用 经营现金流净额 + 投资现金流净额 (保守)
            fcf = _safe_float(row.get("FCFF_FORWARD"))
            if fcf is None and ocf is not None:
                inv_cf = _safe_float(row.get("NETCASH_INVEST_PK"))
                if inv_cf is not None and inv_cf < 0:
                    fcf = ocf + inv_cf

            periods.append(
                FinancialPeriod(
                    period=rep_name,
                    report_date=rep_date,
                    report_type=rep_type,
                    revenue=_safe_float(row.get("TOTALOPERATEREVE")),
                    net_profit=_safe_float(row.get("PARENTNETPROFIT")),
                    revenue_yoy_pct=_safe_float(row.get("TOTALOPERATEREVETZ")),
                    net_profit_yoy_pct=_safe_float(row.get("PARENTNETPROFITTZ")),
                    eps=_safe_float(row.get("EPSJB")),
                    bps=_safe_float(row.get("BPS")),
                    roe_pct=_safe_float(row.get("ROEJQ")),
                    roa_pct=_safe_float(row.get("ZZCJLL")),
                    roic_pct=_safe_float(row.get("ROIC")),
                    gross_margin_pct=_safe_float(row.get("XSMLL")),
                    net_margin_pct=_safe_float(row.get("XSJLL")),
                    debt_to_asset_pct=_safe_float(row.get("ZCFZL")),
                    current_ratio=_safe_float(row.get("LD")),
                    quick_ratio=_safe_float(row.get("SD")),
                    operating_cashflow=ocf,
                    free_cashflow=fcf,
                    ocf_to_net_profit=_safe_float(row.get("NCO_NETPROFIT")),
                    total_assets=_safe_float(row.get("TOTAL_ASSETS_PK")),
                    total_equity=_safe_float(row.get("TOTAL_EQUITY_PK")),
                )
            )
        return periods

    def fetch_capital_flow_a(self, ticker: ResolvedTicker, limit: int = 20) -> List[CapitalFlowItem]:
        """拉取 A股近 N 日主力/超大单/大单资金流向。"""
        if ticker.market != "A":
            return []
        payload = self._get_json(
            "https://push2his.eastmoney.com/api/qt/stock/fflow/daykline/get",
            {
                "secid": ticker.eastmoney_secid,
                "lmt": str(limit),
                "klt": "101",
                "fields1": "f1,f2,f3,f7",
                "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61,f62,f63",
            },
        )
        klines = ((payload or {}).get("data") or {}).get("klines") or []
        flows: List[CapitalFlowItem] = []
        for line in klines:
            parts = line.split(",")
            if len(parts) < 7:
                continue
            try:
                flows.append(
                    CapitalFlowItem(
                        date=parts[0],
                        main_net=float(parts[1]),
                        small_net=float(parts[2]),
                        medium_net=float(parts[3]),
                        large_net=float(parts[4]),
                        super_large_net=float(parts[5]),
                        main_pct=float(parts[6]),
                    )
                )
            except ValueError:
                continue
        return flows

    def fetch_announcements_a(self, ticker: ResolvedTicker, limit: int = 8) -> List[NewsItem]:
        """拉取 A股最新公司官方公告。"""
        if ticker.market != "A":
            return []
        payload = self._get_json(
            "https://np-anotice-stock.eastmoney.com/api/security/ann",
            {
                "sr": "-1",
                "page_size": str(limit),
                "page_index": "1",
                "ann_type": "A",
                "stock_list": ticker.symbol,
                "f_node": "0",
            },
        )
        items = ((payload or {}).get("data") or {}).get("list") or []
        results: List[NewsItem] = []
        for item in items:
            title = str(item.get("title") or "").strip()
            if not title:
                continue
            dt = str(item.get("notice_date") or "")[:10]
            art_code = item.get("art_code") or ""
            url = f"https://data.eastmoney.com/notices/detail/{ticker.symbol}/{art_code}.html" if art_code else ""
            results.append(
                NewsItem(
                    title=title,
                    date=dt,
                    source="公司公告",
                    category="announcement",
                    url=url,
                    sentiment=_tag_sentiment_cn(title),
                )
            )
        return results

    def fetch_broker_reports_a(self, ticker: ResolvedTicker, limit: int = 10) -> List[BrokerReport]:
        """拉取 A股近半年券商研究报告与盈利预测。"""
        if ticker.market != "A":
            return []
        end_dt = datetime.now().strftime("%Y-%m-%d")
        begin_dt = (datetime.now() - timedelta(days=180)).strftime("%Y-%m-%d")
        payload = self._get_json(
            "https://reportapi.eastmoney.com/report/list",
            {
                "pageNo": "1",
                "pageSize": str(limit),
                "code": ticker.symbol,
                "qType": "0",
                "beginTime": begin_dt,
                "endTime": end_dt,
            },
        )
        rows = (payload or {}).get("data") or []
        reports: List[BrokerReport] = []
        for row in rows:
            title = str(row.get("title") or "").strip()
            if not title:
                continue
            reports.append(
                BrokerReport(
                    title=title,
                    org_name=str(row.get("orgSName") or row.get("orgName") or "研究机构"),
                    publish_date=str(row.get("publishDate") or "")[:10],
                    rating=str(row.get("emRatingName") or row.get("sRatingName") or ""),
                    predict_eps_this_year=_safe_float(row.get("predictThisYearEps")),
                    predict_eps_next_year=_safe_float(row.get("predictNextYearEps")),
                    predict_pe_this_year=_safe_float(row.get("predictThisYearPe")),
                    predict_pe_next_year=_safe_float(row.get("predictNextYearPe")),
                )
            )
        return reports

    def fetch_equity_structure_a(self, ticker: ResolvedTicker) -> Dict[str, Optional[float]]:
        """拉取 A股最新股本结构（总股本 / A股股本 / H股股本，用于精准计算 A+H 加权真实市值2）。"""
        if ticker.market != "A":
            return {}
        secucode = f"{ticker.symbol}.{ticker.exchange}"
        payload = self._get_json(
            "https://datacenter.eastmoney.com/securities/api/data/v1/get",
            {
                "reportName": "RPT_F10_EH_EQUITY",
                "columns": "TOTAL_SHARES,TOTAL_A_SHARES,LISTED_A_SHARES,H_FREE_SHARE",
                "filter": f'(SECUCODE="{secucode}")',
                "pageNumber": "1",
                "pageSize": "1",
                "sortColumns": "END_DATE",
                "sortTypes": "-1",
            },
        )
        rows = (((payload or {}).get("result") or {}).get("data")) or []
        if not rows:
            return {}
        row = rows[0]
        return {
            "total_shares": _safe_float(row.get("TOTAL_SHARES")),
            "a_shares": _safe_float(row.get("TOTAL_A_SHARES")) or _safe_float(row.get("LISTED_A_SHARES")),
            "h_shares": _safe_float(row.get("H_FREE_SHARE")),
        }

    def fetch_benchmark_kline(self, market: str, limit: int = 270) -> tuple[str, List[Dict[str, Any]]]:
        """拉取对应市场的基准指数日线（A股→沪深300 / 港股→恒生指数 / 美股→标普500）。"""
        mapping = {
            "A": ("沪深300", "1.000300"),
            "HK": ("恒生指数", "100.HSI"),
            "US": ("标普500", "100.SPX"),
        }
        bench_name, secid = mapping.get(market.upper(), ("沪深300", "1.000300"))
        payload = self._get_json(
            "https://push2his.eastmoney.com/api/qt/stock/kline/get",
            {
                "secid": secid,
                "fields1": "f1,f2,f3",
                "fields2": "f51,f53",
                "klt": "101",
                "fqt": "0",
                "end": "20500101",
                "lmt": str(limit),
            },
        )
        klines = ((payload or {}).get("data") or {}).get("klines") or []
        records: List[Dict[str, Any]] = []
        for line in klines:
            parts = line.split(",")
            if len(parts) < 2:
                continue
            try:
                records.append({"date": parts[0], "close": float(parts[1])})
            except ValueError:
                continue
        return bench_name, records
