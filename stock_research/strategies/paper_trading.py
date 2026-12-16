"""量化模拟盘（paper_trading.py）。

三套规则完全公开的 A 股量化策略，各用 100 万虚拟资金：
- 短线动量：20 日动量，5 个交易日调仓，最多 5 只，单只上限 20%，止损 7%；
- 中线多因子：60 日动量 + 低波 + 20 日突破 + 量能趋势，10 个交易日调仓，止损 10%；
- 长线低波：120 日低波 + 趋势 + 稳定性，20 个交易日调仓，止损 12%。

两套账本：
1) 历史回测：2025-12-16 ~ 最新交易日，严格按「T 日收盘出信号、T+1 开盘成交」执行，
   前复权日线、100 股整数手、佣金/印花税/过户费/滑点全部扣除，不使用未来数据；
2) 前向模拟盘：从首次运行当日收盘建立信号，下一交易日开盘按同样规则成交，并逐日持久化到
   stock_research/data/paper_state.json。没有新交易日时状态不变。

数据来源：腾讯证券前复权日线（newfqkline 接口，免密钥）。缓存到 .cache/paper/kline.pkl。
没有本地行情缓存时，build_site 会退回仓库内的 paper_snapshot.json，不阻断门户构建。
"""

from __future__ import annotations

import json
import math
import pickle
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import requests

DEFAULT_ROOT = Path(__file__).resolve().parents[2]
CACHE_SUBDIR = Path(".cache") / "paper"
DATA_SUBDIR = Path("stock_research") / "data"
STATE_PATH = DATA_SUBDIR / "paper_state.json"
SNAPSHOT_PATH = DATA_SUBDIR / "paper_snapshot.json"

FETCH_START = "2025-01-01"
HISTORY_START = "2025-12-16"
INITIAL_CAPITAL = 1_000_000.0
MAX_HOLDINGS = 5
MAX_WEIGHT = 0.20
BENCHMARK_CODE = "510300"
BENCHMARK_NAME = "沪深300ETF"

# 交易成本：佣金万 2.5（最低 5 元）、印花税卖出万 5、过户费双边十万分之一、滑点单边万 5
COMMISSION = 0.00025
MIN_COMMISSION = 5.0
STAMP_DUTY = 0.0005
TRANSFER_FEE = 0.00001
SLIPPAGE = 0.0005
RISK_FREE = 0.02
TRADING_DAYS = 252

STRATEGIES: List[Dict[str, Any]] = [
    {
        "id": "short_momentum",
        "name": "短线动量",
        "tag": "短期博弈 · 5日调仓",
        "horizon": "短线",
        "color": "#dc2626",
        "rebalance_days": 5,
        "stop_loss": 0.07,
        "slots_normal": 5,
        "slots_weak": 2,
        "rule": "按过去 20 个交易日涨幅排序，只买涨幅为正且站上 20 日均线的股票；每 5 个交易日调仓，最多 5 只、单只上限 20%。",
        "regime_rule": "沪深300ETF 收盘跌破 20 日均线时，最多只持 2 只（仓位降到约 40%）。",
        "stop_rule": "持仓收盘价跌破成本价 7% → 次日开盘卖出；跌停卖不出则顺延到下一个交易日。",
    },
    {
        "id": "mid_multifactor",
        "name": "中线多因子",
        "tag": "中期波段 · 10日调仓",
        "horizon": "中线",
        "color": "#2563eb",
        "rebalance_days": 10,
        "stop_loss": 0.10,
        "slots_normal": 5,
        "slots_weak": 3,
        "rule": "60 日动量 35% + 60 日低波 25% + 20 日突破 20% + 5/20 日量能比 20%，等权排名合成；只买站上 60 日均线且 60 日动量为正的股票，每 10 个交易日调仓。",
        "regime_rule": "沪深300ETF 收盘跌破 60 日均线时，最多只持 3 只（仓位降到约 60%）。",
        "stop_rule": "持仓收盘价跌破成本价 10% → 次日开盘卖出。",
    },
    {
        "id": "long_lowvol",
        "name": "长线低波",
        "tag": "长期配置 · 20日调仓",
        "horizon": "长线",
        "color": "#0f766e",
        "rebalance_days": 20,
        "stop_loss": 0.12,
        "slots_normal": 5,
        "slots_weak": 3,
        "rule": "120 日低波 45% + 120 日趋势 30% + 站上 120 日均线的稳定性 25%；只买站上 120 日均线且 120 日动量为正的股票，每 20 个交易日调仓。",
        "regime_rule": "沪深300ETF 收盘跌破 120 日均线时，最多只持 3 只（仓位降到约 60%）。",
        "stop_rule": "持仓收盘价跌破成本价 12% → 次日开盘卖出。",
    },
]

ASSUMPTIONS = [
    "信号在 T 日收盘后生成，统一在 T+1 开盘价附近成交（模拟盘由系统按规则自动执行，不需要手动下单）。",
    "价格使用腾讯证券前复权日线；按 100 股一手取整，单只股票最多投入账户权益的 20%，同一策略最多同时持 5 只，不加杠杆、不做空。",
    "成本按佣金万 2.5（单笔最低 5 元）、卖出印花税万 5、过户费双边十万分之一、单边滑点万 5 计算，全部从虚拟账户扣除。",
    "一字涨停买不到、一字跌停卖不出、停牌或缺少开盘价的订单当日自动放弃；涨停/跌停用开盘价相对前收盘判断。",
    "不使用当前财务/评分数据回填历史（避免前视偏差），三套历史回测只使用截至当日可得的价量数据；因此结果不代表未来收益。",
    "前向模拟盘从首次运行日（2026-12-16）收盘建立首批信号，下一交易日开盘成交；历史回测与模拟盘使用同一套规则，但模拟盘样本刚开始，需要持续跟踪。",
]


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------


def _safe_float(v: Any, default: float = 0.0) -> float:
    try:
        f = float(v)
        if math.isnan(f) or math.isinf(f):
            return default
        return f
    except Exception:
        return default


def _r(v: Any, nd: int = 2) -> Optional[float]:
    if v is None:
        return None
    try:
        f = float(v)
    except Exception:
        return None
    if math.isnan(f) or math.isinf(f):
        return None
    return round(f, nd)


def _atomic_write_json(path: Path, obj: Any) -> bool:
    txt = json.dumps(obj, ensure_ascii=False, indent=2)
    if path.exists():
        try:
            if path.read_text(encoding="utf-8") == txt:
                return False
        except Exception:
            pass
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(txt, encoding="utf-8")
    tmp.replace(path)
    return True


def _load_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _limit_pct(code: str) -> float:
    c = str(code or "")
    if c.startswith(("8", "4", "92")):
        return 30.0
    if c.startswith(("300", "301", "302", "688")):
        return 20.0
    return 10.0


def _tx_symbol(code: str) -> str:
    c = str(code).zfill(6)
    if c.startswith(("6", "9", "5", "7")):
        return "sh" + c
    if c.startswith(("0", "2", "3", "1")):
        return "sz" + c
    return "bj" + c


# ---------------------------------------------------------------------------
# 股票池与行情缓存
# ---------------------------------------------------------------------------


def load_universe(root: Path) -> Dict[str, Dict[str, Any]]:
    """读取 docs/manifest.json 的 A 股池，剔除 ST / 退市整理股。"""
    manifest = _load_json(Path(root) / "docs" / "manifest.json", {}) or {}
    out: Dict[str, Dict[str, Any]] = {}
    for s in manifest.get("stocks") or []:
        if s.get("market") != "A":
            continue
        code = str(s.get("symbol") or "").zfill(6)
        name = str(s.get("name") or code)
        if not code.isdigit() or len(code) != 6:
            continue
        if "ST" in name.upper() or "退" in name:
            continue
        out[code] = {
            "code": code,
            "name": name,
            "sector_name": str(s.get("sector_name") or s.get("industry") or ""),
            "report_href": str(s.get("report_href") or ""),
            "score": s.get("overall_score"),
        }
    return out


_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126 Safari/537.36"
_TL = threading.local()


def _session() -> requests.Session:
    s = getattr(_TL, "session", None)
    if s is None:
        s = requests.Session()
        s.headers.update({"User-Agent": _UA, "Connection": "close"})
        _TL.session = s
    return s


def fetch_tencent_qfq(code: str, start_date: str = FETCH_START, end_date: Optional[str] = None) -> List[Dict[str, Any]]:
    """腾讯证券前复权日线（newfqkline 接口）。返回 [{date,open,close,high,low,volume}]。"""
    sym = _tx_symbol(code)
    end_date = end_date or datetime.now().strftime("%Y-%m-%d")
    start_year = int(start_date[:4])
    end_year = int(end_date[:4]) + 1
    params = {
        "_var": f"kline_dayqfq{start_year}",
        "param": f"{sym},day,{start_date},{end_year}-12-31,640,qfq",
        "r": "0.8205512681390605",
    }
    last_err: Optional[Exception] = None
    for attempt in range(3):
        try:
            r = _session().get(
                "https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get",
                params=params,
                timeout=12,
            )
            text = r.text or ""
            pos = text.find("={")
            if pos < 0:
                raise ValueError("bad response")
            payload = json.loads(text[pos + 1 :])
            data = ((payload or {}).get("data") or {}).get(sym) or {}
            arr = data.get("qfqday") or data.get("day") or data.get("hfqday") or []
            rows: List[Dict[str, Any]] = []
            for row in arr:
                if not isinstance(row, (list, tuple)) or len(row) < 6:
                    continue
                d = str(row[0])
                if d < start_date or d > end_date:
                    continue
                try:
                    op, cl, hi, lo = float(row[1]), float(row[2]), float(row[3]), float(row[4])
                    vol = float(row[5]) * 100.0
                except Exception:
                    continue
                if op <= 0 or cl <= 0 or hi <= 0 or lo <= 0:
                    continue
                rows.append(
                    {
                        "date": d,
                        "open": round(op, 4),
                        "close": round(cl, 4),
                        "high": round(hi, 4),
                        "low": round(lo, 4),
                        "volume": vol,
                    }
                )
            rows.sort(key=lambda x: x["date"])
            return rows
        except Exception as exc:  # 网络抖动重试
            last_err = exc
            time.sleep(0.4 * (attempt + 1))
    if last_err:
        return []
    return []


def _cache_dir(root: Path) -> Path:
    return Path(root) / CACHE_SUBDIR


def ensure_price_cache(root: Path, refresh: bool = False) -> Tuple[Dict[str, List[Dict[str, Any]]], Dict[str, Any]]:
    """加载/更新行情缓存。refresh=False 只读本地；refresh=True 重新抓取全池。"""
    root = Path(root)
    cdir = _cache_dir(root)
    kpath = cdir / "kline.pkl"
    mpath = cdir / "meta.json"
    if not refresh:
        if not kpath.exists():
            raise FileNotFoundError("paper kline cache missing")
        try:
            data = pickle.loads(kpath.read_bytes())
        except Exception as exc:
            raise RuntimeError(f"paper kline cache unreadable: {exc}")
        meta = _load_json(mpath, {}) or {}
        return data or {}, meta

    old: Dict[str, List[Dict[str, Any]]] = {}
    old_meta: Dict[str, Any] = {}
    if kpath.exists():
        try:
            old = pickle.loads(kpath.read_bytes()) or {}
            old_meta = _load_json(mpath, {}) or {}
        except Exception:
            old = {}
            old_meta = {}

    universe = load_universe(root)
    codes = sorted(set(universe.keys()) | {BENCHMARK_CODE})
    today = datetime.now().strftime("%Y-%m-%d")
    result: Dict[str, List[Dict[str, Any]]] = {}
    failed: List[str] = []
    print(f"[paper] 拉取 {len(codes)} 只标的前复权日线（{FETCH_START} ~ {today}）...")
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(fetch_tencent_qfq, c, FETCH_START, today): c for c in codes}
        done = 0
        for fut in as_completed(futs):
            c = futs[fut]
            done += 1
            try:
                rows = fut.result()
            except Exception:
                rows = []
            if rows:
                result[c] = rows
            else:
                failed.append(c)
            if done % 100 == 0:
                print(f"[paper] 已抓取 {done}/{len(codes)}，成功 {len(result)}")
    # 失败但旧缓存里有的，沿用旧数据
    for c in failed:
        if c in old:
            result[c] = old[c]
    if len(result) < max(10, int(len(codes) * 0.5)) and old:
        print("[paper] 本次抓取成功率过低，沿用旧缓存")
        return old, old_meta
    all_dates = [r["date"] for rows in result.values() for r in rows]
    end = max(all_dates) if all_dates else today
    meta = {
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "start": FETCH_START,
        "end": end,
        "codes": len(result),
        "failed": len(failed),
        "benchmark": BENCHMARK_CODE,
        "source": "腾讯证券前复权日线",
    }
    cdir.mkdir(parents=True, exist_ok=True)
    tmp = kpath.with_suffix(".pkl.tmp")
    tmp.write_bytes(pickle.dumps(result, protocol=4))
    tmp.replace(kpath)
    _atomic_write_json(mpath, meta)
    print(f"[paper] 行情更新完成：{len(result)} 只，最新 {end}，失败 {len(failed)}，耗时 {time.time() - t0:.1f}s")
    return result, meta


# ---------------------------------------------------------------------------
# 市场上下文与因子
# ---------------------------------------------------------------------------


class MarketContext:
    def __init__(self, data: Dict[str, List[Dict[str, Any]]], universe: Dict[str, Dict[str, Any]], meta: Dict[str, Any]):
        self.universe = universe
        self.meta = meta
        codes = sorted(c for c in (set(universe.keys()) | {BENCHMARK_CODE}) if c in data and data.get(c))
        rows_by: Dict[str, pd.DataFrame] = {}
        for c in codes:
            rows = data.get(c) or []
            if not rows:
                continue
            df = pd.DataFrame(rows)
            df = df.drop_duplicates("date", keep="last").set_index("date").sort_index()
            rows_by[c] = df
        if not rows_by:
            raise RuntimeError("行情缓存为空")
        dates = sorted({d for df in rows_by.values() for d in df.index})
        dates = [d for d in dates if d >= FETCH_START]
        self.dates: List[str] = dates
        self.date_to_i = {d: i for i, d in enumerate(dates)}
        self.codes: List[str] = [c for c in universe if c in rows_by]
        cols = self.codes + ([BENCHMARK_CODE] if BENCHMARK_CODE in rows_by else [])

        def _mat(field: str) -> pd.DataFrame:
            ser = {}
            for c in cols:
                df = rows_by[c]
                if field in df.columns:
                    s = df[field].reindex(dates)
                    s.index = dates
                    ser[c] = pd.to_numeric(s, errors="coerce")
            return pd.DataFrame(ser, index=dates)

        self.open = _mat("open")
        self.close_raw = _mat("close")
        self.high = _mat("high")
        self.low = _mat("low")
        self.volume = _mat("volume")
        self.close = self.close_raw.ffill()
        self.prev_close = self.close.shift(1)

        # 因子（全部使用截至当日的收盘价与成交量，无未来数据）
        ret1 = self.close.pct_change(fill_method=None)
        self.mom20 = self.close.pct_change(20, fill_method=None)
        self.mom60 = self.close.pct_change(60, fill_method=None)
        self.mom120 = self.close.pct_change(120, fill_method=None)
        self.vol20 = ret1.rolling(20, min_periods=20).std()
        self.vol60 = ret1.rolling(60, min_periods=60).std()
        self.vol120 = ret1.rolling(120, min_periods=120).std()
        self.ma20 = self.close.rolling(20, min_periods=20).mean()
        self.ma60 = self.close.rolling(60, min_periods=60).mean()
        self.ma120 = self.close.rolling(120, min_periods=120).mean()
        prior_high20 = self.close.shift(1).rolling(20, min_periods=20).max()
        self.breakout20 = self.close / prior_high20 - 1.0
        v5 = self.volume.rolling(5, min_periods=5).mean()
        v20 = self.volume.rolling(20, min_periods=20).mean()
        self.vol_ratio = v5 / v20
        self.bar_count = self.close_raw.notna().cumsum()

        self.has_bench = BENCHMARK_CODE in self.close.columns
        if self.has_bench:
            bc = self.close[BENCHMARK_CODE]
            self.bench_close = bc
            self.bench_ma20 = bc.rolling(20, min_periods=20).mean()
            self.bench_ma60 = bc.rolling(60, min_periods=60).mean()
            self.bench_ma120 = bc.rolling(120, min_periods=120).mean()
        else:
            self.bench_close = pd.Series(dtype=float)
            self.bench_ma20 = self.bench_ma60 = self.bench_ma120 = pd.Series(dtype=float)

    def date_index(self, date: str) -> Optional[int]:
        return self.date_to_i.get(date)

    def latest_index(self) -> int:
        return len(self.dates) - 1

    def close_at(self, i: int, code: str) -> float:
        if code not in self.close.columns:
            return 0.0
        try:
            v = self.close.iat[i, self.close.columns.get_loc(code)]
            return _safe_float(v, 0.0)
        except Exception:
            return 0.0


def _clean_num(series: pd.Series) -> pd.Series:
    out = pd.to_numeric(series, errors="coerce")
    return out.replace([np.inf, -np.inf], np.nan)


def select_candidates(ctx: MarketContext, strategy: Dict[str, Any], i: int) -> Tuple[pd.DataFrame, int, bool]:
    """在截至第 i 个交易日收盘时选股。返回 (候选表, 本日最多持仓数, 大盘是否正常)。"""
    codes = [c for c in ctx.codes if c in ctx.close.columns]
    if not codes:
        return pd.DataFrame(columns=["code", "score", "close"]), 0, True

    close_i = ctx.close.iloc[i].reindex(codes)
    raw_close_i = ctx.close_raw.iloc[i].reindex(codes)
    open_i = ctx.open.iloc[i].reindex(codes)
    vol_i = ctx.volume.iloc[i].reindex(codes)
    valid = (
        raw_close_i.notna()
        & (raw_close_i > 0)
        & open_i.notna()
        & (open_i > 0)
        & vol_i.notna()
        & (vol_i > 0)
        & close_i.notna()
        & (close_i > 0)
    )

    sid = strategy["id"]
    if sid == "short_momentum":
        mom = ctx.mom20.iloc[i].reindex(codes)
        ma = ctx.ma20.iloc[i].reindex(codes)
        score = _clean_num(mom)
        mask = valid & score.notna() & (score > 0) & ma.notna() & (close_i > ma)
        bench_ok = True
        if ctx.has_bench and pd.notna(ctx.bench_close.iloc[i]) and pd.notna(ctx.bench_ma20.iloc[i]):
            bench_ok = bool(ctx.bench_close.iloc[i] > ctx.bench_ma20.iloc[i])
    elif sid == "mid_multifactor":
        mom = _clean_num(ctx.mom60.iloc[i].reindex(codes))
        v60 = _clean_num(ctx.vol60.iloc[i].reindex(codes))
        brk = _clean_num(ctx.breakout20.iloc[i].reindex(codes))
        vr = _clean_num(ctx.vol_ratio.iloc[i].reindex(codes)).clip(lower=0, upper=10)
        ma = ctx.ma60.iloc[i].reindex(codes)
        bc = ctx.bar_count.iloc[i].reindex(codes)
        score = (
            mom.rank(pct=True) * 0.35
            + (-v60).rank(pct=True) * 0.25
            + brk.rank(pct=True) * 0.20
            + vr.rank(pct=True) * 0.20
        )
        mask = valid & score.notna() & (mom > 0) & ma.notna() & (close_i > ma) & (bc >= 121)
        bench_ok = True
        if ctx.has_bench and pd.notna(ctx.bench_close.iloc[i]) and pd.notna(ctx.bench_ma60.iloc[i]):
            bench_ok = bool(ctx.bench_close.iloc[i] > ctx.bench_ma60.iloc[i])
    else:
        v120 = _clean_num(ctx.vol120.iloc[i].reindex(codes))
        mom = _clean_num(ctx.mom120.iloc[i].reindex(codes))
        ma = ctx.ma120.iloc[i].reindex(codes)
        bc = ctx.bar_count.iloc[i].reindex(codes)
        stability = _clean_num(close_i / ma)
        score = (
            (-v120).rank(pct=True) * 0.45
            + mom.rank(pct=True) * 0.30
            + stability.rank(pct=True) * 0.25
        )
        mask = valid & score.notna() & (mom > 0) & ma.notna() & (close_i > ma) & (bc >= 130)
        bench_ok = True
        if ctx.has_bench and pd.notna(ctx.bench_close.iloc[i]) and pd.notna(ctx.bench_ma120.iloc[i]):
            bench_ok = bool(ctx.bench_close.iloc[i] > ctx.bench_ma120.iloc[i])

    slots = int(strategy["slots_normal"] if bench_ok else strategy["slots_weak"])
    df = pd.DataFrame({"code": codes, "score": score.values, "close": close_i.values})
    df = df[mask.values & df["score"].notna()].copy()
    df = df.sort_values(["score", "code"], ascending=[False, True])
    return df, slots, bench_ok


# ---------------------------------------------------------------------------
# 模拟成交与账户
# ---------------------------------------------------------------------------


def _mark_equity(ctx: MarketContext, account: Dict[str, Any], i: int) -> float:
    total = float(account.get("cash") or 0.0)
    for code, pos in (account.get("positions") or {}).items():
        px = ctx.close_at(i, code)
        if px <= 0:
            px = _safe_float(pos.get("cost_price"), 0.0)
        total += float(pos.get("shares") or 0) * px
    return total


def make_orders(
    ctx: MarketContext,
    account: Dict[str, Any],
    strategy: Dict[str, Any],
    i: int,
    universe: Dict[str, Dict[str, Any]],
    rebalance: bool,
) -> List[Dict[str, Any]]:
    """在 T 日收盘后生成 T+1 开盘要执行的模拟委托。"""
    date = ctx.dates[i]
    positions: Dict[str, Dict[str, Any]] = account.get("positions") or {}
    equity = _mark_equity(ctx, account, i)
    stop_ratio = float(strategy["stop_loss"])
    stops: Dict[str, str] = {}
    for code, pos in positions.items():
        px = ctx.close_at(i, code)
        cost = _safe_float(pos.get("cost_price"), 0.0)
        if px > 0 and cost > 0 and px <= cost * (1.0 - stop_ratio):
            stops[code] = f"止损：收盘 {px:.2f} 跌破成本 {cost:.2f} 的 -{stop_ratio * 100:.0f}%"

    orders: List[Dict[str, Any]] = []
    if not rebalance:
        for code, reason in stops.items():
            pos = positions[code]
            orders.append(
                {
                    "side": "SELL",
                    "code": code,
                    "name": pos.get("name") or universe.get(code, {}).get("name") or code,
                    "shares": int(pos.get("shares") or 0),
                    "reason": reason,
                    "signal_date": date,
                    "price_hint": _r(ctx.close_at(i, code), 2),
                    "est_amount": _r(float(pos.get("shares") or 0) * ctx.close_at(i, code), 2),
                }
            )
        return orders

    cand, slots, bench_ok = select_candidates(ctx, strategy, i)
    target_codes: List[Dict[str, Any]] = []
    score_map: Dict[str, Any] = {}
    if not cand.empty:
        for row in cand.to_dict("records"):
            code = str(row.get("code") or "")
            if code in stops:
                continue
            if code not in [x["code"] for x in target_codes]:
                target_codes.append({"code": code, "score": _r(row.get("score"), 4)})
            if len(target_codes) >= slots:
                break
    target_set = {x["code"] for x in target_codes}
    score_map = {x["code"]: x.get("score") for x in target_codes}

    for code, pos in positions.items():
        if code in stops:
            reason = stops[code]
        elif code not in target_set:
            reason = "定期调仓：不再满足策略条件" if cand is not None else "调出组合"
        else:
            continue
        orders.append(
            {
                "side": "SELL",
                "code": code,
                "name": pos.get("name") or universe.get(code, {}).get("name") or code,
                "shares": int(pos.get("shares") or 0),
                "reason": reason,
                "signal_date": date,
                "price_hint": _r(ctx.close_at(i, code), 2),
                "est_amount": _r(float(pos.get("shares") or 0) * ctx.close_at(i, code), 2),
            }
        )

    for item in target_codes:
        code = item["code"]
        if code in positions:
            continue
        meta = universe.get(code) or {}
        orders.append(
            {
                "side": "BUY",
                "code": code,
                "name": meta.get("name") or code,
                "amount": _r(equity * MAX_WEIGHT, 2),
                "reason": f"定期调仓买入（策略排名前 {slots}）",
                "signal_date": date,
                "score": score_map.get(code),
                "price_hint": _r(ctx.close_at(i, code), 2),
                "bench_ok": bench_ok,
            }
        )
    return orders


def execute_orders(
    ctx: MarketContext,
    account: Dict[str, Any],
    orders: List[Dict[str, Any]],
    i: int,
    universe: Dict[str, Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """在 T+1 开盘执行委托；返回本次成交记录（跳过/失败的订单不伪造成交）。"""
    if not orders:
        return []
    date = ctx.dates[i]
    row_open = ctx.open.iloc[i]
    row_vol = ctx.volume.iloc[i]
    row_prev = ctx.prev_close.iloc[i]
    traded: List[Dict[str, Any]] = []
    positions: Dict[str, Dict[str, Any]] = account.setdefault("positions", {})
    trades: List[Dict[str, Any]] = account.setdefault("trades", [])

    ordered = [o for o in orders if o.get("side") == "SELL"] + [o for o in orders if o.get("side") == "BUY"]
    for o in ordered:
        code = str(o.get("code") or "")
        if not code or code not in ctx.open.columns:
            continue
        side = str(o.get("side") or "").upper()
        try:
            opx = float(row_open.get(code))
            vol = float(row_vol.get(code))
            pclose = float(row_prev.get(code))
        except Exception:
            continue
        if not (opx > 0) or not (vol > 0) or math.isnan(opx) or math.isnan(vol):
            continue
        limit = _limit_pct(code) / 100.0
        name = o.get("name") or universe.get(code, {}).get("name") or code

        if side == "SELL":
            pos = positions.get(code)
            if not pos:
                continue
            shares = int(pos.get("shares") or 0)
            if shares <= 0:
                continue
            # 跌停封死卖不出（除非开盘价不在跌停附近）
            if not math.isnan(pclose) and pclose > 0 and opx <= pclose * (1.0 - limit + 0.002):
                continue
            px = opx * (1.0 - SLIPPAGE)
            gross = shares * px
            fee = max(gross * COMMISSION, MIN_COMMISSION) + gross * STAMP_DUTY + gross * TRANSFER_FEE
            net = gross - fee
            cost_basis = shares * _safe_float(pos.get("cost_price"), 0.0)
            pnl = net - cost_basis
            pnl_pct = (pnl / cost_basis * 100.0) if cost_basis > 0 else 0.0
            account["cash"] = _safe_float(account.get("cash"), 0.0) + net
            entry_date = str(pos.get("entry_date") or "")
            hold_days = max(0, i - ctx.date_to_i.get(entry_date, i)) if entry_date else None
            trade = {
                "date": date,
                "side": "SELL",
                "code": code,
                "name": name,
                "price": _r(px, 3),
                "shares": shares,
                "amount": _r(gross, 2),
                "fee": _r(fee, 2),
                "pnl": _r(pnl, 2),
                "pnl_pct": _r(pnl_pct, 2),
                "hold_days": hold_days,
                "reason": o.get("reason") or "调出",
                "signal_date": o.get("signal_date") or "",
            }
            traded.append(trade)
            trades.append(trade)
            del positions[code]
        else:
            # 涨停封死买不到
            if not math.isnan(pclose) and pclose > 0 and opx >= pclose * (1.0 + limit - 0.002):
                continue
            px = opx * (1.0 + SLIPPAGE)
            budget = min(_safe_float(o.get("amount"), 0.0), _safe_float(account.get("cash"), 0.0))
            if budget < px * 100:
                continue
            shares = int(budget // (px * 100)) * 100
            if shares <= 0:
                continue
            while shares > 0:
                gross = shares * px
                fee = max(gross * COMMISSION, MIN_COMMISSION) + gross * TRANSFER_FEE
                total = gross + fee
                if total <= _safe_float(account.get("cash"), 0.0) + 1e-6:
                    break
                shares -= 100
            if shares <= 0:
                continue
            gross = shares * px
            fee = max(gross * COMMISSION, MIN_COMMISSION) + gross * TRANSFER_FEE
            total = gross + fee
            account["cash"] = _safe_float(account.get("cash"), 0.0) - total
            positions[code] = {
                "code": code,
                "name": name,
                "shares": int(shares),
                "cost_price": round(total / shares, 4),
                "entry_date": date,
            }
            trade = {
                "date": date,
                "side": "BUY",
                "code": code,
                "name": name,
                "price": _r(px, 3),
                "shares": int(shares),
                "amount": _r(gross, 2),
                "fee": _r(fee, 2),
                "pnl": None,
                "pnl_pct": None,
                "hold_days": None,
                "reason": o.get("reason") or "调仓买入",
                "signal_date": o.get("signal_date") or "",
            }
            traded.append(trade)
            trades.append(trade)
    return traded


# ---------------------------------------------------------------------------
# 历史回测
# ---------------------------------------------------------------------------


def _equity_stats(equity_values: List[float], initial: float = INITIAL_CAPITAL) -> Dict[str, Any]:
    if not equity_values:
        return {}
    eq = pd.Series([float(x) for x in equity_values], dtype=float)
    total_ret = (eq.iloc[-1] / initial - 1.0) * 100.0
    n_steps = max(len(eq) - 1, 1)
    ann = ((eq.iloc[-1] / initial) ** (TRADING_DAYS / n_steps) - 1.0) * 100.0 if eq.iloc[-1] > 0 else -100.0
    daily = eq.pct_change().dropna()
    vol = float(daily.std(ddof=1) * math.sqrt(TRADING_DAYS) * 100.0) if len(daily) > 1 else 0.0
    sharpe = ((ann / 100.0 - RISK_FREE) / (vol / 100.0)) if vol > 1e-9 else None
    peak = eq.cummax()
    dd = eq / peak - 1.0
    max_dd = float(dd.min() * 100.0)
    return {
        "total_ret": round(total_ret, 2),
        "ann_ret": round(ann, 2),
        "max_dd": round(max_dd, 2),
        "vol": round(vol, 2),
        "sharpe": round(sharpe, 2) if sharpe is not None else None,
        "final_equity": round(float(eq.iloc[-1]), 2),
        "days": int(len(eq)),
    }


def _trade_stats(trades: List[Dict[str, Any]]) -> Dict[str, Any]:
    sells = [t for t in trades if t.get("side") == "SELL" and t.get("pnl") is not None]
    if not sells:
        return {"trades": 0, "win_rate": None, "avg_pnl_pct": None, "profit_factor": None, "avg_hold": None}
    pnls = [float(t.get("pnl") or 0.0) for t in sells]
    pcts = [float(t.get("pnl_pct") or 0.0) for t in sells]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p < 0]
    pf = (sum(wins) / abs(sum(losses))) if losses else None
    holds = [float(t["hold_days"]) for t in sells if t.get("hold_days") is not None]
    return {
        "trades": len(sells),
        "win_rate": round(len(wins) / len(sells) * 100.0, 1),
        "avg_pnl_pct": round(sum(pcts) / len(pcts), 2),
        "profit_factor": round(pf, 2) if pf is not None else None,
        "avg_hold": round(sum(holds) / len(holds), 1) if holds else None,
    }


def _monthly_returns(equity_history: List[Dict[str, Any]], initial: float = INITIAL_CAPITAL) -> List[Dict[str, Any]]:
    if not equity_history:
        return []
    df = pd.DataFrame(equity_history)
    if "date" not in df.columns or "equity" not in df.columns:
        return []
    df["month"] = df["date"].astype(str).str.slice(0, 7)
    month_end = df.groupby("month", sort=True)["equity"].last()
    out: List[Dict[str, Any]] = []
    prev = initial
    for m, val in month_end.items():
        ret = (float(val) / prev - 1.0) * 100.0 if prev > 0 else 0.0
        out.append({"month": str(m), "ret": round(ret, 2)})
        prev = float(val)
    return out


def _benchmark_curve(ctx: MarketContext, start_i: int, end_i: int) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    if not ctx.has_bench:
        return [], {}
    base = None
    curve: List[Dict[str, Any]] = []
    eq_values: List[float] = []
    for i in range(start_i, end_i + 1):
        px = ctx.close_at(i, BENCHMARK_CODE)
        if px <= 0:
            continue
        if base is None:
            base = px
        nav = px / base
        curve.append({"date": ctx.dates[i], "nav": round(nav, 4)})
        eq_values.append(nav * INITIAL_CAPITAL)
    stats = _equity_stats(eq_values, INITIAL_CAPITAL) if eq_values else {}
    return curve, stats


def simulate_history(ctx: MarketContext, strategy: Dict[str, Any], start_date: str = HISTORY_START) -> Dict[str, Any]:
    start_i = None
    for i, d in enumerate(ctx.dates):
        if d >= start_date:
            start_i = i
            break
    if start_i is None:
        raise RuntimeError(f"no trading date >= {start_date}")
    last_i = len(ctx.dates) - 1
    account: Dict[str, Any] = {"cash": INITIAL_CAPITAL, "positions": {}, "trades": [], "pending_orders": []}
    equity_history: List[Dict[str, Any]] = []
    idxs = list(range(start_i, last_i + 1))
    for j, i in enumerate(idxs):
        if j > 0 and account["pending_orders"]:
            execute_orders(ctx, account, account["pending_orders"], i, ctx.universe)
            account["pending_orders"] = []
        equity = _mark_equity(ctx, account, i)
        equity_history.append(
            {
                "date": ctx.dates[i],
                "equity": round(equity, 2),
                "cash": round(_safe_float(account.get("cash")), 2),
                "positions": len(account.get("positions") or {}),
            }
        )
        if j == len(idxs) - 1:
            break
        rebalance = j % int(strategy["rebalance_days"]) == 0
        account["pending_orders"] = make_orders(ctx, account, strategy, i, ctx.universe, rebalance)

    eq_values = [p["equity"] for p in equity_history]
    stats = _equity_stats(eq_values, INITIAL_CAPITAL)
    stats.update(_trade_stats(account["trades"]))
    stats["trade_records"] = len(account["trades"])
    nav_curve = [{"date": p["date"], "nav": round(p["equity"] / INITIAL_CAPITAL, 4)} for p in equity_history]
    recent = account["trades"][-16:][::-1]
    return {
        "metrics": stats,
        "equity": nav_curve,
        "monthly": _monthly_returns(equity_history),
        "recent_trades": recent,
        "trade_count": len(account["trades"]),
        "equity_history": equity_history,
    }


# ---------------------------------------------------------------------------
# 前向模拟盘状态
# ---------------------------------------------------------------------------


def _new_live_strategy() -> Dict[str, Any]:
    return {
        "cash": INITIAL_CAPITAL,
        "positions": {},
        "pending_orders": [],
        "trades": [],
        "equity_history": [],
    }


def _state_path(root: Path) -> Path:
    return Path(root) / STATE_PATH


def _snapshot_path(root: Path) -> Path:
    return Path(root) / SNAPSHOT_PATH


def update_live_state(
    ctx: MarketContext,
    state: Dict[str, Any],
    latest_i: int,
) -> Dict[str, Any]:
    """从上次更新的下一个交易日开始逐日推进模拟盘；没有新交易日时保持不变。"""
    latest_date = ctx.dates[latest_i]
    if not state or not isinstance(state.get("strategies"), dict) or not state.get("strategies"):
        state = {
            "version": 1,
            "created_date": latest_date,
            "last_update_date": latest_date,
            "strategies": {},
        }
        for st in STRATEGIES:
            acc = _new_live_strategy()
            acc["equity_history"] = [
                {"date": latest_date, "equity": INITIAL_CAPITAL, "cash": INITIAL_CAPITAL, "positions": 0}
            ]
            acc["pending_orders"] = make_orders(ctx, acc, st, latest_i, ctx.universe, rebalance=True)
            state["strategies"][st["id"]] = acc
        return state

    last_date = str(state.get("last_update_date") or "")
    created_date = str(state.get("created_date") or last_date)
    last_i = ctx.date_to_i.get(last_date)
    created_i = ctx.date_to_i.get(created_date)
    if created_i is None:
        created_i = latest_i
        state["created_date"] = latest_date
    if last_i is None or last_i >= latest_i:
        # 若首次记录日期不在行情中，补一次初始信号
        if last_i is None and not any((state.get("strategies", {}).get(s["id"], {}).get("pending_orders")) for s in STRATEGIES):
            for st in STRATEGIES:
                acc = state["strategies"].setdefault(st["id"], _new_live_strategy())
                if not acc.get("equity_history"):
                    acc["equity_history"] = [
                        {"date": latest_date, "equity": INITIAL_CAPITAL, "cash": INITIAL_CAPITAL, "positions": 0}
                    ]
                acc["pending_orders"] = make_orders(ctx, acc, st, latest_i, ctx.universe, rebalance=True)
            state["last_update_date"] = latest_date
            state["created_date"] = latest_date
        return state

    for st in STRATEGIES:
        acc = state["strategies"].setdefault(st["id"], _new_live_strategy())
        for i in range(last_i + 1, latest_i + 1):
            date = ctx.dates[i]
            if acc.get("pending_orders"):
                execute_orders(ctx, acc, acc["pending_orders"], i, ctx.universe)
                acc["pending_orders"] = []
            eq = _mark_equity(ctx, acc, i)
            acc.setdefault("equity_history", []).append(
                {
                    "date": date,
                    "equity": round(eq, 2),
                    "cash": round(_safe_float(acc.get("cash")), 2),
                    "positions": len(acc.get("positions") or {}),
                }
            )
            j = i - created_i
            rebalance = j % int(st["rebalance_days"]) == 0
            acc["pending_orders"] = make_orders(ctx, acc, st, i, ctx.universe, rebalance)
    state["last_update_date"] = latest_date
    return state


def _live_view(ctx: MarketContext, st: Dict[str, Any], acc: Dict[str, Any], latest_i: int, universe: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    eq = _mark_equity(ctx, acc, latest_i)
    cash = _safe_float(acc.get("cash"), 0.0)
    positions_view: List[Dict[str, Any]] = []
    for code, pos in (acc.get("positions") or {}).items():
        px = ctx.close_at(latest_i, code) or _safe_float(pos.get("cost_price"), 0.0)
        shares = int(pos.get("shares") or 0)
        cost = _safe_float(pos.get("cost_price"), 0.0)
        mv = shares * px
        pnl_pct = ((px / cost - 1.0) * 100.0) if cost > 0 else 0.0
        positions_view.append(
            {
                "code": code,
                "name": pos.get("name") or universe.get(code, {}).get("name") or code,
                "shares": shares,
                "cost_price": _r(cost, 2),
                "price": _r(px, 2),
                "market_value": _r(mv, 2),
                "pnl_pct": _r(pnl_pct, 2),
                "weight": _r((mv / eq * 100.0) if eq > 0 else 0.0, 1),
                "entry_date": pos.get("entry_date") or "",
                "hold_days": (latest_i - ctx.date_to_i.get(str(pos.get("entry_date") or ""), latest_i))
                if pos.get("entry_date") else None,
            }
        )
    positions_view.sort(key=lambda x: -(x.get("market_value") or 0))
    pending = []
    for o in acc.get("pending_orders") or []:
        item = dict(o)
        code = str(item.get("code") or "")
        if item.get("side") == "BUY" and not item.get("est_amount"):
            item["est_amount"] = item.get("amount")
        if item.get("side") == "SELL" and not item.get("est_amount"):
            item["est_amount"] = _r(float(item.get("shares") or 0) * ctx.close_at(latest_i, code), 2)
        if not item.get("price_hint"):
            item["price_hint"] = _r(ctx.close_at(latest_i, code), 2)
        pending.append(item)
    hist = acc.get("equity_history") or []
    stats = _equity_stats([p.get("equity") for p in hist], INITIAL_CAPITAL) if hist else {}
    stats.update(_trade_stats(acc.get("trades") or []))
    stats["total_ret"] = stats.get("total_ret", 0.0)
    return {
        "cash": round(cash, 2),
        "equity": round(eq, 2),
        "initial_capital": INITIAL_CAPITAL,
        "total_ret": round((eq / INITIAL_CAPITAL - 1.0) * 100.0, 2),
        "max_dd": stats.get("max_dd", 0.0),
        "positions": positions_view,
        "pending_orders": pending,
        "trades_recent": (acc.get("trades") or [])[-16:][::-1],
        "trade_count": len(acc.get("trades") or []),
        "equity_history": hist[-120:],
        "created_date": str(acc.get("created_date") or ""),
    }


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------


def _load_snapshot_degraded(root: Path, reason: str) -> Dict[str, Any]:
    snap = _load_json(_snapshot_path(root))
    if isinstance(snap, dict) and snap.get("ok"):
        out = dict(snap)
        out["degraded"] = True
        out["degraded_reason"] = reason
        return out
    return {"ok": False, "reason": reason, "degraded": True}


def build_paper_report(root: Optional[Path] = None, refresh: bool = False) -> Dict[str, Any]:
    """构建量化模拟盘完整报告。refresh=False 不联网，缓存缺失时退回仓库快照。"""
    root = Path(root) if root else DEFAULT_ROOT
    try:
        if not refresh:
            kpath = _cache_dir(root) / "kline.pkl"
            if not kpath.exists():
                return _load_snapshot_degraded(root, "本地行情缓存不存在")
        data, meta = ensure_price_cache(root, refresh=refresh)
        universe = load_universe(root)
        if not universe:
            raise RuntimeError("A 股池为空")
        ctx = MarketContext(data, universe, meta)
        latest_i = ctx.latest_index()
        latest_date = ctx.dates[latest_i]
        start_i = next((i for i, d in enumerate(ctx.dates) if d >= HISTORY_START), latest_i)

        bench_curve, bench_stats = _benchmark_curve(ctx, start_i, latest_i)
        bench_stats["code"] = BENCHMARK_CODE
        bench_stats["name"] = BENCHMARK_NAME

        hist_results: Dict[str, Any] = {}
        for st in STRATEGIES:
            hist_results[st["id"]] = simulate_history(ctx, st)

        state_path = _state_path(root)
        state = _load_json(state_path, {}) or {}
        state_before = json.dumps(state, ensure_ascii=False, sort_keys=True) if state else ""
        state = update_live_state(ctx, state, latest_i)
        state_after = json.dumps(state, ensure_ascii=False, sort_keys=True)
        if state_after != state_before:
            _atomic_write_json(state_path, state)

        strategies_out: List[Dict[str, Any]] = []
        for st in STRATEGIES:
            sid = st["id"]
            hr = hist_results[sid]
            acc = (state.get("strategies") or {}).get(sid) or _new_live_strategy()
            live = _live_view(ctx, st, acc, latest_i, universe)
            strategies_out.append(
                {
                    "id": sid,
                    "name": st["name"],
                    "tag": st["tag"],
                    "horizon": st["horizon"],
                    "color": st["color"],
                    "rule": st["rule"],
                    "regime_rule": st["regime_rule"],
                    "stop_rule": st["stop_rule"],
                    "rebalance_days": st["rebalance_days"],
                    "stop_loss": st["stop_loss"],
                    "top_n": st["slots_normal"],
                    "history": {
                        "metrics": hr["metrics"],
                        "equity": hr["equity"],
                        "monthly": hr["monthly"],
                        "recent_trades": hr["recent_trades"],
                        "trade_count": hr["trade_count"],
                    },
                    "live": live,
                }
            )

        total_live = sum(float(s["live"]["equity"]) for s in strategies_out)
        rep: Dict[str, Any] = {
            "ok": True,
            "degraded": False,
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "asof": latest_date,
            "history_start": ctx.dates[start_i],
            "window": {
                "start": ctx.dates[start_i],
                "end": latest_date,
                "trading_days": int(latest_i - start_i + 1),
            },
            "universe": {
                "total": len(universe),
                "used": len(ctx.codes),
                "st_excluded": True,
                "source": "docs/manifest.json A股池",
            },
            "benchmark": {
                "code": BENCHMARK_CODE,
                "name": BENCHMARK_NAME,
                "close": _r(ctx.close_at(latest_i, BENCHMARK_CODE), 2),
                "metrics": bench_stats,
                "curve": bench_curve,
            },
            "data": {
                "source": "腾讯证券前复权日线",
                "updated_at": (meta or {}).get("updated_at"),
                "end": (meta or {}).get("end") or latest_date,
                "codes": (meta or {}).get("codes") or len(data),
            },
            "live_summary": {
                "initial_total": round(INITIAL_CAPITAL * len(STRATEGIES), 2),
                "equity": round(total_live, 2),
                "total_ret": round((total_live / (INITIAL_CAPITAL * len(STRATEGIES)) - 1.0) * 100.0, 2),
                "created_date": state.get("created_date"),
                "last_update_date": state.get("last_update_date"),
                "pending_orders": sum(len(s["live"].get("pending_orders") or []) for s in strategies_out),
            },
            "strategies": strategies_out,
            "assumptions": list(ASSUMPTIONS),
        }
        return rep
    except Exception as exc:
        return _load_snapshot_degraded(root, f"{type(exc).__name__}: {exc}")


def paper_manifest_summary(rep: Dict[str, Any]) -> Dict[str, Any]:
    if not rep or not rep.get("ok"):
        return {"ok": False, "reason": (rep or {}).get("reason"), "degraded": True}
    return {
        "ok": True,
        "degraded": bool(rep.get("degraded")),
        "asof": rep.get("asof"),
        "generated_at": rep.get("generated_at"),
        "window": rep.get("window") or {},
        "live_summary": rep.get("live_summary") or {},
        "benchmark": {
            "code": (rep.get("benchmark") or {}).get("code"),
            "name": (rep.get("benchmark") or {}).get("name"),
            "metrics": (rep.get("benchmark") or {}).get("metrics") or {},
        },
        "strategies": [
            {
                "id": s.get("id"),
                "name": s.get("name"),
                "tag": s.get("tag"),
                "history": s.get("history", {}).get("metrics") or {},
                "live": {
                    "equity": (s.get("live") or {}).get("equity"),
                    "total_ret": (s.get("live") or {}).get("total_ret"),
                    "positions": len((s.get("live") or {}).get("positions") or []),
                    "pending_orders": len((s.get("live") or {}).get("pending_orders") or []),
                },
            }
            for s in (rep.get("strategies") or [])
        ],
    }


def write_paper_snapshot(report: Dict[str, Any], root: Optional[Path] = None) -> bool:
    root = Path(root) if root else DEFAULT_ROOT
    if not report or not report.get("ok") or report.get("degraded"):
        return False
    # 去掉可能让快照膨胀的重复字段（保留页面所需全部内容）
    return _atomic_write_json(_snapshot_path(root), report)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="AlphaScope 量化模拟盘")
    parser.add_argument("--refresh", action="store_true", help="重新抓取全池前复权日线")
    parser.add_argument("--snapshot", action="store_true", help="写入 stock_research/data/paper_snapshot.json")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    rep = build_paper_report(DEFAULT_ROOT, refresh=args.refresh)
    if args.snapshot and rep.get("ok"):
        write_paper_snapshot(rep, DEFAULT_ROOT)
    if not args.quiet:
        if rep.get("ok"):
            print(f"[paper] asof={rep.get('asof')} degraded={rep.get('degraded')}")
            for s in rep.get("strategies") or []:
                m = (s.get("history") or {}).get("metrics") or {}
                lv = s.get("live") or {}
                print(
                    f"  {s['name']}: 历史 {m.get('total_ret')}% / 年化 {m.get('ann_ret')}% / 回撤 {m.get('max_dd')}% / "
                    f"胜率 {m.get('win_rate')}% / 交易 {m.get('trades')}；模拟盘 {lv.get('equity')} 元，待执行 {len(lv.get('pending_orders') or [])} 单"
                )
        else:
            print("[paper] failed:", rep.get("reason"))