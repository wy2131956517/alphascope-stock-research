"""用 baostock 拉取 A 股池的前复权长历史日线（2015-01-01 至今），缓存到 .cache/long_kline/。

用途：单股「收益最大化」策略的回测/走步验证需要比 380 日更长的历史；
不覆盖原有 .cache/A_*.json（研报指标仍用原缓存），只新增 long_kline 缓存。
支持断点续传：已存在且最后日期 >= 2026-12-01 的文件跳过；--force 强制重拉。
"""
from __future__ import annotations

import argparse
import json
import math
import socket
import time
from datetime import datetime
from pathlib import Path

socket.setdefaulttimeout(30)  # 防止 baostock 个别请求无限挂起

import baostock as bs

ROOT = Path(__file__).resolve().parent
OUT = ROOT / ".cache" / "long_kline"
START = "2015-01-01"
END = datetime.now().strftime("%Y-%m-%d")
FIELDS = "date,code,open,high,low,close,preclose,volume,amount,turn,pctChg,tradestatus,isST"


def _code(symbol: str) -> str:
    if symbol.startswith(("92", "4", "8")):
        return "bj." + symbol
    if symbol.startswith(("6", "9")):
        return "sh." + symbol
    return "sz." + symbol


def _f(x) -> float | None:
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


CHUNKS = [
    ("2015-01-01", "2017-12-31"),
    ("2018-01-01", "2020-12-31"),
    ("2021-01-01", "2023-12-31"),
    ("2024-01-01", END),
]


def _query_range(code: str, sd: str, ed: str) -> list[dict]:
    rs = bs.query_history_k_data_plus(
        code, FIELDS, start_date=sd, end_date=ed, frequency="d", adjustflag="2"
    )
    if rs.error_code != "0":
        raise RuntimeError(f"{sd}~{ed}: {rs.error_code} {rs.error_msg}")
    out = []
    while rs.error_code == "0" and rs.next():
        r = rs.get_row_data()
        if len(r) < 13:
            continue
        if r[0] < START or r[0] > END:
            continue
        close = _f(r[5])
        if close is None or close <= 0:
            continue
        out.append(
            {
                "date": r[0],
                "open": _f(r[2]),
                "high": _f(r[3]),
                "low": _f(r[4]),
                "close": close,
                "preclose": _f(r[6]),
                "volume": _f(r[7]),
                "amount": _f(r[8]),
                "turn": _f(r[9]),
                "pct_change": _f(r[10]),
                "tradestatus": r[11],
                "is_st": r[12],
            }
        )
    return out


def fetch_one(symbol: str) -> dict | None:
    code = _code(symbol)
    # 先整段查询（通常 8~12 秒，够快）；只有碰到 2000 行截断或末端滞后时才分段拉。
    rows = _query_range(code, START, END)
    used_chunks = False
    truncated = (len(rows) == 2000) or (rows and rows[-1]["date"] < "2026-12-01")
    if truncated:
        used_chunks = True
        by_date: dict[str, dict] = {}
        for sd, ed in CHUNKS:
            for row in _query_range(code, sd, ed):
                by_date[row["date"]] = row
        rows = [by_date[k] for k in sorted(by_date)]
    if not rows:
        return None
    if (len(rows) == 2000 or rows[-1]["date"] < "2026-12-01"):
        print(f"  WARN {symbol} still looks truncated: n={len(rows)} end={rows[-1]['date']}", flush=True)
    return {
        "symbol": symbol,
        "code": code,
        "adjust": "qfq",
        "source": "baostock",
        "chunked": used_chunks,
        "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "start": rows[0]["date"],
        "end": rows[-1]["date"],
        "n": len(rows),
        "rows": rows,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbols", nargs="*", help="只拉指定代码；省略则拉 docs/manifest.json 全部 A 股")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    if args.symbols:
        symbols = [str(s) for s in args.symbols]
    else:
        m = json.loads((ROOT / "docs" / "manifest.json").read_text(encoding="utf-8"))
        symbols = [str(s["symbol"]) for s in m.get("stocks") or [] if s.get("market") == "A"]

    lg = bs.login()
    if lg.error_code != "0":
        raise SystemExit(f"baostock login failed: {lg.error_msg}")
    ok = skip = fail = 0
    try:
        for i, sym in enumerate(symbols, 1):
            fp = OUT / f"A_{sym}.json"
            if fp.exists() and not args.force:
                try:
                    old = json.loads(fp.read_text(encoding="utf-8"))
                    # 末端到最新且不是 2000 行截断，才认为完整（旧版单次查询在 2000 行会截断）
                    if (
                        (old.get("end") or "") >= "2026-12-01"
                        and (old.get("n") or 0) >= 60
                        and (old.get("n") or 0) != 2000
                    ):
                        skip += 1
                        continue
                except Exception:
                    pass
            t0 = time.time()
            data = None
            for attempt in range(2):
                try:
                    data = fetch_one(sym)
                    break
                except Exception as exc:
                    print(f"[{i}/{len(symbols)}] {sym} attempt {attempt+1} error: {type(exc).__name__}: {exc}", flush=True)
                    time.sleep(1.5)
            if not data:
                fail += 1
                print(f"[{i}/{len(symbols)}] {sym} FAILED (no rows)", flush=True)
                # 连接可能已失效，重新登录后再继续
                try:
                    bs.logout()
                except Exception:
                    pass
                lg2 = bs.login()
                if lg2.error_code != "0":
                    print(f"relogin failed: {lg2.error_msg}", flush=True)
                continue
            fp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            ok += 1
            print(f"[{i}/{len(symbols)}] {sym} rows={data['n']} {data['start']}→{data['end']} ({time.time()-t0:.1f}s)", flush=True)
    finally:
        bs.logout()
    print(f"DONE ok={ok} skip={skip} fail={fail}", flush=True)


if __name__ == "__main__":
    main()