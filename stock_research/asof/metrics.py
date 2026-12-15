"""回测统计：检查点生成、前瞻收益、秩相关 IC 与分层检验。

刻意不引入 scipy.stats，排名相关系数自己算，避免依赖漂移影响历史结果可复现性。
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple


def _rank(values: Sequence[float]) -> List[float]:
    """平均秩（处理并列）。"""
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def spearman(xs: Sequence[float], ys: Sequence[float]) -> Optional[float]:
    """秩相关系数；样本不足或常数序列返回 None。"""
    if len(xs) != len(ys) or len(xs) < 5:
        return None
    rx, ry = _rank(list(xs)), _rank(list(ys))
    n = len(rx)
    mx, my = sum(rx) / n, sum(ry) / n
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    dx = sum((a - mx) ** 2 for a in rx) ** 0.5
    dy = sum((b - my) ** 2 for b in ry) ** 0.5
    if dx == 0 or dy == 0:
        return None
    return round(num / (dx * dy), 4)


def checkpoint_dates(
    trading_dates: Sequence[str], start: str, end: str, step: int = 5
) -> List[str]:
    """在 [start, end] 区间按交易日间隔 step 取锚点。"""
    ds = [d for d in sorted(set(trading_dates)) if start <= d <= end]
    if not ds:
        return []
    out = [ds[0]]
    last_idx = 0
    for i, d in enumerate(ds):
        if i - last_idx >= step:
            out.append(d)
            last_idx = i
    return out


def forward_return(bars: Sequence[Dict[str, Any]], as_of: str, horizon: int) -> Optional[float]:
    """锚点后第 horizon 个交易日的收盘相对锚点收盘的收益（%）。"""
    dates = [str(b.get("date")) for b in bars]
    # 最后一个 <= as_of 的bar
    idx = -1
    for i, d in enumerate(dates):
        if d <= as_of:
            idx = i
        else:
            break
    if idx < 0 or idx + horizon >= len(bars):
        return None
    base = bars[idx].get("close")
    fut = bars[idx + horizon].get("close")
    if not base or not fut:
        return None
    return round((fut / base - 1.0) * 100.0, 2)


def quintile_table(rows: List[Dict[str, Any]], ret_key: str, score_key: str = "score") -> Dict[str, Any]:
    """按分数五分组，看前瞻收益是否单调。"""
    valid = [r for r in rows if r.get(ret_key) is not None and r.get(score_key) is not None]
    if len(valid) < 10:
        return {"n": len(valid), "groups": [], "monotonic": None, "top_minus_bottom": None}
    valid.sort(key=lambda r: r[score_key], reverse=True)
    n = len(valid)
    groups: List[Dict[str, Any]] = []
    for g in range(5):
        lo = g * n // 5
        hi = (g + 1) * n // 5
        chunk = valid[lo:hi]
        if not chunk:
            continue
        avg = sum(r[ret_key] for r in chunk) / len(chunk)
        groups.append(
            {
                "group": g + 1,
                "label": f"Q{g + 1}",
                "n": len(chunk),
                "score_mid": round(sum(r[score_key] for r in chunk) / len(chunk), 1),
                "avg_return_pct": round(avg, 2),
            }
        )
    top = groups[0]["avg_return_pct"] if groups else None
    bottom = groups[-1]["avg_return_pct"] if groups else None
    mono = spearman(
        [-g["group"] for g in groups], [g["avg_return_pct"] for g in groups]
    )
    return {
        "n": n,
        "groups": groups,
        "monotonic": mono,
        "top_minus_bottom": round(top - bottom, 2) if (top is not None and bottom is not None) else None,
    }


def summarize_checkpoint(rows: List[Dict[str, Any]], horizons: Sequence[int]) -> Dict[str, Any]:
    """单个锚点的检验结果。"""
    out: Dict[str, Any] = {"n_stocks": len(rows), "horizons": {}}
    for h in horizons:
        key = f"fwd{h}"
        pairs = [(r["score"], r[key]) for r in rows if r.get(key) is not None and r.get("score") is not None]
        ic = spearman([p[0] for p in pairs], [p[1] for p in pairs]) if len(pairs) >= 5 else None
        out["horizons"][str(h)] = {
            "coverage": len(pairs),
            "ic": ic,
            "quintile": quintile_table(rows, key),
        }
    return out