"""统一执行 / 成本模型（T3 回测层）。

本模块把 ``stock_research/strategies/paper_trading.py`` 中已经成文的交易规则提取为
可复用的纯函数与默认参数，**默认值与 paper_trading.py 完全一致，不得自行改数**：

- 佣金万 2.5（单笔最低 5 元）；
- 印花税万 5，仅卖出收取；
- 过户费十万分之一，双边收取；
- 单边滑点万 5；
- A 股按 100 股一手向下取整；
- T 日收盘出信号，T+1 开盘成交（本模块只做成本测算与可成交性判断，
  不负责信号生成与订单编排）。

涨跌停 / 停牌规则与 paper_trading.py 的 ``execute_orders`` 保持一致：

- 开盘价相对前收盘判断：买入在涨停附近（``open >= prev_close*(1+limit-0.002)``）
  不可成交；卖出在跌停附近（``open <= prev_close*(1-limit+0.002)``）不可成交；
- 成交量为 0 视为停牌，不可成交；
- 开盘价 / 前收盘 / 成交量缺失或非正，明确返回「不可判定」（None），
  不假设可成交。

口径约定（务必与测试一起锁定）
------------------------------
``buy_cost(amount, model)`` / ``sell_proceeds(amount, model)`` 的 ``amount`` 指
**按含滑点成交价计的成交总额（gross）**，即 paper_trading.py 中的
``gross = shares * px``，其中 ``px`` 已经是含滑点的成交价。

- 买入：``px = open*(1+slippage)``，总支出 ``total = gross + fee``；
- 卖出：``px = open*(1-slippage)``，净到手 ``total = gross - fee``；
- 费用明细字段：``commission`` / ``stamp`` / ``transfer`` / ``slippage`` / ``fee`` / ``total``；
  其中买入 ``stamp = 0``；``slippage`` 为内嵌在成交价里的滑点金额（信息字段），
  不重复计入 ``fee`` 与 ``total``。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, asdict
from typing import Any, Dict, Optional

__all__ = [
    "CostModel",
    "TradeCost",
    "buy_cost",
    "sell_proceeds",
    "round_lot",
    "limit_pct_of",
    "tradable_at_open",
]

#: 涨跌停判定容差（paper_trading.py 中写死的 0.002）
LIMIT_TOLERANCE = 0.002


@dataclass(frozen=True)
class CostModel:
    """交易成本默认参数，数值与 paper_trading.py 第 53~58 行常量一一对应。

    Attributes:
        commission_rate: 佣金率（万 2.5 = 0.00025）。
        min_commission: 单笔最低佣金（元）。
        stamp_duty: 印花税率（万 5 = 0.0005），仅卖出。
        transfer_fee: 过户费率（十万分之一 = 0.00001），双边。
        slippage: 单边滑点（万 5 = 0.0005）。
        lot_size: 每手股数（A 股 100 股）。
        cost_mult: 成本压力倍数，对应 paper_trading.execute_orders 的 ``cost_mult``，
            默认 1.0，不改变基准口径。
        extra_cost_bps: 额外成本（基点），对应 ``extra_cost_bps``，默认 0.0，
            不改变基准口径。
    """

    commission_rate: float = 0.00025
    min_commission: float = 5.0
    stamp_duty: float = 0.0005
    transfer_fee: float = 0.00001
    slippage: float = 0.0005
    lot_size: int = 100
    cost_mult: float = 1.0
    extra_cost_bps: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        """序列化为普通字典，便于写入回测结果的 cost_assumptions。"""
        return asdict(self)


@dataclass(frozen=True)
class TradeCost:
    """单笔成交的成本 / 金额明细。

    Attributes:
        side: ``"BUY"`` 或 ``"SELL"``。
        gross: 按含滑点成交价计的成交总额。
        commission: 佣金（已套用最低佣金与 cost_mult）。
        stamp: 印花税（买入恒为 0）。
        transfer: 过户费。
        slippage: 内嵌滑点金额（信息字段，不计入 fee）。
        extra: 额外成本（extra_cost_bps 折算），计入 fee。
        fee: 费用合计（commission + stamp + transfer + extra）。
        total: 买入为总支出（gross + fee）；卖出为净到手（gross - fee）。
    """

    side: str
    gross: float
    commission: float
    stamp: float
    transfer: float
    slippage: float
    extra: float
    fee: float
    total: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _is_missing(v: Any) -> bool:
    if v is None:
        return True
    try:
        f = float(v)
    except (TypeError, ValueError):
        return True
    return math.isnan(f) or math.isinf(f)


def buy_cost(amount: float, model: Optional[CostModel] = None) -> TradeCost:
    """测算买入费用与总支出。

    Args:
        amount: 按含滑点成交价计的成交总额 gross（``shares * px``，px 已含滑点）。
        model: 成本参数；缺省使用 ``CostModel`` 默认值。

    Returns:
        TradeCost：``stamp = 0``，``total = gross + fee``。
    """
    model = model or CostModel()
    gross = float(amount or 0.0)
    if gross <= 0:
        return TradeCost(
            side="BUY",
            gross=0.0,
            commission=0.0,
            stamp=0.0,
            transfer=0.0,
            slippage=0.0,
            extra=0.0,
            fee=0.0,
            total=0.0,
        )

    mult = 1.0 if model.cost_mult is None else max(0.0, float(model.cost_mult))
    extra_rate = max(0.0, float(model.extra_cost_bps or 0.0)) / 10000.0

    commission = max(gross * model.commission_rate, model.min_commission) * mult
    stamp = 0.0
    transfer = gross * model.transfer_fee * mult
    extra = gross * extra_rate
    # 内嵌滑点金额：px = open*(1+slippage)，gross/(1+slippage) 为开盘参考价 gross
    slippage = gross * model.slippage * mult / (1.0 + model.slippage)
    fee = commission + stamp + transfer + extra
    total = gross + fee
    return TradeCost(
        side="BUY",
        gross=gross,
        commission=commission,
        stamp=stamp,
        transfer=transfer,
        slippage=slippage,
        extra=extra,
        fee=fee,
        total=total,
    )


def sell_proceeds(amount: float, model: Optional[CostModel] = None) -> TradeCost:
    """测算卖出费用与净到手金额。

    Args:
        amount: 按含滑点成交价计的成交总额 gross（``shares * px``，px 已含滑点）。
        model: 成本参数；缺省使用 ``CostModel`` 默认值。

    Returns:
        TradeCost：``stamp = gross*stamp_duty*mult``，``total = gross - fee``。
    """
    model = model or CostModel()
    gross = float(amount or 0.0)
    if gross <= 0:
        return TradeCost(
            side="SELL",
            gross=0.0,
            commission=0.0,
            stamp=0.0,
            transfer=0.0,
            slippage=0.0,
            extra=0.0,
            fee=0.0,
            total=0.0,
        )

    mult = 1.0 if model.cost_mult is None else max(0.0, float(model.cost_mult))
    extra_rate = max(0.0, float(model.extra_cost_bps or 0.0)) / 10000.0

    commission = max(gross * model.commission_rate, model.min_commission) * mult
    stamp = gross * model.stamp_duty * mult
    transfer = gross * model.transfer_fee * mult
    extra = gross * extra_rate
    # 内嵌滑点金额：px = open*(1-slippage)，gross/(1-slippage) 为开盘参考价 gross
    slippage = gross * model.slippage * mult / (1.0 - model.slippage)
    fee = commission + stamp + transfer + extra
    total = gross - fee
    return TradeCost(
        side="SELL",
        gross=gross,
        commission=commission,
        stamp=stamp,
        transfer=transfer,
        slippage=slippage,
        extra=extra,
        fee=fee,
        total=total,
    )


def round_lot(shares: int, model: Optional[CostModel] = None) -> int:
    """按 A 股整手向下取整（默认 100 股一手）。

    例：1234 股 → 1200 股；99 股 → 0 股；100 股 → 100 股。
    """
    model = model or CostModel()
    lot = int(model.lot_size or 100)
    try:
        n = int(shares)
    except (TypeError, ValueError):
        return 0
    if n <= 0:
        return 0
    return (n // lot) * lot


def limit_pct_of(code: str, name: Optional[str] = None) -> float:
    """根据证券代码与名称推断涨跌停幅度（返回小数比例，如 0.05 / 0.10 / 0.20 / 0.30）。

    - ``92`` / ``8`` / ``4`` 开头 → 30%（北交所）；
    - ``300`` / ``301`` / ``302`` / ``688`` / ``689`` 开头 → 20%（创业板/科创板）；
    - 主板 ST / *ST → 5%；
    - 其余 → 10%。
    """
    c = str(code or "").strip().zfill(6)
    if c.startswith(("92", "8", "4")):
        return 0.30
    if c.startswith(("300", "301", "302", "688", "689")):
        return 0.20
    if name and "ST" in str(name).upper():
        return 0.05
    return 0.10


def tradable_at_open(
    prev_close: Any,
    open_price: Any,
    side: str,
    limit_pct: Optional[float] = None,
    volume: Any = None,
    code: Optional[str] = None,
) -> Optional[bool]:
    """判断 T+1 开盘是否可成交。

    Args:
        prev_close: 前一交易日收盘价。
        open_price: 当日开盘价。
        side: ``"BUY"`` 或 ``"SELL"``（不区分大小写）。
        limit_pct: 涨跌停比例（小数，如 0.10）；为 None 时按 ``code`` 推断。
        volume: 当日成交量。``None`` / 非数值 / NaN 视为字段缺失，返回不可判定；
            ``<=0`` 视为停牌不可成交；``>0`` 才进入涨跌停判定。
        code: 证券代码，用于在未显式给出 limit_pct 时推断涨跌停幅度。

    Returns:
        - ``True``：可成交（价格有效、成交量大于 0、未触涨跌停）；
        - ``False``：不可成交（涨停封死 / 跌停封死 / 停牌）；
        - ``None``：不可判定（价格或成交量缺失、非正、非数值，或无法推断涨跌停幅度）。
          调用方若只有价格数据，必须显式处理 ``None``，不得当作可成交。
    """
    side_norm = str(side or "").upper()
    if side_norm not in ("BUY", "SELL"):
        return None

    if _is_missing(open_price) or float(open_price) <= 0:
        return None
    if _is_missing(prev_close) or float(prev_close) <= 0:
        return None

    # 成交量：缺失/非数值 → 不可判定；0（或非正）→ 停牌不可成交
    if _is_missing(volume):
        return None
    if float(volume) <= 0:
        return False

    if limit_pct is None:
        if code is None:
            return None
        limit_pct = limit_pct_of(code)
    try:
        limit = float(limit_pct)
    except (TypeError, ValueError):
        return None
    if limit <= 0:
        return None

    pclose = float(prev_close)
    opx = float(open_price)

    if side_norm == "BUY":
        # 涨停封死买不到（容差 0.002，与 paper_trading.py 一致）
        if opx >= pclose * (1.0 + limit - LIMIT_TOLERANCE):
            return False
        return True

    # SELL：跌停封死卖不出
    if opx <= pclose * (1.0 - limit + LIMIT_TOLERANCE):
        return False
    return True
