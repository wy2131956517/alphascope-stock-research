"""A 股前端筛选口径：把 A 股拆成沪市 / 深市及细分板块。

板块键：
    sh_main  沪市主板（60xxxx）
    sz_main  深市主板（00xxxx）
    star     科创板（688/689xxx）
    chinext  创业板（300/301/302xxx）
    bse      北交所（8/4/92xxxx）

筛选值：
    ALL      全部 A 股
    sh       沪市（沪市主板 + 科创板）
    sz       深市（深市主板 + 创业板）
    sh_main / sz_main / star / chinext / bse 为单板块
"""

from __future__ import annotations

from typing import Dict, Iterable, Tuple

A_BOARD_LABELS: Dict[str, str] = {
    "sh_main": "沪市主板",
    "sz_main": "深市主板",
    "star": "科创板",
    "chinext": "创业板",
    "bse": "北交所",
}

# 每个细分键归入哪个交易所；用于前端展示和聚合筛选
A_BOARD_EXCHANGE: Dict[str, str] = {
    "sh_main": "sh",
    "star": "sh",
    "sz_main": "sz",
    "chinext": "sz",
    "bse": "bse",
}

A_BOARD_GROUPS = {
    "ALL": ("sh_main", "sz_main", "star", "chinext", "bse"),
    "sh": ("sh_main", "star"),
    "sz": ("sz_main", "chinext"),
    "sh_main": ("sh_main",),
    "sz_main": ("sz_main",),
    "star": ("star",),
    "chinext": ("chinext",),
    "bse": ("bse",),
}


def a_board_key(market: str, symbol: str) -> str:
    """返回 A 股细分板块键；非 A 股返回空串。"""
    if str(market or "").upper() != "A":
        return ""
    s = str(symbol or "").strip()
    if s.startswith(("688", "689")):
        return "star"
    if s.startswith(("300", "301", "302")):
        return "chinext"
    if s.startswith(("8", "4", "92")):
        return "bse"
    if s.startswith("60"):
        return "sh_main"
    if s.startswith("00"):
        return "sz_main"
    return "sz_main"


def a_board_match(board: str, selector: str) -> bool:
    """判断板块键是否命中筛选值（ALL / sh / sz / 单板块）。"""
    sel = str(selector or "ALL")
    if sel == "ALL":
        return True
    return str(board or "") in A_BOARD_GROUPS.get(sel, (sel,))


def a_board_counts(stocks: Iterable[Dict[str, object]]) -> Dict[str, int]:
    """统计 A 股各交易所/板块数量。"""
    out = {"ALL": 0, "sh": 0, "sz": 0, "sh_main": 0, "sz_main": 0, "star": 0, "chinext": 0, "bse": 0}
    for s in stocks:
        if str(s.get("market") or "").upper() != "A":
            continue
        b = str(s.get("a_board") or a_board_key("A", str(s.get("symbol") or "")))
        out["ALL"] += 1
        out[b] = out.get(b, 0) + 1
        ex = A_BOARD_EXCHANGE.get(b)
        if ex in ("sh", "sz"):
            out[ex] += 1
    return out