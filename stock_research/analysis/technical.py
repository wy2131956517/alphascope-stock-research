"""技术面分析引擎（借鉴 daily_stock_analysis 均线多头/乖离率纪律 + TradingAgents 技术指标）。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from ..config import AppConfig
from ..models import QuoteData, TechnicalAnalysisResult


def _last_valid(series: pd.Series) -> Optional[float]:
    valid = series.dropna()
    if valid.empty:
        return None
    v = float(valid.iloc[-1])
    return round(v, 3) if v == v else None


def analyze_technical(
    kline_records: List[Dict[str, Any]], quote: QuoteData, cfg: AppConfig
) -> TechnicalAnalysisResult:
    """基于日K线计算趋势排列、乖离率、MACD/RSI/KDJ/布林带/ATR 及支撑阻力位。"""
    if not kline_records or len(kline_records) < 20:
        return TechnicalAnalysisResult(
            score=50.0,
            trend_status="数据不足",
            signal="中性",
            highlights=["K线历史数据少于20个交易日，技术指标暂按中性处理。"],
        )

    df = pd.DataFrame(kline_records).copy()
    for col in ("open", "high", "low", "close", "volume"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["close"]).reset_index(drop=True)

    close = df["close"]
    high = df["high"]
    low = df["low"]
    vol = df["volume"].fillna(0.0)
    price = float(quote.price or close.iloc[-1])

    # 均线系统
    df["ma5"] = close.rolling(5).mean()
    df["ma10"] = close.rolling(10).mean()
    df["ma20"] = close.rolling(20).mean()
    df["ma60"] = close.rolling(60).mean()
    df["ma120"] = close.rolling(120).mean()
    df["ma250"] = close.rolling(250).mean()

    ma5 = _last_valid(df["ma5"])
    ma10 = _last_valid(df["ma10"])
    ma20 = _last_valid(df["ma20"])
    ma60 = _last_valid(df["ma60"])
    ma120 = _last_valid(df["ma120"])
    ma250 = _last_valid(df["ma250"])

    # 乖离率 BIAS (daily_stock_analysis 防追高核心纪律)
    bias5 = round((price - ma5) / ma5 * 100.0, 2) if ma5 else None
    bias10 = round((price - ma10) / ma10 * 100.0, 2) if ma10 else None
    bias20 = round((price - ma20) / ma20 * 100.0, 2) if ma20 else None

    # MACD (12, 26, 9)
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    df["macd_dif"] = ema12 - ema26
    df["macd_dea"] = df["macd_dif"].ewm(span=9, adjust=False).mean()
    df["macd_hist"] = (df["macd_dif"] - df["macd_dea"]) * 2.0

    dif = _last_valid(df["macd_dif"])
    dea = _last_valid(df["macd_dea"])
    hist = _last_valid(df["macd_hist"])
    prev_dif = float(df["macd_dif"].iloc[-2]) if len(df) >= 2 else dif
    prev_dea = float(df["macd_dea"].iloc[-2]) if len(df) >= 2 else dea

    if dif is not None and dea is not None:
        if prev_dif is not None and prev_dea is not None and prev_dif <= prev_dea and dif > dea:
            macd_signal = "刚刚金叉（动能转强）"
        elif prev_dif is not None and prev_dea is not None and prev_dif >= prev_dea and dif < dea:
            macd_signal = "刚刚死叉（动能转弱）"
        elif dif > dea and dif > 0:
            macd_signal = "零轴上方多头区"
        elif dif > dea:
            macd_signal = "零轴下方反弹金叉区"
        elif dif < dea and dif < 0:
            macd_signal = "零轴下方空头区"
        else:
            macd_signal = "高位回调死叉区"
    else:
        macd_signal = "未知"

    # RSI(14) Wilder 平滑
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = gain.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    df["rsi14"] = 100.0 - (100.0 / (1.0 + rs))
    rsi14 = _last_valid(df["rsi14"])
    if rsi14 is None:
        rsi_status = "未知"
    elif rsi14 >= 75:
        rsi_status = "严重超买（警惕短线回撤）"
    elif rsi14 >= 65:
        rsi_status = "强势偏热"
    elif rsi14 <= 25:
        rsi_status = "严重超卖（博弈反弹区）"
    elif rsi14 <= 35:
        rsi_status = "偏弱超卖"
    else:
        rsi_status = "中性健康区"

    # KDJ (9, 3, 3)
    low9 = low.rolling(9).min()
    high9 = high.rolling(9).max()
    rsv = ((close - low9) / (high9 - low9).replace(0, np.nan) * 100.0).fillna(50.0)
    k_vals, d_vals = [], []
    k, d = 50.0, 50.0
    for val in rsv:
        k = (2.0 / 3.0) * k + (1.0 / 3.0) * float(val)
        d = (2.0 / 3.0) * d + (1.0 / 3.0) * k
        k_vals.append(k)
        d_vals.append(d)
    kdj_k = round(k_vals[-1], 2)
    kdj_d = round(d_vals[-1], 2)
    kdj_j = round(3 * kdj_k - 2 * kdj_d, 2)

    # 布林带 Bollinger Bands (20, 2)
    std20 = close.rolling(20).std()
    df["boll_upper"] = df["ma20"] + 2.0 * std20
    df["boll_lower"] = df["ma20"] - 2.0 * std20
    boll_upper = _last_valid(df["boll_upper"])
    boll_mid = ma20
    boll_lower = _last_valid(df["boll_lower"])
    boll_pos = None
    if boll_upper and boll_lower and boll_upper > boll_lower:
        boll_pos = round((price - boll_lower) / (boll_upper - boll_lower) * 100.0, 1)

    # ATR(14) 真实波幅
    prev_close_s = close.shift(1)
    tr = pd.concat(
        [(high - low), (high - prev_close_s).abs(), (low - prev_close_s).abs()],
        axis=1,
    ).max(axis=1)
    df["atr14"] = tr.rolling(14).mean()
    atr14 = _last_valid(df["atr14"])
    atr_pct = round(atr14 / price * 100.0, 2) if (atr14 and price > 0) else None

    # 量比（近1日 / 过去5日均量）
    vol_ratio = None
    if len(vol) >= 6 and vol.iloc[-6:-1].mean() > 0:
        vol_ratio = round(float(vol.iloc[-1] / vol.iloc[-6:-1].mean()), 2)

    # 阶段涨跌幅
    def _ret(n: int) -> Optional[float]:
        if len(close) > n and close.iloc[-1 - n] > 0:
            return round((price - float(close.iloc[-1 - n])) / float(close.iloc[-1 - n]) * 100.0, 2)
        return None

    ret_5d = _ret(5)
    ret_20d = _ret(20)
    ret_60d = _ret(60)
    ret_250d = _ret(250)

    # 52周高低点距离
    w52_high = quote.week52_high or float(high.tail(252).max())
    w52_low = quote.week52_low or float(low.tail(252).min())
    dist_high = round((price - w52_high) / w52_high * 100.0, 2) if w52_high else None
    dist_low = round((price - w52_low) / w52_low * 100.0, 2) if w52_low else None

    # 趋势判定与技术面打分 (0-100)
    score = 50.0
    highlights: List[str] = []

    if ma5 and ma10 and ma20:
        if ma5 > ma10 > ma20 and price >= ma20:
            trend_status = "多头排列"
            score += 18
            highlights.append(f"均线呈标准多头排列（MA5={ma5:.2f} > MA10={ma10:.2f} > MA20={ma20:.2f}），短中期趋势向上。")
        elif ma5 < ma10 < ma20 and price <= ma20:
            trend_status = "空头排列"
            score -= 18
            highlights.append(f"均线呈空头排列（MA5={ma5:.2f} < MA10={ma10:.2f} < MA20={ma20:.2f}），下行趋势尚未扭转。")
        elif price > ma20:
            trend_status = "震荡偏强"
            score += 7
            highlights.append(f"股价站上20日生命线（MA20={ma20:.2f}），处于震荡偏强修复阶段。")
        else:
            trend_status = "震荡偏弱"
            score -= 7
            highlights.append(f"股价运行于20日均线（MA20={ma20:.2f}）下方，短线承压整理。")
    else:
        trend_status = "震荡整理"

    if ma60:
        if price > ma60:
            score += 6
        else:
            score -= 6
    if ma250:
        if price > ma250:
            score += 6
            highlights.append(f"股价位于250日年线（{ma250:.2f}）上方，长期牛熊分界偏多。")
        else:
            score -= 6
            highlights.append(f"股价位于250日年线（{ma250:.2f}）下方，长期仍处筑底/承压区间。")

    # MACD 加减分
    if dif is not None and dea is not None:
        if dif > dea and dif > 0:
            score += 10
        elif dif > dea:
            score += 5
        elif dif < dea and dif < 0:
            score -= 10
        else:
            score -= 5
        highlights.append(f"MACD 处于「{macd_signal}」（DIF={dif:.3f}, DEA={dea:.3f}）。")

    # RSI 评分
    if rsi14 is not None:
        if 45 <= rsi14 <= 68:
            score += 6
        elif rsi14 > 78:
            score -= 8
            highlights.append(f"RSI(14)={rsi14:.1f} 处于超买过热区，谨防短线获利回吐。")
        elif rsi14 < 28:
            score += 2
            highlights.append(f"RSI(14)={rsi14:.1f} 进入深度超卖区，关注左侧企稳信号。")

    # 乖离率追高惩戒（daily_stock_analysis 核心风控）
    bias20_danger = float(cfg.get("risk.bias20_danger_pct", 15.0))
    bias20_warn = float(cfg.get("risk.bias20_warn_pct", 8.0))
    if bias20 is not None:
        if bias20 >= bias20_danger:
            score -= 12
            highlights.append(f"20日乖离率达 +{bias20:.1f}%（超 {bias20_danger:.0f}% 警戒线），短线追高风险极高！")
        elif bias20 >= bias20_warn:
            score -= 5
            highlights.append(f"20日乖离率 +{bias20:.1f}% 偏高，建议等待回踩均线再考虑。")
        elif -3.0 <= bias20 <= 4.0 and trend_status == "多头排列":
            score += 6
            highlights.append(f"20日乖离率 {bias20:+.1f}% 贴近均线支撑，多头回踩买点性价比佳。")

    # 支撑与阻力位估算（融合均线 + 近60/120日高低点 + 布林上下轨）
    recent60 = df.tail(60)
    recent120 = df.tail(120)
    cand_sup = [x for x in [ma10, ma20, ma60, ma250, boll_lower, float(recent60["low"].min()), float(recent120["low"].min())] if x and x < price * 0.995]
    cand_res = [x for x in [ma10, ma20, ma60, ma250, boll_upper, float(recent60["high"].max()), w52_high] if x and x > price * 1.005]

    support_levels = _dedupe_levels(sorted(cand_sup, reverse=True), price)[:3]
    resistance_levels = _dedupe_levels(sorted(cand_res), price)[:3]

    # 借鉴 go-stock / InStock：筹码分布 CYQ / Volume Profile
    chip_profile = _compute_chip_profile(df.tail(150), price)
    if chip_profile.get("winner_ratio_pct") is not None:
        wr = chip_profile["winner_ratio_pct"]
        poc = chip_profile["poc_price"]
        if wr <= 18:
            highlights.append(f"筹码获利比例仅 {wr:.1f}%（平均成本 {chip_profile['avg_cost']:.2f}），上方套牢筹码较重，筹码峰 {poc:.2f} 构成强阻力。")
        elif wr >= 82:
            highlights.append(f"筹码获利比例高达 {wr:.1f}%（筹码峰 {poc:.2f}），多数持仓处于浮盈状态，需防范获利盘兑现。")
        else:
            highlights.append(f"筹码分布均衡（获利盘 {wr:.1f}%，平均成本 {chip_profile['avg_cost']:.2f}，主力筹码峰 {poc:.2f}）。")

    # 借鉴 go-stock / tk-trade：神奇九转 TD Sequential + MACD 背离 + 经典 K 线形态
    td_seq = _compute_td_sequential(df)
    patterns = _detect_patterns_and_divergence(df, td_seq, price, ma20, ma60)
    fib_levels = _compute_fibonacci_levels(df.tail(120))

    score = round(float(np.clip(score, 5.0, 95.0)), 1)
    signal = "看多" if score >= 62 else ("看空" if score <= 40 else "中性")

    # 截取近 140 个交易日用于 Plotly 交互K线图
    plot_df = df.tail(140)
    chart_series = {
        "dates": plot_df["date"].tolist(),
        "open": [round(float(x), 3) for x in plot_df["open"]],
        "high": [round(float(x), 3) for x in plot_df["high"]],
        "low": [round(float(x), 3) for x in plot_df["low"]],
        "close": [round(float(x), 3) for x in plot_df["close"]],
        "volume": [float(x) for x in plot_df["volume"].fillna(0)],
        "ma5": [round(float(x), 3) if pd.notna(x) else None for x in plot_df["ma5"]],
        "ma10": [round(float(x), 3) if pd.notna(x) else None for x in plot_df["ma10"]],
        "ma20": [round(float(x), 3) if pd.notna(x) else None for x in plot_df["ma20"]],
        "ma60": [round(float(x), 3) if pd.notna(x) else None for x in plot_df["ma60"]],
        "boll_upper": [round(float(x), 3) if pd.notna(x) else None for x in plot_df["boll_upper"]],
        "boll_lower": [round(float(x), 3) if pd.notna(x) else None for x in plot_df["boll_lower"]],
        "macd_dif": [round(float(x), 4) if pd.notna(x) else None for x in plot_df["macd_dif"]],
        "macd_dea": [round(float(x), 4) if pd.notna(x) else None for x in plot_df["macd_dea"]],
        "macd_hist": [round(float(x), 4) if pd.notna(x) else None for x in plot_df["macd_hist"]],
        "rsi14": [round(float(x), 2) if pd.notna(x) else None for x in plot_df["rsi14"]],
    }

    return TechnicalAnalysisResult(
        score=score,
        trend_status=trend_status,
        signal=signal,
        ma5=ma5,
        ma10=ma10,
        ma20=ma20,
        ma60=ma60,
        ma120=ma120,
        ma250=ma250,
        bias5_pct=bias5,
        bias10_pct=bias10,
        bias20_pct=bias20,
        macd_dif=dif,
        macd_dea=dea,
        macd_hist=hist,
        macd_signal=macd_signal,
        rsi14=rsi14,
        rsi_status=rsi_status,
        kdj_k=kdj_k,
        kdj_d=kdj_d,
        kdj_j=kdj_j,
        boll_upper=boll_upper,
        boll_mid=boll_mid,
        boll_lower=boll_lower,
        boll_pos_pct=boll_pos,
        atr14=atr14,
        atr_pct=atr_pct,
        volume_ratio_5d=vol_ratio,
        ret_5d_pct=ret_5d,
        ret_20d_pct=ret_20d,
        ret_60d_pct=ret_60d,
        ret_250d_pct=ret_250d,
        dist_52w_high_pct=dist_high,
        dist_52w_low_pct=dist_low,
        support_levels=support_levels,
        resistance_levels=resistance_levels,
        chip_profile=chip_profile,
        td_sequential=td_seq,
        patterns_detected=patterns,
        fibonacci_levels=fib_levels,
        highlights=highlights,
        chart_series=chart_series,
    )


def _dedupe_levels(levels: List[float], ref_price: float, min_gap_pct: float = 0.018) -> List[float]:
    kept: List[float] = []
    for lv in levels:
        if all(abs(lv - k) / max(ref_price, 1e-6) >= min_gap_pct for k in kept):
            kept.append(round(lv, 2))
    return kept


def _compute_chip_profile(sub_df: pd.DataFrame, current_price: float, bins: int = 36) -> Dict[str, Any]:
    """计算 CYQ 衰减筹码分布 / Volume Profile（借鉴 go-stock & InStock）。"""
    if sub_df.empty or len(sub_df) < 15:
        return {}
    p_min = float(sub_df["low"].min())
    p_max = float(sub_df["high"].max())
    if not (p_max > p_min > 0):
        return {}

    edges = np.linspace(p_min, p_max, bins + 1)
    centers = (edges[:-1] + edges[1:]) / 2.0
    dist = np.zeros(bins, dtype=float)
    step = (p_max - p_min) / bins

    # 逐日用换手率（若缺失则按默认 1.2% 衰减）推进筹码分布：老筹码衰减、新成交按三角分布落在当日 [low, high]
    has_turn = "turnover" in sub_df.columns and (sub_df["turnover"].fillna(0) > 0).any()
    vol_mean = float(sub_df["volume"].replace(0, np.nan).mean() or 1.0)
    for _, row in sub_df.iterrows():
        lo, hi, cl, v = float(row["low"]), float(row["high"]), float(row["close"]), float(row["volume"] or 0.0)
        if has_turn and float(row.get("turnover") or 0) > 0:
            turn = min(0.65, max(0.002, float(row["turnover"]) / 100.0))
        else:
            turn = min(0.30, max(0.004, 0.015 * (v / max(vol_mean, 1e-6))))
        dist *= (1.0 - turn)

        # 当日新筹码集中在 (low, high, close) 三角区间
        day_w = np.zeros(bins, dtype=float)
        for i, c in enumerate(centers):
            if lo - step * 0.5 <= c <= hi + step * 0.5:
                # 越靠近收盘价权重越高
                span = max(hi - lo, step)
                w = max(0.15, 1.0 - abs(c - cl) / span)
                day_w[i] = w
        if day_w.sum() > 0:
            dist += turn * (day_w / day_w.sum())

    total = dist.sum()
    if total <= 0:
        return {}
    dist /= total

    avg_cost = float(np.sum(centers * dist))
    poc_idx = int(np.argmax(dist))
    poc_price = float(centers[poc_idx])
    winner_ratio = float(np.sum(dist[centers <= current_price]) * 100.0)

    # 90% 筹码区间集中度 = (P95 - P05) / (P95 + P05) * 100%
    cdf = np.cumsum(dist)
    p05 = float(centers[min(bins - 1, int(np.searchsorted(cdf, 0.05)))])
    p95 = float(centers[min(bins - 1, int(np.searchsorted(cdf, 0.95)))])
    conc_90 = (p95 - p05) / max(p95 + p05, 1e-6) * 100.0

    return {
        "avg_cost": round(avg_cost, 2),
        "poc_price": round(poc_price, 2),
        "winner_ratio_pct": round(winner_ratio, 1),
        "concentration_90_pct": round(conc_90, 1),
        "cost_90_low": round(p05, 2),
        "cost_90_high": round(p95, 2),
        "price_bins": [round(float(x), 2) for x in centers],
        "weights_pct": [round(float(w * 100.0), 2) for w in dist],
    }


def _compute_td_sequential(df: pd.DataFrame) -> Dict[str, Any]:
    """计算神奇九转 TD Sequential（借鉴 go-stock 核心短线拐点指标）。"""
    closes = df["close"].tolist()
    if len(closes) < 10:
        return {"direction": "none", "count": 0, "label": "无显著九转信号"}
    up_cnt = 0
    down_cnt = 0
    for i in range(4, len(closes)):
        if closes[i] > closes[i - 4]:
            up_cnt += 1
            down_cnt = 0
        elif closes[i] < closes[i - 4]:
            down_cnt += 1
            up_cnt = 0
        else:
            up_cnt = 0
            down_cnt = 0
    if up_cnt >= 9:
        return {"direction": "up", "count": up_cnt, "label": f"高{up_cnt}滞涨警示（连续{up_cnt}日收盘高于4日前）"}
    if down_cnt >= 9:
        return {"direction": "down", "count": down_cnt, "label": f"低{down_cnt}超跌拐点提示（连续{down_cnt}日收盘低于4日前）"}
    if up_cnt >= 6:
        return {"direction": "up", "count": up_cnt, "label": f"上涨九转计数 {up_cnt}/9"}
    if down_cnt >= 6:
        return {"direction": "down", "count": down_cnt, "label": f"下跌九转计数 {down_cnt}/9"}
    return {"direction": "none", "count": max(up_cnt, down_cnt), "label": "九转中性区间"}


def _detect_patterns_and_divergence(
    df: pd.DataFrame,
    td_seq: Dict[str, Any],
    price: float,
    ma20: Optional[float],
    ma60: Optional[float],
) -> List[Dict[str, str]]:
    """自动识别 MACD 顶/底背离、神奇九转、经典 K 线反转形态与突破/回踩信号（借鉴 InStock / tk-trade）。"""
    signals: List[Dict[str, str]] = []
    if len(df) < 35:
        return signals

    # 1. 神奇九转拐点
    if td_seq.get("count", 0) >= 9:
        is_low = td_seq.get("direction") == "down"
        signals.append(
            {
                "name": f"神奇九转 · {'低9' if is_low else '高9'}",
                "signal": "偏多" if is_low else "偏空",
                "detail": td_seq["label"],
            }
        )

    # 2. MACD 顶/底背离检测（比较近 25 日与前 25~55 日极值）
    sub = df.tail(55)
    if len(sub) >= 45 and "macd_dif" in sub.columns:
        prev_win = sub.iloc[:25]
        curr_win = sub.iloc[25:]
        p_low_prev, p_low_curr = float(prev_win["low"].min()), float(curr_win["low"].min())
        d_low_prev, d_low_curr = float(prev_win["macd_dif"].min()), float(curr_win["macd_dif"].min())
        if p_low_curr < p_low_prev * 0.99 and d_low_curr > d_low_prev * 1.05 and d_low_curr < 0:
            signals.append(
                {
                    "name": "MACD 底背离信号",
                    "signal": "偏多",
                    "detail": f"股价创阶段新低（{p_low_curr:.2f} < {p_low_prev:.2f}），但 MACD DIF 未创新低，下行动能衰减。",
                }
            )
        p_hi_prev, p_hi_curr = float(prev_win["high"].max()), float(curr_win["high"].max())
        d_hi_prev, d_hi_curr = float(prev_win["macd_dif"].max()), float(curr_win["macd_dif"].max())
        if p_hi_curr > p_hi_prev * 1.01 and d_hi_curr < d_hi_prev * 0.92 and d_hi_curr > 0:
            signals.append(
                {
                    "name": "MACD 顶背离警示",
                    "signal": "偏空",
                    "detail": f"股价创阶段新高（{p_hi_curr:.2f} > {p_hi_prev:.2f}），但 MACD DIF 走低，谨防动能衰竭回落。",
                }
            )

    # 3. 近 2 日经典 K 线形态（看涨/看跌吞没、锤子线/射击之星）
    last = df.iloc[-1]
    prev = df.iloc[-2]
    o1, c1, h1, l1 = float(last["open"]), float(last["close"]), float(last["high"]), float(last["low"])
    o0, c0 = float(prev["open"]), float(prev["close"])
    body1 = abs(c1 - o1)
    upper1 = h1 - max(o1, c1)
    lower1 = min(o1, c1) - l1
    rng1 = max(h1 - l1, 1e-6)

    if c0 < o0 and c1 > o1 and o1 <= c0 * 1.003 and c1 >= o0 * 0.997 and body1 > rng1 * 0.45:
        signals.append({"name": "看涨吞没 (阳包阴)", "signal": "偏多", "detail": "最新阳线实体反包前日阴线，短线买盘承接转强。"})
    elif c0 > o0 and c1 < o1 and o1 >= c0 * 0.997 and c1 <= o0 * 1.003 and body1 > rng1 * 0.45:
        signals.append({"name": "看跌吞没 (阴包阳)", "signal": "偏空", "detail": "最新阴线实体吞没前日阳线，短线抛压增强。"})
    elif lower1 >= body1 * 2.0 and upper1 <= body1 * 0.6 and rng1 / max(c1, 1e-6) >= 0.015:
        signals.append({"name": "长下影锤子线", "signal": "偏多", "detail": "盘中探底回升留长下影，显示低位存在主动承接买盘。"})
    elif upper1 >= body1 * 2.0 and lower1 <= body1 * 0.6 and rng1 / max(c1, 1e-6) >= 0.015:
        signals.append({"name": "长上影射击之星", "signal": "偏空", "detail": "冲高回落留长上影，上方套牢或获利盘阻力较重。"})

    # 4. 放量突破 20 日平台 / 缩量回踩支撑（借鉴 InStock 选股策略）
    high20_prev = float(df["high"].iloc[-21:-1].max())
    vol5_avg = float(df["volume"].iloc[-6:-1].mean() or 1.0)
    vol_now = float(last["volume"] or 0.0)
    if price > high20_prev and vol_now > vol5_avg * 1.3:
        signals.append(
            {
                "name": "放量突破20日平台",
                "signal": "偏多",
                "detail": f"股价放量（{vol_now/vol5_avg:.1f}x 均量）突破近20日箱体上沿 {high20_prev:.2f}。",
            }
        )
    elif ma20 and abs(price - ma20) / ma20 <= 0.015 and ma60 and price > ma60 and vol_now < vol5_avg * 0.95:
        signals.append(
            {
                "name": "缩量回踩MA20支撑",
                "signal": "偏多",
                "detail": f"股价缩量回踩 20 日生命线（{ma20:.2f}）且站稳 60 日线，属经典低吸形态。",
            }
        )

    if not signals:
        signals.append({"name": "常态震荡运行", "signal": "中性", "detail": "近期未触发极端背离、九转或突破形态，按均线与估值纪律执行。"})
    return signals


def _compute_fibonacci_levels(sub_df: pd.DataFrame) -> Dict[str, float]:
    """计算近 120 日波段高低点斐波那契关键回撤位（借鉴 tk-trade）。"""
    if sub_df.empty:
        return {}
    hi = float(sub_df["high"].max())
    lo = float(sub_df["low"].min())
    if not (hi > lo > 0):
        return {}
    diff = hi - lo
    return {
        "high_120": round(hi, 2),
        "low_120": round(lo, 2),
        "fib_382": round(hi - diff * 0.382, 2),
        "fib_500": round(hi - diff * 0.500, 2),
        "fib_618": round(hi - diff * 0.618, 2),
    }
