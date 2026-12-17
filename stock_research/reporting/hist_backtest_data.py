"""历史分红再投回测：全市场前复权日线压缩数据包。

数据来源：
- ``.cache/long_kline/A_*.json``：2015 年至今前复权日线（新浪 / baostock 缓存）
- ``stock_research/data/dividend_history.json``：东方财富历史现金分红（用于展示期间分红明细）

打包格式（输出独立静态资源 ``docs/assets/hist_backtest_data.js``，页面按需加载）：
- ``dates``：全市场交易日并集（YYYYMMDD 整数）
- ``stocks[sym]``：名称、数据起止、价格区间、量化参数、偏移量、除息分红事件
- ``buf``：所有股票的收盘价按各自连续日期区段拼成的 uint16 小端数组再做 base64

量化方式：每股用 [lo, hi] 线性映射到 0..65535，误差约为价格振幅的 1/65535
（对 3 元银行股约 0.0001 元，对 1500 元茅台约 0.04 元，相对误差 < 0.003%）。
"""

from __future__ import annotations

import base64
import json
import math
import sys
from array import array
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


def _date_to_int(d: str) -> Optional[int]:
    s = str(d or "").strip()[:10]
    if len(s) != 10:
        return None
    try:
        dt = datetime.strptime(s, "%Y-%m-%d")
    except ValueError:
        return None
    return int(dt.strftime("%Y%m%d"))


def _int_to_dash(v: int) -> str:
    s = str(v)
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}" if len(s) == 8 else s


def _load_rows(root: Path, sym: str) -> List[Dict[str, Any]]:
    fp = root / ".cache" / "long_kline" / f"A_{sym}.json"
    if not fp.exists():
        return []
    try:
        return json.loads(fp.read_text(encoding="utf-8")).get("rows") or []
    except Exception:
        return []


def _load_raw_rows(root: Path, sym: str) -> List[Tuple[int, float]]:
    """读取不复权收盘价缓存（腾讯行情）→ [(YYYYMMDD, close), ...]。"""
    fp = root / ".cache" / "raw_kline" / f"A_{sym}.json"
    if not fp.exists():
        return []
    try:
        rows = json.loads(fp.read_text(encoding="utf-8")).get("rows") or []
    except Exception:
        return []
    out: Dict[int, float] = {}
    for it in rows:
        if isinstance(it, (list, tuple)) and len(it) >= 2:
            d = _date_to_int(str(it[0]))
            try:
                c = float(it[1])
            except (TypeError, ValueError):
                continue
        elif isinstance(it, dict):
            d = _date_to_int(str(it.get("date") or ""))
            try:
                c = float(it.get("close") or 0)
            except (TypeError, ValueError):
                continue
        else:
            continue
        if d and math.isfinite(c) and c > 0:
            out[d] = c
    return sorted(out.items())


def _load_dividends(root: Path) -> Dict[str, Dict[str, Any]]:
    fp = root / "stock_research" / "data" / "dividend_history.json"
    if not fp.exists():
        return {}
    try:
        return json.loads(fp.read_text(encoding="utf-8")).get("stocks") or {}
    except Exception:
        return {}


def _div_events(stock_div: Optional[Dict[str, Any]], asof_int: int) -> List[List[Any]]:
    """返回按除息日升序的 [[YYYYMMDD, 每股现金分红], ...]（同一天合并）。"""
    if not stock_div:
        return []
    merged: Dict[int, float] = {}
    for it in stock_div.get("items") or []:
        ex = _date_to_int(str(it.get("ex") or ""))
        if not ex or ex > asof_int or ex < 20150101:
            continue
        try:
            dps = float(it.get("dps") or 0)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(dps) or dps <= 0:
            continue
        merged[ex] = round(merged.get(ex, 0.0) + dps, 4)
    return [[k, merged[k]] for k in sorted(merged)]


def build_hist_data(
    root: Path,
    plans: Sequence[Dict[str, Any]],
    directory_names: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """读取长历史缓存并生成可序列化的压缩数据字典。"""
    root = Path(root)
    names = dict(directory_names or {})
    syms: List[str] = []
    names_from_plans: Dict[str, str] = {}
    for p in plans or []:
        sym = str(p.get("s") or "").strip()
        if not sym or sym in names_from_plans:
            continue
        syms.append(sym)
        names_from_plans[sym] = str(p.get("n") or names.get(sym) or sym)

    raw: Dict[str, List[Tuple[int, float]]] = {}
    date_set = set()
    asof_int = 0
    for sym in syms:
        rows = _load_rows(root, sym)
        pairs: List[Tuple[int, float]] = []
        for r in rows:
            d = _date_to_int(str(r.get("date") or ""))
            if not d:
                continue
            try:
                c = float(r.get("close") or 0)
            except (TypeError, ValueError):
                continue
            if not math.isfinite(c) or c <= 0:
                continue
            pairs.append((d, c))
            date_set.add(d)
            if d > asof_int:
                asof_int = d
        if len(pairs) >= 2:
            # 同一天若重复，以最后一条为准
            dedup = {d: c for d, c in pairs}
            raw[sym] = sorted(dedup.items())
    if not raw:
        raise RuntimeError("没有可用的长历史日线数据（.cache/long_kline）")

    # 只保留有数据的股票，并按代码排序保证输出稳定
    syms = sorted(raw.keys())
    dates = sorted(date_set)
    date_index = {d: i for i, d in enumerate(dates)}
    div_map = _load_dividends(root)

    stocks: Dict[str, Dict[str, Any]] = {}
    packed = array("H")
    raw_packed = array("H")
    offset = 0
    raw_offset = 0
    raw_count = 0
    first_global = dates[0]
    last_global = dates[-1]
    for sym in syms:
        items = raw[sym]
        closes = [c for _, c in items]
        lo = min(closes)
        hi = max(closes)
        if hi <= lo:
            hi = lo + max(0.01, abs(lo) * 0.0001)
        span = hi - lo
        # 连续区段：从首个有数据交易日到最后一个有数据交易日（停牌日填 0）
        first_d = items[0][0]
        last_d = items[-1][0]
        fi = date_index[first_d]
        li = date_index[last_d]
        vals = [0.0] * (li - fi + 1)
        for d, c in items:
            vals[date_index[d] - fi] = c
        qvals: List[int] = []
        for v in vals:
            if v <= 0:
                qvals.append(0)
            else:
                q = int(round((v - lo) / span * 65535))
                qvals.append(max(1, min(65535, q)))
        packed.extend(qvals)
        stocks[sym] = {
            "n": names_from_plans.get(sym) or names.get(sym) or sym,
            "o": offset,
            "f": fi,
            "d": first_d,
            "l": last_d,
            "lo": round(lo, 6),
            "hi": round(hi, 6),
            "divs": _div_events(div_map.get(sym), asof_int),
        }
        offset += len(qvals)

        # 不复权收盘价（腾讯行情）：供「除权日尾盘买入、现金分红不再投」回测使用
        raw_items = [
            (d, c) for d, c in _load_raw_rows(root, sym)
            if first_global <= d <= last_global and c > 0
        ]
        if len(raw_items) >= 2:
            rcloses = [c for _, c in raw_items]
            rlo = min(rcloses)
            rhi = max(rcloses)
            if rhi <= rlo:
                rhi = rlo + max(0.01, abs(rlo) * 0.0001)
            rspan = rhi - rlo
            rfirst_d, rlast_d = raw_items[0][0], raw_items[-1][0]
            rfi = date_index[rfirst_d]
            rli = date_index[rlast_d]
            rvals = [0.0] * (rli - rfi + 1)
            for d, c in raw_items:
                rvals[date_index[d] - rfi] = c
            rqvals: List[int] = []
            for v in rvals:
                if v <= 0:
                    rqvals.append(0)
                else:
                    q = int(round((v - rlo) / rspan * 65535))
                    rqvals.append(max(1, min(65535, q)))
            raw_packed.extend(rqvals)
            st = stocks[sym]
            st["raw"] = True
            st["ro"] = raw_offset
            st["rf"] = rfi
            st["rl"] = rli
            st["rlo"] = round(rlo, 6)
            st["rhi"] = round(rhi, 6)
            st["rfirst"] = rfirst_d
            st["rlast"] = rlast_d
            raw_offset += len(rqvals)
            raw_count += 1

    if sys.byteorder != "little":
        packed.byteswap()
        raw_packed.byteswap()
    buf_b64 = base64.b64encode(packed.tobytes()).decode("ascii")
    rbuf_b64 = base64.b64encode(raw_packed.tobytes()).decode("ascii") if raw_packed else ""

    meta = {
        "asof": asof_int,
        "start": dates[0],
        "end": dates[-1],
        "count": len(stocks),
        "days": len(dates),
        "source": "前复权日线（新浪 / baostock 缓存）",
        "method": "前复权价格口径：等价于现金分红在除息日收盘价全额再投同一只股票，未计佣金、印花税和红利税",
        "raw_source": "不复权日线（腾讯行情）",
        "raw_count": raw_count,
        "raw_method": "除权日按当日收盘价买入（不复权价），现金分红不再投；未扣佣金、印花税，红利税按持有期估算",
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    return {"meta": meta, "dates": dates, "stocks": stocks, "buf": buf_b64, "rbuf": rbuf_b64}


def write_hist_data_js(
    out_root: Path,
    plans: Sequence[Dict[str, Any]],
    root: Path,
    directory_names: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """生成 ``<out_root>/assets/hist_backtest_data.js`` 并返回统计信息。"""
    data = build_hist_data(root, plans, directory_names)
    out_dir = Path(out_root) / "assets"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_fp = out_dir / "hist_backtest_data.js"
    js = (
        "window.__HIST_BACKTEST="
        + json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        + ";\n"
    )
    out_fp.write_text(js, encoding="utf-8")
    return {
        "path": str(out_fp),
        "bytes": out_fp.stat().st_size,
        "stocks": len(data["stocks"]),
        "days": len(data["dates"]),
        "asof": _int_to_dash(int(data["meta"]["asof"])),
    }


def decode_for_checks(data: Dict[str, Any], sym: str, dates_wanted: Iterable[int]) -> Dict[int, float]:
    """测试辅助：按字典数据还原某只股票在指定日期的价格。"""
    st = data["stocks"][sym]
    raw = base64.b64decode(data["buf"])
    arr = array("H")
    arr.frombytes(raw)
    if sys.byteorder != "little":
        arr.byteswap()
    dates = data["dates"]
    date_index = {d: i for i, d in enumerate(dates)}
    lo, hi = float(st["lo"]), float(st["hi"])
    span = hi - lo
    fi = int(st["f"])
    o = int(st["o"])
    length = date_index[int(st["l"])] - fi + 1
    out: Dict[int, float] = {}
    for d in dates_wanted:
        di = date_index.get(int(d))
        if di is None:
            continue
        pos = di - fi
        if 0 <= pos < length:
            q = int(arr[o + pos])
            if q > 0:
                out[int(d)] = lo + q * span / 65535.0
    return out