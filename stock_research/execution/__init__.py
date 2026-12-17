"""实盘执行适配层（默认干跑，不连接券商）。"""

from .broker_interface import BrokerAdapter, DryRunBroker, OrderTicket, QmtBrokerAdapter

__all__ = ["BrokerAdapter", "DryRunBroker", "OrderTicket", "QmtBrokerAdapter"]