"""研究层：因子实验室工具。

本包仅导出 factor_lab 的公共函数；其他研究模块由对应工作流自行注册。
"""

from .factor_lab import (
    factor_decay,
    neutralize,
    newey_west_se,
    newey_west_tstat,
    quantile_returns,
    rank_ic,
    standardize,
    turnover,
    winsorize,
)

__all__ = [
    "winsorize",
    "standardize",
    "neutralize",
    "rank_ic",
    "quantile_returns",
    "factor_decay",
    "turnover",
    "newey_west_se",
    "newey_west_tstat",
]
