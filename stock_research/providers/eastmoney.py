"""东方财富公开数据接口（实时行情 / 前复权K线 / F10财报 / 主力资金 / 公告 / 券商研报）。"""

from __future__ import annotations

from datetime import datetime, timedelta
import time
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
        for attempt in range(retries + 1):
            try:
                resp = requests.get(url, params=params, headers=self.headers, timeout=self.timeout)
                if resp.status_code == 200:
                    return resp.json()
            except Exception as exc:
                last_err = exc
            if attempt < retries:
                time.sleep(0.25 * (attempt + 1))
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
                    notice_date=str(row.get("NOTICE_DATE") or "")[:10],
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

    def fetch_financials_global(self, ticker: ResolvedTicker, limit: int = 8) -> tuple[List[FinancialPeriod], Dict[str, Any]]:
        """拉取港股 (RPT_HKF10_FN_MAININDICATOR) 或美股 (RPT_USF10_FN_GMAININDICATOR) 多期财报与核心估值快照（国内高速零限流）。"""
        periods: List[FinancialPeriod] = []
        extra: Dict[str, Any] = {}
        dc_url = "https://datacenter.eastmoney.com/securities/api/data/v1/get"

        if ticker.market == "HK":
            secucode = f"{ticker.symbol.zfill(5)}.HK"
            payload = self._get_json(
                dc_url,
                {
                    "reportName": "RPT_HKF10_FN_MAININDICATOR",
                    "columns": "ALL",
                    "filter": f'(SECUCODE="{secucode}")',
                    "sortColumns": "REPORT_DATE",
                    "sortTypes": "-1",
                    "pageSize": str(limit),
                },
                retries=2,
            )
            rows = (((payload or {}).get("result") or {}).get("data")) or []
            for idx, row in enumerate(rows):
                rep_date = str(row.get("REPORT_DATE") or "")[:10]
                rep_name = str(row.get("REPORT_TYPE") or rep_date)
                rep_type = "annual" if ("年报" in rep_name or str(row.get("DATE_TYPE_CODE") or "") == "001") else ("interim" if "中报" in rep_name else "quarterly")
                ocf = _safe_float(row.get("NETCASH_OPERATE"))
                inv_cf = _safe_float(row.get("NETCASH_INVEST"))
                fcf = (ocf + inv_cf) if (ocf is not None and inv_cf is not None and inv_cf < 0) else None
                np_val = _safe_float(row.get("HOLDER_PROFIT"))
                ocf_np = round(ocf / np_val, 2) if (ocf is not None and np_val and np_val > 0) else None
                roe_v = _safe_float(row.get("ROE_YEARLY")) or _safe_float(row.get("ROE_AVG"))
                periods.append(
                    FinancialPeriod(
                        period=rep_name,
                        report_date=rep_date,
                        report_type=rep_type,
                        revenue=_safe_float(row.get("OPERATE_INCOME")),
                        net_profit=np_val,
                        revenue_yoy_pct=_safe_float(row.get("OPERATE_INCOME_YOY")),
                        net_profit_yoy_pct=_safe_float(row.get("HOLDER_PROFIT_YOY")),
                        eps=_safe_float(row.get("EPS_TTM")) or _safe_float(row.get("BASIC_EPS")),
                        bps=_safe_float(row.get("BPS")),
                        roe_pct=roe_v,
                        roa_pct=_safe_float(row.get("ROA")),
                        roic_pct=_safe_float(row.get("ROIC_YEARLY")),
                        gross_margin_pct=_safe_float(row.get("GROSS_PROFIT_RATIO")),
                        net_margin_pct=_safe_float(row.get("NET_PROFIT_RATIO")),
                        debt_to_asset_pct=_safe_float(row.get("DEBT_ASSET_RATIO")),
                        current_ratio=_safe_float(row.get("CURRENT_RATIO")),
                        operating_cashflow=ocf,
                        free_cashflow=fcf,
                        ocf_to_net_profit=ocf_np,
                        total_assets=_safe_float(row.get("TOTAL_ASSETS")),
                        total_equity=_safe_float(row.get("TOTAL_PARENT_EQUITY")),
                    )
                )
                if idx == 0:
                    extra = {
                        "pe_ttm": _safe_float(row.get("PE_TTM")),
                        "pb": _safe_float(row.get("PB_TTM")),
                        "dividend_yield_pct": _safe_float(row.get("DIVIDEND_RATE")),
                        "eps": _safe_float(row.get("EPS_TTM")) or _safe_float(row.get("BASIC_EPS")),
                        "bps": _safe_float(row.get("BPS")),
                        "h_shares": _safe_float(row.get("HK_COMMON_SHARES")),
                        "total_shares": _safe_float(row.get("ISSUED_COMMON_SHARES")),
                        "market_cap": _safe_float(row.get("TOTAL_MARKET_CAP")),
                        "operating_cashflow": ocf,
                        "free_cashflow": fcf,
                        "total_revenue": _safe_float(row.get("OPERATE_INCOME")),
                        "net_income": np_val,
                    }
            # 补充港股行业（避免英文或缺失）
            try:
                p_org = self._get_json(
                    dc_url,
                    {"reportName": "RPT_HKF10_INFO_ORGPROFILE", "columns": "BELONG_INDUSTRY", "filter": f'(SECUCODE="{secucode}")', "pageSize": "1"},
                    retries=1,
                )
                o_rows = (((p_org or {}).get("result") or {}).get("data")) or []
                if o_rows and o_rows[0].get("BELONG_INDUSTRY"):
                    extra["industry"] = str(o_rows[0]["BELONG_INDUSTRY"]).strip()
            except Exception:
                pass
            return periods, extra

        if ticker.market == "US":
            sym = ticker.symbol.upper()
            payload = self._get_json(
                dc_url,
                {
                    "reportName": "RPT_USF10_FN_GMAININDICATOR",
                    "columns": "ALL",
                    "filter": f'(SECURITY_CODE="{sym}")',
                    "sortColumns": "REPORT_DATE",
                    "sortTypes": "-1",
                    "pageSize": str(limit),
                },
                retries=2,
            )
            rows = (((payload or {}).get("result") or {}).get("data")) or []
            for idx, row in enumerate(rows):
                rep_date = str(row.get("REPORT_DATE") or "")[:10]
                rep_name = str(row.get("REPORT_DATA_TYPE") or row.get("REPORT_TYPE") or rep_date).replace(" ", "")
                rep_type = "annual" if ("年报" in rep_name or str(row.get("DATE_TYPE_CODE") or "") == "001") else ("interim" if "中报" in rep_name else "quarterly")
                rev_v = _safe_float(row.get("OPERATE_INCOME"))
                np_v = _safe_float(row.get("PARENT_HOLDER_NETPROFIT"))
                periods.append(
                    FinancialPeriod(
                        period=rep_name,
                        report_date=rep_date,
                        report_type=rep_type,
                        revenue=rev_v,
                        net_profit=np_v,
                        revenue_yoy_pct=_safe_float(row.get("OPERATE_INCOME_YOY")),
                        net_profit_yoy_pct=_safe_float(row.get("PARENT_HOLDER_NETPROFIT_YOY")),
                        eps=_safe_float(row.get("BASIC_EPS")),
                        roe_pct=_safe_float(row.get("ROE_AVG")),
                        roa_pct=_safe_float(row.get("ROA")),
                        gross_margin_pct=_safe_float(row.get("GROSS_PROFIT_RATIO")),
                        net_margin_pct=_safe_float(row.get("NET_PROFIT_RATIO")),
                        debt_to_asset_pct=_safe_float(row.get("DEBT_ASSET_RATIO")),
                        current_ratio=_safe_float(row.get("CURRENT_RATIO")),
                        quick_ratio=_safe_float(row.get("SPEED_RATIO")),
                    )
                )
                if idx == 0:
                    extra = {
                        "eps": _safe_float(row.get("BASIC_EPS")),
                        "total_revenue": rev_v,
                        "net_income": np_v,
                    }
            # 补充美股中文行业
            try:
                p_org = self._get_json(
                    dc_url,
                    {"reportName": "RPT_USF10_INFO_ORGPROFILE", "columns": "BELONG_INDUSTRY", "filter": f'(SECURITY_CODE="{sym}")', "pageSize": "1"},
                    retries=1,
                )
                o_rows = (((p_org or {}).get("result") or {}).get("data")) or []
                if o_rows and o_rows[0].get("BELONG_INDUSTRY"):
                    extra["industry"] = str(o_rows[0]["BELONG_INDUSTRY"]).strip()
            except Exception:
                pass
            return periods, extra

        return periods, extra

    def fetch_capital_flow_a(self, ticker: ResolvedTicker, limit: int = 20) -> List[CapitalFlowItem]:
        """拉取 A股近 N 日主力/超大单/大单资金流向。"""
        if ticker.market != "A":
            return []
        params = {
            "secid": ticker.eastmoney_secid,
            "lmt": str(limit),
            "klt": "101",
            "fields1": "f1,f2,f3,f7",
            "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61,f62,f63",
        }
        # push2his 的主资金接口：https 域在高并发下经常直接断连（81 只 A 股只成功约四成），
        # 同路径的 http 域实测稳定（15/15，数据一致）。按 https → http 双镜像依次重试，每个镜像试 2 次。
        payload = None
        for host in ("https://push2his.eastmoney.com", "http://push2his.eastmoney.com"):
            for attempt in range(2):
                try:
                    resp = requests.get(host + "/api/qt/stock/fflow/daykline/get", params=params, headers=self.headers, timeout=self.timeout)
                    if resp.status_code == 200:
                        payload = resp.json()
                        if ((payload or {}).get("data") or {}).get("klines"):
                            break
                except Exception:
                    payload = None
                time.sleep(0.2)
            if ((payload or {}).get("data") or {}).get("klines"):
                break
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

        # 降级：若东财指数接口超时/重置，自动通过腾讯 K 线拉取沪深300 / 恒生ETF / 纳指100
        if len(records) < 30:
            mkt_u = market.upper()
            fb_map = {
                "A": ("sh000300", "fqkline", "沪深300"),
                "HK": ("hk02800", "hkfqkline", "恒生指数(02800.HK)"),
                "US": ("usQQQ.OQ", "usfqkline", "纳斯达克100(QQQ)"),
            }
            tc_code, tc_path, fb_name = fb_map.get(mkt_u, fb_map["A"])
            k_rows: List[Any] = []
            # 主站 fqkline 会间歇返回 501，先试镜像站，再退主站
            for k_host in (
                f"https://proxy.finance.qq.com/ifzqgtimg/appstock/app/{tc_path}/get",
                f"https://ifzq.gtimg.cn/appstock/app/{tc_path}/get",
            ):
                try:
                    resp = requests.get(
                        k_host,
                        params={"param": f"{tc_code},day,,,{limit},qfq"},
                        headers={"User-Agent": "Mozilla/5.0", "Connection": "close"},
                        timeout=min(self.timeout, 10),
                    )
                    if resp.status_code != 200:
                        continue
                    d_root = ((resp.json() or {}).get("data") or {}).get(tc_code) or {}
                    k_rows = d_root.get("qfqday") or d_root.get("day") or []
                    if k_rows:
                        break
                except Exception:
                    continue
            try:
                fb_recs: List[Dict[str, Any]] = []
                for kr in k_rows:
                    if len(kr) >= 3:
                        try:
                            fb_recs.append({"date": str(kr[0]), "close": float(kr[2])})
                        except ValueError:
                            continue
                if len(fb_recs) > len(records):
                    records = fb_recs
                    bench_name = fb_name
            except Exception:
                pass
        return bench_name, records

    def fetch_market_breadth_a(self) -> Dict[str, Any]:
        """拉取 A 股实时大盘温度计（沪深两市涨跌家数与总成交额，单次请求全组合共享）。"""
        payload = self._get_json(
            "https://push2.eastmoney.com/api/qt/ulist.np/get",
            {
                "fltt": "2",
                "secids": "1.000001,0.399001,1.000300",
                "fields": "f2,f3,f6,f12,f14,f104,f105,f106",
            },
            retries=2,
        )
        diffs = ((payload or {}).get("data") or {}).get("diff") or []
        if not diffs:
            return {}
        up_cnt = down_cnt = flat_cnt = 0
        total_turn = 0.0
        sh_chg = sz_chg = csi300_chg = None
        for row in diffs:
            code = str(row.get("f12") or "")
            if code in ("000001", "399001"):
                up_cnt += int(row.get("f104") or 0)
                down_cnt += int(row.get("f105") or 0)
                flat_cnt += int(row.get("f106") or 0)
                total_turn += float(row.get("f6") or 0.0)
            if code == "000001":
                sh_chg = _safe_float(row.get("f3"))
            elif code == "399001":
                sz_chg = _safe_float(row.get("f3"))
            elif code == "000300":
                csi300_chg = _safe_float(row.get("f3"))
        total_cnt = up_cnt + down_cnt + flat_cnt
        up_ratio = round(up_cnt / total_cnt * 100.0, 1) if total_cnt > 0 else None
        turn_yi = round(total_turn / 1e8, 0) if total_turn > 0 else None
        if up_ratio is None:
            regime = "数据暂缺"
        elif up_ratio >= 75:
            regime = "普涨偏热"
        elif up_ratio >= 58:
            regime = "情绪偏暖"
        elif up_ratio >= 42:
            regime = "震荡分化"
        elif up_ratio >= 25:
            regime = "情绪偏冷"
        else:
            regime = "恐慌冰点"
        return {
            "up_cnt": up_cnt,
            "down_cnt": down_cnt,
            "up_ratio_pct": up_ratio,
            "total_turnover_yi": turn_yi,
            "sh_chg_pct": sh_chg,
            "sz_chg_pct": sz_chg,
            "csi300_chg_pct": csi300_chg,
            "regime_label": regime,
        }

    def fetch_sector_rotation_a(self) -> Dict[str, Any]:
        """拉取 A 股全行业板块实时轮动排行（优先东财主力流向，自动降级至新浪财经全行业板块接口）。"""
        boards: Dict[str, Dict[str, Any]] = {}
        ranked_list: List[Dict[str, Any]] = []

        # 1. 优先尝试东方财富行业板块主力流向
        payload = self._get_json(
            "https://push2.eastmoney.com/api/qt/clist/get",
            {
                "pn": "1",
                "pz": "100",
                "po": "1",
                "np": "1",
                "fltt": "2",
                "invt": "2",
                "fid": "f62",
                "fs": "m:90+t:2+f:!50",
                "fields": "f12,f14,f3,f62,f184,f128,f140,f136,f8",
            },
            retries=1,
        )
        diffs = ((payload or {}).get("data") or {}).get("diff") or []
        if diffs:
            total = len(diffs)
            for idx, row in enumerate(diffs, 1):
                name = str(row.get("f14") or "").strip()
                if not name:
                    continue
                chg = _safe_float(row.get("f3"))
                net_raw = _safe_float(row.get("f62"))
                net_yi = round(net_raw / 1e8, 2) if net_raw is not None else None
                info = {
                    "name": name,
                    "code": str(row.get("f12") or ""),
                    "rank_inflow": idx,
                    "total_boards": total,
                    "chg_pct": chg,
                    "main_net_yi": net_yi,
                    "main_pct": _safe_float(row.get("f184")),
                    "leader_name": str(row.get("f128") or ""),
                    "leader_chg_pct": _safe_float(row.get("f136")),
                }
                boards[name] = info
                ranked_list.append(info)
            return {
                "source": "东方财富板块资金",
                "total_boards": total,
                "top_inflow": ranked_list[:5],
                "top_gainers": sorted(ranked_list, key=lambda x: x["chg_pct"] or -999.0, reverse=True)[:5],
                "boards": boards,
            }

        # 2. 降级至新浪 49 细分行业（电子器件/酿酒/石油/制药等，远比证监会大类精准）+ 172 热门概念榜
        def _parse_sina_board_url(url: str, min_cnt: int = 3) -> List[Dict[str, Any]]:
            out_list: List[Dict[str, Any]] = []
            try:
                resp = requests.get(
                    url,
                    headers={"User-Agent": "Mozilla/5.0", "Connection": "close"},
                    timeout=min(self.timeout, 8),
                )
                if resp.status_code == 200 and "{" in resp.text:
                    import json as _json
                    resp.encoding = "gbk"
                    raw_json = resp.text[resp.text.index("{") : resp.text.rindex("}") + 1]
                    data_map = _json.loads(raw_json)
                    for _k, val_str in data_map.items():
                        parts = str(val_str).split(",")
                        if len(parts) < 13:
                            continue
                        name = parts[1].strip()
                        cnt = int(float(parts[2] or 0))
                        if cnt < min_cnt:
                            continue
                        chg = _safe_float(parts[5])
                        amt = _safe_float(parts[7])
                        ldr_chg = _safe_float(parts[9])
                        ldr_name = parts[12].strip()
                        out_list.append({
                            "name": name,
                            "code": parts[0],
                            "stock_count": cnt,
                            "chg_pct": round(chg, 2) if chg is not None else 0.0,
                            "amount_yi": round(amt / 1e8, 1) if amt is not None else None,
                            "main_net_yi": None,
                            "leader_name": ldr_name,
                            "leader_chg_pct": round(ldr_chg, 2) if ldr_chg is not None else None,
                        })
                    out_list.sort(key=lambda x: x["chg_pct"], reverse=True)
                    tot_n = len(out_list)
                    for idx, item in enumerate(out_list, 1):
                        item["rank_inflow"] = idx
                        item["total_boards"] = tot_n
            except Exception:
                pass
            return out_list

        concepts = _parse_sina_board_url("http://money.finance.sina.com.cn/q/view/newFLJK.php?param=class", min_cnt=3)
        fine_inds = _parse_sina_board_url("http://vip.stock.finance.sina.com.cn/q/view/newSinaHy.php", min_cnt=3)
        if not fine_inds:
            fine_inds = _parse_sina_board_url("http://money.finance.sina.com.cn/q/view/newFLJK.php?param=industry", min_cnt=5)

        if fine_inds:
            for item in fine_inds:
                boards[item["name"]] = item
                ranked_list.append(item)
            return {
                "source": "新浪细分行业+概念",
                "total_boards": len(ranked_list),
                "top_inflow": ranked_list[:5],
                "top_gainers": ranked_list[:5],
                "boards": boards,
                "concepts": concepts[:40],
                "top_concepts": concepts[:8],
            }
        return {}

    def fetch_sentiment_signals_a(self, ticker: ResolvedTicker) -> Dict[str, Any]:
        """拉取 A 股情绪与事件因子：官方申万行业、股权质押比例、两融杠杆流向、未来90日解禁、近180日增减持、实时人气榜。"""
        if ticker.market != "A":
            return {}
        sym = ticker.symbol
        dc_url = "https://datacenter.eastmoney.com/securities/api/data/v1/get"
        out: Dict[str, Any] = {}
        now = datetime.now()

        # 1. 官方申万行业（支撑精准周期股判定与中文展示）
        try:
            p = self._get_json(
                dc_url,
                {
                    "reportName": "RPT_F10_ORG_BASICINFO",
                    "columns": "SECURITY_CODE,BOARD_NAME_1LEVEL,BOARD_NAME_2LEVEL",
                    "filter": f'(SECURITY_CODE="{sym}")',
                    "pageSize": "1",
                },
                retries=1,
            )
            rows = (((p or {}).get("result") or {}).get("data")) or []
            if rows:
                l1 = str(rows[0].get("BOARD_NAME_1LEVEL") or "").strip()
                l2 = str(rows[0].get("BOARD_NAME_2LEVEL") or "").strip()
                if l1:
                    out["sw_sector_1"] = l1
                if l2:
                    out["sw_sector_2"] = l2
        except Exception:
            pass

        # 2. 股权质押比例 (中国结算 RPT_CSDC_LIST)
        try:
            p = self._get_json(
                dc_url,
                {
                    "reportName": "RPT_CSDC_LIST",
                    "columns": "TRADE_DATE,PLEDGE_RATIO,PLEDGE_DEAL_NUM",
                    "filter": f'(SECURITY_CODE="{sym}")',
                    "sortColumns": "TRADE_DATE",
                    "sortTypes": "-1",
                    "pageSize": "1",
                },
                retries=1,
            )
            rows = (((p or {}).get("result") or {}).get("data")) or []
            if rows:
                pr = _safe_float(rows[0].get("PLEDGE_RATIO"))
                p_date = str(rows[0].get("TRADE_DATE") or "")[:10]
                is_fresh = False
                if len(p_date) == 10:
                    try:
                        is_fresh = (now - datetime.strptime(p_date, "%Y-%m-%d")).days <= 120
                    except ValueError:
                        is_fresh = False
                if pr is not None and is_fresh:
                    out["pledge_ratio_pct"] = round(pr, 2)
                    out["pledge_date"] = p_date
                    out["pledge_deals"] = int(rows[0].get("PLEDGE_DEAL_NUM") or 0)
                elif pr is not None and not is_fresh:
                    # 中登周表仅收录当前仍有存续质押的公司；若最新记录早于120天，代表当前质押已清零
                    out["pledge_ratio_pct"] = 0.0
                    out["pledge_date"] = "当前无存续质押"
                    out["pledge_deals"] = 0
        except Exception:
            pass

        # 3. 融资融券杠杆资金流向 (RPTA_WEB_RZRQ_GGMX)
        try:
            p = self._get_json(
                dc_url,
                {
                    "reportName": "RPTA_WEB_RZRQ_GGMX",
                    "columns": "DATE,RZYE,RZYEZB,RZJME5D,RZJME10D",
                    "filter": f'(SCODE="{sym}")',
                    "sortColumns": "DATE",
                    "sortTypes": "-1",
                    "pageSize": "1",
                },
                retries=1,
            )
            rows = (((p or {}).get("result") or {}).get("data")) or []
            if rows:
                r0 = rows[0]
                rzye = _safe_float(r0.get("RZYE"))
                rzyezb = _safe_float(r0.get("RZYEZB"))
                rz5 = _safe_float(r0.get("RZJME5D"))
                rz10 = _safe_float(r0.get("RZJME10D"))
                if rzye is not None:
                    out["margin_date"] = str(r0.get("DATE") or "")[:10]
                    out["margin_balance_yi"] = round(rzye / 1e8, 2)
                if rzyezb is not None:
                    out["margin_ratio_pct"] = round(rzyezb, 2)
                if rz5 is not None:
                    out["margin_net_5d_yi"] = round(rz5 / 1e8, 2)
                if rz10 is not None:
                    out["margin_net_10d_yi"] = round(rz10 / 1e8, 2)
        except Exception:
            pass

        # 4. 未来 90 天限售股解禁日历 (RPT_LIFT_STAGE)
        try:
            p = self._get_json(
                dc_url,
                {
                    "reportName": "RPT_LIFT_STAGE",
                    "columns": "FREE_DATE,CURRENT_FREE_SHARES,FREE_SHARES,LIFT_MARKET_CAP,FREE_SHARES_TYPE",
                    "filter": f'(SECURITY_CODE="{sym}")',
                    "sortColumns": "FREE_DATE",
                    "sortTypes": "-1",
                    "pageSize": "8",
                },
                retries=1,
            )
            rows = (((p or {}).get("result") or {}).get("data")) or []
            end_win = now + timedelta(days=90)
            upcoming = []
            for row in rows:
                d_str = str(row.get("FREE_DATE") or "")[:10]
                if len(d_str) != 10:
                    continue
                try:
                    dt = datetime.strptime(d_str, "%Y-%m-%d")
                except ValueError:
                    continue
                if now - timedelta(days=1) <= dt <= end_win:
                    cur_sh = _safe_float(row.get("CURRENT_FREE_SHARES")) or 0.0
                    tot_free = _safe_float(row.get("FREE_SHARES")) or 0.0
                    cap_wan = _safe_float(row.get("LIFT_MARKET_CAP")) or 0.0
                    ratio_pct = round(cur_sh / tot_free * 100.0, 2) if tot_free > 0 else None
                    upcoming.append(
                        {
                            "date": d_str,
                            "cap_yi": round(cap_wan / 1e4, 2),
                            "ratio_pct": ratio_pct,
                            "type": str(row.get("FREE_SHARES_TYPE") or "限售股"),
                        }
                    )
            if upcoming:
                upcoming.sort(key=lambda x: x["date"])
                out["unlock_90d_count"] = len(upcoming)
                out["unlock_90d_cap_yi"] = round(sum(x["cap_yi"] for x in upcoming), 2)
                out["unlock_next_date"] = upcoming[0]["date"]
                out["unlock_next_ratio_pct"] = upcoming[0]["ratio_pct"]
                out["unlock_next_type"] = upcoming[0]["type"]
        except Exception:
            pass

        # 5. 近 180 天重要股东增减持 (RPT_SHARE_HOLDER_INCREASE)
        try:
            p = self._get_json(
                dc_url,
                {
                    "reportName": "RPT_SHARE_HOLDER_INCREASE",
                    "columns": "END_DATE,NOTICE_DATE,HOLDER_NAME,CHANGE_NUM_SYMBOL,CHANGE_RATE",
                    "filter": f'(SECURITY_CODE="{sym}")',
                    "sortColumns": "END_DATE",
                    "sortTypes": "-1",
                    "pageSize": "10",
                },
                retries=1,
            )
            rows = (((p or {}).get("result") or {}).get("data")) or []
            start_win = now - timedelta(days=180)
            net_pct = 0.0
            inc_cnt = dec_cnt = 0
            for row in rows:
                d_str = str(row.get("END_DATE") or row.get("NOTICE_DATE") or "")[:10]
                if len(d_str) != 10:
                    continue
                try:
                    dt = datetime.strptime(d_str, "%Y-%m-%d")
                except ValueError:
                    continue
                if dt < start_win:
                    continue
                cr = _safe_float(row.get("CHANGE_RATE"))
                sym_num = _safe_float(row.get("CHANGE_NUM_SYMBOL"))
                if cr is not None:
                    # 确保方向与 CHANGE_NUM_SYMBOL 一致
                    signed = -abs(cr) if (sym_num is not None and sym_num < 0) else (abs(cr) if (sym_num is not None and sym_num > 0) else cr)
                    net_pct += signed
                    if signed > 0:
                        inc_cnt += 1
                    elif signed < 0:
                        dec_cnt += 1
            if inc_cnt or dec_cnt:
                out["insider_180d_net_pct"] = round(net_pct, 2)
                out["insider_180d_inc_cnt"] = inc_cnt
                out["insider_180d_dec_cnt"] = dec_cnt
        except Exception:
            pass

        # 6. 东财实时全市场人气榜（交易情绪拥挤度）
        try:
            prefix = "SH" if sym.startswith(("6", "9")) else ("BJ" if sym.startswith(("8", "4", "92")) else "SZ")
            resp = requests.post(
                "https://emappdata.eastmoney.com/stockrank/getCurrentLatest",
                json={
                    "appId": "appId01",
                    "globalId": "786e4c21-70dc-435a-93bb-38",
                    "marketType": "",
                    "srcSecurityCode": f"{prefix}{sym}",
                },
                headers=self.headers,
                timeout=min(self.timeout, 6),
            )
            if resp.status_code == 200:
                d = (resp.json() or {}).get("data") or {}
                if d.get("rank"):
                    out["hot_rank"] = int(d["rank"])
                    out["hot_total"] = int(d.get("marketAllCount") or 5500)
                    out["hot_rank_change"] = int(d.get("hisRankChange") or 0)
        except Exception:
            pass

        return out
