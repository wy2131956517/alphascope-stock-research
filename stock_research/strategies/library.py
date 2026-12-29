"""策略库：把开源项目里被反复验证过的选股思路落成可执行的规则。

分两类，这是本模块最重要的设计取舍：

    price 类（可以真回测）
        只用价格与成交量算因子，每期用「截至当期」的数据重算，不存在前视偏差。
        动量、反转、低波动、突破、双均线偏离都属于这一类。

    signal 类（只出当前信号，不做历史回测）
        依赖财务快照（ROE、PE、F 分数、股息率）或事件（龙虎榜）。我们没有历史财务快照，
        拿今天的 ROE 去回测过去半年等于偷看答案（前视偏差），所以只输出当前命中清单，
        并在页面上写明「未回测」的原因，而不是编一个好看的历史曲线。

策略来源标注在 `source` 字段，对应 `调研-GitHub开源股票项目.md` 里的项目。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import pandas as pd

from ..portfolio import load_price_matrix


# ---------------------------------------------------------------- 基础工具


def _reports_dir(cfg: Any) -> Path:
    return Path(getattr(cfg, "output_dir", Path("reports")))


def load_universe(cfg: Any, a_share_only: bool = True) -> pd.DataFrame:
    """把已生成的研报快照抽成一张横截面表（索引 = 代码）。

    默认只保留 A 股（6 位数字代码）：价格面板与回测都只含 A 股，信号类若混入港股/美股，
    页面口径就会前后不一致（同一家公司在 A+H 两地会各占一行，看起来像两个机会）。
    """
    rows: List[Dict[str, Any]] = []
    reports_dir = _reports_dir(cfg)
    if not reports_dir.exists():
        return pd.DataFrame()
    seen = set()
    # 倒序保证同一标的多份快照取最新一版
    for path in sorted(reports_dir.glob("*.json"), reverse=True):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        ticker = payload.get("ticker") or {}
        symbol = str(ticker.get("symbol") or "")
        if not symbol or symbol in seen:
            continue
        if a_share_only and not (len(symbol) == 6 and symbol.isdigit()):
            continue
        seen.add(symbol)
        val = payload.get("valuation") or {}
        fund = payload.get("fundamental") or {}
        tech = payload.get("technical") or {}
        risk = payload.get("risk") or {}
        quote = payload.get("quote") or {}
        industry = str(ticker.get("industry") or "")
        rows.append(
            {
                "symbol": symbol,
                "name": str(ticker.get("name") or symbol),
                "market": str(ticker.get("market") or ""),
                "industry": industry.replace("-", "·"),
                "sector": industry.split("-")[0].strip() or "未分类",
                "score": payload.get("overall_score"),
                "rating": payload.get("rating"),
                "pe_ttm": val.get("pe_ttm"),
                "pb": val.get("pb"),
                "dividend_yield_pct": val.get("dividend_yield_pct"),
                "roe_pct": fund.get("roe_pct"),
                "f_score": fund.get("piotroski_f_score"),
                "ret_20d_pct": tech.get("ret_20d_pct"),
                "ret_60d_pct": tech.get("ret_60d_pct"),
                "rsi14": tech.get("rsi14"),
                "bias20_pct": tech.get("bias20_pct"),
                "volume_ratio_5d": tech.get("volume_ratio_5d"),
                "annual_vol_pct": risk.get("annual_volatility_pct"),
                "market_cap_yi": (quote.get("market_cap") or 0) / 1e8 if quote.get("market_cap") else None,
                "report_href": f"reports/{path.stem}.html",
            }
        )
    return pd.DataFrame(rows).set_index("symbol") if rows else pd.DataFrame()


def _num(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


# ---------------------------------------------------------------- 价格类策略
# 每个函数签名：fn(window: pd.DataFrame) -> pd.Series（分数越高越该买）
# window 是「截至当期」的收盘价面板（行=日期，列=代码），不允许使用未来数据。


def _mom(window: pd.DataFrame, lookback: int) -> pd.Series:
    if len(window) < lookback + 1:
        return pd.Series(dtype=float)
    return window.iloc[-1] / window.iloc[-lookback - 1] - 1


def _vol(window: pd.DataFrame, lookback: int) -> pd.Series:
    if len(window) < lookback + 1:
        return pd.Series(dtype=float)
    return window.iloc[-lookback:].pct_change().std()


def _ma_dev(window: pd.DataFrame, lookback: int) -> pd.Series:
    """站上均线且偏离适中（甜蜜区 0%~8%）得分最高，超过 10% 递减惩罚防追高。"""
    if len(window) < lookback:
        return pd.Series(dtype=float)
    dev = window.iloc[-1] / window.iloc[-lookback:].mean() - 1.0
    # 中心 4%，偏离越远得分越低；跌破均线给负分
    return 0.08 - (dev - 0.04).abs() - (dev < 0).astype(float) * 0.10


def _breakout(window: pd.DataFrame, lookback: int) -> pd.Series:
    if len(window) < lookback + 1:
        return pd.Series(dtype=float)
    prior_high = window.iloc[-lookback - 1:-1].max()
    return window.iloc[-1] / prior_high - 1


PRICE_STRATEGIES: List[Dict[str, Any]] = [
    {
        "id": "momentum",
        "name": "中期动量",
        "source": "qlib（Alpha158 的 ROC 家族）+ Ashare 趋势跟随",
        "rule": "按过去 60 个交易日涨幅排序，买最强的 N 只，每 5 个交易日重排一次。",
        "fn": lambda w: _mom(w, 60),
        "ascending": False,
        "horizon": "60 日动量，5 日调仓",
    },
    {
        "id": "reversal",
        "name": "短期反转",
        "source": "qlib（REV 因子）、学术上的短期反转异象",
        "rule": "按过去 20 个交易日跌幅排序，买跌得最多的 N 只，赌均值回归。",
        "fn": lambda w: -_mom(w, 20),
        "ascending": False,
        "horizon": "20 日反转，5 日调仓",
    },
    {
        "id": "lowvol",
        "name": "低波动",
        "source": "低风险异象（low-volatility anomaly），zvt 因子库中的波动因子",
        "rule": "按过去 60 个交易日日收益标准差排序，买波动最小的 N 只。",
        "fn": lambda w: -_vol(w, 60),
        "ascending": False,
        "horizon": "60 日波动，5 日调仓",
    },
    {
        "id": "breakout",
        "name": "通道突破",
        "source": "go-stock 盯盘条件、海龟法则（唐奇安通道）",
        "rule": "现价相对前 20 日最高价的距离排序，越接近或刚突破越高分。",
        "fn": lambda w: _breakout(w, 20),
        "ascending": False,
        "horizon": "20 日通道，5 日调仓",
    },
    {
        "id": "ma_dev",
        "name": "均线偏离",
        "source": "Ashare 双均线、技术面趋势跟随的通用做法",
        "rule": "现价相对 20 日均线的偏离度排序，站上均线且偏离适中的优先。",
        "fn": lambda w: _ma_dev(w, 20),
        "ascending": False,
        "horizon": "20 日均线，5 日调仓",
    },
    {
        "id": "combo3",
        "name": "三因子等权合成",
        "source": "qlib 的线性因子合成思路（这里刻意不做权重拟合）",
        "rule": "动量、低波动、突破各自横截面排名百分位，等权相加。方向按学术先验固定，不按样本内表现调参。",
        "fn": lambda w: _combo(w),
        "ascending": False,
        "horizon": "多周期混合，5 日调仓",
    },
]


def _combo(window: pd.DataFrame) -> pd.Series:
    """等权合成：动量(+)、低波动(+)、突破(+)。方向是先验固定的，不拟合。"""
    mom = _mom(window, 60)
    vol = _vol(window, 60)
    brk = _breakout(window, 20)
    if mom.empty or vol.empty or brk.empty:
        return pd.Series(dtype=float)
    idx = mom.index.intersection(vol.index).intersection(brk.index)
    if len(idx) == 0:
        return pd.Series(dtype=float)
    mom, vol, brk = mom[idx], vol[idx], brk[idx]
    return mom.rank(pct=True) + (-vol).rank(pct=True) + brk.rank(pct=True)


# ---------------------------------------------------------------- 信号类策略
# 每个函数拿到横截面表，返回一个布尔/打分序列；不参与历史回测。


def _fund_ready(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for col in (
        "pe_ttm", "pb", "roe_pct", "dividend_yield_pct", "f_score",
        "market_cap_yi", "score", "rsi14", "bias20_pct",
        "volume_ratio_5d", "ret_20d_pct", "ret_60d_pct", "annual_vol_pct",
    ):
        if col in out.columns:
            out[col] = _num(out[col])
    return out


SIGNAL_STRATEGIES: List[Dict[str, Any]] = [
    {
        "show": [("roe_pct", "ROE%"), ("pe_ttm", "PE"), ("pb", "PB")],
        "id": "quality_value",
        "name": "质量 + 价值",
        "source": "ai-hedge-fund 的巴菲特/格雷厄姆流派、FinanceToolkit 的质量打分",
        "rule": "ROE ≥ 12%、PE 在 0~20、PB ≤ 3，按 ROE/PE 排序。",
        "fn": lambda d: (
            d[(d["roe_pct"] >= 12) & (d["pe_ttm"] > 0) & (d["pe_ttm"] <= 20) & (d["pb"] <= 3)]
            .assign(rank_score=lambda x: x["roe_pct"] / x["pe_ttm"])
            .sort_values("rank_score", ascending=False)
        ),
    },
    {
        "show": [("pe_ttm", "PE"), ("pb", "PB"), ("g", "PE×PB")],
        "id": "graham",
        "name": "格雷厄姆式便宜",
        "source": "格雷厄姆成长股公式（PE × PB ≤ 22.5）",
        "rule": "PE > 0 且 PB > 0 且 PE × PB ≤ 22.5，按 PE×PB 从低到高排。",
        "fn": lambda d: (
            d[(d["pe_ttm"] > 0) & (d["pb"] > 0)]
            .assign(g=lambda x: x["pe_ttm"] * x["pb"])
            .query("g <= 22.5")
            .sort_values("g")
        ),
    },
    {
        "show": [("dividend_yield_pct", "股息率%")],
        "id": "dividend",
        "name": "高股息防御",
        "source": "狗股策略（Dogs of the Dow）",
        "rule": "股息率 ≥ 4%，按股息率从高到低排。",
        "fn": lambda d: d[d["dividend_yield_pct"] >= 4].sort_values("dividend_yield_pct", ascending=False),
    },
    {
        "show": [("f_score", "F 分数"), ("roe_pct", "ROE%")],
        "id": "piotroski",
        "name": "F 分数强势",
        "source": "Piotroski F-Score（已在 fundamental 层计算）",
        "rule": "F 分数 ≥ 7（满分 9）视为财务改善，按 F 分数与 ROE 排序。",
        "fn": lambda d: d[d["f_score"] >= 7].sort_values(["f_score", "roe_pct"], ascending=False),
    },
    {
        "show": [("rsi14", "RSI"), ("bias20_pct", "BIAS%")],
        "id": "oversold",
        "name": "超跌反弹",
        "source": "go-stock 的技术预警、RSI 经典超卖规则",
        "rule": "RSI14 ≤ 35 且 BIAS20 ≤ -8%，按偏离度从深到浅排。",
        "fn": lambda d: (
            d[(d["rsi14"] <= 35) & (d["bias20_pct"] <= -8)].sort_values("bias20_pct")
        ),
    },
    {
        "show": [("volume_ratio_5d", "量比"), ("ret_20d_pct", "20日%")],
        "id": "volume_price",
        "name": "量价共振",
        "source": "量价配合的通用做法（OBV/量比）",
        "rule": "5 日量比 ≥ 1.8 且 20 日收益为正，按量比排序。",
        "fn": lambda d: (
            d[(d["volume_ratio_5d"] >= 1.8) & (d["ret_20d_pct"] > 0)]
            .sort_values("volume_ratio_5d", ascending=False)
        ),
    },
    {
        "show": [("market_cap_yi", "市值亿"), ("roe_pct", "ROE%")],
        "id": "small_cap",
        "name": "小市值（带质量过滤）",
        "source": "小市值因子；加 ROE>0 过滤是常见改进，避免纯壳股",
        "rule": "市值最小的一批里，只保留 ROE > 0 且 PE > 0 的，按市值升序取 10 只。",
        "fn": lambda d: d[(d["roe_pct"] > 0) & (d["pe_ttm"] > 0) & (d["market_cap_yi"] > 0)].sort_values("market_cap_yi").head(10),
    },
    {
        "show": [("lhb_times_15d", "15日上榜"), ("lhb_net_buy_yi", "净买亿")],
        "id": "lhb_chase",
        "name": "龙虎榜跟随",
        "source": "aiagents-stock 的游资龙虎榜跟踪",
        "rule": "近 15 日上过龙虎榜且净买为正，按净买额从大到小排（数据来自 akshare 桥接）。",
        "fn": lambda d: (
            d[(d.get("lhb_times_15d", 0) > 0) & (d.get("lhb_net_buy_yi", 0) > 0)]
            .sort_values("lhb_net_buy_yi", ascending=False)
            if "lhb_times_15d" in d.columns
            else d.iloc[0:0]
        ),
    },
    {
        "show": [("score", "评分"), ("ret_60d_pct", "60日%")],
        "id": "sector_rotation",
        "name": "板块动量轮动",
        "source": "行业轮动（zvt/QUANTAXIS 的板块因子做法）",
        "rule": "先按板块聚合 60 日平均涨幅，取最强板块，再在该板块内按评分取前 5。",
        "fn": lambda d: _sector_rotation(d),
    },
]


def _sector_rotation(d: pd.DataFrame) -> pd.DataFrame:
    if d.empty or "ret_60d_pct" not in d.columns:
        return d.iloc[0:0]
    work = d.copy()
    work["ret_60d_pct"] = _num(work["ret_60d_pct"])
    work["score"] = _num(work["score"])
    sector_mom = work.groupby("sector")["ret_60d_pct"].mean().sort_values(ascending=False)
    if sector_mom.empty:
        return work.iloc[0:0]
    best = sector_mom.index[0]
    return work[work["sector"] == best].sort_values("score", ascending=False).head(5)


def enrich_with_sentiment(df: pd.DataFrame, sentiment: Optional[Dict[str, Any]]) -> pd.DataFrame:
    """把 akshare 桥接的龙虎榜字段并进横截面表（没有就跳过，不填 0）。"""
    if df.empty:
        return df
    symbols = ((sentiment or {}).get("lhb") or {}).get("symbols") or {}
    if not symbols:
        return df
    out = df.copy()
    out["lhb_times_15d"] = [int((symbols.get(s) or {}).get("times") or 0) for s in out.index]
    out["lhb_net_buy_yi"] = [float((symbols.get(s) or {}).get("net_buy_yi") or 0.0) for s in out.index]
    return out


def list_strategies() -> Dict[str, List[Dict[str, Any]]]:
    return {"price": PRICE_STRATEGIES, "signal": SIGNAL_STRATEGIES}


# 每个信号类策略依赖的关键字段：用于区分「真的没标的」和「数据缺失」
REQUIRED_FIELDS: Dict[str, List[str]] = {
    "quality_value": ["roe_pct", "pe_ttm", "pb"],
    "graham": ["pe_ttm", "pb"],
    "dividend": ["dividend_yield_pct"],
    "piotroski": ["f_score"],
    "oversold": ["rsi14", "bias20_pct"],
    "volume_price": ["volume_ratio_5d", "ret_20d_pct"],
    "small_cap": ["market_cap_yi", "roe_pct"],
    "lhb_chase": ["lhb_times_15d"],
    "sector_rotation": ["ret_60d_pct", "score"],
}

FIELD_LABELS: Dict[str, str] = {
    "roe_pct": "ROE",
    "pe_ttm": "PE",
    "pb": "PB",
    "dividend_yield_pct": "股息率",
    "f_score": "F 分数",
    "rsi14": "RSI",
    "bias20_pct": "BIAS20",
    "volume_ratio_5d": "量比",
    "ret_20d_pct": "20 日收益",
    "ret_60d_pct": "60 日收益",
    "market_cap_yi": "总市值",
    "lhb_times_15d": "龙虎榜次数",
    "score": "五维评分",
}


def run_signal_strategies(df: pd.DataFrame, strategies: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """跑信号类策略，返回每个策略的当前命中清单（不产生历史表现）。

    命中为 0 时要区分两种原因：真的没有标的满足条件，还是所需字段大面积为空。
    后者是数据缺口，页面必须说清楚，否则「命中 0」会被误读成「当前没有高股息股」。
    """
    if df.empty:
        return []
    data = _fund_ready(df)
    blocks: List[Dict[str, Any]] = []
    for st in strategies or SIGNAL_STRATEGIES:
        requires = REQUIRED_FIELDS.get(st["id"]) or []
        coverage = 1.0
        missing: List[str] = []
        for field in requires:
            if field not in data.columns:
                coverage = 0.0
                missing.append(field)
                continue
            ratio = float(_num(data[field]).notna().mean()) if len(data) else 0.0
            coverage = min(coverage, ratio)
            if ratio < 0.5:
                missing.append(field)
        try:
            hits = st["fn"](data)
        except Exception as exc:
            blocks.append(
                {"id": st["id"], "name": st["name"], "source": st.get("source", ""), "rule": st.get("rule", ""),
                 "error": f"{type(exc).__name__}: {exc}", "hits": [], "symbols": [], "total": 0, "show": st.get("show") or [],
                 "coverage": round(coverage, 3), "missing": [FIELD_LABELS.get(m, m) for m in missing]}
            )
            continue
        if hits is None or len(hits) == 0:
            gap = bool(missing) and coverage < 0.5
            blocks.append(
                {"id": st["id"], "name": st["name"], "source": st.get("source", ""), "rule": st.get("rule", ""),
                 "hits": [], "symbols": [], "total": 0, "show": st.get("show") or [],
                 "coverage": round(coverage, 3),
                 "missing": [FIELD_LABELS.get(m, m) for m in missing],
                 "data_gap": gap}
            )
            continue
        rows = []
        for symbol, row in hits.head(8).iterrows():
            values = []
            for key, label in (st.get("show") or []):
                raw = row.get(key)
                try:
                    val = float(raw)
                    text = f"{val:.2f}" if abs(val) < 100 else f"{val:.0f}"
                except (TypeError, ValueError):
                    text = "—"
                values.append({"label": label, "text": text})
            rows.append(
                {
                    "symbol": symbol,
                    "name": str(row.get("name") or symbol),
                    "sector": str(row.get("sector") or ""),
                    "href": str(row.get("report_href") or ""),
                    "values": values,
                }
            )
        blocks.append(
            {
                "id": st["id"],
                "name": st["name"],
                "source": st.get("source", ""),
                "rule": st.get("rule", ""),
                "show": st.get("show") or [],
                "hits": rows,
                "symbols": [str(sym) for sym in hits.index.tolist()],
                "total": int(len(hits)),
                "coverage": round(coverage, 3),
                "missing": [FIELD_LABELS.get(m, m) for m in missing],
                "data_gap": bool(missing) and coverage < 0.5,
            }
        )
    return blocks