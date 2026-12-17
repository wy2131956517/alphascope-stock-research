"""券商实盘适配器接口。

安全设计：
- 默认且唯一可用的是 DryRunBroker：只记录委托单，不联网、不发送。
- QmtBrokerAdapter 是预留占位：必须由用户在本地完成券商权限申请、程序化交易报告、
  仿真联调并显式开启后，才可补充 xtquant 连接实现；当前任何调用都会拒绝。
- 账号、密码、资金账号、本地客户端路径永远只放本地 `.cache/live/broker_config.json`，
  不写入仓库，不传到前端。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any, Dict, List


@dataclass
class OrderTicket:
    ticket_id: str
    created_at: str
    strategy_id: str
    strategy_name: str
    code: str
    side: str
    quantity: int
    reference_price: float
    limit_price: float
    amount: float
    reason: str
    mode: str = "DRY_RUN"
    status: str = "DRY_RUN"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class BrokerAdapter(ABC):
    """券商网关统一接口，对应 vn.py 的 Gateway / easytrader 的统一交易方法。"""

    name = "base"

    @abstractmethod
    def connect(self) -> Dict[str, Any]:
        """连接券商客户端或网关；必须返回明确状态，不得静默失败。"""

    @abstractmethod
    def query_account(self) -> Dict[str, Any]:
        """查询资金与账户信息。"""

    @abstractmethod
    def query_positions(self) -> List[Dict[str, Any]]:
        """查询持仓。"""

    @abstractmethod
    def place_order(self, ticket: OrderTicket) -> Dict[str, Any]:
        """提交委托；必须返回券商委托号或明确的拒绝原因。"""

    @abstractmethod
    def cancel_order(self, broker_order_id: str) -> Dict[str, Any]:
        """撤单。"""

    @abstractmethod
    def disconnect(self) -> None:
        """断开连接。"""


class DryRunBroker(BrokerAdapter):
    """干跑适配器：只记录委托单，不连接任何网络或券商。"""

    name = "dry_run"

    def __init__(self) -> None:
        self.connected = False
        self.tickets: List[OrderTicket] = []
        self.responses: List[Dict[str, Any]] = []

    def connect(self) -> Dict[str, Any]:
        self.connected = True
        return {"connected": True, "mode": "DRY_RUN", "message": "干跑模式：不会向券商发送任何委托"}

    def query_account(self) -> Dict[str, Any]:
        return {"mode": "DRY_RUN", "cash": None, "message": "干跑模式不查询真实资金"}

    def query_positions(self) -> List[Dict[str, Any]]:
        return []

    def place_order(self, ticket: OrderTicket) -> Dict[str, Any]:
        if not self.connected:
            self.connect()
        ticket.mode = "DRY_RUN"
        ticket.status = "DRY_RUN"
        self.tickets.append(ticket)
        resp = {
            "accepted": True,
            "mode": "DRY_RUN",
            "broker_order_id": f"DRY-{ticket.ticket_id}",
            "ticket_id": ticket.ticket_id,
            "message": "已生成干跑委托单，未发送至券商",
        }
        self.responses.append(resp)
        return resp

    def cancel_order(self, broker_order_id: str) -> Dict[str, Any]:
        return {"cancelled": True, "mode": "DRY_RUN", "broker_order_id": broker_order_id}

    def disconnect(self) -> None:
        self.connected = False


class QmtBrokerAdapter(BrokerAdapter):
    """QMT / miniQMT 实盘适配器占位。

    后续接入步骤（需用户本人在券商官方渠道完成权限申请与报备后进行）：
    1. 本地安装券商官方 QMT 客户端，登录并勾选极简/独立交易模式；
    2. 在本地 `.cache/live/broker_config.json` 填写 userdata_mini 路径与资金账号；
    3. 在本地安装 xtquant，验证 query_account/query_positions 只读接口；
    4. 仿真环境验证下单/撤单/回报后再小资金启用，并保留单日限额和紧急停止。

    当前版本不会导入 xtquant、不会连接客户端、不会发送真实委托。
    """

    name = "qmt"

    def __init__(self, config: Dict[str, Any] | None = None) -> None:
        self.config = config or {}

    def _refuse(self) -> None:
        raise RuntimeError(
            "QMT 实盘适配器尚未启用：请先完成券商权限申请、程序化交易报备与本地仿真联调；"
            "当前仅支持 DryRunBroker 干跑。"
        )

    def connect(self) -> Dict[str, Any]:
        self._refuse()
        return {}

    def query_account(self) -> Dict[str, Any]:
        self._refuse()
        return {}

    def query_positions(self) -> List[Dict[str, Any]]:
        self._refuse()
        return []

    def place_order(self, ticket: OrderTicket) -> Dict[str, Any]:
        self._refuse()
        return {}

    def cancel_order(self, broker_order_id: str) -> Dict[str, Any]:
        self._refuse()
        return {}

    def disconnect(self) -> None:
        return None


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")