#!/usr/bin/env python3
"""抓取 2015–至今 A 股池长历史日线并生成 .cache/paper/kline_long.pkl。

做法：腾讯证券 hfq 后复权日线每窗口 640 条向前分段抓取，再与现有前复权缓存
重叠日期取中位比例缩放成前复权序列，保留现有 2025 起前复权数据不覆盖。

用法：
    .\\.venv\\Scripts\\python.exe refresh_long_history.py
    .\\.venv\\Scripts\\python.exe refresh_long_history.py --start 2015-01-01 --workers 16
完成后运行：python refresh_validation.py --full
"""
from __future__ import annotations

import argparse
import json
import math
import pickle
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / ".cache" / "paper"
LONG = CACHE / "kline_long.pkl"
META = CACHE / "meta_long.json"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126 Safari/537.36"
TL = threading.local()


def _sess() -> requests.Session:
    s = getattr(TL, "s", None)
    if s is None:
        s = requests.Session()
        s.headers.update({"User-Agent": UA, "Connection": "close"})
        TL.s = s
    return s


def _tx_symbol(code: str) -> str:
    if code.startswith(("sh", "sz", "bj")):
        return code
    if code.startswith(("92", "4", "8")):
        return "bj" + code
    if code.startswith(("5", "6", "9")):
        return "sh" + code
    return "sz" + code


def _fetch_hfq_window(code: str, start: str, end: str):
    sym = _tx_symbol(code)
    params = {
        "_var": f"kline_dayhfq_{code}_{end.replace('-', '')}",
        "param": f"{sym},day,{start},{end},640,hfq",
        "r": "0.8205512681390605",
    }
    for att in range(3):
        try:
            r = _sess().get(
                "https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get",
                params=params,
                timeout=15,
            )
            t = r.text or ""
            p = t.find("={")
            if p < 0:
                raise ValueError("bad response")
            payload = json.loads(t[p + 1 :])
            d = ((payload or {}).get("data") or {}).get(sym) or {}
            arr = d.get("hfqday") or d.get("qfqday") or d.get("day") or []
            rows = []
            for row in arr:
                if not isinstance(row, (list, tuple)) or len(row) < 6:
                    continue
                try:
                    op, cl, hi, lo = float(row[1]), float(row[2]), float(row[3]), float(row[4])
                    vol = float(row[5]) * 100.0
                except Exception:
                    continue
                if min(op, cl, hi, lo) <= 0 or vol <= 0:
                    continue
                rows.append({"date": str(row[0]), "open": op, "close": cl, "high": hi, "low": lo, "volume": vol})
            rows.sort(key=lambda x: x["date"])
            return rows
        except Exception:
            time.sleep(0.3 * (att + 1))
    return []


def _fetch_history(code: str, start: str, end: str):
    all_rows = {}
    cur_end = end
    for _ in range(10):
        rows = _fetch_hfq_window(code, start, cur_end)
        if not rows:
            break
        for row in rows:
            d = row["date"]
            if start <= d <= end:
                all_rows[d] = row
        earliest = rows[0]["date"]
        if earliest <= start:
            break
        cur_end = (datetime.strptime(earliest, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%d")
    return list(all_rows.values())


def _normalize(old_rows, new_rows):
    if not new_rows:
        return old_rows or []
    old_by = {r["date"]: r for r in (old_rows or []) if r.get("date")}
    new_by = {r["date"]: r for r in new_rows}
    overlap = [d for d in sorted(set(old_by) & set(new_by)) if old_by[d]["close"] > 0 and new_by[d]["close"] > 0]
    if not overlap:
        return old_rows or new_rows
    ratios = sorted(old_by[d]["close"] / new_by[d]["close"] for d in overlap[-20:])
    ratio = ratios[len(ratios) // 2]
    if not (math.isfinite(ratio) and ratio > 0):
        return old_rows or new_rows
    merged = {}
    for d, r in new_by.items():
        if d not in old_by:
            merged[d] = {
                "date": d,
                "open": round(r["open"] * ratio, 4),
                "close": round(r["close"] * ratio, 4),
                "high": round(r["high"] * ratio, 4),
                "low": round(r["low"] * ratio, 4),
                "volume": r["volume"],
            }
    for d, r in old_by.items():
        merged[d] = r
    return [merged[d] for d in sorted(merged)]


def main() -> int:
    ap = argparse.ArgumentParser(description="补抓 2015 起长历史日线")
    ap.add_argument("--start", default="2015-01-01")
    ap.add_argument("--end", default=datetime.now().strftime("%Y-%m-%d"))
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    end = min(args.end, datetime.now().strftime("%Y-%m-%d"))

    old = pickle.loads((CACHE / "kline.pkl").read_bytes())
    manifest = json.loads((ROOT / "docs" / "manifest.json").read_text(encoding="utf-8"))
    codes = sorted(
        {
            str(s.get("symbol") or "").zfill(6)
            for s in (manifest.get("stocks") or [])
            if s.get("market") == "A"
            and str(s.get("symbol") or "").isdigit()
            and len(str(s.get("symbol") or "")) == 6
        }
    )
    codes = [c for c in codes if c in old]
    if "510300" in old:
        codes.append("510300")
    if args.limit:
        codes = codes[: args.limit]
    print(f"[long] 抓取 {len(codes)} 只：{args.start} ~ {end}，workers={args.workers}", flush=True)

    result = dict(old)
    failed = []
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(_fetch_history, c, args.start, end): c for c in codes}
        done = 0
        for fut in as_completed(futs):
            c = futs[fut]
            done += 1
            try:
                rows = fut.result()
            except Exception:
                rows = []
            if rows:
                result[c] = _normalize(old.get(c), rows)
            else:
                failed.append(c)
            if done % 100 == 0 or done == len(codes):
                print(f"[long] {done}/{len(codes)} 成功={len(codes) - len(failed)} 失败={len(failed)} 耗时={time.time() - t0:.1f}s", flush=True)

    meta = {
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "start": args.start,
        "end": end,
        "codes": len(result),
        "requested": len(codes),
        "failed": len(failed),
        "source": "腾讯证券后复权日线缩放至前复权",
    }
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = LONG.with_suffix(".pkl.tmp")
    tmp.write_bytes(pickle.dumps(result, protocol=4))
    tmp.replace(LONG)
    META.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[long] 完成", meta, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())