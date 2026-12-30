"""拉取 A 股回测池纯不复权日线 OHLCV + 停复牌/ST + 完整分红送转（登记日/派息日/送股/转增）。

数据源（严禁混用前/后复权）：
1. 完整分红送转：
   - 东方财富 RPT_SHAREBONUS_DET（已实施事件：exDate/recordDate/dps/bonusPer10/transferPer10）
   - 东方财富 F10 BonusFinancing/PageAjax（按 exDate 补齐真实 payDate）
   - 合并本地 docs/data/companies/modules/corporate_actions/shard_*.json（补充 rights_per10/rights_price 及更新事件）
2. 历史 ST/*ST 筛查：
   - 东方财富 F10 CompanySurvey/PageAjax（FORMERNAME 与 SECURITY_NAME_ABBR）
3. 纯不复权日线 OHLCV（2015-01-01 至今）：
   - 常规非 ST 标的：腾讯纯不复权 `,bfq`（仅读 data[code]["day"]；主板/创业板量×100 转股，科创板 688/689 量×1 保持股）
   - 历史 ST 候选 / 腾讯失败标的：单连接串行 BaoStock adjustflag="3"（权威不复权 + tradestatus + isST）
   - 复用 .cache/long_kline 中 source == "baostock" 的 100 只标的的逐日 tradestatus / is_st 映射
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import math
import socket
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import requests

socket.setdefaulttimeout(30)

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "stock_research" / "data"
DOCS_DATA = ROOT / "docs" / "data"
RAW_OUT = ROOT / ".cache" / "raw_kline_v2"
LK_DIR = ROOT / ".cache" / "long_kline"
ST_CACHE = ROOT / ".cache" / "st_formername.json"
CORP_FULL_OUT = DATA_DIR / "corporate_actions_full.json"
DIV_COMPAT_OUT = DATA_DIR / "dividend_history.json"

START = "2015-01-01"
END = datetime.now().strftime("%Y-%m-%d")

TX_RANGES = [
    ("2014-12-01", "2017-06-30"),
    ("2017-06-01", "2019-12-31"),
    ("2019-12-01", "2022-06-30"),
    ("2022-06-01", "2025-01-31"),
    ("2024-12-01", END),
]

HEADERS_EM = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Referer": "https://emweb.securities.eastmoney.com/",
}
HEADERS_DATA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Referer": "https://data.eastmoney.com/",
}
HEADERS_TX = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
}

_tls = threading.local()


def _session(headers: dict[str, str], tag: str) -> requests.Session:
    s = getattr(_tls, tag, None)
    if s is None:
        s = requests.Session()
        s.headers.update(headers)
        setattr(_tls, tag, s)
    return s


def _mkt_prefix(sym: str) -> str:
    if sym.startswith(("92", "4", "8")):
        return "bj"
    if sym.startswith(("6", "9")):
        return "sh"
    return "sz"


def _bs_code(sym: str) -> str:
    return f"{_mkt_prefix(sym)}.{sym}"


def _em_code(sym: str) -> str:
    return f"{_mkt_prefix(sym).upper()}{sym}"


def _is_star(sym: str) -> bool:
    return sym.startswith(("688", "689"))


def _f(x: Any) -> float | None:
    if x is None or x == "":
        return None
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def _date10(x: Any) -> str | None:
    if not x:
        return None
    s = str(x).strip()[:10]
    if len(s) == 10 and s[4] == "-" and s[7] == "-":
        return s
    return None


def load_universe_symbols(cli_symbols: list[str] | None) -> list[str]:
    if cli_symbols:
        return [str(s).strip().zfill(6) for s in cli_symbols]
    pl_path = DOCS_DATA / "portfolio-lab.json"
    if pl_path.exists():
        pl = json.loads(pl_path.read_text(encoding="utf-8"))
        syms = sorted({str(u["symbol"]).zfill(6) for u in pl.get("universe") or [] if u.get("symbol")})
        if syms:
            return syms
    sc_path = DOCS_DATA / "screener.json"
    sc = json.loads(sc_path.read_text(encoding="utf-8"))
    return sorted({str(u["symbol"]).zfill(6) for u in sc.get("stocks") or [] if u.get("symbol")})


# ---------------------------------------------------------------------------
# 1) 完整分红送转（RPT_SHAREBONUS_DET + F10 BonusFinancing + 本地 corporate_actions）
# ---------------------------------------------------------------------------


def _load_local_ca_supplement(sym_set: set[str]) -> dict[str, dict[str, dict[str, Any]]]:
    out: dict[str, dict[str, dict[str, Any]]] = {}
    ca_dir = DOCS_DATA / "companies" / "modules" / "corporate_actions"
    if not ca_dir.exists():
        return out
    for shard_file in sorted(ca_dir.glob("shard_*.json")):
        try:
            obj = json.loads(shard_file.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        for sym, entry in obj.items():
            sym6 = str(sym).zfill(6)
            if sym6 not in sym_set or not isinstance(entry, dict):
                continue
            for ev in entry.get("data") or []:
                if not isinstance(ev, dict):
                    continue
                prog = str(ev.get("progress") or "")
                if "实施" not in prog:
                    continue
                ex = _date10(ev.get("date"))
                if not ex or ex < START:
                    continue
                dps = round(float(ev.get("dividend_per10") or 0) / 10.0, 6)
                bonus = round(float(ev.get("bonus_per10") or 0), 6)
                transfer = round(float(ev.get("transfer_per10") or 0), 6)
                rights = round(float(ev.get("rights_per10") or 0), 6)
                rights_px = round(float(ev.get("rights_price") or 0), 4)
                if dps <= 0 and bonus <= 0 and transfer <= 0 and rights <= 0:
                    continue
                rec: dict[str, Any] = {
                    "exDate": ex,
                    "reportDate": _date10(ev.get("report_date")),
                    "dps": dps,
                    "bonusPer10": bonus,
                    "transferPer10": transfer,
                    "summary": str(ev.get("summary") or ""),
                    "progress": prog,
                }
                if rights > 0:
                    rec["rightsPer10"] = rights
                    rec["rightsPrice"] = rights_px
                out.setdefault(sym6, {})[ex] = rec
    return out


def _fetch_one_corp_action(sym: str) -> tuple[str, list[dict[str, Any]], str | None]:
    em_data = _session(HEADERS_DATA, "em_data")
    em_f10 = _session(HEADERS_EM, "em_f10")

    det_rows: list[dict[str, Any]] = []
    err: str | None = None
    url_det = (
        "https://datacenter-web.eastmoney.com/api/data/v1/get"
        f'?reportName=RPT_SHAREBONUS_DET&columns=ALL&filter=(SECURITY_CODE=%22{sym}%22)'
        "&pageSize=80&sortColumns=REPORT_DATE&sortTypes=-1"
    )
    for attempt in range(3):
        try:
            r = em_data.get(url_det, timeout=15)
            j = r.json()
            det_rows = ((j.get("result") or {}).get("data") or []) if isinstance(j, dict) else []
            err = None
            break
        except Exception as exc:
            err = f"det:{type(exc).__name__}:{str(exc)[:80]}"
            time.sleep(0.6 * (attempt + 1))

    # F10 BonusFinancing 用于补齐真实 PAY_CASH_DATE（历史近 10 条）
    pay_map: dict[str, str] = {}
    rec_map: dict[str, str] = {}
    url_f10 = f"https://emweb.securities.eastmoney.com/PC_HSF10/BonusFinancing/PageAjax?code={_em_code(sym)}"
    for attempt in range(2):
        try:
            r2 = em_f10.get(url_f10, timeout=12)
            j2 = r2.json()
            for x in (j2.get("fhyx") or []) if isinstance(j2, dict) else []:
                if not isinstance(x, dict):
                    continue
                ex = _date10(x.get("EX_DIVIDEND_DATE"))
                if not ex:
                    continue
                pd_val = _date10(x.get("PAY_CASH_DATE"))
                rd_val = _date10(x.get("EQUITY_RECORD_DATE"))
                if pd_val:
                    pay_map[ex] = pd_val
                if rd_val:
                    rec_map[ex] = rd_val
            break
        except Exception:
            time.sleep(0.4 * (attempt + 1))

    by_ex: dict[str, dict[str, Any]] = {}
    for x in det_rows:
        if not isinstance(x, dict):
            continue
        prog = str(x.get("ASSIGN_PROGRESS") or "")
        if prog and "实施" not in prog:
            continue
        ex = _date10(x.get("EX_DIVIDEND_DATE"))
        if not ex or ex < START:
            continue
        dps_10 = _f(x.get("PRETAX_BONUS_RMB")) or 0.0
        bonus_10 = _f(x.get("BONUS_RATIO")) or 0.0
        transfer_10 = _f(x.get("IT_RATIO")) or 0.0
        # 兼容部分早期记录只有 BONUS_IT_RATIO 且无拆分字段的情况
        if bonus_10 <= 0 and transfer_10 <= 0:
            bit = _f(x.get("BONUS_IT_RATIO")) or 0.0
            if bit > 0:
                prof = str(x.get("IMPL_PLAN_PROFILE") or "")
                if "送" in prof and "转" not in prof:
                    bonus_10 = bit
                else:
                    transfer_10 = bit
        dps = round(max(0.0, dps_10) / 10.0, 6)
        bonus_10 = round(max(0.0, bonus_10), 6)
        transfer_10 = round(max(0.0, transfer_10), 6)
        if dps <= 0 and bonus_10 <= 0 and transfer_10 <= 0:
            continue

        record_date = _date10(x.get("EQUITY_RECORD_DATE")) or rec_map.get(ex)
        pay_date = pay_map.get(ex)
        item: dict[str, Any] = {
            "exDate": ex,
            "dps": dps,
            "bonusPer10": bonus_10,
            "transferPer10": transfer_10,
            "reportDate": _date10(x.get("REPORT_DATE")),
            "summary": str(x.get("IMPL_PLAN_PROFILE") or ""),
            "progress": prog or "实施分配",
        }
        if record_date:
            item["recordDate"] = record_date
        if pay_date:
            item["payDate"] = pay_date
        # 若同日有多条记录，保留信息更完整者或合并累加
        if ex in by_ex:
            prev = by_ex[ex]
            prev["dps"] = round(prev["dps"] + dps, 6)
            prev["bonusPer10"] = round(prev["bonusPer10"] + bonus_10, 6)
            prev["transferPer10"] = round(prev["transferPer10"] + transfer_10, 6)
            if not prev.get("recordDate") and record_date:
                prev["recordDate"] = record_date
            if not prev.get("payDate") and pay_date:
                prev["payDate"] = pay_date
        else:
            by_ex[ex] = item

    items = [by_ex[k] for k in sorted(by_ex)]
    return sym, items, err


def fetch_corporate_actions(symbols: list[str], force: bool = False) -> dict[str, list[dict[str, Any]]]:
    if CORP_FULL_OUT.exists() and not force:
        try:
            old = json.loads(CORP_FULL_OUT.read_text(encoding="utf-8"))
            old_items = old.get("items") or {}
            if all(s in old_items for s in symbols):
                print(f"[corp] reuse cached {CORP_FULL_OUT} ({len(old_items)} syms)", flush=True)
                return {s: old_items[s] for s in symbols}
        except Exception:
            pass

    t0 = time.time()
    local_supp = _load_local_ca_supplement(set(symbols))
    out: dict[str, list[dict[str, Any]]] = {}
    errors: list[tuple[str, str]] = []

    with cf.ThreadPoolExecutor(max_workers=10) as ex:
        for i, (sym, items, err) in enumerate(ex.map(_fetch_one_corp_action, symbols), 1):
            if err:
                errors.append((sym, err))
            by_ex = {it["exDate"]: it for it in items}
            # 合并本地 corporate_actions 分片中的配股参数或更新的已实施事件
            for ex_d, supp in (local_supp.get(sym) or {}).items():
                if ex_d in by_ex:
                    if supp.get("rightsPer10") and not by_ex[ex_d].get("rightsPer10"):
                        by_ex[ex_d]["rightsPer10"] = supp["rightsPer10"]
                        by_ex[ex_d]["rightsPrice"] = supp.get("rightsPrice", 0)
                else:
                    merged_item = {
                        "exDate": ex_d,
                        "dps": supp["dps"],
                        "bonusPer10": supp["bonusPer10"],
                        "transferPer10": supp["transferPer10"],
                        "reportDate": supp.get("reportDate"),
                        "summary": supp.get("summary", ""),
                        "progress": supp.get("progress", "实施分配"),
                    }
                    if supp.get("rightsPer10"):
                        merged_item["rightsPer10"] = supp["rightsPer10"]
                        merged_item["rightsPrice"] = supp.get("rightsPrice", 0)
                    by_ex[ex_d] = merged_item
            out[sym] = [by_ex[k] for k in sorted(by_ex)]
            if i % 150 == 0 or i == len(symbols):
                print(f"[corp] {i}/{len(symbols)} errors={len(errors)} ({time.time()-t0:.1f}s)", flush=True)

    # 覆盖计算统计
    ev_total = sum(len(v) for v in out.values())
    rec_cnt = sum(1 for v in out.values() for it in v if it.get("recordDate"))
    pay_cnt = sum(1 for v in out.values() for it in v if it.get("payDate"))
    bonus_cnt = sum(1 for v in out.values() for it in v if (it.get("bonusPer10") or 0) > 0 or (it.get("transferPer10") or 0) > 0)
    max_ex = max((it["exDate"] for v in out.values() for it in v), default="")

    full_payload = {
        "schemaVersion": 1,
        "updated_at": datetime.now().strftime("%Y-%m-%d"),
        "coverage_end": max_ex,
        "source": "东方财富 RPT_SHAREBONUS_DET + F10 BonusFinancing + corporate_actions 分片合并",
        "stats": {
            "symbols": len(out),
            "events": ev_total,
            "withRecordDate": rec_cnt,
            "withPayDate": pay_cnt,
            "withBonusOrTransfer": bonus_cnt,
            "errors": len(errors),
        },
        "items": out,
    }
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    backup_dir = ROOT / ".cache" / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    if CORP_FULL_OUT.exists():
        bak = backup_dir / f"{CORP_FULL_OUT.name}.bak"
        if not bak.exists():
            bak.write_bytes(CORP_FULL_OUT.read_bytes())
    CORP_FULL_OUT.write_text(
        json.dumps(full_payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    # 向后兼容同步更新 dividend_history.json（保留旧股票的 2015 前记录，合并更新 2015+ 记录）
    try:
        old_dh = json.loads(DIV_COMPAT_OUT.read_text(encoding="utf-8")) if DIV_COMPAT_OUT.exists() else {}
        old_stocks = old_dh.get("stocks") or {}
        if DIV_COMPAT_OUT.exists():
            bak = backup_dir / f"{DIV_COMPAT_OUT.name}.bak"
            if not bak.exists():
                bak.write_bytes(DIV_COMPAT_OUT.read_bytes())
        for sym, items in out.items():
            prev_entry = old_stocks.get(sym) or {"symbol": sym, "name": "", "items": []}
            # 保留 2015 前的旧现金分红记录
            keep_old = [it for it in (prev_entry.get("items") or []) if str(it.get("ex") or "") < START]
            new_cash = [
                {
                    "ex": it["exDate"],
                    "report": it.get("reportDate") or "",
                    "dps": it["dps"],
                    "prog": it.get("progress") or "实施分配",
                    **({"record": it["recordDate"]} if it.get("recordDate") else {}),
                    **({"pay": it["payDate"]} if it.get("payDate") else {}),
                }
                for it in items
                if (it.get("dps") or 0) > 0
            ]
            merged = sorted(new_cash + keep_old, key=lambda x: x.get("ex") or "", reverse=True)
            prev_entry["items"] = merged
            old_stocks[sym] = prev_entry
        DIV_COMPAT_OUT.write_text(
            json.dumps({"updated_at": datetime.now().strftime("%Y-%m-%d"), "stocks": old_stocks}, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
    except Exception as exc:
        print(f"[corp] warn updating dividend_history.json: {exc}", flush=True)

    print(
        f"[corp] DONE events={ev_total} recordDate={rec_cnt} payDate={pay_cnt} bonus/transfer={bonus_cnt} "
        f"maxEx={max_ex} errors={len(errors)}",
        flush=True,
    )
    if errors:
        print(f"[corp] sample errors: {errors[:10]}", flush=True)
    return out


# ---------------------------------------------------------------------------
# 2) 历史 ST/*ST 曾用名筛查
# ---------------------------------------------------------------------------


def _fetch_one_st_info(sym: str) -> tuple[str, dict[str, Any]]:
    s = _session(HEADERS_EM, "em_f10")
    url = f"https://emweb.securities.eastmoney.com/PC_HSF10/CompanySurvey/PageAjax?code={_em_code(sym)}"
    for attempt in range(3):
        try:
            j = s.get(url, timeout=12).json()
            jb = j.get("jbzl") or []
            row = jb[0] if isinstance(jb, list) and jb else (jb if isinstance(jb, dict) else {})
            name = str(row.get("SECURITY_NAME_ABBR") or "")
            former = str(row.get("FORMERNAME") or "")
            has_st = ("ST" in name.upper()) or ("ST" in former.upper())
            return sym, {"name": name, "former": former, "hasSt": has_st}
        except Exception as exc:
            if attempt == 2:
                return sym, {"name": "", "former": "", "hasSt": False, "error": str(exc)[:60]}
            time.sleep(0.4 * (attempt + 1))
    return sym, {"name": "", "former": "", "hasSt": False}


def fetch_st_candidates(symbols: list[str], force: bool = False) -> tuple[dict[str, dict[str, Any]], list[str]]:
    if ST_CACHE.exists() and not force:
        try:
            old = json.loads(ST_CACHE.read_text(encoding="utf-8"))
            if all(s in old for s in symbols):
                st_syms = sorted(s for s in symbols if (old.get(s) or {}).get("hasSt"))
                print(f"[st] reuse cached {ST_CACHE} ({len(st_syms)} ST candidates)", flush=True)
                return old, st_syms
        except Exception:
            pass

    t0 = time.time()
    out: dict[str, dict[str, Any]] = {}
    with cf.ThreadPoolExecutor(max_workers=12) as ex:
        for i, (sym, info) in enumerate(ex.map(_fetch_one_st_info, symbols), 1):
            out[sym] = info
            if i % 200 == 0 or i == len(symbols):
                print(f"[st] {i}/{len(symbols)} ({time.time()-t0:.1f}s)", flush=True)

    ST_CACHE.parent.mkdir(parents=True, exist_ok=True)
    ST_CACHE.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    st_syms = sorted(s for s in symbols if (out.get(s) or {}).get("hasSt"))
    errs = [s for s in symbols if (out.get(s) or {}).get("error")]
    print(f"[st] DONE candidates={len(st_syms)} errors={len(errs)} list={st_syms}", flush=True)
    return out, st_syms


# ---------------------------------------------------------------------------
# 3) 纯不复权日线 OHLCV（腾讯 bfq + 单连接 BaoStock ST/兜底）
# ---------------------------------------------------------------------------


def _load_lk_flags(sym: str) -> tuple[str | None, dict[str, tuple[str, str]]]:
    fp = LK_DIR / f"A_{sym}.json"
    if not fp.exists():
        return None, {}
    try:
        d = json.loads(fp.read_text(encoding="utf-8"))
        src = str(d.get("source") or "")
        if src == "baostock":
            flags: dict[str, tuple[str, str]] = {}
            for r in d.get("rows") or []:
                dt = str(r.get("date") or "")[:10]
                if dt:
                    flags[dt] = (str(r.get("tradestatus") or "1"), str(r.get("is_st") or "0"))
            return src, flags
        return src, {}
    except Exception:
        return None, {}


def _fetch_tx_bfq_one(sym: str) -> tuple[str, dict[str, Any] | None, str | None]:
    s = _session(HEADERS_TX, "tx")
    code = f"{_mkt_prefix(sym)}{sym}"
    is_star = _is_star(sym)
    vol_mult = 1.0 if is_star else 100.0
    by_date: dict[str, dict[str, Any]] = {}
    _, bs_flags = _load_lk_flags(sym)

    for a, b in TX_RANGES:
        url = f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={code},day,{a},{b},640,bfq"
        arr = None
        last_err = None
        for attempt in range(3):
            try:
                j = s.get(url, timeout=18).json()
                node = (j.get("data") or {}).get(code) or {}
                # 严格只读不复权 day 数组，绝不混读 qfqday / hfqday
                arr = node.get("day") or []
                last_err = None
                break
            except Exception as exc:
                last_err = f"{type(exc).__name__}:{str(exc)[:60]}"
                time.sleep(0.8 * (attempt + 1))
        if last_err is not None and arr is None:
            return sym, None, f"tx({a}..{b}):{last_err}"
        for x in arr or []:
            # 腾讯列序: [date, open, close, high, low, volume]
            if not isinstance(x, list) or len(x) < 6:
                continue
            dt = _date10(x[0])
            if not dt or dt < START or dt > END:
                continue
            o, c, h, l = _f(x[1]), _f(x[2]), _f(x[3]), _f(x[4])
            raw_vol = _f(x[5]) or 0.0
            if o is None or h is None or l is None or c is None or o <= 0 or h <= 0 or l <= 0 or c <= 0:
                continue
            h = max(h, o, c)
            l = min(l, o, c)
            vol_shares = max(0, int(round(raw_vol * vol_mult)))
            ts_flag, st_flag = bs_flags.get(dt, ("1" if vol_shares > 0 else "0", "0"))
            by_date[dt] = {
                "date": dt,
                "open": round(o, 3),
                "high": round(h, 3),
                "low": round(l, 3),
                "close": round(c, 3),
                "volume": vol_shares,
                "tradestatus": ts_flag,
                "is_st": st_flag,
            }

    if len(by_date) < 60:
        return sym, None, f"tx_too_few_rows:{len(by_date)}"
    rows = [by_date[k] for k in sorted(by_date)]
    return (
        sym,
        {
            "symbol": sym,
            "code": code,
            "adjust": "none",
            "source": "tencent_bfq",
            "volUnit": "shares",
            "stCovered": bool(bs_flags),
            "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "start": rows[0]["date"],
            "end": rows[-1]["date"],
            "n": len(rows),
            "rows": rows,
        },
        None,
    )


def _fetch_bs_raw_one(bs: Any, sym: str) -> dict[str, Any] | None:
    code = _bs_code(sym)
    fields = "date,open,high,low,close,volume,tradestatus,isST"
    chunks = [
        ("2015-01-01", "2017-12-31"),
        ("2018-01-01", "2020-12-31"),
        ("2021-01-01", "2023-12-31"),
        ("2024-01-01", END),
    ]

    def query_span(sd: str, ed: str) -> list[dict[str, Any]]:
        rs = bs.query_history_k_data_plus(
            code, fields, start_date=sd, end_date=ed, frequency="d", adjustflag="3"
        )
        if rs.error_code != "0":
            raise RuntimeError(f"{sd}~{ed}: {rs.error_code} {rs.error_msg}")
        out: list[dict[str, Any]] = []
        while rs.error_code == "0" and rs.next():
            r = rs.get_row_data()
            if len(r) < 8:
                continue
            dt = _date10(r[0])
            if not dt or dt < START or dt > END:
                continue
            o, h, l, c = _f(r[1]), _f(r[2]), _f(r[3]), _f(r[4])
            vol = max(0, int(round(_f(r[5]) or 0.0)))
            if o is None or h is None or l is None or c is None or o <= 0 or h <= 0 or l <= 0 or c <= 0:
                continue
            h = max(h, o, c)
            l = min(l, o, c)
            out.append(
                {
                    "date": dt,
                    "open": round(o, 4),
                    "high": round(h, 4),
                    "low": round(l, 4),
                    "close": round(c, 4),
                    "volume": vol,
                    "tradestatus": str(r[6] or "1"),
                    "is_st": str(r[7] or "0"),
                }
            )
        return out

    rows = query_span(START, END)
    if len(rows) == 2000 or (rows and rows[-1]["date"] < "2026-12-01"):
        by_date: dict[str, dict[str, Any]] = {}
        for sd, ed in chunks:
            for row in query_span(sd, ed):
                by_date[row["date"]] = row
        rows = [by_date[k] for k in sorted(by_date)]
    if not rows:
        return None
    return {
        "symbol": sym,
        "code": code,
        "adjust": "none",
        "source": "baostock_raw",
        "volUnit": "shares",
        "stCovered": True,
        "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "start": rows[0]["date"],
        "end": rows[-1]["date"],
        "n": len(rows),
        "rows": rows,
    }


def _fetch_bs_qfq_one(bs: Any, sym: str) -> dict[str, Any] | None:
    """为复权公式偏差较大的特殊公司行动标的补拉 BaoStock 官方 qfq 信号价。"""
    code = _bs_code(sym)
    fields = "date,open,high,low,close"
    rs = bs.query_history_k_data_plus(
        code, fields, start_date=START, end_date=END, frequency="d", adjustflag="2"
    )
    if rs.error_code != "0":
        return None
    rows: list[dict[str, Any]] = []
    while rs.error_code == "0" and rs.next():
        r = rs.get_row_data()
        if len(r) < 5:
            continue
        dt = _date10(r[0])
        if not dt:
            continue
        o, h, l, c = _f(r[1]), _f(r[2]), _f(r[3]), _f(r[4])
        if o is None or h is None or l is None or c is None or o <= 0 or h <= 0 or l <= 0 or c <= 0:
            continue
        rows.append({"date": dt, "open": o, "high": h, "low": l, "close": c})
    if not rows:
        return None
    return {"symbol": sym, "adjust": "qfq", "source": "baostock_qfq", "rows": rows}


def fetch_raw_klines(symbols: list[str], st_candidates: list[str], force: bool = False) -> None:
    RAW_OUT.mkdir(parents=True, exist_ok=True)
    st_set = set(st_candidates)

    # 先筛选待用腾讯拉取的常规非 ST 标的
    tx_todo: list[str] = []
    bs_todo: list[str] = []
    skip_cnt = 0
    for sym in symbols:
        fp = RAW_OUT / f"A_{sym}.json"
        if fp.exists() and not force:
            try:
                old = json.loads(fp.read_text(encoding="utf-8"))
                # ST 候选必须来自 baostock_raw
                src_ok = (old.get("source") == "baostock_raw") if sym in st_set else bool(old.get("source"))
                if src_ok and (old.get("end") or "") >= "2026-12-01" and (old.get("n") or 0) >= 60:
                    skip_cnt += 1
                    continue
            except Exception:
                pass
        if sym in st_set:
            bs_todo.append(sym)
        else:
            tx_todo.append(sym)

    print(f"[raw] plan: skip={skip_cnt} tx_todo={len(tx_todo)} bs_st_todo={len(bs_todo)}", flush=True)

    # 1) 并发腾讯 bfq
    t0 = time.time()
    tx_ok = 0
    tx_fails: list[tuple[str, str]] = []
    if tx_todo:
        with cf.ThreadPoolExecutor(max_workers=12) as ex:
            for i, (sym, payload, err) in enumerate(ex.map(_fetch_tx_bfq_one, tx_todo), 1):
                if payload is not None:
                    (RAW_OUT / f"A_{sym}.json").write_text(
                        json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
                        encoding="utf-8",
                    )
                    tx_ok += 1
                else:
                    tx_fails.append((sym, err or "unknown"))
                    bs_todo.append(sym)
                if i % 100 == 0 or i == len(tx_todo):
                    print(
                        f"[raw-tx] {i}/{len(tx_todo)} ok={tx_ok} fallback_bs={len(tx_fails)} ({time.time()-t0:.1f}s)",
                        flush=True,
                    )
        if tx_fails:
            print(f"[raw-tx] fallback list: {tx_fails[:20]}", flush=True)

    # 2) 单连接串行 BaoStock（ST 候选 + 腾讯失败兜底）
    bs_todo = sorted(set(bs_todo))
    if bs_todo:
        import baostock as bs

        t1 = time.time()
        lg = bs.login()
        if lg.error_code != "0":
            raise SystemExit(f"baostock login failed: {lg.error_msg}")
        bs_ok = bs_fail = 0
        try:
            for i, sym in enumerate(bs_todo, 1):
                ts = time.time()
                payload = None
                for attempt in range(2):
                    try:
                        payload = _fetch_bs_raw_one(bs, sym)
                        break
                    except Exception as exc:
                        print(f"[raw-bs] {sym} attempt {attempt+1} err: {exc}", flush=True)
                        try:
                            bs.logout()
                        except Exception:
                            pass
                        time.sleep(1.0)
                        bs.login()
                if payload is None:
                    bs_fail += 1
                    print(f"[raw-bs] [{i}/{len(bs_todo)}] {sym} FAILED", flush=True)
                else:
                    (RAW_OUT / f"A_{sym}.json").write_text(
                        json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
                        encoding="utf-8",
                    )
                    bs_ok += 1
                    st_days = sum(1 for r in payload["rows"] if r.get("is_st") == "1")
                    susp_days = sum(1 for r in payload["rows"] if r.get("tradestatus") == "0")
                    print(
                        f"[raw-bs] [{i}/{len(bs_todo)}] {sym} n={payload['n']} susp={susp_days} st={st_days} "
                        f"{payload['start']}..{payload['end']} ({time.time()-ts:.1f}s)",
                        flush=True,
                    )
        finally:
            bs.logout()
        print(f"[raw-bs] DONE ok={bs_ok} fail={bs_fail} elapsed={time.time()-t1:.1f}s", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbols", nargs="*", help="仅拉取指定代码")
    ap.add_argument("--force", action="store_true", help="忽略缓存强制重拉")
    ap.add_argument("--skip-corp", action="store_true", help="跳过公司行动拉取")
    ap.add_argument("--skip-st", action="store_true", help="跳过 ST 筛查")
    args = ap.parse_args()

    symbols = load_universe_symbols(args.symbols)
    print(f"=== fetch_raw_exact_data: {len(symbols)} symbols, {START}..{END} ===", flush=True)

    if not args.skip_corp:
        fetch_corporate_actions(symbols, force=args.force)

    st_candidates: list[str] = []
    if not args.skip_st:
        _, st_candidates = fetch_st_candidates(symbols, force=args.force)
    elif ST_CACHE.exists():
        st_map = json.loads(ST_CACHE.read_text(encoding="utf-8"))
        st_candidates = sorted(s for s in symbols if (st_map.get(s) or {}).get("hasSt"))

    fetch_raw_klines(symbols, st_candidates, force=args.force)
    print("=== ALL DONE ===", flush=True)


if __name__ == "__main__":
    main()
