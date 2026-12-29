"""现金分红复权与复权状态检测（纯函数 + CLI，不联网、无随机性、不改入参）。

口径与边界
----------
- 仅覆盖**现金分红**（每股 dps）；不含送股、转增、配股、缩股等股本变动，分红数据里
  非「实施分配」的预案/否决/取消事件不参与复权。
- 本模块只应对**未复权**序列调用；仓库主源已是前复权，二次复权会重复调整。
- 复权因子：除权日因子 ``f = 1 - dps / prev_close``（prev_close 为除权日前一交易日收盘，
  缺失或非正数则跳过该事件并计入 ``skipped``）。
  - 前复权 qfq：基准为最新交易日，除权日之前的历史价乘累计因子（历史价按比例下调）；
  - 后复权 hfq：基准为最早交易日，除权日及之后的价乘累计 ``1/f``。
- 价格列 open/high/low/close 同乘因子；volume、amount 不调整。

CLI（项目根目录下运行）::

    python -m stock_research.research.price_adjust
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence, Union

import numpy as np
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_DIVIDEND = ROOT_DIR / "stock_research" / "data" / "dividend_history.json"
DEFAULT_REPORT = ROOT_DIR / "backtest" / "adjustment_report.json"

PRICE_COLUMNS = ["open", "high", "low", "close"]


@dataclass
class DividendEvent:
    """单条现金分红事件。"""

    ex_date: str
    dps: float


def load_dividend_history(path: Union[str, Path]) -> dict[str, list[DividendEvent]]:
    """读取分红历史，仅保留「实施分配」的现金分红事件。

    Returns
    -------
    dict
        ``{代码: [DividendEvent, ...]}``，事件按除权日升序。
    """
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    out: dict[str, list[DividendEvent]] = {}
    for code, rec in data.get("stocks", {}).items():
        events: list[DividendEvent] = []
        for item in rec.get("items", []):
            if item.get("prog") != "实施分配":
                continue
            events.append(
                DividendEvent(ex_date=str(item["ex"])[:10], dps=float(item["dps"]))
            )
        events.sort(key=lambda e: e.ex_date)
        out[str(code)] = events
    return out


def load_reference_prices(ref_dir: Union[str, Path]) -> dict[str, dict[str, float]]:
    """读取新浪前复权目录（``A_*.json``），仅保留 symbol / date / close 以控制内存。

    Returns
    -------
    dict
      ``{symbol: {date: close}}``。
    """
    import json

    ref: dict[str, dict[str, float]] = {}
    for path in sorted(Path(ref_dir).glob("A_*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        rows = data.get("rows", []) if isinstance(data, dict) else data
        symbol = path.stem.split("_")[-1]
        series: dict[str, float] = {}
        for rec in rows:
            close = rec.get("close")
            if close is not None:
                series[str(rec["date"])[:10]] = float(close)
        ref[symbol] = series
    return ref


def _valid_events(
    sub: pd.DataFrame, events: Sequence[DividendEvent]
) -> tuple[list[tuple[int, float]], list[dict[str, object]]]:
    """筛出有有效 prev_close 的事件，返回 (事件索引与因子, 跳过明细)。"""
    dates = sub["trade_date"].tolist()
    close = sub["close"].to_numpy(dtype=float)
    valid: list[tuple[int, float]] = []
    skipped: list[dict[str, object]] = []
    for ev in events:
        if ev.ex_date not in dates:
            skipped.append({"ex_date": ev.ex_date, "reason": "ex_date_not_in_bars"})
            continue
        idx = dates.index(ev.ex_date)
        prev_close = close[idx - 1] if idx > 0 else np.nan
        if np.isnan(prev_close) or prev_close <= 0:
            skipped.append({"ex_date": ev.ex_date, "reason": "missing_prev_close"})
            continue
        factor = 1.0 - ev.dps / prev_close
        if factor <= 0:
            skipped.append({"ex_date": ev.ex_date, "reason": "non_positive_factor"})
            continue
        valid.append((idx, factor))
    return valid, skipped


def adjust_prices(
    df: pd.DataFrame,
    dividends: dict[str, list[DividendEvent]],
    mode: str = "qfq",
    base_date: Optional[str] = None,
    return_meta: bool = False,
) -> Union[pd.DataFrame, tuple[pd.DataFrame, dict[str, object]]]:
    """对未复权日线按现金分红复权，返回新 DataFrame（不修改入参）。

    Parameters
    ----------
    df:
        行情帧，至少含 symbol / trade_date / close，及待调整的价格列。
    dividends:
        :func:`load_dividend_history` 返回的分红字典。
    mode:
        ``qfq``（前复权，默认）或 ``hfq``（后复权）。
    base_date:
        复权基准日；qfq 默认最后交易日，hfq 默认最早交易日（当前实现按首尾边界处理，
        该参数预留用于指定固定基准日）。
    return_meta:
        为 ``True`` 时额外返回 ``{"skipped": [...], "mode": mode}`` 元信息。
    """
    if mode not in ("qfq", "hfq"):
        raise ValueError(f"未知复权模式: {mode}")

    result = df.copy()
    skipped_all: list[dict[str, object]] = []

    for symbol, sub in result.groupby("symbol", sort=False):
        events = dividends.get(str(symbol), [])
        if not events:
            continue
        sub = sub.sort_values("trade_date").reset_index()
        valid, skipped = _valid_events(sub, events)
        skipped_all.extend({"symbol": str(symbol), **s} for s in skipped)
        if not valid:
            continue

        factor = np.ones(len(sub))
        if mode == "qfq":
            # 除权日之前的历史价乘 f
            for idx, f in valid:
                factor[:idx] *= f
        else:
            # 除权日及之后的价乘 1/f
            for idx, f in valid:
                factor[idx:] *= 1.0 / f

        for col in PRICE_COLUMNS:
            if col in sub.columns:
                sub[col] = sub[col].to_numpy(dtype=float) * factor

        # 写回结果帧（按原索引对齐）
        result.loc[sub["index"].to_numpy(), PRICE_COLUMNS] = sub[
            PRICE_COLUMNS
        ].to_numpy()

    meta: dict[str, object] = {"skipped": skipped_all, "mode": mode}
    if return_meta:
        return result, meta
    return result


def _build_reference_lookup(
    reference_bars: Optional[pd.DataFrame],
    reference_prices: Optional[dict[str, dict[str, float]]],
) -> dict[str, dict[str, float]]:
    """把参考前复权序列整理成 ``{symbol: {date: close}}`` 查询表。"""
    ref: dict[str, dict[str, float]] = {}
    if reference_prices is not None:
        for sym, series in reference_prices.items():
            ref[str(sym)] = {str(k): float(v) for k, v in series.items()}
    elif reference_bars is not None:
        for sym, sub in reference_bars.groupby("symbol", sort=False):
            ref[str(sym)] = dict(
                zip(sub["trade_date"].astype(str), sub["close"].astype(float))
            )
    return ref


def detect_adjustment_status(
    bars: pd.DataFrame,
    dividends: dict[str, list[DividendEvent]],
    tolerance: float = 0.01,
    reference_bars: Optional[pd.DataFrame] = None,
    reference_prices: Optional[dict[str, dict[str, float]]] = None,
) -> dict[str, object]:
    """检测各除权事件在行情序列中是否已复权。

    判定优先级（有新浪前复权参考时优先交叉校验）：

    - **sina_cross_check**：该标的除权日与前一交易日在参考序列中都有收盘，算
      ``ref_ret = ref_close[ex]/ref_close[prev] - 1``：
      - ``|r - ref_ret| <= max(0.005, 0.05*|ref_ret|)``：两源收益一致 → ``adjusted``；
      - 否则若主源 ``r <= 0`` 且 ``|r - expected| <= max(0.01, 0.5*|expected|)``，
        而参考源 ``|ref_ret - expected|`` 超出容差（参考无跳空、主源有跳空）→ ``unadjusted``；
      - 其余两源都不符合 → ``unknown``。
    - **heuristic**：无参考序列时退回原启发式：未复权跳空必须方向向下且幅度与
      理论跌幅 ``-dps/prev_close`` 吻合（容差 ``max(tolerance, 0.5*|expected|)``），
      否则判已复权；缺 prev_close / 停牌 / 除权日无数据 → ``unknown``。

    Parameters
    ----------
    bars:
      待检测行情帧（symbol / trade_date / close）。
    dividends:
      :func:`load_dividend_history` 返回的分红字典。
    reference_bars:
      可选参考前复权帧（symbol / trade_date / close，来自新浪 long_kline）。
    reference_prices:
      可选参考价格字典 ``{symbol: {date: close}}``，与 ``reference_bars`` 二选一。

    Returns
    -------
    dict
      含 ``events_total``、``events_covered``、``counts``、``counts_by_method``、
      ``cross_checked``、``symbols_with_events``、``symbols_uncovered`` 与逐条 ``details``。
    """
    ref = _build_reference_lookup(reference_bars, reference_prices)
    details: list[dict[str, object]] = []
    counts = {"adjusted": 0, "unadjusted": 0, "unknown": 0}
    counts_by_method: dict[str, dict[str, int]] = {
        "sina_cross_check": {"adjusted": 0, "unadjusted": 0, "unknown": 0},
        "heuristic": {"adjusted": 0, "unadjusted": 0, "unknown": 0},
    }
    symbols_with_events: set[str] = set()
    events_total = 0

    for symbol, sub in bars.groupby("symbol", sort=False):
        symbol = str(symbol)
        events = dividends.get(symbol, [])
        if not events:
            continue
        symbols_with_events.add(symbol)
        sub = sub.sort_values("trade_date").reset_index(drop=True)
        dates = sub["trade_date"].tolist()
        close = sub["close"].to_numpy(dtype=float)
        ref_series = ref.get(symbol)

        for ev in events:
            events_total += 1
            status = "unknown"
            method = "heuristic"
            prev_close: Optional[float] = None
            ret: Optional[float] = None
            expected: Optional[float] = None
            ref_ret: Optional[float] = None

            if ev.ex_date not in dates:
                pass
            else:
                idx = dates.index(ev.ex_date)
                prev_close = float(close[idx - 1]) if idx > 0 else np.nan
                if np.isnan(prev_close) or prev_close <= 0:
                    prev_close = None
                else:
                    ret = float(close[idx] / prev_close - 1.0)
                    expected = float(-ev.dps / prev_close)

            if ret is not None and ref_series is not None:
                prev_date = dates[dates.index(ev.ex_date) - 1] if dates.index(ev.ex_date) > 0 else None
                if prev_date and ev.ex_date in ref_series and prev_date in ref_series:
                    ref_ret = float(
                        ref_series[ev.ex_date] / ref_series[prev_date] - 1.0
                    )
                    method = "sina_cross_check"
                    tol_ref = max(0.005, 0.05 * abs(ref_ret))
                    if abs(ret - ref_ret) <= tol_ref:
                        status = "adjusted"
                    else:
                        tol_exp = max(0.01, 0.5 * abs(expected))
                        if (
                            ret <= 0
                            and abs(ret - expected) <= tol_exp
                            and abs(ref_ret - expected) > tol_exp
                        ):
                            status = "unadjusted"
                        else:
                            status = "unknown"
            elif ret is not None:
                eff_tol = max(tolerance, 0.5 * abs(expected))
                if ret <= 0 and abs(ret - expected) <= eff_tol:
                    status = "unadjusted"
                else:
                    status = "adjusted"

            counts[status] += 1
            counts_by_method[method][status] += 1
            details.append(
                {
                    "symbol": symbol,
                    "ex_date": ev.ex_date,
                    "dps": ev.dps,
                    "prev_close": prev_close,
                    "ret": ret,
                    "expected_unadjusted": expected,
                    "ref_ret": ref_ret,
                    "status": status,
                    "method": method,
                }
            )

    bar_symbols = set(bars["symbol"].astype(str).unique())
    symbols_uncovered = sorted(bar_symbols - set(dividends.keys()))
    cross_checked = counts_by_method["sina_cross_check"]["adjusted"] + counts_by_method[
        "sina_cross_check"
    ]["unadjusted"] + counts_by_method["sina_cross_check"]["unknown"]

    return {
        "tolerance": tolerance,
        "events_total": events_total,
        "events_covered": sum(1 for d in details if d["status"] != "unknown"),
        "counts": counts,
        "counts_by_method": counts_by_method,
        "cross_checked": cross_checked,
        "symbols_with_events": len(symbols_with_events),
        "symbols_uncovered": len(symbols_uncovered),
        "symbols_uncovered_sample": symbols_uncovered[:20],
        "details": details,
    }


def _extreme_counts(
    close: pd.Series,
    dates: pd.Series,
    symbols: Optional[pd.Series] = None,
) -> dict[str, int]:
    """按日收益统计 |ret|≥20% 与 ≥50% 的行数（多标的面板按 symbol 分组避免跨股错位）。"""
    if symbols is not None:
        df = pd.DataFrame({"symbol": symbols.values, "trade_date": dates.values, "close": close.values})
        df = df.sort_values(["symbol", "trade_date"])
        prev = df.groupby("symbol")["close"].shift(1)
        ret = df["close"] / prev - 1.0
    else:
        prev = close.shift(1)
        ret = close / prev - 1.0
    valid = ret.notna() & prev.notna() & (prev > 0)
    abs_ret = ret[valid].abs()
    return {
        "extreme_20pct": int((abs_ret >= 0.20).sum()),
        "extreme_50pct": int((abs_ret >= 0.50).sum()),
        "rows": int(valid.sum()),
    }


# 已逐行核验的极端事件（结论来自人工核对，见实施计划 R1 口径）
_KNOWN_EXTREME_ANNOTATIONS: dict[tuple[str, str], str] = {
    ("000792", "2021-08-10"): "真实复牌/重整恢复上市事件，新浪前复权同步跳空（8.84→35.9），非未复权缺陷",
}


def build_adjustment_report(
    store,
    dividends_path: Union[str, Path] = DEFAULT_DIVIDEND,
    report_path: Union[str, Path] = DEFAULT_REPORT,
) -> dict[str, object]:
    """生成复权状态报告并写入 JSON。

    报告内容：数据源口径清单、主仓库（qfq）检测结论、未复权切片复权前后对比、
    已核验极端事件结论表。
    """
    dividends = load_dividend_history(dividends_path)

    # 新浪前复权参考序列（602 只，仅取 close），用于交叉校验
    reference = load_reference_prices(ROOT_DIR / ".cache" / "long_kline")

    # 1) 主仓库（前复权）检测
    qfq_bars = store.load_bars(adjust_basis=["qfq"])
    main_status = detect_adjustment_status(
        qfq_bars, dividends, reference_prices=reference
    )

    # 2) 未复权切片（lhb 独有 / adjust_basis=none）复权前后对比
    none_bars = store.load_bars(adjust_basis=["none"])
    none_symbols = set(none_bars["symbol"].astype(str).unique())
    covered_symbols = sorted(none_symbols & set(dividends.keys()))
    uncovered_symbols = sorted(none_symbols - set(dividends.keys()))

    before = _extreme_counts(none_bars["close"], none_bars["trade_date"], none_bars["symbol"])
    adjusted_none = adjust_prices(none_bars, dividends, mode="qfq")
    after = _extreme_counts(adjusted_none["close"], adjusted_none["trade_date"], adjusted_none["symbol"])

    # 复权事件明细示例（有 prev_close、落在切片区间内的前 10 条）
    sample_events: list[dict[str, object]] = []
    for sym in covered_symbols[:5]:
        sub = adjusted_none[adjusted_none["symbol"] == sym]
        for ev in dividends[sym]:
            if ev.ex_date in set(sub["trade_date"]):
                sample_events.append(
                    {"symbol": sym, "ex_date": ev.ex_date, "dps": ev.dps}
                )

    # 3) 极端行结论表：取仓库内 |ret|≥50% 的行，逐条标注核验结论
    all_bars = store.load_bars()
    all_bars = all_bars.sort_values(["symbol", "trade_date"]).reset_index(drop=True)
    prev_close = all_bars.groupby("symbol")["close"].shift(1)
    ret_all = all_bars["close"] / prev_close - 1.0
    extreme_mask = ret_all.notna() & (ret_all.abs() >= 0.50)
    extreme_rows: list[dict[str, object]] = []
    for _, row in all_bars[extreme_mask].iterrows():
        key = (str(row["symbol"]), str(row["trade_date"]))
        if key in _KNOWN_EXTREME_ANNOTATIONS:
            verdict = _KNOWN_EXTREME_ANNOTATIONS[key]
            coverage = "verified"
        elif str(row["symbol"]) in uncovered_symbols:
            verdict = "不在分红/新浪覆盖内，无法核验（疑为重整/缩股类除权事件）"
            coverage = "none"
        else:
            verdict = "未覆盖，无法核验"
            coverage = "none"
        extreme_rows.append(
            {
                "symbol": str(row["symbol"]),
                "trade_date": str(row["trade_date"]),
                "ret": float(ret_all.loc[row.name]),
                "adjust_basis": row["adjust_basis"],
                "coverage": coverage,
                "verdict": verdict,
            }
        )

    report: dict[str, object] = {
        "data_sources": {
            "dividend_history": {
                "file": "stock_research/data/dividend_history.json",
                "symbols": len(dividends),
                "note": "仅现金分红每股 dps；无送转/配股字段；非实施分配事件未纳入复权",
            },
            "sina_long_kline": {
                "note": "新浪前复权 602 只；价格基准与腾讯前复权不同，不与主源混价",
            },
            "raw_kline": {
                "note": "不复权收盘价 598 只，仅作对照",
            },
        },
        "main_warehouse": {
            "adjust_basis": "qfq",
            "detect": main_status,
            "conclusion": (
                "主仓库源口径标注为前复权（腾讯后复权缩放至前复权）；"
                f"新浪前复权交叉校验 {main_status['cross_checked']} 条中已复权 "
                f"{main_status['counts']['adjusted']} 条、未复权 "
                f"{main_status['counts']['unadjusted']} 条；"
                f"无参考启发式存疑 {main_status['counts_by_method']['heuristic']['unadjusted']} 条"
                "（启发式判定，需人工复核）。仓库未做二次复权。"
            ),
        },
        "unadjusted_slice": {
            "adjust_basis": "none",
            "symbols_total": len(none_symbols),
            "symbols_covered_with_dividend": len(covered_symbols),
            "symbols_uncovered": len(uncovered_symbols),
            "uncovered_sample": uncovered_symbols[:20],
            "extreme_before": before,
            "extreme_after_qfq": after,
            "event_sample": sample_events,
        },
        "extreme_rows": extreme_rows,
    }

    report_path = Path(report_path)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report


def format_summary(report: dict[str, object]) -> str:
    """把复权报告转成中文摘要文本。"""
    lines = ["=== 复权状态检测摘要 ==="]
    main = report["main_warehouse"]
    det = main["detect"]
    lines.append(
        f"主仓库（qfq）：覆盖事件 {det['events_covered']} / 总事件 {det['events_total']}；"
        f"已复权 {det['counts']['adjusted']}，未复权 {det['counts']['unadjusted']}，"
        f"无法判定 {det['counts']['unknown']}"
    )
    lines.append(f"结论：{main['conclusion']}")
    sl = report["unadjusted_slice"]
    lines.append(
        f"未复权切片（none）：标的 {sl['symbols_total']}，有分红记录可复权 "
        f"{sl['symbols_covered_with_dividend']}，无记录无法复权 {sl['symbols_uncovered']}"
    )
    b, a = sl["extreme_before"], sl["extreme_after_qfq"]
    lines.append(
        f"复权前 |ret|≥20%：{b['extreme_20pct']} 行，≥50%：{b['extreme_50pct']} 行；"
        f"复权后 |ret|≥20%：{a['extreme_20pct']} 行，≥50%：{a['extreme_50pct']} 行"
    )
    lines.append(f"极端行结论表：{len(report['extreme_rows'])} 行")
    for row in report["extreme_rows"]:
        lines.append(
            f"  {row['symbol']} {row['trade_date']} ret={row['ret']:.2%} "
            f"[{row['coverage']}] {row['verdict']}"
        )
    return "\n".join(lines)


def main(argv: Optional[list[str]] = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="行情复权状态检测报告")
    parser.add_argument("--dividend", default=str(DEFAULT_DIVIDEND))
    parser.add_argument("--report", default=str(DEFAULT_REPORT))
    parser.add_argument("--parquet-dir", default=str(ROOT_DIR / "backtest" / "market_store"))
    parser.add_argument("--duckdb", default=str(ROOT_DIR / "backtest" / "market_store" / "bars.duckdb"))
    args = parser.parse_args(argv)

    from stock_research.repositories.market_store import MarketStore

    store = MarketStore(parquet_dir=args.parquet_dir, duckdb_path=args.duckdb)
    report = build_adjustment_report(store, args.dividend, args.report)
    print(format_summary(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
