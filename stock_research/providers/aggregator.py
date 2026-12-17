"""多源金融数据聚合器（自动主备降级 + 本地缓存 + 接口健康检查）。"""

from __future__ import annotations

import dataclasses
import json
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, TypeVar

from ..config import AppConfig
from ..models import (
    BrokerReport,
    CapitalFlowItem,
    FinancialPeriod,
    NewsItem,
    QuoteData,
    ResearchBundle,
    ResolvedTicker,
    ValuationHistory,
)
from .baostock_provider import BaostockProvider
from .eastmoney import EastmoneyProvider
from .optional_apis import fetch_finnhub_news
from .resolver import TickerResolver
from .tencent import TencentProvider
from .valuation_bridge import fetch_valuation_history_baidu
from .yahoo import YahooProvider


T = TypeVar("T")


def _run_parallel_timed(tasks: Dict[str, Callable[[], Any]], timeout: float) -> Dict[str, Any]:
    """用守护线程并行执行多源拉取，单个慢源超时后立刻降级返回，永不阻塞主流程。"""
    results: Dict[str, Any] = {k: None for k in tasks}
    threads: Dict[str, threading.Thread] = {}

    def _worker(key: str, fn: Callable[[], Any]) -> None:
        try:
            results[key] = fn()
        except Exception:
            results[key] = None

    for k, fn in tasks.items():
        th = threading.Thread(target=_worker, args=(k, fn), daemon=True)
        th.start()
        threads[k] = th

    deadline = time.time() + timeout
    for th in threads.values():
        rem = max(0.05, deadline - time.time())
        th.join(timeout=rem)

    return results


def _merge_quote(primary: Optional[QuoteData], secondary: Optional[QuoteData]) -> Optional[QuoteData]:
    """合并主源与补充源行情字段：主源优先，缺失字段由补充源自动补齐。"""
    if primary is None:
        return secondary
    if secondary is None:
        return primary
    merged = dataclasses.replace(primary)
    for f in dataclasses.fields(QuoteData):
        name = f.name
        if name in ("source", "quote_time"):
            continue
        cur = getattr(merged, name)
        alt = getattr(secondary, name)
        if (cur is None or cur == "") and (alt is not None and alt != ""):
            setattr(merged, name, alt)
    merged.source = f"{primary.source}+{secondary.source}"
    return merged


class DataAggregator:
    """统一编排跨市场数据源，屏蔽底层差异与网络抖动。"""

    def __init__(self, cfg: AppConfig) -> None:
        self.cfg = cfg
        self.resolver = TickerResolver(timeout=cfg.timeout)
        self.eastmoney = EastmoneyProvider(timeout=cfg.timeout)
        self.tencent = TencentProvider(timeout=cfg.timeout)
        self.yahoo = YahooProvider(timeout=cfg.timeout)
        self.baostock = BaostockProvider()
        self._bench_cache: Dict[str, tuple[str, List[Dict[str, Any]]]] = {}
        self._breadth_cache: Optional[Dict[str, Any]] = None
        self._sector_cache: Optional[Dict[str, Any]] = None

    def _get_market_breadth(self) -> Dict[str, Any]:
        if self._breadth_cache is None:
            self._breadth_cache = self.eastmoney.fetch_market_breadth_a()
        return self._breadth_cache

    def _get_sector_rotation(self) -> Dict[str, Any]:
        if self._sector_cache is None:
            self._sector_cache = self.eastmoney.fetch_sector_rotation_a()
        return self._sector_cache

    def _get_benchmark(self, market: str) -> tuple[str, List[Dict[str, Any]]]:
        key = market.upper()
        if key not in self._bench_cache:
            self._bench_cache[key] = self.eastmoney.fetch_benchmark_kline(key, limit=270)
        return self._bench_cache[key]

    def _cache_path(self, ticker: ResolvedTicker) -> Path:
        safe = f"{ticker.market}_{ticker.symbol}".replace("/", "_").replace(".", "_")
        return self.cfg.cache_dir / f"{safe}.json"

    def _load_cache(self, ticker: ResolvedTicker) -> Optional[ResearchBundle]:
        path = self._cache_path(ticker)
        if not path.exists():
            return None
        if time.time() - path.stat().st_mtime > self.cfg.cache_ttl_seconds:
            return None
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            return self._bundle_from_dict(raw)
        except Exception:
            return None

    def _save_cache(self, bundle: ResearchBundle) -> None:
        path = self._cache_path(bundle.ticker)
        try:
            path.write_text(
                json.dumps(dataclasses.asdict(bundle), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    @staticmethod
    def _bundle_from_dict(d: Dict[str, Any]) -> ResearchBundle:
        vh = ValuationHistory(**d["valuation_history"]) if d.get("valuation_history") else None
        return ResearchBundle(
            ticker=ResolvedTicker(**d["ticker"]),
            fetched_at=d["fetched_at"],
            quote=QuoteData(**d["quote"]),
            kline_records=d.get("kline_records") or [],
            financials=[FinancialPeriod(**x) for x in (d.get("financials") or [])],
            capital_flows=[CapitalFlowItem(**x) for x in (d.get("capital_flows") or [])],
            valuation_history=vh,
            news=[NewsItem(**x) for x in (d.get("news") or [])],
            announcements=[NewsItem(**x) for x in (d.get("announcements") or [])],
            broker_reports=[BrokerReport(**x) for x in (d.get("broker_reports") or [])],
            benchmark_name=d.get("benchmark_name") or "",
            benchmark_records=d.get("benchmark_records") or [],
            sentiment_extras=d.get("sentiment_extras") or {},
            sources_used=d.get("sources_used") or {},
            warnings=d.get("warnings") or [],
        )

    def fetch_bundle(self, query: str, use_cache: bool = True) -> ResearchBundle:
        """执行完整多源数据采集与聚合。"""
        ticker = self.resolver.resolve(query)
        return self.fetch_bundle_for_ticker(ticker, use_cache=use_cache)

    def fetch_bundle_for_ticker(self, ticker: ResolvedTicker, use_cache: bool = True) -> ResearchBundle:
        """基于已解析的 ResolvedTicker 执行完整多源数据采集与聚合。"""
        if use_cache:
            cached = self._load_cache(ticker)
            if cached is not None:
                # 即使命中缓存，仍按最新口径规则校准一次 F10 优先级
                self._backfill_quote_from_financials(cached.quote, cached.financials, cached.ticker.market)
                cached.sources_used["cache"] = "hit"
                return cached

        history_days = int(self.cfg.get("providers.history_days", 380))
        val_years = int(self.cfg.get("providers.valuation_history_years", 3))
        sources: Dict[str, str] = {}
        warnings: List[str] = []

        if ticker.market == "A":
            bundle = self._fetch_a_share(ticker, history_days, val_years, sources, warnings)
        else:
            bundle = self._fetch_global(ticker, history_days, sources, warnings)

        # 用最近一期财报补全 QuoteData 中可能缺失的财务指标（A股优先以东方财富官方F10口径为准）
        self._backfill_quote_from_financials(bundle.quote, bundle.financials, bundle.ticker.market)
        # 用 K 线补全 52 周高低点
        self._backfill_52w_from_kline(bundle.quote, bundle.kline_records)

        self._save_cache(bundle)
        return bundle

    def _fetch_a_share(
        self,
        ticker: ResolvedTicker,
        history_days: int,
        val_years: int,
        sources: Dict[str, str],
        warnings: List[str],
    ) -> ResearchBundle:
        res = _run_parallel_timed(
            {
                "em_quote": lambda: self.eastmoney.fetch_quote(ticker),
                "em_kline": lambda: self.eastmoney.fetch_kline(ticker, history_days),
                "em_fin": lambda: self.eastmoney.fetch_financials_a(ticker, 12),
                "em_flow": lambda: self.eastmoney.fetch_capital_flow_a(ticker, 20),
                "em_ann": lambda: self.eastmoney.fetch_announcements_a(ticker, 8),
                "em_rep": lambda: self.eastmoney.fetch_broker_reports_a(ticker, 10),
                "em_eq": lambda: self.eastmoney.fetch_equity_structure_a(ticker),
                "em_sent": lambda: self.eastmoney.fetch_sentiment_signals_a(ticker),
                "breadth": lambda: self._get_market_breadth(),
                "sector_rot": lambda: self._get_sector_rotation(),
                "bench": lambda: self._get_benchmark("A"),
                "yf": lambda: self.yahoo.fetch_all(ticker, False, False),
                "bs": lambda: self.baostock.fetch_valuation_history(ticker, years=val_years, timeout=15.0),
            },
            timeout=max(self.cfg.timeout + 6, 18),
        )

        em_quote = res["em_quote"]
        kline = res["em_kline"] or []
        financials = res["em_fin"] or []
        flows = res["em_flow"] or []
        announcements = res["em_ann"] or []
        broker_reports = res["em_rep"] or []
        eq_struct = res["em_eq"] or {}
        sent_extras = dict(res["em_sent"] or {})
        breadth = res["breadth"] or {}
        if breadth:
            sent_extras["market_breadth"] = breadth
        sector_rot = res["sector_rot"] or {}
        if sector_rot:
            sent_extras["sector_rotation"] = sector_rot
        bench_name, bench_recs = res["bench"] or ("沪深300", [])
        yf_res = res["yf"] or {}
        val_hist = res["bs"]
        if val_hist is None:
            # Baostock 缺序列（超时/停服）时用百度股市通兜底
            try:
                val_hist = fetch_valuation_history_baidu(ticker, self.cfg, years=val_years)
            except Exception:
                val_hist = None

        # 行情降级与融合（东财主源 -> 腾讯备用 -> Yahoo补充机构预期与FCF）
        quote = em_quote
        if quote is not None:
            sources["quote"] = "东方财富"
        else:
            quote = self.tencent.fetch_quote(ticker)
            if quote is not None:
                sources["quote"] = "腾讯财经(备用)"
            else:
                warnings.append("东方财富与腾讯行情接口均未响应，已降级至 Yahoo Finance")

        if yf_res.get("quote") is not None:
            quote = _merge_quote(quote, yf_res["quote"])
            sources["quote"] = (sources.get("quote", "") + " + Yahoo补充").strip(" +")

        if quote is None:
            raise RuntimeError(f"无法获取标的 {ticker.symbol} 的实时行情，请检查网络或代码。")

        # 注入精准 A/H 股本结构（支撑 A+H 加权真实市值2核算）
        if eq_struct.get("total_shares"):
            quote.total_shares = eq_struct["total_shares"]
        if eq_struct.get("a_shares"):
            quote.a_shares = eq_struct["a_shares"]
        if eq_struct.get("h_shares"):
            quote.h_shares = eq_struct["h_shares"]

        # K线降级（东财 -> 腾讯 -> Yahoo）
        if kline:
            sources["kline"] = f"东方财富({len(kline)}日)"
        else:
            kline = self.tencent.fetch_kline(ticker, history_days)
            if kline:
                sources["kline"] = f"腾讯财经({len(kline)}日)"
            else:
                yf_k = self.yahoo.fetch_all(ticker, need_kline=True, need_financials=False)
                kline = yf_k.get("kline") or []
                sources["kline"] = f"Yahoo({len(kline)}日)" if kline else "无"

        if financials:
            sources["financials"] = f"东方财富F10({len(financials)}期)"
        else:
            yf_f = self.yahoo.fetch_all(ticker, need_kline=False, need_financials=True)
            financials = yf_f.get("financials") or []
            sources["financials"] = f"Yahoo({len(financials)}期)" if financials else "无"

        if flows:
            sources["capital_flow"] = f"东方财富主力资金({len(flows)}日)"
        if broker_reports:
            sources["broker_reports"] = f"东方财富券商研报({len(broker_reports)}篇)"

        if val_hist:
            _src_tag = "Baostock" if res["bs"] is not None else "百度股市通(兜底)"
            sources["valuation_history"] = f"{_src_tag}({val_hist.years}年/{val_hist.sample_days}日)"
        else:
            warnings.append("未能拉取 Baostock 多年历史PE/PB序列（超时或暂不可用），已自动使用多模型交叉估值。")

        # 注入官方申万中文行业（确保周期股判定与展示100%准确）
        if sent_extras.get("sw_sector_1"):
            sw1 = sent_extras["sw_sector_1"]
            sw2 = sent_extras.get("sw_sector_2") or ""
            sw_full = f"{sw1}·{sw2}" if (sw2 and sw2 != sw1) else sw1
            ticker.industry = sw_full
            quote.industry = sw_full
        if sent_extras:
            tags = [k for k in ("pledge_ratio_pct", "margin_balance_yi", "hot_rank", "unlock_90d_count", "insider_180d_net_pct") if k in sent_extras]
            if tags:
                sources["sentiment_events"] = f"东财情绪/事件({len(tags)}项)"

        news = yf_res.get("news") or []
        return ResearchBundle(
            ticker=ticker,
            fetched_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            quote=quote,
            kline_records=kline,
            financials=financials,
            capital_flows=flows,
            valuation_history=val_hist,
            news=news,
            announcements=announcements,
            broker_reports=broker_reports,
            benchmark_name=bench_name,
            benchmark_records=bench_recs,
            sentiment_extras=sent_extras,
            sources_used=sources,
            warnings=warnings,
        )

    def _fetch_global(
        self,
        ticker: ResolvedTicker,
        history_days: int,
        sources: Dict[str, str],
        warnings: List[str],
    ) -> ResearchBundle:
        res = _run_parallel_timed(
            {
                "yf": lambda: self.yahoo.fetch_all(ticker, True, True),
                "em_q": lambda: self.eastmoney.fetch_quote(ticker),
                "em_k": lambda: self.eastmoney.fetch_kline(ticker, history_days),
                "em_fin": lambda: self.eastmoney.fetch_financials_global(ticker, 8),
                "tx_q": lambda: self.tencent.fetch_quote(ticker),
                "tx_k": lambda: self.tencent.fetch_kline(ticker, history_days),
                "bench": lambda: self._get_benchmark(ticker.market),
                "fh": lambda: fetch_finnhub_news(self.cfg, ticker, 6),
                # 港/美股的 PE/PB 三年历史分位（原来只有 A 股有，港美为空）
                "valh": lambda: fetch_valuation_history_baidu(ticker, self.cfg, years=3),
            },
            timeout=max(self.cfg.timeout + 6, 18),
        )
        yf_res = res["yf"] or {}
        em_q = res["em_q"]
        em_k = res["em_k"] or []
        em_fin_list, em_fin_ex = res["em_fin"] if isinstance(res.get("em_fin"), tuple) else ([], {})
        bench_name, bench_recs = res["bench"] or ("", [])
        fh_news = res["fh"] or []
        val_hist = res.get("valh")
        if val_hist:
            sources["valuation_history"] = f"百度股市通({val_hist.years}年/{val_hist.sample_days}日)"

        # 港/美股行情：腾讯实时价为主（盘中更新最快），Yahoo 补全估值/财报/52周高低等深度字段；
        # 腾讯缺失时再退回 Yahoo -> 东方财富，避免 Yahoo info 偶发延迟导致价格不新鲜。
        yf_q: Optional[QuoteData] = yf_res.get("quote")
        tx_q: Optional[QuoteData] = res.get("tx_q")
        if tx_q is not None:
            quote = _merge_quote(tx_q, yf_q if yf_q is not None else em_q)
            parts = ["腾讯财经(实时)"]
            if yf_q is not None:
                parts.append("Yahoo Finance")
            elif em_q is not None:
                parts.append("东方财富")
            sources["quote"] = " + ".join(parts)
        elif yf_q is not None:
            quote = _merge_quote(yf_q, em_q)
            sources["quote"] = "Yahoo Finance" + (" + 东方财富" if em_q else "")
        elif em_q is not None:
            quote = em_q
            sources["quote"] = "东方财富(备用)"
        else:
            quote = self.tencent.fetch_quote(ticker)
            if quote is None:
                raise RuntimeError(f"无法获取标的 {ticker.symbol} 的实时行情。")
            sources["quote"] = "腾讯财经(备用)"

        # 用东财港/美股 F10 回填缺失的估值、股息、股本、现金流与中文行业
        if em_fin_ex:
            for attr in ("pe_ttm", "pb", "dividend_yield_pct", "eps", "bps", "h_shares", "total_shares", "market_cap", "operating_cashflow", "free_cashflow", "total_revenue", "net_income"):
                if getattr(quote, attr, None) is None and em_fin_ex.get(attr) is not None:
                    setattr(quote, attr, em_fin_ex[attr])
            if em_fin_ex.get("industry"):
                ind_cn = em_fin_ex["industry"]
                if not ticker.industry or not any("\u4e00" <= ch <= "\u9fff" for ch in ticker.industry):
                    ticker.industry = ind_cn
                    quote.industry = ind_cn

        # K线：Yahoo / 东方财富 / 腾讯三源按「最新交易日优先、历史更长其次」择优，
        # 不再只看长度（Yahoo 美股日线常比腾讯/东财晚 1–2 个交易日，曾导致技术面停在旧日期）。
        kline_candidates: List[tuple[List[Dict[str, Any]], str]] = []
        for kline_src, kline_label in (
            (yf_res.get("kline") or [], "Yahoo Finance"),
            (em_k or [], "东方财富"),
            (res.get("tx_k") or [], "腾讯财经"),
        ):
            if len(kline_src) >= 5:
                kline_candidates.append((kline_src, kline_label))
        usable = [c for c in kline_candidates if len(c[0]) >= 30] or kline_candidates
        if usable:
            _best_i, (kline, kline_label) = max(
                enumerate(usable),
                key=lambda iv: (str(iv[1][0][-1].get("date") or ""), len(iv[1][0]), -iv[0]),
            )
            sources["kline"] = f"{kline_label}({len(kline)}日)"
        else:
            kline = []
            sources["kline"] = "无"
            warnings.append("港/美股 K 线全源为空（Yahoo/东财/腾讯均未取到），技术面与短期评分将不可用。")

        financials = yf_res.get("financials") or []
        if financials:
            sources["financials"] = f"Yahoo Finance({len(financials)}年报)"
        elif em_fin_list:
            financials = em_fin_list
            sources["financials"] = f"东方财富F10({len(financials)}期)"
        else:
            sources["financials"] = "无"

        news = (yf_res.get("news") or []) + fh_news
        if fh_news:
            sources["news_extra"] = f"Finnhub({len(fh_news)}条)"

        return ResearchBundle(
            ticker=ticker,
            fetched_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            quote=quote,
            kline_records=kline,
            financials=financials,
            capital_flows=[],
            valuation_history=val_hist,
            news=news[:12],
            announcements=[],
            broker_reports=[],
            benchmark_name=bench_name,
            benchmark_records=bench_recs,
            sources_used=sources,
            warnings=warnings,
        )

    @staticmethod
    def _backfill_quote_from_financials(
        quote: QuoteData, financials: List[FinancialPeriod], market: str = "A"
    ) -> None:
        if not financials:
            return
        latest = financials[0]
        # 优先寻找最近一期年报计算完整年度 EPS/现金流
        annual = next((p for p in financials if p.report_type == "annual"), latest)

        # A股强约束：以证监会官方报告口径（东方财富 F10 累计季报/年报）覆盖 Yahoo 单季错配字段
        if market == "A":
            if latest.revenue_yoy_pct is not None:
                quote.revenue_yoy_pct = latest.revenue_yoy_pct
            if latest.net_profit_yoy_pct is not None:
                quote.profit_yoy_pct = latest.net_profit_yoy_pct
            if latest.gross_margin_pct is not None:
                quote.gross_margin_pct = latest.gross_margin_pct
            elif quote.gross_margin_pct == 0.0:
                quote.gross_margin_pct = None
            if latest.net_margin_pct is not None:
                quote.net_margin_pct = latest.net_margin_pct
            if latest.debt_to_asset_pct is not None:
                quote.debt_to_asset_pct = latest.debt_to_asset_pct
            if latest.current_ratio is not None:
                quote.current_ratio = latest.current_ratio
            if latest.quick_ratio is not None:
                quote.quick_ratio = latest.quick_ratio

        if quote.eps is None and annual.eps is not None:
            quote.eps = annual.eps
        if quote.bps is None and latest.bps is not None:
            quote.bps = latest.bps
        if quote.roe_pct is None and latest.roe_pct is not None:
            quote.roe_pct = latest.roe_pct
        if quote.roa_pct is None and latest.roa_pct is not None:
            quote.roa_pct = latest.roa_pct
        if quote.gross_margin_pct is None and latest.gross_margin_pct is not None:
            quote.gross_margin_pct = latest.gross_margin_pct
        if quote.net_margin_pct is None and latest.net_margin_pct is not None:
            quote.net_margin_pct = latest.net_margin_pct
        if quote.debt_to_asset_pct is None and latest.debt_to_asset_pct is not None:
            quote.debt_to_asset_pct = latest.debt_to_asset_pct
        if quote.current_ratio is None and latest.current_ratio is not None:
            quote.current_ratio = latest.current_ratio
        if quote.quick_ratio is None and latest.quick_ratio is not None:
            quote.quick_ratio = latest.quick_ratio
        if quote.revenue_yoy_pct is None and latest.revenue_yoy_pct is not None:
            quote.revenue_yoy_pct = latest.revenue_yoy_pct
        if quote.profit_yoy_pct is None and latest.net_profit_yoy_pct is not None:
            quote.profit_yoy_pct = latest.net_profit_yoy_pct
        if quote.operating_cashflow is None and annual.operating_cashflow is not None:
            quote.operating_cashflow = annual.operating_cashflow
        if quote.free_cashflow is None and annual.free_cashflow is not None:
            quote.free_cashflow = annual.free_cashflow
        if quote.net_income is None and annual.net_profit is not None:
            quote.net_income = annual.net_profit
        if quote.total_revenue is None and annual.revenue is not None:
            quote.total_revenue = annual.revenue

        # 若核心估值乘数缺失但市值/净利润/营收完备，自动用确定性公式补算（防范行情源缺失）
        if quote.eps is None and quote.net_income and quote.total_shares and quote.total_shares > 0:
            quote.eps = quote.net_income / quote.total_shares
        if quote.pe_ttm is None and quote.market_cap and quote.net_income and quote.net_income > 0:
            calc_pe = quote.market_cap / quote.net_income
            if 1.0 <= calc_pe <= 300.0:
                quote.pe_ttm = calc_pe
        if quote.ps_ttm is None and quote.market_cap and quote.total_revenue and quote.total_revenue > 0:
            calc_ps = quote.market_cap / quote.total_revenue
            if 0.05 <= calc_ps <= 150.0:
                quote.ps_ttm = calc_ps
        # 若财报完整年度 FCF 显著更贴近年度经营现金流（修复 Yahoo info 偶发单季 FCF 偏小问题）
        if annual.free_cashflow and annual.free_cashflow > 0:
            if quote.free_cashflow is None or (
                annual.operating_cashflow
                and quote.free_cashflow < annual.operating_cashflow * 0.35
                and annual.free_cashflow > quote.free_cashflow * 1.4
            ):
                quote.free_cashflow = annual.free_cashflow

    @staticmethod
    def _backfill_52w_from_kline(quote: QuoteData, kline: List[Dict[str, Any]]) -> None:
        if not kline:
            return
        recent = kline[-252:]
        highs = [r["high"] for r in recent if r.get("high")]
        lows = [r["low"] for r in recent if r.get("low")]
        if highs and quote.week52_high is None:
            quote.week52_high = max(highs)
        if lows and quote.week52_low is None:
            quote.week52_low = min(lows)

    def check_health(self) -> List[Dict[str, Any]]:
        """检测所有内置与可选接口的连通性状态。"""
        checks = []

        # 1. 东方财富
        t0 = time.time()
        tk_a = self.resolver.resolve("600519")
        q_em = self.eastmoney.fetch_quote(tk_a)
        checks.append({
            "name": "东方财富 (Eastmoney)",
            "scope": "A/HK/US 行情、K线、F10财报、主力资金、券商研报",
            "status": "OK" if q_em else "FAIL",
            "latency_ms": int((time.time() - t0) * 1000),
            "key_required": "免密钥",
        })

        # 2. 腾讯财经
        t0 = time.time()
        q_tx = self.tencent.fetch_quote(tk_a)
        checks.append({
            "name": "腾讯财经 (Tencent)",
            "scope": "跨市场名称检索 + 备用行情与前复权K线",
            "status": "OK" if q_tx else "FAIL",
            "latency_ms": int((time.time() - t0) * 1000),
            "key_required": "免密钥",
        })

        # 3. Yahoo Finance
        t0 = time.time()
        tk_us = self.resolver.resolve("AAPL")
        yf_res = self.yahoo.fetch_all(tk_us, need_kline=False, need_financials=False)
        checks.append({
            "name": "Yahoo Finance (yfinance)",
            "scope": "美股/港股深度财报、机构目标价、FCF、国际新闻",
            "status": "OK" if yf_res.get("quote") else "FAIL",
            "latency_ms": int((time.time() - t0) * 1000),
            "key_required": "免密钥",
        })

        # 4. Baostock
        t0 = time.time()
        vh = self.baostock.fetch_valuation_history(tk_a, years=1)
        checks.append({
            "name": "Baostock 证券宝",
            "scope": "A股多年日度 PE/PB 历史分位点",
            "status": "OK" if vh else "FAIL",
            "latency_ms": int((time.time() - t0) * 1000),
            "key_required": "免密钥",
        })

        # 5. 可选扩展接口状态
        checks.append({
            "name": "Finnhub (可选扩展)",
            "scope": "美股补充新闻与市场情绪",
            "status": "CONFIGURED" if self.cfg.finnhub_api_key else "NOT_SET",
            "latency_ms": 0,
            "key_required": "FINNHUB_API_KEY",
        })
        checks.append({
            "name": "OpenAI兼容LLM (可选扩展)",
            "scope": "投委会深度文字点评 (--ai)",
            "status": "CONFIGURED" if self.cfg.llm_api_key else "NOT_SET",
            "latency_ms": 0,
            "key_required": "LLM_API_KEY",
        })
        return checks
