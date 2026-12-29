"""盘中模拟实盘（realtime_paper.py）。

在日频「收盘出信号、下一交易日开盘成交」模拟盘之上，增加一层
真实盘中行情执行与实时净值跟踪：

1. 每个交易日开盘前/开盘后，读取 ``paper_state.json`` 中昨日收盘生成的待执行委托；
2. 用腾讯实时行情里的「今日开盘价」作为成交基准（与日频模拟盘规则一致），
   按 T+1、100 股整数倍、涨跌停、开盘涨幅区间、佣金/印花税/过户费/滑点模拟成交；
3. 交易时段内用实时快照按最新价盯市，逐日持久化账户、持仓、委托、成交和日内净值；
4. 网页端 15 秒直连实时行情刷新净值/持仓/图表，服务端状态每日自动提交上线。

所有账户均为虚拟资金，不接券商、不发真实委托，仅用于策略验证。
"""

from __future__ import annotations

import json
import math
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple
from zoneinfo import ZoneInfo

import requests

from .paper_trading import STRATEGIES

ROOT = Path(__file__).resolve().parents[2]
STATE_PATH = ROOT / "stock_research" / "data" / "realtime_paper_state.json"
PAPER_STATE_PATH = ROOT / "stock_research" / "data" / "paper_state.json"
DOCS_HTML_PATH = ROOT / "docs" / "realtime_paper.html"
MANIFEST_PATH = ROOT / "docs" / "manifest.json"
CACHE_DIR = ROOT / ".cache" / "realtime"

CN_TZ = ZoneInfo("Asia/Shanghai")
REMOTE_PAPER_STATE = (
    "https://raw.githubusercontent.com/wy2131956517/alphascope-stock-research/main/"
    "stock_research/data/paper_state.json"
)
QUOTE_URL = "https://qt.gtimg.cn/q={codes}"
BENCHMARK_CODE = "510300"
BENCHMARK_NAME = "沪深300ETF"
INITIAL_CAPITAL = 1_000_000.0

# 与 paper_trading.py 保持一致的成本与滑点假设
COMMISSION = 0.00025
MIN_COMMISSION = 5.0
STAMP_DUTY = 0.0005
TRANSFER_FEE = 0.00001
SLIPPAGE = 0.0005

SAMPLE_INTERVAL_SEC = 30
INTRADAY_MAX_POINTS = 600

_QUOTE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Referer": "https://gu.qq.com/",
}


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------


def now_cn() -> datetime:
    return datetime.now(CN_TZ)


def _now_str(dt: Optional[datetime] = None) -> str:
    dt = dt or now_cn()
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def tencent_code(code: str) -> str:
    """把 6 位代码转为腾讯行情代码（sh/sz/bj 前缀，92/8/4 优先归北交所）。"""
    c = str(code or "").strip().lower()
    if c.startswith(("sh", "sz", "bj")):
        return c
    c = c.split(".")[0]
    if c.startswith(("92", "8", "4")):
        return "bj" + c
    if c.startswith(("6", "9", "5")):
        return "sh" + c
    return "sz" + c


def pure_code(tencent_or_code: str) -> str:
    s = str(tencent_or_code or "").strip().lower()
    if s.startswith(("sh", "sz", "bj")):
        return s[2:]
    return s.split(".")[0]


def _f(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return default
        v = float(value)
        if math.isnan(v):
            return default
        return v
    except Exception:
        return default


def _r(value: Any, digits: int = 2) -> float:
    try:
        return round(float(value), digits)
    except Exception:
        return 0.0


def market_phase(dt: datetime) -> str:
    """A 股交易时段阶段（仅按工作日与时间判断，节假日由行情日期兜底）。"""
    if dt.weekday() >= 5:
        return "周末休市"
    hm = dt.hour * 100 + dt.minute
    if hm < 915:
        return "未开盘"
    if hm < 930:
        return "集合竞价"
    if hm <= 1130:
        return "交易中"
    if hm < 1300:
        return "午间休市"
    if hm <= 1500:
        return "交易中"
    return "已收盘"


def _parse_quote_line(line: str) -> Optional[Dict[str, Any]]:
    if '="' not in line:
        return None
    key, rest = line.split('="', 1)
    key = key.strip()
    if not key.startswith("v_"):
        return None
    tc = key[2:].strip()
    raw = rest.rsplit('"', 1)[0]
    p = raw.split("~")
    if len(p) < 35:
        return None
    code = str(p[2] or pure_code(tc)).strip()
    price = _f(p[3])
    prev_close = _f(p[4])
    open_price = _f(p[5])
    volume = _f(p[6])
    ts = str(p[30] if len(p) > 30 else "").strip()
    quote_date = ""
    quote_time = ""
    if len(ts) >= 14 and ts[:14].isdigit():
        quote_date = f"{ts[0:4]}-{ts[4:6]}-{ts[6:8]}"
        quote_time = f"{ts[8:10]}:{ts[10:12]}:{ts[12:14]}"
    limit_up = _f(p[47]) if len(p) > 47 else 0.0
    limit_down = _f(p[48]) if len(p) > 48 else 0.0
    if limit_up <= 0 or limit_down <= 0:
        if code.startswith(("92", "8", "4")):
            ratio = 0.30
        elif code.startswith(("300", "301", "302", "688", "689")):
            ratio = 0.20
        elif "ST" in str(p[1] or "").upper():
            ratio = 0.05
        else:
            ratio = 0.10
        if prev_close > 0:
            limit_up = limit_up or round(prev_close * (1 + ratio), 2)
            limit_down = limit_down or round(prev_close * (1 - ratio), 2)
    pct = _f(p[32]) if len(p) > 32 else 0.0
    if pct == 0.0 and prev_close > 0 and price > 0:
        pct = (price / prev_close - 1.0) * 100.0
    bids: List[Dict[str, float]] = []
    asks: List[Dict[str, float]] = []
    for level in range(5):
        bp = _f(p[9 + level * 2]) if len(p) > 9 + level * 2 else 0.0
        bv = _f(p[10 + level * 2]) if len(p) > 10 + level * 2 else 0.0
        ap = _f(p[19 + level * 2]) if len(p) > 19 + level * 2 else 0.0
        av = _f(p[20 + level * 2]) if len(p) > 20 + level * 2 else 0.0
        if bp > 0:
            bids.append({"price": bp, "volume": bv})
        if ap > 0:
            asks.append({"price": ap, "volume": av})
    return {
        "tencent_code": tc,
        "code": code,
        "name": str(p[1] or code).strip(),
        "price": price,
        "prev_close": prev_close,
        "open": open_price,
        "high": _f(p[33]) if len(p) > 33 else 0.0,
        "low": _f(p[34]) if len(p) > 34 else 0.0,
        "volume": volume,
        "amount": _f(p[37]) if len(p) > 37 else 0.0,
        "turnover": _f(p[38]) if len(p) > 38 else 0.0,
        "amplitude": _f(p[43]) if len(p) > 43 else 0.0,
        "vol_ratio": _f(p[49]) if len(p) > 49 else 0.0,
        "avg": _f(p[51]) if len(p) > 51 else 0.0,
        "bids": bids,
        "asks": asks,
        "bid1": bids[0]["price"] if bids else 0.0,
        "ask1": asks[0]["price"] if asks else 0.0,
        "outer_vol": _f(p[7]) if len(p) > 7 else 0.0,
        "inner_vol": _f(p[8]) if len(p) > 8 else 0.0,
        "pct": pct,
        "limit_up": limit_up,
        "limit_down": limit_down,
        "quote_date": quote_date,
        "quote_time": quote_time,
        "quote_ts": ts,
    }


def fetch_quotes(codes: Iterable[str], timeout: float = 8.0) -> Dict[str, Dict[str, Any]]:
    """批量抓取腾讯实时行情，返回 {腾讯代码: 行情字典}。"""
    tcs: List[str] = []
    seen = set()
    for c in codes:
        tc = tencent_code(c)
        if tc and tc not in seen:
            seen.add(tc)
            tcs.append(tc)
    if not tcs:
        return {}
    out: Dict[str, Dict[str, Any]] = {}
    for i in range(0, len(tcs), 50):
        batch = tcs[i : i + 50]
        text = ""
        for attempt in range(2):
            try:
                resp = requests.get(
                    QUOTE_URL.format(codes=",".join(batch)),
                    headers=_QUOTE_HEADERS,
                    timeout=timeout,
                )
                if resp.status_code == 200 and "~" in resp.text:
                    resp.encoding = "gbk"
                    text = resp.text
                    break
            except Exception:
                time.sleep(0.3 if attempt == 0 else 0.8)
        for line in text.splitlines():
            q = _parse_quote_line(line)
            if q and q.get("tencent_code"):
                out[q["tencent_code"]] = q
    return out


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def _load_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


# ---------------------------------------------------------------------------
# 状态与账户
# ---------------------------------------------------------------------------


_ACCOUNT_META_KEYS = (
    "name",
    "horizon_label",
    "horizon",
    "group",
    "kind",
    "color",
    "rule",
    "tag",
    "bias_note",
    "regime_rule",
    "stop_rule",
    "rebalance_days",
    "stop_loss",
)


def _strategy_meta() -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for s in STRATEGIES:
        item: Dict[str, Any] = {"id": s["id"], "name": s.get("name") or s["id"]}
        for k in _ACCOUNT_META_KEYS:
            if k == "name":
                continue
            if k in ("rebalance_days", "stop_loss"):
                item[k] = s.get(k)
            else:
                item[k] = s.get(k) or ""
        item["color"] = item.get("color") or "#2563eb"
        out.append(item)
    return out


def _new_account(meta: Dict[str, Any]) -> Dict[str, Any]:
    acc: Dict[str, Any] = {
        "id": meta["id"],
        "name": meta["name"],
        "initial": INITIAL_CAPITAL,
        "cash": INITIAL_CAPITAL,
        "positions": {},
        "processed_signal_dates": [],
        "equity": INITIAL_CAPITAL,
        "market_value": 0.0,
        "day_start_equity": INITIAL_CAPITAL,
        "day_pnl": 0.0,
        "day_ret_pct": 0.0,
        "total_ret_pct": 0.0,
        "last_equity": INITIAL_CAPITAL,
        "equity_history": [],
    }
    for k in _ACCOUNT_META_KEYS:
        if k == "name":
            continue
        acc[k] = meta.get(k) if k in ("rebalance_days", "stop_loss") else (meta.get(k) or "")
    acc["color"] = acc.get("color") or "#2563eb"
    return acc


def new_state(now: Optional[datetime] = None) -> Dict[str, Any]:
    now = now or now_cn()
    accounts = {m["id"]: _new_account(m) for m in _strategy_meta()}
    initial_total = sum(a["initial"] for a in accounts.values())
    return {
        "version": 1,
        "created_at": _now_str(now),
        "updated_at": _now_str(now),
        "session_date": None,
        "market_status": market_phase(now),
        "accounts": accounts,
        "orders": [],
        "trades": [],
        "daily_history": [],
        "day": {},
        "totals": {
            "initial": initial_total,
            "cash": initial_total,
            "market_value": 0.0,
            "equity": initial_total,
            "day_start_equity": initial_total,
            "day_pnl": 0.0,
            "day_ret_pct": 0.0,
            "total_pnl": 0.0,
            "total_ret_pct": 0.0,
            "positions_count": 0,
            "orders_today": 0,
            "trades_today": 0,
        },
        "benchmark": {},
        "quotes": {},
        "last_quote_time": "",
        "last_cycle_at": "",
        "last_error": "",
        "config": {
            "interval_sec": 5,
            "sample_interval_sec": SAMPLE_INTERVAL_SEC,
            "initial_capital_per_account": INITIAL_CAPITAL,
            "commission": COMMISSION,
            "min_commission": MIN_COMMISSION,
            "stamp_duty": STAMP_DUTY,
            "transfer_fee": TRANSFER_FEE,
            "slippage": SLIPPAGE,
        },
    }


def load_state(root: Path = ROOT) -> Dict[str, Any]:
    path = root / STATE_PATH.relative_to(ROOT) if root != ROOT else STATE_PATH
    data = _load_json(path, None)
    if not isinstance(data, dict) or not data.get("accounts"):
        return new_state()
    state = data
    state.setdefault("orders", [])
    state.setdefault("trades", [])
    state.setdefault("daily_history", [])
    state.setdefault("day", {})
    state.setdefault("totals", {})
    state.setdefault("quotes", {})
    state.setdefault("benchmark", {})
    state.setdefault("config", {})
    # 补齐新增策略账户
    for meta in _strategy_meta():
        sid = meta["id"]
        if sid not in state["accounts"]:
            state["accounts"][sid] = _new_account(meta)
        else:
            acc = state["accounts"][sid]
            for k in _ACCOUNT_META_KEYS:
                val = meta.get(k)
                if k in ("rebalance_days", "stop_loss"):
                    if val is not None:
                        acc[k] = val
                elif val:
                    acc[k] = val
                else:
                    acc.setdefault(k, "")
            acc.setdefault("positions", {})
            acc.setdefault("processed_signal_dates", [])
            acc.setdefault("initial", INITIAL_CAPITAL)
            acc.setdefault("cash", INITIAL_CAPITAL)
            acc.setdefault("equity", acc.get("cash", INITIAL_CAPITAL))
            acc.setdefault("market_value", 0.0)
            acc.setdefault("day_start_equity", acc.get("equity", INITIAL_CAPITAL))
            acc.setdefault("last_equity", acc.get("equity", INITIAL_CAPITAL))
            hist = acc.get("equity_history")
            if not isinstance(hist, list):
                hist = []
            if not hist and state.get("session_date"):
                # 旧状态首次升级时，以当前快照作为历史曲线的起点，不虚构更早净值
                hist.append(
                    {
                        "date": state.get("session_date"),
                        "equity": _r(acc.get("equity"), 2),
                        "cash": _r(acc.get("cash"), 2),
                        "market_value": _r(acc.get("market_value"), 2),
                        "positions": len(acc.get("positions") or {}),
                    }
                )
            acc["equity_history"] = hist[-250:]
    return state


def save_state(state: Dict[str, Any], root: Path = ROOT) -> Path:
    state["updated_at"] = _now_str()
    path = root / STATE_PATH.relative_to(ROOT) if root != ROOT else STATE_PATH
    _atomic_write_json(path, state)
    return path


# ---------------------------------------------------------------------------
# 信号来源与交易日初始化
# ---------------------------------------------------------------------------


def _load_paper_state_local(root: Path) -> Dict[str, Any]:
    path = root / PAPER_STATE_PATH.relative_to(ROOT) if root != ROOT else PAPER_STATE_PATH
    data = _load_json(path, {}) or {}
    return data if isinstance(data, dict) else {}


def load_signal_orders(
    root: Path = ROOT,
    today: str = "",
    sync_remote: bool = False,
) -> Tuple[Dict[str, List[Dict[str, Any]]], str]:
    """读取日频模拟盘最新待执行委托，只返回 signal_date < today 的订单。"""
    doc = None
    source_name = "本地 paper_state.json"
    if sync_remote:
        try:
            resp = requests.get(
                REMOTE_PAPER_STATE,
                headers=_QUOTE_HEADERS,
                timeout=10,
            )
            if resp.status_code == 200:
                remote = resp.json()
                if isinstance(remote, dict) and remote.get("strategies"):
                    doc = remote
                    source_name = "远端 paper_state.json"
        except Exception:
            doc = None
    if doc is None:
        doc = _load_paper_state_local(root)
    out: Dict[str, List[Dict[str, Any]]] = {}
    strategies = doc.get("strategies") or {}
    if not isinstance(strategies, dict):
        return out, source_name
    for sid, acc in strategies.items():
        pending = (acc or {}).get("pending_orders") or []
        # 只处理真正来自前一个交易日的委托；当日盘后刚生成的新信号不在今天执行
        valid = [
            dict(o)
            for o in pending
            if isinstance(o, dict) and str(o.get("signal_date") or "") < str(today)
        ]
        if valid:
            out[sid] = valid
    return out, source_name


def _quote_for(quotes: Dict[str, Dict[str, Any]], code: str) -> Optional[Dict[str, Any]]:
    return quotes.get(tencent_code(code))


def _quotes_have_today(quotes: Dict[str, Dict[str, Any]], today: str) -> bool:
    bench = quotes.get(tencent_code(BENCHMARK_CODE))
    if bench and bench.get("quote_date") == today:
        return True
    return any(q.get("quote_date") == today for q in quotes.values())


def _mark_positions_close_prices(
    state: Dict[str, Any], quotes: Dict[str, Dict[str, Any]]
) -> None:
    """用昨收价（或最后价）重估持仓，得到新交易日开盘前权益。"""
    for acc in state["accounts"].values():
        mv = 0.0
        for code, pos in (acc.get("positions") or {}).items():
            q = _quote_for(quotes, code)
            if q and q.get("prev_close", 0) > 0:
                px = q["prev_close"]
            else:
                px = _f(pos.get("last_price") or pos.get("cost_price"))
            pos["last_price"] = px
            pos["prev_close"] = q.get("prev_close") if q and q.get("prev_close", 0) > 0 else px
            pos["available_shares"] = int(pos.get("shares") or 0)
            mv += int(pos.get("shares") or 0) * px
        equity = _f(acc.get("cash")) + mv
        acc["market_value"] = _r(mv, 2)
        acc["equity"] = _r(equity, 2)
        acc["day_start_equity"] = _r(equity, 2)
        acc["last_equity"] = _r(equity, 2)
        acc["day_pnl"] = 0.0
        acc["day_ret_pct"] = 0.0


def start_new_day(
    state: Dict[str, Any],
    today: str,
    quotes: Dict[str, Dict[str, Any]],
    now: datetime,
) -> bool:
    if state.get("session_date") == today:
        return False
    # 先把上一交易日收尾
    prev_day = state.get("day") or {}
    if prev_day.get("date") and not prev_day.get("closed"):
        _close_day_record(state, prev_day.get("date"), prev_day.get("close_equity") or _total_equity(state), prev_day.get("intraday") or [])
    _mark_positions_close_prices(state, quotes)
    state["session_date"] = today
    day_start = _r(sum(_f(a.get("equity")) for a in state["accounts"].values()), 2)
    state["day"] = {
        "date": today,
        "day_start_equity": day_start,
        "intraday": [],
        "closed": False,
        "opened_at": now.isoformat(timespec="seconds"),
        "executed_at": "",
        "close_equity": None,
        "high": day_start,
        "low": day_start,
    }
    return True


def _total_equity(state: Dict[str, Any]) -> float:
    return _r(sum(_f(a.get("equity")) for a in state["accounts"].values()), 2)


def _daily_history_append(
    state: Dict[str, Any], date: str, open_eq: float, close_eq: float, n_trades: int, n_orders: int, closed: bool = True
) -> None:
    hist = state.setdefault("daily_history", [])
    existing = next((x for x in hist if x.get("date") == date), None)
    rec = {
        "date": date,
        "day_start_equity": _r(open_eq, 2),
        "close_equity": _r(close_eq, 2),
        "day_pnl": _r(close_eq - open_eq, 2),
        "day_ret_pct": _r((close_eq / open_eq - 1.0) * 100.0 if open_eq else 0.0, 3),
        "trades": int(n_trades),
        "orders": int(n_orders),
        "closed": bool(closed),
    }
    if existing is not None:
        existing.update(rec)
    else:
        hist.append(rec)
        hist.sort(key=lambda x: str(x.get("date") or ""))


def _record_account_history(state: Dict[str, Any], date: str) -> None:
    """把各策略账户当日收盘净值写入账户级历史曲线（按日期幂等覆盖）。"""
    if not date:
        return
    for acc in (state.get("accounts") or {}).values():
        hist = acc.setdefault("equity_history", [])
        equity = _r(acc.get("equity"), 2)
        rec = {
            "date": date,
            "equity": equity,
            "cash": _r(acc.get("cash"), 2),
            "market_value": _r(acc.get("market_value"), 2),
            "positions": sum(1 for p in (acc.get("positions") or {}).values() if int(p.get("shares") or 0) > 0),
        }
        existing = next((x for x in hist if isinstance(x, dict) and str(x.get("date") or "") == date), None)
        if existing is not None:
            existing.update(rec)
        else:
            hist.append(rec)
            hist.sort(key=lambda x: str(x.get("date") or ""))
        del hist[:-250]


def _close_day_record(state: Dict[str, Any], date: str, close_eq: float, intraday: List[Dict[str, Any]]) -> None:
    _record_account_history(state, date)
    day_start = _f((state.get("day") or {}).get("day_start_equity")) or _total_equity(state)
    if not day_start:
        day_start = close_eq
    n_tr = sum(1 for t in state.get("trades", []) if t.get("date") == date)
    n_or = sum(1 for o in state.get("orders", []) if o.get("date") == date)
    _daily_history_append(state, date, day_start, close_eq, n_tr, n_or, True)
    if state.get("day", {}).get("date") == date:
        state["day"]["closed"] = True
        state["day"]["close_equity"] = _r(close_eq, 2)


# ---------------------------------------------------------------------------
# 开盘委托执行（真实开盘价模拟撮合）
# ---------------------------------------------------------------------------


def _order_fee_buy(gross: float) -> float:
    return max(gross * COMMISSION, MIN_COMMISSION) + gross * TRANSFER_FEE


def _order_fee_sell(gross: float) -> float:
    return max(gross * COMMISSION, MIN_COMMISSION) + gross * STAMP_DUTY + gross * TRANSFER_FEE


def _live_open_day_ret_pct(acc: Dict[str, Any], quotes: Dict[str, Dict[str, Any]]) -> Optional[float]:
    """按当日开盘价/最新价估算当前账户日内涨跌幅(%)，确保 09:31 盘前下单时 -2.5% 熔断能真实生效。"""
    day_start = _f(acc.get("day_start_equity"))
    if day_start > 0:
        cash = _f(acc.get("cash"))
        mv = 0.0
        for c, p in (acc.get("positions") or {}).items():
            sh = int(p.get("shares") or 0)
            if sh <= 0:
                continue
            q = _quote_for(quotes, c)
            px = _f((q or {}).get("open")) or _f((q or {}).get("price")) or _f(p.get("last_price")) or _f(p.get("cost_price"))
            mv += sh * px
        eq_live = cash + mv
        if eq_live > 0:
            return (eq_live / day_start - 1.0) * 100.0
    raw_dr = acc.get("day_ret_pct")
    if raw_dr is not None and raw_dr != "":
        try:
            v = float(raw_dr)
            if math.isfinite(v):
                return v
        except (TypeError, ValueError):
            pass
    eq_now = _f(acc.get("equity"))
    eq_prev = _f(acc.get("day_start_equity")) or _f(acc.get("prev_equity"))
    if eq_now > 0 and eq_prev > 0:
        return (eq_now / eq_prev - 1.0) * 100.0
    return None


def _calc_hold_days(entry_date: str, today: str) -> Optional[int]:
    if not entry_date or not today:
        return None
    try:
        d0 = datetime.strptime(entry_date[:10], "%Y-%m-%d").date()
        d1 = datetime.strptime(today[:10], "%Y-%m-%d").date()
        return max(1, (d1 - d0).days)
    except Exception:
        return None


def execute_open_orders(
    state: Dict[str, Any],
    signal_orders: Dict[str, List[Dict[str, Any]]],
    quotes: Dict[str, Dict[str, Any]],
    today: str,
    now: datetime,
) -> List[Dict[str, Any]]:
    """按今日开盘价执行昨日收盘信号（含前日跌停/停牌顺延卖单）；同一天/同一信号日只执行一次。"""
    executed: List[Dict[str, Any]] = []
    now_s = now.strftime("%H:%M:%S")
    orders_store = state.setdefault("orders", [])
    trades_store = state.setdefault("trades", [])

    # 合并新信号策略与含顺延卖单(retry_sells)的策略账户
    all_sids: List[str] = list(signal_orders.keys())
    for sid, acc in (state.get("accounts") or {}).items():
        if (acc or {}).get("retry_sells") and sid not in signal_orders:
            all_sids.append(sid)

    for sid in all_sids:
        acc = state["accounts"].get(sid)
        if not acc:
            continue
        orders = signal_orders.get(sid) or []
        done_dates = {str(x) for x in acc.get("processed_signal_dates") or []}
        fresh = [o for o in orders if str(o.get("signal_date") or "") not in done_dates]
        latest_sig = ""
        if fresh:
            # 每天只执行最新一个信号日的委托，避免延迟启动时把旧信号当新信号
            latest_sig = max(str(o.get("signal_date") or "") for o in fresh)
            if latest_sig >= today:
                fresh = []
                latest_sig = ""
            else:
                fresh = [o for o in fresh if str(o.get("signal_date") or "") == latest_sig]

        # 取出前日因跌停/停牌顺延的待卖单（今日尚未重试过）
        retry_queue = [
            dict(ro)
            for ro in (acc.get("retry_sells") or [])
            if isinstance(ro, dict) and str(ro.get("last_retry_date") or "") != today
        ]
        if not fresh and not retry_queue:
            continue

        # 合并待执行队列（去重同代码卖单；卖出先于买入，与 paper_trading.execute_orders 一致）
        fresh_sell_codes = {pure_code(o.get("code") or "") for o in fresh if str(o.get("side") or "").upper() == "SELL"}
        merged_sells = [o for o in fresh if str(o.get("side") or "").upper() == "SELL"] + [
            ro for ro in retry_queue if pure_code(ro.get("code") or "") not in fresh_sell_codes
        ]
        ordered = merged_sells + [o for o in fresh if str(o.get("side") or "").upper() != "SELL"]
        positions = acc.setdefault("positions", {})
        next_retry_sells: List[Dict[str, Any]] = [
            dict(ro)
            for ro in (acc.get("retry_sells") or [])
            if isinstance(ro, dict) and str(ro.get("last_retry_date") or "") == today
        ]
        any_processed = False
        for idx, o in enumerate(ordered):
            side = str(o.get("side") or "").upper()
            code = pure_code(o.get("code") or "")
            sig_for_order = str(o.get("signal_date") or latest_sig or today)
            tc = tencent_code(code)
            q = quotes.get(tc)
            rec: Dict[str, Any] = {
                "order_id": f"{today}|{sid}|{sig_for_order}|{idx}|{side}|{code}",
                "date": today,
                "time": now_s,
                "strategy_id": sid,
                "strategy_name": acc.get("name") or sid,
                "horizon_label": acc.get("horizon_label") or "",
                "signal_date": sig_for_order,
                "side": side,
                "code": code,
                "name": (o.get("name") or (q or {}).get("name") or code),
                "order_amount": _r(o.get("amount"), 2) if o.get("amount") is not None else None,
                "order_shares": int(o.get("shares") or 0) if o.get("shares") is not None else None,
                "reason": o.get("reason") or ("调仓买入" if side != "SELL" else "调出"),
                "score": o.get("score"),
                "price_hint": o.get("price_hint"),
                "status": "SKIPPED",
                "skip_reason": "",
                "fill_price": None,
                "fill_shares": 0,
                "amount": 0.0,
                "fee": 0.0,
                "pnl": None,
                "pnl_pct": None,
                "price_basis": "今日开盘价",
            }
            def _defer_sell_if_held(reason_txt: str) -> None:
                if side == "SELL" and int((positions.get(code) or {}).get("shares") or 0) > 0:
                    entry = dict(o)
                    entry["side"] = "SELL"
                    entry["code"] = code
                    entry["signal_date"] = sig_for_order
                    entry["last_retry_date"] = today
                    entry["defer_reason"] = reason_txt
                    next_retry_sells.append(entry)

            if not q:
                rec["skip_reason"] = "无实时行情"
                orders_store.append(rec)
                _defer_sell_if_held(rec["skip_reason"])
                any_processed = True
                continue
            if q.get("quote_date") != today:
                # 若整批行情已有今日交易数据而单只仍非今日（如停牌），记录跳过并标记已处理，卖单顺延次日重试
                rec["skip_reason"] = "停牌或今日无行情"
                orders_store.append(rec)
                _defer_sell_if_held(rec["skip_reason"])
                any_processed = True
                continue
            open_px = _f(q.get("open"))
            prev_close = _f(q.get("prev_close"))
            vol = _f(q.get("volume"))
            if open_px <= 0:
                rec["skip_reason"] = "今日开盘价缺失"
                orders_store.append(rec)
                _defer_sell_if_held(rec["skip_reason"])
                any_processed = True
                continue
            if vol <= 0:
                rec["skip_reason"] = "停牌或无成交"
                orders_store.append(rec)
                _defer_sell_if_held(rec["skip_reason"])
                any_processed = True
                continue
            limit_up = _f(q.get("limit_up"))
            limit_down = _f(q.get("limit_down"))

            if side == "SELL":
                pos = positions.get(code)
                if not pos:
                    rec["skip_reason"] = "无持仓"
                    orders_store.append(rec)
                    any_processed = True
                    continue
                total_shares = int(pos.get("shares") or 0)
                avail = int(pos.get("available_shares") if pos.get("available_shares") is not None else total_shares)
                if total_shares <= 0:
                    rec["skip_reason"] = "无持仓"
                    orders_store.append(rec)
                    any_processed = True
                    continue
                if avail <= 0:
                    rec["skip_reason"] = "T+1 当日买入不可卖"
                    orders_store.append(rec)
                    _defer_sell_if_held(rec["skip_reason"])
                    any_processed = True
                    continue
                req_shares = int(o.get("shares") or total_shares)
                shares = min(req_shares, total_shares, avail)
                # 跌停封死卖不出，顺延至下一交易日继续挂卖
                if limit_down > 0 and open_px <= limit_down * 1.002:
                    rec["skip_reason"] = "跌停无法卖出（已顺延次日重试）"
                    orders_store.append(rec)
                    _defer_sell_if_held("跌停无法卖出")
                    any_processed = True
                    continue
                px = open_px * (1.0 - SLIPPAGE)
                gross = shares * px
                fee = _order_fee_sell(gross)
                net = gross - fee
                cost_basis = shares * _f(pos.get("cost_price"))
                pnl = net - cost_basis
                pnl_pct = (pnl / cost_basis * 100.0) if cost_basis > 0 else 0.0
                entry_date = str(pos.get("entry_date") or "")
                hold_days = _calc_hold_days(entry_date, today)
                acc["cash"] = _f(acc.get("cash")) + net
                if shares >= total_shares:
                    positions.pop(code, None)
                else:
                    pos["shares"] = total_shares - shares
                    pos["available_shares"] = avail - shares
                    if o.get("tp1_partial"):
                        pos["tp1_done"] = True
                rec.update(
                    {
                        "status": "FILLED",
                        "fill_price": _r(px, 3),
                        "fill_shares": int(shares),
                        "amount": _r(gross, 2),
                        "fee": _r(fee, 2),
                        "pnl": _r(pnl, 2),
                        "pnl_pct": _r(pnl_pct, 2),
                    }
                )
                trades_store.append(
                    {
                        "trade_id": rec["order_id"],
                        "date": today,
                        "time": now_s,
                        "entry_date": entry_date or None,
                        "hold_days": hold_days,
                        "strategy_id": sid,
                        "strategy_name": acc.get("name") or sid,
                        "side": "SELL",
                        "code": code,
                        "name": rec["name"],
                        "price": _r(px, 3),
                        "shares": int(shares),
                        "amount": _r(gross, 2),
                        "fee": _r(fee, 2),
                        "pnl": _r(pnl, 2),
                        "pnl_pct": _r(pnl_pct, 2),
                        "reason": rec["reason"],
                        "signal_date": sig_for_order,
                    }
                )
                orders_store.append(rec)
                executed.append(rec)
                any_processed = True
            else:
                # 硬风控闸门（fail-closed）：Kill Switch 与单日亏损熔断仅拦截新开仓 BUY，不影响止损/平仓 SELL
                ks_on = os.environ.get("ALPHASCOPE_KILL_SWITCH", "").strip().lower() in ("1", "true", "yes")
                if ks_on:
                    rec["skip_reason"] = "Kill Switch 已启用：暂停新开仓"
                    orders_store.append(rec)
                    any_processed = True
                    continue
                day_ret = _live_open_day_ret_pct(acc, quotes)
                if day_ret is not None and math.isfinite(day_ret) and day_ret <= -2.5:
                    rec["skip_reason"] = f"触发单日回撤熔断（{day_ret:.2f}% ≤ -2.5%）：当日暂停新开仓"
                    orders_store.append(rec)
                    any_processed = True
                    continue
                if limit_up > 0 and open_px >= limit_up * 0.998:
                    rec["skip_reason"] = "涨停无法买入"
                    orders_store.append(rec)
                    any_processed = True
                    continue
                if prev_close > 0:
                    gap = open_px / prev_close - 1.0
                    gmin = o.get("gap_min")
                    gmax = o.get("gap_max")
                    if gmin is not None and gap < float(gmin):
                        rec["skip_reason"] = f"开盘涨幅 {gap * 100:.2f}% 低于下限 {float(gmin) * 100:.0f}%"
                        orders_store.append(rec)
                        any_processed = True
                        continue
                    if gmax is not None and gap >= float(gmax):
                        rec["skip_reason"] = f"开盘涨幅 {gap * 100:.2f}% 达到上限 {float(gmax) * 100:.0f}%"
                        orders_store.append(rec)
                        any_processed = True
                        continue
                px = open_px * (1.0 + SLIPPAGE)
                budget = min(_f(o.get("amount")), _f(acc.get("cash")))
                if budget < px * 100:
                    rec["skip_reason"] = "可用资金不足一手"
                    orders_store.append(rec)
                    any_processed = True
                    continue
                shares = int(budget // (px * 100)) * 100
                if shares <= 0:
                    rec["skip_reason"] = "可用资金不足一手"
                    orders_store.append(rec)
                    any_processed = True
                    continue
                while shares > 0:
                    gross = shares * px
                    fee = _order_fee_buy(gross)
                    if gross + fee <= _f(acc.get("cash")) + 1e-6:
                        break
                    shares -= 100
                if shares <= 0:
                    rec["skip_reason"] = "可用资金不足一手"
                    orders_store.append(rec)
                    any_processed = True
                    continue
                gross = shares * px
                fee = _order_fee_buy(gross)
                total = gross + fee
                acc["cash"] = _f(acc.get("cash")) - total
                old = positions.get(code)
                if old and int(old.get("shares") or 0) > 0:
                    old_shares = int(old.get("shares") or 0)
                    old_cost = old_shares * _f(old.get("cost_price"))
                    new_shares = old_shares + shares
                    old_avail = int(old.get("available_shares") if old.get("available_shares") is not None else old_shares)
                    old.update(
                        {
                            "shares": new_shares,
                            "available_shares": old_avail,
                            "cost_price": _r((old_cost + total) / new_shares, 4),
                            "weighted_cost": _r((old_cost + total) / new_shares, 4),
                            "name": rec["name"],
                            "tencent_code": tc,
                        }
                    )
                    pos = old
                else:
                    pos = {
                        "code": code,
                        "tencent_code": tc,
                        "name": rec["name"],
                        "shares": int(shares),
                        # A 股 T+1：当日买入的股份当日不可卖
                        "available_shares": 0,
                        "cost_price": _r(total / shares, 4),
                        "weighted_cost": _r(total / shares, 4),
                        "entry_date": today,
                        "signal_date": latest_sig,
                    }
                    positions[code] = pos
                pos["last_price"] = open_px
                pos["prev_close"] = prev_close or open_px
                rec.update(
                    {
                        "status": "FILLED",
                        "fill_price": _r(px, 3),
                        "fill_shares": int(shares),
                        "amount": _r(gross, 2),
                        "fee": _r(fee, 2),
                    }
                )
                trades_store.append(
                    {
                        "trade_id": rec["order_id"],
                        "date": today,
                        "time": now_s,
                        "strategy_id": sid,
                        "strategy_name": acc.get("name") or sid,
                        "side": "BUY",
                        "code": code,
                        "name": rec["name"],
                        "price": _r(px, 3),
                        "shares": int(shares),
                        "amount": _r(gross, 2),
                        "fee": _r(fee, 2),
                        "pnl": None,
                        "pnl_pct": None,
                        "reason": rec["reason"],
                        "signal_date": latest_sig,
                    }
                )
                orders_store.append(rec)
                executed.append(rec)
                any_processed = True
        acc["retry_sells"] = next_retry_sells[-30:]
        if any_processed and latest_sig:
            acc.setdefault("processed_signal_dates", []).append(latest_sig)
            acc["processed_signal_dates"] = acc["processed_signal_dates"][-120:]
    if executed or any(acc.get("processed_signal_dates") for acc in state["accounts"].values()):
        # 仅当今天确实处理过至少一个账户的委托时记录
        if executed or state.get("session_date") == today:
            state.setdefault("day", {})["executed_at"] = now.isoformat(timespec="seconds")
    return executed


def execute_lhb_close_sells(
    state: Dict[str, Any],
    quotes: Dict[str, Dict[str, Any]],
    today: str,
    now: datetime,
) -> List[Dict[str, Any]]:
    """龙虎榜精英跟单 T+2 尾盘/收盘自动卖出（与 paper_trading._sell_lhb_due 对齐）。

    规则：凡 entry_date < today 且有可用股数的 lhb_elite 持仓，在 14:55 及之后按实时价扣除滑点与费税卖出；
    停牌或跌停封死时顺延至下一交易日。
    """
    if now.hour * 100 + now.minute < 1455:
        return []
    acc = (state.get("accounts") or {}).get("lhb_elite")
    if not acc:
        return []
    positions = acc.get("positions") or {}
    if not positions:
        return []
    executed: List[Dict[str, Any]] = []
    now_s = now.strftime("%H:%M:%S")
    orders_store = state.setdefault("orders", [])
    trades_store = state.setdefault("trades", [])
    done_keys = {str(o.get("order_id") or "") for o in orders_store if o.get("date") == today and o.get("strategy_id") == "lhb_elite"}

    for code in list(positions.keys()):
        pos = positions.get(code) or {}
        entry_date = str(pos.get("entry_date") or "")
        if not entry_date or entry_date >= today:
            continue
        shares = int(pos.get("shares") or 0)
        avail = int(pos.get("available_shares") if pos.get("available_shares") is not None else shares)
        if shares <= 0 or avail <= 0:
            continue
        oid = f"{today}|lhb_elite|T2CLOSE|SELL|{code}"
        if oid in done_keys:
            continue
        tc = tencent_code(code)
        q = quotes.get(tc)
        if not q or q.get("quote_date") != today:
            continue
        last_px = _f(q.get("price"))
        vol = _f(q.get("volume"))
        limit_down = _f(q.get("limit_down"))
        if last_px <= 0 or vol <= 0:
            continue
        if limit_down > 0 and last_px <= limit_down * 1.002:
            continue  # 跌停封死顺延
        sell_shares = min(shares, avail)
        px = last_px * (1.0 - SLIPPAGE)
        gross = sell_shares * px
        fee = _order_fee_sell(gross)
        net = gross - fee
        cost_basis = sell_shares * _f(pos.get("cost_price"))
        pnl = net - cost_basis
        pnl_pct = (pnl / cost_basis * 100.0) if cost_basis > 0 else 0.0
        acc["cash"] = _f(acc.get("cash")) + net
        if sell_shares >= shares:
            positions.pop(code, None)
        else:
            pos["shares"] = shares - sell_shares
            pos["available_shares"] = avail - sell_shares
        rec = {
            "order_id": oid,
            "date": today,
            "time": now_s,
            "strategy_id": "lhb_elite",
            "strategy_name": acc.get("name") or "龙虎榜精英跟单",
            "horizon_label": acc.get("horizon_label") or "短期博弈",
            "signal_date": str(pos.get("signal_date") or entry_date),
            "side": "SELL",
            "code": code,
            "name": pos.get("name") or q.get("name") or code,
            "order_amount": None,
            "order_shares": int(sell_shares),
            "reason": "龙虎榜规则：T+2 收盘卖出",
            "score": None,
            "price_hint": _r(last_px, 2),
            "status": "FILLED",
            "skip_reason": "",
            "fill_price": _r(px, 3),
            "fill_shares": int(sell_shares),
            "amount": _r(gross, 2),
            "fee": _r(fee, 2),
            "pnl": _r(pnl, 2),
            "pnl_pct": _r(pnl_pct, 2),
            "price_basis": "T+2 尾盘/收盘价",
        }
        orders_store.append(rec)
        trades_store.append(
            {
                "trade_id": oid,
                "date": today,
                "time": now_s,
                "entry_date": entry_date or None,
                "hold_days": _calc_hold_days(entry_date, today),
                "strategy_id": "lhb_elite",
                "strategy_name": rec["strategy_name"],
                "side": "SELL",
                "code": code,
                "name": rec["name"],
                "price": _r(px, 3),
                "shares": int(sell_shares),
                "amount": _r(gross, 2),
                "fee": _r(fee, 2),
                "pnl": _r(pnl, 2),
                "pnl_pct": _r(pnl_pct, 2),
                "reason": rec["reason"],
                "signal_date": rec["signal_date"],
            }
        )
        executed.append(rec)
    return executed


# ---------------------------------------------------------------------------
# 盘中盯市
# ---------------------------------------------------------------------------


def mark_equity(
    state: Dict[str, Any],
    quotes: Dict[str, Dict[str, Any]],
    now: datetime,
    quotes_today: bool = True,
) -> None:
    today = now.date().isoformat()
    day = state.get("day") or {}
    totals = {
        "cash": 0.0,
        "market_value": 0.0,
        "equity": 0.0,
        "day_start_equity": 0.0,
        "day_pnl": 0.0,
        "total_pnl": 0.0,
        "initial": 0.0,
    }
    unique_codes = set()
    for acc in state["accounts"].values():
        positions = acc.get("positions") or {}
        mv = 0.0
        for code, pos in positions.items():
            shares = int(pos.get("shares") or 0)
            unique_codes.add(code)
            q = _quote_for(quotes, code)
            if q and _f(q.get("price")) > 0:
                px = _f(q.get("price"))
                prev = _f(q.get("prev_close")) or px
            else:
                px = _f(pos.get("last_price") or pos.get("cost_price"))
                prev = _f(pos.get("prev_close") or px)
            cost = _f(pos.get("cost_price"))
            pos["tencent_code"] = tencent_code(code)
            pos["last_price"] = _r(px, 3)
            pos["prev_close"] = _r(prev, 3)
            pos["market_value"] = _r(shares * px, 2)
            pos["pnl"] = _r((px - cost) * shares, 2)
            pos["pnl_pct"] = _r((px / cost - 1.0) * 100.0 if cost > 0 else 0.0, 2)
            pos["today_pnl"] = _r((px - prev) * shares, 2)
            mv += shares * px
        cash = _f(acc.get("cash"))
        equity = cash + mv
        day_start = _f(acc.get("day_start_equity")) or _f(acc.get("initial")) or INITIAL_CAPITAL
        initial = _f(acc.get("initial")) or INITIAL_CAPITAL
        acc["market_value"] = _r(mv, 2)
        acc["equity"] = _r(equity, 2)
        acc["day_start_equity"] = _r(day_start, 2)
        acc["day_pnl"] = _r(equity - day_start, 2)
        acc["day_ret_pct"] = _r((equity / day_start - 1.0) * 100.0 if day_start else 0.0, 3)
        acc["total_ret_pct"] = _r((equity / initial - 1.0) * 100.0 if initial else 0.0, 3)
        acc["last_equity"] = _r(equity, 2)
        totals["cash"] += cash
        totals["market_value"] += mv
        totals["equity"] += equity
        totals["day_start_equity"] += day_start
        totals["initial"] += initial
    totals["day_pnl"] = totals["equity"] - totals["day_start_equity"]
    totals["day_ret_pct"] = (
        (totals["equity"] / totals["day_start_equity"] - 1.0) * 100.0 if totals["day_start_equity"] else 0.0
    )
    totals["total_pnl"] = totals["equity"] - totals["initial"]
    totals["total_ret_pct"] = (
        (totals["equity"] / totals["initial"] - 1.0) * 100.0 if totals["initial"] else 0.0
    )
    today_trades = sum(1 for t in state.get("trades", []) if t.get("date") == today)
    today_orders = sum(1 for o in state.get("orders", []) if o.get("date") == today)
    totals["positions_count"] = len(unique_codes)
    totals["trades_today"] = today_trades
    totals["orders_today"] = today_orders
    for k in ("cash", "market_value", "equity", "day_start_equity", "day_pnl", "total_pnl", "initial"):
        totals[k] = _r(totals[k], 2)
    totals["day_ret_pct"] = _r(totals["day_ret_pct"], 3)
    totals["total_ret_pct"] = _r(totals["total_ret_pct"], 3)
    state["totals"] = totals

    bench = quotes.get(tencent_code(BENCHMARK_CODE))
    if bench:
        state["benchmark"] = {
            "code": BENCHMARK_CODE,
            "name": bench.get("name") or BENCHMARK_NAME,
            "price": _r(bench.get("price"), 3),
            "prev_close": _r(bench.get("prev_close"), 3),
            "open": _r(bench.get("open"), 3),
            "pct": _r(bench.get("pct"), 2),
            "quote_date": bench.get("quote_date") or "",
            "quote_time": bench.get("quote_time") or "",
        }
    # 保存精简行情（页面服务端渲染使用，网页端仍会实时刷新）
    slim: Dict[str, Dict[str, Any]] = {}
    for tc, q in quotes.items():
        slim[tc] = {
            "name": q.get("name") or "",
            "code": q.get("code") or "",
            "price": _r(q.get("price"), 3),
            "prev_close": _r(q.get("prev_close"), 3),
            "open": _r(q.get("open"), 3),
            "high": _r(q.get("high"), 3),
            "low": _r(q.get("low"), 3),
            "pct": _r(q.get("pct"), 2),
            "volume": _f(q.get("volume")),
            "amount": _f(q.get("amount")),
            "turnover": _f(q.get("turnover")),
            "amplitude": _f(q.get("amplitude")),
            "vol_ratio": _f(q.get("vol_ratio")),
            "avg": _r(q.get("avg"), 3),
            "bids": q.get("bids") or [],
            "asks": q.get("asks") or [],
            "outer_vol": _f(q.get("outer_vol")),
            "inner_vol": _f(q.get("inner_vol")),
            "limit_up": _r(q.get("limit_up"), 2),
            "limit_down": _r(q.get("limit_down"), 2),
            "quote_date": q.get("quote_date") or "",
            "quote_time": q.get("quote_time") or "",
        }
    state["quotes"] = slim
    # 最新行情时间取行情自身时间，而不是本机刷新时间
    qt = max((str(q.get("quote_time") or "") for q in quotes.values()), default="")
    state["last_quote_time"] = qt

    # 记录日内净值曲线
    day = state.get("day") or {}
    if (
        quotes_today
        and day.get("date") == today
        and not day.get("closed")
        and day.get("executed_at")
        and market_phase(now) in ("交易中", "午间休市", "已收盘")
    ):
        pts = day.setdefault("intraday", [])
        last_t = pts[-1].get("t") if pts else ""
        now_t = now.strftime("%H:%M:%S")
        need = False
        if not pts:
            need = True
        else:
            try:
                h1, m1, s1 = [int(x) for x in str(last_t).split(":")]
                last_sec = h1 * 3600 + m1 * 60 + s1
                cur_sec = now.hour * 3600 + now.minute * 60 + now.second
                need = (cur_sec - last_sec) >= SAMPLE_INTERVAL_SEC or cur_sec < last_sec
            except Exception:
                need = True
        if need and len(pts) < INTRADAY_MAX_POINTS:
            eq = totals["equity"]
            pts.append(
                {
                    "t": now_t,
                    "equity": eq,
                    "day_ret": totals["day_ret_pct"],
                }
            )
            day["high"] = max(_f(day.get("high")) or eq, eq)
            day["low"] = min(_f(day.get("low")) or eq, eq)
        elif pts:
            # 更新最后一个点，避免最后一个点停留在旧值
            pts[-1].update({"equity": totals["equity"], "day_ret": totals["day_ret_pct"]})
            day["high"] = max(_f(day.get("high")) or totals["equity"], totals["equity"])
            day["low"] = min(_f(day.get("low")) or totals["equity"], totals["equity"])

    # 收盘结算
    if (
        quotes_today
        and day.get("date") == today
        and not day.get("closed")
        and now.hour * 100 + now.minute >= 1500
        and market_phase(now) == "已收盘"
    ):
        pts = day.setdefault("intraday", [])
        pts.append({"t": now.strftime("%H:%M:%S"), "equity": totals["equity"], "day_ret": totals["day_ret_pct"]})
        _close_day_record(state, today, totals["equity"], pts)


# ---------------------------------------------------------------------------
# 每日运行循环入口
# ---------------------------------------------------------------------------


def _collect_codes(state: Dict[str, Any], signal_orders: Dict[str, List[Dict[str, Any]]]) -> List[str]:
    codes = {BENCHMARK_CODE}
    for acc in state["accounts"].values():
        for code in (acc.get("positions") or {}).keys():
            codes.add(code)
        for ro in acc.get("retry_sells") or []:
            if isinstance(ro, dict) and ro.get("code"):
                codes.add(pure_code(ro.get("code")))
    for orders in signal_orders.values():
        for o in orders:
            if o.get("code"):
                codes.add(pure_code(o.get("code")))
    return sorted(codes)


def _write_quote_record(state: Dict[str, Any], now: datetime) -> None:
    """本地长循环运行时，把实时快照追加到 .cache/realtime 供后续做 T 研究。"""
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        path = CACHE_DIR / f"quotes_{now.strftime('%Y%m%d')}.jsonl"
        slim = state.get("quotes") or {}
        if not slim:
            return
        rec = {
            "ts": now.strftime("%Y-%m-%d %H:%M:%S"),
            "bench": state.get("benchmark") or {},
            "quotes": {
                tc: {
                    "p": q.get("price"),
                    "prev": q.get("prev_close"),
                    "open": q.get("open"),
                    "pct": q.get("pct"),
                    "t": q.get("quote_time"),
                }
                for tc, q in slim.items()
            },
        }
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n")
    except Exception:
        pass


def run_cycle(
    root: Path = ROOT,
    sync_remote: bool = False,
    render: bool = True,
    update_manifest: bool = False,
    record_quotes: bool = False,
    now: Optional[datetime] = None,
    quiet: bool = False,
) -> Dict[str, Any]:
    """执行一次盘中模拟刷新（开盘执行 + 盯市 + 持久化 + 渲染页面）。"""
    now = now or now_cn()
    today = now.date().isoformat()
    state = load_state(root)
    state["market_status"] = market_phase(now)
    state["last_cycle_at"] = _now_str(now)
    state["last_error"] = ""

    # 1) 先把昨日信号标的加入行情请求：今日尚未完成开盘委托执行、或跨日时均允许拉取远端最新信号
    hm = now.hour * 100 + now.minute
    signal_orders: Dict[str, List[Dict[str, Any]]] = {}
    signal_source = ""
    if hm >= 915:
        need_remote = bool(sync_remote) and (
            state.get("session_date") != today
            or not (state.get("day") or {}).get("executed_at")
        )
        signal_orders, signal_source = load_signal_orders(
            root, today, sync_remote=need_remote
        )
        if signal_orders:
            state["signal_source"] = signal_source

    # 2) 实时行情
    codes = _collect_codes(state, signal_orders)
    quotes = fetch_quotes(codes)
    if not quotes:
        state["last_error"] = "实时行情接口暂不可用"
        save_state(state, root)
        if render:
            render_and_write(state, root, update_manifest=update_manifest)
        if not quiet:
            print(f"[realtime] {today} {now.strftime('%H:%M:%S')} 行情抓取失败，保留已有状态")
        return {"ok": False, "reason": "no_quotes", "session_date": state.get("session_date"), "totals": state.get("totals")}

    quotes_today = _quotes_have_today(quotes, today)

    # 3) 开盘建立新交易日并执行昨日信号（延后至 09:31 确保开盘价与首分钟成交量已出齐）
    if quotes_today and hm >= 930 and state.get("session_date") != today:
        start_new_day(state, today, quotes, now)

    executed: List[Dict[str, Any]] = []
    if state.get("session_date") == today and quotes_today:
        if hm >= 931:
            if not signal_orders:
                # 可能是本地状态已切到今日但信号尚未处理，或盘后重跑；轻量读取本地信号
                signal_orders, signal_source = load_signal_orders(root, today, sync_remote=False)
            executed.extend(execute_open_orders(state, signal_orders, quotes, today, now))
        if hm >= 1455:
            executed.extend(execute_lhb_close_sells(state, quotes, today, now))
        if executed:
            state["signal_source"] = signal_source or state.get("signal_source") or "paper_state.json"

    # 4) 盯市 + 日内曲线 + 收盘结算
    if state.get("session_date") == today:
        mark_equity(state, quotes, now, quotes_today)
        _write_quote_record(state, now) if record_quotes else None
    else:
        # 节假日/周末/未开盘：只更新基准与行情时间，不动上一个交易日的账户
        bench = quotes.get(tencent_code(BENCHMARK_CODE))
        if bench:
            state["benchmark"] = {
                "code": BENCHMARK_CODE,
                "name": bench.get("name") or BENCHMARK_NAME,
                "price": _r(bench.get("price"), 3),
                "prev_close": _r(bench.get("prev_close"), 3),
                "open": _r(bench.get("open"), 3),
                "pct": _r(bench.get("pct"), 2),
                "quote_date": bench.get("quote_date") or "",
                "quote_time": bench.get("quote_time") or "",
            }
        state["last_quote_time"] = max((str(q.get("quote_time") or "") for q in quotes.values()), default="")

    save_state(state, root)
    if render:
        render_and_write(state, root, update_manifest=update_manifest)
    if not quiet:
        t = state.get("totals") or {}
        print(
            f"[realtime] {today} {now.strftime('%H:%M:%S')} {state.get('market_status')} "
            f"权益 {t.get('equity', 0):,.2f} 今日 {t.get('day_ret_pct', 0):+.3f}% "
            f"成交 {len(executed)} 笔 前向日 {len(state.get('daily_history') or [])}"
        )
    return {
        "ok": True,
        "session_date": state.get("session_date"),
        "market_status": state.get("market_status"),
        "executed": len(executed),
        "totals": state.get("totals"),
        "state": state,
    }


def render_and_write(
    state: Dict[str, Any],
    root: Path = ROOT,
    update_manifest: bool = False,
) -> Path:
    """写入实时模拟盘 JSON（docs/data/realtime-paper.json）；可选更新 manifest 摘要。"""
    from ..reporting.realtime_paper_site import realtime_manifest_summary
    from ..web.export_tools import build_realtime_payload, write_tool_json

    docs = root / "docs"
    docs.mkdir(parents=True, exist_ok=True)
    payload = build_realtime_payload(state)
    out = write_tool_json(docs, "realtime-paper", payload)
    try:
        from ..reporting.quant_center_site import write_quant_center

        write_quant_center(root, inject_search=True, update_manifest=update_manifest)
    except Exception:
        pass
    if update_manifest:
        manifest_path = root / MANIFEST_PATH.relative_to(ROOT) if root != ROOT else MANIFEST_PATH
        manifest = _load_json(manifest_path, {}) or {}
        if isinstance(manifest, dict):
            from ..utils.fs import atomic_write_json

            manifest["realtime_paper"] = realtime_manifest_summary(state)
            atomic_write_json(manifest_path, manifest, indent=None)
    return out