"""三视角多周期评分：短期博弈 / 中期波段 / 长期价值投资。

原来只有「一套五维综合分」，把短线交易者和长线投资者混在同一个刻度上：
一条超买的股票技术分很高，综合分不低，但对长线持有者毫无意义；
一只低估值的蓝筹短线可能正在破位，综合分被打低，但对长线投资者反而是机会。

所以这里拆成三套独立的评分，每套有自己的维度、权重、分档和动作指令：

    短期博弈（3–15 个交易日）  看「现在买，未来几天是别人抬轿还是我接盘」
        动量趋势 25% / 过热安全垫 25% / 量能资金 20% / 位置赔率 30%
    中期波段（1–6 个月）       看「趋势是否还在、业绩和估值撑不撑得住」
        趋势结构 30% / 业绩成长 25% / 估值性价比 25% / 风险排雷 20%
    长期价值（1–3 年）         看「生意质地 + 价格是否值得拿三年」
        生意质量 35% / 估值与安全边际 30% / 财务健康 20% / 成长与回报 15%

三条设计约束：
1. 只做规则化刻度，不做收益预测。项目自己的点时间回测已证明综合评分对
   10/20/60 日收益没有统计显著性（|t| < 1.2），这里的三套分同样没有经过
   统计验证期，它的用途是把「看什么、什么价位买、破什么价走」写死。
2. 权重先验设定，不按历史结果调参（那叫过拟合）。所以短期刻意把「过热」
   做成减分项：全市场 RSI、乖离、九转、获利盘天天都在算，不能再把它们当
   加分项堆进「看多」里——那正是旧模型把超买算成 82.5 分技术分的根源。
3. 缺数据的维度直接剔除、权重重新归一，并在 `missing` 里写明缺了什么，
   例如港股缺技术面序列，短期分应为空而不是硬凑一个 50 分。
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from ..utils.symbols import is_financial_sector

# ---------------------------------------------------------------- 元信息


HORIZON_META: Dict[str, Dict[str, Any]] = {
    "short": {
        "key": "h_short",
        "name": "短期博弈",
        "window": "3–15 个交易日",
        "color": "#dc2626",
        "lead": "看的是「现在买，未来几天是别人抬轿还是我给上次的人接盘」：趋势动能要强、但必须没过热；量能资金要配合；离支撑近、离压力远才值得动手。",
        "dims": [
            ("动量趋势", "均线排列 · MACD · ADX · OBV", 0.25),
            ("过热安全垫", "RSI · 20日乖离 · 布林位置 · 九转 · 获利盘（越高越危险，反向计分）", 0.25),
            ("量能资金", "5日量比 · 主力资金 · 龙虎榜 · 人气排名", 0.20),
            ("位置赔率", "距支撑/压力 · 盈亏比 · 所属板块排名", 0.30),
        ],
    },
    "mid": {
        "key": "h_mid",
        "name": "中期波段",
        "window": "1–6 个月（约 20–120 个交易日）",
        "color": "#2563eb",
        "lead": "看的是「这波趋势还在不在、业绩和估值撑不撑得住」：趋势结构、业绩成长、估值性价比、风险排雷四项平均用力，任何一项拖后腿都会拉低总分。",
        "dims": [
            ("趋势结构", "均线多空 · ADX · MACD · 60日涨幅", 0.30),
            ("业绩成长", "基本面分 · 净利同比", 0.25),
            ("估值性价比", "估值维度分 · 到合理估值的空间", 0.25),
            ("风险排雷", "风险等级 · 排雷红旗 · 质押 · Altman · F 分数 · 波动率", 0.20),
        ],
    },
    "long": {
        "key": "h_long",
        "name": "长期价值投资",
        "window": "1–3 年",
        "color": "#059669",
        "lead": "看的是「生意本身值不值这个价」：先看 ROE/ROIC/毛利率/F 分数这些质地指标，再看价格相对合理估值是贵还是便宜，最后看财务是否安全、成长与股东回报是否还在。短线涨跌在这个视角里权重为零。",
        "dims": [
            ("生意质量", "ROE · ROIC · 毛利率 · F 分数 · 质量评级", 0.35),
            ("估值与安全边际", "到合理估值空间 · PE 分位 · 股息率 · 估值判定 · 格雷厄姆数", 0.30),
            ("财务健康", "财务安全分 · 资产负债率", 0.20),
            ("成长与回报", "营收增速 · 净利增速 · 股息率", 0.15),
        ],
    },
}

# 分档：分数阈值、档位代码、人话标签
_SHORT_BANDS: List[Tuple[float, str, str]] = [
    (72.0, "A", "可轻仓博弈 · 逢回踩低吸"),
    (58.0, "B", "等回踩 · 不追高"),
    (45.0, "C", "观望 · 不参与"),
    (0.0, "D", "回避 · 逢高减仓"),
]
_MID_BANDS: List[Tuple[float, str, str]] = [
    (72.0, "A", "顺势持有 · 回踩加仓"),
    (58.0, "B", "回踩低吸"),
    (45.0, "C", "观望 · 等右侧信号"),
    (0.0, "D", "规避 · 反弹减仓"),
]
_LONG_BANDS: List[Tuple[float, str, str]] = [
    (78.0, "A", "长期配置区"),
    (64.0, "B", "合理持有 · 等更好价格"),
    (50.0, "C", "高估 · 等估值回落"),
    (0.0, "D", "不具长期价值"),
]


# ---------------------------------------------------------------- 基础工具


def _num(v: Any) -> Optional[float]:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        f = float(v)
        return None if f != f else f
    return None


def _s(v: Any) -> str:
    return str(v or "").strip()


def _clip(v: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return round(max(lo, min(hi, float(v))), 1)


def _band(score: float, bands: List[Tuple[float, str, str]]) -> Tuple[str, str]:
    for cut, code, label in bands:
        if score >= cut:
            return code, label
    return bands[-1][1], bands[-1][2]


def _weighted(dims: Dict[str, Tuple[float, float]]) -> Tuple[Optional[float], List[str]]:
    """dims: name -> (weight, score or None)。返回 (权重归一后的分, 缺失维度列表)。"""
    missing: List[str] = []
    acc = 0.0
    wsum = 0.0
    for name, (w, sc) in dims.items():
        if sc is None:
            missing.append(name)
            continue
        acc += w * sc
        wsum += w
    if wsum <= 0:
        return None, missing
    return round(acc / wsum, 1), missing


def _p2(v: Optional[float]) -> str:
    return f"{v:.2f}" if v is not None else "—"


def _pct(v: Optional[float], d: int = 1) -> str:
    return "—" if v is None else f"{v:+.{d}f}%"


def _view(pos: List[str], neg: List[str], score: float, hi: float = 58.0, lo: float = 45.0) -> str:
    """按得分高低决定先说什么，再拼成一句话；不允许两套分说同一套话。"""
    if score >= hi:
        head = "；".join(pos[:2]) if pos else "主要条件处于可接受区间"
        tail = f"；注意：{'；'.join(neg[:1])}" if neg else ""
    elif score >= lo:
        head = "；".join((pos[:1] + neg[:1])) or "多空信号都不突出"
        tail = ""
    else:
        head = "；".join(neg[:2]) if neg else "多项条件同时偏弱"
        tail = f"；唯一支撑：{pos[0]}" if pos else ""
    return f"{head}{tail}。"


# ---------------------------------------------------------------- 短期博弈


def _short_momentum(item: Dict[str, Any], rep: Dict[str, Any]) -> Optional[float]:
    trend = _s(item.get("trend_status"))
    if trend in ("", "数据不足"):
        return None
    s = 50.0
    s += {"多头排列": 22, "震荡偏强": 10, "震荡偏弱": -10, "空头排列": -22}.get(trend, 0)
    macd = _s(item.get("macd_signal"))
    if "零轴上方多头" in macd:
        s += 12
    elif "金叉" in macd:
        s += 6
    elif "死叉" in macd:
        s -= 14
    elif "空头" in macd:
        s -= 10
    ht = _s(item.get("macd_hist_trend"))
    if "红柱放大" in ht:
        s += 8
    elif "红柱缩短" in ht:
        s -= 8
    elif "绿柱放大" in ht:
        s -= 12
    elif "绿柱缩短" in ht:
        s += 4
    adx = _num(item.get("adx14"))
    adx_st = _s(item.get("adx_status"))
    is_bear_trend = ("空头" in trend) or ("空头" in adx_st)
    if adx is not None:
        if adx >= 30:
            s += (-12 if is_bear_trend else 12)
        elif adx >= 25:
            s += (-8 if is_bear_trend else 8)
        elif adx >= 20:
            s += (-2 if is_bear_trend else 2)
        else:
            s -= 4
    obv = _s(item.get("obv_status"))
    if "多头向上" in obv:
        s += 6
    elif "顶背离" in obv:
        s -= 12
    elif "空头走弱" in obv:
        s -= 8
    elif "底背离" in obv:
        s += 4
    r5 = _num((rep.get("technical") or {}).get("ret_5d_pct"))
    if r5 is not None:
        if r5 >= 8:
            s += 4
        elif r5 <= -8:
            s -= 4
    return _clip(s)


def _short_heat(item: Dict[str, Any], rep: Dict[str, Any]) -> Optional[float]:
    """60 分是常态，过热越重扣得越狠；超卖反而加分（短线反弹的安全垫）。"""
    rsi = _num(item.get("rsi14"))
    if rsi is None:
        return None
    s = 70.0
    if rsi >= 80:
        s -= 35
    elif rsi >= 70:
        s -= 25
    elif rsi >= 60:
        s -= 10
    elif rsi >= 50:
        s += 0
    elif rsi >= 40:
        s += 5
    elif rsi >= 30:
        s += 10
    else:
        s += 18
    b20 = _num(item.get("bias20_pct"))
    if b20 is not None:
        if b20 >= 15:
            s -= 30
        elif b20 >= 8:
            s -= 18
        elif b20 >= 5:
            s -= 8
        elif b20 <= -8:
            s += 12
        elif b20 <= -4:
            s += 8
        else:
            s += 4
    bp = _num(item.get("boll_pos_pct"))
    if bp is not None:
        if bp >= 95:
            s -= 15
        elif bp >= 85:
            s -= 8
        elif bp <= 30:
            s += 8
        elif bp <= 60:
            s += 4
    td = _s(item.get("td_label"))
    m_hi = re.search(r"(?:上涨九转计数\s*(\d+)\s*/\s*9|高\s*(\d+))", td)
    if m_hi:
        n = int(m_hi.group(1) or m_hi.group(2))
        if n >= 9:
            s -= 18
        elif n >= 8:
            s -= 14
        elif n >= 7:
            s -= 8
    m_lo = re.search(r"(?:下跌九转计数\s*(\d+)\s*/\s*9|低\s*(\d+))", td)
    if m_lo:
        n2 = int(m_lo.group(1) or m_lo.group(2))
        if n2 >= 9:
            s += 14
        elif n2 >= 7:
            s += 10
    if "滞涨" in td and not m_hi:
        s -= 6
    if "超跌" in td and not m_lo:
        s += 6
    win = _num(item.get("cyq_winner_pct"))
    if win is not None:
        if win >= 95:
            s -= 12
        elif win >= 85:
            s -= 6
        elif win <= 20:
            s += 5
    vr = _num(item.get("volume_ratio_5d"))
    if vr is not None and vr >= 2.5 and (b20 is not None and b20 >= 8.0):
        s -= 10
    return _clip(s)


def _short_flow(item: Dict[str, Any], rep: Dict[str, Any]) -> Optional[float]:
    vr = _num(item.get("volume_ratio_5d"))
    sf = rep.get("sentiment_flow") or {}
    mf = _num(item.get("main_flow_5d"))
    if mf is None:
        mf = _num(sf.get("main_flow_5d"))
    lhb = _num(item.get("lhb_times_15d"))
    if vr is None and mf is None:
        return None
    s = 50.0
    if vr is not None:
        if vr >= 1.5:
            s += 12
        elif vr >= 1.0:
            s += 6
        elif vr < 0.7:
            s -= 6
    if mf is not None:
        s += 10 if mf > 0 else (-10 if mf < 0 else 0)
    if lhb is not None and lhb > 0:
        s += 8
    nb = _num(item.get("lhb_net_buy_yi"))
    if nb is not None:
        s += 6 if nb > 0 else (-6 if nb < 0 else 0)
    hr = _num(item.get("hot_rank"))
    if hr is not None:
        if hr <= 300:
            s += 5
        elif hr >= 2000:
            s -= 3
    return _clip(s)


def _short_edge(item: Dict[str, Any], rep: Dict[str, Any]) -> Optional[float]:
    price = _num(item.get("price"))
    if price is None or price <= 0:
        return None
    sup = _num(item.get("support_1"))
    res = _num(item.get("resistance_1"))
    stp = (rep.get("action_plan") or {}).get("short_term_plan") or {}
    # 优先使用短线专属盈亏比 (st_tp - price) / (price - st_stop)，避免误用长线估值盈亏比
    st_tp = _num(stp.get("take_profit_price")) or _num(item.get("st_tp"))
    st_stop = _num(stp.get("stop_loss_price")) or _num(item.get("st_stop"))
    if st_tp and st_stop and st_stop < price:
        rr = round(max(st_tp - price, 0.0) / max(price - st_stop, price * 0.015), 2)
    else:
        rr = _num(item.get("risk_reward_ratio"))
    rank = _num(stp.get("matched_rank"))
    total = _num(stp.get("matched_total"))
    s = 50.0
    parts = 0
    if sup is not None and sup > 0:
        d = (price - sup) / price * 100.0
        if d <= 2:
            s += 18
        elif d <= 4:
            s += 10
        elif d <= 7:
            s += 2
        else:
            s -= 12
        parts += 1
    if res is not None and res > 0:
        d = (res - price) / price * 100.0
        if d >= 10:
            s += 16
        elif d >= 5:
            s += 8
        elif d >= 2:
            s += 0
        else:
            s -= 12
        parts += 1
    if rr is not None:
        if rr >= 3:
            s += 10
        elif rr >= 2:
            s += 6
        elif rr < 1.5:
            s -= 15
        parts += 1
    if rank is not None and total is not None and total > 0:
        q = rank / total
        if q <= 0.25:
            s += 14
        elif q <= 0.5:
            s += 4
        elif q <= 0.75:
            s -= 6
        else:
            s -= 14
        parts += 1
    if parts == 0:
        return None
    return _clip(s)


def _short_plan(item: Dict[str, Any], rep: Dict[str, Any], score: float) -> str:
    stp = (rep.get("action_plan") or {}).get("short_term_plan") or {}
    stop = _num(item.get("st_stop"))
    if stop is None:
        stop = _num(stp.get("stop_loss_price"))
    tp = _num(item.get("st_tp"))
    if tp is None:
        tp = _num(stp.get("take_profit_price"))
    sup = _num(item.get("support_1"))
    res = _num(item.get("resistance_1"))
    if score >= 72:
        return f"回踩 {_p2(sup)} 附近分批试仓，跌破 {_p2(stop)} 止损，目标 {_p2(tp)}"
    if score >= 58:
        return f"等回踩 {_p2(sup)} 缩量企稳再动，止损 {_p2(stop)}，目标 {_p2(tp)}"
    if score >= 45:
        return f"不追；等回踩 {_p2(sup)} 再评估，收盘破 {_p2(stop)} 离场"
    return f"反弹到 {_p2(res)} 附近减仓，跌破 {_p2(stop)} 止损，不抄底"


def _short_view(item: Dict[str, Any], rep: Dict[str, Any], score: float) -> Tuple[str, List[str]]:
    t = rep.get("technical") or {}
    rsi = _num(item.get("rsi14"))
    b20 = _num(item.get("bias20_pct"))
    win = _num(item.get("cyq_winner_pct"))
    adx = _num(item.get("adx14"))
    vr = _num(item.get("volume_ratio_5d"))
    trend = _s(item.get("trend_status"))
    macd = _s(item.get("macd_signal"))
    td = _s(item.get("td_label"))
    stp = (rep.get("action_plan") or {}).get("short_term_plan") or {}
    rank = _num(stp.get("matched_rank"))
    total = _num(stp.get("matched_total"))
    board = _s(stp.get("matched_board")) or _s(item.get("matched_board"))
    lhb = _num(item.get("lhb_times_15d")) or 0.0

    pos: List[str] = []
    neg: List[str] = []
    tags: List[str] = []

    if rsi is not None:
        if rsi >= 75:
            neg.append(f"相对强弱指标 {rsi:.0f} 严重超买")
            tags.append("RSI超买")
        elif rsi >= 70:
            neg.append(f"相对强弱指标 {rsi:.0f} 超买")
            tags.append("RSI超买")
        elif rsi <= 30:
            pos.append(f"相对强弱指标 {rsi:.0f} 超卖，有反抽空间")
            tags.append("超卖")
    if b20 is not None:
        if b20 >= 12:
            neg.append(f"20日乖离 +{b20:.1f}%，离均线太远")
            tags.append("乖离过大")
        elif b20 <= -8:
            pos.append(f"20日乖离 {b20:.1f}%，已到超跌区")
            tags.append("超跌")
    if win is not None and win >= 90:
        neg.append(f"获利盘 {win:.1f}%，兑现压力大")
        tags.append("获利盘高")
    m = re.search(r"上涨九转计数\s*(\d+)\s*/\s*9", td)
    if m and int(m.group(1)) >= 7:
        neg.append(f"上涨九转 {m.group(1)}/9")
        tags.append(f"九转{m.group(1)}/9")
    if "滞涨" in td:
        neg.append(td.split("（")[0])
    if trend == "多头排列":
        pos.append("均线多头排列")
        tags.append("多头排列")
    elif trend == "空头排列":
        neg.append("均线空头排列")
        tags.append("空头排列")
    if adx is not None and adx >= 30:
        pos.append(f"ADX {adx:.0f}，趋势强度够")
        tags.append("强趋势")
    if "零轴上方多头" in macd:
        pos.append("MACD 零轴上方多头")
    elif "死叉" in macd:
        neg.append("MACD 死叉")
        tags.append("MACD死叉")
    if vr is not None:
        if vr >= 1.5:
            pos.append(f"5日量比 {vr:.2f}，放量")
            tags.append("放量")
        elif vr < 0.7:
            neg.append(f"5日量比 {vr:.2f}，缩量")
            tags.append("缩量")
    if lhb > 0:
        pos.append(f"近15日龙虎榜 {int(lhb)} 次")
        tags.append("龙虎榜")
    if rank is not None and total is not None and total > 0:
        q = rank / total
        if q >= 0.75:
            neg.append(f"{board or '所属'}板块只排 {int(rank)}/{int(total)}，轮动退潮")
            tags.append("板块退潮")
        elif q <= 0.25:
            pos.append(f"{board or '所属'}板块排 {int(rank)}/{int(total)}，强势前列")
            tags.append("板块强势")

    r5 = _num(t.get("ret_5d_pct"))
    if r5 is not None and r5 >= 10:
        tags.append("5日急涨")
    return _view(pos, neg, score, hi=58.0, lo=45.0), tags[:4]


def score_short_term(item: Dict[str, Any], rep: Dict[str, Any]) -> Dict[str, Any]:
    dims_src = {
        "动量趋势": (0.25, _short_momentum(item, rep)),
        "过热安全垫": (0.25, _short_heat(item, rep)),
        "量能资金": (0.20, _short_flow(item, rep)),
        "位置赔率": (0.30, _short_edge(item, rep)),
    }
    score, missing = _weighted(dims_src)
    if score is None or (dims_src["动量趋势"][1] is None and dims_src["过热安全垫"][1] is None):
        return {
            "score": None,
            "grade": "NA",
            "label": "数据不足",
            "dims": [],
            "view": "缺技术面序列（港股/部分标的无 RSI、均线、乖离），不给短期博弈分；请勿把中期或长期分当短线依据。",
            "plan": "—",
            "tags": [],
            "missing": ["动量趋势", "过热安全垫"],
        }
    code, label = _band(score, _SHORT_BANDS)
    view, tags = _short_view(item, rep, score)
    return {
        "score": score,
        "grade": code,
        "label": label,
        "dims": [{"k": k, "v": v[1]} for k, v in dims_src.items() if v[1] is not None],
        "view": view,
        "plan": _short_plan(item, rep, score),
        "tags": tags,
        "missing": missing,
    }


# ---------------------------------------------------------------- 中期波段


def _mid_trend(item: Dict[str, Any], rep: Dict[str, Any]) -> Optional[float]:
    t = rep.get("technical") or {}
    trend = _s(item.get("trend_status"))
    ma20 = _num(item.get("ma20"))
    if ma20 is None:
        ma20 = _num(t.get("ma20"))
    price = _num(item.get("price"))
    if trend in ("", "数据不足") or ma20 is None or price is None or ma20 <= 0:
        return None
    s = 50.0
    dev = (price / ma20 - 1.0) * 100.0
    if dev >= 3:
        s += 8
    elif dev >= 0:
        s += 4
    elif dev >= -3:
        s -= 4
    else:
        s -= 10
    ma60 = _num(t.get("ma60"))
    if ma60 is not None and ma60 > 0:
        s += 8 if ma20 > ma60 else -8
    if trend == "多头排列":
        s += 12
    elif trend == "震荡偏强":
        s += 5
    elif trend == "震荡偏弱":
        s -= 5
    elif trend == "空头排列":
        s -= 12
    ax = _s(item.get("adx_status"))
    if "强多头" in ax:
        s += 10
    elif "多头趋势酝酿" in ax:
        s += 5
    elif "箱体" in ax:
        s -= 2
    elif "空头趋势偏弱" in ax:
        s -= 6
    elif "强空头" in ax:
        s -= 12
    macd = _s(item.get("macd_signal"))
    if "零轴上方多头" in macd:
        s += 6
    elif "死叉" in macd:
        s -= 8
    r60 = _num(t.get("ret_60d_pct"))
    if r60 is not None:
        if r60 >= 15:
            s += 4
        elif r60 <= -15:
            s -= 5
    # 中期防追高惩罚：BIAS20 >= 12% 线性折价，防止高位过热股占领中期榜单前列
    b20 = _num(item.get("bias20_pct"))
    if b20 is not None and b20 >= 12.0:
        s -= min(14.0, (b20 - 12.0) * 1.1 + 4.0)
    return _clip(s)


def _yoy_score(v: Optional[float]) -> Optional[float]:
    if v is None:
        return None
    if v >= 100:
        return 92.0
    if v >= 50:
        return 85.0
    if v >= 20:
        return 72.0
    if v >= 0:
        return 55.0
    if v >= -20:
        return 35.0
    return 20.0


def _mid_growth(item: Dict[str, Any], rep: Dict[str, Any]) -> Optional[float]:
    fs = _num(item.get("fund_score"))
    py = _num(item.get("profit_yoy_pct"))
    gs = _yoy_score(py)
    parts: List[Tuple[float, float]] = []
    if fs is not None:
        parts.append((fs, 0.6))
    if gs is not None:
        parts.append((gs, 0.4))
    if not parts:
        return None
    w = sum(x[1] for x in parts)
    return _clip(sum(v * ww for v, ww in parts) / w)


def _mid_value(item: Dict[str, Any], rep: Dict[str, Any]) -> Optional[float]:
    vs = _num(item.get("val_score"))
    up = _num(item.get("upside_pct"))
    if vs is None and up is None:
        return None
    if vs is None:
        # 没有估值维度分时，用「到合理估值空间」线性映射（-40% → 20，+40% → 80）
        vs = 50.0 + max(-30.0, min(30.0, (up or 0.0) * 0.75))
    s = vs
    if up is not None:
        if up >= 30:
            s += 8
        elif up >= 15:
            s += 4
        elif up <= -30:
            s -= 8
        elif up <= -15:
            s -= 4
    return _clip(s)


def _mid_risk(item: Dict[str, Any], rep: Dict[str, Any]) -> Optional[float]:
    rl = _s(item.get("risk_level"))
    if not rl:
        return None
    s = 60.0
    s += {"低风险": 15, "中低风险": 8, "中等风险": 0, "中高风险": -10, "高风险": -20}.get(rl, 0)
    rf = _num(item.get("red_flags_cnt")) or 0.0
    if rf == 1:
        s -= 4
    elif rf >= 2:
        s -= 12
    pl = _num(item.get("pledge_ratio_pct"))
    if pl is not None:
        if pl >= 30:
            s -= 12
        elif pl >= 10:
            s -= 5
    fd = rep.get("fundamental") or {}
    alt = _s(fd.get("altman_zone"))
    if "安全" in alt:
        s += 6
    elif "灰色" in alt:
        s -= 10
    elif "风险" in alt or "困境" in alt:
        s -= 20
    fs = _num(fd.get("piotroski_f_score"))
    fm = _num(fd.get("piotroski_max_available")) or 9.0
    if fs is not None and fm >= 6:
        if fs >= 7:
            s += 8
        elif fs <= 3:
            s -= 8
    vol = _num((rep.get("risk") or {}).get("annual_volatility_pct"))
    if vol is not None and vol > 45:
        s -= 10
    return _clip(s)


def _mid_plan(item: Dict[str, Any], rep: Dict[str, Any], score: float) -> str:
    zone = _s(item.get("ideal_buy_zone"))
    stop = _num(item.get("stop_loss_price"))
    tgt = _num(item.get("target_price_cons"))
    if not zone:
        zone = "合理买区"
    if score >= 72:
        return f"回踩 {zone} 分批介入，止损 {_p2(stop)}，目标 {_p2(tgt)}"
    if score >= 58:
        return f"等回踩 {zone} 低吸，止损 {_p2(stop)}，目标 {_p2(tgt)}"
    if score >= 45:
        return f"先观望；回到 {zone} 且右侧转强再评估，破 {_p2(stop)} 放弃"
    return f"反弹减仓，跌破 {_p2(stop)} 离场，不左侧抄底"


def _mid_view(item: Dict[str, Any], rep: Dict[str, Any], score: float) -> Tuple[str, List[str]]:
    v = rep.get("valuation") or {}
    fd = rep.get("fundamental") or {}
    trend = _s(item.get("trend_status"))
    adx = _num(item.get("adx14"))
    up = _num(item.get("upside_pct"))
    roe = _num(item.get("roe_pct"))
    py = _num(item.get("profit_yoy_pct"))
    valst = _s(v.get("status"))
    rf = _num(item.get("red_flags_cnt")) or 0.0
    rl = _s(item.get("risk_level"))
    fs = _num(fd.get("piotroski_f_score"))
    fm = _num(fd.get("piotroski_max_available")) or 9.0

    pos: List[str] = []
    neg: List[str] = []
    tags: List[str] = []

    if trend == "多头排列":
        pos.append("均线多头排列")
        tags.append("多头排列")
    elif trend == "震荡偏强":
        pos.append("震荡偏强结构")
    elif trend == "空头排列":
        neg.append("均线空头排列")
        tags.append("空头排列")
    elif trend == "震荡偏弱":
        neg.append("震荡偏弱结构")
    if adx is not None and adx >= 25:
        pos.append(f"ADX {adx:.0f} 趋势延续")
    if py is not None:
        if py >= 50:
            pos.append(f"净利同比 {py:.0f}%")
            tags.append("业绩高增")
        elif py < 0:
            neg.append(f"净利同比 {py:.0f}% 下滑")
            tags.append("业绩下滑")
    if roe is not None and roe >= 12:
        pos.append(f"ROE {roe:.1f}%")
    if up is not None:
        if up >= 20:
            pos.append(f"到合理估值还有 {up:.0f}% 空间")
            tags.append("估值有空间")
        elif up <= -20:
            neg.append(f"较合理估值溢价 {-up:.0f}%")
            tags.append("估值偏贵")
    if valst:
        if "高估" in valst:
            neg.append(f"估值判定：{valst}")
            tags.append("估值高估")
        elif "低估" in valst:
            pos.append(f"估值判定：{valst}")
            tags.append("估值低估")
    if rl in ("高风险", "中高风险"):
        neg.append(f"风险等级：{rl}")
        tags.append(rl)
    elif rl in ("低风险", "中低风险"):
        pos.append(f"风险等级：{rl}")
    if rf >= 2:
        neg.append(f"财务排雷 {int(rf)} 项红旗")
        tags.append("排雷红旗")
    elif fs is not None and fm >= 6 and fs >= 7:
        pos.append(f"F 分数 {fs:.0f}/{fm:.0f} 过关")
    if "高估" in valst and (up is not None and up <= -20):
        tags.append("好公司贵价")
    return _view(pos, neg, score, hi=58.0, lo=45.0), tags[:4]


def score_mid_term(item: Dict[str, Any], rep: Dict[str, Any]) -> Dict[str, Any]:
    dims_src = {
        "趋势结构": (0.30, _mid_trend(item, rep)),
        "业绩成长": (0.25, _mid_growth(item, rep)),
        "估值性价比": (0.25, _mid_value(item, rep)),
        "风险排雷": (0.20, _mid_risk(item, rep)),
    }
    score, missing = _weighted(dims_src)
    if score is None:
        return {
            "score": None,
            "grade": "NA",
            "label": "数据不足",
            "dims": [],
            "view": "缺趋势与估值数据，不给中期波段分。",
            "plan": "—",
            "tags": [],
            "missing": missing,
        }
    code, label = _band(score, _MID_BANDS)
    view, tags = _mid_view(item, rep, score)
    return {
        "score": score,
        "grade": code,
        "label": label,
        "dims": [{"k": k, "v": v[1]} for k, v in dims_src.items() if v[1] is not None],
        "view": view,
        "plan": _mid_plan(item, rep, score),
        "tags": tags,
        "missing": missing,
    }


# ---------------------------------------------------------------- 长期价值


def _annual_roe_series(rep: Dict[str, Any]) -> List[float]:
    """从研报的财务多期数据里挑出年报口径的 ROE 序列（用于看稳定性，不是只看最新一期）。"""
    fp = rep.get("financial_periods") or []
    out: List[float] = []
    for x in fp:
        per = str(x.get("period") or "")
        is_annual = ("年报" in per and "中报" not in per and "季报" not in per) or bool(re.match(r"^FY\d{4}$", per))
        if is_annual:
            v = _num(x.get("roe_pct"))
            if v is not None:
                out.append(v)
    return out


def _long_quality_extra(item: Dict[str, Any], rep: Dict[str, Any]) -> Tuple[float, List[str]]:
    """长期「生意质量」的附加扣分项：ROE 年度稳定性、商誉占净资产、近半年高管增减持。"""
    delta = 0.0
    tags: List[str] = []

    roes = _annual_roe_series(rep)
    if len(roes) >= 3:
        mean = sum(roes) / len(roes)
        std = (sum((x - mean) ** 2 for x in roes) / len(roes)) ** 0.5
        if std <= 2.5:
            delta += 6
            tags.append("ROE稳")
        elif std <= 5:
            delta += 2
        elif std > 10:
            delta -= 6
            tags.append("ROE波动大")
        else:
            delta -= 2

    gw = _num(item.get("goodwill_ratio_pct"))
    if gw is not None:
        if gw >= 30:
            delta -= 8
            tags.append("商誉占比高")
        elif gw >= 15:
            delta -= 3
            tags.append("商誉偏高")

    ex = ((rep.get("sentiment_flow") or {}).get("extras")) or {}
    ins = _num(ex.get("insider_180d_net_pct"))
    if ins is not None:
        if ins <= -1:
            delta -= 5
            tags.append("近半年净减持")
        elif ins >= 1:
            delta += 3
            tags.append("近半年净增持")
    return delta, tags


def _long_quality(item: Dict[str, Any], rep: Dict[str, Any]) -> Optional[float]:
    fd = rep.get("fundamental") or {}
    roe = _num(item.get("roe_pct"))
    if roe is None:
        roe = _num(fd.get("roe_pct"))
    if roe is None:
        return None
    s = 50.0
    if roe >= 25:
        s += 25
    elif roe >= 20:
        s += 22
    elif roe >= 15:
        s += 18
    elif roe >= 12:
        s += 10
    elif roe >= 8:
        s += 2
    elif roe >= 4:
        s -= 8
    else:
        s -= 18
    roic = _num(fd.get("roic_pct"))
    if roic is not None:
        if roic >= 15:
            s += 8
        elif roic >= 8:
            s += 4
        elif roic < 0:
            s -= 8
    gm = _num(fd.get("gross_margin_pct"))
    if gm is not None:
        if gm >= 50:
            s += 10
        elif gm >= 30:
            s += 5
        elif gm < 15:
            s -= 6
    fs = _num(fd.get("piotroski_f_score"))
    fm = _num(fd.get("piotroski_max_available")) or 9.0
    if fs is not None and fm >= 6:
        if fs >= 8:
            s += 10
        elif fs >= 6:
            s += 5
        elif fs >= 4:
            s -= 3
        else:
            s -= 10
    qg = _s(fd.get("quality_grade"))
    s += {"A+": 10, "A": 6, "B+": 3, "B": 0, "C": -6, "D": -15}.get(qg, 0)
    extra_delta, _extra_tags = _long_quality_extra(item, rep)
    s += extra_delta
    return _clip(s)


def _long_valuation(item: Dict[str, Any], rep: Dict[str, Any]) -> Optional[float]:
    v = rep.get("valuation") or {}
    price = _num(item.get("price"))
    if price is None:
        return None
    up = _num(item.get("upside_pct"))
    if up is None:
        up = _num(v.get("upside_pct"))
    s = 50.0
    ok = False
    if up is not None:
        ok = True
        if up >= 50:
            s += 25
        elif up >= 20:
            s += 15
        elif up >= 0:
            s += 4
        elif up >= -15:
            s -= 6
        elif up >= -30:
            s -= 14
        else:
            s -= 22
    pep = _num(v.get("pe_percentile"))
    if pep is not None:
        ok = True
        if pep <= 20:
            s += 12
        elif pep <= 40:
            s += 5
        elif pep <= 60:
            s += 0
        elif pep <= 80:
            s -= 6
        else:
            s -= 12
    dy = _num(v.get("dividend_yield_pct"))
    if dy is None:
        dy = _num(item.get("dividend_yield_pct"))
    if dy is not None:
        if dy >= 4:
            s += 10
        elif dy >= 2:
            s += 4
    st = _s(v.get("status"))
    if "低估" in st:
        s += 10
    elif "合理偏低" in st:
        s += 5
    elif "合理偏高" in st:
        s -= 6
    elif "高估" in st:
        s -= 12
    pe = _num(item.get("pe_ttm"))
    if pe is not None and pe < 0:
        s -= 10
    gn = _num(v.get("graham_number"))
    if gn is not None and gn > 0:
        s += 6 if price <= gn else -4
    if not ok:
        return None
    return _clip(s)


def _long_health(item: Dict[str, Any], rep: Dict[str, Any]) -> Optional[float]:
    fd = rep.get("fundamental") or {}
    hs = _num(fd.get("health_score"))
    if hs is None:
        return None
    s = hs
    tk = rep.get("ticker") or {}
    q = rep.get("quote") or {}
    fin = is_financial_sector(
        tk.get("industry") or item.get("industry") or q.get("industry"),
        q.get("sector") or item.get("sector_name"),
    )
    debt = _num(fd.get("debt_to_asset_pct"))
    if debt is not None and not fin:
        if debt >= 70:
            s -= 10
        elif debt >= 55:
            s -= 4
        elif debt <= 30:
            s += 4
    return _clip(s)


def _long_growth(item: Dict[str, Any], rep: Dict[str, Any]) -> Optional[float]:
    fd = rep.get("fundamental") or {}
    rev = _num(fd.get("revenue_yoy_pct"))
    py = _num(fd.get("profit_yoy_pct"))
    if py is None:
        py = _num(item.get("profit_yoy_pct"))
    if rev is None and py is None:
        return None
    s = 50.0
    if rev is not None:
        if rev >= 15:
            s += 12
        elif rev >= 5:
            s += 6
        elif rev < 0:
            s -= 8
    if py is not None:
        if py >= 30:
            s += 12
        elif py >= 10:
            s += 6
        elif py >= -20:
            s -= 6
        else:
            s -= 12
    dy = _num(item.get("dividend_yield_pct"))
    if dy is not None:
        if dy >= 3:
            s += 8
        elif dy >= 1.5:
            s += 3
    return _clip(s)


def _long_plan(item: Dict[str, Any], rep: Dict[str, Any], score: float) -> str:
    v = rep.get("valuation") or {}
    price = _num(item.get("price"))
    fair = _num(v.get("fair_value_mid"))
    if fair is None:
        fair = _num(item.get("fair_value_mid"))
    lo = _num(v.get("fair_value_low"))
    hi = _num(v.get("fair_value_high"))
    if fair and price and price > 0:
        prem = (price / fair - 1.0) * 100.0
        if prem > 15:
            rng = f"{_p2(lo)}–{_p2(hi)}" if lo and hi else _p2(fair)
            return f"现价较合理中枢 {fair:.2f} 溢价 {prem:.0f}%，等回到 {rng} 区间再分批配置"
        if prem >= -10:
            return f"现价接近合理中枢 {fair:.2f}，可小仓位分批，跌到 {_p2(lo)} 附近再加"
        return f"现价低于合理中枢 {fair:.2f} 约 {-prem:.0f}%，可分批建仓，长期持有"
    if score >= 62:
        return "可分批建仓，长期持有，按季报跟踪"
    return "等更明确的估值与业绩信号再考虑"


def _long_view(item: Dict[str, Any], rep: Dict[str, Any], score: float) -> Tuple[str, List[str]]:
    v = rep.get("valuation") or {}
    fd = rep.get("fundamental") or {}
    roe = _num(item.get("roe_pct"))
    py = _num(item.get("profit_yoy_pct"))
    rev = _num(fd.get("revenue_yoy_pct"))
    up = _num(item.get("upside_pct"))
    pe = _num(item.get("pe_ttm"))
    dy = _num(item.get("dividend_yield_pct"))
    qg = _s(fd.get("quality_grade"))
    fs = _num(fd.get("piotroski_f_score"))
    fm = _num(fd.get("piotroski_max_available")) or 9.0
    valst = _s(v.get("status"))
    pep = _num(v.get("pe_percentile"))
    rf = _num(item.get("red_flags_cnt")) or 0.0
    rl = _s(item.get("risk_level"))

    pos: List[str] = []
    neg: List[str] = []
    tags: List[str] = []

    # 先讲价格（长期投资的第一变量），再讲质地
    if up is not None:
        if up >= 20:
            pos.append(f"较合理估值还有 {up:.0f}% 空间")
            tags.append("估值低估")
        elif up <= -20:
            neg.append(f"现价较合理估值高 {-up:.0f}%")
            tags.append("估值高估")
    if valst:
        if "高估" in valst:
            neg.append(f"估值判定：{valst}")
        elif "低估" in valst:
            pos.append(f"估值判定：{valst}")
    if pep is not None and pep >= 70:
        neg.append(f"PE 处于近三年 {pep:.0f}% 分位")
        tags.append("PE高分位")
    if pe is not None and pe < 0:
        neg.append("当前 TTM 亏损，PE 为负")
        tags.append("亏损")
    if roe is not None:
        if roe >= 15:
            pos.append(f"ROE {roe:.1f}% 属于优等生")
            tags.append("ROE优等")
        elif roe < 8:
            neg.append(f"ROE 仅 {roe:.1f}%")
            tags.append("ROE偏弱")
    if fs is not None and fm >= 6:
        if fs >= 7:
            pos.append(f"F 分数 {fs:.0f}/{fm:.0f} 财务质量过关")
        elif fs <= 3:
            neg.append(f"F 分数只有 {fs:.0f}/{fm:.0f}")
            tags.append(f"F分数{fs:.0f}/{fm:.0f}")
    if qg:
        if qg in ("A+", "A"):
            pos.append(f"质量评级 {qg}")
            tags.append(f"质量{qg}")
        elif qg in ("C", "D"):
            neg.append(f"质量评级 {qg}")
    if dy is not None and dy >= 3:
        pos.append(f"股息率 {dy:.1f}%")
        tags.append("高股息")
    if py is not None and py < -20:
        neg.append(f"净利同比 {py:.0f}%")
    if rev is not None and rev < 0:
        neg.append(f"营收同比 {rev:.0f}%")
    if rf >= 2:
        neg.append(f"排雷红旗 {int(rf)} 项")
        tags.append("排雷红旗")
    if rl == "高风险":
        neg.append("风险等级：高风险")
        tags.append("高风险")
    # 附加项：ROE 年度稳定性 / 商誉占比 / 近半年高管增减持
    try:
        _d, extra_tags = _long_quality_extra(item, rep)
        for t in extra_tags:
            if t not in tags:
                tags.append(t)
        if "ROE波动大" in extra_tags:
            neg.append("ROE 年度波动大")
        if "商誉占比高" in extra_tags:
            neg.append("商誉占净资产超 30%")
        if "近半年净减持" in extra_tags:
            neg.append("近半年高管净减持")
    except Exception:
        pass
    return _view(pos, neg, score, hi=64.0, lo=50.0), tags[:5]


def score_long_term(item: Dict[str, Any], rep: Dict[str, Any]) -> Dict[str, Any]:
    dims_src = {
        "生意质量": (0.35, _long_quality(item, rep)),
        "估值与安全边际": (0.30, _long_valuation(item, rep)),
        "财务健康": (0.20, _long_health(item, rep)),
        "成长与回报": (0.15, _long_growth(item, rep)),
    }
    score, missing = _weighted(dims_src)
    if score is None:
        return {
            "score": None,
            "grade": "NA",
            "label": "数据不足",
            "dims": [],
            "view": "缺 ROE 与估值数据，不给长期价值分。",
            "plan": "—",
            "tags": [],
            "missing": missing,
        }
    code, label = _band(score, _LONG_BANDS)
    view, tags = _long_view(item, rep, score)
    return {
        "score": score,
        "grade": code,
        "label": label,
        "dims": [{"k": k, "v": v[1]} for k, v in dims_src.items() if v[1] is not None],
        "view": view,
        "plan": _long_plan(item, rep, score),
        "tags": tags,
        "missing": missing,
    }


# ---------------------------------------------------------------- 对外接口


def item_from_report(d: Dict[str, Any]) -> Dict[str, Any]:
    """把一份研报 JSON（ResearchReport.to_dict()）压成评分器需要的扁平条目。

    用于：回测里的点时间重建（只有 report 对象，没有门户 manifest 条目）、
    历史快照回填（只有 reports/*.json，没有当时的 manifest）。
    字段口径与 site_builder._dedupe_latest_stock_jsons 中的 items 保持一致。
    """
    q = d.get("quote") or {}
    f = d.get("fundamental") or {}
    v = d.get("valuation") or {}
    t = d.get("technical") or {}
    r = d.get("risk") or {}
    p = d.get("action_plan") or {}
    sf = d.get("sentiment_flow") or {}
    ex = sf.get("extras") or sf or {}
    stp = p.get("short_term_plan") or {}
    tk = d.get("ticker") or {}
    sup = t.get("support_levels") or []
    res = t.get("resistance_levels") or []
    td = (t.get("td_sequential") or {}).get("label", "")
    chip = t.get("chip_profile") or {}
    red = f.get("red_flags") or []
    return {
        "key": f"{tk.get('market', '')}:{tk.get('symbol', '')}",
        "symbol": tk.get("symbol"),
        "name": tk.get("name"),
        "market": tk.get("market"),
        "price": q.get("price"),
        "change_pct": q.get("change_pct"),
        "overall_score": d.get("overall_score"),
        "rating": d.get("rating"),
        "action_label": p.get("action_label", ""),
        "ideal_buy_zone": str(p.get("ideal_buy_zone") or "—").replace(" CNY", "").replace(" HKD", "").replace(" USD", ""),
        "stop_loss_price": p.get("stop_loss_price"),
        "target_price_cons": p.get("target_price_conservative"),
        "risk_reward_ratio": p.get("risk_reward_ratio"),
        "st_signal": stp.get("signal", ""),
        "st_pos": stp.get("position_pct", ""),
        "st_stop": stp.get("stop_loss_price"),
        "st_tp": stp.get("take_profit_price"),
        "st_entry": stp.get("entry_trigger", ""),
        "matched_board": stp.get("matched_board", ""),
        "fund_score": f.get("score"),
        "val_score": v.get("score"),
        "tech_score": t.get("score"),
        "tech_signal": t.get("signal", ""),
        "roe_pct": f.get("roe_pct"),
        "profit_yoy_pct": f.get("profit_yoy_pct"),
        "pe_ttm": v.get("pe_ttm"),
        "pb": v.get("pb"),
        "dividend_yield_pct": v.get("dividend_yield_pct"),
        "upside_pct": v.get("upside_pct"),
        "fair_value_mid": v.get("fair_value_mid"),
        "risk_level": r.get("risk_level", ""),
        "red_flags_cnt": len(red),
        "trend_status": t.get("trend_status", ""),
        "macd_signal": t.get("macd_signal", ""),
        "macd_hist_trend": t.get("macd_hist_trend", ""),
        "macd_cross_days": t.get("macd_cross_days"),
        "rsi14": t.get("rsi14"),
        "bias20_pct": t.get("bias20_pct"),
        "boll_pos_pct": t.get("boll_pos_pct"),
        "adx14": t.get("adx14"),
        "adx_status": t.get("adx_status", ""),
        "obv_status": t.get("obv_status", ""),
        "vwap20": t.get("vwap20"),
        "volume_ratio_5d": t.get("volume_ratio_5d"),
        "td_label": td,
        "cyq_winner_pct": chip.get("winner_ratio_pct"),
        "support_1": sup[0] if sup else None,
        "resistance_1": res[0] if res else None,
        "ma20": t.get("ma20"),
        "ma60": t.get("ma60"),
        "pledge_ratio_pct": ex.get("pledge_ratio_pct"),
        "hot_rank": ex.get("hot_rank"),
        "lhb_times_15d": None,
        "lhb_net_buy_yi": None,
        "main_flow_5d": sf.get("main_flow_5d"),
    }


def compute_from_report(d: Dict[str, Any]) -> Dict[str, Any]:
    """直接从一份研报 JSON 算三视角分（回测 / 历史回填用）。"""
    return compute_horizons(item_from_report(d), d)


def compute_horizons(item: Dict[str, Any], rep: Dict[str, Any]) -> Dict[str, Any]:
    """输入 manifest 的扁平条目 + 原始研报 JSON，返回三套视角分。"""
    # 扁平条目里可能没带主力资金（manifest 之前没导出），回落到研报里的 sentiment_flow
    if "main_flow_5d" not in item:
        sf = (rep or {}).get("sentiment_flow") or {}
        item = {**item, "main_flow_5d": sf.get("main_flow_5d")}
        if item.get("main_flow_5d") is not None:
            rep = {**rep, "sentiment_flow": {**sf, "main_flow_5d": item["main_flow_5d"]}}
    return {
        "h_short": score_short_term(item, rep),
        "h_mid": score_mid_term(item, rep),
        "h_long": score_long_term(item, rep),
    }


def conflict_note(hs: Optional[float], hm: Optional[float], hl: Optional[float]) -> str:
    """一句话说明三套分同时看时是什么结构，给「多评分」一个可执行的结论。"""
    if hl is not None and hs is not None:
        if hl >= 64 and hs < 45:
            return "长线能拿，短线别追（等回调）"
        if hl >= 64 and hs < 58:
            return "长线质地对得上，短线等回踩"
        if hs >= 72 and hl < 50:
            return "纯短线博弈，谈不上长期价值"
        if hs >= 72 and hl < 64:
            return "短线资金活跃，长期质地不够"
    if hl is not None and hm is not None and hl >= 64 and hm >= 62 and (hs is None or hs >= 45):
        return "中长线共振，回踩可参与"
    if hs is not None and hm is not None and hs >= 72 and hm >= 62:
        return "短中双强，顺势但设好止损"
    if hl is not None and hm is not None and hl < 50 and hm < 45:
        return "整体偏空，回避"
    if hs is not None and hm is not None and hs < 45 and hm < 45:
        return "短中期同步走弱，等右侧"
    return "信号分歧，不加仓不追高"


def summarize_horizons(stocks: List[Dict[str, Any]], top_n: int = 15) -> Dict[str, Any]:
    """从全池条目里汇总每个视角的分布、Top 榜与分歧榜。"""
    out: Dict[str, Any] = {"ok": True, "short": {}, "mid": {}, "long": {}, "pairs": {}}
    for hid, meta in HORIZON_META.items():
        key = meta["key"]
        rows = []
        for s in stocks:
            h = s.get(key) or {}
            sc = _num(h.get("score"))
            if sc is None:
                continue
            rows.append(
                {
                    "symbol": s.get("symbol"),
                    "name": s.get("name"),
                    "market": s.get("market"),
                    "industry": s.get("industry"),
                    "price": s.get("price"),
                    "change_pct": s.get("change_pct"),
                    "score": sc,
                    "grade": h.get("grade"),
                    "label": h.get("label"),
                    "view": h.get("view"),
                    "plan": h.get("plan"),
                    "tags": h.get("tags") or [],
                    "href": s.get("report_href") or "",
                }
            )
        rows.sort(key=lambda r: r["score"], reverse=True)
        # 池内百分位：0=全池最低，100=全池最高（qlib 的分位思路，单看绝对分容易误判）
        asc_idx = sorted(range(len(rows)), key=lambda i: rows[i]["score"])
        pct_of: Dict[int, int] = {}
        for k, i in enumerate(asc_idx):
            pct_of[i] = round(100 * k / max(len(rows) - 1, 1)) if len(rows) > 1 else 50
        bands = []
        for cut, code, label in {"short": _SHORT_BANDS, "mid": _MID_BANDS, "long": _LONG_BANDS}[hid]:
            n = sum(1 for r in rows if r["grade"] == code)
            bands.append({"grade": code, "label": label, "n": n})
        avg = round(sum(r["score"] for r in rows) / len(rows), 1) if rows else None
        out[hid] = {
            "name": meta["name"],
            "window": meta["window"],
            "count": len(rows),
            "avg": avg,
            "bands": bands,
            "top": rows[:top_n],
            "all": [
                {"symbol": r["symbol"], "name": r["name"], "score": r["score"], "grade": r["grade"], "pct": pct_of.get(i, 50)}
                for i, r in enumerate(rows)
            ],
        }

    # 分歧榜：长期分与短期分差值最大的两批 —— 这一类才是「多评分」真正给出不同结论的地方
    both = []
    for s in stocks:
        hs = _num((s.get("h_short") or {}).get("score"))
        hm = _num((s.get("h_mid") or {}).get("score"))
        hl = _num((s.get("h_long") or {}).get("score"))
        if hs is None or hl is None:
            continue
        both.append(
            {
                "symbol": s.get("symbol"),
                "name": s.get("name"),
                "market": s.get("market"),
                "industry": s.get("industry"),
                "price": s.get("price"),
                "short": hs,
                "mid": hm,
                "long": hl,
                "gap": round(hl - hs, 1),
                "note": conflict_note(hs, hm, hl),
                "href": s.get("report_href") or "",
            }
        )
    out["pairs"] = {
        "long_over_short": sorted(both, key=lambda r: r["gap"], reverse=True)[:10],
        "short_over_long": sorted(both, key=lambda r: r["gap"])[:10],
        "patched": len(both),
    }
    return out