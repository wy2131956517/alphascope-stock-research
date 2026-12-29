"""今日精选立即买（Buy-Now Action Radar）评分与归因引擎。

面向「今天最应该马上买什么股票、为什么、什么价买、止损/止盈在哪」的核心决策问题：
1. 融合全池研报快照（估值/基本面/三视角/雷区）、建仓测算（理想买区/ATR/市场周期/TP1-TP2）、
   9 套量化策略精准命中清单、模拟盘活跃持仓/待买委托以及最新腾讯实时收盘价；
2. 严格执行 5 重硬排雷闸门（高风险/雷区、已破止损、极速下跌/铁丝网、追高过热、盈亏比不足）；
3. 按实证正 IC 方向（估值性价比 35% + 买点时机 25% + 盈亏比与质量 20% + 策略共振 20%）输出
   0-100 今日行动评分、行业分散 Top 榜、三种风格榜单及逐股「为什么买 + 风险提示 + 执行价位」。
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

from .evolution import build_exit_plan
from .realtime_paper import fetch_quotes, tencent_code

CN_TZ = ZoneInfo("Asia/Shanghai")
ROOT = Path(__file__).resolve().parents[2]


def _quote_code_for(symbol: str, market: str) -> str:
    m = str(market or "A").upper()
    s = str(symbol or "").strip()
    if m == "HK":
        return f"hk{s.zfill(5)}"
    if m == "US":
        return f"us{s.upper()}"
    return tencent_code(s)


def _fetch_all_market_quotes(stocks: Sequence[Dict[str, Any]], timeout: float = 6.0) -> Tuple[Dict[str, Dict[str, Any]], str]:
    """批量拉取 A/HK/US 最新腾讯实时或收盘价（失败时安全返回空字典，回退快照价）。"""
    import requests

    a_codes = [str(s.get("symbol") or "") for s in stocks if s.get("market") == "A" and s.get("symbol")]
    out: Dict[str, Dict[str, Any]] = {}
    if a_codes:
        try:
            out.update(fetch_quotes(a_codes, timeout=timeout))
        except Exception:
            pass

    extra_tcs = [
        _quote_code_for(str(s.get("symbol") or ""), str(s.get("market") or ""))
        for s in stocks
        if s.get("market") in ("HK", "US") and s.get("symbol")
    ]
    if extra_tcs:
        headers = {"User-Agent": "Mozilla/5.0", "Referer": "https://gu.qq.com/"}
        for i in range(0, len(extra_tcs), 40):
            batch = extra_tcs[i : i + 40]
            try:
                resp = requests.get(f"https://qt.gtimg.cn/q={','.join(batch)}", headers=headers, timeout=timeout)
                if resp.status_code != 200:
                    continue
                resp.encoding = "gbk"
                for line in resp.text.splitlines():
                    if '="' not in line:
                        continue
                    key, rest = line.split('="', 1)
                    tc = key.strip()[2:] if key.strip().startswith("v_") else key.strip()
                    p = rest.rsplit('"', 1)[0].split("~")
                    if len(p) < 35:
                        continue
                    px = _sf(p[3])
                    if px is None or px <= 0:
                        continue
                    prev_c = _sf(p[4], px) or px
                    pct = _sf(p[32])
                    if pct is None and prev_c > 0:
                        pct = (px / prev_c - 1.0) * 100.0
                    ts = str(p[30] or "").strip().replace("/", "-")
                    qdate = ts[:10] if len(ts) >= 10 else ""
                    qtime = ts[11:19] if len(ts) >= 19 else ""
                    out[tc] = {"price": px, "prev_close": prev_c, "pct": pct, "quote_date": qdate, "quote_time": qtime}
            except Exception:
                continue

    dates = sorted({str(q.get("quote_date") or "") for q in out.values() if q.get("quote_date") and len(str(q.get("quote_date"))) == 10})
    times = sorted({str(q.get("quote_time") or "") for q in out.values() if q.get("quote_time")})
    asof = f"{dates[-1]} {times[-1][:5]}" if dates and times else (dates[-1] if dates else "")
    return out, asof

SIGNAL_LABELS: Dict[str, str] = {
    "quality_value": "质量+价值",
    "graham": "格雷厄姆低估",
    "dividend": "高股息防御",
    "piotroski": "F分数强势",
    "oversold": "超跌反弹",
    "volume_price": "量价共振",
    "small_cap": "优质小盘",
    "lhb_chase": "龙虎榜资金",
    "sector_rotation": "板块动量",
}


def _sf(v: Any, default: Optional[float] = None) -> Optional[float]:
    try:
        if v is None or v == "":
            return default
        x = float(v)
        return x if math.isfinite(x) else default
    except (TypeError, ValueError):
        return default


def _rn(v: Optional[float], nd: int = 2) -> Optional[float]:
    if v is None or not math.isfinite(v):
        return None
    return round(float(v), nd)


def _clamp(v: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, float(v)))


def _lin(v: Optional[float], lo: float, hi: float, out_lo: float = 0.0, out_hi: float = 100.0, default: float = 50.0) -> float:
    if v is None or not math.isfinite(v) or hi == lo:
        return default
    ratio = (v - lo) / (hi - lo)
    ratio = max(0.0, min(1.0, ratio))
    return out_lo + ratio * (out_hi - out_lo)


def _load_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _hz_score(block: Any) -> Optional[float]:
    if isinstance(block, dict):
        return _sf(block.get("score"))
    return _sf(block)


def _hz_grade(block: Any) -> str:
    if isinstance(block, dict):
        return str(block.get("grade") or "")
    return ""


def _collect_strategy_hits(strategies_doc: Dict[str, Any]) -> Dict[str, List[str]]:
    """返回 {symbol: [策略中文名, ...]}。"""
    out: Dict[str, List[str]] = defaultdict(list)
    sigs = ((strategies_doc.get("strategies") or {}).get("signals") or [])
    for sig in sigs:
        if not isinstance(sig, dict):
            continue
        sid = str(sig.get("id") or "")
        label = SIGNAL_LABELS.get(sid) or str(sig.get("name") or sid)
        for sym in sig.get("symbols") or []:
            s = str(sym or "").strip()
            if s and label not in out[s]:
                out[s].append(label)
    return out


def _collect_paper_resonance(
    paper_state: Dict[str, Any],
    realtime_state: Dict[str, Any],
) -> Tuple[Dict[str, List[str]], Dict[str, List[str]]]:
    """返回 (pending_buys_by_code, held_strategies_by_code)。"""
    pending_buys: Dict[str, List[str]] = defaultdict(list)
    held: Dict[str, List[str]] = defaultdict(list)

    for sid, st in (paper_state.get("strategies") or {}).items():
        if not isinstance(st, dict):
            continue
        sname = str(st.get("name") or sid)
        for o in st.get("pending_orders") or []:
            if isinstance(o, dict) and str(o.get("side") or "").upper() == "BUY":
                c = str(o.get("code") or "").strip()
                if c and sname not in pending_buys[c]:
                    pending_buys[c].append(sname)

    accs = realtime_state.get("accounts") or {}
    if isinstance(accs, dict):
        # 优先统计累计收益为正的模拟盘策略持仓共振
        for sid, acc in accs.items():
            if not isinstance(acc, dict):
                continue
            tot_ret = _sf(acc.get("total_ret_pct"), 0.0) or 0.0
            if tot_ret < 0:
                continue
            sname = str(acc.get("name") or sid)
            for code, pos in (acc.get("positions") or {}).items():
                if isinstance(pos, dict) and int(pos.get("shares") or 0) > 0:
                    c = str(code).strip()
                    if c and sname not in held[c]:
                        held[c].append(sname)

    return pending_buys, held


def _parse_major_event_risk(alerts: Any) -> Tuple[Optional[str], float]:
    """检查大额限售解禁(≥15%流通盘)或股东大幅净减持(≥10%)。

    返回 (hard_reject_reason, soft_score_penalty)。
    """
    if not isinstance(alerts, list):
        return None, 0.0
    penalty = 0.0
    for raw in alerts:
        txt = str(raw or "")
        if "解禁" in txt:
            m = re.search(r"(\d+(?:\.\d+)?)\s*%", txt)
            pct = float(m.group(1)) if m else 0.0
            if pct >= 15.0:
                return f"大额解禁冲击({pct:.1f}%流通盘)", 0.0
            if pct >= 5.0:
                penalty = max(penalty, 5.0)
        if "净减持" in txt:
            m = re.search(r"-?(\d+(?:\.\d+)?)\s*%", txt)
            pct = float(m.group(1)) if m else 0.0
            if pct >= 10.0:
                return f"股东大幅净减持(-{pct:.1f}%)", 0.0
            if pct >= 3.0:
                penalty = max(penalty, 4.0)
    return None, penalty


def _build_reasons_and_risks(
    s: Dict[str, Any],
    plan: Dict[str, Any],
    *,
    price: float,
    price_nd: int,
    zone_low: float,
    zone_high: float,
    zone_gap_pct: Optional[float],
    stop_loss: float,
    stop_dist_pct: float,
    target_price: float,
    upside_pct: float,
    rr: float,
    regime_cycle: str,
    live_bias20: Optional[float],
    sig_hits: List[str],
    paper_buys: List[str],
    paper_held: List[str],
    exit_plan: Dict[str, Any],
    action_tier: str = "buy_now",
) -> Tuple[str, List[Dict[str, str]], List[str]]:
    """生成客观、有真实数字支撑的一句话买点、3~4 条买入依据与 1~2 条风险提示。"""
    reasons: List[Dict[str, str]] = []
    risks: List[str] = []

    pe = _sf(s.get("pe_ttm"))
    pb = _sf(s.get("pb"))
    pe_pct = _sf(s.get("pe_percentile"))
    dy = _sf(s.get("dividend_yield_pct"))
    roe = _sf(s.get("roe_pct"))
    profit_yoy = _sf(s.get("profit_yoy_pct"))
    val_score = _sf(s.get("val_score"))
    overall = _sf(s.get("overall_score"))
    rsi = _sf(s.get("rsi14"))
    atr_pct = _sf(plan.get("atr_pct"))

    # 1. 估值与安全垫理由
    val_parts: List[str] = []
    if pe is not None and pe > 0:
        pe_txt = f"PE {pe:.1f}倍"
        if pe_pct is not None:
            pe_txt += f"（历史 {pe_pct:.0f}% 分位）"
        val_parts.append(pe_txt)
    if pb is not None and pb > 0:
        val_parts.append(f"PB {pb:.2f}")
    if dy is not None and dy >= 2.0:
        val_parts.append(f"股息率 {dy:.2f}%")
    if upside_pct > 0:
        val_parts.append(f"距估值/目标中枢 +{upside_pct:.1f}%")
    if val_parts:
        reasons.append({
            "dim": "估值安全垫",
            "text": "；".join(val_parts) + (f"（估值分 {val_score:.0f}）" if val_score is not None else "") + "。",
        })

    # 2. 当前买点与赔率理由
    fmt_p = f"{{:.{price_nd}f}}"
    if zone_gap_pct is not None and zone_gap_pct <= 0:
        pos_txt = f"最新价 {fmt_p.format(price)} 已落入理想买区 {fmt_p.format(zone_low)}~{fmt_p.format(zone_high)}"
    elif zone_gap_pct is not None and zone_gap_pct <= 2.5:
        pos_txt = f"最新价 {fmt_p.format(price)} 紧贴理想买区上沿（仅偏离 +{zone_gap_pct:.1f}%）"
    elif zone_gap_pct is not None:
        pos_txt = f"最新价 {fmt_p.format(price)} 距理想买区上沿 +{zone_gap_pct:.1f}%，建议挂单 {fmt_p.format(zone_high)} 附近回踩承接"
    else:
        pos_txt = f"最新价 {fmt_p.format(price)}"

    tp1_p = _sf(exit_plan.get("tp1_price"))
    rr_cap_txt = f"1:{rr:.2f}" if rr < 5.0 else "1:5.0+"
    rr_txt = f"止损位 {fmt_p.format(stop_loss)}（下行空间 -{stop_dist_pct:.1f}%），保守目标 {fmt_p.format(target_price)}（+{upside_pct:.1f}%），盈亏比 {rr_cap_txt}"
    if tp1_p is not None:
        rr_txt += f"，TP1 半仓锁利位 {fmt_p.format(tp1_p)}"
    reasons.append({"dim": "买点与赔率", "text": f"{pos_txt}；{rr_txt}。"})

    # 3. 趋势周期与质量理由
    tq_parts: List[str] = []
    if regime_cycle and regime_cycle != "数据不足":
        tq_parts.append(f"处于「{regime_cycle}」周期")
    trend = str(s.get("trend_status") or "")
    if trend:
        tq_parts.append(trend)
    if live_bias20 is not None:
        tq_parts.append(f"20日乖离 {live_bias20:+.1f}%（未过热）")
    if roe is not None and roe >= 8.0:
        tq_parts.append(f"ROE {roe:.1f}%")
    if profit_yoy is not None and profit_yoy > 0:
        tq_parts.append(f"净利同比 +{profit_yoy:.1f}%")
    if tq_parts:
        reasons.append({"dim": "周期与质量", "text": "、".join(tq_parts) + "。"})

    # 4. 策略共振与三视角理由
    hs = _hz_score(s.get("h_short"))
    hm = _hz_score(s.get("h_mid"))
    hl = _hz_score(s.get("h_long"))
    res_parts: List[str] = []
    if sig_hits:
        res_parts.append(f"命中 {len(sig_hits)} 套量化策略（{' / '.join(sig_hits[:4])}）")
    if paper_buys:
        res_parts.append(f"模拟盘发出最新买入信号（{'、'.join(paper_buys[:2])}）")
    elif paper_held:
        res_parts.append(f"正收益模拟盘持有共振（{len(paper_held)} 套，如 {paper_held[0]}）")
    if hs is not None and hm is not None and hl is not None:
        res_parts.append(f"短/中/长三视角 {round(hs)}/{round(hm)}/{round(hl)} 分")
    if res_parts:
        reasons.append({"dim": "策略共振", "text": "；".join(res_parts) + "。"})

    # 风险提示（客观反方检查）
    red_cnt = int(s.get("red_flags_cnt") or 0)
    if red_cnt > 0:
        risks.append(f"存在 {red_cnt} 项财务提醒，建仓前请点开完整研报核对财务明细。")
    alerts = s.get("event_alerts") or []
    if isinstance(alerts, list) and alerts:
        risks.append(f"事件关注：{str(alerts[0])[:68]}")
    if regime_cycle == "下跌通道":
        risks.append("中期仍处下跌通道，严禁一次性满仓，仅适合左侧小仓试探并严守止损。")
    elif regime_cycle == "震荡区间":
        risks.append("处于震荡箱体，到达 TP1 建议先平半仓锁利，不恋战。")
    if atr_pct is not None and atr_pct >= 3.5:
        risks.append(f"日均振幅偏高（ATR {atr_pct:.1f}%），单股仓位宜适当收紧。")
    elif rsi is not None and rsi >= 65:
        risks.append(f"短线 RSI {rsi:.1f} 偏强，建议分批挂单回踩承接而非市价追涨。")
    if not risks:
        risks.append(f"如有效跌破止损位 {fmt_p.format(stop_loss)}（-{stop_dist_pct:.1f}%）须严格按纪律离场。")

    # 一句话摘要
    head_bits: List[str] = []
    trend = str(s.get("trend_status") or "")
    if action_tier != "buy_now" and (trend == "空头排列" or regime_cycle == "下跌通道"):
        head_bits.append(f"{'空头排列' if trend == '空头排列' else '下跌通道'}·待企稳确认")
    elif zone_gap_pct is not None and zone_gap_pct <= 0:
        head_bits.append("现价已入买区")
    elif zone_gap_pct is not None and zone_gap_pct <= 2.5:
        head_bits.append(f"紧贴买区(+{zone_gap_pct:.1f}%)")
    else:
        head_bits.append(f"建议挂单{fmt_p.format(zone_high)}回踩")
    if dy is not None and dy >= 3.5 and pe is not None and 0 < pe <= 15:
        head_bits.append(f"低估高息(PE {pe:.1f}/息{dy:.1f}%)")
    elif val_score is not None and val_score >= 70:
        head_bits.append(f"高估值安全垫({val_score:.0f}分)")
    elif overall is not None:
        head_bits.append(f"综合{overall:.1f}分")
    head_bits.append(f"盈亏比 {'1:' + f'{rr:.1f}' if rr < 5.0 else '1:5.0+'}")
    if len(sig_hits) >= 2:
        head_bits.append(f"{len(sig_hits)}策略共振")
    elif regime_cycle == "上涨通道":
        head_bits.append("上涨通道")
    headline = " · ".join(head_bits)

    return headline, reasons[:4], risks[:2]


def _pick_diversified(items: Sequence[Dict[str, Any]], limit: int = 10, max_per_sector: int = 2) -> List[Dict[str, Any]]:
    """按排序顺序挑选最多 limit 只标的，同一板块最多保留 max_per_sector 只防止行业过度集中。"""
    picked: List[Dict[str, Any]] = []
    sec_cnt: Dict[str, int] = defaultdict(int)
    overflow: List[Dict[str, Any]] = []
    for item in items:
        sec = str(item.get("sector_name") or item.get("industry") or "其他").strip() or "其他"
        if sec_cnt[sec] < max_per_sector:
            picked.append(item)
            sec_cnt[sec] += 1
            if len(picked) >= limit:
                return picked
        else:
            overflow.append(item)
    for item in overflow:
        if len(picked) >= limit:
            break
        picked.append(item)
    return picked


def build_buy_now_report(
    root: Optional[Path] = None,
    *,
    docs_dir: Optional[Path] = None,
    refresh_quotes: bool = True,
) -> Dict[str, Any]:
    """构建「今日最值得立即买入」决策报告，并可叠加当日最新腾讯收盘/盘中价。"""
    base = Path(root) if root else ROOT
    docs = Path(docs_dir) if docs_dir else base / "docs"
    data_dir = base / "stock_research" / "data"

    manifest = _load_json(docs / "manifest.json")
    stock_calc = _load_json(docs / "data" / "stock-calc.json")
    strategies_doc = _load_json(docs / "data" / "strategies.json")
    paper_state = _load_json(data_dir / "paper_state.json")
    realtime_state = _load_json(data_dir / "realtime_paper_state.json")
    evo_doc = _load_json(data_dir / "experience_cards.json")

    stocks = [s for s in (manifest.get("stocks") or []) if isinstance(s, dict)]
    plan_map: Dict[str, Dict[str, Any]] = {
        str(p.get("symbol")): p
        for p in (stock_calc.get("plans") or [])
        if isinstance(p, dict) and p.get("symbol")
    }
    sig_hits_map = _collect_strategy_hits(strategies_doc)
    paper_buys_map, paper_held_map = _collect_paper_resonance(paper_state, realtime_state)

    # 拉取 A/HK/US 全市场最新实时/收盘价，避免只停留在研报快照日价格
    live_quotes: Dict[str, Dict[str, Any]] = {}
    quote_asof = ""
    if refresh_quotes and stocks:
        live_quotes, quote_asof = _fetch_all_market_quotes(stocks, timeout=6.0)

    reject_counts: Counter[str] = Counter()
    buy_now_all: List[Dict[str, Any]] = []
    limit_wait_all: List[Dict[str, Any]] = []

    for s in stocks:
        sym = str(s.get("symbol") or "").strip()
        name = str(s.get("name") or sym).strip()
        market = str(s.get("market") or "A")
        if not sym:
            continue

        # 门禁 1：标的安全（ST / 严格高风险 / 回避减持 / 多重财务雷区）；允许「中高风险」但自动收紧建议仓位
        risk_level = str(s.get("risk_level") or "").strip()
        rating = str(s.get("rating") or "")
        action_label = str(s.get("action_label") or "")
        red_flags = int(s.get("red_flags_cnt") or 0)
        if "ST" in name.upper() or "退" in name:
            reject_counts["ST或退市警示"] += 1
            continue
        if risk_level == "高风险" or rating in ("回避", "谨慎减持") or any(k in action_label for k in ("回避", "严禁追高", "减仓")):
            reject_counts["高风险或评级回避"] += 1
            continue
        if red_flags >= 2:
            reject_counts["多重财务雷区(≥2)"] += 1
            continue
        event_reject, event_penalty = _parse_major_event_risk(s.get("event_alerts"))
        if event_reject:
            reject_counts["大额解禁或股东大幅减持"] += 1
            continue

        plan = plan_map.get(sym) or {}
        price_nd = int(plan.get("price_nd") or (3 if market == "HK" else 2))

        # 叠加最新实时/收盘价（全市场 A/HK/US 统一支持）
        q = live_quotes.get(_quote_code_for(sym, market))
        live_px = _sf((q or {}).get("price"))
        snap_px = _sf(s.get("price")) or _sf(plan.get("price"))
        price = live_px if (live_px is not None and live_px > 0) else snap_px
        change_pct = _sf((q or {}).get("pct")) if (q and live_px and live_px > 0) else _sf(s.get("change_pct"))
        if price is None or price <= 0:
            reject_counts["缺少有效现价"] += 1
            continue

        zone_low = _sf(plan.get("zone_low")) or _sf(s.get("buy_low"))
        zone_high = _sf(plan.get("zone_high")) or _sf(s.get("buy_high"))
        stop_loss = _sf(plan.get("stop_loss")) or _sf(s.get("stop_loss_price"))
        # 优先使用保守目标价（避免单边乐观目标价造成盈亏比虚高）
        raw_targets = [
            v for v in (
                _sf(s.get("target_price_cons")),
                _sf(s.get("fair_value_mid")),
                _sf(plan.get("target_price")),
                _sf(s.get("target_price_base")),
            )
            if v is not None and v > 0
        ]
        target_price = min(raw_targets[:2]) if len(raw_targets) >= 2 else (raw_targets[0] if raw_targets else None)
        atr14 = _sf(plan.get("atr14")) or round(price * 0.025, price_nd)
        ma20 = _sf(plan.get("ma20")) or _sf(s.get("ma20"))
        if not zone_low or not zone_high or not stop_loss or not target_price:
            reject_counts["缺少建仓或止损点位"] += 1
            continue

        # 门禁 2：不能已跌破或紧贴止损位（至少保留 2.2% 止损缓冲，防首日正常波动被扫损）
        if price <= stop_loss * 1.022:
            reject_counts["已跌破或紧贴止损位"] += 1
            continue

        # 门禁 3：周期排雷（不接极速下跌飞刀、不做铁丝网窄幅扫损）
        regime_obj = plan.get("regime") if isinstance(plan.get("regime"), dict) else {}
        regime_cycle = str(regime_obj.get("cycle") or "震荡区间")
        is_barbwire = bool(regime_obj.get("is_barbwire"))
        if regime_cycle == "极速下跌":
            reject_counts["极速下跌(防接飞刀)"] += 1
            continue
        if is_barbwire:
            reject_counts["铁丝网窄幅扫损震荡"] += 1
            continue

        # 门禁 4：防追高过热
        live_bias20 = ((price / ma20) - 1.0) * 100.0 if (ma20 and ma20 > 0) else _sf(s.get("bias20_pct"))
        rsi14 = _sf(s.get("rsi14"))
        if (live_bias20 is not None and live_bias20 >= 12.0) or (rsi14 is not None and rsi14 >= 72.0):
            reject_counts["短期过热追高(BIAS≥12%或RSI≥72)"] += 1
            continue

        # 门禁 5：空间与盈亏比硬护栏（按最新价实时重算）
        stop_dist_pct = (price - stop_loss) / price * 100.0
        upside_pct = (target_price / price - 1.0) * 100.0
        risk_per_share = max(price - stop_loss, 1e-6)
        rr = (target_price - price) / risk_per_share
        exit_plan = build_exit_plan(price, stop_loss, atr14, target_price=target_price, market=market)
        if rr < 1.5 or upside_pct < 8.0 or not exit_plan.get("gate_ok"):
            reject_counts["盈亏比<1.5或目标空间不足"] += 1
            continue

        zone_gap_pct = (price / zone_high - 1.0) * 100.0
        if zone_gap_pct > 8.5:
            reject_counts["现价高于买区超8.5%(待回踩)"] += 1
            continue

        # ---- 4 维实证打分 ----
        val_s = _sf(s.get("val_score"), 50.0) or 50.0
        pe_pct = _sf(s.get("pe_percentile"))
        dy = _sf(s.get("dividend_yield_pct"), 0.0) or 0.0
        pe_pct_score = _lin(100.0 - pe_pct, 20.0, 95.0, 40.0, 100.0, default=55.0) if pe_pct is not None else 55.0
        dy_score = _lin(dy, 0.5, 5.0, 35.0, 100.0, default=45.0)
        upside_score = _lin(upside_pct, 8.0, 40.0, 50.0, 100.0, default=60.0)
        dim_valuation = _clamp(0.50 * val_s + 0.20 * upside_score + 0.15 * pe_pct_score + 0.15 * dy_score)

        # 买点时机分
        if zone_low <= price <= zone_high:
            pos_score = 94.0
        elif price < zone_low:
            pos_score = 88.0
        elif zone_gap_pct <= 2.5:
            pos_score = 82.0 - zone_gap_pct * 3.0
        else:
            pos_score = max(45.0, 72.0 - (zone_gap_pct - 2.5) * 4.5)

        regime_adj = {
            "上涨通道": 10.0,
            "震荡区间": 3.0,
            "极速上涨": 1.0,
            "下跌通道": -14.0,
        }.get(regime_cycle, 0.0)
        trend_status = str(s.get("trend_status") or "")
        trend_adj = 4.0 if trend_status == "多头排列" else (-12.0 if trend_status == "空头排列" else 0.0)
        cool_adj = 0.0
        if live_bias20 is not None:
            if -4.0 <= live_bias20 <= 5.0:
                cool_adj += 4.0
            elif live_bias20 > 8.5:
                cool_adj -= 7.0
        if rsi14 is not None and 35.0 <= rsi14 <= 60.0:
            cool_adj += 3.0
        dim_timing = _clamp(pos_score + regime_adj + trend_adj + cool_adj)

        # 盈亏比与质量分
        overall = _sf(s.get("overall_score"), 55.0) or 55.0
        fund_s = _sf(s.get("fund_score"), 55.0) or 55.0
        roe = _sf(s.get("roe_pct"))
        profit_yoy = _sf(s.get("profit_yoy_pct"))
        rr_score = _lin(rr, 1.5, 4.0, 58.0, 100.0, default=65.0)
        q_bonus = (6.0 if red_flags == 0 else -12.0) + (5.0 if (roe is not None and roe >= 12.0) else 0.0) + (3.0 if (profit_yoy is not None and profit_yoy >= 5.0) else 0.0)
        dim_quality_rr = _clamp(0.50 * rr_score + 0.25 * overall + 0.25 * fund_s + q_bonus)

        # 多策略共振分
        sig_hits = sig_hits_map.get(sym) or []
        paper_buys = paper_buys_map.get(sym) or []
        paper_held = paper_held_map.get(sym) or []
        sig_base = 42.0 if not sig_hits else (60.0 if len(sig_hits) == 1 else (76.0 if len(sig_hits) == 2 else 90.0))
        hz_vals = [v for v in (_hz_score(s.get("h_short")), _hz_score(s.get("h_mid")), _hz_score(s.get("h_long"))) if v is not None]
        hz_avg = sum(hz_vals) / len(hz_vals) if hz_vals else 55.0
        hz_a_cnt = sum(1 for k in ("h_short", "h_mid", "h_long") if _hz_grade(s.get(k)) == "A")
        paper_bonus = (10.0 if paper_buys else 0.0) + min(8.0, len(paper_held) * 3.0)
        dim_resonance = _clamp(0.50 * sig_base + 0.38 * hz_avg + hz_a_cnt * 4.0 + paper_bonus)

        buy_score = round(
            _clamp(
                0.35 * dim_valuation
                + 0.25 * dim_timing
                + 0.20 * dim_quality_rr
                + 0.20 * dim_resonance
                - event_penalty
            ),
            1,
        )

        # 判定行动层级：空头排列或下跌通道只进左侧等待观察，不归入「立即分批建仓」
        is_immediate = (
            zone_gap_pct <= 2.5
            and rr >= 1.8
            and buy_score >= 68.0
            and regime_cycle != "下跌通道"
            and trend_status != "空头排列"
        )
        action_tier = "buy_now" if is_immediate else "limit_wait"
        if is_immediate:
            action_badge = "立即分批建仓"
        elif regime_cycle == "下跌通道" or trend_status == "空头排列":
            action_badge = "待趋势企稳"
        else:
            action_badge = "挂单等回踩"
        first_buy_price = round(min(price, zone_high), price_nd) if is_immediate else round(zone_high, price_nd)

        # 建议单股风险预算仓位上限（单笔最大止损敞口控制在总权益 1.5% 内；中高风险封顶 10%，稳健封顶 15%）
        risk_cap = 10.0 if risk_level == "中高风险" else 15.0
        risk_budget_w = 1.5 / max(stop_dist_pct / 100.0, 0.04)
        suggested_weight_pct = round(max(4.0, min(risk_cap, risk_budget_w)), 1)

        headline, reasons, risks = _build_reasons_and_risks(
            s,
            plan,
            price=price,
            price_nd=price_nd,
            zone_low=zone_low,
            zone_high=zone_high,
            zone_gap_pct=zone_gap_pct,
            stop_loss=stop_loss,
            stop_dist_pct=stop_dist_pct,
            target_price=target_price,
            upside_pct=upside_pct,
            rr=rr,
            regime_cycle=regime_cycle,
            live_bias20=live_bias20,
            sig_hits=sig_hits,
            paper_buys=paper_buys,
            paper_held=paper_held,
            exit_plan=exit_plan,
            action_tier=action_tier,
        )

        # 风格适配分（供低估高息 / 波段进攻两套子榜使用）
        pe_val = _sf(s.get("pe_ttm"))
        value_style_score = round(
            0.55 * dim_valuation
            + 0.25 * dim_timing
            + 0.20 * dim_quality_rr
            + (8.0 if (dy >= 3.5 and pe_val is not None and 0 < pe_val <= 15.0) else 0.0),
            1,
        )
        hm_val = _hz_score(s.get("h_mid")) or 55.0
        swing_style_score = round(
            0.35 * dim_timing
            + 0.30 * dim_resonance
            + 0.20 * dim_quality_rr
            + 0.15 * hm_val
            + (8.0 if regime_cycle == "上涨通道" else 0.0)
            + (5.0 if s.get("trend_status") == "多头排列" else 0.0),
            1,
        )

        rec: Dict[str, Any] = {
            "symbol": sym,
            "name": name,
            "market": market,
            "sector_name": str(s.get("sector_name") or s.get("industry") or "其他"),
            "industry": str(s.get("industry") or ""),
            "rating": rating,
            "report_href": str(s.get("report_href") or ""),
            "action_tier": action_tier,
            "action_badge": action_badge,
            "buy_score": buy_score,
            "value_style_score": value_style_score,
            "swing_style_score": swing_style_score,
            "sub_scores": {
                "valuation": round(dim_valuation, 1),
                "timing": round(dim_timing, 1),
                "quality_rr": round(dim_quality_rr, 1),
                "resonance": round(dim_resonance, 1),
            },
            "price": round(price, price_nd),
            "price_source": "live" if (q and live_px and live_px > 0) else "snapshot",
            "change_pct": _rn(change_pct, 2),
            "overall_score": _rn(overall, 1),
            "val_score": _rn(val_s, 1),
            "pe_ttm": _rn(pe_val, 1),
            "pb": _rn(_sf(s.get("pb")), 2),
            "pe_percentile": _rn(pe_pct, 0),
            "roe_pct": _rn(roe, 1),
            "dividend_yield_pct": _rn(dy, 2),
            "bias20_pct": _rn(live_bias20, 1),
            "rsi14": _rn(rsi14, 1),
            "trend_status": str(s.get("trend_status") or ""),
            "regime": regime_cycle,
            "h_short": _rn(_hz_score(s.get("h_short")), 0),
            "h_mid": _rn(_hz_score(s.get("h_mid")), 0),
            "h_long": _rn(_hz_score(s.get("h_long")), 0),
            "strategy_hits": sig_hits,
            "paper_buys": paper_buys,
            "paper_held_count": len(paper_held),
            "headline": headline,
            "reasons": reasons,
            "risks": risks,
            "execution": {
                "price_nd": price_nd,
                "currency": str(plan.get("currency") or "CNY"),
                "fx_to_cny": _sf(plan.get("fx_to_cny"), 1.0) or 1.0,
                "lot_size": int(plan.get("lot_size") or (100 if market == "A" else 1)),
                "lot_unit": str(plan.get("lot_unit") or ("手" if market == "A" else "股")),
                "zone_low": round(zone_low, price_nd),
                "zone_high": round(zone_high, price_nd),
                "zone_gap_pct": round(zone_gap_pct, 2),
                "first_buy_price": first_buy_price,
                "stop_loss": round(stop_loss, price_nd),
                "stop_dist_pct": round(stop_dist_pct, 2),
                "tp1_price": exit_plan.get("tp1_price"),
                "tp1_pct": exit_plan.get("tp1_pct"),
                "tp2_price": exit_plan.get("tp2_price") or round(target_price, price_nd),
                "tp2_pct": exit_plan.get("tp2_pct") or round(upside_pct, 2),
                "target_price": round(target_price, price_nd),
                "upside_pct": round(upside_pct, 2),
                "rr_ratio": round(rr, 2),
                "atr_pct": _rn(_sf(plan.get("atr_pct")), 2),
                "suggested_weight_pct": suggested_weight_pct,
            },
        }

        if action_tier == "buy_now":
            buy_now_all.append(rec)
        else:
            limit_wait_all.append(rec)

    buy_now_all.sort(key=lambda x: (-x["buy_score"], -x["execution"]["rr_ratio"], x["symbol"]))
    limit_wait_all.sort(key=lambda x: (-x["buy_score"], x["execution"]["zone_gap_pct"], x["symbol"]))

    # 行业分散后的三大风格 Top 榜（同时单列纯 A 股精选，方便 A 股用户直看）
    a_buy_now = [x for x in buy_now_all if x.get("market") == "A"]
    top_balanced = _pick_diversified(a_buy_now or buy_now_all, limit=10, max_per_sector=2)
    top_all_markets = _pick_diversified(buy_now_all, limit=10, max_per_sector=2)
    value_pool = sorted(
        [x for x in (a_buy_now or buy_now_all) if (x.get("dividend_yield_pct") or 0) >= 2.5 or ((x.get("pe_ttm") or 999) <= 18)],
        key=lambda x: (-x["value_style_score"], -x["buy_score"]),
    )
    top_value = _pick_diversified(value_pool or a_buy_now or buy_now_all, limit=10, max_per_sector=2)
    swing_pool = sorted(
        [x for x in (a_buy_now or buy_now_all) if x.get("regime") in ("上涨通道", "极速上涨") or x.get("trend_status") == "多头排列"],
        key=lambda x: (-x["swing_style_score"], -x["buy_score"]),
    )
    top_swing = _pick_diversified(swing_pool or a_buy_now or buy_now_all, limit=10, max_per_sector=2)
    top_limit_wait = _pick_diversified([x for x in limit_wait_all if x.get("market") == "A"] or limit_wait_all, limit=8, max_per_sector=2)

    # 市场总仓位环境建议（结合大盘广度与硬风控闸门）
    breadth = (manifest.get("market_snapshot") or {}).get("breadth") or {}
    up_ratio = _sf(breadth.get("up_ratio_pct"))
    regime_label = str(breadth.get("regime_label") or "震荡")
    gr = evo_doc.get("guardrails") or {}
    if gr.get("kill_switch"):
        stance = "暂停新开仓（Kill Switch 已激活）"
        stance_level = "danger"
        max_total_pos = "0%"
    elif up_ratio is not None and up_ratio <= 30:
        stance = "市场偏冷 · 仅轻仓左侧分批（建议总仓 ≤ 50%）"
        stance_level = "warn"
        max_total_pos = "30%~50%"
    elif up_ratio is not None and up_ratio >= 65:
        stance = "情绪偏暖 · 可积极建仓但严防追高（建议总仓 60%~80%）"
        stance_level = "ok"
        max_total_pos = "60%~80%"
    else:
        stance = "震荡分化 · 严守买区低吸与 TP1 半仓锁利（建议总仓 50%~70%）"
        stance_level = "ok"
        max_total_pos = "50%~70%"

    now_s = datetime.now(CN_TZ).strftime("%Y-%m-%d %H:%M:%S")
    return {
        "schema_version": 1,
        "generated_at": now_s,
        "data_asof": str(manifest.get("data_asof") or ""),
        "quote_asof": quote_asof or str(manifest.get("data_asof") or ""),
        "market_stance": {
            "label": stance,
            "level": stance_level,
            "regime_label": regime_label,
            "up_ratio_pct": _rn(up_ratio, 1),
            "suggested_total_pos": max_total_pos,
            "kill_switch": bool(gr.get("kill_switch")),
        },
        "summary": {
            "scanned": len(stocks),
            "buy_now_count": len(buy_now_all),
            "limit_wait_count": len(limit_wait_all),
            "rejected_count": sum(reject_counts.values()),
            "reject_breakdown": dict(reject_counts.most_common()),
        },
        "methodology": {
            "weights": [
                {"name": "估值安全垫", "pct": 35, "desc": "实证唯一强正 IC 维度：估值分、历史 PE 分位、股息率与折价空间"},
                {"name": "买点时机", "pct": 25, "desc": "现价落入理想买区程度、上涨通道加分、拒绝高位追涨"},
                {"name": "盈亏比与质量", "pct": 20, "desc": "最新价实算 R/R ≥ 1.8、财务零雷区、ROE 与盈利质量"},
                {"name": "多策略共振", "pct": 20, "desc": "9 套独立策略信号命中数、短中长三视角与正收益模拟盘持仓共振"},
            ],
            "gates": [
                "剔除 ST、高风险、回避/减持评级、≥2 项财务雷区及大额解禁(≥15%)/股东大幅净减持(≥10%)标的",
                "剔除已跌破或紧贴止损位（距止损 ≤ 2.2%）的破位/易扫损标的",
                "剔除极速下跌（防接飞刀）、铁丝网窄幅扫损，且空头排列/下跌通道不进立即买",
                "剔除短期过热追高股（BIAS20 ≥ 12% 或 RSI14 ≥ 72）",
                "要求最新价实算盈亏比 ≥ 1.8、目标空间 ≥ 8% 且同板块最多选 2 只分散风险",
            ],
        },
        "picks": {
            "balanced": top_balanced,
            "all_markets": top_all_markets,
            "value_div": top_value,
            "swing_trend": top_swing,
            "limit_wait": top_limit_wait,
        },
    }
