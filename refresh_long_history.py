"""重建 2015–至今 A 股池连续单源前复权日线并生成 .cache/paper/kline_long.pkl。

安全原则（修复审计 P0-01）：
- 严禁混用 hfqday / qfqday / day 回退，严禁用末端 20 日中位比值跨复权基准缩放历史。
- 优先直接使用 .cache/long_kline/A_*.json 中的纯净单源前复权序列（sina_qfq / baostock / tencent_qfq）。
- 若需向后追加最新交易日，仅在重叠区间日收益率偏差 < 0.5% 且接合点无异常跳变时允许拼接。
- 写入前自动将旧 kline_long.pkl 备份为 kline_long.pkl.bak。

用法：
    .\\.venv\\Scripts\\python.exe refresh_long_history.py
    .\\.venv\\Scripts\\python.exe refresh_long_history.py --source-only-cache
"""
from __future__ import annotations

import argparse
import json
import math
import pickle
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / ".cache" / "paper"
LONG_JSON_DIR = ROOT / ".cache" / "long_kline"
LONG = CACHE / "kline_long.pkl"
LONG_BAK = CACHE / "kline_long.pkl.bak"
META = CACHE / "meta_long.json"
ALLOWED_QFQ_SOURCES = {"sina_qfq", "baostock", "tencent_qfq"}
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


def _fetch_qfq_window(code: str, start: str, end: str) -> list[dict]:
    """严格仅读取腾讯 qfqday 前复权字段，禁止回退 hfqday 或不复权 day。"""
    sym = _tx_symbol(code)
    params = {
        "_var": f"kline_dayqfq_{code}_{end.replace('-', '')}",
        "param": f"{sym},day,{start},{end},640,qfq",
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
            arr = d.get("qfqday")
            if not isinstance(arr, list):
                return []
            rows = []
            for row in arr:
                if not isinstance(row, (list, tuple)) or len(row) < 6:
                    continue
                try:
                    op, cl, hi, lo = float(row[1]), float(row[2]), float(row[3]), float(row[4])
                    vol = float(row[5]) * 100.0
                except Exception:
                    continue
                if min(op, cl, hi, lo) <= 0 or vol < 0:
                    continue
                rows.append({"date": str(row[0]), "open": op, "close": cl, "high": hi, "low": lo, "volume": vol})
            rows.sort(key=lambda x: x["date"])
            return rows
        except Exception:
            time.sleep(0.3 * (att + 1))
    return []


def _fetch_history(code: str, start: str, end: str) -> list[dict]:
    all_rows: dict[str, dict] = {}
    cur_end = end
    for _ in range(10):
        rows = _fetch_qfq_window(code, start, cur_end)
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
    return [all_rows[d] for d in sorted(all_rows)]


def _sanitize_rows(rows: list[dict]) -> list[dict]:
    by_date: dict[str, dict] = {}
    for r in rows:
        d = str(r.get("date") or "")[:10]
        if len(d) != 10:
            continue
        try:
            op = float(r["open"])
            hi = float(r["high"])
            lo = float(r["low"])
            cl = float(r["close"])
        except Exception:
            continue
        if min(op, hi, lo, cl) <= 0 or not all(math.isfinite(x) for x in (op, hi, lo, cl)):
            continue
        rec = dict(r)
        rec["date"] = d
        rec["open"] = op
        rec["high"] = hi
        rec["low"] = lo
        rec["close"] = cl
        by_date[d] = rec
    return [by_date[d] for d in sorted(by_date)]


def _safe_append_tail(base_rows: list[dict], tail_rows: list[dict]) -> list[dict]:
    """仅当重叠区间日收益率偏差 < 0.5% 且接合点无异常跳变时，才向后追加新交易日。"""
    if not base_rows:
        return tail_rows
    if not tail_rows:
        return base_rows
    base_by = {r["date"]: r for r in base_rows}
    tail_by = {r["date"]: r for r in tail_rows}
    overlap = sorted(set(base_by) & set(tail_by))
    if len(overlap) < 3:
        return base_rows
    for i in range(1, min(len(overlap), 20)):
        d0, d1 = overlap[-i - 1], overlap[-i]
        b0, b1 = base_by[d0]["close"], base_by[d1]["close"]
        t0, t1 = tail_by[d0]["close"], tail_by[d1]["close"]
        if b0 <= 0 or t0 <= 0:
            return base_rows
        if abs((b1 / b0 - 1.0) - (t1 / t0 - 1.0)) >= 0.005:
            return base_rows
    last_base_date = base_rows[-1]["date"]
    last_base_close = base_rows[-1]["close"]
    anchor_tail = tail_by.get(last_base_date)
    if anchor_tail is None or anchor_tail["close"] <= 0:
        return base_rows
    # 同为前复权基准，仅允许尾部与基准高度一致（差值 < 1%）时直接追加
    if abs(anchor_tail["close"] / last_base_close - 1.0) >= 0.01:
        return base_rows
    merged = list(base_rows)
    prev_close = last_base_close
    for d in sorted(tail_by):
        if d <= last_base_date:
            continue
        r = tail_by[d]
        if prev_close > 0 and abs(r["close"] / prev_close - 1.0) > 0.22:
            break
        merged.append(r)
        prev_close = r["close"]
    return merged


def rebuild_from_long_kline_cache(start: str = "2015-01-01") -> tuple[dict[str, list[dict]], dict]:
    """从 .cache/long_kline/A_*.json 重建严格单源前复权 kline_long.pkl。"""
    result: dict[str, list[dict]] = {}
    sources: dict[str, int] = {}
    skipped: list[str] = []
    for path in sorted(LONG_JSON_DIR.glob("A_*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            skipped.append(path.name)
            continue
        adjust = str(payload.get("adjust") or "").lower()
        source = str(payload.get("source") or "").lower()
        if adjust != "qfq" or source not in ALLOWED_QFQ_SOURCES:
            skipped.append(f"{path.name}(adjust={adjust},source={source})")
            continue
        sym = str(payload.get("symbol") or path.stem.split("_")[-1]).zfill(6)
        rows = [r for r in _sanitize_rows(payload.get("rows") or []) if r["date"] >= start]
        if not rows:
            skipped.append(path.name)
            continue
        result[sym] = rows
        sources[source] = sources.get(source, 0) + 1
    meta = {
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "start": start,
        "end": max((r[-1]["date"] for r in result.values()), default=""),
        "codes": len(result),
        "sources": sources,
        "skipped": skipped,
        "adjust_basis": "qfq",
        "source": "long_kline_single_source_qfq",
    }
    return result, meta


def main() -> int:
    ap = argparse.ArgumentParser(description="重建单源连续前复权 2015 起长历史日线")
    ap.add_argument("--start", default="2015-01-01")
    ap.add_argument("--end", default=datetime.now().strftime("%Y-%m-%d"))
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--append-tail", action="store_true", help="尝试用严格一致的腾讯 qfqday 向后追加最新日")
    args = ap.parse_args()
    end = min(args.end, datetime.now().strftime("%Y-%m-%d"))

    result, meta = rebuild_from_long_kline_cache(start=args.start)
    if args.append_tail:
        codes = sorted(result.keys())
        if args.limit:
            codes = codes[: args.limit]
        appended = 0
        t0 = time.time()
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            futs = {ex.submit(_fetch_history, c, "2026-11-01", end): c for c in codes}
            for fut in as_completed(futs):
                c = futs[fut]
                try:
                    tail = fut.result()
                except Exception:
                    tail = []
                if tail:
                    merged = _safe_append_tail(result[c], tail)
                    if len(merged) > len(result[c]):
                        result[c] = merged
                        appended += 1
        meta["tail_appended_codes"] = appended
        meta["end"] = max((r[-1]["date"] for r in result.values()), default=meta["end"])
        meta["tail_elapsed_s"] = round(time.time() - t0, 1)

    CACHE.mkdir(parents=True, exist_ok=True)
    if LONG.exists() and not LONG_BAK.exists():
        shutil.copy2(LONG, LONG_BAK)
    tmp = LONG.with_suffix(".pkl.tmp")
    tmp.write_bytes(pickle.dumps(result, protocol=4))
    tmp.replace(LONG)
    META.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[long] 完成", meta, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())