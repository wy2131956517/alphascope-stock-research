"""点时间（as-of）重建与事后验证。

用途：站在过去某个交易日，只用「那天当时就能看到的公开数据」重算五维评分，
再对比之后 N 个交易日的真实收益，检验评分是否真的有区分度。

设计原则（任何一条被破坏都会让回测结果虚高，所以全部写在代码里而不是文档里）：
1. 财报按公告日（notice_date）闸门，缺失公告日时按报告期 + 90 天保守滞后，宁可晚看不可早看。
2. 行情、资金流、研报、公告、基准全部按日期截断到锚点当日。
3. 当日快照类字段（两融、质押、解禁、人气、市场温度、机构目标价）无法回溯，一律剔除并记录。
4. 每个锚点输出 audit 明细，可与原始数据人工对账。
"""
from __future__ import annotations

import copy
from dataclasses import replace
from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Tuple

from ..models import (
    BrokerReport,
    CapitalFlowItem,
    FinancialPeriod,
    NewsItem,
    QuoteData,
    ResearchBundle,
    ValuationHistory,
)

# 财报缺公告日时的保守滞后：宁可等 90 天，也不把未公布的数据提前用上
NOTICE_LAG_DAYS = 90

# 无法回溯、必须剔除的字段（当日快照）
DROPPED_QUOTE_FIELDS = (
    "forward_pe",
    "ps_ttm",
    "peg",
    "ev_to_ebitda",
    "dividend_yield_pct",
    "target_mean_price",
    "target_high_price",
    "target_low_price",
)


def _parse(d: str) -> Optional[date]:
    if not d:
        return None
    try:
        return date.fromisoformat(str(d)[:10])
    except ValueError:
        return None


def _intdate(d: str) -> int:
    s = str(d or "")[:10].replace("-", "")
    return int(s) if s.isdigit() and len(s) == 8 else 0


def _visible_on(fp: FinancialPeriod, as_of: date) -> bool:
    """该期财报在 as_of 当天是否已经公布。"""
    nd = _parse(fp.notice_date)
    if nd is not None:
        return nd <= as_of
    rd = _parse(fp.report_date)
    if rd is None:
        return False
    return (rd + timedelta(days=NOTICE_LAG_DAYS)) <= as_of


def _ttm_value(fins_desc: List[FinancialPeriod], attr: str) -> Optional[float]:
    """把累计口径的财务科目还原为 TTM：TTM = 本期累计 + 上年年报 - 上年同期累计。"""
    if not fins_desc:
        return None
    f0 = fins_desc[0]
    cur = getattr(f0, attr, None)
    if f0.report_type == "annual":
        return cur
    if cur is None:
        return None
    annual = next((f for f in fins_desc if f.report_type == "annual" and f.report_date < f0.report_date), None)
    md, y = f0.report_date[5:10], int(f0.report_date[:4])
    prev_same = next(
        (f for f in fins_desc if f.report_date[5:10] == md and int(f.report_date[:4]) == y - 1),
        None,
    )
    a_val = getattr(annual, attr, None) if annual else None
    p_val = getattr(prev_same, attr, None) if prev_same else None
    if a_val is None or p_val is None:
        return cur  # 信息不全时退回累计值，audit 里标注
    return cur + a_val - p_val


def _slice_valuation(vh: Optional[ValuationHistory], as_of: date) -> Optional[ValuationHistory]:
    """截断估值序列到锚点，并用截断后的窗口重算分位点（不能用未来分位）。"""
    if vh is None or not vh.dates:
        return None
    keep_idx = [i for i, d in enumerate(vh.dates) if (_parse(d) or date.max) <= as_of]
    if not keep_idx:
        return None
    dates = [vh.dates[i] for i in keep_idx]
    pe = [vh.pe_series[i] if i < len(vh.pe_series) else None for i in keep_idx]
    pb = [vh.pb_series[i] if i < len(vh.pb_series) else None for i in keep_idx]

    def _stats(series: List[Optional[float]]) -> Tuple[Optional[float], Optional[float], Optional[float], Optional[float], Optional[float], int]:
        vals = [v for v in series if v is not None and v > 0]
        if not vals:
            return None, None, None, None, None, 0
        current = next((v for v in reversed(series) if v is not None and v > 0), None)
        if current is None:
            return None, None, None, None, None, len(vals)
        pct = round(sum(1 for v in vals if v <= current) / len(vals) * 100.0, 1)
        vals_sorted = sorted(vals)
        median = vals_sorted[len(vals_sorted) // 2]
        return current, pct, min(vals), median, max(vals), len(vals)

    pe_cur, pe_pct, pe_min, pe_med, pe_max, _ = _stats(pe)
    pb_cur, pb_pct, pb_min, pb_med, pb_max, _ = _stats(pb)
    return ValuationHistory(
        years=vh.years,
        sample_days=len(dates),
        pe_current=pe_cur,
        pe_percentile=pe_pct,
        pe_min=pe_min,
        pe_median=pe_med,
        pe_max=pe_max,
        pb_current=pb_cur,
        pb_percentile=pb_pct,
        pb_min=pb_min,
        pb_median=pb_med,
        pb_max=pb_max,
        dates=dates,
        pe_series=pe,
        pb_series=pb,
    )


def _asof_quote(
    q: QuoteData,
    bars: List[Dict[str, Any]],
    vh: Optional[ValuationHistory],
    fins: List[FinancialPeriod],
    currency: str = "CNY",
) -> Tuple[QuoteData, Dict[str, Any]]:
    """用锚点当日的 K 线、财报与估值序列重建行情快照。"""
    currency_cny = (currency or "CNY").upper() == "CNY"
    last = bars[-1]
    prev = bars[-2] if len(bars) >= 2 else None
    price = float(last.get("close") or 0.0)
    prev_close = float(prev.get("close")) if prev and prev.get("close") else None
    change = (price - prev_close) if prev_close else None
    change_pct = (change / prev_close * 100.0) if (change is not None and prev_close) else None

    ttm_eps = _ttm_value(fins, "eps")
    ttm_np = _ttm_value(fins, "net_profit")
    ttm_rev = _ttm_value(fins, "revenue")
    ttm_ocf = _ttm_value(fins, "operating_cashflow")
    ttm_fcf = _ttm_value(fins, "free_cashflow")
    bps = fins[0].bps if fins else None

    # 季报/中报 ROE/ROA 不能直接按年化阈值打分：优先用 TTM 净利润 ÷ 净资产/总资产，否则按报告期年化
    f0 = fins[0] if fins else None
    ttm_roe = f0.roe_pct if f0 else None
    ttm_roa = f0.roa_pct if f0 else None
    if f0 and f0.report_type != "annual":
        if ttm_np is not None and f0.total_equity and f0.total_equity > 0:
            ttm_roe = round(ttm_np / f0.total_equity * 100.0, 2)
        elif f0.roe_pct is not None:
            md = f0.report_date[5:] if len(f0.report_date) >= 10 else ""
            mult = {"03-31": 4.0, "06-30": 2.0, "09-30": 4.0 / 3.0}.get(md, 1.0)
            ttm_roe = round(f0.roe_pct * mult, 2)
        if ttm_np is not None and f0.total_assets and f0.total_assets > 0:
            ttm_roa = round(ttm_np / f0.total_assets * 100.0, 2)
        elif f0.roa_pct is not None:
            md = f0.report_date[5:] if len(f0.report_date) >= 10 else ""
            mult = {"03-31": 4.0, "06-30": 2.0, "09-30": 4.0 / 3.0}.get(md, 1.0)
            ttm_roa = round(f0.roa_pct * mult, 2)

    shares = q.total_shares
    market_cap = price * shares if (shares and price) else None

    # PE：A股优先 baostock 当日序列；无序列时用净利润TTM反算（仅人民币计价标的，
    # 港美股价格与财报币种不一致，反算会引入汇率误差，宁可留空也不给错数）
    if vh and vh.pe_current:
        pe, pe_source = vh.pe_current, "baostock日序列"
    elif currency_cny and market_cap and ttm_np and ttm_np > 0:
        pe, pe_source = market_cap / ttm_np, "净利润TTM反算"
    elif currency_cny and ttm_eps and ttm_eps > 0:
        pe, pe_source = price / ttm_eps, "EPS TTM反算"
    else:
        pe, pe_source = None, "缺失（非人民币标的无估值序列）"

    if vh and vh.pb_current:
        pb, pb_source = vh.pb_current, "baostock日序列"
    elif currency_cny and market_cap and fins and fins[0].total_equity:
        pb, pb_source = market_cap / fins[0].total_equity, "净资产反算"
    elif bps and bps > 0 and currency_cny:
        pb, pb_source = price / bps, "BPS反算"
    else:
        pb, pb_source = None, "缺失（非人民币标的无估值序列）"
    float_mc = None
    if market_cap and q.market_cap and q.float_market_cap:
        float_mc = market_cap * (q.float_market_cap / q.market_cap)

    window = bars[-250:]
    highs = [float(b["high"]) for b in window if b.get("high")]
    lows = [float(b["low"]) for b in window if b.get("low")]

    f0 = fins[0] if fins else None
    new_q = replace(
        q,
        price=price,
        prev_close=prev_close,
        open_price=float(last.get("open")) if last.get("open") else None,
        high=float(last.get("high")) if last.get("high") else None,
        low=float(last.get("low")) if last.get("low") else None,
        change=change,
        change_pct=change_pct,
        volume=float(last.get("volume")) if last.get("volume") else None,
        amount=float(last.get("amount")) if last.get("amount") else None,
        turnover_rate=float(last.get("turnover")) if last.get("turnover") else None,
        market_cap=market_cap,
        float_market_cap=float_mc,
        pe_ttm=round(pe, 2) if pe else None,
        pb=round(pb, 2) if pb else None,
        eps=round(ttm_eps, 4) if ttm_eps else None,
        bps=bps,
        week52_high=max(highs) if highs else None,
        week52_low=min(lows) if lows else None,
        # 以下为当时不可得或不可回溯，统一置空（避免前视）
        forward_pe=None,
        ps_ttm=None,
        peg=None,
        ev_to_ebitda=None,
        dividend_yield_pct=None,
        target_mean_price=None,
        target_high_price=None,
        target_low_price=None,
        analyst_count=None,
        analyst_recommendation="",
        # 财务比率改由当时可见财报的 TTM/年化口径驱动（避免一季报/中报直接按年化线误打低分）
        roe_pct=ttm_roe,
        roa_pct=ttm_roa,
        gross_margin_pct=f0.gross_margin_pct if f0 else None,
        net_margin_pct=f0.net_margin_pct if f0 else None,
        debt_to_asset_pct=f0.debt_to_asset_pct if f0 else None,
        current_ratio=f0.current_ratio if f0 else None,
        quick_ratio=f0.quick_ratio if f0 else None,
        revenue_yoy_pct=f0.revenue_yoy_pct if f0 else None,
        profit_yoy_pct=f0.net_profit_yoy_pct if f0 else None,
        operating_cashflow=ttm_ocf if ttm_ocf is not None else (f0.operating_cashflow if f0 else None),
        free_cashflow=ttm_fcf if ttm_fcf is not None else (f0.free_cashflow if f0 else None),
        total_revenue=ttm_rev if ttm_rev is not None else (f0.revenue if f0 else None),
        net_income=ttm_np if ttm_np is not None else (f0.net_profit if f0 else None),
        quote_time=str(last.get("date") or ""),
    )
    audit = {
        "pe_source": pe_source,
        "pb_source": pb_source,
        "pe_asof": new_q.pe_ttm,
        "pb_asof": new_q.pb,
        "ttm_eps": new_q.eps,
        "eps_note": "TTM反算" if (ttm_eps and f0 and f0.report_type != "annual") else "累计/年报直取",
        "market_cap_yi": round(market_cap / 1e8, 2) if market_cap else None,
        "week52_window_days": len(window),
    }
    return new_q, audit


def slice_bundle(bundle: ResearchBundle, as_of: str) -> Tuple[ResearchBundle, Dict[str, Any]]:
    """把全量数据包切片到 as_of（YYYY-MM-DD），返回 (新数据包, 核验明细)。"""
    d = _parse(as_of)
    if d is None:
        raise ValueError(f"非法锚点日期：{as_of}")
    cut = d.strftime("%Y-%m-%d")

    bars = [r for r in bundle.kline_records if _parse(str(r.get("date"))) and _parse(str(r.get("date"))) <= d]
    if len(bars) < 60:
        raise ValueError(f"锚点 {as_of} 前仅有 {len(bars)} 根 K 线，不足以重建技术面")

    fins = sorted(
        [f for f in bundle.financials if _visible_on(f, d)],
        key=lambda f: f.report_date,
        reverse=True,
    )
    vh = _slice_valuation(bundle.valuation_history, d)
    quote, q_audit = _asof_quote(bundle.quote, bars, vh, fins, currency=bundle.ticker.currency)

    def _keep_date(obj: Any, attr: str) -> bool:
        rd = _parse(getattr(obj, attr, "") or "")
        return rd is not None and rd <= d

    flows = [c for c in bundle.capital_flows if _keep_date(c, "date")]
    news = [n for n in bundle.news if _keep_date(n, "date")]
    announcements = [a for a in bundle.announcements if _keep_date(a, "date")]
    brokers = [b for b in bundle.broker_reports if _keep_date(b, "publish_date")]
    bench = [r for r in bundle.benchmark_records if _parse(str(r.get("date"))) and _parse(str(r.get("date"))) <= d]

    fallback_used = any(not f.notice_date for f in fins) if fins else False
    dropped = list(DROPPED_QUOTE_FIELDS) + ["sentiment_extras(两融/质押/解禁/人气/市场温度)"]

    sliced = replace(
        bundle,
        quote=quote,
        kline_records=bars,
        financials=fins,
        capital_flows=flows,
        valuation_history=vh,
        news=news,
        announcements=announcements,
        broker_reports=brokers,
        benchmark_records=bench,
        sentiment_extras={},
        warnings=list(bundle.warnings) + ["as-of 重建：已剔除当日快照类字段，详见 audit"],
    )

    audit = {
        "as_of": cut,
        "kline_last_date": str(bars[-1].get("date")),
        "kline_days": len(bars),
        "financial_period": fins[0].period if fins else None,
        "financial_report_date": fins[0].report_date if fins else None,
        "financial_notice_date": (fins[0].notice_date or "") if fins else None,
        "financial_count_visible": len(fins),
        "notice_lag_fallback_used": fallback_used,
        "flows_kept": len(flows),
        "broker_reports_kept": len(brokers),
        "announcements_kept": len(announcements),
        "benchmark_days": len(bench),
        "dropped": dropped,
        **q_audit,
    }
    return sliced, audit


def verify_audit(audit: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    """硬校验。

    返回 (violations, warnings)：
    - violations：出现前视（数据越过锚点）—— 结果不可用，必须修代码；
    - warnings：数据缺口（如非人民币标的无估值序列）—— 结果可用但需在报告里声明。
    """
    violations: List[str] = []
    warnings: List[str] = []
    as_of = audit.get("as_of") or ""
    last_bar = str(audit.get("kline_last_date") or "")
    if last_bar and last_bar > as_of:
        violations.append(f"K线越过锚点：{last_bar} > {as_of}")
    nd = str(audit.get("financial_notice_date") or "")
    if nd and nd > as_of:
        violations.append(f"财报公告日越过锚点：{nd} > {as_of}")
    if not audit.get("kline_days"):
        violations.append("无K线数据")
    if not audit.get("pe_asof"):
        warnings.append("PE 缺失")
    if audit.get("notice_lag_fallback_used"):
        warnings.append("财报缺公告日，已按报告期+90天保守滞后")
    return violations, warnings