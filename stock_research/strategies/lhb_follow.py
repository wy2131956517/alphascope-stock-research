"""龙虎榜跟单模拟（lhb_follow.py）。

核心目标不是把榜单罗列给用户，而是回答三个问题：
1. 无脑跟着龙虎榜买，到底赚不赚钱？（用真实日线开盘/收盘价模拟可执行成交）
2. 哪些席位历史上真有选股能力、哪些是反向指标？（营业部战绩榜 + 席位上榜后收益）
3. 真人跟单应该怎么操作：T 日盘后出榜 → T+1 开盘观察跳空 → 买入 → T+2 收盘卖出，
   并用 100 万模拟账户把这条规则在近一年历史上逐日走一遍，给出净值、胜率变化和回撤。

数据来源（AKShare，东方财富公开数据）：
- stock_lhb_detail_em        区间龙虎榜明细（近一年，每日增量）
- stock_lhb_yybph_em         营业部上榜后 1/2/3/5/10 日战绩（近一年/六月/三月/一月）
- stock_lhb_hyyyb_em         每日活跃营业部及其买入股票（用于还原“某席位当天买了哪些票”）
- stock_lhb_stock_detail_em  个股龙虎榜买卖席位明细（只抓最新交易日，带永久缓存）
- stock_zh_a_hist_tx         腾讯不复权日线（用于 T+1 开盘价 / T+2 收盘价，缓存到 .cache/lhb/kline.pkl）

局限（页面必须诚实展示）：
- 席位是用“近一年战绩”筛出来的，存在后视镜/幸存者偏差；实盘只能用当时可见的榜单。
- 回测按 T+1 开盘价、T+2 收盘价成交，未考虑滑点、涨跌停封单买不到、停牌、除权除息；
  成本按双边合计 0.14% 估算。
- 所有结果只是历史统计，不构成投资建议。
"""

from __future__ import annotations

import json
import math
import pickle
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import numpy as np
import pandas as pd

DEFAULT_ROOT = Path(__file__).resolve().parents[2]
CACHE_SUBDIR = Path(".cache") / "lhb"

PERIODS = ["近一年", "近六月", "近三月", "近一月"]
ELITE_MIN_BUYS = 30
ELITE_MIN_MEAN5 = 3.0
TOP_MIN_MEAN5 = 0.0
MAX_GAP_PCT = 5.0
COST_ROUND_TRIP = 0.0014
HALF_COST = COST_ROUND_TRIP / 2
INITIAL_CAPITAL = 1_000_000.0
MAX_POSITIONS = 5
POSITION_FRAC = 0.20
MAX_SEATS_TABLE = 24
MAX_AVOID_TABLE = 8
LHB_LOOKBACK_DAYS = 365

DETAIL_COLUMNS = [
    "code", "name", "date", "reason", "close", "pct_chg", "net_buy", "buy_amt",
    "sell_amt", "lhb_amt", "market_amt", "net_ratio", "amt_ratio", "turnover",
    "float_mv", "r1", "r2", "r5", "r10", "read",
]


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------

def norm_seat(name: Any) -> str:
    """营业部简称归一：营业部战绩榜用简称，活跃营业部用工商全称，去掉公司后缀后可对齐。"""
    s = str(name or "").strip()
    s = re.sub(r"（.*?）|\(.*?\)", "", s) if False else s
    return re.sub(r"(股份有限公司|有限责任公司|有限公司)", "", s).strip()


def classify_seat(name: Any) -> str:
    s = str(name or "")
    if "机构专用" in s:
        return "机构"
    if "股通专用" in s:
        return "北向"
    if "拉萨" in s:
        return "拉萨系"
    if "东方财富证券" in s:
        return "东财系"
    if any(k in s for k in ("高盛", "摩根", "瑞银", "花旗", "汇丰", "巴克莱", "野村", "法巴", "星展")):
        return "外资券商"
    return "游资/营业部"


def classify_reason(reason: Any) -> str:
    s = str(reason or "")
    if "连续" in s and ("涨幅" in s or "上涨" in s):
        return "连续涨幅"
    if "跌幅" in s or "下跌" in s:
        return "跌幅榜"
    if "换手" in s:
        return "换手率榜"
    if "振幅" in s:
        return "振幅榜"
    if "涨幅" in s or "涨停" in s:
        return "单日涨幅榜"
    return "其他"


def is_a_share(code: Any) -> bool:
    c = str(code or "").zfill(6)
    if not c.isdigit():
        return False
    if c.startswith(("11", "12", "13", "90")):
        return False
    return c.startswith(("00", "30", "60", "68", "8", "4", "92"))


def is_st_name(name: Any) -> bool:
    return "ST" in str(name or "").upper()


def limit_pct_for(code: str, name: str = "") -> float:
    from ..utils.symbols import limit_pct

    return float(limit_pct(code, name))


def _f(v: Any, default: float = float("nan")) -> float:
    if v is None:
        return default
    if isinstance(v, (int, float, np.integer, np.floating)):
        try:
            f = float(v)
            return default if math.isnan(f) else f
        except Exception:
            return default
    s = str(v).strip().replace(",", "").replace("%", "")
    if s in ("", "-", "--", "nan", "None", "null"):
        return default
    try:
        return float(s)
    except Exception:
        return default


def _int(v: Any, default: int = 0) -> int:
    f = _f(v, float(default))
    return int(f) if not math.isnan(f) else default


def _r(v: Any, nd: int = 2) -> Optional[float]:
    if v is None:
        return None
    try:
        x = float(v)
    except Exception:
        return None
    if math.isnan(x) or math.isinf(x):
        return None
    return round(x, nd)


def _parse_date(v: Any) -> str:
    """把 上榜日 / 日期 统一为 YYYY-MM-DD；兼容 pandas 保存的 epoch 毫秒与字符串。"""
    if v is None:
        return ""
    if isinstance(v, (int, float, np.integer, np.floating)):
        try:
            x = float(v)
            if x > 1e11:  # 毫秒
                return datetime.fromtimestamp(x / 1000.0).strftime("%Y-%m-%d")
            if x > 1e8:  # 秒
                return datetime.fromtimestamp(x).strftime("%Y-%m-%d")
            s = str(int(x))
            if len(s) == 8:
                return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
        except Exception:
            return str(v)[:10]
    s = str(v).strip()
    if not s:
        return ""
    if s.isdigit() and len(s) == 8:
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
    try:
        return pd.to_datetime(s).strftime("%Y-%m-%d")
    except Exception:
        return s[:10]


def _load_json(path: Path) -> Any:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    return None


def _save_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def _parse_dt(v: Any) -> Optional[datetime]:
    try:
        return datetime.fromisoformat(str(v))
    except Exception:
        return None


def _ak():
    import akshare as ak  # 延迟导入，页面构建不需要每次都加载
    return ak


def _quiet_call(fn, **kwargs):
    import contextlib
    import io
    with contextlib.redirect_stderr(io.StringIO()):
        return fn(**kwargs)


# ---------------------------------------------------------------------------
# 缓存：龙虎榜明细、席位战绩、活跃营业部、最新席位、日线
# ---------------------------------------------------------------------------

def _cache_dir(root: Path) -> Path:
    d = Path(root) / CACHE_SUBDIR
    d.mkdir(parents=True, exist_ok=True)
    return d


def _canonical_detail_record(r: Dict[str, Any]) -> Dict[str, Any]:
    date = _parse_date(r.get("date") if r.get("date") is not None else r.get("上榜日"))
    code = str(r.get("code") if r.get("code") is not None else r.get("代码") or "").strip().zfill(6)
    return {
        "code": code,
        "name": str(r.get("name") if r.get("name") is not None else r.get("名称") or "").strip(),
        "date": date,
        "reason": str(r.get("reason") if r.get("reason") is not None else r.get("上榜原因") or "").strip(),
        "close": _f(r.get("close", r.get("收盘价"))),
        "pct_chg": _f(r.get("pct_chg", r.get("涨跌幅"))),
        "net_buy": _f(r.get("net_buy", r.get("龙虎榜净买额"))),
        "buy_amt": _f(r.get("buy_amt", r.get("龙虎榜买入额"))),
        "sell_amt": _f(r.get("sell_amt", r.get("龙虎榜卖出额"))),
        "lhb_amt": _f(r.get("lhb_amt", r.get("龙虎榜成交额"))),
        "market_amt": _f(r.get("market_amt", r.get("市场总成交额"))),
        "net_ratio": _f(r.get("net_ratio", r.get("净买额占总成交比"))),
        "amt_ratio": _f(r.get("amt_ratio", r.get("成交额占总成交比"))),
        "turnover": _f(r.get("turnover", r.get("换手率"))),
        "float_mv": _f(r.get("float_mv", r.get("流通市值"))),
        "r1": _f(r.get("r1", r.get("上榜后1日"))),
        "r2": _f(r.get("r2", r.get("上榜后2日"))),
        "r5": _f(r.get("r5", r.get("上榜后5日"))),
        "r10": _f(r.get("r10", r.get("上榜后10日"))),
        "read": str(r.get("read") if r.get("read") is not None else r.get("解读") or "").strip(),
    }


def _clean_detail_df(records: Iterable[Dict[str, Any]]) -> pd.DataFrame:
    rows = [_canonical_detail_record(r) for r in records]
    df = pd.DataFrame(rows)
    if df.empty:
        return pd.DataFrame(columns=DETAIL_COLUMNS)
    # 同一股票同一天可能因多个上榜原因出现多行：优先保留“非连续三个交易日”的日度原因，再取净买额最大的
    df["_cont"] = df["reason"].str.contains("连续", na=False)
    df = df.sort_values(["date", "code", "_cont", "net_buy"], ascending=[True, True, True, False])
    df = df.drop_duplicates(["date", "code"]).drop(columns=["_cont"]).reset_index(drop=True)
    return df


def _derive_events(df: pd.DataFrame) -> pd.DataFrame:
    """在明细基础上补充 A 股过滤、原因分类、阈值等派生字段。"""
    if df.empty:
        return df
    out = df.copy()
    out["code"] = out["code"].astype(str).str.zfill(6)
    out = out[out["code"].map(is_a_share)].copy()
    for c in ("close", "pct_chg", "net_buy", "net_ratio", "turnover", "float_mv", "r1", "r2", "r5", "r10"):
        out[c] = pd.to_numeric(out[c], errors="coerce")
    out["net_yi"] = out["net_buy"] / 1e8
    out["cat"] = out["reason"].map(classify_reason)
    out["is_st"] = out["name"].map(is_st_name)
    out["limit"] = out["code"].map(limit_pct_for).astype(float)
    out["date"] = out["date"].astype(str).str[:10]
    out = out.sort_values("date").reset_index(drop=True)
    return out


def ensure_detail(root: Path, refresh: bool = False) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """获取近一年龙虎榜明细（带增量缓存）。返回 (事件DataFrame, 缓存元信息)。"""
    cdir = _cache_dir(root)
    path = cdir / "detail.json"
    now = datetime.now()
    today_s = now.strftime("%Y-%m-%d")
    cached = _load_json(path)
    meta: Dict[str, Any] = {"source": "东方财富 stock_lhb_detail_em", "stale": False, "fetched": False}

    records: List[Dict[str, Any]] = []
    last_date = ""
    if cached and isinstance(cached.get("records"), list):
        records = cached["records"]
        dates = [str(r.get("date") or "")[:10] for r in records if r.get("date")]
        last_date = max(dates) if dates else ""
        gen = _parse_dt(cached.get("generated"))
        if not refresh:
            if last_date >= today_s:
                meta["stale"] = False
            elif gen and gen.date() == now.date() and (now - gen).total_seconds() < 1800:
                meta["stale"] = False
            else:
                meta["stale"] = True
        else:
            meta["stale"] = True
    else:
        meta["stale"] = True

    if meta["stale"]:
        start_d = (now - timedelta(days=LHB_LOOKBACK_DAYS)).strftime("%Y%m%d")
        if last_date:
            start_d = last_date.replace("-", "")
        end_d = now.strftime("%Y%m%d")
        try:
            ak = _ak()
            df_new = _quiet_call(ak.stock_lhb_detail_em, start_date=start_d, end_date=end_d)
            if df_new is not None and not df_new.empty:
                new_recs = [_canonical_detail_record(r) for r in df_new.to_dict("records")]
                merged = { (r["date"], r["code"], r["reason"]): r for r in records }
                for r in new_recs:
                    merged[(r["date"], r["code"], r["reason"])] = r
                records = list(merged.values())
                _save_json(path, {"generated": now.isoformat(), "records": records})
                meta["fetched"] = True
                meta["stale"] = False
            elif cached:
                # 盘前/周末没有新数据：刷新检查时间，避免每 10 分钟同步都再打一次接口
                _save_json(path, {"generated": now.isoformat(), "records": records})
                meta["stale"] = False
        except Exception as exc:
            meta["error"] = f"{type(exc).__name__}: {exc}"
            if not cached:
                raise
            meta["stale"] = False  # 用旧缓存降级，但页面注明数据更新时间
            meta["used_old_cache"] = True

    df = _clean_detail_df(records)
    meta["records"] = int(len(df))
    meta["latest_date"] = str(df["date"].max()) if not df.empty else ""
    meta["generated"] = cached.get("generated") if cached else (now.isoformat() if meta["fetched"] else "")
    return df, meta


def _canonical_yybph_row(r: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {"seat_name": str(r.get("营业部名称") or r.get("seat_name") or "").strip()}
    for k, v in r.items():
        m = re.match(r"上榜后(\d+)天-(买入次数|平均涨幅|上涨概率)$", str(k))
        if m:
            n = int(m.group(1)); kind = m.group(2)
            key = { "买入次数": f"n{n}", "平均涨幅": f"mean{n}", "上涨概率": f"win{n}" }[kind]
            out[key] = _f(v)
    for f in ("n1", "n2", "n3", "n5", "n10"):
        out[f] = _int(out.get(f, 0))
    for f in ("mean1", "mean2", "mean3", "mean5", "mean10", "win1", "win2", "win3", "win5", "win10"):
        out[f] = _f(out.get(f, float("nan")))
    return out


def ensure_yybph(root: Path, refresh: bool = False) -> Tuple[Dict[str, pd.DataFrame], Dict[str, Any]]:
    """获取营业部战绩榜（4 个周期）。"""
    cdir = _cache_dir(root)
    path = cdir / "yybph.json"
    now = datetime.now()
    cached = _load_json(path)
    meta: Dict[str, Any] = {"source": "东方财富 stock_lhb_yybph_em", "fetched": False}
    need = refresh
    if not cached or not cached.get("periods"):
        need = True
    else:
        gen = _parse_dt(cached.get("generated"))
        if not gen or (now - gen).total_seconds() > 20 * 3600:
            need = True
    periods: Dict[str, List[Dict[str, Any]]] = dict(cached.get("periods", {})) if cached else {}
    if need:
        try:
            ak = _ak()
            for p in PERIODS:
                try:
                    df = _quiet_call(ak.stock_lhb_yybph_em, symbol=p)
                    if df is not None and not df.empty:
                        periods[p] = [_canonical_yybph_row(r) for r in df.to_dict("records")]
                except Exception as exc:
                    meta.setdefault("errors", []).append(f"{p}: {type(exc).__name__}: {exc}")
            if periods:
                _save_json(path, {"generated": now.isoformat(), "periods": periods})
                meta["fetched"] = True
        except Exception as exc:
            meta["error"] = f"{type(exc).__name__}: {exc}"
            if not periods:
                raise
    out: Dict[str, pd.DataFrame] = {}
    for p, rows in periods.items():
        df = pd.DataFrame(rows)
        if df.empty:
            continue
        df["seat"] = df["seat_name"].map(norm_seat)
        df["type"] = df["seat_name"].map(classify_seat)
        out[p] = df
    meta["periods"] = {k: int(len(v)) for k, v in out.items()}
    meta["generated"] = (cached or {}).get("generated") or (now.isoformat() if meta["fetched"] else "")
    return out, meta


def _canonical_hyyyb_row(r: Dict[str, Any]) -> Dict[str, Any]:
    date = _parse_date(r.get("date") if r.get("date") is not None else r.get("上榜日"))
    return {
        "date": date,
        "seat_name": str(r.get("营业部名称") or r.get("seat_name") or "").strip(),
        "buy_n": _int(r.get("买入个股数", r.get("buy_n"))),
        "sell_n": _int(r.get("卖出个股数", r.get("sell_n"))),
        "buy_amt": _f(r.get("买入总金额", r.get("buy_amt"))),
        "sell_amt": _f(r.get("卖出总金额", r.get("sell_amt"))),
        "net_amt": _f(r.get("总买卖净额", r.get("net_amt"))),
        "stocks": str(r.get("买入股票") if r.get("买入股票") is not None else r.get("stocks") or "").strip(),
    }


def ensure_hyyyb(root: Path, refresh: bool = False) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """获取近一年每日活跃营业部及其买入股票（增量缓存）。"""
    cdir = _cache_dir(root)
    path = cdir / "hyyyb.json"
    now = datetime.now()
    today_s = now.strftime("%Y-%m-%d")
    cached = _load_json(path)
    meta: Dict[str, Any] = {"source": "东方财富 stock_lhb_hyyyb_em", "fetched": False}
    records: List[Dict[str, Any]] = list(cached.get("records", [])) if cached else []
    max_date = max((str(r.get("date") or "")[:10] for r in records), default="")
    need = refresh or not records
    if cached and records and not refresh:
        gen = _parse_dt(cached.get("generated"))
        if max_date >= today_s:
            need = False
        elif gen and gen.date() == now.date() and (now - gen).total_seconds() < 1800:
            need = False
        else:
            need = True
    if need:
        try:
            ak = _ak()
            if not records:
                start_d = (now - timedelta(days=LHB_LOOKBACK_DAYS)).strftime("%Y%m%d")
            else:
                start_d = max_date.replace("-", "")
            end_d = now.strftime("%Y%m%d")
            df_new = _quiet_call(ak.stock_lhb_hyyyb_em, start_date=start_d, end_date=end_d)
            if df_new is not None and not df_new.empty:
                new_recs = [_canonical_hyyyb_row(r) for r in df_new.to_dict("records")]
                merged = {(r["date"], r["seat_name"]): r for r in records}
                for r in new_recs:
                    merged[(r["date"], r["seat_name"])] = r
                records = list(merged.values())
                _save_json(path, {"generated": now.isoformat(), "records": records})
                meta["fetched"] = True
            elif cached:
                # 没有新数据（例如盘前），刷新检查时间避免反复请求
                payload = dict(cached)
                payload["generated"] = now.isoformat()
                _save_json(path, payload)
        except Exception as exc:
            meta["error"] = f"{type(exc).__name__}: {exc}"
            if not records:
                raise
    df = pd.DataFrame(records)
    if not df.empty:
        df["date"] = df["date"].astype(str).str[:10]
        df["seat"] = df["seat_name"].map(norm_seat)
        df["type"] = df["seat_name"].map(classify_seat)
        df = df.sort_values(["date", "net_amt"], ascending=[True, False]).reset_index(drop=True)
    meta["records"] = int(len(df))
    meta["latest_date"] = str(df["date"].max()) if not df.empty else ""
    meta["max_date"] = meta["latest_date"]
    return df, meta


def _canonical_seat_row(r: Dict[str, Any], side: str) -> Dict[str, Any]:
    return {
        "seat_name": str(r.get("交易营业部名称") or r.get("seat_name") or "").strip(),
        "buy_amt": _f(r.get("买入金额", r.get("buy_amt")), 0.0),
        "buy_pct": _f(r.get("买入金额-占总成交比例", r.get("buy_pct")), 0.0),
        "sell_amt": _f(r.get("卖出金额", r.get("sell_amt")), 0.0),
        "sell_pct": _f(r.get("卖出金额-占总成交比例", r.get("sell_pct")), 0.0),
        "net_amt": _f(r.get("净额", r.get("net_amt")), 0.0),
        "reason_type": str(r.get("类型") or r.get("reason_type") or ""),
    }


def ensure_latest_seats(root: Path, latest_date: str, codes: List[str]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """抓取最新交易日所有个股的买入/卖出前五席位明细，按日期永久缓存。"""
    cdir = _cache_dir(root)
    path = cdir / f"seats_{latest_date}.json"
    cached = _load_json(path)
    meta: Dict[str, Any] = {"date": latest_date, "fetched": False, "failed": []}
    data: Dict[str, Any] = cached if cached and isinstance(cached.get("buy"), dict) else {"date": latest_date, "buy": {}, "sell": {}}
    codes = [str(c).zfill(6) for c in codes]
    have = set(data.get("buy", {}).keys())
    missing = [c for c in codes if c not in have]
    # 之前抓取过的日期只补缺失的股票；当天失败太多也允许补抓
    if missing and len(missing) <= max(3, int(len(codes) * 0.12)) and not meta["fetched"]:
        pass
    if missing and cached:
        pass  # still try to fill missing

    if missing:
        ak = _ak()

        def fetch_one(code: str) -> Tuple[str, str, List[Dict[str, Any]], Optional[str]]:
            out: Dict[str, List[Dict[str, Any]]] = {}
            err = None
            for side, flag in (("buy", "买入"), ("sell", "卖出")):
                ok = False
                for _ in range(2):
                    try:
                        df = _quiet_call(ak.stock_lhb_stock_detail_em, symbol=code, date=latest_date.replace("-", ""), flag=flag)
                        rows = [] if df is None or df.empty else [_canonical_seat_row(r, side) for r in df.to_dict("records")]
                        out[side] = rows
                        ok = True
                        break
                    except Exception as exc:
                        err = f"{type(exc).__name__}: {exc}"
                if not ok:
                    out[side] = []
            return code, out.get("buy", []), out.get("sell", []), err  # type: ignore

        failed: List[str] = []
        try:
            with ThreadPoolExecutor(max_workers=5) as ex:
                futs = [ex.submit(fetch_one, c) for c in missing]
                for fut in as_completed(futs):
                    try:
                        code, buys, sells, err = fut.result()
                    except Exception as exc:
                        failed.append(f"future: {exc}")
                        continue
                    if buys or sells:
                        data.setdefault("buy", {})[code] = buys
                        data.setdefault("sell", {})[code] = sells
                    else:
                        failed.append(code)
            meta["fetched"] = True
        except Exception as exc:
            meta["error"] = f"{type(exc).__name__}: {exc}"
        data["generated"] = datetime.now().isoformat()
        data["failed"] = failed
        try:
            _save_json(path, data)
        except Exception:
            pass
        meta["failed"] = failed
    meta["stocks"] = len(data.get("buy", {}))
    meta["generated"] = data.get("generated") or (cached or {}).get("generated") or ""
    meta["ok"] = meta["stocks"] > 0
    return data, meta


def load_kline_cache(root: Path) -> Dict[str, List[Dict[str, Any]]]:
    path = _cache_dir(root) / "kline.pkl"
    if not path.exists():
        return {}
    try:
        with path.open("rb") as f:
            return pickle.load(f)
    except Exception:
        return {}


def _tx_symbol(code: str) -> str:
    c = str(code).zfill(6)
    if c.startswith(("4", "8", "92")):
        return "bj" + c
    if c.startswith(("6", "9")):
        return "sh" + c
    return "sz" + c


def ensure_kline_recent(root: Path, ev: pd.DataFrame, kline: Dict[str, List[Dict[str, Any]]],
                        refresh: bool = False) -> Tuple[Dict[str, List[Dict[str, Any]]], Dict[str, Any]]:
    """增量更新腾讯日线缓存：只补最近 15 个交易日上榜过的股票，一天最多真正抓一次。

    GitHub Actions 等没有本地缓存的构建环境不会触发这里（kline 为空直接跳过），
    构建脚本会降级为快照/榜单口径，不阻塞门户。
    """
    cdir = _cache_dir(root)
    meta_path = cdir / "kline_meta.json"
    meta = _load_json(meta_path) or {}
    if not kline or ev is None or ev.empty:
        return kline, meta
    latest_ev = str(ev["date"].max())[:10]
    kline_max = ""
    for recs in kline.values():
        if recs:
            d = str(recs[-1].get("date") or "")[:10]
            if d > kline_max:
                kline_max = d
    meta["max_date"] = kline_max
    if not refresh and latest_ev <= kline_max:
        return kline, meta
    # 同一天失败重试保护：30 分钟内只尝试一次
    now = datetime.now()
    last_attempt = _parse_dt(meta.get("last_attempt"))
    if not refresh and last_attempt and (now - last_attempt).total_seconds() < 1800 and meta.get("last_attempt_ev") == latest_ev:
        return kline, meta
    recent_dates = sorted(ev["date"].astype(str).unique())[-15:]
    codes = sorted(ev[ev["date"].isin(recent_dates)]["code"].astype(str).str.zfill(6).unique().tolist())
    end_d = latest_ev.replace("-", "")
    if not codes:
        return kline, meta
    try:
        ak = _ak()
        failed: List[str] = []

        def fetch_one(code: str) -> Tuple[str, List[Dict[str, Any]], Optional[str]]:
            recs = kline.get(code) or []
            if recs:
                start_d = str(recs[-1].get("date") or "2025-11-01")[:10].replace("-", "")
            else:
                start_d = (datetime.strptime(latest_ev, "%Y-%m-%d") - timedelta(days=30)).strftime("%Y%m%d")
            try:
                df = _quiet_call(ak.stock_zh_a_hist_tx, symbol=_tx_symbol(code), start_date=start_d,
                                 end_date=end_d, adjust="qfq")
                rows: List[Dict[str, Any]] = []
                if df is not None and not df.empty:
                    for r in df.to_dict("records"):
                        rows.append({
                            "date": _parse_date(r.get("date")),
                            "open": _f(r.get("open")), "close": _f(r.get("close")),
                            "high": _f(r.get("high")), "low": _f(r.get("low")),
                            "amount": _f(r.get("amount"), 0.0),
                        })
                return code, rows, None
            except Exception as exc:
                return code, [], f"{type(exc).__name__}: {exc}"

        updated = 0
        with ThreadPoolExecutor(max_workers=8) as ex:
            futs = [ex.submit(fetch_one, c) for c in codes]
            for fut in as_completed(futs):
                try:
                    code, rows, err = fut.result()
                except Exception as exc:
                    failed.append(str(exc))
                    continue
                if err:
                    failed.append(code)
                    continue
                if not rows:
                    continue
                old = {str(r.get("date"))[:10]: r for r in (kline.get(code) or [])}
                for r in rows:
                    if r.get("date"):
                        old[str(r["date"])[:10]] = r
                kline[code] = [old[d] for d in sorted(old.keys())]
                updated += 1
        if updated:
            with (cdir / "kline.pkl").open("wb") as f:
                pickle.dump(kline, f)
            new_max = latest_ev
            for recs in kline.values():
                if recs:
                    d = str(recs[-1].get("date") or "")[:10]
                    if d > new_max:
                        new_max = d
            meta.update({
                "updated_at": now.isoformat(), "max_date": new_max,
                "source": "stock_zh_a_hist_tx (腾讯，不复权)", "codes": int(len(kline)),
            })
            _save_json(meta_path, meta)
        meta["last_attempt"] = now.isoformat()
        meta["last_attempt_ev"] = latest_ev
        meta["last_failed"] = failed[:20]
        _save_json(meta_path, meta)
    except Exception as exc:
        meta["last_error"] = f"{type(exc).__name__}: {exc}"
        meta["last_attempt"] = now.isoformat()
        meta["last_attempt_ev"] = latest_ev
        try:
            _save_json(meta_path, meta)
        except Exception:
            pass
    return kline, meta


def _attach_kline_returns(df: pd.DataFrame, kline: Dict[str, List[Dict[str, Any]]]) -> pd.DataFrame:
    """给每一行（date, code）挂上 T+1 开盘 / T+2 收盘 / T+5 收盘 的可执行收益。"""
    if df.empty:
        return df
    out = df.copy()
    for c in ("gap", "ret_open_t2", "ret_close_t2", "ret_open_t5", "ret_close_t5",
              "entry_date", "exit_date", "open_t1", "close_t1", "close_t2"):
        out[c] = np.nan if c not in ("entry_date", "exit_date") else ""
    idx = {code: {str(r.get("date"))[:10]: i for i, r in enumerate(recs)} for code, recs in kline.items()}
    gaps: List[float] = []
    r_open: List[float] = []
    r_close: List[float] = []
    r_open5: List[float] = []
    r_close5: List[float] = []
    entry_dates: List[str] = []
    exit_dates: List[str] = []
    open_t1: List[float] = []
    close_t1: List[float] = []
    close_t2: List[float] = []
    for r in out.itertuples():
        code = str(r.code).zfill(6)
        d = str(r.date)[:10]
        recs = kline.get(code)
        pos = idx.get(code, {})
        if not recs or d not in pos:
            gaps.append(np.nan); r_open.append(np.nan); r_close.append(np.nan)
            r_open5.append(np.nan); r_close5.append(np.nan); entry_dates.append(""); exit_dates.append("")
            open_t1.append(np.nan); close_t1.append(np.nan); close_t2.append(np.nan)
            continue
        i = pos[d]
        if i + 2 >= len(recs):
            gaps.append(np.nan); r_open.append(np.nan); r_close.append(np.nan)
            r_open5.append(np.nan); r_close5.append(np.nan); entry_dates.append(""); exit_dates.append("")
            open_t1.append(np.nan); close_t1.append(np.nan); close_t2.append(np.nan)
            continue
        T, t1, t2 = recs[i], recs[i + 1], recs[i + 2]
        try:
            cT = float(T["close"]); o1 = float(t1["open"]); c1 = float(t1["close"]); c2 = float(t2["close"])
            gap = (o1 / cT - 1.0) * 100.0 if cT > 0 else np.nan
            gaps.append(gap)
            r_open.append((c2 / o1 - 1.0) * 100.0 if o1 > 0 else np.nan)
            r_close.append((c2 / c1 - 1.0) * 100.0 if c1 > 0 else np.nan)
            if i + 5 < len(recs):
                c5 = float(recs[i + 5]["close"])
                r_open5.append((c5 / o1 - 1.0) * 100.0 if o1 > 0 else np.nan)
                r_close5.append((c5 / c1 - 1.0) * 100.0 if c1 > 0 else np.nan)
            else:
                r_open5.append(np.nan); r_close5.append(np.nan)
            entry_dates.append(str(t1.get("date"))[:10]); exit_dates.append(str(t2.get("date"))[:10])
            open_t1.append(o1); close_t1.append(c1); close_t2.append(c2)
        except Exception:
            gaps.append(np.nan); r_open.append(np.nan); r_close.append(np.nan)
            r_open5.append(np.nan); r_close5.append(np.nan); entry_dates.append(""); exit_dates.append("")
            open_t1.append(np.nan); close_t1.append(np.nan); close_t2.append(np.nan)
    out["gap"] = gaps
    out["ret_open_t2"] = r_open
    out["ret_close_t2"] = r_close
    out["ret_open_t5"] = r_open5
    out["ret_close_t5"] = r_close5
    out["entry_date"] = entry_dates
    out["exit_date"] = exit_dates
    out["open_t1"] = open_t1
    out["close_t1"] = close_t1
    out["close_t2"] = close_t2
    return out


# ---------------------------------------------------------------------------
# 统计与策略
# ---------------------------------------------------------------------------

def _metrics_from_ret(sub: pd.DataFrame, open_col: str = "ret_open_t2", close_col: str = "ret_close_t2") -> Dict[str, Any]:
    if sub is None or sub.empty:
        return {"n": 0, "mean": None, "win": None, "median": None, "mean5": None, "win5": None,
                "mean_close": None, "win_close": None, "net_mean": None, "p25": None, "p75": None,
                "max": None, "min": None}
    v = pd.to_numeric(sub[open_col], errors="coerce").dropna()
    vc = pd.to_numeric(sub[close_col], errors="coerce").dropna() if close_col in sub.columns else pd.Series(dtype=float)
    v5 = pd.to_numeric(sub["ret_open_t5"], errors="coerce").dropna() if "ret_open_t5" in sub.columns else pd.Series(dtype=float)
    if len(v) == 0:
        return {"n": 0, "mean": None, "win": None, "median": None, "mean5": None, "win5": None,
                "mean_close": None, "win_close": None, "net_mean": None, "p25": None, "p75": None,
                "max": None, "min": None}
    mean = float(v.mean())
    return {
        "n": int(len(v)),
        "mean": _r(mean, 2),
        "win": _r((v > 0).mean() * 100.0, 1),
        "median": _r(v.median(), 2),
        "mean5": _r(v5.mean(), 2) if len(v5) else None,
        "win5": _r((v5 > 0).mean() * 100.0, 1) if len(v5) else None,
        "mean_close": _r(vc.mean(), 2) if len(vc) else None,
        "win_close": _r((vc > 0).mean() * 100.0, 1) if len(vc) else None,
        "net_mean": _r(mean - COST_ROUND_TRIP * 100.0, 2),
        "p25": _r(v.quantile(0.25), 2),
        "p75": _r(v.quantile(0.75), 2),
        "max": _r(v.max(), 2),
        "min": _r(v.min(), 2),
    }


def _group_table(df: pd.DataFrame, group: str, labels: List[str], masks: List[pd.Series]) -> Dict[str, Any]:
    rows = []
    for label, mask in zip(labels, masks):
        sub = df[mask]
        if len(sub) == 0:
            continue
        row: Dict[str, Any] = {"label": label, "n": int(len(sub))}
        for col in ("r1", "r2", "r5", "r10"):
            v = pd.to_numeric(sub[col], errors="coerce").dropna()
            row[f"{col}_mean"] = _r(v.mean(), 2) if len(v) else None
            row[f"{col}_win"] = _r((v > 0).mean() * 100.0, 1) if len(v) else None
        rows.append(row)
    return {"group": group, "rows": rows}


def build_group_stats(ev: pd.DataFrame) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if ev.empty:
        return out
    # 1) 上榜原因类型
    cat_order = ["单日涨幅榜", "连续涨幅", "跌幅榜", "换手率榜", "振幅榜", "其他"]
    out.append(_group_table(ev, "上榜原因", cat_order, [ev["cat"] == c for c in cat_order]))
    # 2) 净买额占成交比
    nr_bins = [-1e9, -5, 0, 3, 8, 15, 1e9]
    nr_labels = ["<-5%", "-5%~0", "0~3%", "3~8%", "8~15%", ">15%"]
    nr_cut = pd.cut(ev["net_ratio"], bins=nr_bins, labels=nr_labels, right=False)
    out.append(_group_table(ev, "净买额占成交比", nr_labels, [nr_cut == x for x in nr_labels]))
    # 3) 当日涨跌幅
    chg_bins = [-1e9, -7, -3, 0, 3, 7, 9.8, 1e9]
    chg_labels = ["<-7%", "-7%~-3%", "-3%~0", "0~3%", "3~7%", "7~9.8%", ">=9.8%(涨停)"]
    chg_cut = pd.cut(ev["pct_chg"], bins=chg_bins, labels=chg_labels, right=False)
    out.append(_group_table(ev, "上榜日涨跌幅", chg_labels, [chg_cut == x for x in chg_labels]))
    # 4) 龙虎榜净买额
    amt_labels = ["净卖出", "0~0.3亿", "0.3~1亿", "1~5亿", ">5亿"]
    amt_bins = [-1e9, 0, 0.3, 1, 5, 1e9]
    amt_cut = pd.cut(ev["net_yi"], bins=amt_bins, labels=amt_labels, right=False)
    out.append(_group_table(ev, "龙虎榜净买额", amt_labels, [amt_cut == x for x in amt_labels]))
    # 5) 解读类型
    read = ev["read"].fillna("")
    read_defs = [
        ("机构买入", read.str.contains("机构买入")),
        ("机构卖出", read.str.contains("机构卖出")),
        ("普通席位买入", read.str.contains("普通席位买入")),
        ("普通席位卖出", read.str.contains("普通席位卖出")),
        ("买一主买", read.str.contains("买一主买")),
        ("主力做T", read.str.contains("主力做T")),
    ]
    out.append(_group_table(ev, "榜单解读", [x[0] for x in read_defs], [x[1] for x in read_defs]))
    return out


def _build_seat_trades(hyyyb: pd.DataFrame, events: pd.DataFrame, kline: Dict[str, List[Dict[str, Any]]],
                       seat_set: set, seat_meta: Optional[pd.DataFrame] = None) -> pd.DataFrame:
    """把活跃营业部的“买入股票”名称按 (date, name) 对齐到代码，再计算 T+1 开盘/T+2 收盘 收益。"""
    if hyyyb.empty or events.empty or not seat_set:
        return pd.DataFrame()
    sub = hyyyb[hyyyb["seat"].isin(seat_set)]
    if sub.empty:
        return pd.DataFrame()
    recs = []
    for r in sub.itertuples():
        stocks = str(getattr(r, "stocks", "") or "").split()
        for s in stocks:
            recs.append({"date": r.date, "seat": r.seat, "stock_name": s})
    pairs = pd.DataFrame(recs)
    if pairs.empty:
        return pd.DataFrame()
    nm = events.drop_duplicates(["date", "name"])[["date", "name", "code"]].rename(columns={"name": "stock_name"})
    pairs = pairs.merge(nm, on=["date", "stock_name"], how="left").dropna(subset=["code"]).drop_duplicates(["date", "seat", "code"])
    if pairs.empty:
        return pd.DataFrame()
    ev_cols = ["date", "code", "name", "pct_chg", "net_buy", "net_ratio", "turnover", "cat", "is_st", "limit"]
    evr = events[ev_cols].copy()
    m = pairs.merge(evr, on=["date", "code"], how="left")
    if seat_meta is not None and not seat_meta.empty:
        sm = seat_meta[["seat", "seat_name", "type"]].drop_duplicates("seat")
        m = m.merge(sm, on="seat", how="left")
    else:
        m["seat_name"] = m["seat"]
        m["type"] = m["seat"].map(classify_seat)
    m = _attach_kline_returns(m, kline)
    m["valid_gap"] = m["gap"].notna() & (m["gap"] < m["limit"] - 0.5) & (m["gap"] < 30.0)
    return m


def build_seat_profiles(
    hyyyb: pd.DataFrame,
    events: pd.DataFrame,
    kline: Dict[str, List[Dict[str, Any]]],
    seat_info: Dict[str, Any],
    *,
    min_sample: int = 20,
    reliable_sample: int = 30,
    cooccur_min_days: int = 2,
    max_pairs: int = 50,
) -> Dict[str, Any]:
    """席位画像（胜率/平均跟随收益/最大回撤/净买入/活跃天数）与协同席位关系统计。

    口径：用营业部活跃榜的买入股票列表，对齐龙虎榜事件后按 T+1 开盘买、T+2 收盘卖的
    可执行收益计算；样本数不足 min_sample 标记为小样本，不进入稳健排序。
    """
    if hyyyb is None or hyyyb.empty or events is None or events.empty:
        return {"profiles": [], "pairs": [], "meta": {"reason": "缺少活跃营业部或龙虎榜事件数据"}}

    base_df = seat_info.get("base_df")
    meta_by_seat: Dict[str, Dict[str, Any]] = {}
    if base_df is not None and not base_df.empty:
        for r in base_df.to_dict("records"):
            meta_by_seat[str(r.get("seat") or "")] = r

    # 画像范围：全部正收益/精英席位 + 重点规避席位；按样本量排序
    scope: Dict[str, Dict[str, Any]] = {}
    for group_key in ("all_positive", "seat_rank", "avoid_seats"):
        for r in seat_info.get(group_key) or []:
            seat = str(r.get("seat") or "")
            if seat:
                scope[seat] = r
    for seat in seat_info.get("elite_seats") or []:
        if seat and seat not in scope:
            scope[seat] = meta_by_seat.get(seat) or {"seat": seat}
    seat_set = set(scope.keys())
    if not seat_set:
        return {"profiles": [], "pairs": [], "meta": {"reason": "无可用席位范围"}}

    trades = _build_seat_trades(hyyyb, events, kline, seat_set, base_df)
    seat_hy = hyyyb[hyyyb["seat"].isin(seat_set)].copy()
    hy_stats: Dict[str, Dict[str, Any]] = {}
    if not seat_hy.empty:
        for seat, g in seat_hy.groupby("seat"):
            hy_stats[str(seat)] = {
                "active_days": int(g["date"].nunique()),
                "net_amt": float(pd.to_numeric(g.get("net_amt"), errors="coerce").fillna(0.0).sum()),
                "last_active": str(g["date"].max())[:10],
                "records": int(len(g)),
            }

    profiles: List[Dict[str, Any]] = []
    for seat in sorted(seat_set):
        row_meta = scope.get(seat) or meta_by_seat.get(seat) or {}
        g = trades[trades["seat"] == seat] if not trades.empty else trades
        raw_n = int(len(g))
        if not trades.empty:
            gv = g[g["valid_gap"] & g["ret_open_t2"].notna()].sort_values(["date", "code"])
        else:
            gv = g
        vals = [float(x) for x in gv["ret_open_t2"].tolist()] if not gv.empty else []
        n = len(vals)
        if vals:
            win_rate = round(sum(1 for v in vals if v > 0) / n * 100.0, 1)
            avg_ret = round(sum(vals) / n, 2)
            eq = np.cumprod(1.0 + np.array(vals, dtype=float) / 100.0)
            peak = np.maximum.accumulate(eq)
            mdd = round(float(np.min(eq / peak - 1.0)) * 100.0, 2) if len(eq) else None
            worst = round(min(vals), 2)
        else:
            win_rate = avg_ret = mdd = worst = None
        hs = hy_stats.get(seat) or {}
        profile = {
            "seat": seat,
            "seat_name": str(row_meta.get("seat_name") or seat),
            "type": str(row_meta.get("type") or classify_seat(seat)),
            "is_elite": bool(row_meta.get("is_elite")) or seat in set(seat_info.get("elite_seats") or []),
            "is_avoid": seat in {str(x.get("seat")) for x in (seat_info.get("avoid_seats") or [])},
            "sample_n": int(n),
            "raw_n": int(raw_n),
            "win_rate": win_rate,
            "avg_ret": avg_ret,
            "max_drawdown": mdd,
            "worst_trade_pct": worst,
            "net_buy_yi": round(float(hs.get("net_amt") or 0.0) / 1e8, 2),
            "active_days": int(hs.get("active_days") or 0),
            "last_active": str(hs.get("last_active") or ""),
            "small_sample": bool(n < min_sample),
            "reliable_sample": bool(n >= reliable_sample),
            "sample_note": f"小样本（<{min_sample}笔）" if n < min_sample else ("达标" if n >= reliable_sample else f"偏低（{min_sample}–{reliable_sample - 1}笔）"),
            "co_seats": [],
        }
        profiles.append(profile)

    # 协同席位：同一交易日、同一只股票共同出现在活跃营业部买入列表中的席位对
    pair_map: Dict[Tuple[str, str], Dict[str, Any]] = {}
    if not trades.empty:
        work = trades[trades["seat"].isin(seat_set) & trades["valid_gap"] & trades["ret_open_t2"].notna()].copy()
        if not work.empty:
            grp = work.groupby(["date", "code"]).agg(
                seats=("seat", lambda s: sorted(set(str(x) for x in s))),
                ret=("ret_open_t2", "first"),
            ).reset_index()
            for r in grp.itertuples(index=False):
                ss = list(r.seats or [])
                if len(ss) < 2:
                    continue
                rr = float(r.ret) if r.ret is not None and not (isinstance(r.ret, float) and math.isnan(r.ret)) else None
                for a_i in range(len(ss)):
                    for b_i in range(a_i + 1, len(ss)):
                        a, b = ss[a_i], ss[b_i]
                        if a == b:
                            continue
                        key = (a, b)
                        item = pair_map.setdefault(key, {"a": a, "b": b, "co_count": 0, "wins": 0, "rets": []})
                        item["co_count"] += 1
                        if rr is not None:
                            item["rets"].append(rr)
                            if rr > 0:
                                item["wins"] += 1
    pairs: List[Dict[str, Any]] = []
    for item in pair_map.values():
        rets = item.pop("rets")
        if item["co_count"] < cooccur_min_days:
            continue
        n_ret = len(rets)
        item["win_rate"] = round(sum(1 for x in rets if x > 0) / n_ret * 100.0, 1) if n_ret else None
        item["avg_ret"] = round(sum(rets) / n_ret, 2) if n_ret else None
        item["a_name"] = str((scope.get(item["a"]) or meta_by_seat.get(item["a"]) or {}).get("seat_name") or item["a"])
        item["b_name"] = str((scope.get(item["b"]) or meta_by_seat.get(item["b"]) or {}).get("seat_name") or item["b"])
        pairs.append(item)
    pairs.sort(key=lambda x: (-x["co_count"], -(x["avg_ret"] if x["avg_ret"] is not None else -999), x["a"], x["b"]))

    pair_index: Dict[str, List[Dict[str, Any]]] = {}
    for p in pairs:
        for seat, peer, peer_name in ((p["a"], p["b"], p["b_name"]), (p["b"], p["a"], p["a_name"])):
            pair_index.setdefault(seat, []).append({
                "seat": peer,
                "seat_name": peer_name,
                "co_count": p["co_count"],
                "win_rate": p["win_rate"],
                "avg_ret": p["avg_ret"],
            })
    pairs = pairs[:max_pairs]
    for prof in profiles:
        peers = pair_index.get(prof["seat"]) or []
        peers.sort(key=lambda x: (-x["co_count"], -(x["avg_ret"] if x["avg_ret"] is not None else -999), x["seat"]))
        prof["co_seats"] = peers[:3]

    profiles.sort(key=lambda x: (0 if x["is_elite"] else (1 if x["is_avoid"] else 2), -(x["avg_ret"] if x["avg_ret"] is not None else -999), x["seat"]))
    return {
        "profiles": profiles,
        "pairs": pairs,
        "meta": {
            "scope": "精英席位 + 正收益席位 + 重点规避席位",
            "min_sample": min_sample,
            "reliable_sample": reliable_sample,
            "cooccur_min_days": cooccur_min_days,
            "seats": len(profiles),
            "pairs": len(pairs),
            "rule": "T+1 开盘买、T+2 收盘卖；净买入为活跃营业部累计净买额；协同为同日同股共同买入达到最小天数。",
        },
    }


def _aggregate_signals(seat_trades: pd.DataFrame, gap_max: float, exclude_st: bool,
                       min_seats: int = 1) -> pd.DataFrame:
    if seat_trades.empty:
        return pd.DataFrame()
    t = seat_trades.copy()
    t = t[
        t["valid_gap"]
        & t["gap"].notna()
        & (t["gap"] >= 0.0)
        & (t["gap"] < gap_max)
        & t["ret_open_t2"].notna()
        & t["entry_date"].astype(str).ne("")
    ]
    if exclude_st:
        t = t[~t["is_st"].fillna(False)]
    if t.empty:
        return t
    seats = t.groupby(["date", "code"]).apply(
        lambda g: "、".join(sorted(set(g["seat"].astype(str)))) if len(g) <= 4 else "、".join(sorted(set(g["seat"].astype(str)))[:4]) + f" 等{len(set(g['seat']))}席",
        include_groups=False,
    ).rename("seats").reset_index()
    agg = t.groupby(["date", "code"]).agg(
        nseat=("seat", "nunique"),
        gap=("gap", "first"),
        ret_open_t2=("ret_open_t2", "first"),
        ret_close_t2=("ret_close_t2", "first"),
        ret_open_t5=("ret_open_t5", "first"),
        entry_date=("entry_date", "first"),
        exit_date=("exit_date", "first"),
        open_t1=("open_t1", "first"),
        close_t1=("close_t1", "first"),
        close_t2=("close_t2", "first"),
        name=("name", "first"),
        stock_name=("stock_name", "first"),
        pct_chg=("pct_chg", "first"),
        net_ratio=("net_ratio", "first"),
        net_buy=("net_buy", "first"),
        is_st=("is_st", "first"),
        cat=("cat", "first"),
        limit=("limit", "first"),
        nseats_list=("seat", lambda s: "、".join(sorted(set(s)))),
    ).reset_index()
    agg = agg.merge(seats, on=["date", "code"], how="left")
    agg = agg[agg["nseat"] >= min_seats].reset_index(drop=True)
    agg = agg.sort_values(["date", "nseat", "net_ratio"], ascending=[True, False, False]).reset_index(drop=True)
    return agg


def _simulate_portfolio(signals: pd.DataFrame, calendar: List[str], name: str = "策略") -> Dict[str, Any]:
    """按真人可执行规则逐日走一遍：T+1 开盘买入、T+2 收盘卖出，最多 5 只、每只 20% 仓位。"""
    if signals is None or signals.empty:
        return {"name": name, "metrics": {"trades": 0}, "curve": [], "trades": [], "skipped": 0}
    sig = signals.copy()
    sig = sig[sig["entry_date"].astype(str).ne("") & sig["exit_date"].astype(str).ne("")].copy()
    sig["_priority"] = sig.get("nseat", 1) * 1000 + sig["net_ratio"].fillna(-99)
    sig = sig.sort_values(["date", "_priority"], ascending=[True, False]).reset_index(drop=True)
    cal = sorted(set([c for c in calendar] + sig["entry_date"].astype(str).tolist() + sig["exit_date"].astype(str).tolist()))
    if not cal:
        return {"name": name, "metrics": {"trades": 0}, "curve": [], "trades": [], "skipped": 0}
    first_d = min(sig["entry_date"].astype(str).min(), cal[0])
    last_d = max(sig["exit_date"].astype(str).max(), cal[-1])
    cal = [d for d in cal if first_d <= d <= last_d]
    by_entry: Dict[str, List[Dict[str, Any]]] = {}
    by_exit: Dict[str, List[int]] = {}
    for r in sig.to_dict("records"):
        by_entry.setdefault(str(r["entry_date"]), []).append(r)
    cash = INITIAL_CAPITAL
    positions: List[Dict[str, Any]] = []
    trades: List[Dict[str, Any]] = []
    curve: List[Dict[str, Any]] = []
    skipped = 0
    equity_prev = INITIAL_CAPITAL
    for d in cal:
        # 1) 开盘：处理今日应买入信号
        ent = by_entry.get(d, [])
        if ent:
            for r in ent:
                if len(positions) >= MAX_POSITIONS:
                    skipped += 1
                    continue
                o = _f(r.get("open_t1"))
                if not (o > 0) or math.isnan(o):
                    skipped += 1
                    continue
                target = equity_prev * POSITION_FRAC
                budget = min(cash, target)
                if budget < 1000:
                    skipped += 1
                    continue
                # 买入手续费：预算内扣费
                buy_fee = budget * HALF_COST
                notional = budget - buy_fee
                qty = notional / o
                cash -= budget
                positions.append({
                    "code": r["code"], "name": r.get("stock_name") or r.get("name") or r["code"],
                    "signal_date": r["date"], "entry_date": d, "exit_date": str(r["exit_date"]),
                    "entry": o, "qty": qty, "close_entry_day": _f(r.get("close_t1"), o),
                    "exit_price": _f(r.get("close_t2")), "seats": r.get("seats") or r.get("nseats_list") or "",
                    "nseat": int(r.get("nseat") or 1), "net_ratio": _r(r.get("net_ratio"), 2),
                    "gap": _r(r.get("gap"), 2),
                })
        # 2) 收盘：处理今日应卖出的持仓
        still: List[Dict[str, Any]] = []
        for p in positions:
            if p["exit_date"] == d:
                px = p["exit_price"]
                if not (px > 0):
                    px = p["close_entry_day"]
                proceeds = p["qty"] * px
                sell_fee = proceeds * HALF_COST
                cash += proceeds - sell_fee
                net_ret = (px * (1 - HALF_COST)) / (p["entry"] * (1 + HALF_COST)) - 1.0 if p["entry"] > 0 else 0.0
                trades.append({
                    "signal_date": p["signal_date"], "entry_date": p["entry_date"], "exit_date": d,
                    "code": p["code"], "name": p["name"], "entry": _r(p["entry"], 2),
                    "exit": _r(px, 2), "gap": p["gap"], "nseat": p["nseat"], "seats": p["seats"],
                    "net_ratio": p["net_ratio"], "ret_pct": _r(net_ret * 100.0, 2),
                    "pnl": _r(proceeds - sell_fee - p["qty"] * p["entry"] * (1 + HALF_COST), 2),
                })
            else:
                still.append(p)
        positions = still
        # 3) 收盘估值：未卖出的持仓按最新可得收盘价计
        mv = 0.0
        for p in positions:
            px = p["close_entry_day"] if d <= p["entry_date"] else p["close_entry_day"]
            # 若今天有新的收盘价（通常 exit_date 才卖出，所以中间只隔一个交易日）
            mv += p["qty"] * px
        equity = cash + mv
        curve.append({"date": d, "equity": _r(equity, 1)})
        equity_prev = equity
    # 强制结清剩余持仓（数据末端未到 T+2 的信号已在 _attach 中排除）
    total_ret = (curve[-1]["equity"] / INITIAL_CAPITAL - 1.0) * 100.0 if curve else 0.0
    peak = 0.0
    max_dd = 0.0
    for pt in curve:
        v = float(pt["equity"] or 0)
        if v > peak:
            peak = v
        dd = (v / peak - 1.0) * 100.0 if peak > 0 else 0.0
        if dd < max_dd:
            max_dd = dd
    n_days = max(1, len(curve) - 1)
    ann = ((1 + total_ret / 100.0) ** (243.0 / n_days) - 1.0) * 100.0 if total_ret > -100 else -100.0
    rets = [t["ret_pct"] for t in trades if t["ret_pct"] is not None]
    wins = [r for r in rets if r > 0]
    losses = [r for r in rets if r < 0]
    pf = (sum(wins) / abs(sum(losses))) if losses and sum(losses) != 0 else (None if not wins else float("inf"))
    metrics = {
        "trades": len(trades),
        "skipped": int(skipped),
        "total_ret": _r(total_ret, 2),
        "ann_ret": _r(ann, 2),
        "max_dd": _r(max_dd, 2),
        "win_rate": _r(len(wins) / len(rets) * 100.0, 1) if rets else None,
        "avg_trade": _r(float(np.mean(rets)), 2) if rets else None,
        "profit_factor": _r(pf, 2) if pf not in (None, float("inf")) else None,
        "final_equity": _r(curve[-1]["equity"], 1) if curve else INITIAL_CAPITAL,
        "start_date": curve[0]["date"] if curve else "",
        "end_date": curve[-1]["date"] if curve else "",
    }
    return {"name": name, "metrics": metrics, "curve": curve, "trades": trades, "skipped": skipped}


# ---------------------------------------------------------------------------
# 营业部榜单
# ---------------------------------------------------------------------------

def build_seat_tables(yybph: Dict[str, pd.DataFrame]) -> Dict[str, Any]:
    base = yybph.get("近一年")
    if base is None or base.empty:
        return {"seat_rank": [], "avoid_seats": [], "summary": {}, "elite_seats": [], "top_seats": []}
    df = base.copy()
    for c in ("n1", "n2", "n3", "n5", "n10", "mean1", "mean2", "mean3", "mean5", "mean10", "win1", "win2", "win3", "win5", "win10"):
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    df["is_elite"] = (df["n5"] >= ELITE_MIN_BUYS) & (df["mean5"] >= ELITE_MIN_MEAN5) & (df["n1"] >= ELITE_MIN_BUYS)
    df["is_top"] = (df["n5"] >= ELITE_MIN_BUYS) & (df["mean5"] > TOP_MIN_MEAN5) & (df["n1"] >= ELITE_MIN_BUYS)
    # 多周期 5 日平均涨幅，用来观察“近期是否还强”
    period_maps = {}
    for p in PERIODS:
        d = yybph.get(p)
        if d is not None and not d.empty:
            period_maps[p] = d.set_index("seat")[["mean5", "win5"]].to_dict("index")
    def period_val(seat: str, p: str, key: str = "mean5") -> Optional[float]:
        mp = period_maps.get(p, {})
        if seat in mp:
            return _r(mp[seat].get(key), 2)
        return None
    rows = []
    for r in df.to_dict("records"):
        p1 = period_val(r["seat"], "近一月"); p3 = period_val(r["seat"], "近三月")
        p6 = period_val(r["seat"], "近六月"); p12 = _r(r.get("mean5"), 2)
        vals = [v for v in (p1, p3, p6, p12) if v is not None]
        if vals and all(v > 0 for v in vals):
            trend = "四周期全正"
        elif p1 is not None and p1 > 0 and (p6 is None or p6 > 0):
            trend = "近期走强"
        elif p1 is not None and p1 < 0 and (p12 or 0) > 0:
            trend = "近期走弱"
        elif (p12 or 0) < 0:
            trend = "负收益"
        else:
            trend = "一般"
        rows.append({
            "seat": r["seat"], "seat_name": r.get("seat_name") or r["seat"], "type": r.get("type") or classify_seat(r["seat"]),
            "is_elite": bool(r["is_elite"]), "is_top": bool(r["is_top"]),
            "n1": _int(r.get("n1")), "mean1": _r(r.get("mean1"), 2), "win1": _r(r.get("win1"), 1),
            "n5": _int(r.get("n5")), "mean5": _r(r.get("mean5"), 2), "win5": _r(r.get("win5"), 1),
            "n10": _int(r.get("n10")), "mean10": _r(r.get("mean10"), 2), "win10": _r(r.get("win10"), 1),
            "p1": p1, "p3": p3, "p6": p6, "p12": p12, "trend": trend,
        })
    # 席位榜：精英优先，其余近一年 5 日平均为正的席位按 mean5 排
    ranked = sorted(rows, key=lambda x: (0 if x["is_elite"] else 1, -(x["mean5"] if x["mean5"] is not None else -999)))
    ranked = [x for x in ranked if x["is_elite"] or (x["is_top"] and (x["mean5"] or 0) > 0)]
    avoid = sorted([x for x in rows if x["n5"] >= 100], key=lambda x: (x["mean5"] if x["mean5"] is not None else 999))[:MAX_AVOID_TABLE]
    elite_seats = sorted([x["seat"] for x in rows if x["is_elite"]], key=lambda s: -next((x["mean5"] or 0) for x in rows if x["seat"] == s))
    top_seats = sorted([x["seat"] for x in rows if x["is_top"]])
    summary = {
        "total_seats": int(len(rows)),
        "positive_seats": int(sum(1 for x in rows if (x["mean5"] or 0) > 0 and x["n5"] >= 30)),
        "elite_count": int(len(elite_seats)),
        "top_count": int(len(top_seats)),
        "avoid_count": int(len(avoid)),
        "avg_seat_mean5": _r(df["mean5"].mean(), 2),
        "median_seat_mean5": _r(df["mean5"].median(), 2),
        "lasha_seats": int(sum(1 for x in rows if x["type"] == "拉萨系")),
        "lasha_n5": int(sum(x["n5"] for x in rows if x["type"] == "拉萨系")),
        "lasha_weighted5": _r(
            sum((x["mean5"] or 0) * x["n5"] for x in rows if x["type"] == "拉萨系") /
            max(1, sum(x["n5"] for x in rows if x["type"] == "拉萨系")), 2),
        "institution_weighted5": _r(
            sum((x["mean5"] or 0) * x["n5"] for x in rows if x["type"] == "机构") /
            max(1, sum(x["n5"] for x in rows if x["type"] == "机构")), 2),
        "north_weighted5": _r(
            sum((x["mean5"] or 0) * x["n5"] for x in rows if x["type"] == "北向") /
            max(1, sum(x["n5"] for x in rows if x["type"] == "北向")), 2),
    }
    return {
        "seat_rank": ranked[:MAX_SEATS_TABLE], "all_positive": ranked,
        "avoid_seats": avoid, "summary": summary, "elite_seats": elite_seats, "top_seats": top_seats,
        "base_df": df,
    }


# ---------------------------------------------------------------------------
# 最新交易日：席位画像 + 今日精英信号
# ---------------------------------------------------------------------------

def build_today_section(ev: pd.DataFrame, hyyyb: pd.DataFrame, seats_data: Dict[str, Any],
                        seat_info: Dict[str, Any], kline: Dict[str, List[Dict[str, Any]]]) -> Dict[str, Any]:
    if ev.empty:
        return {"date": "", "rows": [], "elite_signals": [], "active_seats": [], "seat_meta": {}}
    latest = str(ev["date"].max())[:10]
    today = ev[ev["date"] == latest].copy()
    elite_set = set(seat_info.get("elite_seats") or [])
    top_set = set(seat_info.get("top_seats") or [])
    buy_map = (seats_data or {}).get("buy") or {}
    sell_map = (seats_data or {}).get("sell") or {}

    def _seat_rows(code: str, side: str) -> List[Dict[str, Any]]:
        raw = (buy_map if side == "buy" else sell_map).get(code) or []
        rows = []
        seen = set()
        for r in raw:
            nm = str(r.get("seat_name") or "").strip()
            if not nm or nm in seen:
                continue
            seen.add(nm)
            key = "buy_amt" if side == "buy" else "sell_amt"
            rows.append({
                "name": nm, "short": nm.replace("证券股份有限公司", "").replace("证券有限责任公司", "").replace("股份有限公司", "").replace("有限责任公司", "").replace("有限公司", ""),
                "norm": norm_seat(nm), "type": classify_seat(nm),
                "buy_amt": _r(r.get("buy_amt"), 0), "sell_amt": _r(r.get("sell_amt"), 0),
                "net_amt": _r(r.get("net_amt"), 0), "key_amt": _r(r.get(key), 0),
                "is_elite": norm_seat(nm) in elite_set, "is_top": norm_seat(nm) in top_set,
            })
        rows = sorted(rows, key=lambda x: -(x["key_amt"] or 0))
        return rows

    rows_out: List[Dict[str, Any]] = []
    for r in today.to_dict("records"):
        code = str(r["code"]).zfill(6)
        buyers = _seat_rows(code, "buy")
        sellers = _seat_rows(code, "sell")
        # 合并所有买卖席位的行为（同一营业部可能同时在买卖两侧出现，取并集）
        all_seats: Dict[str, Dict[str, Any]] = {}
        for s in buyers + sellers:
            k = s["name"]
            if k not in all_seats:
                all_seats[k] = dict(s, buy_amt=0.0, sell_amt=0.0, net_amt=0.0, is_elite=False, is_top=False)
            cur = all_seats[k]
            cur["buy_amt"] = max(cur["buy_amt"] or 0, s["buy_amt"] or 0)
            cur["sell_amt"] = max(cur["sell_amt"] or 0, s["sell_amt"] or 0)
            cur["net_amt"] = (cur["buy_amt"] or 0) - (cur["sell_amt"] or 0)
            cur["is_elite"] = cur["is_elite"] or s["is_elite"]
            cur["is_top"] = cur["is_top"] or s["is_top"]
        seat_list = list(all_seats.values())
        by_type = {}
        for s in seat_list:
            t = s["type"]
            by_type.setdefault(t, {"buy": 0.0, "sell": 0.0, "net": 0.0, "names": []})
            by_type[t]["buy"] += s["buy_amt"] or 0
            by_type[t]["sell"] += s["sell_amt"] or 0
            by_type[t]["net"] += s["net_amt"] or 0
            if len(by_type[t]["names"]) < 2:
                by_type[t]["names"].append(s["short"])
        elite_buyers = [s for s in seat_list if s["is_elite"] and (s["buy_amt"] or 0) > 0]
        tags = []
        if elite_buyers:
            tags.append("精英席位买入")
        inst_net = by_type.get("机构", {}).get("net", 0.0)
        north_net = by_type.get("北向", {}).get("net", 0.0)
        lasha_buy = by_type.get("拉萨系", {}).get("buy", 0.0)
        if inst_net > 0:
            tags.append("机构净买")
        elif inst_net < 0:
            tags.append("机构净卖")
        if north_net > 0:
            tags.append("北向净买")
        elif north_net < 0:
            tags.append("北向净卖")
        if lasha_buy > 0:
            tags.append("拉萨系买入")
        if not tags:
            tags.append("净买入" if (r.get("net_buy") or 0) > 0 else "净卖出")
        # 榜单标签
        nr = r.get("net_ratio")
        if nr is not None and not (isinstance(nr, float) and math.isnan(nr)) and nr >= 8:
            tags.append("净买占比≥8%")
        top_buyers_txt = "；".join(f"{s['short']} {((s['buy_amt'] or 0) / 1e8):.2f}亿" for s in buyers[:3])
        top_sellers_txt = "；".join(f"{s['short']} {((s['sell_amt'] or 0) / 1e8):.2f}亿" for s in sellers[:2])
        rows_out.append({
            "code": code, "name": r["name"], "date": latest,
            "chg": _r(r.get("pct_chg"), 2), "close": _r(r.get("close"), 2),
            "reason": r.get("reason") or "", "cat": r.get("cat") or classify_reason(r.get("reason")),
            "net_yi": _r((r.get("net_buy") or 0) / 1e8, 2),
            "net_ratio": _r(r.get("net_ratio"), 2),
            "turnover": _r(r.get("turnover"), 2),
            "read": r.get("read") or "",
            "tags": tags,
            "buyers": [{"name": s["short"], "type": s["type"], "amt": _r((s["buy_amt"] or 0) / 1e8, 2), "elite": bool(s["is_elite"])} for s in buyers[:5]],
            "sellers": [{"name": s["short"], "type": s["type"], "amt": _r((s["sell_amt"] or 0) / 1e8, 2), "elite": bool(s["is_elite"])} for s in sellers[:3]],
            "top_buyers_txt": top_buyers_txt, "top_sellers_txt": top_sellers_txt,
            "type_net": {k: _r(v["net"] / 1e8, 2) for k, v in by_type.items()},
            "is_elite": bool(elite_buyers), "is_st": bool(r.get("is_st")),
        })
    rows_out.sort(key=lambda x: -(x["net_ratio"] if x["net_ratio"] is not None else -999))

    # 今日精英席位信号：来自活跃营业部“买入股票”列表
    today_hy = hyyyb[hyyyb["date"] == latest] if not hyyyb.empty else pd.DataFrame()
    name_to_code = {str(r["name"]): str(r["code"]).zfill(6) for r in today.to_dict("records")}
    ev_by_code = {str(r["code"]).zfill(6): r for r in today.to_dict("records")}
    sig_map: Dict[str, Dict[str, Any]] = {}
    if not today_hy.empty:
        for r in today_hy[today_hy["seat"].isin(elite_set)].to_dict("records"):
            for nm in str(r.get("stocks") or "").split():
                code = name_to_code.get(nm)
                if not code:
                    continue
                item = sig_map.setdefault(code, {"code": code, "name": nm, "seats": [], "net_amount_yi": 0.0})
                if r["seat"] not in [x["seat"] for x in item["seats"]]:
                    item["seats"].append({"seat": r["seat"], "short": str(r.get("seat_name") or r["seat"]).replace("股份有限公司", "").replace("有限责任公司", "").replace("有限公司", ""), "net_yi": _r((r.get("net_amt") or 0) / 1e8, 2)})
                item["net_amount_yi"] = _r((item["net_amount_yi"] or 0) + (r.get("net_amt") or 0) / 1e8, 2)
    elite_signals = []
    for code, item in sig_map.items():
        e = ev_by_code.get(code, {})
        st = bool(e.get("is_st"))
        action = "T+1 高开 0~5% 且未涨停 → 开盘价附近买入；高开≥5% 或一字板 → 放弃；T+2 收盘卖出"
        if st:
            action = "ST 股：主策略剔除，不参与"
        elite_signals.append({
            "code": code, "name": item["name"], "chg": _r(e.get("pct_chg"), 2),
            "net_ratio": _r(e.get("net_ratio"), 2), "cat": e.get("cat") or "",
            "is_st": st, "seats": item["seats"], "net_amount_yi": item["net_amount_yi"],
            "action": action,
        })
    elite_signals.sort(key=lambda x: (-len(x["seats"]), -(x["net_ratio"] if x["net_ratio"] is not None else -999)))

    active = []
    if not today_hy.empty:
        for r in today_hy.sort_values("net_amt", ascending=False).head(10).to_dict("records"):
            stocks = str(r.get("stocks") or "").split()
            active.append({
                "seat_name": r.get("seat_name"), "short": str(r.get("seat_name") or "").replace("股份有限公司", "").replace("有限责任公司", "").replace("有限公司", ""),
                "type": r.get("type") or classify_seat(r.get("seat_name")),
                "is_elite": r.get("seat") in elite_set, "is_top": r.get("seat") in top_set,
                "buy_n": _int(r.get("buy_n")), "sell_n": _int(r.get("sell_n")),
                "net_yi": _r((r.get("net_amt") or 0) / 1e8, 2),
                "stocks": stocks[:12], "stocks_more": max(0, len(stocks) - 12),
            })
    return {
        "date": latest, "rows": rows_out, "elite_signals": elite_signals, "active_seats": active,
        "seat_meta": {"stocks": len(buy_map), "failed": (seats_data or {}).get("failed", []),
                      "generated": (seats_data or {}).get("generated", "")},
    }


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------

def build_lhb_report(root: Optional[Path] = None, refresh: bool = False,
                     snapshot_path: Optional[Path] = None) -> Dict[str, Any]:
    """构建龙虎榜跟单模拟报告（JSON 可序列化）。"""
    root = Path(root) if root else DEFAULT_ROOT
    cdir = _cache_dir(root)
    now = datetime.now()
    try:
        detail_df, detail_meta = ensure_detail(root, refresh=refresh)
        yybph, yybph_meta = ensure_yybph(root, refresh=refresh)
        hyyyb, hyyyb_meta = ensure_hyyyb(root, refresh=refresh)
        ev = _derive_events(detail_df)
        if ev.empty:
            raise RuntimeError("龙虎榜明细为空")
        latest = str(ev["date"].max())[:10]
        kline = load_kline_cache(root)
        kline, kline_meta = ensure_kline_recent(root, ev, kline, refresh=refresh)

        seat_info = build_seat_tables(yybph)
        seat_profiles = build_seat_profiles(hyyyb, ev, kline, seat_info)
        elite_set = set(seat_info.get("elite_seats") or [])
        top_set = set(seat_info.get("top_seats") or [])

        # 最新交易日个股席位明细（按日期永久缓存）
        today_codes = sorted(ev[ev["date"] == latest]["code"].astype(str).str.zfill(6).unique().tolist())
        seats_data, seats_meta = ensure_latest_seats(root, latest, today_codes)
        today_section = build_today_section(ev, hyyyb, seats_data, seat_info, kline)

        # 历史统计：榜单口径（上榜日收盘起算）
        groups = build_group_stats(ev)
        official_all = {}
        for col in ("r1", "r2", "r5", "r10"):
            v = pd.to_numeric(ev[col], errors="coerce").dropna()
            official_all[col] = {"mean": _r(v.mean(), 2), "win": _r((v > 0).mean() * 100.0, 1)}

        report: Dict[str, Any] = {
            "ok": True,
            "generated_at": now.strftime("%Y-%m-%d %H:%M"),
            "latest_date": latest,
            "window": {
                "start": str(ev["date"].min())[:10], "end": latest,
                "trading_days": int(ev["date"].nunique()),
                "events": int(len(ev)), "codes": int(ev["code"].nunique()),
            },
            "data_sources": {
                "detail": detail_meta, "yybph": yybph_meta, "hyyyb": hyyyb_meta,
                "seats": seats_meta,
                "kline": {"codes": int(len(kline)), "path": ".cache/lhb/kline.pkl", "meta": kline_meta},
            },
            "official": {"all": official_all},
            "groups": groups,
            "seat_summary": seat_info.get("summary") or {},
            "seat_rank": seat_info.get("seat_rank") or [],
            "avoid_seats": seat_info.get("avoid_seats") or [],
            "seat_profiles": seat_profiles.get("profiles") or [],
            "seat_cooccurrence": seat_profiles.get("pairs") or [],
            "seat_profile_meta": seat_profiles.get("meta") or {},
            "elite_seats": seat_info.get("elite_seats") or [],
            "today": today_section,
            "assumptions": [
                "龙虎榜在 T 日收盘后公布，真人最早只能在 T+1 开盘买入；本页可执行回测统一按 T+1 开盘价买入、T+2 收盘价卖出（A股 T+1，买入当日不能卖）。",
                "若 T+1 开盘涨幅达到涨停附近（主板≥9.5%、创业板/科创板≥19.5%、北交所≥29.5%），视为买不到并剔除。",
                "交易成本按双边合计 0.14% 估算（佣金+印花税+过户费），未计滑点、冲击成本、停牌与除权除息。",
                "精英席位按“近一年营业部战绩榜：5日买入次数≥30、5日平均涨幅≥3%、1日买入次数≥30”筛出；这是用近一年成绩筛的，存在后视镜/幸存者偏差。",
                "模拟账户：初始100万元，最多同时持5只，每只20%仓位，按开盘价成交；收益仅作历史复盘，不代表未来，也不构成投资建议。",
                "营业部名称在“战绩榜”里是简称、在“活跃营业部”里是工商全称，已去掉公司后缀对齐；仍有少量名称差异无法匹配。",
            ],
        }

        if kline:
            # 全榜可执行基准
            all_k = _attach_kline_returns(ev, kline)
            all_k["valid_gap"] = all_k["gap"].notna() & (all_k["gap"] < all_k["limit"] - 0.5)
            base_all = all_k[all_k["valid_gap"] & all_k["ret_open_t2"].notna()]

            elite_trades = _build_seat_trades(hyyyb, ev, kline, elite_set, seat_info.get("base_df"))
            top_trades = _build_seat_trades(hyyyb, ev, kline, top_set, seat_info.get("base_df"))
            # 普通正收益席位（剔除 ELITE 后的 73 席）对照
            top_only_set = top_set - elite_set
            top_only_trades = _build_seat_trades(hyyyb, ev, kline, top_only_set, seat_info.get("base_df"))
            if not elite_trades.empty:
                elite_trades["valid_gap"] = elite_trades["valid_gap"] & (elite_trades["gap"] < 30.0)
            if not top_trades.empty:
                top_trades["valid_gap"] = top_trades["valid_gap"] & (top_trades["gap"] < 30.0)
            if not top_only_trades.empty:
                top_only_trades["valid_gap"] = top_only_trades["valid_gap"] & (top_only_trades["gap"] < 30.0)

            # 主策略：精英席位 + 开盘涨幅 < 5% + 非 ST
            elite_main = _aggregate_signals(elite_trades, MAX_GAP_PCT, exclude_st=True, min_seats=1) if not elite_trades.empty else pd.DataFrame()
            # 加强版：主策略 + T日涨停 + 主板
            if not elite_main.empty:
                elite_limit = elite_main[(elite_main["pct_chg"] >= 9.5) & (elite_main["limit"] == 10.0)]
                elite_cons = _aggregate_signals(elite_trades, MAX_GAP_PCT, exclude_st=True, min_seats=2) if not elite_trades.empty else pd.DataFrame()
            else:
                elite_limit = pd.DataFrame(); elite_cons = pd.DataFrame()
            elite_all = _aggregate_signals(elite_trades, 30.0, exclude_st=False, min_seats=1) if not elite_trades.empty else pd.DataFrame()
            top_only_main = _aggregate_signals(top_only_trades, MAX_GAP_PCT, exclude_st=True, min_seats=1) if not top_only_trades.empty else pd.DataFrame()

            comparisons = [
                {"key": "baseline_open", "name": "无脑跟全榜（T+1开盘买→T+2收盘卖）",
                 "desc": "所有 A 股龙虎榜事件，剔除涨停买不到；不加任何过滤", "metrics": _metrics_from_ret(base_all)},
                {"key": "baseline_close", "name": "无脑跟全榜（T+1收盘追→T+2收盘卖）",
                 "desc": "盘后出榜后拖到次日收盘才追，情绪已发酵", "metrics": _metrics_from_ret(base_all, "ret_close_t2", "ret_close_t2")},
                {"key": "elite_all", "name": f"精英席位·全部（{len(elite_set)} 席）",
                 "desc": "只跟近一年5日平均≥3%且成交≥30次的席位，不看开盘涨幅", "metrics": _metrics_from_ret(elite_all)},
                {"key": "elite_main", "name": f"★ 主策略：精英席位 + 开盘涨幅<{MAX_GAP_PCT:.0f}% + 非ST",
                 "desc": "盘后看到精英席位买入，T+1开盘不追高，T+2收盘卖出", "metrics": _metrics_from_ret(elite_main)},
                {"key": "elite_limit", "name": "加强版：主策略 + 上榜日涨停 + 主板",
                 "desc": "只在主策略基础上保留 T 日涨停的主板票（样本更少、胜率略高）", "metrics": _metrics_from_ret(elite_limit)},
                {"key": "elite_consensus", "name": "加强版：2席以上精英共振 + 开盘<5%",
                 "desc": "同一天同一只票被≥2个精英席位同时买入（小样本）", "metrics": _metrics_from_ret(elite_cons)},
                {"key": "top_only", "name": "普通正收益席位（73席中非精英）+ 开盘<5%",
                 "desc": "5日平均为正但不足3%的席位，用来看“差在哪里”", "metrics": _metrics_from_ret(top_only_main)},
            ]
            # 给主策略补充分布信息
            elite_metrics = _metrics_from_ret(elite_main)
            if not elite_main.empty:
                elite_metrics["avg_nseat"] = _r(elite_main["nseat"].mean(), 2)
                elite_metrics["max_gap"] = _r(elite_main["gap"].max(), 2)

            # 模拟账户：主策略 vs 无脑全榜
            calendar = sorted(ev["date"].astype(str).unique().tolist())
            elite_port = _simulate_portfolio(elite_main, calendar, "精英席位跟单")
            base_signals = base_all.copy()
            base_signals["nseat"] = 1
            base_signals["stock_name"] = base_signals["name"]
            base_signals["seats"] = "全榜"
            base_port = _simulate_portfolio(base_signals, calendar, "无脑跟全榜")

            # 主策略分月统计：用已平仓交易（按卖出月份）
            monthly = []
            if elite_port["trades"]:
                tdf = pd.DataFrame(elite_port["trades"])
                tdf["month"] = tdf["exit_date"].astype(str).str[:7]
                eq = pd.DataFrame(elite_port["curve"])
                eq["month"] = eq["date"].astype(str).str[:7]
                prev_end = INITIAL_CAPITAL
                for m in sorted(set(tdf["month"].astype(str)) | set(eq["month"].astype(str))):
                    g = tdf[tdf["month"] == m]
                    gm = eq[eq["month"] == m]
                    if gm.empty:
                        continue
                    last_eq = float(gm["equity"].iloc[-1])
                    port_ret = (last_eq / prev_end - 1.0) * 100.0 if prev_end > 0 else 0.0
                    prev_end = last_eq
                    sig_m = elite_main[elite_main["date"].astype(str).str[:7] == m]
                    monthly.append({
                        "month": m,
                        "signals": int(len(sig_m)),
                        "trades": int(len(g)),
                        "win_rate": _r((g["ret_pct"] > 0).mean() * 100.0, 1) if len(g) else None,
                        "avg_ret": _r(g["ret_pct"].mean(), 2) if len(g) else None,
                        "port_ret": _r(port_ret, 2),
                        "end_equity": _r(last_eq, 0),
                    })
            # 滚动60笔胜率（按平仓顺序）
            rolling = []
            if len(elite_port["trades"]) >= 20:
                rets = [1 if (t["ret_pct"] or 0) > 0 else 0 for t in elite_port["trades"]]
                dates_t = [t["exit_date"] for t in elite_port["trades"]]
                win = 60 if len(rets) >= 60 else 20
                for i in range(win - 1, len(rets)):
                    w = sum(rets[i - win + 1:i + 1]) / win * 100.0
                    if (i - win + 1) % 5 == 0 or i == len(rets) - 1:
                        rolling.append({"date": dates_t[i], "win": _r(w, 1), "window": win})
            # 最近 12 笔已平仓交易
            recent_trades = list(reversed(elite_port["trades"][-12:]))
            # 净值曲线抽稀（约 80 个点）
            def _thin(curve: List[Dict[str, Any]], max_pts: int = 80) -> List[Dict[str, Any]]:
                if len(curve) <= max_pts:
                    return curve
                step = max(1, len(curve) // max_pts)
                pts = curve[::step]
                if pts[-1] != curve[-1]:
                    pts.append(curve[-1])
                return pts
            report["comparisons"] = comparisons
            report["portfolio"] = {
                "elite": {
                    "metrics": elite_port["metrics"], "curve": _thin(elite_port["curve"]),
                    "trades_recent": recent_trades, "monthly": monthly, "rolling_win": rolling,
                    "skipped": elite_port["skipped"], "start_capital": INITIAL_CAPITAL,
                    "rule": "精英席位买入 + T+1开盘涨幅0~5% + 非ST；T+1开盘买，T+2收盘卖；最多5只，每只20%，双边成本0.14%",
                },
                "baseline": {
                    "metrics": base_port["metrics"], "curve": _thin(base_port["curve"]),
                    "trades": base_port["metrics"].get("trades"),
                    "rule": "所有A股龙虎榜事件，T+1开盘买（涨停买不到剔除），T+2收盘卖；同样5只×20%仓位",
                },
                "elite_trades_count": int(len(elite_port["trades"])),
                "elite_signals_count": int(len(elite_main)),
                "base_signals_count": int(len(base_all)),
            }
            # 给 summary 一个扁平入口
            report["summary"] = {
                "events": int(len(ev)), "latest_date": latest,
                "elite_seats": len(elite_set), "top_seats": len(top_set),
                "elite_main": elite_metrics,
                "baseline_open": _metrics_from_ret(base_all),
                "baseline_close": _metrics_from_ret(base_all, "ret_close_t2", "ret_close_t2"),
                "elite_portfolio": elite_port["metrics"],
                "baseline_portfolio": base_port["metrics"],
                "today_count": len(today_section.get("rows") or []),
                "today_elite_signals": len([s for s in (today_section.get("elite_signals") or []) if not s.get("is_st")]),
                "kline_ok": True,
            }
            report["has_backtest"] = True
        else:
            # 没有本地日线缓存：降级到榜单口径统计 + 席位榜 + 今日榜（不编造可执行回测）
            report["has_backtest"] = False
            report["comparisons"] = []
            report["portfolio"] = {}
            report["summary"] = {
                "events": int(len(ev)), "latest_date": latest,
                "elite_seats": len(elite_set), "top_seats": len(top_set),
                "elite_main": None, "baseline_open": None, "baseline_close": None,
                "elite_portfolio": None, "baseline_portfolio": None,
                "today_count": len(today_section.get("rows") or []),
                "today_elite_signals": len([s for s in (today_section.get("elite_signals") or []) if not s.get("is_st")]),
                "kline_ok": False,
            }
            report["note"] = "本地缺少 .cache/lhb/kline.pkl，本次只展示榜单口径统计与席位榜；可执行回测待缓存恢复后自动生成。"
        return report
    except Exception as exc:
        # 构建失败时尝试使用仓库内快照，保证页面和门户不崩
        snap = Path(snapshot_path) if snapshot_path else Path(root) / "stock_research" / "data" / "lhb_snapshot.json"
        cached_snap = _load_json(snap)
        if cached_snap and cached_snap.get("ok"):
            cached_snap = dict(cached_snap)
            cached_snap["degraded"] = True
            cached_snap["degraded_reason"] = f"{type(exc).__name__}: {exc}"
            cached_snap["generated_at"] = now.strftime("%Y-%m-%d %H:%M")
            return cached_snap
        return {"ok": False, "reason": f"{type(exc).__name__}: {exc}"}


def write_snapshot(report: Dict[str, Any], root: Optional[Path] = None) -> Path:
    root = Path(root) if root else DEFAULT_ROOT
    path = root / "stock_research" / "data" / "lhb_snapshot.json"
    _save_json(path, report)
    return path


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="龙虎榜跟单模拟")
    ap.add_argument("--refresh", action="store_true", help="强制刷新网络缓存")
    ap.add_argument("--snapshot", action="store_true", help="把完整结果写入 stock_research/data/lhb_snapshot.json")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    rep = build_lhb_report(DEFAULT_ROOT, refresh=args.refresh)
    if args.snapshot and rep.get("ok"):
        p = write_snapshot(rep, DEFAULT_ROOT)
        print("snapshot written:", p)
    if not args.quiet:
        print(json.dumps({
            "ok": rep.get("ok"), "latest_date": rep.get("latest_date"),
            "window": rep.get("window"), "summary": rep.get("summary"),
        }, ensure_ascii=False, indent=2))