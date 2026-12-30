"""行情数据仓库：把本地多源 K 线缓存归一化为统一 bars 表并落地 Parquet / DuckDB。

统一表结构（源里没有的字段保持缺失，绝不编造）：

    symbol        证券代码（字符串，6 位代码原样保留）
    market        市场推断结果：sh / sz / bj / unknown
    trade_date    交易日期，ISO 字符串 ``YYYY-MM-DD``
    open          开盘价（缺失为 NULL）
    high          最高价（缺失为 NULL）
    low           最低价（缺失为 NULL）
    close         收盘价（缺失为 NULL）
    volume        成交量（缺失为 NULL；仅成交额的源该列为空）
    amount        成交额（缺失为 NULL；仅成交量的源该列为空）
    source        主行来源：kline_long / paper_kline / lhb_kline / sina_long_kline
    adjust_basis  复权口径：qfq（前复权）/ none（不复权）
    amount_source 成交额实际提供方：sina_long_kline / lhb_kline / 主行来源 / None

多源合并与去重口径（同一 ``symbol + trade_date`` 唯一）：

- 主行优先级（高 → 低）：``kline_long``（腾讯前复权，主）> ``paper_kline``（腾讯前复权）
  > ``lhb_kline``（腾讯/akshare 不复权）；同一键只保留最高优先级主行。
- 价格补全：OHLC 只取主行源，**绝不用**新浪 long_kline 的价格补（两者前复权基准不同，
  价格不可混用）。
- volume 补全：主行为空时从低优先级源、再从新浪同日期补（同为实际股数）；补不到保持 NULL。
- amount 补全：主行为空时按 ``sina_long_kline``（实际成交额，602 只）→ ``lhb_kline``
  （3561 只）顺序补；有则补，无则保持 NULL；``amount_source`` 记录实际提供方。
- lhb 独有标的（不在长历史内）以 ``adjust_basis='none'`` 保留，只有 2025-11 起、volume 全 NULL。

设计约束：
- DuckDB 为可选依赖：未安装或 DuckDB 文件缺失时自动降级到 pandas 读 Parquet，不抛异常；
- 本模块只读写本仓库产出的 Parquet / DuckDB 文件，不修改任何旧 ``.pkl`` / ``.json`` 缓存。
"""

from __future__ import annotations

import pickle
from pathlib import Path
from typing import Optional, Sequence, Union

import pandas as pd

# DuckDB 可选导入：缺失时降级 pandas 读 Parquet
try:  # pragma: no cover - 取决于运行环境是否安装
    import duckdb  # type: ignore

    _HAS_DUCKDB = True
except ImportError:  # pragma: no cover
    duckdb = None  # type: ignore
    _HAS_DUCKDB = False


BARS_COLUMNS: list[str] = [
    "symbol",
    "market",
    "trade_date",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "amount",
    "source",
    "adjust_basis",
    "amount_source",
]

NUMERIC_COLUMNS: list[str] = ["open", "high", "low", "close", "volume", "amount"]

# 代码列名兼容：源里可能用 code / symbol / ts_code 等
_SYMBOL_ALIASES = ("symbol", "code", "ts_code")
_DATE_ALIASES = ("trade_date", "date", "day", "datetime")

# 主行来源优先级（列表顺序即优先级，靠前为主）
MAIN_PRIORITY: list[str] = ["kline_long", "paper_kline", "lhb_kline"]
# amount / volume 补全顺序（主行取值之后按此顺序兜底）
FILL_ORDER: list[str] = ["sina_long_kline", "lhb_kline"]

# 各源默认相对路径与复权口径
SOURCE_DEFAULTS: dict[str, dict[str, str]] = {
    "kline_long": {"rel": ".cache/paper/kline_long.pkl", "adjust_basis": "qfq"},
    "paper_kline": {"rel": ".cache/paper/kline.pkl", "adjust_basis": "qfq"},
    "lhb_kline": {"rel": ".cache/lhb/kline.pkl", "adjust_basis": "none"},
    "sina_long_kline": {"rel": ".cache/long_kline", "adjust_basis": "qfq"},
}


def infer_market(symbol: object) -> str:
    """按代码前缀推断市场。

    规则（按优先级从高到低匹配）：

    - 北交所 bj：``4`` / ``8`` 开头，或 ``92`` 开头（如 920xxx）；
    - 上交所 sh：``6`` / ``5``（ETF/指数）/ ``9``（非 92 开头）/ ``1``（沪市可转债等）开头；
    - 深交所 sz：``0`` / ``2``（B 股）/ ``3``（创业板）开头；
    - 其余归为 ``unknown``，由上层人工核对，不强行归类。
    """
    s = str(symbol).strip()
    if s.startswith(("4", "8", "92")):
        return "bj"
    if s.startswith(("6", "5", "9", "1")):
        return "sh"
    if s.startswith(("0", "2", "3")):
        return "sz"
    return "unknown"


def _coerce_numeric(df: pd.DataFrame) -> pd.DataFrame:
    for col in NUMERIC_COLUMNS:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
        else:
            df[col] = pd.NA
    return df


def normalize_bars(
    obj: object,
    source: Optional[str] = None,
    adjust_basis: Optional[str] = None,
) -> pd.DataFrame:
    """把缓存对象归一化为统一 bars DataFrame。

    支持：
    - ``dict[symbol -> list[dict{date, open, close, high, low, volume/amount}]]``；
    - 已含行情列的 ``pandas.DataFrame``（兼容 code/date 等别名列名）。

    返回列顺序固定为 :data:`BARS_COLUMNS`，未在源码出现的量价字段保留为空
    （``pd.NA``），不填充默认值。``amount_source`` 默认为提供 amount 的主行来源。
    """
    if isinstance(obj, pd.DataFrame):
        df = obj.copy()
    elif isinstance(obj, list):
        df = pd.DataFrame(obj)
    elif isinstance(obj, dict):
        rows: list[dict] = []
        for symbol, records in obj.items():
            if records is None:
                continue
            for rec in records:
                row = dict(rec)
                row["symbol"] = symbol
                rows.append(row)
        df = pd.DataFrame(rows)
    else:
        raise TypeError(f"不支持的行情缓存类型: {type(obj).__name__}")

    # 兼容 code / ts_code / date / day 等别名列名
    for alias in _SYMBOL_ALIASES:
        if alias in df.columns and "symbol" not in df.columns:
            df = df.rename(columns={alias: "symbol"})
    for alias in _DATE_ALIASES:
        if alias in df.columns and "trade_date" not in df.columns:
            df = df.rename(columns={alias: "trade_date"})

    if df.empty:
        out = pd.DataFrame(columns=BARS_COLUMNS)
        return out

    # 规整列：缺失列补空
    for col in BARS_COLUMNS:
        if col not in df.columns:
            df[col] = pd.NA

    df["symbol"] = df["symbol"].astype(str).str.strip()
    df["market"] = df["symbol"].map(infer_market)

    # 日期统一为 ISO 字符串（源本身多为 YYYY-MM-DD，这里兜底解析一次）
    parsed = pd.to_datetime(df["trade_date"], errors="coerce")
    df["trade_date"] = parsed.dt.strftime("%Y-%m-%d")

    df = _coerce_numeric(df)
    # 显式传入的口径覆盖原列；未传入且原列已存在时保留（多源合并帧直通）
    if source is not None:
        df["source"] = source
    elif "source" not in df.columns:
        df["source"] = pd.NA
    if adjust_basis is not None:
        df["adjust_basis"] = adjust_basis
    elif "adjust_basis" not in df.columns:
        df["adjust_basis"] = pd.NA
    if "amount_source" not in df.columns:
        has_amount = df["amount"].notna()
        df["amount_source"] = pd.Series(
            [source if flag else None for flag in has_amount], index=df.index
        )
    df = df[BARS_COLUMNS]
    df = df.sort_values(["symbol", "trade_date"]).reset_index(drop=True)
    return df


def _read_pickle(cache_path: Union[str, Path]) -> object:
    with open(cache_path, "rb") as f:
        return pickle.load(f)


def _load_sina_json_dir(
    dir_path: Union[str, Path],
    preserve_file_source: bool = False,
) -> pd.DataFrame:
    """读取 ``.cache/long_kline`` 的连续前复权 JSON 目录（``A_*.json``）。

    Parameters
    ----------
    preserve_file_source:
        ``True`` 时保留每个文件自身的真实 ``source``（如 ``sina_qfq`` / ``baostock``）
        与严格校验 ``adjust == 'qfq'``；``False`` 时保持历史口径 ``sina_long_kline``。
    """
    import json

    rows: list[dict] = []
    for path in sorted(Path(dir_path).glob("A_*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            continue
        if preserve_file_source:
            adj = str(data.get("adjust") or "").lower()
            src = str(data.get("source") or "").strip()
            if adj != "qfq" or not src:
                continue
        else:
            src = "sina_long_kline"
        records = data.get("rows", [])
        symbol = str(data.get("symbol") or path.stem.split("_")[-1]).zfill(6)
        for rec in records:
            row = dict(rec)
            row["symbol"] = symbol
            if preserve_file_source:
                row["source"] = src
                row["adjust_basis"] = "qfq"
            rows.append(row)
    if not rows:
        return pd.DataFrame(columns=BARS_COLUMNS)
    if preserve_file_source:
        df = normalize_bars(rows, source=None, adjust_basis=None)
        has_amount = df["amount"].notna()
        df["amount_source"] = pd.Series(
            [s if flag else None for s, flag in zip(df["source"], has_amount)],
            dtype=object,
            index=df.index,
        )
        return df
    return normalize_bars(rows, source="sina_long_kline", adjust_basis="qfq")


def _load_source(source: str, path: Path) -> pd.DataFrame:
    """按来源类型加载单个源并归一化。"""
    if source == "sina_long_kline":
        return _load_sina_json_dir(path)
    obj = _read_pickle(path)
    basis = SOURCE_DEFAULTS[source]["adjust_basis"]
    return normalize_bars(obj, source=source, adjust_basis=basis)


def merge_sources(
    frames: dict[str, pd.DataFrame],
    main_priority: Optional[Sequence[str]] = None,
) -> pd.DataFrame:
    """按优先级合并多源帧，完成主行去重与 volume/amount 兜底补全。

    Parameters
    ----------
    frames:
        ``{source_id: 归一化后的 DataFrame}``，缺失源可不提供。
    main_priority:
        可选自定义主行优先级；省略时沿用 :data:`MAIN_PRIORITY`。
    """
    priority = list(main_priority) if main_priority is not None else MAIN_PRIORITY
    # 1) 主行：按优先级拼接，同键保留最高优先级主行
    main_parts = [frames[s] for s in priority if s in frames and not frames[s].empty]
    if not main_parts:
        return pd.DataFrame(columns=BARS_COLUMNS)
    main = pd.concat(main_parts, ignore_index=True)
    main = main.drop_duplicates(subset=["symbol", "trade_date"], keep="first")

    # 2) 兜底补全表：分别按 FILL_ORDER 对非空 volume / amount 独立去重，避免高优先级源的 NaN 覆盖低优先级源的有效值
    vol_parts = []
    amt_parts = []
    for s in FILL_ORDER:
        df_s = frames.get(s)
        if df_s is None or df_s.empty:
            continue
        v_valid = df_s.loc[df_s["volume"].notna(), ["symbol", "trade_date", "volume"]]
        if not v_valid.empty:
            vol_parts.append(v_valid)
        a_valid = df_s.loc[df_s["amount"].notna(), ["symbol", "trade_date", "amount"]].copy()
        if not a_valid.empty:
            a_valid["_fill_amount_source"] = s
            amt_parts.append(a_valid)

    merged = main.copy()
    if vol_parts:
        vol_fill = pd.concat(vol_parts, ignore_index=True).drop_duplicates(
            subset=["symbol", "trade_date"], keep="first"
        )
        merged = merged.merge(
            vol_fill, on=["symbol", "trade_date"], how="left", suffixes=("", "_fill")
        )
        merged["volume"] = merged["volume"].where(
            merged["volume"].notna(), merged["volume_fill"]
        )
        merged = merged.drop(columns=["volume_fill"])

    main_had_amount = merged["amount"].notna()
    merged["amount_source"] = pd.NA
    merged.loc[main_had_amount, "amount_source"] = merged.loc[main_had_amount, "source"]

    if amt_parts:
        amt_fill = pd.concat(amt_parts, ignore_index=True).drop_duplicates(
            subset=["symbol", "trade_date"], keep="first"
        )
        merged = merged.merge(
            amt_fill, on=["symbol", "trade_date"], how="left", suffixes=("", "_fill")
        )
        fill_mask = ~main_had_amount & merged["amount_fill"].notna()
        merged["amount"] = merged["amount"].where(main_had_amount, merged["amount_fill"])
        merged.loc[fill_mask, "amount_source"] = merged.loc[fill_mask, "_fill_amount_source"]
        merged = merged.drop(columns=["amount_fill", "_fill_amount_source"])

    merged = merged[BARS_COLUMNS]
    # amount_source 空值统一写 None（object  dtype），便于 Parquet 落 NULL
    merged["amount_source"] = pd.Series(
        [None if pd.isna(v) else v for v in merged["amount_source"]],
        dtype=object,
        index=merged.index,
    )
    merged = merged.sort_values(["symbol", "trade_date"]).reset_index(drop=True)
    return merged


class MarketStore:
    """Parquet / DuckDB 行情仓库的只读访问入口。

    Parameters
    ----------
    parquet_dir:
        Parquet 产物目录，默认文件 ``bars.parquet``。
    duckdb_path:
        DuckDB 数据库文件路径；传 ``None`` 或 DuckDB 不可用时走 pandas 降级链路。
    """

    def __init__(
        self,
        parquet_dir: Union[str, Path],
        duckdb_path: Optional[Union[str, Path]] = None,
    ) -> None:
        self.parquet_dir = Path(parquet_dir)
        self.parquet_path = self.parquet_dir / "bars.parquet"
        self.duckdb_path = Path(duckdb_path) if duckdb_path else None
        self._has_duckdb = _HAS_DUCKDB

    # ------------------------------------------------------------ 写入
    @classmethod
    def bootstrap_from_cache(
        cls,
        cache_path: Union[str, Path],
        parquet_dir: Union[str, Path],
        duckdb_path: Optional[Union[str, Path]] = None,
    ) -> "MarketStore":
        """从单个 pickle 缓存构建仓库并落地 Parquet（可选 DuckDB）。

        只读取 ``cache_path``，不回写、不修改源缓存。单源场景不标注 source 口径。
        """
        obj = _read_pickle(cache_path)
        store = cls(parquet_dir=parquet_dir, duckdb_path=duckdb_path)
        store._write(normalize_bars(obj))
        return store

    @classmethod
    def bootstrap_from_caches(
        cls,
        sources: Sequence[dict[str, Union[str, Path]]],
        parquet_dir: Union[str, Path],
        duckdb_path: Optional[Union[str, Path]] = None,
    ) -> "MarketStore":
        """从多源缓存构建合并仓库。

        Parameters
        ----------
        sources:
            字典列表，每项 ``{"source": 来源标识, "path": 缓存路径}``；来源标识须在
            :data:`SOURCE_DEFAULTS` 内。缺失的源文件跳过，不抛异常。
        """
        frames: dict[str, pd.DataFrame] = {}
        for spec in sources:
            source = str(spec["source"])
            path = Path(spec["path"])
            if not path.exists():
                continue
            frames[source] = _load_source(source, path)
        store = cls(parquet_dir=parquet_dir, duckdb_path=duckdb_path)
        store._write(merge_sources(frames))
        return store

    @classmethod
    def bootstrap_all_sources(
        cls,
        root: Union[str, Path],
        parquet_dir: Union[str, Path],
        duckdb_path: Optional[Union[str, Path]] = None,
    ) -> "MarketStore":
        """按默认布局合并全部已核实源（长历史 / 短历史 / 龙虎榜 / 新浪前复权）。"""
        root = Path(root)
        sources = [
            {"source": sid, "path": root / meta["rel"]}
            for sid, meta in SOURCE_DEFAULTS.items()
        ]
        return cls.bootstrap_from_caches(sources, parquet_dir, duckdb_path)

    @classmethod
    def bootstrap_clean_qfq(
        cls,
        root: Union[str, Path],
        parquet_dir: Union[str, Path],
        duckdb_path: Optional[Union[str, Path]] = None,
    ) -> "MarketStore":
        """重建无跨年断点的单源连续前复权行情库（审计 P0-01 专用）。

        - 研究池主行严格取自 ``.cache/long_kline/A_*.json``，保留文件真实 ``source``
          （如 ``sina_qfq`` / ``baostock``）与 ``adjust_basis='qfq'``；
        - 绝不用旧 ``kline_long.pkl`` 或 ``paper_kline`` 的跨复权拼接序列覆盖主行；
        - ``lhb_kline`` 独有标的仍以 ``adjust_basis='none'`` 保留在仓库中以便隔离筛选。
        """
        root = Path(root)
        frames: dict[str, pd.DataFrame] = {}
        lk_dir = root / SOURCE_DEFAULTS["sina_long_kline"]["rel"]
        if lk_dir.exists():
            frames["sina_long_kline"] = _load_sina_json_dir(lk_dir, preserve_file_source=True)
        lhb_path = root / SOURCE_DEFAULTS["lhb_kline"]["rel"]
        if lhb_path.exists():
            frames["lhb_kline"] = _load_source("lhb_kline", lhb_path)
        merged = merge_sources(frames, main_priority=["sina_long_kline", "lhb_kline"])
        if not merged.empty:
            merged = merged.drop_duplicates(subset=["symbol", "trade_date"], keep="first")
            merged = merged.sort_values(["symbol", "trade_date"]).reset_index(drop=True)
        store = cls(parquet_dir=parquet_dir, duckdb_path=duckdb_path)
        store._write(merged)
        return store

    @classmethod
    def bootstrap_from_dataframe(
        cls,
        frame: pd.DataFrame,
        parquet_dir: Union[str, Path],
        duckdb_path: Optional[Union[str, Path]] = None,
    ) -> "MarketStore":
        """从内存 DataFrame 构建仓库（测试与临时缓存场景使用）。"""
        store = cls(parquet_dir=parquet_dir, duckdb_path=duckdb_path)
        store._write(normalize_bars(frame))
        return store

    def _write(self, df: pd.DataFrame) -> None:
        self.parquet_dir.mkdir(parents=True, exist_ok=True)
        df.to_parquet(self.parquet_path, index=False, engine="pyarrow")

        if self._has_duckdb and self.duckdb_path is not None:
            self.duckdb_path.parent.mkdir(parents=True, exist_ok=True)
            con = duckdb.connect(str(self.duckdb_path))
            try:
                con.execute("DROP TABLE IF EXISTS bars")
                con.execute(
                    "CREATE TABLE bars AS SELECT * FROM read_parquet(?)",
                    [str(self.parquet_path)],
                )
            finally:
                con.close()

    # ------------------------------------------------------------ 读取
    @staticmethod
    def _as_iso_date(value: object) -> Optional[str]:
        if value is None or (isinstance(value, float) and pd.isna(value)):
            return None
        parsed = pd.to_datetime(value, errors="coerce")
        if pd.isna(parsed):
            return str(value)[:10]
        return parsed.strftime("%Y-%m-%d")

    def _read_parquet(self) -> pd.DataFrame:
        if not self.parquet_path.exists():
            return pd.DataFrame(columns=BARS_COLUMNS)
        return pd.read_parquet(self.parquet_path)

    def load_bars(
        self,
        symbols: Optional[Sequence[str]] = None,
        start: Optional[object] = None,
        end: Optional[object] = None,
        adjust_basis: Optional[Sequence[str]] = None,
        source: Optional[Sequence[str]] = None,
    ) -> pd.DataFrame:
        """按代码、日期区间、复权口径与来源读取行情。

        Parameters
        ----------
        symbols:
            代码列表；``None`` 表示全部标的。
        start, end:
            闭区间日期，可传 ``YYYY-MM-DD`` 字符串、日期或 datetime；``None`` 不设边界。
        adjust_basis:
            按复权口径过滤（如 ``["qfq"]`` / ``["none"]``）；``None`` 返回全部。
        source:
            按主行来源过滤（如 ``["kline_long"]``）；``None`` 返回全部。
        """
        use_duckdb = (
            self._has_duckdb
            and self.duckdb_path is not None
            and self.duckdb_path.exists()
        )

        if use_duckdb:
            try:
                con = duckdb.connect(str(self.duckdb_path), read_only=True)
                try:
                    sql = "SELECT * FROM bars WHERE 1=1"
                    params: list[object] = []
                    if symbols:
                        sql += " AND symbol IN (SELECT UNNEST(?))"
                        params.append(list(symbols))
                    start_iso = self._as_iso_date(start)
                    end_iso = self._as_iso_date(end)
                    if start_iso:
                        sql += " AND trade_date >= ?"
                        params.append(start_iso)
                    if end_iso:
                        sql += " AND trade_date <= ?"
                        params.append(end_iso)
                    if adjust_basis:
                        sql += " AND adjust_basis IN (SELECT UNNEST(?))"
                        params.append(list(adjust_basis))
                    if source:
                        sql += " AND source IN (SELECT UNNEST(?))"
                        params.append(list(source))
                    sql += " ORDER BY symbol, trade_date"
                    return con.execute(sql, params).fetchdf()
                finally:
                    con.close()
            except Exception:
                # DuckDB 链路任何异常都降级到 pandas，不向上抛出
                pass

        df = self._read_parquet()
        if df.empty:
            return df

        if symbols:
            symbol_set = {str(s).strip() for s in symbols}
            df = df[df["symbol"].isin(symbol_set)]
        start_iso = self._as_iso_date(start)
        end_iso = self._as_iso_date(end)
        if start_iso:
            df = df[df["trade_date"] >= start_iso]
        if end_iso:
            df = df[df["trade_date"] <= end_iso]
        if adjust_basis:
            df = df[df["adjust_basis"].isin(list(adjust_basis))]
        if source:
            df = df[df["source"].isin(list(source))]
        return df.sort_values(["symbol", "trade_date"]).reset_index(drop=True)

    def latest_date(self) -> Optional[str]:
        """返回仓库中最新交易日期（ISO 字符串）；仓库为空时返回 ``None``。"""
        df = self._read_parquet()
        if df.empty:
            return None
        latest = df["trade_date"].max()
        return None if pd.isna(latest) else str(latest)

    def symbols(self) -> list[str]:
        """返回仓库内全部代码（排序后）。"""
        df = self._read_parquet()
        if df.empty:
            return []
        return sorted(df["symbol"].astype(str).unique().tolist())
