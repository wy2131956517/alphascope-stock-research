"""全维度技术面分析引擎 v4.2
涵盖：K线单根结构与12类多K组合形态、均线系统(MA5~250)与乖离率、MACD(DIF/DEA/柱动能/金叉天数/顶底背离)、
KDJ(9,3,3)、RSI(14)、CCI(14)、WR(14)、布林带(BOLL位置与收口变盘Squeeze)、ATR(14)、
Wilder DMI/ADX(14)趋势强度、OBV能量潮量价背离、20日VWAP机构成本、神奇九转(TD9)、CYQ筹码分布与斐波那契。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from ..config import AppConfig
from ..models import QuoteData, TechnicalAnalysisResult


def _last_valid(series: pd.Series, digits: int = 3) -> Optional[float]:
    valid = series.dropna()
    if valid.empty:
        return None
    v = float(valid.iloc[-1])
    return round(v, digits) if v == v else None


def _describe_latest_candle(df: pd.DataFrame, vol_ratio: Optional[float]) -> str:
    """解构最新一根日 K 线的阴阳、实体幅度、上下影线与量能特征。"""
    last = df.iloc[-1]
    prev_c = float(df["close"].iloc[-2]) if len(df) >= 2 else float(last["open"])
    o, h, l, c = float(last["open"]), float(last["high"]), float(last["low"]), float(last["close"])
    if prev_c <= 0 or c <= 0:
        return "常态K线"
    body_pct = (c - o) / prev_c * 100.0
    abs_pct = abs(body_pct)
    abs_body = abs(c - o)
    rng = max(h - l, 1e-6)
    upper = h - max(o, c)
    lower = min(o, c) - l
    vol_tag = "放量" if (vol_ratio and vol_ratio >= 1.5) else ("缩量" if (vol_ratio and vol_ratio <= 0.72) else "")
    fake_bull = (c > o) and (c < prev_c * 0.998)
    fake_bear = (c < o) and (c > prev_c * 1.002)

    if abs_pct <= 0.35 and rng / prev_c * 100.0 >= 1.2:
        if lower >= upper * 1.8:
            return f"{vol_tag}探底十字星"
        if upper >= lower * 1.8:
            return f"{vol_tag}冲高十字星"
        return f"{vol_tag}变盘十字星"
    if body_pct >= 4.5:
        kind = "低开反包大阳" if fake_bull else ("光头大阳线" if upper <= abs_body * 0.12 else "长阳突破线")
        return f"{vol_tag}{kind}(实体{abs_pct:.1f}%)"
    if body_pct <= -4.5:
        kind = "高开回落假阴" if fake_bear else ("光脚大阴线" if lower <= abs_body * 0.12 else "长阴破位线")
        return f"{vol_tag}{kind}(实体{abs_pct:.1f}%)"
    if lower >= abs_body * 1.8 and lower / prev_c * 100.0 >= 1.2:
        return f"{vol_tag}长下影{'锤头阳' if c >= o else '探底阴'}"
    if upper >= abs_body * 1.8 and upper / prev_c * 100.0 >= 1.2:
        return f"{vol_tag}长上影{'仙人指路/试盘' if c >= o else '流星受阻'}"
    if body_pct >= 1.5:
        kind = "低开假阳线" if fake_bull else "中阳线"
        return f"{vol_tag}{kind}(实体{abs_pct:.1f}%)"
    if body_pct <= -1.5:
        kind = "高开假阴线" if fake_bear else "中阴线"
        return f"{vol_tag}{kind}(实体{abs_pct:.1f}%)"
    if fake_bull:
        return f"{vol_tag}低开小假阳(实体{abs_pct:.1f}%)"
    if fake_bear:
        return f"{vol_tag}高开小假阴(实体{abs_pct:.1f}%)"
    return f"{vol_tag}{'小阳星' if c >= o else '小阴星'}(实体{abs_pct:.1f}%)"


def _compute_macd_cross_days(dif_s: pd.Series, dea_s: pd.Series) -> Optional[int]:
    """计算距最近一次金叉(>0)或死叉(<0)的交易日天数。"""
    diff = (dif_s - dea_s).dropna()
    if len(diff) < 3:
        return None
    cur_pos = float(diff.iloc[-1]) >= 0
    days = 1
    for i in range(len(diff) - 2, max(-1, len(diff) - 65), -1):
        was_pos = float(diff.iloc[i]) >= 0
        if was_pos == cur_pos:
            days += 1
        else:
            break
    return days if cur_pos else -days


def _compute_adx14(high: pd.Series, low: pd.Series, close: pd.Series) -> Tuple[Optional[float], Optional[float], Optional[float], str]:
    """计算 Wilder DMI / ADX(14) 趋势强度指标。"""
    if len(close) < 30:
        return None, None, None, "样本不足"
    up_move = high.diff()
    down_move = -low.diff()
    plus_dm = pd.Series(np.where((up_move > down_move) & (up_move > 0), up_move, 0.0), index=close.index)
    minus_dm = pd.Series(np.where((down_move > up_move) & (down_move > 0), down_move, 0.0), index=close.index)
    prev_c = close.shift(1)
    tr = pd.concat([(high - low), (high - prev_c).abs(), (low - prev_c).abs()], axis=1).max(axis=1)

    atr = tr.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean().replace(0, np.nan)
    pdi_s = 100.0 * (plus_dm.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean() / atr)
    mdi_s = 100.0 * (minus_dm.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean() / atr)
    dx = (100.0 * (pdi_s - mdi_s).abs() / (pdi_s + mdi_s).replace(0, np.nan))
    adx_s = dx.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()

    adx = _last_valid(adx_s, 1)
    pdi = _last_valid(pdi_s, 1)
    mdi = _last_valid(mdi_s, 1)
    if adx is None or pdi is None or mdi is None:
        return None, None, None, "未知"
    if adx >= 25:
        status = "强多头趋势" if pdi >= mdi else "强空头趋势"
    elif adx >= 18:
        status = "多头趋势酝酿" if pdi >= mdi else "空头趋势偏弱"
    else:
        status = "箱体无序震荡"
    return adx, pdi, mdi, status


def _compute_obv_status(close: pd.Series, vol: pd.Series) -> str:
    """计算 OBV 能量潮趋势及量价配合/背离状态。"""
    if len(close) < 25 or (vol <= 0).all():
        return "量能数据不足"
    direction = np.sign(close.diff().fillna(0.0))
    obv = (direction * vol).cumsum()
    obv_ma20 = obv.rolling(20).mean()
    cur_obv = float(obv.iloc[-1])
    ma_obv = float(obv_ma20.iloc[-1]) if pd.notna(obv_ma20.iloc[-1]) else cur_obv
    obv_slope_10 = cur_obv - float(obv.iloc[-11]) if len(obv) >= 12 else 0.0
    price_slope_10 = float(close.iloc[-1]) - float(close.iloc[-11]) if len(close) >= 12 else 0.0

    if price_slope_10 < 0 and obv_slope_10 > 0 and cur_obv >= ma_obv:
        return "OBV底背离(缩量吸筹)"
    if price_slope_10 > 0 and obv_slope_10 < 0 and cur_obv < ma_obv:
        return "OBV顶背离(量价背离)"
    if cur_obv >= ma_obv and obv_slope_10 >= 0:
        return "OBV多头向上(量价齐升)"
    if cur_obv < ma_obv and obv_slope_10 < 0:
        return "OBV空头走弱(资金流出)"
    return "OBV震荡持平"


def analyze_technical(
    kline_records: List[Dict[str, Any]], quote: QuoteData, cfg: AppConfig
) -> TechnicalAnalysisResult:
    """基于日K线计算全套机构级技术指标、K线形态、筹码与支撑阻力位。"""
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

    # 1. 均线系统与 20日 VWAP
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

    typ_price = (high + low + close) / 3.0
    vol20_sum = vol.tail(20).sum()
    vwap20 = round(float((typ_price.tail(20) * vol.tail(20)).sum() / vol20_sum), 2) if vol20_sum > 0 else ma20

    # 2. 乖离率 BIAS
    bias5 = round((price - ma5) / ma5 * 100.0, 2) if ma5 else None
    bias10 = round((price - ma10) / ma10 * 100.0, 2) if ma10 else None
    bias20 = round((price - ma20) / ma20 * 100.0, 2) if ma20 else None

    # 3. MACD (12, 26, 9) + 柱动能 + 金叉/死叉天数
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
    prev_hist = float(df["macd_hist"].iloc[-2]) if len(df) >= 2 else hist
    macd_cross_days = _compute_macd_cross_days(df["macd_dif"], df["macd_dea"])

    macd_hist_trend = ""
    if hist is not None and prev_hist is not None:
        if hist >= 0:
            macd_hist_trend = "红柱放大(动能增强)" if hist >= prev_hist else "红柱缩短(动能衰减)"
        else:
            macd_hist_trend = "绿柱缩短(空头衰竭)" if hist > prev_hist else "绿柱放大(空头加速)"

    if dif is not None and dea is not None:
        if prev_dif is not None and prev_dea is not None and prev_dif <= prev_dea and dif > dea:
            macd_signal = "刚刚金叉（零轴上）" if dif >= 0 else "刚刚金叉（零轴下）"
        elif prev_dif is not None and prev_dea is not None and prev_dif >= prev_dea and dif < dea:
            macd_signal = "刚刚死叉（高位警惕）" if dif >= 0 else "刚刚死叉（零轴下）"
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

    # 4. RSI(14) Wilder 平滑（连续全涨 avg_loss==0 时 RSI=100，而非 NaN）
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = gain.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi_series = 100.0 - (100.0 / (1.0 + rs))
    zero_loss = (avg_loss == 0) & avg_gain.notna()
    rsi_series = rsi_series.mask(zero_loss & (avg_gain > 0), 100.0)
    rsi_series = rsi_series.mask(zero_loss & (avg_gain == 0), 50.0)
    df["rsi14"] = rsi_series
    rsi14 = _last_valid(df["rsi14"], 2)
    if rsi14 is None:
        rsi_status = "未知"
    elif rsi14 >= 75:
        rsi_status = "严重超买（警惕回撤）"
    elif rsi14 >= 65:
        rsi_status = "强势偏热"
    elif rsi14 <= 25:
        rsi_status = "严重超卖（博弈反弹）"
    elif rsi14 <= 35:
        rsi_status = "偏弱超卖"
    else:
        rsi_status = "中性健康区"

    # 5. KDJ (9, 3, 3) + 金叉/死叉/超买超卖信号
    low9 = low.rolling(9).min()
    high9 = high.rolling(9).max()
    rsv = ((close - low9) / (high9 - low9).replace(0, np.nan) * 100.0).fillna(50.0)
    k_vals, d_vals, j_vals = [], [], []
    k, d = 50.0, 50.0
    for val in rsv:
        k = (2.0 / 3.0) * k + (1.0 / 3.0) * float(val)
        d = (2.0 / 3.0) * d + (1.0 / 3.0) * k
        k_vals.append(k)
        d_vals.append(d)
        j_vals.append(3.0 * k - 2.0 * d)
    df["kdj_k"] = k_vals
    df["kdj_d"] = d_vals
    df["kdj_j"] = j_vals
    kdj_k = round(k_vals[-1], 2)
    kdj_d = round(d_vals[-1], 2)
    kdj_j = round(j_vals[-1], 2)
    prev_k = k_vals[-2] if len(k_vals) >= 2 else kdj_k
    prev_d = d_vals[-2] if len(d_vals) >= 2 else kdj_d

    if prev_k <= prev_d and kdj_k > kdj_d:
        kdj_signal = "低位超卖金叉" if kdj_d <= 35 else "KDJ金叉转强"
    elif prev_k >= prev_d and kdj_k < kdj_d:
        kdj_signal = "高位超买死叉" if kdj_d >= 70 else "KDJ死叉转弱"
    elif kdj_j < 0:
        kdj_signal = "极度超卖(J<0)"
    elif kdj_j > 100:
        kdj_signal = "超买钝化(J>100)"
    elif kdj_k > kdj_d:
        kdj_signal = "多头向上发散"
    else:
        kdj_signal = "空头向下调整"

    # 6. CCI(14) 与 WR(14) 威廉指标
    tp_ma14 = typ_price.rolling(14).mean()
    mad14 = typ_price.rolling(14).apply(lambda x: np.mean(np.abs(x - np.mean(x))), raw=True).replace(0, np.nan)
    cci_s = (typ_price - tp_ma14) / (0.015 * mad14)
    cci14 = _last_valid(cci_s, 1)

    low14 = low.rolling(14).min()
    high14 = high.rolling(14).max()
    wr_s = (high14 - close) / (high14 - low14).replace(0, np.nan) * 100.0
    wr14 = _last_valid(wr_s, 1)

    # 7. 布林带 Bollinger Bands (20, 2) + 收口变盘 Squeeze 检测
    std20 = close.rolling(20).std()
    df["boll_upper"] = df["ma20"] + 2.0 * std20
    df["boll_lower"] = df["ma20"] - 2.0 * std20
    df["boll_width"] = (df["boll_upper"] - df["boll_lower"]) / df["ma20"].replace(0, np.nan) * 100.0
    boll_upper = _last_valid(df["boll_upper"])
    boll_mid = ma20
    boll_lower = _last_valid(df["boll_lower"])
    boll_width = _last_valid(df["boll_width"], 2)
    boll_pos = None
    if boll_upper and boll_lower and boll_upper > boll_lower:
        boll_pos = round((price - boll_lower) / (boll_upper - boll_lower) * 100.0, 1)

    is_squeeze = False
    bw_hist = df["boll_width"].dropna().tail(120)
    if boll_width is not None and len(bw_hist) >= 40:
        bw_pct = float((bw_hist <= boll_width).mean() * 100.0)
        is_squeeze = bw_pct <= 16.0

    if boll_pos is None:
        boll_status = "未知"
    elif is_squeeze:
        boll_status = "极度收口变盘区"
    elif boll_pos > 100:
        boll_status = "突破布林上轨(极强/防乖离)"
    elif boll_pos >= 60:
        boll_status = "中上轨强势通道"
    elif boll_pos < 0:
        boll_status = "跌破布林下轨(超卖偏离)"
    elif boll_pos <= 40:
        boll_status = "中下轨弱势通道"
    else:
        boll_status = "布林中轨平衡区"

    # 8. ATR(14) + ADX(14) + OBV + 量比 + 单根K线解构（统一采用 Wilder EWM 口径）
    prev_close_s = close.shift(1)
    tr = pd.concat([(high - low), (high - prev_close_s).abs(), (low - prev_close_s).abs()], axis=1).max(axis=1)
    df["atr14"] = tr.ewm(alpha=1.0 / 14.0, adjust=False, min_periods=14).mean()
    atr14 = _last_valid(df["atr14"])
    atr_pct = round(atr14 / price * 100.0, 2) if (atr14 and price > 0) else None

    vol_ratio = None
    if len(vol) >= 6 and vol.iloc[-6:-1].mean() > 0:
        vol_ratio = round(float(vol.iloc[-1] / vol.iloc[-6:-1].mean()), 2)

    candle_desc = _describe_latest_candle(df, vol_ratio)
    adx14, plus_di, minus_di, adx_status = _compute_adx14(high, low, close)
    obv_status = _compute_obv_status(close, vol)

    # 阶段涨跌幅与52周距离
    def _ret(n: int) -> Optional[float]:
        if len(close) > n and close.iloc[-1 - n] > 0:
            return round((price - float(close.iloc[-1 - n])) / float(close.iloc[-1 - n]) * 100.0, 2)
        return None

    ret_5d, ret_20d, ret_60d, ret_250d = _ret(5), _ret(20), _ret(60), _ret(250)
    w52_high = quote.week52_high or float(high.tail(252).max())
    w52_low = quote.week52_low or float(low.tail(252).min())
    dist_high = round((price - w52_high) / w52_high * 100.0, 2) if w52_high else None
    dist_low = round((price - w52_low) / w52_low * 100.0, 2) if w52_low else None

    # 9. 神奇九转 TD9 + 12类多K线形态/均线突破/跳空缺口/背离识别
    td_seq = _compute_td_sequential(df)
    patterns = _detect_patterns_and_divergence(df, td_seq, price, ma5, ma10, ma20, ma60, is_squeeze)
    fib_levels = _compute_fibonacci_levels(df.tail(120))

    # 10. 综合技术面量化评分 (0-100)
    score = 50.0
    highlights: List[str] = []

    if ma5 and ma10 and ma20:
        if ma5 > ma10 > ma20 and price >= ma20:
            trend_status = "多头排列"
            score += 17
            highlights.append(f"均线标准多头排列（MA5={ma5:.2f} > MA10={ma10:.2f} > MA20={ma20:.2f}），最新K线为「{candle_desc}」。")
        elif ma5 < ma10 < ma20 and price <= ma20:
            trend_status = "空头排列"
            score -= 17
            highlights.append(f"均线呈空头排列（MA5={ma5:.2f} < MA10={ma10:.2f} < MA20={ma20:.2f}），最新K线为「{candle_desc}」。")
        elif price > ma20:
            trend_status = "震荡偏强"
            score += 7
            highlights.append(f"股价站上20日生命线（MA20={ma20:.2f}），最新K线为「{candle_desc}」。")
        else:
            trend_status = "震荡偏弱"
            score -= 7
            highlights.append(f"股价运行于20日均线（MA20={ma20:.2f}）下方，最新K线为「{candle_desc}」。")
    else:
        trend_status = "震荡整理"

    if ma60:
        score += 5 if price > ma60 else -5
    if ma250:
        if price > ma250:
            score += 6
            highlights.append(f"股价位于250日年线（{ma250:.2f}）上方，长周期牛熊分界偏多。")
        else:
            score -= 5
            highlights.append(f"股价位于250日年线（{ma250:.2f}）下方，长期仍处筑底/修复区间。")

    # MACD + 柱动能评分
    if dif is not None and dea is not None:
        if "刚刚金叉" in macd_signal:
            score += 11 if dif >= 0 else 7
        elif "刚刚死叉" in macd_signal:
            score -= 9
        elif dif > dea and dif > 0:
            score += 10 if "放大" in macd_hist_trend else 7
        elif dif > dea:
            score += 5
        elif dif < dea and dif < 0:
            score -= 10 if "放大" in macd_hist_trend else 6
        else:
            score -= 5
        cross_txt = f"，金叉第{macd_cross_days}日" if (macd_cross_days and macd_cross_days > 0) else (f"，死叉第{abs(macd_cross_days)}日" if macd_cross_days else "")
        highlights.append(f"MACD 处于「{macd_signal}」（DIF={dif:.3f}, DEA={dea:.3f}，{macd_hist_trend}{cross_txt}）。")

    # KDJ 与 RSI 共振评分
    if "低位超卖金叉" in kdj_signal:
        score += 5
        highlights.append(f"KDJ 触发「{kdj_signal}」（K={kdj_k:.1f}, D={kdj_d:.1f}, J={kdj_j:.1f}），短线反弹动能凝聚。")
    elif "高位超买死叉" in kdj_signal:
        score -= 5
        highlights.append(f"KDJ 出现「{kdj_signal}」（K={kdj_k:.1f}, D={kdj_d:.1f}, J={kdj_j:.1f}），短线存震荡消化需求。")

    if rsi14 is not None:
        if 45 <= rsi14 <= 68:
            score += 5
        elif rsi14 > 78:
            score -= 8
            highlights.append(f"RSI(14)={rsi14:.1f} 进入严重超买区，谨防短线获利回吐。")
        elif rsi14 < 28:
            score += 2
            highlights.append(f"RSI(14)={rsi14:.1f} 进入深度超卖区，关注左侧止跌企稳信号。")

    # OBV 与 ADX 加减分
    if "底背离" in obv_status or "量价齐升" in obv_status:
        score += 4
        highlights.append(f"量价能量潮：{obv_status}，ADX={adx14 or '-'}（{adx_status}）。")
    elif "顶背离" in obv_status or "资金流出" in obv_status:
        score -= 4
        highlights.append(f"量价能量潮：{obv_status}，ADX={adx14 or '-'}（{adx_status}）。")

    # K线形态加减分
    bull_pats = [p["name"] for p in patterns if p.get("signal") == "偏多"]
    bear_pats = [p["name"] for p in patterns if p.get("signal") == "偏空"]
    if bull_pats:
        score += min(7.0, 3.5 * len(bull_pats))
    if bear_pats:
        score -= min(7.0, 3.5 * len(bear_pats))

    # 乖离率防追高惩戒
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

    # 支撑与阻力位估算
    recent60 = df.tail(60)
    recent120 = df.tail(120)
    cand_sup = [x for x in [ma10, ma20, ma60, ma250, vwap20, boll_lower, float(recent60["low"].min()), float(recent120["low"].min())] if x and x < price * 0.995]
    cand_res = [x for x in [ma10, ma20, ma60, ma250, vwap20, boll_upper, float(recent60["high"].max()), w52_high] if x and x > price * 1.005]
    support_levels = _dedupe_levels(sorted(cand_sup, reverse=True), price)[:3]
    resistance_levels = _dedupe_levels(sorted(cand_res), price)[:3]

    # CYQ 筹码分布
    chip_profile = _compute_chip_profile(df.tail(150), price)
    if chip_profile.get("winner_ratio_pct") is not None:
        wr = chip_profile["winner_ratio_pct"]
        poc = chip_profile["poc_price"]
        if wr <= 18:
            highlights.append(f"筹码获利比例仅 {wr:.1f}%（平均成本 {chip_profile['avg_cost']:.2f}），上方套牢盘较重，主筹峰 {poc:.2f}。")
        elif wr >= 82:
            highlights.append(f"筹码获利比例高达 {wr:.1f}%（主筹峰 {poc:.2f}），多数持仓浮盈，需防获利盘兑现。")
        else:
            highlights.append(f"筹码分布均衡（获利盘 {wr:.1f}%，平均成本 {chip_profile['avg_cost']:.2f}，主筹峰 {poc:.2f}）。")

    trend_story = _analyze_trend_story(
        df=df, price=price, ma5=ma5, ma10=ma10, ma20=ma20, ma60=ma60, ma250=ma250,
        trend_status=trend_status, boll_status=boll_status, boll_pos=boll_pos,
        obv_status=obv_status, vol_ratio=vol_ratio, ret_5d=ret_5d, ret_20d=ret_20d,
        ret_60d=ret_60d, dist_high=dist_high, dist_low=dist_low, w52_high=w52_high, w52_low=w52_low,
    )
    beginner_guide = _build_beginner_guide(
        price=price, candle_desc=candle_desc, vol_ratio=vol_ratio,
        ma5=ma5, ma10=ma10, ma20=ma20, ma60=ma60, ma250=ma250,
        trend_status=trend_status, bias20=bias20,
        macd_signal=macd_signal, macd_hist_trend=macd_hist_trend, macd_cross_days=macd_cross_days,
        kdj_signal=kdj_signal, kdj_j=kdj_j, rsi14=rsi14,
        boll_status=boll_status, obv_status=obv_status,
        chip_profile=chip_profile, support_levels=support_levels, resistance_levels=resistance_levels,
        patterns=patterns,
    )
    signal_backtest = _run_signal_backtest(df)

    score = round(float(np.clip(score, 5.0, 95.0)), 1)
    signal = "看多" if score >= 62 else ("看空" if score <= 40 else "中性")

    # 截取近 140 个交易日用于四联交互图表 (K线+均线+布林 / 成交量 / MACD / KDJ+RSI)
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
        "ma250": [round(float(x), 3) if pd.notna(x) else None for x in plot_df["ma250"]],
        "boll_upper": [round(float(x), 3) if pd.notna(x) else None for x in plot_df["boll_upper"]],
        "boll_lower": [round(float(x), 3) if pd.notna(x) else None for x in plot_df["boll_lower"]],
        "macd_dif": [round(float(x), 4) if pd.notna(x) else None for x in plot_df["macd_dif"]],
        "macd_dea": [round(float(x), 4) if pd.notna(x) else None for x in plot_df["macd_dea"]],
        "macd_hist": [round(float(x), 4) if pd.notna(x) else None for x in plot_df["macd_hist"]],
        "kdj_k": [round(float(x), 2) if pd.notna(x) else None for x in plot_df["kdj_k"]],
        "kdj_d": [round(float(x), 2) if pd.notna(x) else None for x in plot_df["kdj_d"]],
        "kdj_j": [round(float(x), 2) if pd.notna(x) else None for x in plot_df["kdj_j"]],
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
        macd_hist_trend=macd_hist_trend,
        macd_cross_days=macd_cross_days,
        candle_desc=candle_desc,
        rsi14=rsi14,
        rsi_status=rsi_status,
        kdj_k=kdj_k,
        kdj_d=kdj_d,
        kdj_j=kdj_j,
        kdj_signal=kdj_signal,
        cci14=cci14,
        wr14=wr14,
        boll_upper=boll_upper,
        boll_mid=boll_mid,
        boll_lower=boll_lower,
        boll_pos_pct=boll_pos,
        boll_width_pct=boll_width,
        boll_status=boll_status,
        atr14=atr14,
        atr_pct=atr_pct,
        adx14=adx14,
        plus_di=plus_di,
        minus_di=minus_di,
        adx_status=adx_status,
        obv_status=obv_status,
        vwap20=vwap20,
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
        trend_story=trend_story,
        beginner_guide=beginner_guide,
        signal_backtest=signal_backtest,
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

    turn_series = pd.to_numeric(sub_df["turnover"], errors="coerce").fillna(0.0) if "turnover" in sub_df.columns else None
    has_turn = bool(turn_series is not None and (turn_series > 0).any())
    vol_series = pd.to_numeric(sub_df["volume"], errors="coerce").replace(0, np.nan)
    vol_mean = float(vol_series.mean() or 1.0)
    for idx_row, row in sub_df.iterrows():
        lo, hi, cl = float(row["low"]), float(row["high"]), float(row["close"])
        v = float(pd.to_numeric(row.get("volume"), errors="coerce") or 0.0)
        t_val = float(turn_series.loc[idx_row]) if (has_turn and turn_series is not None) else 0.0
        if has_turn and t_val > 0:
            turn = min(0.65, max(0.002, t_val / 100.0))
        else:
            turn = min(0.30, max(0.004, 0.015 * (v / max(vol_mean, 1e-6))))
        dist *= (1.0 - turn)

        day_w = np.zeros(bins, dtype=float)
        for i, c in enumerate(centers):
            if lo - step * 0.5 <= c <= hi + step * 0.5:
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
    ma5: Optional[float],
    ma10: Optional[float],
    ma20: Optional[float],
    ma60: Optional[float],
    is_squeeze: bool = False,
) -> List[Dict[str, str]]:
    """自动识别12类实战K线组合、均线共振、缺口、布林收口、神奇九转与MACD顶/底背离。"""
    signals: List[Dict[str, str]] = []
    if len(df) < 35:
        return signals

    # 1. 神奇九转拐点
    if td_seq.get("count", 0) >= 9:
        is_low = td_seq.get("direction") == "down"
        signals.append(
            {
                "name": f"神奇九转·{'低9拐点' if is_low else '高9滞涨'}",
                "signal": "偏多" if is_low else "偏空",
                "detail": td_seq["label"],
            }
        )

    # 2. MACD 顶/底背离检测
    sub = df.tail(55)
    if len(sub) >= 45 and "macd_dif" in sub.columns:
        prev_win = sub.iloc[:25]
        curr_win = sub.iloc[25:]
        p_low_prev, p_low_curr = float(prev_win["low"].min()), float(curr_win["low"].min())
        d_low_prev, d_low_curr = float(prev_win["macd_dif"].min()), float(curr_win["macd_dif"].min())
        # d_low_prev < 0 时，更浅的负值应满足 d_low_curr > d_low_prev * 0.95（绝对值缩小 ≥5%）
        if p_low_curr < p_low_prev * 0.99 and d_low_prev < 0 and d_low_curr < 0 and d_low_curr > d_low_prev * 0.95:
            signals.append(
                {
                    "name": "MACD底背离",
                    "signal": "偏多",
                    "detail": f"股价创阶段新低（{p_low_curr:.2f} < {p_low_prev:.2f}），但 MACD DIF 未创新低，下行动能衰竭。",
                }
            )
        p_hi_prev, p_hi_curr = float(prev_win["high"].max()), float(curr_win["high"].max())
        d_hi_prev, d_hi_curr = float(prev_win["macd_dif"].max()), float(curr_win["macd_dif"].max())
        if p_hi_curr > p_hi_prev * 1.01 and d_hi_curr < d_hi_prev * 0.92 and d_hi_curr > 0:
            signals.append(
                {
                    "name": "MACD顶背离",
                    "signal": "偏空",
                    "detail": f"股价创阶段新高（{p_hi_curr:.2f} > {p_hi_prev:.2f}），但 MACD DIF 走低，谨防动能衰竭回落。",
                }
            )

    # 3. 经典双K与三K组合形态（吞没、锤子/流星、启明星/黄昏星、红三兵/三只乌鸦、跳空缺口、一阳穿三线）
    last = df.iloc[-1]
    prev = df.iloc[-2]
    prev2 = df.iloc[-3]
    o2, c2 = float(prev2["open"]), float(prev2["close"])
    o0, c0, h0, l0 = float(prev["open"]), float(prev["close"]), float(prev["high"]), float(prev["low"])
    o1, c1, h1, l1 = float(last["open"]), float(last["close"]), float(last["high"]), float(last["low"])
    body2, body0, body1 = abs(c2 - o2), abs(c0 - o0), abs(c1 - o1)
    upper1 = h1 - max(o1, c1)
    lower1 = min(o1, c1) - l1
    rng1 = max(h1 - l1, 1e-6)

    # 向上/向下跳空未回补缺口
    if l1 > h0 * 1.004:
        signals.append({"name": "向上跳空缺口", "signal": "偏多", "detail": f"今日最低价 {l1:.2f} 高于昨日最高 {h0:.2f}，形成向上突破跳空缺口。"})
    elif h1 < l0 * 0.996:
        signals.append({"name": "向下跳空缺口", "signal": "偏空", "detail": f"今日最高价 {h1:.2f} 低于昨日最低 {l0:.2f}，形成向下破位缺口。"})

    # 一阳穿三线 (MA5/10/20)
    if ma5 and ma10 and ma20 and c1 > o1:
        min_ma, max_ma = min(ma5, ma10, ma20), max(ma5, ma10, ma20)
        if o1 <= min_ma and c1 >= max_ma:
            signals.append({"name": "一阳穿三线", "signal": "偏多", "detail": f"单根阳线一举站上 MA5/10/20 三条均线（{min_ma:.2f}~{max_ma:.2f}），多头强力反攻。"})

    # 早晨之星(启明星) / 黄昏之星
    if c2 < o2 and body2 / max(c2, 1e-6) >= 0.02 and body0 <= body2 * 0.35 and c1 > o1 and c1 >= (o2 + c2) / 2.0:
        signals.append({"name": "早晨之星(启明星)", "signal": "偏多", "detail": "长阴后缩量星线企稳、第三日阳线收复失地，经典底部反转组合。"})
    elif c2 > o2 and body2 / max(c2, 1e-6) >= 0.02 and body0 <= body2 * 0.35 and c1 < o1 and c1 <= (o2 + c2) / 2.0:
        signals.append({"name": "黄昏之星", "signal": "偏空", "detail": "长阳后高位星线滞涨、第三日阴线杀跌，经典顶部反转警示。"})

    # 红三兵 / 三只乌鸦
    if (c2 > o2 and c0 > o0 and c1 > o1) and (c1 > c0 > c2) and (body1 / max(c1, 1e-6) >= 0.008):
        signals.append({"name": "红三兵连阳", "signal": "偏多", "detail": "连续三日重心稳步上移收阳，买盘持续推进。"})
    elif (c2 < o2 and c0 < o0 and c1 < o1) and (c1 < c0 < c2) and (body1 / max(c1, 1e-6) >= 0.008):
        signals.append({"name": "三连阴走弱", "signal": "偏空", "detail": "连续三日重心下移收阴，短线空头占优。"})

    # 吞没与锤头/射击之星
    if c0 < o0 and c1 > o1 and o1 <= c0 * 1.003 and c1 >= o0 * 0.997 and body1 > rng1 * 0.45:
        signals.append({"name": "看涨吞没(阳包阴)", "signal": "偏多", "detail": "最新阳线实体完全反包前日阴线，短线买盘强力承接。"})
    elif c0 > o0 and c1 < o1 and o1 >= c0 * 0.997 and c1 <= o0 * 0.997 and body1 > rng1 * 0.45:
        signals.append({"name": "看跌吞没(阴包阳)", "signal": "偏空", "detail": "最新阴线实体吞没前日阳线，短线抛压显著放大。"})
    elif lower1 >= body1 * 2.0 and upper1 <= body1 * 0.6 and rng1 / max(c1, 1e-6) >= 0.015:
        signals.append({"name": "长下影锤子线", "signal": "偏多", "detail": "盘中深幅探底后拉回留长下影，低位支撑承接有力。"})
    elif upper1 >= body1 * 2.0 and lower1 <= body1 * 0.6 and rng1 / max(c1, 1e-6) >= 0.015:
        signals.append({"name": "长上影射击之星", "signal": "偏空", "detail": "冲高遇阻回落留长上影，上方套牢或获利抛压较重。"})

    # 4. 放量突破 20 日平台 / 缩量回踩支撑 / 布林极度收口
    high20_prev = float(df["high"].iloc[-21:-1].max())
    vol5_avg = float(df["volume"].iloc[-6:-1].mean() or 1.0)
    vol_now = float(last["volume"] or 0.0)
    if price > high20_prev and vol_now > vol5_avg * 1.3:
        signals.append(
            {
                "name": "放量突破20日高点",
                "signal": "偏多",
                "detail": f"股价放量（{vol_now/vol5_avg:.1f}x 均量）突破近20日箱体上沿 {high20_prev:.2f}。",
            }
        )
    elif ma20 and abs(price - ma20) / ma20 <= 0.016 and ma60 and price > ma60 and vol_now < vol5_avg * 0.95:
        signals.append(
            {
                "name": "缩量回踩MA20",
                "signal": "偏多",
                "detail": f"股价缩量回踩 20 日生命线（{ma20:.2f}）且站稳 60 日线，属经典低吸形态。",
            }
        )
    if is_squeeze:
        signals.append(
            {
                "name": "布林极度收口(变盘)",
                "signal": "中性",
                "detail": "布林带带宽压缩至近半年极低分位，多空波动率收敛，即将选择突破方向。",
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


def _analyze_trend_story(
    df: pd.DataFrame,
    price: float,
    ma5: Optional[float],
    ma10: Optional[float],
    ma20: Optional[float],
    ma60: Optional[float],
    ma250: Optional[float],
    trend_status: str,
    boll_status: str,
    boll_pos: Optional[float],
    obv_status: str,
    vol_ratio: Optional[float],
    ret_5d: Optional[float],
    ret_20d: Optional[float],
    ret_60d: Optional[float],
    dist_high: Optional[float],
    dist_low: Optional[float],
    w52_high: float,
    w52_low: float,
) -> Dict[str, Any]:
    """生成短/中/长三周期 K 线走势结构与量价配合深度诊断。"""
    r20 = df.tail(20)
    hi20 = float(r20["high"].max()) if not r20.empty else price
    lo20 = float(r20["low"].min()) if not r20.empty else price
    pos20 = round((price - lo20) / (hi20 - lo20) * 100.0, 1) if hi20 > lo20 else 50.0

    r5 = df.tail(5)
    up5 = int((r5["close"] >= r5["open"]).sum()) if not r5.empty else 0
    dn5 = len(r5) - up5

    # 近10日 vs 前10日高低点重心结构
    r_prev10 = df.iloc[-20:-10] if len(df) >= 20 else df.iloc[: len(df) // 2]
    r_last10 = df.tail(10)
    hi_up = (not r_prev10.empty and not r_last10.empty and float(r_last10["high"].max()) > float(r_prev10["high"].max()))
    lo_up = (not r_prev10.empty and not r_last10.empty and float(r_last10["low"].min()) > float(r_prev10["low"].min()))
    if hi_up and lo_up:
        wave_struct = "高点抬高、低点抬高（标准上升波段）"
        st_lbl = "短线多头推进"
    elif (not hi_up) and (not lo_up):
        wave_struct = "高点下移、低点下移（短线回调寻底）"
        st_lbl = "短线震荡回落"
    elif hi_up and (not lo_up):
        wave_struct = "振幅扩大（冲高后回踩，多空分歧加大）"
        st_lbl = "宽幅震荡"
    else:
        wave_struct = "低点抬高、高点收敛（三角蓄势待变盘）"
        st_lbl = "收敛蓄势"

    r5_txt = f"{ret_5d:+.1f}%" if ret_5d is not None else "—"
    r20_txt = f"{ret_20d:+.1f}%" if ret_20d is not None else "—"
    r60_txt = f"{ret_60d:+.1f}%" if ret_60d is not None else "—"

    short_summary = (
        f"近5日收 {up5} 阳 {dn5} 阴（5日涨跌 {r5_txt}），20日波段箱体 {lo20:.2f} ~ {hi20:.2f}（当前位于箱体 {pos20:.0f}% 分位）。"
        f"结构上呈「{wave_struct}」"
        + (f"，现价高于 MA5({ma5:.2f})，短线买盘仍在主导。" if (ma5 and price >= ma5) else (f"，现价压在 MA5({ma5:.2f}) 下方，短线仍需消化抛压。" if ma5 else "。"))
    )

    # 中期（20~60日）
    ma20_slope = ""
    if len(df) >= 25 and df["ma20"].notna().iloc[-1] and df["ma20"].notna().iloc[-6]:
        m20_now = float(df["ma20"].iloc[-1])
        m20_prev = float(df["ma20"].iloc[-6])
        ma20_slope = "向上拐头" if m20_now > m20_prev * 1.003 else ("向下倾斜" if m20_now < m20_prev * 0.997 else "走平横盘")
    if ma20 and ma60:
        if price >= ma20 and ma20 >= ma60:
            mid_lbl = "中期多头通道"
        elif price >= ma60 and price < ma20:
            mid_lbl = "回踩生命线整理"
        elif price >= ma20 and price < ma60:
            mid_lbl = "底部反弹修复"
        else:
            mid_lbl = "中期弱势承压"
        mid_summary = (
            f"近20日涨跌 {r20_txt} / 近60日 {r60_txt}，20日生命线（{ma20:.2f}）正处于「{ma20_slope or '运行'}」状态。"
            f"当前股价{'站稳' if price >= ma20 else '跌破'} MA20 且{'位于' if price >= ma60 else '处于'} 60日决策线（{ma60:.2f}）{'上方' if price >= ma60 else '下方'}，"
            f"布林通道处于「{boll_status}」" + (f"（通道位置 {boll_pos:.0f}%）。" if boll_pos is not None else "。")
        )
    else:
        mid_lbl = trend_status
        mid_summary = f"近20日涨跌 {r20_txt}，趋势判定「{trend_status}」，布林带处于「{boll_status}」。"

    # 长期（120~250日）
    pos52 = round((price - w52_low) / (w52_high - w52_low) * 100.0, 1) if w52_high > w52_low else 50.0
    if ma250:
        above_250 = price >= ma250
        long_lbl = "牛熊线之上（长线偏多）" if above_250 else "年线下方（长线筑底/磨底）"
        long_summary = (
            f"现价{'高于' if above_250 else '低于'} MA250 年线（{ma250:.2f}）约 {(price-ma250)/ma250*100:+.1f}%，"
            f"处于近一年波动区间（{w52_low:.2f} ~ {w52_high:.2f}）的 {pos52:.0f}% 水位"
            f"（距52周高点 {dist_high:+.1f}% / 距低点 {dist_low:+.1f}%）。"
            + ("长期处于右侧大趋势保护中。" if above_250 else "长线仍需时间与成交量消化上方套牢盘。")
        )
    else:
        long_lbl = "中低位蓄势" if pos52 < 45 else "中高位运行"
        long_summary = f"处于近一年波动区间（{w52_low:.2f} ~ {w52_high:.2f}）的 {pos52:.0f}% 水位（距52周高点 {dist_high:+.1f}%）。"

    # 量价关系深度诊断
    r10 = df.tail(10)
    up_vols = r10.loc[r10["close"] >= r10["open"], "volume"].dropna()
    dn_vols = r10.loc[r10["close"] < r10["open"], "volume"].dropna()
    up_v = float(up_vols.mean()) if not up_vols.empty else 0.0
    dn_v = float(dn_vols.mean()) if not dn_vols.empty else 0.0
    vr_txt = f"{vol_ratio:.2f}x" if vol_ratio is not None else "—"
    if up_v > 0 and dn_v > 0:
        if up_v >= dn_v * 1.25:
            vp_diag = f"健康量价（近10日阳线均量是阴线的 {up_v/dn_v:.2f} 倍，上涨放量、回调缩量惜售；今日量比 {vr_txt}，{obv_status}）。"
        elif dn_v >= up_v * 1.25:
            vp_diag = f"量价偏弱（近10日阴线均量高于阳线，下跌带量、反弹乏力；今日量比 {vr_txt}，{obv_status}）。"
        else:
            vp_diag = f"量价平衡（近10日涨跌成交量基本持平；今日量比 {vr_txt}，{obv_status}）。"
    else:
        vp_diag = f"今日5日量比 {vr_txt}，{obv_status}。"

    return {
        "short_term": {"label": st_lbl, "summary": short_summary, "high_20": round(hi20, 2), "low_20": round(lo20, 2), "pos_20_pct": pos20},
        "mid_term": {"label": mid_lbl, "summary": mid_summary},
        "long_term": {"label": long_lbl, "summary": long_summary, "pos_52w_pct": pos52},
        "volume_price_diag": vp_diag,
    }


def _build_beginner_guide(
    price: float,
    candle_desc: str,
    vol_ratio: Optional[float],
    ma5: Optional[float],
    ma10: Optional[float],
    ma20: Optional[float],
    ma60: Optional[float],
    ma250: Optional[float],
    trend_status: str,
    bias20: Optional[float],
    macd_signal: str,
    macd_hist_trend: str,
    macd_cross_days: Optional[int],
    kdj_signal: str,
    kdj_j: Optional[float],
    rsi14: Optional[float],
    boll_status: str,
    obv_status: str,
    chip_profile: Dict[str, Any],
    support_levels: List[float],
    resistance_levels: List[float],
    patterns: List[Dict[str, str]],
) -> List[Dict[str, str]]:
    """结合本股真实实时指标，为新手生成 4 堂手把手看图实战教学。"""
    sup1 = f"{support_levels[0]:.2f}" if support_levels else "近期低点"
    res1 = f"{resistance_levels[0]:.2f}" if resistance_levels else "前期高点"
    vr = vol_ratio if vol_ratio is not None else 1.0
    vol_lesson = (
        f"量比 {vr:.2f}（≥1.5 算放量，≤0.7 算缩量）。"
        + ("今天属于「缩量」，如果是下跌通常说明恐慌盘没怎么割肉、抛压有限，反而容易砸出阶段低点；" if vr <= 0.75 else
           ("今天属于「放量」，代表资金交投剧烈，放量上涨是真突破，放量长阴或长上影则要防出货；" if vr >= 1.5 else
            "今天成交量处于正常换手水平，重点看 K 线收在均线之上还是之下；"))
        + f"同时当前 {obv_status}。"
    )
    pat_names = "、".join(p["name"] for p in patterns[:2] if p.get("name") != "常态震荡运行") or "常规震荡 K 线"

    # 第2课：均线
    ma20_txt = f"{ma20:.2f}" if ma20 else "—"
    ma250_txt = f"{ma250:.2f}" if ma250 else "—"
    b20_txt = f"{bias20:+.1f}%" if bias20 is not None else "—"
    if trend_status == "多头排列":
        ma_con = "均线多头排列（短中长期成本线依次向上托举）"
        ma_tip = f"顺势做多思路：只要股价回踩不破 20 日生命线（{ma20_txt}），每次缩量回调反而是比较舒服的低吸上车点。"
    elif trend_status == "空头排列":
        ma_con = "均线空头排列（上方均线层层压制）"
        ma_tip = f"管住手防接飞刀：别因为跌了就急着抄底，至少等股价重新放量站上 5/10 日线或出现明确底背离后再试探。"
    else:
        ma_con = f"{trend_status}（多空正在均线附近拉锯）"
        ma_tip = f"以 20 日生命线（{ma20_txt}）为强弱分界：站上且 20 日线拐头向上才算走强，跌破且反抽不过则偏弱。"

    # 第3课：MACD + KDJ
    cross_txt = f"（已持续 {abs(macd_cross_days)} 个交易日）" if macd_cross_days else ""
    j_val = kdj_j if kdj_j is not None else 50.0
    r_val = rsi14 if rsi14 is not None else 50.0
    if j_val < 15 or r_val <= 35:
        osc_tip = f"KDJ 的 J 值已降至 {j_val:.1f}（一般 J<0 或 RSI<35 代表短线跌过头了），就像弹簧压到底容易弹一下，但要等一根阳线确认企稳再动手。"
    elif j_val > 90 or r_val >= 70:
        osc_tip = f"KDJ 的 J 值高达 {j_val:.1f}、RSI 达 {r_val:.1f}（进入超买过热区），好比汽车踩油门到红线，此时千万别追高，耐心等回踩冷却。"
    else:
        osc_tip = f"J 值 {j_val:.1f}、RSI {r_val:.1f} 都在 20~80 常态区，主要顺着 MACD 方向（当前「{macd_signal}」{cross_txt}）和红绿柱动能「{macd_hist_trend}」做节奏。"

    # 第4课：筹码 + 布林带 + 止损
    wr = chip_profile.get("winner_ratio_pct")
    poc = chip_profile.get("poc_price")
    chip_str = f"当前市场平均获利盘约 {wr:.1f}%、主力筹码密集峰在 {poc:.2f}" if (wr is not None and poc is not None) else "筹码集中度中性"
    if wr is not None and wr <= 25:
        chip_tip = f"现在只有 {wr:.0f}% 的人赚钱，上方套牢盘多，股价一旦反弹到筹码峰（{poc:.2f}）或第一阻力 {res1} 附近容易遇到解套抛压，短线适合见好就收。"
    elif wr is not None and wr >= 80:
        chip_tip = f"现在 {wr:.0f}% 的人都处于盈利状态，趋势很强，但也意味着大家随时可能获利了结；把第一支撑 {sup1} 当作移动止盈线，跌破就锁住利润。"
    else:
        chip_tip = f"{chip_str}，筹码换手比较健康。记住铁律：买前先设好第一支撑位 {sup1} 下方的止损，跌破认错，永远不让短线亏损拖成深套。"

    return [
        {
            "lesson": "第 1 课 · 看懂 K 线与成交量",
            "conclusion": f"今日 K 线为「{candle_desc}」，形态捕捉：「{pat_names}」",
            "how_to_read": f"K 线实体看多空胜负（阳线买方赢、阴线卖方赢），上下影线看盘中试探遇阻或探底承接。{vol_lesson}",
            "action_tip": "口诀：上涨要放量才稳，回调要缩量才安全；无量反弹难走远，缩量急跌易出买点。",
        },
        {
            "lesson": "第 2 课 · 用均线系统找方向",
            "conclusion": f"{ma_con}｜20日乖离率 {b20_txt}",
            "how_to_read": f"新手盯住三条线就够了：MA5/10（短线强弱）、MA20={ma20_txt}（波段生命线）、MA250={ma250_txt}（年线牛熊分界）。当前现价 {price:.2f}，偏离 MA20 达 {b20_txt}（超过 +15% 绝对不追高）。",
            "action_tip": ma_tip,
        },
        {
            "lesson": "第 3 课 · MACD 看大势，KDJ 找拐点",
            "conclusion": f"MACD「{macd_signal}」· {macd_hist_trend} ｜ KDJ「{kdj_signal}」",
            "how_to_read": "MACD 管波段趋势：零轴上方金叉最强，零轴下方金叉多为超跌反弹；红柱放大=多头加速，红柱缩短=涨不动了要歇一歇。KDJ/RSI 管短线温度：J<0 或 RSI<35 是超跌区，J>100 或 RSI>70 是过热区。",
            "action_tip": osc_tip,
        },
        {
            "lesson": "第 4 课 · 布林带、筹码与止损铁律",
            "conclusion": f"布林通道「{boll_status}」｜支撑 {sup1} / 阻力 {res1}",
            "how_to_read": f"布林带收口到极致代表快变盘选方向；突破上轨代表极强但也容易回踩。{chip_str}。",
            "action_tip": chip_tip,
        },
    ]


def _run_signal_backtest(df: pd.DataFrame) -> Dict[str, Any]:
    """基于本股近 1~1.5 年实盘日 K 线，对 4 类买卖技术信号执行独立无未来函数前瞻收益回测。"""
    n = len(df)
    if n < 60:
        return {}
    c = df["close"].to_numpy(dtype=float)
    ma5 = df["ma5"].to_numpy(dtype=float)
    ma20 = df["ma20"].to_numpy(dtype=float)
    dif = df["macd_dif"].to_numpy(dtype=float)
    dea = df["macd_dea"].to_numpy(dtype=float)
    kdj_j = df["kdj_j"].to_numpy(dtype=float)
    rsi = df["rsi14"].to_numpy(dtype=float)
    bias20 = np.where((ma20 > 0) & np.isfinite(ma20), (c - ma20) / ma20 * 100.0, np.nan)

    def _eval_mask(cond_arr: np.ndarray, horizon: int = 10, cooldown: int = 5) -> Dict[str, Any]:
        rets: List[float] = []
        last_idx = -999
        for i in range(25, n - horizon):
            if i - last_idx < cooldown:
                continue
            if cond_arr[i] and c[i] > 0 and c[i + horizon] > 0:
                rets.append((c[i + horizon] - c[i]) / c[i] * 100.0)
                last_idx = i
        if not rets:
            return {"count": 0, "win_rate_pct": None, "avg_ret_pct": None}
        wins = sum(1 for x in rets if x > 0)
        return {
            "count": len(rets),
            "win_rate_pct": round(wins / len(rets) * 100.0, 1),
            "avg_ret_pct": round(float(np.mean(rets)), 2),
        }

    c_ma20 = (ma5 > ma20) & (bias20 >= -3.0) & (bias20 <= 4.0)
    c_kdj = np.isfinite(kdj_j) & (kdj_j < 10.0)
    prev_dif = np.roll(dif, 1)
    prev_dea = np.roll(dea, 1)
    c_macd = (dif > dea) & (prev_dif <= prev_dea)
    c_macd[0] = False
    c_overheat = ((np.isfinite(bias20) & (bias20 >= 14.0)) | (np.isfinite(rsi) & (rsi >= 75.0)))

    strat_defs = [
        ("均线多头回踩MA20", c_ma20, 10),
        ("KDJ极度超卖(J<10)", c_kdj, 10),
        ("MACD金叉买点", c_macd, 10),
    ]
    rows: List[Dict[str, Any]] = []
    for name, mask, h in strat_defs:
        r10 = _eval_mask(mask, horizon=h, cooldown=5)
        r5 = _eval_mask(mask, horizon=5, cooldown=5)
        rows.append(
            {
                "name": name,
                "count": r10["count"],
                "win_5d_pct": r5["win_rate_pct"],
                "avg_5d_pct": r5["avg_ret_pct"],
                "win_10d_pct": r10["win_rate_pct"],
                "avg_10d_pct": r10["avg_ret_pct"],
            }
        )

    oh_5 = _eval_mask(c_overheat, horizon=5, cooldown=5)
    oh_10 = _eval_mask(c_overheat, horizon=10, cooldown=5)
    oh_drop_prob = round(100.0 - oh_5["win_rate_pct"], 1) if oh_5["win_rate_pct"] is not None else None
    rows.append(
        {
            "name": "短线过热追高(BIAS20≥14/RSI≥75)",
            "count": oh_5["count"],
            "win_5d_pct": oh_5["win_rate_pct"],
            "avg_5d_pct": oh_5["avg_ret_pct"],
            "win_10d_pct": oh_10["win_rate_pct"],
            "avg_10d_pct": oh_10["avg_ret_pct"],
            "drop_5d_prob_pct": oh_drop_prob,
            "is_warning": True,
        }
    )

    valid_buy = [x for x in rows[:3] if x["count"] >= 3 and x["win_10d_pct"] is not None]
    best = max(valid_buy, key=lambda x: (x["win_10d_pct"] or 0.0, x["avg_10d_pct"] or -99.0)) if valid_buy else None

    return {
        "sample_days": n,
        "best_strategy": best["name"] if best else "",
        "best_win_10d_pct": best["win_10d_pct"] if best else None,
        "best_avg_10d_pct": best["avg_10d_pct"] if best else None,
        "best_count": best["count"] if best else 0,
        "overheat_count": oh_5["count"],
        "overheat_drop_5d_prob_pct": oh_drop_prob,
        "strategies": rows,
    }
