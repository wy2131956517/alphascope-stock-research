"""Self-Evolving 交易进化引擎（A 股日线/波段原生适配版）。

借鉴 Self-Evolving_Trader 的核心工程优点，全部保证零前视泄漏与确定性可复现：
1. 五类市场周期状态机 + 铁丝网（barbwire）过滤：极速上涨 / 极速下跌 / 上涨通道 / 下跌通道 / 震荡区间；
2. TP1 半仓锁利 + TP2 原止损扛波段 + ATR/盈亏比最小空间硬护栏；
3. 三重障碍交易体检（MFE_R / MAE_R / mfe_bar / hold_to_time_R / tp1_half_exit_R 反事实对比）；
4. 结构化经验卡库（按 周期×盈亏 45→30 信息量压缩归档 + ±3 天防重叠相似度检索）；
5. 硬风控闸门评估（Kill Switch / 日亏 -2.5% 熔断 / 连亏 ≥3 降仓提示 / 深回撤预警）。
"""

from __future__ import annotations

import gzip
import json
import math
import os
import pickle
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple, Union
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from ..utils.fs import atomic_write_json

CN_TZ = ZoneInfo("Asia/Shanghai")

REGIMES: Tuple[str, ...] = ("极速上涨", "极速下跌", "上涨通道", "下跌通道", "震荡区间")
BARS_DEFAULT_REL = "backtest/market_store/bars.parquet"


def _sf(v: Any, default: Optional[float] = None) -> Optional[float]:
    try:
        if v is None or v == "":
            return default
        x = float(v)
        return x if math.isfinite(x) else default
    except (TypeError, ValueError):
        return default


def _rn(v: Optional[float], nd: int = 2) -> Optional[float]:
    if v is None or not math.isfinite(v):
        return None
    return round(float(v), nd)


def _bars_to_arrays(
    bars: Union[pd.DataFrame, Sequence[Dict[str, Any]]]
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """把 DataFrame 或 dict 列表归一化为 (open, high, low, close) float64 数组。"""
    if isinstance(bars, pd.DataFrame):
        df = bars
        if df.empty:
            empty = np.array([], dtype=float)
            return empty, empty, empty, empty
        high = pd.to_numeric(df["high"], errors="coerce").to_numpy(dtype=float)
        low = pd.to_numeric(df["low"], errors="coerce").to_numpy(dtype=float)
        close = pd.to_numeric(df["close"], errors="coerce").to_numpy(dtype=float)
        if "open" in df.columns:
            op = pd.to_numeric(df["open"], errors="coerce").to_numpy(dtype=float)
        else:
            op = close.copy()
        valid = np.isfinite(high) & np.isfinite(low) & np.isfinite(close) & (close > 0)
        return np.where(np.isfinite(op) & (op > 0), op, close)[valid], high[valid], low[valid], close[valid]

    ops, hs, ls, cs = [], [], [], []
    for r in bars or []:
        c = _sf(r.get("close"))
        h = _sf(r.get("high"))
        l = _sf(r.get("low"))
        if c is None or h is None or l is None or c <= 0:
            continue
        o = _sf(r.get("open"), c)
        ops.append(o if o and o > 0 else c)
        hs.append(h)
        ls.append(l)
        cs.append(c)
    return (
        np.asarray(ops, dtype=float),
        np.asarray(hs, dtype=float),
        np.asarray(ls, dtype=float),
        np.asarray(cs, dtype=float),
    )


def _calc_atr14(high: np.ndarray, low: np.ndarray, close: np.ndarray) -> Optional[float]:
    n = len(close)
    if n < 2:
        return None
    prev_c = np.concatenate([[close[0]], close[:-1]])
    tr = np.maximum.reduce([high - low, np.abs(high - prev_c), np.abs(low - prev_c)])
    if n < 15:
        val = float(np.mean(tr[1:])) if n > 1 else float(tr[0])
    else:
        val = float(np.mean(tr[-14:]))
    return val if math.isfinite(val) and val > 0 else None


def _calc_ema20(close: np.ndarray) -> float:
    span = min(20, len(close))
    alpha = 2.0 / (span + 1.0)
    ema = float(close[0])
    for c in close[1:]:
        ema = alpha * float(c) + (1.0 - alpha) * ema
    return ema


def _calc_log_r2(close: np.ndarray) -> Tuple[float, float]:
    n = len(close)
    if n < 5:
        return 0.0, 0.0
    y = np.log(np.maximum(close, 1e-8))
    x = np.arange(n, dtype=float)
    xm = x - x.mean()
    ym = y - y.mean()
    denom = float(np.sum(xm * xm))
    if denom <= 1e-12:
        return 0.0, 0.0
    slope = float(np.sum(xm * ym) / denom)
    y_hat = y.mean() + slope * xm
    ss_tot = float(np.sum(ym * ym))
    if ss_tot <= 1e-12:
        return slope, 0.0
    ss_res = float(np.sum((y - y_hat) ** 2))
    r2 = max(0.0, min(1.0, 1.0 - ss_res / ss_tot))
    return slope, r2


# ------------------------------------------------------------------ 1. 五类市场周期 + 铁丝网过滤

def classify_market_regime(bars: Union[pd.DataFrame, Sequence[Dict[str, Any]]]) -> Dict[str, Any]:
    """仅使用传入 K 线（调用方须保证截至决策日）判定五类市场周期与铁丝网状态。"""
    _, high, low, close = _bars_to_arrays(bars)
    n = len(close)
    if n < 20:
        return {
            "cycle": "数据不足",
            "is_barbwire": False,
            "skip_recommended": False,
            "action_hint": "样本不足 20 根日线，仅参考基本面与人工复核。",
            "features": {
                "ret20_pct": None,
                "bias20_pct": None,
                "atr_pct": None,
                "range20_atr": None,
                "r2_20": None,
            },
        }

    c_last = float(close[-1])
    c_20 = float(close[-20])
    ret20 = (c_last / c_20 - 1.0) if c_20 > 0 else 0.0
    ema20 = _calc_ema20(close[-60:] if n >= 60 else close)
    bias20 = (c_last / ema20 - 1.0) if ema20 > 0 else 0.0
    atr14 = _calc_atr14(high, low, close) or max(c_last * 0.015, 1e-6)
    atr_pct = atr14 / c_last * 100.0
    range20 = float(np.max(high[-20:]) - np.min(low[-20:]))
    range20_atr = range20 / max(atr14, 1e-6)
    _, r2_20 = _calc_log_r2(close[-20:])

    if ret20 >= 0.14 and c_last > ema20 and r2_20 >= 0.55:
        cycle = "极速上涨"
        hint = "趋势极强但严禁高位追市价单，只考虑回踩 EMA20/买区承接，防加速后急回撤。"
    elif ret20 <= -0.12 and c_last < ema20 and r2_20 >= 0.50:
        cycle = "极速下跌"
        hint = "主跌加速阶段，不盲目抄底接飞刀，等放量止跌与站回 EMA20 再评估。"
    elif ret20 >= 0.04 and c_last >= ema20:
        cycle = "上涨通道"
        hint = "多头通道结构健康，优先回踩区间下沿分批低吸，持有期按 TP1/TP2 梯次锁利。"
    elif ret20 <= -0.04 and c_last <= ema20:
        cycle = "下跌通道"
        hint = "重心下移通道，控制仓位与反抽高抛，无右侧确认信号前少开新仓。"
    else:
        cycle = "震荡区间"
        hint = "箱体震荡结构，严格低吸高抛；避免在区间中轴追单。"

    is_barbwire = bool(cycle == "震荡区间" and range20_atr < 3.0 and abs(ret20) < 0.06)
    if is_barbwire:
        hint = "铁丝网窄幅震荡（20日振幅 < 3×ATR），易反复扫损，建议 skip 观望等突破确认。"

    return {
        "cycle": cycle,
        "is_barbwire": is_barbwire,
        "skip_recommended": is_barbwire,
        "action_hint": hint,
        "features": {
            "ret20_pct": _rn(ret20 * 100.0, 2),
            "bias20_pct": _rn(bias20 * 100.0, 2),
            "atr_pct": _rn(atr_pct, 2),
            "range20_atr": _rn(range20_atr, 2),
            "r2_20": _rn(r2_20, 3),
        },
    }


# ------------------------------------------------------------------ 2. TP1 半仓锁利 + TP2 扛波段 + 护栏

def build_exit_plan(
    entry: float,
    stop_loss: float,
    atr14: float,
    target_price: Optional[float] = None,
    market: str = "A",
    min_tp1_atr: float = 2.5,
    rr_tp1_floor: float = 1.2,
    rr_tp2_mult: float = 2.5,
) -> Dict[str, Any]:
    """构建 TP1 半仓锁利 + TP2 原止损扛波段的结构化出场计划与 ATR/盈亏比护栏。"""
    nd = 3 if market == "HK" else 2
    e = _sf(entry, 0.0) or 0.0
    if e <= 0:
        return {"ok": False, "gate_ok": False, "gate_reason": "入场价无效"}

    atr = _sf(atr14)
    if atr is None or atr <= 0:
        atr = e * 0.025

    sl = _sf(stop_loss, 0.0) or 0.0
    if sl <= 0 or sl >= e:
        sl = e - 2.0 * atr
    risk = max(e - sl, 1e-6)

    min_tp1 = e + min_tp1_atr * atr
    tp1 = max(e + rr_tp1_floor * risk, min_tp1)
    tp_ref = _sf(target_price)
    tp2 = max(tp_ref or 0.0, e + rr_tp2_mult * risk, tp1 + 1.5 * atr)

    tp1_r = round(tp1, nd)
    tp2_r = round(tp2, nd)
    sl_r = round(sl, nd)
    e_r = round(e, nd)

    tp1_atr_mult = (tp1 - e) / max(atr, 1e-6)
    rr_tp1 = (tp1 - e) / risk
    rr_tp2 = (tp2 - e) / risk

    gate_ok = True
    gate_reason = "满足 TP1 最小空间（≥2.5×ATR）与盈亏比（≥1.0）护栏。"
    if tp_ref is not None and tp_ref > 0:
        raw_rr = (tp_ref - e) / risk
        if tp_ref < min_tp1 or raw_rr < 1.0:
            gate_ok = False
            gate_reason = "目标空间不足 2.5×ATR 或盈亏比 < 1.0，建议观望或等更低回踩"

    return {
        "ok": True,
        "entry": e_r,
        "stop_loss": sl_r,
        "risk_per_share": round(risk, nd),
        "risk_pct": _rn(risk / e * 100.0, 2),
        "tp1_price": tp1_r,
        "tp1_pct": _rn((tp1 - e) / e * 100.0, 2),
        "tp1_sell_ratio": 0.5,
        "tp2_price": tp2_r,
        "tp2_pct": _rn((tp2 - e) / e * 100.0, 2),
        "tp2_sell_ratio": 0.5,
        "rr_tp1": _rn(rr_tp1, 2),
        "rr_tp2": _rn(rr_tp2, 2),
        "tp1_atr_mult": _rn(tp1_atr_mult, 2),
        "gate_ok": gate_ok,
        "gate_reason": gate_reason,
        "rule_summary": f"到 TP1 ({tp1_r}) 平 50% 锁利；剩余 50% 保持原止损 ({sl_r}) 扛到 TP2 ({tp2_r})。",
    }


# ------------------------------------------------------------------ 3. 三重障碍交易体检 + TP1 反事实仿真

def _simulate_tp1_half_exit(
    bars_slice: pd.DataFrame,
    entry_px: float,
    r_price: float,
    sl_mult: float = 1.0,
    tp1_mult: float = 1.2,
    tp2_mult: float = 2.5,
) -> Tuple[float, str]:
    """逐日按 OHLC 保守仿真：同日先判止损（除非开盘直接越过止盈）。"""
    sl_px = entry_px - sl_mult * r_price
    tp1_px = entry_px + tp1_mult * r_price
    tp2_px = entry_px + tp2_mult * r_price

    if bars_slice.empty or r_price <= 0:
        return 0.0, "TIME_EXIT"

    tp1_hit = False
    for idx in range(len(bars_slice)):
        row = bars_slice.iloc[idx]
        op = _sf(row.get("open"), entry_px) or entry_px
        hi = _sf(row.get("high"), op) or op
        lo = _sf(row.get("low"), op) or op

        if not tp1_hit:
            # 开盘跳空越过止盈
            if op >= tp2_px:
                return round(0.5 * tp1_mult + 0.5 * tp2_mult, 3), "TP2_HIT"
            if op >= tp1_px:
                tp1_hit = True
                if hi >= tp2_px:
                    return round(0.5 * tp1_mult + 0.5 * tp2_mult, 3), "TP2_HIT"
                if lo <= sl_px:
                    return round(0.5 * tp1_mult - 0.5 * sl_mult, 3), "TP1_THEN_SL"
                continue
            # 同日保守原则：止损优先
            if lo <= sl_px:
                return round(-sl_mult, 3), "SL_HIT"
            if hi >= tp2_px:
                return round(0.5 * tp1_mult + 0.5 * tp2_mult, 3), "TP2_HIT"
            if hi >= tp1_px:
                tp1_hit = True
        else:
            if op >= tp2_px:
                return round(0.5 * tp1_mult + 0.5 * tp2_mult, 3), "TP2_HIT"
            # 剩半仓保持原止损扛到 TP2
            if lo <= sl_px:
                return round(0.5 * tp1_mult - 0.5 * sl_mult, 3), "TP1_THEN_SL"
            if hi >= tp2_px:
                return round(0.5 * tp1_mult + 0.5 * tp2_mult, 3), "TP2_HIT"

    last_close = _sf(bars_slice.iloc[-1].get("close"), entry_px) or entry_px
    rem_r = (last_close - entry_px) / r_price
    if tp1_hit:
        return round(0.5 * tp1_mult + 0.5 * rem_r, 3), "TP1_HIT"
    return round(rem_r, 3), "TIME_EXIT"


def analyze_trade_triple_barrier(
    trade: Dict[str, Any],
    sym_bars: pd.DataFrame,
    stop_ratio: float = 0.09,
    post_window: int = 20,
) -> Optional[Dict[str, Any]]:
    """对单笔已平仓 SELL 交易做三重障碍体检与反事实 TP1 半仓仿真（严格防前视）。"""
    if sym_bars is None or sym_bars.empty:
        return None
    dates = sym_bars["trade_date"].astype(str).tolist()
    exit_date = str(trade.get("date") or "")
    if not exit_date:
        return None

    # 定位 <= exit_date 的最近交易日
    exit_i = -1
    for idx, d in enumerate(dates):
        if d == exit_date:
            exit_i = idx
            break
        if d < exit_date:
            exit_i = idx
        else:
            break
    if exit_i < 1:
        return None

    # 优先使用真实成交记录中的 entry_date 定位入场交易日；缺失时再退回 hold_days 估算
    entry_date_raw = str(trade.get("entry_date") or "").strip()[:10]
    entry_i = -1
    if entry_date_raw:
        for idx, d in enumerate(dates):
            if d == entry_date_raw:
                entry_i = idx
                break
            if d < entry_date_raw:
                entry_i = idx
            else:
                break
    if entry_i < 0 or entry_i >= exit_i:
        hold_days = int(_sf(trade.get("hold_days"), 5) or 5)
        entry_i = max(0, exit_i - max(1, hold_days))
        if entry_i >= exit_i:
            entry_i = max(0, exit_i - 1)

    # 入场周期与特征严格只看 <= entry_i 数据（零前视泄漏）
    entry_hist = sym_bars.iloc[: entry_i + 1]
    regime_info = classify_market_regime(entry_hist)

    exit_px = _sf(trade.get("price"))
    if exit_px is None or exit_px <= 0:
        exit_px = _sf(sym_bars.iloc[exit_i].get("close"), 0.0) or 0.0
    if exit_px <= 0:
        return None

    pnl_pct = _sf(trade.get("pnl_pct"))
    if pnl_pct is not None and pnl_pct > -99.0:
        entry_px = exit_px / (1.0 + pnl_pct / 100.0)
    else:
        entry_px = _sf(sym_bars.iloc[entry_i].get("open"), 0.0) or _sf(sym_bars.iloc[entry_i].get("close"), 0.0) or exit_px
        pnl_pct = (exit_px / entry_px - 1.0) * 100.0 if entry_px > 0 else 0.0

    atr_pct = _sf((regime_info.get("features") or {}).get("atr_pct"), 2.5) or 2.5
    risk_pct = max(float(stop_ratio or 0.09), 2.0 * atr_pct / 100.0, 0.04)
    r_price = max(entry_px * risk_pct, 1e-6)

    hold_slice = sym_bars.iloc[entry_i : exit_i + 1]
    hold_hi = float(pd.to_numeric(hold_slice["high"], errors="coerce").max())
    hold_lo = float(pd.to_numeric(hold_slice["low"], errors="coerce").min())
    hi_vals = pd.to_numeric(hold_slice["high"], errors="coerce").to_numpy(dtype=float)
    mfe_bar = int(np.nanargmax(hi_vals)) if len(hi_vals) and np.isfinite(hi_vals).any() else 0

    realized_r = (exit_px - entry_px) / r_price
    mfe_r = (hold_hi - entry_px) / r_price
    mae_r = (hold_lo - entry_px) / r_price

    ext_end = min(len(sym_bars) - 1, exit_i + max(1, int(post_window)))
    ext_slice = sym_bars.iloc[entry_i : ext_end + 1]
    post_close = _sf(ext_slice.iloc[-1].get("close"), exit_px) or exit_px
    hold_to_time_r = (post_close - entry_px) / r_price
    post_hi = float(pd.to_numeric(ext_slice["high"], errors="coerce").max())
    post_mfe_r = (post_hi - entry_px) / r_price

    # 反事实出场仿真（从入场次日起按 OHLC 推进至延展窗末尾）
    sim_slice = sym_bars.iloc[min(entry_i + 1, ext_end) : ext_end + 1]
    tp1_half_r, tb_label = _simulate_tp1_half_exit(sim_slice, entry_px, r_price)

    # 诊断类别与可执行教训
    if regime_info.get("is_barbwire") and realized_r < 0:
        diag = "铁丝网追高"
        lesson = "窄幅铁丝网震荡易反复扫损，同类形态优先 skip 等待突破确认。"
    elif realized_r < -0.5 and hold_to_time_r > 0.5:
        diag = "止损偏紧被洗"
        lesson = f"出场后 20 日反弹至 {hold_to_time_r:+.2f}R，可参考 2×ATR 动态止损防日内噪音洗盘。"
    elif mfe_r >= 1.0 and (mfe_r - realized_r) >= 0.9:
        diag = "浮盈大幅回吐"
        lesson = f"盘中最高曾达 +{mfe_r:.2f}R 但落袋 {realized_r:+.2f}R，启用 TP1 半仓锁利可大幅平滑回撤。"
    elif realized_r >= 0 and (post_mfe_r - realized_r) >= 1.2:
        diag = "止盈卖飞"
        lesson = f"离场后延展最高达 +{post_mfe_r:.2f}R，剩余半仓保留原止损扛 TP2 更易吃足主升波段。"
    else:
        diag = "纪律达标"
        lesson = "按既定风险与出场纪律执行，无明显早卖或抗单偏差。"

    if tb_label == "TIME_EXIT" and mfe_r >= 1.0 and realized_r < 0.8:
        tb_label = "EARLY_EXIT"

    return {
        "strategy_id": str(trade.get("strategy_id") or ""),
        "strategy_name": str(trade.get("strategy_name") or trade.get("strategy_id") or ""),
        "code": str(trade.get("code") or ""),
        "name": str(trade.get("name") or trade.get("code") or ""),
        "entry_date": dates[entry_i],
        "exit_date": dates[exit_i],
        "hold_days": int(exit_i - entry_i),
        "entry_price": _rn(entry_px, 3),
        "exit_price": _rn(exit_px, 3),
        "pnl_pct": _rn(pnl_pct, 2),
        "side": "win" if realized_r > 0 else "loss",
        "regime": regime_info["cycle"],
        "is_barbwire": bool(regime_info["is_barbwire"]),
        "features": regime_info["features"],
        "risk_pct": _rn(risk_pct * 100.0, 2),
        "realized_R": _rn(realized_r, 3),
        "mfe_R": _rn(mfe_r, 3),
        "mae_R": _rn(mae_r, 3),
        "mfe_bar": int(mfe_bar),
        "hold_to_time_R": _rn(hold_to_time_r, 3),
        "post_mfe_R": _rn(post_mfe_r, 3),
        "tp1_half_exit_R": _rn(tp1_half_r, 3),
        "tb_label": tb_label,
        "diagnosis_tag": diag,
        "lesson": lesson,
        "report_href": str(trade.get("report_href") or ""),
    }


# ------------------------------------------------------------------ 4. 经验卡压缩与相似度检索

def _card_info_score(card: Dict[str, Any]) -> float:
    r = abs(_sf(card.get("realized_R"), 0.0) or 0.0)
    mfe = _sf(card.get("mfe_R"), 0.0) or 0.0
    real = _sf(card.get("realized_R"), 0.0) or 0.0
    return r + 0.5 * abs(mfe - real)


def compress_cards(
    cards: Sequence[Dict[str, Any]],
    trigger: int = 45,
    keep: int = 30,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """按 (regime, side) 分组，单侧达到 trigger 时保留信息量最高的 keep 张，其余归档。"""
    groups: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    for c in cards:
        key = (str(c.get("regime") or "震荡区间"), str(c.get("side") or "loss"))
        groups[key].append(dict(c))

    kept: List[Dict[str, Any]] = []
    archived: List[Dict[str, Any]] = []
    for _key, items in groups.items():
        items.sort(key=lambda x: (-_card_info_score(x), str(x.get("exit_date") or "")))
        if len(items) >= trigger:
            kept.extend(items[:keep])
            archived.extend(items[keep:])
        else:
            kept.extend(items)
    kept.sort(key=lambda x: str(x.get("exit_date") or ""), reverse=True)
    archived.sort(key=lambda x: str(x.get("exit_date") or ""), reverse=True)
    return kept, archived


def _parse_iso_date(s: Optional[str]) -> Optional[datetime]:
    if not s:
        return None
    try:
        return datetime.strptime(str(s)[:10], "%Y-%m-%d")
    except ValueError:
        return None


def retrieve_similar_cards(
    regime: str,
    features: Dict[str, Any],
    cards: Sequence[Dict[str, Any]],
    as_of: Optional[str] = None,
    exclude_overlap_days: int = 3,
    k_win: int = 2,
    k_loss: int = 2,
) -> Dict[str, List[Dict[str, Any]]]:
    """按市场周期筛选，排除 as_of 前后 N 天重叠防泄漏，返回最相似盈利/教训卡。"""
    target_dt = _parse_iso_date(as_of)
    scales = (("bias20_pct", 5.0), ("ret20_pct", 10.0), ("atr_pct", 1.5), ("range20_atr", 2.0))

    wins: List[Tuple[float, Dict[str, Any]]] = []
    losses: List[Tuple[float, Dict[str, Any]]] = []
    for c in cards:
        if str(c.get("regime") or "") != str(regime):
            continue
        if target_dt is not None and exclude_overlap_days > 0:
            c_dt = _parse_iso_date(c.get("exit_date") or c.get("entry_date"))
            if c_dt is not None and abs((c_dt - target_dt).days) <= exclude_overlap_days:
                continue
        cf = c.get("features") or {}
        dist_sq = 0.0
        used = 0
        for key, sc in scales:
            a = _sf(features.get(key))
            b = _sf(cf.get(key))
            if a is not None and b is not None:
                dist_sq += ((a - b) / sc) ** 2
                used += 1
        dist = math.sqrt(dist_sq / used) if used else 99.0
        item = dict(c)
        item["similarity_dist"] = round(dist, 3)
        if c.get("side") == "win":
            wins.append((dist, item))
        else:
            losses.append((dist, item))

    wins.sort(key=lambda x: x[0])
    losses.sort(key=lambda x: x[0])
    return {
        "wins": [x[1] for x in wins[:k_win]],
        "losses": [x[1] for x in losses[:k_loss]],
    }


# ------------------------------------------------------------------ 5. 硬风控闸门评估

def evaluate_risk_guardrails(
    paper_snapshot: Optional[Dict[str, Any]] = None,
    realtime_state: Optional[Dict[str, Any]] = None,
    kill_switch: Optional[bool] = None,
) -> Dict[str, Any]:
    """评估全局 Kill Switch、单日亏损熔断(-2.5%)、连亏降仓(≥3笔)与深回撤(≤-15%)预警。"""
    if kill_switch is None:
        ks = os.environ.get("ALPHASCOPE_KILL_SWITCH", "").strip().lower() in ("1", "true", "yes")
    else:
        ks = bool(kill_switch)

    daily_breakers: List[Dict[str, Any]] = []
    streak_warnings: List[Dict[str, Any]] = []
    drawdown_alerts: List[Dict[str, Any]] = []

    accs = (realtime_state or {}).get("accounts") or {}
    if isinstance(accs, dict):
        for sid, acc in accs.items():
            if not isinstance(acc, dict):
                continue
            name = str(acc.get("name") or sid)
            day_ret = _sf(acc.get("day_ret_pct"))
            if day_ret is None:
                eq = _sf(acc.get("equity"))
                peq = _sf(acc.get("day_start_equity")) or _sf(acc.get("prev_equity"))
                if eq is not None and peq and peq > 0:
                    day_ret = (eq / peq - 1.0) * 100.0
            if day_ret is not None and day_ret <= -2.5:
                daily_breakers.append({"id": sid, "name": name, "day_ret_pct": _rn(day_ret, 2)})
            tot_ret = _sf(acc.get("total_ret_pct"))
            if tot_ret is not None and tot_ret <= -15.0:
                drawdown_alerts.append({"id": sid, "name": name, "total_ret_pct": _rn(tot_ret, 2)})

    for st in (paper_snapshot or {}).get("strategies") or []:
        h = st.get("history") or {}
        rts = [t for t in (h.get("recent_trades") or []) if t.get("side") == "SELL" and t.get("pnl_pct") is not None]
        streak = 0
        for tr in rts:
            if (_sf(tr.get("pnl_pct"), 0.0) or 0.0) < 0:
                streak += 1
            else:
                break
        if streak >= 3:
            streak_warnings.append({
                "id": str(st.get("id") or ""),
                "name": str(st.get("name") or st.get("id") or ""),
                "loss_streak": streak,
                "suggestion": "建议将单笔仓位临时降至 50%",
            })

    return {
        "kill_switch": ks,
        "daily_breaker_threshold_pct": -2.5,
        "daily_breaker_triggered": daily_breakers,
        "loss_streak_warnings": streak_warnings,
        "drawdown_alerts": drawdown_alerts,
        "status": "PAUSED" if ks else ("WARN" if (daily_breakers or drawdown_alerts or streak_warnings) else "OK"),
    }


# ------------------------------------------------------------------ 6. 端到端报告构建

def _load_bars_for_symbols(root: Path, symbols: Iterable[str]) -> Dict[str, pd.DataFrame]:
    want = {str(s).strip() for s in symbols if s}
    out: Dict[str, pd.DataFrame] = {}
    if not want:
        return out

    parquet_path = root / BARS_DEFAULT_REL
    if parquet_path.exists():
        try:
            df = pd.read_parquet(parquet_path, columns=["symbol", "trade_date", "open", "high", "low", "close"])
            df["symbol"] = df["symbol"].astype(str)
            sub = df[df["symbol"].isin(want)].copy()
            sub["trade_date"] = sub["trade_date"].astype(str)
            sub = sub.sort_values(["symbol", "trade_date"])
            for sym, grp in sub.groupby("symbol", sort=False):
                out[str(sym)] = grp.reset_index(drop=True)
        except Exception:
            pass

    missing = want - set(out.keys())
    for sym in list(missing):
        fp = root / ".cache" / f"A_{sym}.json"
        if not fp.exists():
            continue
        try:
            payload = json.loads(fp.read_text(encoding="utf-8"))
            rows = payload.get("kline_records") or []
            if rows:
                sdf = pd.DataFrame(rows)
                date_col = "date" if "date" in sdf.columns else "trade_date"
                sdf["trade_date"] = sdf[date_col].astype(str)
                sdf = sdf.sort_values("trade_date").reset_index(drop=True)
                for col in ("open", "high", "low", "close"):
                    if col not in sdf.columns:
                        sdf[col] = sdf["close"]
                out[sym] = sdf[["trade_date", "open", "high", "low", "close"]]
        except Exception:
            continue

    # 回退 2：读取 .cache/paper/kline_long.pkl 或 kline.pkl（每日 paper-daily.yml 刚更新的本地缓存）
    missing = want - set(out.keys())
    if missing:
        for pkl_rel in (".cache/paper/kline_long.pkl", ".cache/paper/kline.pkl"):
            pkl_path = root / pkl_rel
            if not pkl_path.exists():
                continue
            try:
                raw_pkl = pickle.loads(pkl_path.read_bytes())
                frames = raw_pkl.get("frames") if isinstance(raw_pkl, dict) and isinstance(raw_pkl.get("frames"), dict) else raw_pkl
                if not isinstance(frames, dict):
                    continue
                for sym in list(missing):
                    sdf = frames.get(sym)
                    if not isinstance(sdf, pd.DataFrame) or sdf.empty:
                        continue
                    tmp = sdf.copy()
                    if "date" in tmp.columns:
                        tmp["trade_date"] = tmp["date"].astype(str).str[:10]
                    elif "trade_date" in tmp.columns:
                        tmp["trade_date"] = tmp["trade_date"].astype(str).str[:10]
                    else:
                        tmp["trade_date"] = pd.Index(tmp.index).astype(str).str[:10]
                    if "close" not in tmp.columns:
                        continue
                    for col in ("open", "high", "low"):
                        if col not in tmp.columns:
                            tmp[col] = tmp["close"]
                    out[sym] = tmp[["trade_date", "open", "high", "low", "close"]].sort_values("trade_date").reset_index(drop=True)
                missing = want - set(out.keys())
                if not missing:
                    break
            except Exception:
                continue

    # 回退 3：读取已提交到仓库的 docs/data/portfolio-lab-history/<sym>.json.gz（CI 零缓存环境必可用）
    missing = want - set(out.keys())
    if missing:
        hist_dir = root / "docs" / "data" / "portfolio-lab-history"
        if hist_dir.exists():
            for sym in list(missing):
                gz_path = hist_dir / f"{sym}.json.gz"
                if not gz_path.exists():
                    continue
                try:
                    payload = json.loads(gzip.decompress(gz_path.read_bytes()).decode("utf-8"))
                    rows = payload.get("rows") or []
                    if not rows:
                        continue
                    parsed = []
                    for r in rows:
                        if not isinstance(r, (list, tuple)) or len(r) < 5:
                            continue
                        ds = str(int(r[0]))
                        if len(ds) != 8:
                            continue
                        parsed.append(
                            {
                                "trade_date": f"{ds[0:4]}-{ds[4:6]}-{ds[6:8]}",
                                "open": float(r[1]),
                                "high": float(r[2]),
                                "low": float(r[3]),
                                "close": float(r[4]),
                            }
                        )
                    if parsed:
                        out[sym] = pd.DataFrame(parsed).sort_values("trade_date").reset_index(drop=True)
                except Exception:
                    continue
    return out


def build_evolution_report(root: Optional[Path] = None) -> Dict[str, Any]:
    """扫描模拟盘历史平仓交易，完成三重障碍体检、TP1 反事实对比与经验卡压缩落盘。"""
    base = Path(root) if root else Path(__file__).resolve().parents[2]
    data_dir = base / "stock_research" / "data"

    paper_path = data_dir / "paper_snapshot.json"
    rt_path = data_dir / "realtime_paper_state.json"
    manifest_path = base / "docs" / "manifest.json"

    paper_snap = json.loads(paper_path.read_text(encoding="utf-8")) if paper_path.exists() else {}
    rt_state = json.loads(rt_path.read_text(encoding="utf-8")) if rt_path.exists() else {}
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}

    href_map = {
        str(s.get("symbol") or ""): str(s.get("report_href") or "")
        for s in (manifest.get("stocks") or [])
    }

    sells: List[Dict[str, Any]] = []
    stop_map: Dict[str, float] = {}
    for st in paper_snap.get("strategies") or []:
        sid = str(st.get("id") or "")
        sname = str(st.get("name") or sid)
        stop_map[sid] = _sf(st.get("stop_loss"), 0.09) or 0.09
        for tr in (st.get("history") or {}).get("recent_trades") or []:
            if tr.get("side") == "SELL" and tr.get("code"):
                item = dict(tr)
                item["strategy_id"] = sid
                item["strategy_name"] = sname
                item["report_href"] = href_map.get(str(tr.get("code")), "")
                sells.append(item)

    for tr in rt_state.get("trades") or []:
        if isinstance(tr, dict) and tr.get("side") == "SELL" and tr.get("code"):
            item = dict(tr)
            item["report_href"] = href_map.get(str(tr.get("code")), "")
            sells.append(item)

    symbols = {str(t.get("code") or "") for t in sells if t.get("code")}
    bars_map = _load_bars_for_symbols(base, symbols)

    raw_cards: List[Dict[str, Any]] = []
    seen_keys: set[Tuple[str, str, str]] = set()
    for tr in sells:
        sym = str(tr.get("code") or "")
        key = (str(tr.get("strategy_id") or ""), sym, str(tr.get("date") or ""))
        if key in seen_keys:
            continue
        seen_keys.add(key)
        sb = bars_map.get(sym)
        if sb is None or sb.empty:
            continue
        card = analyze_trade_triple_barrier(tr, sb, stop_ratio=stop_map.get(key[0], 0.09))
        if card is not None:
            raw_cards.append(card)

    kept_cards, archived_cards = compress_cards(raw_cards, trigger=45, keep=30)

    def _avg(vals: List[float]) -> Optional[float]:
        return _rn(sum(vals) / len(vals), 3) if vals else None

    realized_rs = [float(c["realized_R"]) for c in raw_cards if c.get("realized_R") is not None]
    mfe_rs = [float(c["mfe_R"]) for c in raw_cards if c.get("mfe_R") is not None]
    mae_rs = [float(c["mae_R"]) for c in raw_cards if c.get("mae_R") is not None]
    hold_rs = [float(c["hold_to_time_R"]) for c in raw_cards if c.get("hold_to_time_R") is not None]
    tp1_rs = [float(c["tp1_half_exit_R"]) for c in raw_cards if c.get("tp1_half_exit_R") is not None]

    diag_counts = dict(Counter(str(c.get("diagnosis_tag") or "") for c in raw_cards))
    regime_counts = dict(Counter(str(c.get("regime") or "") for c in raw_cards))
    win_count = sum(1 for c in kept_cards if c.get("side") == "win")
    loss_count = sum(1 for c in kept_cards if c.get("side") == "loss")

    guardrails = evaluate_risk_guardrails(paper_snap, rt_state)

    now_s = datetime.now(CN_TZ).strftime("%Y-%m-%d %H:%M:%S")
    report = {
        "schema_version": 1,
        "generated_at": now_s,
        "data_asof": str(paper_snap.get("asof") or manifest.get("data_asof") or ""),
        "guardrails": guardrails,
        "summary": {
            "total_diagnosed": len(raw_cards),
            "kept_cards": len(kept_cards),
            "archived_cards": len(archived_cards),
            "win_cards": win_count,
            "loss_cards": loss_count,
            "avg_realized_R": _avg(realized_rs),
            "avg_mfe_R": _avg(mfe_rs),
            "avg_mae_R": _avg(mae_rs),
            "avg_hold_to_time_R": _avg(hold_rs),
            "avg_tp1_half_exit_R": _avg(tp1_rs),
            "tp1_delta_R": _rn((_avg(tp1_rs) or 0.0) - (_avg(realized_rs) or 0.0), 3) if raw_cards else None,
            "diagnosis_counts": diag_counts,
            "regime_counts": regime_counts,
        },
        "compression_policy": {
            "trigger_per_side": 45,
            "keep_per_side": 30,
            "exclude_overlap_days": 3,
        },
        "cards": kept_cards,
        "archived_preview": archived_cards[:12],
    }

    cards_store = data_dir / "experience_cards.json"
    # 空结果保护：若 CI 缺失本地 K 线导致诊断数为 0 且旧经验卡库非空，保留已有经验卡并仅刷新风控状态与时间戳
    if len(raw_cards) == 0 and cards_store.exists():
        try:
            prev = json.loads(cards_store.read_text(encoding="utf-8"))
            if isinstance(prev, dict) and (prev.get("cards") or []):
                prev["generated_at"] = now_s
                prev["guardrails"] = guardrails
                if report.get("data_asof"):
                    prev["data_asof"] = report["data_asof"]
                atomic_write_json(cards_store, prev)
                return prev
        except Exception:
            pass

    atomic_write_json(cards_store, report)
    return report
