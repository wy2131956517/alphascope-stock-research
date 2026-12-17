# -*- coding: utf-8 -*-
"""AI 建仓测算器：为全 A 股池准备单股可复用的测算数据包。

数据来源：
- 最新一期研报 JSON（价格、估值、股息率、ATR、买入区、止损位、均线）
- .cache/long_kline 前复权长历史日线（2015 至今，用于历史年化、回撤、红线压力统计）
- stock_research/data/dividend_history.json（东方财富历史分红，用于近 5 年分红率核查）
所有数值计算在前端 JS 中按同一套参数完成，大模型只负责解析意图与文字解释。
"""

from __future__ import annotations

import json
import math
import statistics
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

ROOT_DEFAULT = Path(__file__).resolve().parents[2]

# 通话中明确认可的国央企/高股息代表标的（用于准入标签；其余标的需人工核实实控人）
_SOE_KNOWN = {
    "600519": "贵州茅台（地方国企）",
    "600938": "中国海油（央企）",
    "601818": "光大银行（央企背景）",
    "601658": "邮储银行（央企背景）",
    "601318": "中国平安（混合所有制，需核实）",
    "601398": "工商银行（央企）",
    "601939": "建设银行（央企）",
    "601288": "农业银行（央企）",
    "601988": "中国银行（央企）",
    "601328": "交通银行（央企）",
    "600036": "招商银行（央企背景）",
    "601088": "中国神华（央企）",
    "600900": "长江电力（央企）",
    "600941": "中国移动（央企）",
    "601728": "中国电信（央企）",
    "600050": "中国联通（央企）",
    "601857": "中国石油（央企）",
    "600028": "中国石化（央企）",
    "601668": "中国建筑（央企）",
    "601390": "中国中铁（央企）",
    "601186": "中国铁建（央企）",
    "601800": "中国交建（央企）",
    "601669": "中国电建（央企）",
    "601868": "中国能建（央企）",
    "601766": "中国中车（央企）",
    "601985": "中国核电（央企）",
    "003816": "中国广核（央企）",
    "600905": "三峡能源（央企）",
    "600011": "华能国际（央企）",
    "600795": "国电电力（央企）",
    "600019": "宝钢股份（央企）",
    "601600": "中国铝业（央企）",
    "601225": "陕西煤业（地方国企）",
    "600188": "兖矿能源（地方国企）",
    "601601": "中国太保（地方国企）",
    "601628": "中国人寿（央企）",
    "601336": "新华保险（央企背景）",
}

_TECH_WORDS = (
    "半导体", "电子", "软件", "计算机", "互联网", "通信设备", "消费电子",
    "游戏", "传媒", "IT服务", "光学光电子", "元件", "芯片", "生物科技",
)


def _f(v: Any, nd: Optional[int] = None) -> Optional[float]:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(x):
        return None
    return round(x, nd) if nd is not None else x


def _round_tick(x: float, tick: float = 0.01) -> float:
    return round(round(x / tick) * tick, 2)


def _report_path(reports_dir: Path, sym: str) -> Optional[Path]:
    files = sorted(reports_dir.glob(f"{sym}_A_*.json"))
    return files[-1] if files else None


def _load_long_kline(root: Path, sym: str) -> List[Dict[str, Any]]:
    p = root / ".cache" / "long_kline" / f"A_{sym}.json"
    if not p.exists():
        return []
    try:
        return (json.loads(p.read_text(encoding="utf-8")).get("rows") or [])
    except Exception:
        return []


def _monthly_closes(rows: Sequence[Dict[str, Any]], n: int = 60) -> List[float]:
    by_ym: Dict[str, float] = {}
    for r in rows:
        d = str(r.get("date") or "")
        c = _f(r.get("close"))
        if len(d) < 7 or c is None or c <= 0:
            continue
        by_ym[d[:7]] = c
    vals = [round(by_ym[k], 3) for k in sorted(by_ym)]
    return vals[-n:]


def _cagr(rows: Sequence[Dict[str, Any]], years: float) -> Optional[float]:
    if len(rows) < 60:
        return None
    last = _f(rows[-1].get("close"))
    if not last or last <= 0:
        return None
    target_date = datetime.strptime(str(rows[-1]["date"])[:10], "%Y-%m-%d")
    # 用交易日约数定位起点（每年约 242 个交易日）
    idx = max(0, len(rows) - 1 - int(round(years * 242)))
    first = _f(rows[idx].get("close"))
    if not first or first <= 0:
        return None
    try:
        d0 = datetime.strptime(str(rows[idx]["date"])[:10], "%Y-%m-%d")
        yy = max(0.25, (target_date - d0).days / 365.25)
    except Exception:
        yy = years
    return round(((last / first) ** (1.0 / max(yy, 0.25)) - 1.0) * 100.0, 2)


def _max_drawdown(closes: Sequence[float]) -> Optional[float]:
    if len(closes) < 20:
        return None
    peak = closes[0]
    mdd = 0.0
    for c in closes:
        if c > peak:
            peak = c
        if peak > 0:
            mdd = min(mdd, c / peak - 1.0)
    return round(mdd * 100.0, 1)


def _hist_stats(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    closes = [_f(r.get("close")) for r in rows]
    closes = [c for c in closes if c and c > 0]
    if len(closes) < 120:
        return {"cagr1": None, "cagr3": None, "cagr5": None, "mdd1y": None,
                "vol1y": None, "rl_pass": None, "rl_n": 0}
    rets = [closes[i] / closes[i - 1] - 1.0 for i in range(1, len(closes)) if closes[i - 1] > 0]
    last242 = rets[-242:]
    vol = round(statistics.pstdev(last242) * math.sqrt(242) * 100.0, 1) if len(last242) > 20 else None
    mdd1 = _max_drawdown(closes[-242:])
    # 历史「四条红线」基线：过去 3 年任意交易日一次性买入，观察后续 84 个交易日
    n = len(closes)
    start_i = max(0, n - 1 - 3 * 242)
    horizon = 84
    ok = tot = 0
    for i in range(start_i, n - horizon):
        p0 = closes[i]
        if p0 <= 0:
            continue
        tot += 1
        m1 = min(closes[i + 1:i + 21]) / p0 - 1.0
        m2 = min(closes[i + 21:i + 41]) / p0 - 1.0
        m3 = min(closes[i + 41:i + 61]) / p0 - 1.0
        m4 = closes[i + horizon] / p0 - 1.0
        if m1 >= -0.01 and m2 >= -0.02 and m3 >= -0.03 and m4 >= 0:
            ok += 1
    return {
        "cagr1": _cagr(rows, 1),
        "cagr3": _cagr(rows, 3),
        "cagr5": _cagr(rows, 5),
        "mdd1y": mdd1,
        "vol1y": vol,
        "rl_pass": round(ok / tot * 100.0, 1) if tot else None,
        "rl_n": tot,
    }


def _div_summary(div_rec: Optional[Dict[str, Any]], rows: Sequence[Dict[str, Any]], price: float,
                 quote_yield: Optional[float], today: Optional[datetime] = None) -> Dict[str, Any]:
    today = today or datetime.now()
    items = (div_rec or {}).get("items") or []
    parsed = []
    for it in items:
        ex = str(it.get("ex") or "")[:10]
        dps = _f(it.get("dps"))
        if not ex or dps is None or dps <= 0:
            continue
        try:
            dt = datetime.strptime(ex, "%Y-%m-%d")
        except Exception:
            continue
        if dt <= today:
            parsed.append((dt, ex, dps))
    parsed.sort()
    # TTM：最近 365 天内已除息的分红合计
    ttm = sum(dps for dt, _, dps in parsed if (today - dt).days <= 365)
    if ttm <= 0 and parsed:
        # 没有近 1 年记录时，取最近一个完整年度的分红
        latest_year = parsed[-1][0].year
        ttm = sum(dps for dt, _, dps in parsed if dt.year == latest_year)
    if ttm <= 0 and price > 0 and quote_yield:
        ttm = round(price * quote_yield / 100.0, 4)
    yield_pct = round(ttm / price * 100.0, 2) if price > 0 and ttm > 0 else 0.0
    # 年度分红率（按除息年份）与年均收盘价
    year_close: Dict[int, List[float]] = {}
    for r in rows:
        try:
            y = int(str(r.get("date"))[:4])
            c = _f(r.get("close"))
            if c and c > 0:
                year_close.setdefault(y, []).append(c)
        except Exception:
            continue
    dps_by_year: Dict[int, float] = {}
    for dt, _, dps in parsed:
        dps_by_year[dt.year] = round(dps_by_year.get(dt.year, 0.0) + dps, 6)
    last_year = today.year - 1
    div_years = []
    for y in range(last_year - 4, last_year + 1):
        dps_y = dps_by_year.get(y)
        closes = year_close.get(y) or []
        avg = (sum(closes) / len(closes)) if closes else 0.0
        yld = round(dps_y / avg * 100.0, 2) if dps_y and avg > 0 else None
        div_years.append([y, round(dps_y, 4) if dps_y else None, yld])
    valid = [x for x in div_years if x[2] is not None]
    ok_n = sum(1 for x in valid if (x[2] or 0) > 3.0)
    five_ok = len(valid) == 5 and ok_n == 5
    # 最近完整年度 vs 5 年前的分红复合增速
    first_dps = div_years[0][1]
    last_dps = div_years[-1][1]
    g5 = None
    if first_dps and last_dps and first_dps > 0 and last_dps > 0:
        g5 = round(((last_dps / first_dps) ** (1.0 / 4.0) - 1.0) * 100.0, 1)
    # 最近一次已实施/已公告未除息记录（信息展示）
    next_unex = None
    for it in items:
        ex = str(it.get("ex") or "")[:10]
        dps = _f(it.get("dps"))
        if ex and dps and dps > 0:
            try:
                if datetime.strptime(ex, "%Y-%m-%d") > today:
                    next_unex = {"ex": ex, "dps": round(dps, 4)}
                    break
            except Exception:
                pass
    return {
        "dps": round(ttm, 4),
        "dy": yield_pct,
        "div_years": div_years,
        "div5_ok": five_ok,
        "div5_n": ok_n,
        "div_growth5": g5,
        "next_unex": next_unex,
    }


def build_plan_universe(
    stocks: Sequence[Dict[str, Any]],
    reports_dir: Path,
    root: Optional[Path] = None,
    calc_report: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """生成 AI 建仓测算器数据包（只选 A 股池内有研报与长历史的标的）。"""
    root = root or ROOT_DEFAULT
    reports_dir = Path(reports_dir)
    data_dir = root / "stock_research" / "data"
    try:
        div_all = (json.loads((data_dir / "dividend_history.json").read_text(encoding="utf-8")).get("stocks") or {})
    except Exception:
        div_all = {}
    calc_map: Dict[str, Dict[str, Any]] = {}
    if calc_report:
        for p in calc_report.get("plans") or []:
            if (p.get("market") or "A") == "A":
                calc_map[str(p.get("symbol"))] = p

    plans: Dict[str, Dict[str, Any]] = {}
    for s in stocks or []:
        if (s.get("market") or "A") != "A":
            continue
        sym = str(s.get("symbol") or "").strip()
        if not sym or sym in plans:
            continue
        rp = _report_path(reports_dir, sym)
        if not rp:
            continue
        try:
            rep = json.loads(rp.read_text(encoding="utf-8"))
        except Exception:
            continue
        quote = rep.get("quote") or {}
        tech = rep.get("technical") or {}
        plan = rep.get("action_plan") or {}
        ticker = rep.get("ticker") or {}
        price = _f(quote.get("price"), 2) or _f(s.get("price"), 2)
        if not price or price <= 0:
            continue
        rows = _load_long_kline(root, sym)
        if len(rows) < 120:
            continue
        name = str(ticker.get("name") or s.get("name") or sym)
        ym = _monthly_closes(rows, 60)
        st = _hist_stats(rows)
        cp = calc_map.get(sym) or {}
        ts = cp.get("t_stats") or {}
        tp = cp.get("t") or {}
        div = _div_summary(div_all.get(sym), rows, price, _f(quote.get("dividend_yield_pct")))
        zl, zh = None, None
        zone_txt = str(plan.get("ideal_buy_zone") or "")
        try:
            parts = [x.strip().split()[0] for x in zone_txt.replace("CNY", "").split("~") if x.strip()]
            if len(parts) >= 2:
                zl, zh = float(parts[0]), float(parts[1])
        except Exception:
            pass
        if zl is None or zh is None:
            zl, zh = round(price * 0.975, 2), round(price * 0.995, 2)
        stop = _f(plan.get("stop_loss_price"), 2) or round(price * 0.955, 2)
        target = _f(plan.get("target_price_conservative"), 2) or _f((rep.get("valuation") or {}).get("fair_value_mid"), 2)
        atr = _f(tech.get("atr14"), 3) or round(price * 0.02, 3)
        # 默认首批触发价：买入区下沿再低 1.5%，让父亲有“等回调”的价格优势
        start_def = _round_tick(min(price, zl * 0.985))
        start_def = max(0.01, start_def)
        cost_def = _round_tick(max(0.01, start_def * 0.967))
        if cost_def >= start_def:
            cost_def = _round_tick(start_def * 0.98)
        industry = str(ticker.get("industry") or s.get("industry") or "")
        sec_name = str(s.get("sector_name") or industry.split("·")[0] or "")
        tech_flag = any(w in industry or w in sec_name for w in _TECH_WORDS)
        soe_label = _SOE_KNOWN.get(sym)
        fin = rep.get("financial_periods") or []
        latest_np_yoy = None
        latest_roe = None
        if fin:
            latest_np_yoy = _f(fin[0].get("net_profit_yoy_pct"), 1)
            latest_roe = _f(fin[0].get("roe_pct"), 1)
        plans[sym] = {
            "s": sym,
            "n": name,
            "price": price,
            "chg": _f(quote.get("change_pct"), 2),
            "dy": div["dy"] or (_f(quote.get("dividend_yield_pct"), 2) or 0.0),
            "dps": div["dps"],
            "lot": 100,
            "pe": _f(quote.get("pe_ttm"), 2),
            "pb": _f(quote.get("pb"), 2),
            "score": _f(rep.get("overall_score"), 1),
            "long": _f((cp.get("horizons") or {}).get("h_long"), 1) if cp else _f(s.get("h_long"), 1),
            "rating": str(rep.get("rating") or s.get("rating") or ""),
            "industry": industry,
            "sector": sec_name,
            "zl": round(zl, 2),
            "zh": round(zh, 2),
            "stop": stop,
            "ma5": _f(tech.get("ma5"), 3),
            "ma20": _f(tech.get("ma20"), 3),
            "ma60": _f(tech.get("ma60"), 3),
            "atr": atr,
            "atr_pct": round(atr / price * 100.0, 2) if price else None,
            "target": target,
            "start_def": start_def,
            "cost_def": cost_def,
            "div_years": div["div_years"],
            "div5_ok": bool(div["div5_ok"]),
            "div5_n": div["div5_n"],
            "div_growth5": div["div_growth5"],
            "next_unex": div["next_unex"],
            "soe": bool(soe_label),
            "soe_label": soe_label or "需人工核实国央企属性",
            "tech": bool(tech_flag),
            "np_yoy": latest_np_yoy,
            "roe": latest_roe,
            "t": {
                "step": _f(tp.get("step"), 3),
                "step_pct": _f(tp.get("step_pct"), 2),
                "tpm": _f(ts.get("t_both_per_month"), 1),
                "amp120": _f(ts.get("avg_amp_120"), 2),
                "cost_rate": _f(cp.get("cost_rate_pct"), 2) or 0.14,
            },
            "stats": st,
            "hist": ym,
            "hist_start": str(rows[max(0, len(rows) - 1 - int(60 * 21))].get("date") or "")[:7] if rows else "",
        }
    # 按综合分排序便于默认推荐
    ordered = sorted(plans.values(), key=lambda x: (-(x.get("score") or 0), x["s"]))
    return {
        "meta": {
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "count": len(ordered),
            "data_note": "行情/研报为最新一期快照；历史分红来自东方财富；长历史为新浪前复权日线",
        },
        "plans": ordered,
    }


def write_plan_universe(payload: Dict[str, Any], out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        "window.__BP_DATA=" + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";",
        encoding="utf-8",
    )
    return out_path