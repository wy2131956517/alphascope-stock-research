"""单股「什么策略最好」：多策略逐股回测 + 自动仓位管理 + 走步（walk-forward）验证。

方法（先调研市场常用策略，再逐股实测）：
  1. 策略库来自公开研究与经典规则（见页面「策略调研」与 STRATEGY_META.source）：
     买入持有、波动率目标持有、双均线趋势、海龟/唐奇安突破、时序动量、MACD 金叉、
     上升趋势回踩、超跌均值回归（RSI/布林）、ATR 网格波段做T、12个月定投；
  2. 不再让用户输入仓位/做T次数：每只股票的仓位由策略按实际波动自动决定——
     趋势/动量类按「目标年化波动 20% / 近60日实际波动」定仓；
     突破/回踩/均值回归类按「单笔风险 2% / (2×ATR)」定仓；
     ATR网格做T按策略内固定的 50% 底仓 + 50% 机动仓，自动触发，无需手填；
  3. 执行约束：信号用当天收盘及之前数据算出，次日开盘成交；A 股 T+1（次日开盘可卖）；
     双边成本 0.14%；闲置现金按年化 1.5% 计息；满仓上限 100%，不做空、不加杠杆；
  4. 走步验证：预热 280 日后，每折用前 500 个交易日选参数、随后 250 个交易日做样本外测试，
     滚动拼接；买入持有与定投按同一段样本外区间连续回测作为基准；
  5. 结论口径：每只股票输出「综合最优（综合分 = 样本外年化 − 0.5×最大回撤，百分点）」
     和「收益最高（样本外年化最高）」，并展示全部策略的样本外指标，不替用户拍脑袋。
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from statistics import mean
from typing import Any, Dict, List, Optional, Sequence, Tuple

COST_ROUND_TRIP = 0.0014
COST_SIDE = COST_ROUND_TRIP / 2.0
CASH_ANNUAL = 0.015
RF_DAILY = CASH_ANNUAL / 252.0
WARMUP = 280
TRAIN_LEN = 500
TEST_LEN = 250
MIN_TEST_TAIL = 60
MIN_VALID_DAYS = WARMUP + TRAIN_LEN + MIN_TEST_TAIL
TARGET_VOL = 0.20
RISK_BUDGET = 0.02
STOP_ATR_MULT = 2.0
CACHE_VERSION = 7


def _default_root() -> Path:
    return Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------------------
# 市场策略库（规则、自动仓位方式、调研来源）
# ---------------------------------------------------------------------------
STRATEGY_META: Dict[str, Dict[str, Any]] = {
    "buy_hold": {
        "label": "买入持有",
        "category": "长期/基准",
        "walk": False,
        "rules": "区间起点开盘买入并持有，不择时；作为所有策略的对照基准。",
        "sizing": "100% 仓位",
        "source": "被动指数/长期投资经典基准",
        "source_url": "https://www.investopedia.com/investing/investing-strategies/",
        "grid": [{}],
    },
    "vol_target": {
        "label": "波动率目标持有",
        "category": "长期/低波",
        "walk": True,
        "rules": "始终持有，但每 21 个交易日按近 60 日实际波动率反向调整仓位；波动越高仓位越低。",
        "sizing": "仓位 = min(100%, 目标波动率 / 近60日年化波动率)",
        "source": "低波动因子与波动率缩放研究（Barroso & Santa-Clara；Wiley 量化综述）",
        "source_url": "https://onlinelibrary.wiley.com/doi/10.1111/joes.70178",
        "grid": [{"target_vol": 0.15}, {"target_vol": 0.20}, {"target_vol": 0.25}],
    },
    "dual_ma": {
        "label": "双均线趋势",
        "category": "趋势跟踪",
        "walk": True,
        "rules": "快线上穿慢线（金叉）次日开盘买入，下穿（死叉）次日开盘卖出；以趋势反转作为退出，不另加止损。",
        "sizing": "入场时按目标波动 20% 自动定仓，持有期固定",
        "source": "金圆统一证券均线策略研究（2005–2024 双均线年化 16.03% vs 中证全指 8.19%，含 5% 止损）",
        "source_url": "https://pdf.dfcfw.com/pdf/H3_AP202506161692006935_1.pdf",
        "grid": [{"fast": f, "slow": s} for f in (5, 10, 20) for s in (20, 40, 60, 120) if f < s],
    },
    "turtle": {
        "label": "海龟/唐奇安突破",
        "category": "趋势突破",
        "walk": True,
        "rules": "收盘突破前 N 日最高价买入；收盘跌破前 M 日最低价或跌破入场价−2×ATR 止损卖出；只做多。",
        "sizing": "风险预算 2% ÷ (2×ATR/价格) 自动定仓，上限 100%（原版海龟 1% 每单位、可加仓至 4 单位）",
        "source": "Original Turtle Trading Rules（Donchian 20/55 突破 + ATR N + 2N 止损）",
        "source_url": "http://www.shturl.cc/8e274712e9a4690aa8d8162c429c7c53",
        "grid": [{"entry_n": 20, "exit_n": 10}, {"entry_n": 55, "exit_n": 20}],
    },
    "momentum": {
        "label": "时序动量（12-1）",
        "category": "动量",
        "walk": True,
        "rules": "过去 L 日收益（跳过最近 S 日）> 0 且收盘价 > MA200 时持有，否则空仓；规避短期反转与长期下跌。",
        "sizing": "按目标波动 20% 自动定仓",
        "source": "Jegadeesh & Titman 动量；AQR/学术证据显示 A 股中期动量偏弱、需趋势过滤",
        "source_url": "https://www.anderson.ucla.edu/documents/sites/about/clubs/asam/4-AQR-A-New-Core-Equity-Paradigm.pdf",
        "grid": [{"lookback": 120, "skip": 0}, {"lookback": 120, "skip": 20}, {"lookback": 250, "skip": 0}, {"lookback": 250, "skip": 20}],
    },
    "macd": {
        "label": "MACD 金叉趋势",
        "category": "趋势/动量",
        "walk": True,
        "rules": "DIF 上穿 DEA（金叉）且收盘价 > MA60 时次日开盘买入，DIF 下穿 DEA 时卖出。",
        "sizing": "按目标波动 20% 自动定仓",
        "source": "技术指标经典规则（金圆统一证券研报亦引用 MACD 金叉/死叉多空信号）",
        "source_url": "https://www.investor.org.cn/xxzx/tjzl/tjnrgmjytx/bk/kj/jyxl_3467/202302/P020230227643093260118.pdf",
        "grid": [{"fast": 12, "slow": 26, "signal": 9}, {"fast": 10, "slow": 20, "signal": 7}, {"fast": 5, "slow": 15, "signal": 5}],
    },
    "pullback": {
        "label": "上升趋势回踩低吸",
        "category": "趋势回调",
        "walk": True,
        "rules": "收盘 > MA120 的长期上升趋势中，回踩到 MA20 下方（阈值可调）买入；回到 MA20 上方、跌破 2×ATR 止损或持有满 60 日卖出。",
        "sizing": "风险预算 2% ÷ (2×ATR/价格) 自动定仓",
        "source": "趋势跟踪中的回踩买入法（结合均线与波动率止损）",
        "source_url": "https://www.tup.tsinghua.edu.cn/upload/books/yz/105259-01.pdf",
        "grid": [{"pullback": 0.0}, {"pullback": 0.02}, {"pullback": 0.04}],
    },
    "mean_rev": {
        "label": "超跌均值回归（RSI/布林）",
        "category": "均值回归/反转",
        "walk": True,
        "rules": "RSI 超卖或收盘跌破布林下轨买入；RSI 修复、回到 MA20 上方、跌破 2×ATR 止损或持有满 20 日卖出。",
        "sizing": "风险预算 2% ÷ (2×ATR/价格) 自动定仓",
        "source": "A 股短期反转效应强于动量；RSI/布林带均值回归经典规则（中国投资者网、量化因子研究）",
        "source_url": "https://www.investor.org.cn/xxzx/tjzl/tjnrgmjytx/bk/kj/jyxl_3467/202302/P020230227643093260118.pdf",
        "grid": [{"mode": "rsi2"}, {"mode": "rsi14"}, {"mode": "boll"}],
    },
    "atr_grid": {
        "label": "ATR 网格波段做T",
        "category": "做T/网格",
        "walk": True,
        "rules": "50% 底仓长期持有；价格跌破 MA20−k×ATR 时把机动 50% 买满，涨到 MA20+k×ATR 或跌破 2×ATR 止损时卖出机动仓。日线收盘触发、次日开盘成交（无法判断日内先后顺序，故不假设同日高抛低吸）。",
        "sizing": "策略内固定 50% 底仓 + 50% 机动仓，自动按 ATR 触发，无需输入做T次数或仓位",
        "source": "网格交易（天勤量化示例）+ ATR 波动网格思想；日线近似执行，结果偏保守",
        "source_url": "https://tqsdk-python.readthedocs.io/en/latest/demo/strategy.html",
        "grid": [{"k": 0.3}, {"k": 0.5}, {"k": 0.7}],
    },
    "dca": {
        "label": "分批定投（12个月）",
        "category": "长期/定投",
        "walk": False,
        "rules": "每 21 个交易日把目标仓位提高约 1/12（按当时权益自动执行），12 个月后满仓持有；不择时。",
        "sizing": "每月加仓约 1/12 目标仓位，12 个月后满仓",
        "source": "长期定投/分批建仓经典做法（被动投资与成本平均法）",
        "source_url": "https://www.investopedia.com/investing/investing-strategies/",
        "grid": [{}],
    },
}

STRATEGY_ORDER = ["buy_hold", "vol_target", "dual_ma", "turtle", "momentum", "macd", "pullback", "mean_rev", "atr_grid", "dca"]


def load_long_kline(symbol: str, root: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    root = Path(root) if root else _default_root()
    fp = root / ".cache" / "long_kline" / f"A_{symbol}.json"
    if not fp.exists():
        return None
    try:
        return json.loads(fp.read_text(encoding="utf-8"))
    except Exception:
        return None


class Series:
    """一只股票的长历史日线 + 技术指标缓存（所有指标只用到当天收盘为止）。"""

    def __init__(self, rows: Sequence[Dict[str, Any]]):
        clean = []
        for r in rows:
            try:
                o, h, l, c = float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"])
            except (TypeError, ValueError, KeyError):
                continue
            if not (o > 0 and h > 0 and l > 0 and c > 0):
                continue
            ts = str(r.get("tradestatus", "1"))
            if ts not in ("1", "1.0", "True", "true"):
                continue
            clean.append(
                {
                    "date": str(r["date"]),
                    "open": o,
                    "high": h,
                    "low": l,
                    "close": c,
                    "preclose": float(r.get("preclose") or 0.0),
                    "volume": float(r.get("volume") or 0.0),
                    "amount": float(r.get("amount") or 0.0),
                    "turn": float(r.get("turn") or 0.0),
                    "pct_change": float(r.get("pct_change") or 0.0),
                    "is_st": str(r.get("is_st", "0")),
                }
            )
        self.rows = clean
        self.n = len(clean)
        self.dates = [r["date"] for r in clean]
        self.opens = [r["open"] for r in clean]
        self.highs = [r["high"] for r in clean]
        self.lows = [r["low"] for r in clean]
        self.closes = [r["close"] for r in clean]
        self.amounts = [r["amount"] for r in clean]
        self._sma: Dict[int, List[Optional[float]]] = {}
        self._atr: Dict[int, List[Optional[float]]] = {}
        self._rsi: Dict[int, List[Optional[float]]] = {}
        self._vol: Dict[int, List[Optional[float]]] = {}
        self._max_high: Dict[int, List[Optional[float]]] = {}
        self._min_low: Dict[int, List[Optional[float]]] = {}
        self._boll: Dict[Tuple[int, float], Tuple[List[Optional[float]], List[Optional[float]], List[Optional[float]]]] = {}
        self._ema_cache: Dict[str, List[Optional[float]]] = {}

    def sma(self, n: int) -> List[Optional[float]]:
        if n in self._sma:
            return self._sma[n]
        out: List[Optional[float]] = [None] * self.n
        if n <= self.n:
            s = sum(self.closes[:n])
            out[n - 1] = s / n
            for i in range(n, self.n):
                s += self.closes[i] - self.closes[i - n]
                out[i] = s / n
        self._sma[n] = out
        return out

    @staticmethod
    def _ema(vals: Sequence[Optional[float]], n: int) -> List[Optional[float]]:
        out: List[Optional[float]] = [None] * len(vals)
        prev: Optional[float] = None
        alpha = 2.0 / (n + 1.0)
        for i, v in enumerate(vals):
            if v is None:
                out[i] = prev
                continue
            prev = v if prev is None else alpha * v + (1.0 - alpha) * prev
            out[i] = prev
        return out

    def ema_close(self, n: int) -> List[Optional[float]]:
        key = f"c{n}"
        if key not in self._ema_cache:
            self._ema_cache[key] = self._ema(self.closes, n)
        return self._ema_cache[key]

    def macd(self, fast: int, slow: int, signal: int) -> Tuple[List[Optional[float]], List[Optional[float]], List[Optional[float]]]:
        key = f"macd{fast}_{slow}_{signal}"
        if key in self._ema_cache:
            return self._ema_cache[key]  # type: ignore[return-value]
        ef = self.ema_close(fast)
        es = self.ema_close(slow)
        dif = [None if (a is None or b is None) else a - b for a, b in zip(ef, es)]
        dea = self._ema(dif, signal)
        hist = [None if (d is None or e is None) else (d - e) * 2.0 for d, e in zip(dif, dea)]
        # 在前 slow 天缺数据时不允许交易
        for i in range(min(self.n, slow - 1)):
            dif[i] = None
            dea[i] = None
            hist[i] = None
        self._ema_cache[key] = (dif, dea, hist)  # type: ignore[assignment]
        return dif, dea, hist

    def atr(self, n: int = 14) -> List[Optional[float]]:
        if n in self._atr:
            return self._atr[n]
        tr: List[Optional[float]] = [None] * self.n
        for i in range(1, self.n):
            h, l, pc = self.highs[i], self.lows[i], self.closes[i - 1]
            tr[i] = max(h - l, abs(h - pc), abs(l - pc))
        out: List[Optional[float]] = [None] * self.n
        if self.n > n:
            first = sum(t for t in tr[1 : n + 1] if t is not None) / n
            out[n] = first
            prev = first
            for i in range(n + 1, self.n):
                t = tr[i]
                if t is None:
                    out[i] = prev
                    continue
                prev = (prev * (n - 1) + t) / n
                out[i] = prev
        self._atr[n] = out
        return out

    def rsi(self, n: int) -> List[Optional[float]]:
        if n in self._rsi:
            return self._rsi[n]
        out: List[Optional[float]] = [None] * self.n
        if self.n <= n:
            self._rsi[n] = out
            return out
        gains = [0.0] * self.n
        losses = [0.0] * self.n
        for i in range(1, self.n):
            d = self.closes[i] - self.closes[i - 1]
            gains[i] = max(d, 0.0)
            losses[i] = max(-d, 0.0)

        def calc(g: float, l: float) -> float:
            if l <= 0:
                return 100.0 if g > 0 else 50.0
            rs = g / l
            return 100.0 - 100.0 / (1.0 + rs)

        ag = sum(gains[1 : n + 1]) / n
        al = sum(losses[1 : n + 1]) / n
        out[n] = calc(ag, al)
        for i in range(n + 1, self.n):
            ag = (ag * (n - 1) + gains[i]) / n
            al = (al * (n - 1) + losses[i]) / n
            out[i] = calc(ag, al)
        self._rsi[n] = out
        return out

    def boll(self, n: int = 20, k: float = 2.0) -> Tuple[List[Optional[float]], List[Optional[float]], List[Optional[float]]]:
        key = (n, k)
        if key in self._boll:
            return self._boll[key]
        mid = self.sma(n)
        upper: List[Optional[float]] = [None] * self.n
        lower: List[Optional[float]] = [None] * self.n
        for i in range(n - 1, self.n):
            seg = self.closes[i - n + 1 : i + 1]
            m = mid[i]
            if m is None:
                continue
            var = sum((x - m) ** 2 for x in seg) / n
            sd = math.sqrt(max(var, 0.0))
            upper[i] = m + k * sd
            lower[i] = m - k * sd
        self._boll[key] = (upper, mid, lower)
        return upper, mid, lower

    def realized_vol(self, n: int = 60) -> List[Optional[float]]:
        """截至当日收盘的近 n 日年化波动率（日收益标准差×√252）。"""
        if n in self._vol:
            return self._vol[n]
        out: List[Optional[float]] = [None] * self.n
        rets = [None] * self.n
        for i in range(1, self.n):
            rets[i] = self.closes[i] / self.closes[i - 1] - 1.0 if self.closes[i - 1] > 0 else None
        for i in range(n, self.n):
            seg = [r for r in rets[i - n + 1 : i + 1] if r is not None]
            if len(seg) < max(10, n // 2):
                continue
            m = sum(seg) / len(seg)
            var = sum((x - m) ** 2 for x in seg) / max(1, len(seg) - 1)
            out[i] = math.sqrt(max(var, 0.0)) * math.sqrt(252.0)
        self._vol[n] = out
        return out

    def max_prev_high(self, n: int) -> List[Optional[float]]:
        if n in self._max_high:
            return self._max_high[n]
        out: List[Optional[float]] = [None] * self.n
        for i in range(n, self.n):
            out[i] = max(self.highs[i - n : i])
        self._max_high[n] = out
        return out

    def min_prev_low(self, n: int) -> List[Optional[float]]:
        if n in self._min_low:
            return self._min_low[n]
        out: List[Optional[float]] = [None] * self.n
        for i in range(n, self.n):
            out[i] = min(self.lows[i - n : i])
        self._min_low[n] = out
        return out


def _vol_weight(s: Series, i: int, target_vol: float = TARGET_VOL) -> float:
    v = s.realized_vol(60)[i] if 0 <= i < s.n else None
    if v is None or v <= 0:
        return 1.0
    return max(0.0, min(1.0, target_vol / v))


def _risk_weight(s: Series, i: int) -> float:
    a = s.atr(14)[i] if 0 <= i < s.n else None
    if a is None or a <= 0 or s.closes[i] <= 0:
        return 1.0
    risk_per_share = STOP_ATR_MULT * a / s.closes[i]
    if risk_per_share <= 0:
        return 1.0
    return max(0.0, min(1.0, RISK_BUDGET / risk_per_share))


def params_text(name: str, p: Dict[str, Any]) -> str:
    p = p or {}
    if name == "buy_hold":
        return "开盘买入并持有"
    if name == "vol_target":
        return f"目标波动 {int(round(float(p.get('target_vol', 0.2))*100))}% · 每21日再平衡"
    if name == "dual_ma":
        return f"MA{p.get('fast')} / MA{p.get('slow')}"
    if name == "turtle":
        return f"突破{p.get('entry_n')}日最高买入 · 跌破{p.get('exit_n')}日最低/2×ATR止损"
    if name == "momentum":
        return f"过去{p.get('lookback')}日收益(跳过{p.get('skip')}日)>0 且 收盘>MA200"
    if name == "macd":
        return f"MACD({p.get('fast')},{p.get('slow')},{p.get('signal')}) 金叉 + 收盘>MA60"
    if name == "pullback":
        v = float(p.get("pullback", 0.0)) * 100
        return f"收盘>MA120 且回踩 MA20 下方 {v:.0f}% 买入 · 回 MA20/2ATR止损/60日"
    if name == "mean_rev":
        m = p.get("mode")
        if m == "rsi2":
            return "RSI(2)≤10 买入 · ≥70 或 2ATR止损/20日"
        if m == "rsi14":
            return "RSI(14)≤30 买入 · ≥55 或 2ATR止损/20日"
        return "收盘≤布林下轨(20,2) 买入 · 回MA20 或 2ATR止损/20日"
    if name == "atr_grid":
        return f"50%底仓 + 50%机动 · MA20±{p.get('k')}×ATR 网格"
    if name == "dca":
        return "12个月分批建仓后持有"
    return json.dumps(p, ensure_ascii=False)


def _gen_targets(s: Series, name: str, params: Dict[str, Any], start: int, end: int) -> Tuple[List[float], Dict[str, Any]]:
    """生成 [start,end] 每个交易日开盘的目标仓位（权重 0~1），并返回期末状态。"""
    nlen = end - start + 1
    if nlen <= 0:
        return [], {}
    tw = [0.0] * nlen
    if name == "buy_hold":
        return [1.0] * nlen, {"holding": True, "entry_price": None, "stop_price": None, "entry_idx": None, "cur_weight": 1.0, "next_target": 1.0}
    if name == "dca":
        for j, i in enumerate(range(start, end + 1)):
            tw[j] = min(1.0, ((i - start) // 21 + 1) / 12.0)
        return tw, {"holding": True, "entry_price": None, "stop_price": None, "entry_idx": None, "cur_weight": tw[-1], "next_target": tw[-1]}

    closes, opens, highs, lows = s.closes, s.opens, s.highs, s.lows
    atr = s.atr(14)
    entry_price: Optional[float] = None
    stop_px: Optional[float] = None
    entry_idx: Optional[int] = None
    prev_w = 0.0
    pending = 0.0
    next_rebal = start + 21
    extra: Dict[str, Any] = {}

    # 指标准备
    fast = slow = None
    high_entry = low_exit = None
    mom: List[Optional[float]] = []
    ma200 = ma120 = ma60 = ma20 = None
    dif = dea = None
    rsi_arr = None
    boll_low = boll_mid = None
    vol_arr = None
    ema_short = None
    if name == "dual_ma":
        fast = s.sma(int(params["fast"]))
        slow = s.sma(int(params["slow"]))
    elif name == "turtle":
        high_entry = s.max_prev_high(int(params["entry_n"]))
        low_exit = s.min_prev_low(int(params["exit_n"]))
    elif name == "momentum":
        lb, sk = int(params["lookback"]), int(params["skip"])
        mom = [None] * s.n
        for i in range(lb + sk, s.n):
            mom[i] = closes[i - sk] / closes[i - sk - lb] - 1.0
        ma200 = s.sma(200)
    elif name == "macd":
        dif, dea, _ = s.macd(int(params["fast"]), int(params["slow"]), int(params["signal"]))
        ma60 = s.sma(60)
    elif name == "mean_rev":
        mode = params.get("mode")
        if mode == "boll":
            _upper, boll_mid, boll_low = s.boll(20, 2.0)
        elif mode == "rsi2":
            rsi_arr = s.rsi(2)
        else:
            rsi_arr = s.rsi(14)
    elif name == "pullback":
        ma120 = s.sma(120)
        ma20 = s.sma(20)
    elif name == "atr_grid":
        ma20 = s.sma(20)

    def entry_condition(i: int) -> bool:
        if i < 0:
            return False
        if name == "dual_ma":
            return fast[i] is not None and slow[i] is not None and fast[i] > slow[i]
        if name == "turtle":
            return high_entry[i] is not None and closes[i] > high_entry[i]
        if name == "momentum":
            return mom[i] is not None and mom[i] > 0 and ma200[i] is not None and closes[i] > ma200[i]
        if name == "macd":
            return dif[i] is not None and dea[i] is not None and dif[i] > dea[i] and ma60[i] is not None and closes[i] > ma60[i]
        if name == "mean_rev":
            mode = params.get("mode")
            if mode == "rsi2":
                return rsi_arr is not None and rsi_arr[i] is not None and rsi_arr[i] <= 10.0
            if mode == "rsi14":
                return rsi_arr is not None and rsi_arr[i] is not None and rsi_arr[i] <= 30.0
            return boll_low[i] is not None and closes[i] <= boll_low[i]
        if name == "pullback":
            return ma120[i] is not None and ma20[i] is not None and closes[i] > ma120[i] and closes[i] <= ma20[i] * (1.0 - float(params.get("pullback", 0.0)))
        if name == "atr_grid":
            a = atr[i]
            return ma20[i] is not None and a is not None and closes[i] <= ma20[i] - float(params["k"]) * a
        return False

    def exit_condition(i: int) -> bool:
        if i < 0:
            return False
        if name == "dual_ma":
            return fast[i] is not None and slow[i] is not None and fast[i] < slow[i]
        if name == "turtle":
            return low_exit[i] is not None and closes[i] < low_exit[i]
        if name == "momentum":
            return not entry_condition(i)
        if name == "macd":
            return dif[i] is not None and dea[i] is not None and dif[i] < dea[i]
        if name == "mean_rev":
            mode = params.get("mode")
            if mode == "rsi2":
                return rsi_arr is not None and rsi_arr[i] is not None and rsi_arr[i] >= 70.0
            if mode == "rsi14":
                return rsi_arr is not None and rsi_arr[i] is not None and rsi_arr[i] >= 55.0
            return boll_mid[i] is not None and closes[i] >= boll_mid[i]
        if name == "pullback":
            return ma20[i] is not None and closes[i] >= ma20[i]
        if name == "atr_grid":
            a = atr[i]
            return ma20[i] is not None and a is not None and closes[i] >= ma20[i] + float(params["k"]) * a
        return False

    # 起点（start-1 收盘）的初始目标
    if start > 0:
        if name == "vol_target":
            pending = _vol_weight(s, start - 1, float(params["target_vol"]))
        elif name == "atr_grid":
            pending = 0.5  # 50% 底仓
        elif entry_condition(start - 1):
            if name in ("turtle", "mean_rev", "pullback"):
                pending = _risk_weight(s, start - 1)
            else:
                pending = _vol_weight(s, start - 1, TARGET_VOL)
            if name == "macd":
                # 初始只要求多头排列，不强求当日恰好金叉
                pending = _vol_weight(s, start - 1, TARGET_VOL)
    elif name == "vol_target":
        pending = _vol_weight(s, 0, float(params["target_vol"]))
    elif name == "atr_grid":
        pending = 0.5

    for j, i in enumerate(range(start, end + 1)):
        w = max(0.0, min(1.0, pending))
        tw[j] = w
        # 开盘成交后的持仓状态（用于设置入场价/止损与当前状态）
        if name == "atr_grid":
            if prev_w < 0.75 and w > 0.75:
                entry_price = opens[i]
                entry_idx = i
                a_prev = atr[i - 1] if i > 0 and atr[i - 1] is not None else atr[i]
                stop_px = entry_price - STOP_ATR_MULT * a_prev if a_prev else None
            elif prev_w > 0.75 and w <= 0.75:
                entry_price = None
                entry_idx = None
                stop_px = None
        else:
            if prev_w <= 0 and w > 0:
                entry_price = opens[i]
                entry_idx = i
                if name in ("turtle", "mean_rev", "pullback"):
                    a_prev = atr[i - 1] if i > 0 and atr[i - 1] is not None else atr[i]
                    stop_px = entry_price - STOP_ATR_MULT * a_prev if a_prev else None
                else:
                    stop_px = None
            elif prev_w > 0 and w <= 0:
                entry_price = None
                entry_idx = None
                stop_px = None

        # 收盘评估下一交易日开盘的目标仓位
        next_w = w
        if name == "vol_target":
            if i >= next_rebal:
                next_w = _vol_weight(s, i, float(params["target_vol"]))
                next_rebal += 21
        elif name == "dual_ma":
            if w > 0:
                if exit_condition(i):
                    next_w = 0.0
            else:
                if entry_condition(i):
                    next_w = _vol_weight(s, i, TARGET_VOL)
        elif name == "turtle":
            if w > 0:
                if (stop_px is not None and closes[i] <= stop_px) or exit_condition(i):
                    next_w = 0.0
            else:
                if entry_condition(i):
                    next_w = _risk_weight(s, i)
        elif name == "momentum":
            if w > 0:
                if not entry_condition(i):
                    next_w = 0.0
            else:
                if entry_condition(i):
                    next_w = _vol_weight(s, i, TARGET_VOL)
        elif name == "macd":
            if w > 0:
                if dif[i] is not None and dea[i] is not None and dif[i] < dea[i]:
                    next_w = 0.0
            else:
                if (
                    i > 0
                    and dif[i] is not None
                    and dea[i] is not None
                    and dif[i - 1] is not None
                    and dea[i - 1] is not None
                    and dif[i - 1] <= dea[i - 1]
                    and dif[i] > dea[i]
                    and ma60[i] is not None
                    and closes[i] > ma60[i]
                ):
                    next_w = _vol_weight(s, i, TARGET_VOL)
        elif name == "mean_rev":
            if w > 0:
                time_up = entry_idx is not None and (i - entry_idx) >= 20
                if exit_condition(i) or (stop_px is not None and closes[i] <= stop_px) or time_up:
                    next_w = 0.0
            else:
                if entry_condition(i):
                    next_w = _risk_weight(s, i)
        elif name == "pullback":
            if w > 0:
                time_up = entry_idx is not None and (i - entry_idx) >= 60
                if exit_condition(i) or (stop_px is not None and closes[i] <= stop_px) or time_up:
                    next_w = 0.0
            else:
                if entry_condition(i):
                    next_w = _risk_weight(s, i)
        elif name == "atr_grid":
            if w > 0.75:
                if (stop_px is not None and closes[i] <= stop_px) or exit_condition(i):
                    next_w = 0.5
            else:
                if entry_condition(i):
                    next_w = 1.0

        pending = next_w
        prev_w = w

    cur_w = tw[-1]
    meta = {
        "holding": (cur_w > 0.5 if name == "atr_grid" else cur_w > 0.0),
        "entry_price": entry_price,
        "stop_price": stop_px,
        "entry_idx": entry_idx,
        "cur_weight": cur_w,
        "next_target": pending,
    }
    return tw, meta


def _execute_targets(
    s: Series,
    tw: Sequence[float],
    start: int,
    end: int,
    cost_side: float = COST_SIDE,
) -> Dict[str, Any]:
    """按目标权重逐日执行：开盘调仓、双边成本、现金利息、T+1 自然满足（下一交易日才可能卖出）。"""
    cash = 1.0
    units = 0.0
    curve: List[float] = []
    exposures: List[float] = []
    closed: List[float] = []
    rebalances = 0
    entry_equity: Optional[float] = None
    prev_target = 0.0
    for j, i in enumerate(range(start, end + 1)):
        px_open = s.opens[i]
        if px_open <= 0:
            curve.append(curve[-1] if curve else 1.0)
            exposures.append(0.0)
            continue
        target = max(0.0, min(1.0, tw[j] if j < len(tw) else 0.0))
        # 只在目标仓位发生变化时调仓；目标不变就持有、不因每天价格漂移而频繁再平衡
        changed = abs(target - prev_target) > 0.002
        if (target <= 0 and prev_target > 0) or (target > 0 and prev_target <= 0):
            changed = True
        if changed:
            eq_open = cash + units * px_open
            desired_val = target * eq_open
            cur_val = units * px_open
            delta = desired_val - cur_val
            if delta > 0 and cash > 0:
                buy_amt = min(delta, cash / (1.0 + cost_side))
                if buy_amt > 1e-9:
                    cost = buy_amt * cost_side
                    cash -= buy_amt + cost
                    units += buy_amt / px_open
                    rebalances += 1
            elif delta < 0 and units > 0:
                sell_val = min(-delta, units * px_open)
                if sell_val > 1e-9:
                    cost = sell_val * cost_side
                    cash += sell_val - cost
                    units -= sell_val / px_open
                    if units < -1e-9:
                        units = 0.0
                    rebalances += 1
            # 极端情况下四舍五入引起的小负现金归零
            if -1e-7 < cash < 0:
                cash = 0.0
        prev_target = target
        pos = units > 1e-9
        if pos and entry_equity is None:
            entry_equity = cash + units * px_open
        elif (not pos) and entry_equity is not None:
            eq_after = cash + units * px_open
            if entry_equity > 1e-9:
                closed.append(eq_after / entry_equity - 1.0)
            entry_equity = None
        # 现金按日计息
        if cash > 0:
            cash *= 1.0 + RF_DAILY
        eq_close = cash + units * s.closes[i]
        curve.append(eq_close)
        exposures.append((units * s.closes[i] / eq_close) if eq_close > 0 else 0.0)
    return {"curve": curve, "closed": closed, "rebalances": rebalances, "exposures": exposures}


def _metrics(
    curve: Sequence[float],
    closed: Sequence[float],
    days: int,
    exposure_pct: float,
    rebalances: int,
) -> Dict[str, Any]:
    if not curve or days <= 0:
        return {
            "total_return_pct": 0.0, "ann_pct": 0.0, "max_drawdown_pct": 0.0,
            "calmar": 0.0, "sharpe": 0.0, "trades": rebalances, "roundtrips": len(closed),
            "win_rate_pct": None, "exposure_pct": round(exposure_pct, 1),
        }
    final = curve[-1]
    total = (final - 1.0) * 100.0
    ann = (final ** (252.0 / max(1, days)) - 1.0) * 100.0 if final > 0 else -100.0
    peak = 1.0
    mdd = 0.0
    for eq in curve:
        if eq > peak:
            peak = eq
        dd = eq / peak - 1.0
        if dd < mdd:
            mdd = dd
    mdd_pct = mdd * 100.0
    rets: List[float] = []
    prev = 1.0
    for eq in curve:
        if prev > 0:
            rets.append(eq / prev - 1.0)
        prev = eq
    sharpe = 0.0
    if len(rets) > 2:
        m = sum(rets) / len(rets)
        var = sum((x - m) ** 2 for x in rets) / (len(rets) - 1)
        sd = math.sqrt(max(var, 0.0))
        if sd > 1e-12:
            sharpe = (m - RF_DAILY) / sd * math.sqrt(252.0)
    calmar = ann / max(1.0, abs(mdd_pct)) if ann > 0 else ann / max(1.0, abs(mdd_pct))
    win_rate = round(100.0 * sum(1 for r in closed if r > 0) / len(closed), 1) if closed else None
    return {
        "total_return_pct": round(total, 2),
        "ann_pct": round(ann, 2),
        "max_drawdown_pct": round(mdd_pct, 2),
        "calmar": round(calmar, 2),
        "sharpe": round(sharpe, 2),
        "trades": rebalances,
        "roundtrips": len(closed),
        "win_rate_pct": win_rate,
        "exposure_pct": round(exposure_pct, 1),
    }


def _simulate(s: Series, name: str, params: Dict[str, Any], start: int, end: int) -> Dict[str, Any]:
    tw, meta = _gen_targets(s, name, params, start, end)
    ex = _execute_targets(s, tw, start, end)
    days = end - start + 1
    exp_pct = 100.0 * sum(ex["exposures"]) / max(1, len(ex["exposures"]))
    m = _metrics(ex["curve"], ex["closed"], days, exp_pct, ex["rebalances"])
    return {
        **m,
        "curve": ex["curve"],
        "closed": ex["closed"],
        "exposures": ex["exposures"],
        "meta": meta,
        "tw": tw,
        "days": days,
    }


def _score(m: Dict[str, Any]) -> float:
    return float(m.get("ann_pct") or 0.0) - 0.5 * abs(float(m.get("max_drawdown_pct") or 0.0))


def _current_info(s: Series, name: str, params: Dict[str, Any], meta: Dict[str, Any]) -> Dict[str, Any]:
    """把期末状态翻译成用户能执行的当前操作（仓位自动计算，无需用户输入）。"""
    i = s.n - 1
    nxt = float(meta.get("next_target") or 0.0)
    cur = float(meta.get("cur_weight") or 0.0)
    holding = bool(meta.get("holding"))
    pos_pct = round(nxt * 100.0, 1)
    action = "持有" if nxt > 0.01 else ("次日卖出" if holding else "空仓/等待")
    if nxt > 0.01 and not holding:
        action = "次日买入"
    trigger = None
    stop = meta.get("stop_price")
    stop_v = round(stop, 2) if stop is not None else None
    if name == "buy_hold":
        action = "持有"
        pos_pct = 100.0
        text = "买入并持有，不择时；仓位 100%。"
    elif name == "dca":
        action = "定投/持有"
        pos_pct = 100.0
        text = "把资金分 12 个月分批买入（每 21 个交易日加仓约 1/12 目标仓位），之后持有；当前按计划满仓持有。"
    elif name == "vol_target":
        vol = s.realized_vol(60)[i]
        tv = float(params.get("target_vol", 0.2))
        action = "持有" if nxt > 0.01 else "空仓/等待"
        pos_pct = round((nxt if nxt > 0.01 else 0.0) * 100.0, 1)
        text = f"目标年化波动 {tv*100:.0f}% ÷ 近60日实际波动 {((vol or 0)*100):.1f}%，自动仓位约 {pos_pct:.0f}%；每 21 个交易日再平衡。"
    elif name == "dual_ma":
        f, sl = s.sma(int(params["fast"]))[i], s.sma(int(params["slow"]))[i]
        if nxt > 0.01:
            action = "持有" if holding else "次日买入"
            trigger = round(sl, 2) if sl is not None else None
            text = f"MA{params['fast']}（{f:.2f}）在 MA{params['slow']}（{sl:.2f}）上方；自动仓位约 {pos_pct:.0f}%，下穿则次日开盘卖出。"
        else:
            action = "次日卖出" if holding else "空仓/等待"
            trigger = round(sl, 2) if sl is not None else None
            text = f"MA{params['fast']}（{f:.2f}）在 MA{params['slow']}（{sl:.2f}）下方；等待重新金叉（次日开盘买入，按波动自动定仓）。"
    elif name == "turtle":
        hp = s.max_prev_high(int(params["entry_n"]))[i]
        lp = s.min_prev_low(int(params["exit_n"]))[i]
        if nxt > 0.01:
            action = "持有" if holding else "次日买入"
            trigger = stop_v
            text = f"多头持有；止损 {stop_v}（入场价−2×ATR）或收盘跌破 {params['exit_n']} 日最低 {lp:.2f} 卖出；自动仓位约 {pos_pct:.0f}%。"
        else:
            trigger = round(hp, 2) if hp is not None else None
            w = _risk_weight(s, i) * 100
            text = f"空仓等待；收盘突破前 {params['entry_n']} 日最高 {trigger} 次日开盘买入，止损 2×ATR，自动仓位约 {w:.0f}%。"
    elif name == "momentum":
        lb, sk = int(params["lookback"]), int(params["skip"])
        mval = s.closes[i - sk] / s.closes[i - sk - lb] - 1.0 if i - sk - lb >= 0 else None
        ma = s.sma(200)[i]
        cond = mval is not None and mval > 0 and ma is not None and s.closes[i] > ma
        if nxt > 0.01:
            text = f"{lb}日动量（跳过{sk}日）{mval*100:+.1f}% >0 且收盘 > MA200（{ma:.2f}）；持有，自动仓位约 {pos_pct:.0f}%。"
        else:
            text = f"动量/均线条件未满足（{lb}日动量 {((mval or 0)*100):+.1f}%，MA200 {ma:.2f}）；空仓等待条件恢复。"
    elif name == "macd":
        dif, dea, _ = s.macd(int(params["fast"]), int(params["slow"]), int(params["signal"]))
        d, e = dif[i], dea[i]
        if nxt > 0.01:
            text = f"DIF {d:.3f} > DEA {e:.3f}；持有，自动仓位约 {pos_pct:.0f}%，下穿则次日开盘卖出。"
        else:
            text = f"DIF {d:.3f} / DEA {e:.3f}；等待金叉且收盘 > MA60 后次日开盘买入。"
    elif name == "mean_rev":
        mode = params.get("mode")
        if mode == "boll":
            low, mid = s.boll(20, 2.0)[2][i], s.boll(20, 2.0)[1][i]
            if nxt > 0.01:
                text = f"超跌买入后持有；回到布林中轨 {mid:.2f} 或 2×ATR 止损（{stop_v}）或满 20 日卖出；自动仓位约 {pos_pct:.0f}%。"
            else:
                trigger = round(low, 2) if low is not None else None
                text = f"等待收盘跌破布林下轨 {trigger} 买入，止损 2×ATR，自动仓位约 {_risk_weight(s,i)*100:.0f}%，最长持有 20 日。"
        else:
            n = 2 if mode == "rsi2" else 14
            buy_th = 10.0 if mode == "rsi2" else 30.0
            sell_th = 70.0 if mode == "rsi2" else 55.0
            rv = s.rsi(n)[i]
            if nxt > 0.01:
                text = f"RSI({n}) {rv:.1f} 超跌买入后持有；RSI≥{sell_th:.0f}、2×ATR 止损（{stop_v}）或满 20 日卖出；自动仓位约 {pos_pct:.0f}%。"
            else:
                text = f"等待 RSI({n}) ≤ {buy_th:.0f} 买入（当前 {rv:.1f}），2×ATR 止损，自动仓位约 {_risk_weight(s,i)*100:.0f}%。"
    elif name == "pullback":
        ma20 = s.sma(20)[i]
        p = float(params.get("pullback", 0.0))
        if nxt > 0.01:
            text = f"上升趋势回踩买入后持有；回到 MA20（{ma20:.2f}）上方、2×ATR 止损（{stop_v}）或满 60 日卖出；自动仓位约 {pos_pct:.0f}%。"
        else:
            trigger = round(ma20 * (1 - p), 2) if ma20 is not None else None
            text = f"等待收盘 > MA120 且回踩到 {trigger}（MA20 下方 {p*100:.0f}%）买入；2×ATR 止损，自动仓位约 {_risk_weight(s,i)*100:.0f}%。"
    elif name == "atr_grid":
        ma20 = s.sma(20)[i]
        a = s.atr(14)[i]
        k = float(params["k"])
        buy_px = round(ma20 - k * a, 2) if ma20 is not None and a is not None else None
        sell_px = round(ma20 + k * a, 2) if ma20 is not None and a is not None else None
        if nxt > 0.75:
            action = "持有（含机动仓）" if holding else "次日买入机动仓"
            trigger = sell_px
            text = f"当前 100% 仓位（50% 底仓 + 50% 机动）；涨到 {sell_px} 或 2×ATR 止损（{stop_v}）次日开盘卖出机动仓，回落至 {buy_px} 再买回。"
        elif nxt > 0.4:
            action = "持有底仓（机动仓待低吸）" if not holding else "次日卖出机动仓"
            trigger = buy_px
            text = f"当前 50% 底仓 + 50% 现金；跌破 {buy_px} 次日开盘买满机动仓，涨到 {sell_px} 以上卖出机动仓。"
        else:
            action = "空仓/等待"
            text = "空仓等待。"
        pos_pct = round(nxt * 100.0, 1)
    else:
        text = "按策略规则执行。"

    return {
        "action": action,
        "position_weight_pct": pos_pct,
        "text": text,
        "trigger_price": trigger,
        "stop_price": stop_v,
        "next_target_pct": round(nxt * 100.0, 1),
    }


def _downsample_seq(seq: Sequence[Any], max_points: int = 90) -> List[Any]:
    """等距下采样，保留首尾，用于前端动态模拟器（不改变回测本身）。"""
    if not seq:
        return []
    if len(seq) <= max_points:
        return list(seq)
    step = (len(seq) - 1) / (max_points - 1)
    return [seq[min(len(seq) - 1, int(round(i * step)))] for i in range(max_points)]


def optimize_stock(
    symbol: str,
    root: Optional[Path] = None,
    meta_row: Optional[Dict[str, Any]] = None,
    use_cache: bool = True,
) -> Dict[str, Any]:
    """对单只股票跑全部策略的走步验证，返回逐策略结果、最优策略与当前自动操作建议。"""
    root = Path(root) if root else _default_root()
    meta_row = meta_row or {}
    raw = load_long_kline(symbol, root)
    if not raw:
        return {"ok": False, "symbol": symbol, "name": meta_row.get("name") or symbol, "reason": "尚无长历史日线缓存"}
    raw_rows = raw.get("rows") or []
    raw_end = str(raw.get("end") or "")
    if raw_end < "2026-12-01":
        return {"ok": False, "symbol": symbol, "name": meta_row.get("name") or symbol, "reason": f"长历史末端只到 {raw_end or '未知'}，未通过完整性校验"}
    raw_dates = [str(r.get("date") or "") for r in raw_rows]
    if raw_dates != sorted(raw_dates) or len(set(raw_dates)) != len(raw_dates):
        return {"ok": False, "symbol": symbol, "name": meta_row.get("name") or symbol, "reason": "长历史日期乱序或重复，未通过完整性校验"}
    cache_fp = root / ".cache" / "stock_opt" / f"A_{symbol}.json"
    if use_cache and cache_fp.exists():
        try:
            cached = json.loads(cache_fp.read_text(encoding="utf-8"))
            if (
                cached.get("cache_version") == CACHE_VERSION
                and cached.get("source_end") == raw.get("end")
                and cached.get("source_fetched_at") == raw.get("fetched_at")
                and (cached.get("result") or {}).get("ok")
            ):
                res = cached["result"]
                res["name"] = meta_row.get("name") or res.get("name") or symbol
                res["sector_name"] = meta_row.get("sector_name") or res.get("sector_name") or ""
                res["sector_color"] = meta_row.get("sector_color") or res.get("sector_color") or ""
                res["report_href"] = meta_row.get("report_href") or res.get("report_href") or ""
                res["rating"] = meta_row.get("rating") or res.get("rating") or ""
                res["overall_score"] = meta_row.get("overall_score", res.get("overall_score"))
                return res
        except Exception:
            pass

    s = Series(raw_rows)
    if s.n < MIN_VALID_DAYS:
        return {
            "ok": False, "symbol": symbol, "name": meta_row.get("name") or symbol,
            "reason": f"有效日线仅 {s.n} 条，历史不足（走步验证至少需要约 {MIN_VALID_DAYS} 个交易日，约 {MIN_VALID_DAYS/252:.1f} 年）",
            "data": {"n": s.n, "years": round(s.n / 252.0, 1)},
        }

    raw_n = len(raw_rows)
    suspend_days = sum(1 for r in raw_rows if str(r.get("tradestatus", "1")) not in ("1", "1.0"))
    st_days = sum(1 for r in s.rows if r.get("is_st") in ("1", "1.0"))
    recent_clean = s.rows[-756:]
    st_recent = sum(1 for r in recent_clean if r.get("is_st") in ("1", "1.0"))
    recent_since = recent_clean[0]["date"] if recent_clean else s.dates[0]
    suspend_recent = sum(1 for r in raw_rows if str(r.get("date", "")) >= recent_since and str(r.get("tradestatus", "1")) not in ("1", "1.0"))
    recent = s.rows[-60:]
    avg_amount_60 = mean([r["amount"] for r in recent if r["amount"] > 0]) if any(r["amount"] > 0 for r in recent) else 0.0
    years = s.n / 252.0

    # 走步折
    folds_idx: List[Tuple[int, int, int, int]] = []
    test_start = WARMUP + TRAIN_LEN
    while test_start < s.n:
        remaining = s.n - test_start
        if remaining < MIN_TEST_TAIL:
            break
        test_end = min(s.n - 1, test_start + TEST_LEN - 1)
        folds_idx.append((test_start - TRAIN_LEN, test_start - 1, test_start, test_end))
        if test_end >= s.n - 1:
            break
        test_start += TEST_LEN
    if not folds_idx:
        return {
            "ok": False, "symbol": symbol, "name": meta_row.get("name") or symbol,
            "reason": f"有效历史 {s.n} 日（{years:.1f} 年），不足以做走步验证",
            "data": {"n": s.n, "years": round(years, 1)},
        }

    oos_start_idx = folds_idx[0][2]
    oos_end_idx = folds_idx[-1][3]
    oos_days_total = sum(f[3] - f[2] + 1 for f in folds_idx)
    # 前端动态模拟器统一时间轴：样本外起止日期等距下采样 90 个日期点
    _oos_dates_raw = s.dates[oos_start_idx: oos_end_idx + 1]
    oos_dates: List[str] = [str(d) for d in _downsample_seq(_oos_dates_raw, 90)] if _oos_dates_raw else []
    fold_dates = [
        {
            "train_start": s.dates[f[0]], "train_end": s.dates[f[1]],
            "test_start": s.dates[f[2]], "test_end": s.dates[f[3]],
        }
        for f in folds_idx
    ]

    strategy_results: Dict[str, Dict[str, Any]] = {}
    # 先用最后一折的数据结构占位，后面逐策略累计
    for name in STRATEGY_ORDER:
        info = STRATEGY_META[name]
        grid = info["grid"]
        if not info.get("walk"):
            # 买入持有 / 定投：在同一段样本外区间连续回测
            params = grid[0]
            sim = _simulate(s, name, params, oos_start_idx, oos_end_idx)
            m = {k: sim[k] for k in ("total_return_pct", "ann_pct", "max_drawdown_pct", "calmar", "sharpe", "trades", "roundtrips", "win_rate_pct", "exposure_pct")}
            cur_sim = _simulate(s, name, params, max(oos_start_idx, s.n - 260), s.n - 1)
            strategy_results[name] = {
                "name": name, "label": info["label"], "category": info["category"],
                "params": params, "params_text": params_text(name, params),
                "oos": m, "score": round(_score(m), 2),
                "current": _current_info(s, name, params, cur_sim["meta"]),
                "folds": [], "curve": sim["curve"],
                "params_history": [params_text(name, params)] * len(folds_idx),
            }
            continue

        # 走步：每折在训练窗里给本策略选参数，再到测试窗做样本外测试，滚动拼接
        stitched: List[float] = [1.0]
        closed_all: List[float] = []
        reb_total = 0
        exp_weighted = 0.0
        days_total = 0
        fold_records: List[Dict[str, Any]] = []
        last_params = grid[0]
        for (tr_s, tr_e, te_s, te_e) in folds_idx:
            best_p = grid[0]
            best_train: Optional[Dict[str, Any]] = None
            for p in grid:
                sim_tr = _simulate(s, name, p, tr_s, tr_e)
                if sim_tr["trades"] < 1 and name not in ("vol_target",):
                    continue
                if sim_tr["exposure_pct"] < 5 and name not in ("vol_target",):
                    continue
                sc = _score(sim_tr)
                if best_train is None or sc > best_train["_score"]:
                    sim_tr["_score"] = sc
                    best_train = sim_tr
                    best_p = p
            if best_train is None:
                # 训练期没有产生交易：选第一个参数，训练指标按该参数记录
                best_p = grid[0]
                best_train = _simulate(s, name, best_p, tr_s, tr_e)
                best_train["_score"] = _score(best_train)
            test_res = _simulate(s, name, best_p, te_s, te_e)
            base = stitched[-1]
            for eq in test_res["curve"]:
                stitched.append(base * eq)
            closed_all.extend(test_res["closed"])
            reb_total += test_res["trades"]
            exp_weighted += (test_res["exposure_pct"] / 100.0) * test_res["days"]
            days_total += test_res["days"]
            last_params = best_p
            fold_records.append(
                {
                    **fold_dates[len(fold_records)],
                    "params": best_p,
                    "params_text": params_text(name, best_p),
                    "train_ann_pct": round(best_train.get("ann_pct", 0.0), 2),
                    "train_mdd_pct": round(best_train.get("max_drawdown_pct", 0.0), 2),
                    "test_return_pct": round(test_res.get("total_return_pct", 0.0), 2),
                    "test_ann_pct": round(test_res.get("ann_pct", 0.0), 2),
                    "test_mdd_pct": round(test_res.get("max_drawdown_pct", 0.0), 2),
                    "test_trades": test_res.get("trades", 0),
                    "test_exposure_pct": test_res.get("exposure_pct", 0.0),
                }
            )
        oos_m = _metrics(stitched, closed_all, days_total, 100.0 * exp_weighted / max(1, days_total), reb_total)
        # 最新状态：用最后一折选出的参数，从最后一折测试起点跑到最新一天
        last_fold = folds_idx[-1]
        cur_sim = _simulate(s, name, last_params, last_fold[2], s.n - 1)
        strategy_results[name] = {
            "name": name, "label": info["label"], "category": info["category"],
            "params": last_params, "params_text": params_text(name, last_params),
            "oos": oos_m, "score": round(_score(oos_m), 2),
            "current": _current_info(s, name, last_params, cur_sim["meta"]),
            "folds": fold_records, "curve": stitched,
            "params_history": [f["params_text"] for f in fold_records],
        }

    # 选择综合最优与收益最高
    candidates = []
    for name in STRATEGY_ORDER:
        r = strategy_results[name]
        m = r["oos"]
        # 平均仓位至少 25%，避免“几乎一直空仓、靠现金利息压低回撤”的策略靠综合分取巧
        eligible = m["trades"] >= 1 and m["exposure_pct"] >= 25.0
        if name in ("buy_hold", "dca"):
            eligible = True
        if eligible:
            candidates.append(r)
    if not candidates:
        candidates = [strategy_results["buy_hold"]]
    best = max(candidates, key=lambda r: (r["score"], r["oos"]["ann_pct"]))
    best_return = max(candidates, key=lambda r: (r["oos"]["ann_pct"], r["score"]))
    bh = strategy_results["buy_hold"]
    beat_bh_score = best["score"] > bh["score"]
    beat_bh_ret = best["oos"]["ann_pct"] > bh["oos"]["ann_pct"]
    if best["name"] == "buy_hold":
        verdict_level = "good"
        verdict_text = "综合最优就是买入持有：其余策略在样本外没有跑赢它的风险调整后收益"
    elif beat_bh_score and beat_bh_ret:
        verdict_level = "good"
        verdict_text = f"综合最优：{best['label']}（样本外年化 {best['oos']['ann_pct']:+.1f}%、回撤 {best['oos']['max_drawdown_pct']:.1f}%），同时跑赢买入持有（年化 {bh['oos']['ann_pct']:+.1f}%）"
    elif beat_bh_score:
        verdict_level = "ok"
        verdict_text = f"综合最优：{best['label']}（样本外年化 {best['oos']['ann_pct']:+.1f}%、回撤 {best['oos']['max_drawdown_pct']:.1f}%），风险调整后优于买入持有，但年化未超过买入持有（{bh['oos']['ann_pct']:+.1f}%）"
    else:
        verdict_level = "weak"
        verdict_text = f"综合最优仍是买入持有或未明显跑赢：{best['label']}（样本外年化 {best['oos']['ann_pct']:+.1f}%、回撤 {best['oos']['max_drawdown_pct']:.1f}%），同期买入持有年化 {bh['oos']['ann_pct']:+.1f}%"

    # 可信度分级
    if years >= 5.0 and avg_amount_60 >= 3e8 and st_recent == 0 and suspend_recent <= 10 and len(folds_idx) >= 2:
        tier = "A"
    elif years >= 3.5 and avg_amount_60 >= 1e8 and st_recent == 0 and len(folds_idx) >= 1:
        tier = "B"
    else:
        tier = "C"

    # 组装对外结果（只保留 best 的曲线和逐折；其余策略保留摘要）
    strat_list = []
    for name in STRATEGY_ORDER:
        r = strategy_results[name]
        item = {
            "name": name, "label": r["label"], "category": r["category"],
            "params": r["params"], "params_text": r["params_text"],
            "oos": r["oos"], "score": r["score"], "current": r["current"],
            "is_best": name == best["name"], "is_best_return": name == best_return["name"],
            "folds_count": len(folds_idx),
            "curve": [round(float(x), 4) for x in _downsample_seq(r.get("curve") or [], 90)],
        }
        strat_list.append(item)
    strat_list.sort(key=lambda x: (-x["score"], -x["oos"]["ann_pct"]))

    result = {
        "ok": True,
        "symbol": symbol,
        "name": meta_row.get("name") or symbol,
        "sector_name": meta_row.get("sector_name") or "",
        "report_href": meta_row.get("report_href") or "",
        "rating": meta_row.get("rating") or "",
        "overall_score": meta_row.get("overall_score"),
        "latest_price": s.closes[-1],
        "latest_date": s.dates[-1],
        "data": {
            "n": s.n, "raw_n": raw_n, "years": round(years, 1),
            "start": s.dates[0], "end": s.dates[-1],
            "avg_amount_60_yi": round(avg_amount_60 / 1e8, 2),
            "st_days": st_days, "suspend_days": suspend_days,
            "st_recent": st_recent, "suspend_recent": suspend_recent,
            "folds": len(folds_idx), "oos_days": oos_days_total,
        },
        "trust": {
            "tier": tier,
            "label": {"A": "高可信 · 优先", "B": "中等可信", "C": "低可信 · 仅参考"}.get(tier, ""),
            "reasons": [
                f"历史 {years:.1f} 年（{s.n} 个交易日）",
                f"近 60 日日均成交额 {avg_amount_60 / 1e8:.2f} 亿",
                f"近 3 年 ST {st_recent} 天、停牌 {suspend_recent} 行（全历史 ST {st_days} 天、停牌 {suspend_days} 行）",
                f"走步 {len(folds_idx)} 折 · 样本外 {oos_days_total} 个交易日",
            ],
        },
        "verdict": {"level": verdict_level, "text": verdict_text},
        "best": {
            "name": best["name"], "label": best["label"], "category": best["category"],
            "params": best["params"], "params_text": best["params_text"],
            "oos": best["oos"], "score": best["score"],
            "current": best["current"], "folds": best["folds"],
            "curve": [round(float(x), 4) for x in _downsample_seq(best["curve"], 90)],
        },
        "curve_dates": list(oos_dates),
        "best_return": {
            "name": best_return["name"], "label": best_return["label"],
            "params_text": best_return["params_text"],
            "oos": best_return["oos"], "score": best_return["score"],
            "current": best_return["current"],
        },
        "buy_hold": {
            "name": "buy_hold", "label": "买入持有",
            "params_text": params_text("buy_hold", {}),
            "oos": bh["oos"], "score": bh["score"],
            "current": bh["current"],
            "curve": [round(float(x), 4) for x in _downsample_seq(bh["curve"], 90)],
        },
        "strategies": strat_list,
        "strategy_meta": {k: {kk: v[kk] for kk in ("label", "category", "rules", "sizing", "source", "source_url")} for k, v in STRATEGY_META.items()},
    }
    try:
        cache_fp.parent.mkdir(parents=True, exist_ok=True)
        cache_fp.write_text(
            json.dumps(
                {"cache_version": CACHE_VERSION, "source_end": raw.get("end"), "source_fetched_at": raw.get("fetched_at"), "result": result},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
    except Exception:
        pass
    return result


def _opt_worker(task: Tuple[str, str, Dict[str, Any], bool]) -> Dict[str, Any]:
    sym, root_str, row, use_cache = task
    try:
        res = optimize_stock(sym, Path(root_str), row, use_cache=use_cache)
    except Exception as exc:
        res = {"ok": False, "symbol": sym, "name": row.get("name") or sym, "reason": f"{type(exc).__name__}: {exc}"}
    if res.get("ok"):
        res["name"] = row.get("name") or res.get("name")
        res["sector_name"] = row.get("sector_name") or res.get("sector_name")
        res["sector_color"] = row.get("sector_color") or ""
    return res


def optimize_all(
    stocks: Sequence[Dict[str, Any]],
    root: Optional[Path] = None,
    max_stocks: Optional[int] = None,
    use_cache: bool = True,
    jobs: int = 1,
) -> Dict[str, Any]:
    root = Path(root) if root else _default_root()
    seen = set()
    tasks: List[Tuple[str, str, Dict[str, Any], bool]] = []
    row_by_sym: Dict[str, Dict[str, Any]] = {}
    for row in stocks:
        if str(row.get("market") or "A") != "A":
            continue
        sym = str(row.get("symbol") or "")
        if not sym or sym in seen:
            continue
        seen.add(sym)
        if max_stocks and len(tasks) >= max_stocks:
            break
        tasks.append((sym, str(root), row, use_cache))
        row_by_sym[sym] = row
    if jobs > 1 and len(tasks) > 1:
        from concurrent.futures import ProcessPoolExecutor, as_completed

        raw_results: List[Dict[str, Any]] = []
        with ProcessPoolExecutor(max_workers=jobs) as ex:
            futs = [ex.submit(_opt_worker, t) for t in tasks]
            for fut in as_completed(futs):
                try:
                    raw_results.append(fut.result())
                except Exception as exc:
                    raw_results.append({"ok": False, "symbol": "?", "name": "?", "reason": f"{type(exc).__name__}: {exc}"})
    else:
        raw_results = [_opt_worker(t) for t in tasks]
    results: List[Dict[str, Any]] = []
    skipped: List[Dict[str, Any]] = []
    for res in raw_results:
        if res.get("ok"):
            results.append(res)
        else:
            row = row_by_sym.get(str(res.get("symbol") or ""), {})
            skipped.append({"symbol": res.get("symbol") or "?", "name": res.get("name") or row.get("name") or "?", "reason": res.get("reason") or "失败", "data": res.get("data")})
    tier_rank = {"A": 0, "B": 1, "C": 2}
    results.sort(key=lambda r: (tier_rank.get((r.get("trust") or {}).get("tier"), 9), -(r.get("best") or {}).get("score", -999)))
    return {
        "ok": bool(results),
        "generated_from": ".cache/long_kline/A_*.json（baostock / 新浪证券前复权日线）",
        "assumptions": {
            "cost_round_trip_pct": round(COST_ROUND_TRIP * 100.0, 2),
            "cash_annual_pct": round(CASH_ANNUAL * 100.0, 2),
            "train_days": TRAIN_LEN,
            "test_days": TEST_LEN,
            "warmup_days": WARMUP,
            "min_test_tail": MIN_TEST_TAIL,
            "target_vol_pct": round(TARGET_VOL * 100.0, 1),
            "risk_budget_pct": round(RISK_BUDGET * 100.0, 1),
            "stop_atr_mult": STOP_ATR_MULT,
            "score_formula": "样本外年化 − 0.5×最大回撤（百分点）",
            "strategy_meta": {k: {kk: v[kk] for kk in ("label", "category", "rules", "sizing", "source", "source_url")} for k, v in STRATEGY_META.items()},
            "strategy_order": STRATEGY_ORDER,
        },
        "results": results,
        "skipped": skipped,
        "count": len(results),
        "total_a": len([r for r in results if (r.get("trust") or {}).get("tier") == "A"]),
    }


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="单股多策略收益最大化回测（自动仓位）")
    ap.add_argument("--symbol", help="只回测一只")
    ap.add_argument("--max", type=int, default=None, help="最多回测前 N 只 A 股（调试用）")
    ap.add_argument("--jobs", type=int, default=1, help="并行进程数")
    ap.add_argument("--refresh", action="store_true", help="忽略结果缓存重新计算")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    rd = _default_root()
    if args.symbol:
        m = json.loads((rd / "docs" / "manifest.json").read_text(encoding="utf-8"))
        row = next((x for x in m.get("stocks") or [] if str(x.get("symbol")) == args.symbol), {})
        res = optimize_stock(args.symbol, rd, row, use_cache=not args.refresh)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            if not res.get("ok"):
                print("FAILED:", res.get("reason"))
            else:
                print(f"{res['name']} {res['symbol']} tier={res['trust']['tier']}  {res['verdict']['text']}")
                print("best:", res["best"]["label"], res["best"]["params_text"], res["best"]["oos"], res["best"]["current"])
                print("best_return:", res["best_return"]["label"], res["best_return"]["params_text"], res["best_return"]["oos"])
                print("buy_hold:", res["buy_hold"]["oos"])
                print("strategies:")
                for st in res["strategies"]:
                    o = st["oos"]
                    print(f"  {st['label']:14s} ann={o['ann_pct']:7.2f}% mdd={o['max_drawdown_pct']:7.2f}% sharpe={o['sharpe']:5.2f} calmar={o['calmar']:5.2f} trades={o['trades']:3d} exp={o['exposure_pct']:5.1f}% score={st['score']:7.2f}  {st['params_text']}")
    else:
        m = json.loads((rd / "docs" / "manifest.json").read_text(encoding="utf-8"))
        res = optimize_all(m.get("stocks") or [], rd, max_stocks=args.max, use_cache=not args.refresh, jobs=args.jobs)
        print("ok", res["ok"], "count", res["count"], "A", res["total_a"], "skipped", len(res["skipped"]))
        for r in res["results"][:15]:
            print(r["symbol"], r["name"], r["trust"]["tier"], "best:", r["best"]["label"], r["best"]["oos"]["ann_pct"], "mdd", r["best"]["oos"]["max_drawdown_pct"], "bh", r["buy_hold"]["oos"]["ann_pct"], "now:", r["best"]["current"]["action"], r["best"]["current"]["position_weight_pct"])
        for sk in res["skipped"][:10]:
            print("skip", sk)