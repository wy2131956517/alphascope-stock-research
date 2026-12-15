"""组合层：把整个自选池当成一个组合来评估，而不是一只一只地看。

借鉴的开源实践：
    - microsoft/qlib：先把各家价格对齐到同一时间轴，再在矩阵上算统计，避免逐票零散计算导致的日期错位；
    - zvt / QUANTAXIS：把「取数 → 权重 → 评估」拆成独立步骤，某一步缺数据只影响该步，不炸整条链路；
    - PyPortfolioOpt 的口径：年化波动 = 日波动 × √252，夏普用无风险利率 2%，最大回撤取净值相对历史高点的最低跌幅。

本模块只做「事后统计」，不做任何预测：
    输出的是「如果按这个权重持有过去 N 个交易日会怎样」，不是未来收益预期。
    跨市场标的未做汇率调整，因此主组合默认只纳入 A 股，其余市场仅给出覆盖数量说明。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

TRADING_DAYS = 252
RISK_FREE = 0.02
MIN_OBS = 60  # 少于 60 个交易日不纳入组合统计，样本太短算出来的波动与回撤不可信


def _reports_dir(cfg: Any) -> Path:
    return Path(getattr(cfg, "output_dir", Path("reports")))


def load_price_matrix(
    cfg: Any, market: Optional[str] = "A", href_map: Optional[Dict[str, str]] = None
) -> Tuple[pd.DataFrame, Dict[str, Dict[str, Any]]]:
    """从已生成的研报快照里取出日线收盘价，对齐成 (日期 × 标的) 矩阵。

    只读本地文件，不联网：组合统计的口径必须和个股研报同源，否则用户会看到两套价格。
    """
    reports_dir = _reports_dir(cfg)
    series: Dict[str, pd.Series] = {}
    meta: Dict[str, Dict[str, Any]] = {}
    if not reports_dir.exists():
        return pd.DataFrame(), {}

    # 文件名带生成日期（*_YYYYMMDD.json），倒序遍历保证同一标的取到最新一版
    for path in sorted(reports_dir.glob("*.json"), reverse=True):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        ticker = payload.get("ticker") or {}
        symbol = str(ticker.get("symbol") or "")
        if not symbol:
            continue
        if market and str(ticker.get("market") or "") != market:
            continue
        chart = ((payload.get("technical") or {}).get("chart_series")) or {}
        dates = chart.get("dates") or []
        close = chart.get("close") or []
        if len(dates) < MIN_OBS or len(dates) != len(close):
            continue
        try:
            s = pd.Series([float(x) for x in close], index=pd.to_datetime(dates))
        except Exception:
            continue
        s = s[~s.index.duplicated(keep="last")].sort_index()
        # 同一家公司可能有 A+H 两条记录，以 A 股为准，避免重复计权
        if symbol in series:
            continue
        series[symbol] = s
        # 板块名优先取中文行业字段：reports 里的 sector 常是英文分类（Technology 等），
        # 直接上页面会和板块页的中文板块名对不上。
        raw_sector = str(ticker.get("industry") or "")
        if not raw_sector or raw_sector.isascii():
            raw_sector = str(ticker.get("sector") or "") or "未分类"
        # 细分行业（电子·半导体）用于展示，一级行业（电子）用于集中度：
        # 集中度必须按大板块算，否则细分类目一多会把 HHI 低估成「看起来很分散」。
        industry = raw_sector.replace("-", "·")
        sector_name = industry.split("·")[0].strip() or "未分类"
        meta[symbol] = {
            "symbol": symbol,
            "name": str(ticker.get("name") or symbol),
            "market": str(ticker.get("market") or ""),
            "sector_name": sector_name,
            "industry": industry,
            "overall_score": float(payload.get("overall_score") or 0),
            "rating": str(payload.get("rating") or ""),
            "report_href": (href_map or {}).get(symbol) or f"reports/{path.stem}.html",
            "annual_volatility_pct": (payload.get("risk") or {}).get("annual_volatility_pct"),
            "dividend_yield_pct": (payload.get("valuation") or {}).get("dividend_yield_pct"),
            "pe_ttm": (payload.get("valuation") or {}).get("pe_ttm"),
        }

    if not series:
        return pd.DataFrame(), {}
    px = pd.concat(series, axis=1).sort_index()
    # 各标的上市时间与停牌不同，先外连接再按覆盖率裁剪：
    # 逐列短缺口（≤3 个交易日）前向填充，覆盖率不足 85% 的标的剔除，
    # 再剔除同时有效标的不足 80% 的日期，最后 dropna 得到严格对齐的面板。
    px = px.ffill(limit=3)
    col_ok = px.notna().mean() >= 0.85
    px = px.loc[:, col_ok]
    if px.shape[1] < 2:
        return pd.DataFrame(), {}
    row_ok = px.notna().mean(axis=1) >= 0.8
    px = px.loc[row_ok].dropna(how="any")
    if px.shape[0] < MIN_OBS:
        # 交易日不足时退化为更宽松的对齐（允许剩余缺口），保证仍能给出统计
        px = pd.concat(series, axis=1).sort_index().ffill(limit=5).dropna(how="any")
    return px, {k: v for k, v in meta.items() if k in px.columns}


def _returns(px: pd.DataFrame) -> pd.DataFrame:
    return px.pct_change().dropna(how="all")


def _normalize(raw: Dict[str, float]) -> Dict[str, float]:
    total = sum(v for v in raw.values() if v > 0)
    if total <= 0:
        return {k: 1.0 / len(raw) for k in raw} if raw else {}
    return {k: v / total for k, v in raw.items() if v > 0}


def build_weights(px: pd.DataFrame, meta: Dict[str, Dict[str, Any]], scheme: str) -> Dict[str, float]:
    """三种权重：等权 / 评分加权 / 逆波动加权（风险平价的简化版）。"""
    symbols = list(px.columns)
    if scheme == "equal":
        return {s: 1.0 / len(symbols) for s in symbols} if symbols else {}
    if scheme == "score":
        # 评分下限设 10，避免零分股被完全剔除造成权重过度集中
        return _normalize({s: max(float(meta.get(s, {}).get("overall_score") or 0), 10.0) for s in symbols})
    if scheme == "inverse_vol":
        rets = _returns(px)
        vol = rets.std() * (TRADING_DAYS ** 0.5)
        return _normalize({s: 1.0 / float(vol[s]) if vol[s] and vol[s] > 0 else 0.0 for s in symbols})
    raise ValueError(f"未知权重方案: {scheme}")


def _stats(daily: pd.Series, label: str) -> Dict[str, Any]:
    if daily.empty:
        return {"label": label}
    nav = (1 + daily).cumprod()
    years = len(daily) / TRADING_DAYS
    ann_ret = float(nav.iloc[-1] ** (1 / years) - 1) if years > 0 else 0.0
    vol = float(daily.std() * (TRADING_DAYS ** 0.5))
    mdd = float((nav / nav.cummax() - 1).min())
    return {
        "label": label,
        "total_return_pct": round(float(nav.iloc[-1] - 1) * 100, 2),
        "ann_return_pct": round(ann_ret * 100, 2),
        "ann_vol_pct": round(vol * 100, 2),
        "sharpe": round((ann_ret - RISK_FREE) / vol, 2) if vol else None,
        "max_drawdown_pct": round(mdd * 100, 2),
        "calmar": round(ann_ret / abs(mdd), 2) if mdd else None,
        "win_rate_pct": round(float((daily > 0).mean()) * 100, 1),
        "days": int(len(daily)),
        "nav": [round(float(x), 4) for x in nav.tolist()],
    }


def _sector_concentration(weights: Dict[str, float], meta: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    by_sector: Dict[str, float] = {}
    for sym, w in weights.items():
        sid = str(meta.get(sym, {}).get("sector_name") or "未分类")
        by_sector[sid] = by_sector.get(sid, 0.0) + w
    hhi = sum(v * v for v in by_sector.values())
    ordered = sorted(by_sector.items(), key=lambda kv: -kv[1])
    # 有效分散度：1/HHI，可理解为「等效独立板块数」
    return {
        "items": [{"name": k, "weight_pct": round(v * 100, 2)} for k, v in ordered],
        "hhi": round(hhi, 4),
        "effective_sectors": round(1 / hhi, 2) if hhi else None,
    }


def _top_correlations(rets: pd.DataFrame, k: int = 12) -> List[Dict[str, Any]]:
    if rets.shape[1] < 2:
        return []
    corr = rets.corr()
    pairs: List[Tuple[str, str, float]] = []
    cols = list(corr.columns)
    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            val = corr.iloc[i, j]
            if pd.notna(val):
                pairs.append((cols[i], cols[j], float(val)))
    pairs.sort(key=lambda x: -x[2])
    return [{"a": a, "b": b, "corr": round(c, 2)} for a, b, c in pairs[:k]]


def _attribution(
    weights: Dict[str, float],
    meta: Dict[str, Dict[str, Any]],
    rets_total: pd.Series,
    label: str,
) -> Dict[str, Any]:
    """Brinson 归因：组合相对「池内等权」的差异，拆成板块配置、板块内选股、交互项。

    参照基准刻意选池内等权而不是指数——因为拿不到指数成分股的权重，硬凑会得到假的分解。
    用同一批股票的等权做参照，能干净回答一个问题：评分加权（或逆波动）超配了哪些板块、
    这些板块本身涨跌如何、板块内部又选对了没有。
    恒等式：Σ[(wp-wb)·rb] + Σ[wb·(rp-rb)] + Σ[(wp-wb)(rp-rb)] = 组合收益 − 等权收益
    """
    if not weights or rets_total.empty:
        return {}
    total_w = sum(weights.values()) or 1.0
    syms = [s for s in weights if s in rets_total.index]
    if len(syms) < 2:
        return {}
    n = len(syms)
    buckets: Dict[str, Dict[str, float]] = {}
    for sym in syms:
        sector = str(meta.get(sym, {}).get("sector_name") or "未分类")
        r = float(rets_total.get(sym, 0.0)) / 100.0
        wp = weights[sym] / total_w
        b = buckets.setdefault(sector, {"wp": 0.0, "wb": 0.0, "rp_num": 0.0, "rb_num": 0.0, "cnt": 0})
        b["wp"] += wp
        b["wb"] += 1.0 / n
        b["rp_num"] += wp * r
        b["rb_num"] += (1.0 / n) * r
        b["cnt"] += 1

    rows = []
    alloc_total = sel_total = inter_total = 0.0
    for sector, b in buckets.items():
        wp, wb = b["wp"], b["wb"]
        rp = b["rp_num"] / wp if wp > 0 else 0.0
        rb = b["rb_num"] / wb if wb > 0 else 0.0
        alloc = (wp - wb) * rb
        sel = wb * (rp - rb)
        inter = (wp - wb) * (rp - rb)
        alloc_total += alloc
        sel_total += sel
        inter_total += inter
        rows.append(
            {
                "sector": sector,
                "portfolio_weight_pct": round(wp * 100, 2),
                "bench_weight_pct": round(wb * 100, 2),
                "weight_gap_pct": round((wp - wb) * 100, 2),
                "sector_return_pct": round(rp * 100, 2),
                "bench_sector_return_pct": round(rb * 100, 2),
                "allocation_pct": round(alloc * 100, 3),
                "selection_pct": round(sel * 100, 3),
                "interaction_pct": round(inter * 100, 3),
                "total_pct": round((alloc + sel + inter) * 100, 3),
                "symbol_count": int(b["cnt"]),
            }
        )
    rows.sort(key=lambda r: -abs(r["total_pct"]))
    port_ret = sum(weights[s] / total_w * float(rets_total.get(s, 0.0)) for s in syms) / 100
    bench_ret = sum(float(rets_total.get(s, 0.0)) / 100 for s in syms) / n
    return {
        "label": label,
        "scheme": None,
        "portfolio_return_pct": round(port_ret * 100, 2),
        "benchmark_return_pct": round(bench_ret * 100, 2),
        "active_return_pct": round((port_ret - bench_ret) * 100, 3),
        "allocation_pct": round(alloc_total * 100, 3),
        "selection_pct": round(sel_total * 100, 3),
        "interaction_pct": round(inter_total * 100, 3),
        "decomposition_check_pct": round((alloc_total + sel_total + inter_total) * 100, 3),
        "sectors": rows,
    }


def build_portfolio(
    cfg: Any, market: Optional[str] = "A", href_map: Optional[Dict[str, str]] = None
) -> Dict[str, Any]:
    """一次算完，返回可直接渲染的结构；任何一步失败都降级为空结果而不是抛错。"""
    px, meta = load_price_matrix(cfg, market=market, href_map=href_map)
    if px.empty or px.shape[1] < 2:
        return {"ok": False, "reason": "可用于组合统计的标的不足（需要至少 2 只、每只 60 个交易日以上）"}

    rets = _returns(px)
    schemes = [("equal", "等权"), ("score", "评分加权"), ("inverse_vol", "逆波动加权")]
    results = []
    weight_tables: Dict[str, Dict[str, float]] = {}
    daily_map: Dict[str, pd.Series] = {}
    for key, label in schemes:
        w = build_weights(px, meta, key)
        weight_tables[key] = w
        daily = rets.mul(pd.Series(w), axis=1).sum(axis=1)
        daily_map[key] = daily
        stat = _stats(daily, label)
        stat["scheme"] = key
        results.append(stat)

    main_w = weight_tables["score"]
    holdings = []
    rets_total = (px.iloc[-1] / px.iloc[0] - 1) * 100
    for sym, w in sorted(main_w.items(), key=lambda kv: -kv[1])[:20]:
        m = meta.get(sym, {})
        holdings.append(
            {
                "symbol": sym,
                "name": m.get("name"),
                "sector_name": m.get("industry") or m.get("sector_name"),
                "weight_pct": round(w * 100, 2),
                "score": m.get("overall_score"),
                "rating": m.get("rating"),
                "period_return_pct": round(float(rets_total.get(sym, 0)), 2),
                "annual_vol_pct": m.get("annual_volatility_pct"),
                "dividend_yield_pct": m.get("dividend_yield_pct"),
                "report_href": m.get("report_href"),
            }
        )

    # 指数基准：此前 benchmark_records 一直为空，组合只能跟自己比，谈不上超额与 beta
    benchmark_records: List[Dict[str, Any]] = []
    benchmark_note = "未取到指数数据，本页只做池内比较。"
    try:
        from .providers.index_bridge import (
            BENCHMARK_LABELS,
            DEFAULT_BENCHMARK,
            benchmark_series,
            benchmark_stats,
            fetch_index_close,
        )

        # 单一大盘不够：池子偏防御还是偏成长，换个指数结论就变，所以一次给三个
        for code in ("sh000300", "sh000905", "sz399006"):
            idx_close = fetch_index_close(cfg, code)
            if idx_close.empty:
                continue
            bench_ret = idx_close.pct_change().dropna()
            stats = benchmark_stats(daily_map["equal"], bench_ret, risk_free=RISK_FREE, trading_days=TRADING_DAYS)
            if not stats or stats.get("error"):
                continue
            record = {
                "code": code,
                "name": BENCHMARK_LABELS.get(code, code),
                "scheme": "equal",
                **stats,
            }
            if code == DEFAULT_BENCHMARK:
                series = benchmark_series(daily_map["equal"], idx_close, trading_days=TRADING_DAYS)
                if series:
                    record["dates"] = series["dates"]
                    record["portfolio_nav"] = series["portfolio"]
                    record["benchmark_nav"] = series["benchmark"]
            benchmark_records.append(record)
        if benchmark_records:
            benchmark_note = (
                "基准为指数收盘价（价格指数，不含分红），与等权方案按重叠交易日对齐；"
                "alpha 为年化口径，未做风格因子归因。三个指数的差别本身就是信息："
                "同期哪个风格占优，会让「超额」的符号反过来。"
            )
    except Exception as exc:  # 基准缺失不得阻断组合页
        benchmark_note = f"指数基准计算失败：{type(exc).__name__}: {exc}"

    # 归因：把「相对池内等权」的差异拆成板块配置与板块内选股
    attribution: List[Dict[str, Any]] = []
    for key, label in (("score", "评分加权"), ("inverse_vol", "逆波动加权")):
        try:
            item = _attribution(weight_tables[key], meta, rets_total, label)
            if item:
                item["scheme"] = key
                attribution.append(item)
        except Exception:
            continue

    return {
        "ok": True,
        "market": market,
        "symbol_count": int(px.shape[1]),
        "days": int(px.shape[0]),
        "start": str(px.index[0].date()),
        "end": str(px.index[-1].date()),
        "schemes": results,
        "holdings": holdings,
        "benchmark_records": benchmark_records,
        "benchmark_note": benchmark_note,
        "attribution": attribution,
        "sector_concentration": _sector_concentration(main_w, meta),
        "top_correlations": _top_correlations(rets),
        "rebalance_note": "权重按生成日的评分与波动计算，之后不再调整；真实组合需要定期再平衡，这里衡量的是分散效果而非择时能力。",
    }