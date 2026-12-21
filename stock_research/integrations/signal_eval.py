"""TradingView 信号的保守前向评估。

口径：
- 不假设信号能按触发时的收盘价成交，统一取信号日之后第一根日 K 的开盘价；
- 买入信号计算持有到第 5/20 个交易日收盘的收益，并扣除简化交易成本；
- 卖出/清仓信号不假设可以做空，只计算“若按次日开盘退出，之后避免了多少涨跌”；
- 样本不足时只给统计结果和“观察中”提示，不把小样本均值包装成最优参数。
"""

from __future__ import annotations

import json
import statistics
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from zoneinfo import ZoneInfo

from ..models import ResolvedTicker
from ..providers.tencent import TencentProvider
from .tradingview import CACHE_DIR, list_signals

CN_TZ = ZoneInfo("Asia/Shanghai")
EVALUATION_PATH = CACHE_DIR / "evaluation.json"

# 与实时模拟盘保持同一量级的简化成本假设
BUY_COST = 0.00025 + 0.00001 + 0.0005
SELL_COST = 0.00025 + 0.0005 + 0.00001 + 0.0005
HORIZONS = (5, 20)
MIN_GROUP_SAMPLE = 30


def signal_date(signal: Dict[str, Any]) -> str:
    """提取信号在 A 股时区的交易日日期（YYYY-MM-DD）。"""
    for value in (signal.get("bar_time"), signal.get("received_at")):
        text = str(value or "").strip()
        if not text:
            continue
        if len(text) >= 10 and text[:4].isdigit():
            date_part = text[:10]
            # 纯日期或本机时间直接使用；带 Z/时区的 ISO 时间转换到北京时间。
            if "T" in text or "Z" in text.upper() or "+" in text[10:]:
                try:
                    normalized = text.replace("Z", "+00:00")
                    dt = datetime.fromisoformat(normalized)
                    if dt.tzinfo is not None:
                        return dt.astimezone(CN_TZ).strftime("%Y-%m-%d")
                except ValueError:
                    pass
            return date_part
    return ""


def _tencent_code(code: str) -> str:
    if code.startswith(("60", "68", "90", "11", "50", "51", "52", "56", "58")):
        return "sh" + code
    if code.startswith(("4", "8", "92")):
        return "bj" + code
    return "sz" + code


def fetch_a_daily(code: str, limit: int = 380) -> List[Dict[str, Any]]:
    """通过腾讯免费日 K 获取前复权数据；失败时返回空列表。"""
    code = str(code or "").strip()
    if len(code) != 6 or not code.isdigit():
        return []

    exchange = "SH" if code.startswith(("60", "68", "90", "11", "50", "51", "52", "56", "58")) else (
        "BJ" if code.startswith(("4", "8", "92")) else "SZ"
    )
    ticker = ResolvedTicker(
        query=code,
        symbol=code,
        name="",
        market="A",
        exchange=exchange,
        currency="CNY",
        eastmoney_secid=("1." if exchange == "SH" else "0.") + code,
        tencent_code=_tencent_code(code),
        yahoo_symbol=code + (".SS" if exchange == "SH" else ".SZ"),
    )
    try:
        return TencentProvider(timeout=8).fetch_kline(ticker, limit=limit)
    except Exception:
        return []


def _entry_index(bars: List[Dict[str, Any]], date_text: str) -> Optional[int]:
    if not bars or not date_text:
        return None
    for i, bar in enumerate(bars):
        if str(bar.get("date") or "") > date_text:
            return i
    return None


def evaluate_signal(
    signal: Dict[str, Any],
    bars: List[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """评估单条已完成信号；数据不足时返回 None。"""
    action = str(signal.get("action") or "").lower()
    if action not in ("buy", "sell", "close"):
        return None

    date_text = signal_date(signal)
    entry_i = _entry_index(bars, date_text)
    if entry_i is None or entry_i >= len(bars):
        return None

    entry_open = float(bars[entry_i].get("open") or 0)
    if entry_open <= 0:
        return None

    result: Dict[str, Any] = {
        "id": signal.get("id"),
        "code": signal.get("code"),
        "action": action,
        "strategy": signal.get("strategy") or "",
        "timeframe": signal.get("timeframe") or "",
        "signal_date": date_text,
        "entry_date": bars[entry_i].get("date"),
        "entry_open": round(entry_open, 4),
        "horizons": {},
    }

    direction = 1.0 if action == "buy" else -1.0
    for horizon in HORIZONS:
        exit_i = entry_i + horizon
        if exit_i >= len(bars):
            continue
        exit_close = float(bars[exit_i].get("close") or 0)
        if exit_close <= 0:
            continue

        gross = (exit_close / entry_open - 1.0) * direction
        if action == "buy":
            net = (
                exit_close * (1 - SELL_COST)
                / (entry_open * (1 + BUY_COST))
                - 1.0
            )
        else:
            # 卖出信号只做择时观察：后续下跌记为正贡献；不模拟做空收益。
            net = gross
        result["horizons"][str(horizon)] = {
            "exit_date": bars[exit_i].get("date"),
            "exit_close": round(exit_close, 4),
            "gross_return_pct": round(gross * 100, 2),
            "net_return_pct": round(net * 100, 2),
            "tradable": action == "buy",
        }

    return result if result["horizons"] else None


def _mean(values: List[float]) -> Optional[float]:
    return round(statistics.mean(values), 2) if values else None


def _median(values: List[float]) -> Optional[float]:
    return round(statistics.median(values), 2) if values else None


def aggregate(evaluated: List[Dict[str, Any]]) -> Dict[str, Any]:
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for row in evaluated:
        key = "|".join(
            [
                str(row.get("action") or "unknown"),
                str(row.get("strategy") or "未命名策略"),
                str(row.get("timeframe") or "未设置周期"),
            ]
        )
        groups.setdefault(key, []).append(row)

    out_groups = []
    for key, rows in groups.items():
        action, strategy, timeframe = key.split("|", 2)
        item: Dict[str, Any] = {
            "action": action,
            "strategy": strategy,
            "timeframe": timeframe,
            "n": len(rows),
            "sample_status": "可初步观察" if len(rows) >= MIN_GROUP_SAMPLE else "样本不足，仅记录不做结论",
        }
        for horizon in HORIZONS:
            vals = []
            for row in rows:
                h = (row.get("horizons") or {}).get(str(horizon))
                if h and h.get("net_return_pct") is not None:
                    vals.append(float(h["net_return_pct"]))
            item[f"h{horizon}_avg_pct"] = _mean(vals)
            item[f"h{horizon}_median_pct"] = _median(vals)
            item[f"h{horizon}_win_rate_pct"] = (
                round(100 * sum(1 for v in vals if v > 0) / len(vals), 1) if vals else None
            )
            item[f"h{horizon}_completed"] = len(vals)
        out_groups.append(item)

    out_groups.sort(key=lambda x: (x["n"], x.get("h20_completed") or 0), reverse=True)
    return {
        "generated_at": datetime.now(CN_TZ).strftime("%Y-%m-%d %H:%M:%S"),
        "evaluated_signals": len(evaluated),
        "min_group_sample": MIN_GROUP_SAMPLE,
        "cost_assumption": {
            "buy_cost_pct": round(BUY_COST * 100, 3),
            "sell_cost_pct": round(SELL_COST * 100, 3),
            "execution": "信号日后第一根日K开盘价",
        },
        "groups": out_groups,
        "note": "卖出/清仓信号为规避回撤的择时评分，不代表做空收益；样本外验证前不得作为参数最优结论。",
    }


def evaluate_all(
    limit: int = 1000,
    kline_fetcher: Optional[Callable[[str], List[Dict[str, Any]]]] = None,
) -> Dict[str, Any]:
    """读取信号账本并评估所有已完成窗口。"""
    fetcher = kline_fetcher or (lambda code: fetch_a_daily(code))
    signals = [
        s for s in list_signals(limit=limit)
        if s.get("market") == "A" and s.get("code") and s.get("action") in ("buy", "sell", "close")
    ]

    bars_cache: Dict[str, List[Dict[str, Any]]] = {}
    rows: List[Dict[str, Any]] = []
    skipped: Dict[str, int] = {"no_bars": 0, "not_enough_future_bars": 0}

    for signal in reversed(signals):  # 按时间正序评估，便于理解缓存过程
        code = str(signal["code"])
        if code not in bars_cache:
            bars_cache[code] = fetcher(code) or []
        bars = bars_cache[code]
        if not bars:
            skipped["no_bars"] += 1
            continue
        row = evaluate_signal(signal, bars)
        if row is None:
            skipped["not_enough_future_bars"] += 1
            continue
        rows.append(row)

    summary = aggregate(rows)
    summary["skipped"] = skipped
    summary["details"] = list(reversed(rows))[:200]
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    EVALUATION_PATH.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def load_cached_evaluation() -> Dict[str, Any]:
    if EVALUATION_PATH.exists():
        try:
            return json.loads(EVALUATION_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {
        "evaluated_signals": 0,
        "groups": [],
        "note": "尚未生成评估；收到信号并积累后续行情后可刷新。",
    }
