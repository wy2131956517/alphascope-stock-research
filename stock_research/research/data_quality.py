"""行情仓库数据质量门禁：统计分源覆盖、重复、缺失、零量、成交额覆盖与极端涨跌幅。

CLI（项目根目录下运行）::

    python -m stock_research.research.data_quality

可选参数：``--parquet-dir``、``--duckdb``、``--report``、``--no-write``。

报告字段（JSON）：
- ``sources`` 分源统计（来源、复权口径、标的数、行数、日期范围）；
- ``symbol_count`` / ``date_min`` / ``date_max`` / ``total_rows`` / ``duplicate_rows``；
- ``missing_trading_dates`` 缺失交易日估算（口径见下）；
- ``volume`` 非空/缺失/零成交量计数与零量占比；
- ``amount`` 成交额覆盖率、分源覆盖与 ``amount_source`` 分布；
- ``extreme_returns`` 按复权口径分层的极端收益、疑似未复权判定与其他大跳空明细；
- ``annual_coverage`` 按年覆盖率。

缺失交易日口径：以仓库内全部交易日构成的全局交易日历为准，对每只标的在其
自身首末交易日区间内的全局交易日做差，差额累加为缺失估算；该值为近似值，
跨源拼接、停牌与新上市都会被计入。
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Optional

import pandas as pd

from stock_research.repositories.market_store import BARS_COLUMNS, MarketStore
from stock_research.research.price_adjust import (
    detect_adjustment_status,
    load_dividend_history,
    load_reference_prices,
)

ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_PARQUET_DIR = ROOT_DIR / "backtest" / "market_store"
DEFAULT_DUCKDB = ROOT_DIR / "backtest" / "market_store" / "bars.duckdb"
DEFAULT_REPORT = ROOT_DIR / "backtest" / "data_quality_report.json"
DEFAULT_DIVIDEND = ROOT_DIR / "stock_research" / "data" / "dividend_history.json"

EXTREME_RETURN_THRESHOLD = 0.20   # 单日涨跌幅绝对值 ≥20% 记为极端波动
SUSPECT_UNADJUSTED_THRESHOLD = 0.50  # 单日跳空 ≥50% 单列关注


def _json_safe(value: Any) -> Any:
    """把 numpy/pandas 标量转成可 JSON 序列化的 Python 原生类型。"""
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    if isinstance(value, pd.Timestamp):
        return value.strftime("%Y-%m-%d")
    if hasattr(value, "item"):
        try:
            return value.item()
        except (ValueError, TypeError):
            return str(value)
    return value


def _source_stats(df: pd.DataFrame) -> list[dict[str, Any]]:
    """按主行来源统计标的数、行数与日期范围。"""
    stats: list[dict[str, Any]] = []
    for source, sub in df.groupby("source", dropna=False):
        basis = sub["adjust_basis"].dropna().iloc[0] if sub["adjust_basis"].notna().any() else None
        stats.append(
            {
                "source": None if pd.isna(source) else str(source),
                "adjust_basis": basis,
                "symbols": int(sub["symbol"].nunique()),
                "rows": int(len(sub)),
                "date_min": str(sub["trade_date"].min()),
                "date_max": str(sub["trade_date"].max()),
            }
        )
    stats.sort(key=lambda x: (x["source"] or ""))
    return stats


def build_report(store: MarketStore, dividend_path: Optional[Path] = None) -> dict[str, Any]:
    """对行情仓库计算质量指标，返回可 JSON 序列化的字典。"""
    df = store.load_bars()
    report: dict[str, Any] = {
        "columns": BARS_COLUMNS,
        "symbol_count": 0,
        "date_min": None,
        "date_max": None,
        "total_rows": 0,
        "duplicate_rows": 0,
        "sources": [],
        "missing_trading_dates": {
            "estimate": 0,
            "basis": "每只标的自身首末交易日区间内，全局交易日历中缺失的天数累加",
        },
        "volume": {
            "non_null_rows": 0,
            "missing_rows": 0,
            "zero_rows": 0,
            "zero_ratio": None,
        },
        "amount": {
            "non_null_rows": 0,
            "coverage": None,
            "source_distribution": {},
            "by_source": [],
        },
        "extreme_returns": {
            "threshold": EXTREME_RETURN_THRESHOLD,
            "suspect_threshold": SUSPECT_UNADJUSTED_THRESHOLD,
            "by_basis": {},
            "suspect_unadjusted": {"count": 0, "basis": "除权日实际收益仍≈-dps/prev_close 跳空（price_adjust 检测）"},
            "other_extreme": [],
            "max_abs_return": None,
        },
        "annual_coverage": [],
    }

    if df.empty:
        return report

    report["symbol_count"] = int(df["symbol"].nunique())
    report["date_min"] = str(df["trade_date"].min())
    report["date_max"] = str(df["trade_date"].max())
    report["total_rows"] = int(len(df))
    report["sources"] = _source_stats(df)

    # 重复行：同代码 + 同交易日
    dup_mask = df.duplicated(subset=["symbol", "trade_date"], keep="first")
    report["duplicate_rows"] = int(dup_mask.sum())

    # 缺失交易日估算（全局日历口径）
    global_calendar = sorted(df["trade_date"].unique().tolist())
    missing_total = 0
    for symbol, sub in df.groupby("symbol"):
        dates = set(sub["trade_date"].tolist())
        span = sorted(dates)
        if not span:
            continue
        expected = {d for d in global_calendar if span[0] <= d <= span[-1]}
        missing_total += len(expected - dates)
    report["missing_trading_dates"]["estimate"] = int(missing_total)

    # 成交量统计
    volume_non_null = df["volume"].notna()
    zero_mask = volume_non_null & (df["volume"] == 0)
    report["volume"]["non_null_rows"] = int(volume_non_null.sum())
    report["volume"]["missing_rows"] = int((~volume_non_null).sum())
    report["volume"]["zero_rows"] = int(zero_mask.sum())
    if volume_non_null.sum() > 0:
        report["volume"]["zero_ratio"] = float(zero_mask.sum() / volume_non_null.sum())

    # 成交额覆盖与来源分布
    amount_non_null = df["amount"].notna()
    report["amount"]["non_null_rows"] = int(amount_non_null.sum())
    if len(df) > 0:
        report["amount"]["coverage"] = float(amount_non_null.sum() / len(df))
    source_dist: dict[str, int] = {}
    for src, sub in df.groupby("amount_source", dropna=False):
        key = "NULL" if pd.isna(src) else str(src)
        source_dist[key] = int(len(sub))
    report["amount"]["source_distribution"] = source_dist

    amount_by_source: list[dict[str, Any]] = []
    for source, sub in df.groupby("source", dropna=False):
        amt = sub["amount"].notna()
        amount_by_source.append(
            {
                "source": None if pd.isna(source) else str(source),
                "rows": int(len(sub)),
                "amount_rows": int(amt.sum()),
                "amount_coverage": float(amt.sum() / len(sub)) if len(sub) > 0 else None,
            }
        )
    report["amount"]["by_source"] = sorted(amount_by_source, key=lambda x: x["source"] or "")

    # 单日涨跌幅
    df = df.sort_values(["symbol", "trade_date"]).reset_index(drop=True)
    prev_close = df.groupby("symbol")["close"].shift(1)
    ret = df["close"] / prev_close - 1.0
    valid_ret = ret.notna() & df["close"].notna() & prev_close.notna() & (prev_close > 0)
    abs_ret = ret[valid_ret].abs()

    # 按复权口径分层
    by_basis: dict[str, dict[str, int]] = {}
    for basis, sub in df.groupby("adjust_basis", dropna=False):
        sub_prev = sub.groupby("symbol")["close"].shift(1)
        sub_ret = sub["close"] / sub_prev - 1.0
        sub_valid = sub_ret.notna() & sub["close"].notna() & sub_prev.notna() & (sub_prev > 0)
        sub_abs = sub_ret[sub_valid].abs()
        key = "NULL" if pd.isna(basis) else str(basis)
        by_basis[key] = {
            "extreme_20pct": int((sub_abs >= EXTREME_RETURN_THRESHOLD).sum()),
            "extreme_50pct": int((sub_abs >= SUSPECT_UNADJUSTED_THRESHOLD).sum()),
            "rows": int(sub_valid.sum()),
        }
    report["extreme_returns"]["by_basis"] = by_basis
    report["extreme_returns"]["max_abs_return"] = (
        float(abs_ret.max()) if not abs_ret.empty else None
    )

    # 疑似未复权：基于分红除权日跳空检测
    dividend_path = Path(dividend_path) if dividend_path else DEFAULT_DIVIDEND
    if dividend_path.exists():
        dividends = load_dividend_history(dividend_path)
        reference = load_reference_prices(ROOT_DIR / ".cache" / "long_kline")
        detect = detect_adjustment_status(
            df, dividends, reference_prices=reference
        )
        report["extreme_returns"]["suspect_unadjusted"]["count"] = int(
            detect["counts"]["unadjusted"]
        )
        report["extreme_returns"]["suspect_unadjusted"]["detect"] = {
            "events_total": detect["events_total"],
            "events_covered": detect["events_covered"],
            "counts": detect["counts"],
            "counts_by_method": detect["counts_by_method"],
            "cross_checked": detect["cross_checked"],
        }
        unadjusted_keys = {
            (d["symbol"], d["ex_date"])
            for d in detect["details"]
            if d["status"] == "unadjusted"
        }
    else:
        unadjusted_keys = set()

    # 其他大跳空明细：|ret|≥20% 且未被判为未复权事件
    other_extreme: list[dict[str, Any]] = []
    extreme_idx = abs_ret.index
    for idx in extreme_idx:
        if abs_ret.loc[idx] < EXTREME_RETURN_THRESHOLD:
            continue
        row = df.loc[idx]
        key = (str(row["symbol"]), str(row["trade_date"]))
        status = "suspect_unadjusted" if key in unadjusted_keys else "other_extreme"
        other_extreme.append(
            {
                "symbol": str(row["symbol"]),
                "trade_date": str(row["trade_date"]),
                "ret": float(ret.loc[idx]),
                "adjust_basis": row["adjust_basis"],
                "status": status,
            }
        )
    other_extreme.sort(key=lambda x: -abs(x["ret"]))
    report["extreme_returns"]["other_extreme"] = other_extreme

    # 按年覆盖率
    df["year"] = df["trade_date"].str[:4]
    annual: list[dict[str, Any]] = []
    for year, sub in df.groupby("year"):
        trading_days = int(sub["trade_date"].nunique())
        symbols_in_year = int(sub["symbol"].nunique())
        expected_rows = trading_days * symbols_in_year
        coverage = float(len(sub) / expected_rows) if expected_rows > 0 else None
        annual.append(
            {
                "year": str(year),
                "rows": int(len(sub)),
                "symbols": symbols_in_year,
                "trading_days": trading_days,
                "coverage": coverage,
            }
        )
    annual.sort(key=lambda x: x["year"])
    report["annual_coverage"] = annual

    return _json_safe(report)


def format_summary(report: dict[str, Any]) -> str:
    """把报告转成中文摘要文本。"""
    lines = ["=== 行情仓库数据质量摘要 ==="]
    lines.append(f"标的数：{report['symbol_count']}")
    lines.append(f"日期范围：{report['date_min']} ~ {report['date_max']}")
    lines.append(f"总行数：{report['total_rows']}；重复行数：{report['duplicate_rows']}")

    lines.append("分源统计：")
    for item in report["sources"]:
        lines.append(
            f"  {item['source']}（{item['adjust_basis']}）：{item['symbols']} 标的 / "
            f"{item['rows']} 行 / {item['date_min']}~{item['date_max']}"
        )

    miss = report["missing_trading_dates"]
    lines.append(f"缺失交易日估算：{miss['estimate']}（口径：{miss['basis']}）")

    zv = report["volume"]
    zero_ratio = "N/A" if zv["zero_ratio"] is None else f"{zv['zero_ratio'] * 100:.2f}%"
    lines.append(
        f"成交量：非空 {zv['non_null_rows']} 行，缺失 {zv['missing_rows']} 行，"
        f"零量 {zv['zero_rows']} 行，零量占比 {zero_ratio}"
    )

    amt = report["amount"]
    amt_cov = "N/A" if amt["coverage"] is None else f"{amt['coverage'] * 100:.2f}%"
    lines.append(f"成交额覆盖：{amt['non_null_rows']} 行 / 覆盖率 {amt_cov}")
    lines.append(f"成交额来源分布：{amt['source_distribution']}")

    er = report["extreme_returns"]
    lines.append(
        f"极端涨跌幅（|ret|≥{er['threshold']:.0%}）分层：{er['by_basis']}"
    )
    lines.append(
        f"疑似未复权（除权日跳空检测）：{er['suspect_unadjusted']['count']} 行；"
        f"其他大跳空明细：{len(er['other_extreme'])} 行；"
        f"最大单日涨跌幅绝对值：{er['max_abs_return']}"
    )
    lines.append("按年覆盖率：")
    for item in report["annual_coverage"]:
        cov = "N/A" if item["coverage"] is None else f"{item['coverage'] * 100:.1f}%"
        lines.append(
            f"  {item['year']}：{item['rows']} 行 / {item['symbols']} 标的 / "
            f"{item['trading_days']} 交易日，覆盖率 {cov}"
        )
    return "\n".join(lines)


def write_report(report: dict[str, Any], report_path: Path) -> None:
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="行情仓库数据质量门禁")
    parser.add_argument("--parquet-dir", default=str(DEFAULT_PARQUET_DIR))
    parser.add_argument("--duckdb", default=str(DEFAULT_DUCKDB))
    parser.add_argument("--report", default=str(DEFAULT_REPORT))
    parser.add_argument("--dividend", default=str(DEFAULT_DIVIDEND))
    parser.add_argument("--no-write", action="store_true", help="只打印摘要，不写 JSON")
    args = parser.parse_args(argv)

    store = MarketStore(parquet_dir=args.parquet_dir, duckdb_path=args.duckdb)
    report = build_report(store, Path(args.dividend))

    if not args.no_write:
        write_report(report, Path(args.report))
        print(f"报告已写入：{Path(args.report)}")
    print(format_summary(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
