"""TradingView Webhook 信号账本。

设计边界：
- 只接收、标准化、留存 TradingView 警报，不连接券商、不发送真实委托；
- 默认写入本机 ``.cache/tradingview/signals.jsonl``，不进入 Git；
- Webhook 地址使用一次性生成的本机令牌，TradingView 无法设置自定义请求头，
  因此允许通过 URL 查询参数或请求体传递令牌；
- 同一根 K 线、同一动作、同一价格的重复警报做幂等去重。
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
CACHE_DIR = ROOT / ".cache" / "tradingview"
SIGNALS_PATH = CACHE_DIR / "signals.jsonl"
TOKEN_PATH = CACHE_DIR / "webhook_token.txt"
CN_TZ = ZoneInfo("Asia/Shanghai")

_LOCK = threading.Lock()
_SEEN_KEYS: set[str] = set()
_SEEN_LOADED = False

ACTION_ALIASES = {
    "buy": "buy",
    "long": "buy",
    "entry_long": "buy",
    "buy_to_open": "buy",
    "add": "buy",
    "买入": "buy",
    "加仓": "buy",
    "做多": "buy",
    "sell": "sell",
    "short": "sell",
    "sell_to_close": "sell",
    "exit_long": "sell",
    "reduce": "sell",
    "卖出": "sell",
    "减仓": "sell",
    "止盈": "sell",
    "止损": "sell",
    "close": "close",
    "flat": "close",
    "exit": "close",
    "close_all": "close",
    "清仓": "close",
    "平仓": "close",
}

TEXT_PATTERN = re.compile(
    r"(?P<action>买入|卖出|加仓|减仓|清仓|平仓|BUY|SELL|CLOSE|FLAT)\s*"
    r"(?P<code>\d{6})?[^\d]{0,20}(?P<price>\d+(?:\.\d+)?)?",
    re.IGNORECASE,
)


def now_str() -> str:
    return datetime.now(CN_TZ).strftime("%Y-%m-%d %H:%M:%S")


def ensure_token() -> str:
    """读取环境变量令牌；未配置时在本机生成持久令牌。"""
    import os

    env_token = str(os.getenv("TRADINGVIEW_WEBHOOK_TOKEN") or "").strip()
    if env_token:
        return env_token

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    if TOKEN_PATH.exists():
        token = TOKEN_PATH.read_text(encoding="utf-8").strip()
        if token:
            return token

    token = secrets.token_urlsafe(28)
    TOKEN_PATH.write_text(token, encoding="utf-8")
    return token


def verify_token(candidate: str) -> bool:
    expected = ensure_token()
    return bool(candidate) and hmac.compare_digest(str(candidate), expected)


def market_from_symbol(symbol: str) -> Tuple[str, str]:
    """返回 (标准代码, 市场)；无法识别时市场为 UNKNOWN。"""
    raw = str(symbol or "").strip().upper()
    if not raw:
        return "", "UNKNOWN"

    # 1) 显式交易所前缀（如 SSE:600519 / SZSE:000001 / HKEX:00700 / NASDAQ:AAPL）
    exchange = ""
    body = raw
    if ":" in body:
        exchange, body = body.split(":", 1)
        exchange, body = exchange.strip(), body.strip()

    # 2) 显式市场后缀（如 600519.SS / 000001.SZ / 920001.BJ / 00700.HK）
    #    注意保留美股类股点号（如 BRK.B / BF.B）不被截断！
    suffix = ""
    if "." in body:
        head, tail = body.rsplit(".", 1)
        if tail in ("SS", "SH", "SZ", "BJ", "HK"):
            body, suffix = head.strip(), tail
    elif "_" in body:
        parts = body.split("_")
        if parts[-1].isdigit():
            body = parts[-1]
        elif parts[0].isdigit():
            body = parts[0]

    code = body.strip()
    if suffix == "HK" or exchange in ("HKEX", "HKG", "HK"):
        if re.fullmatch(r"\d{1,5}", code):
            return code.zfill(5), "HK"
    if suffix in ("SS", "SH", "SZ", "BJ") or exchange in ("SSE", "SZSE", "BSE", "SHSE", "SH", "SZ", "BJ"):
        if re.fullmatch(r"\d{6}", code):
            return code, "A"

    if re.fullmatch(r"\d{6}", code):
        return code, "A"

    if re.fullmatch(r"\d{4,5}", code):
        return code.zfill(5), "HK"

    if re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,9}", code):
        return code, "US"

    return code, "UNKNOWN"


def _first_value(data: Dict[str, Any], keys: Iterable[str]) -> Any:
    for key in keys:
        if key in data and data[key] not in (None, ""):
            return data[key]
    return None


def _float(value: Any) -> Optional[float]:
    try:
        if value in (None, "", "NaN"):
            return None
        number = float(value)
        return number if number == number else None
    except (TypeError, ValueError):
        return None


def normalize_action(value: Any) -> str:
    text = str(value or "").strip().lower()
    if not text:
        return "unknown"
    if text in ACTION_ALIASES:
        return ACTION_ALIASES[text]

    for alias, normalized in ACTION_ALIASES.items():
        if alias in text:
            return normalized
    return "unknown"


def _is_placeholder(value: Any) -> bool:
    return isinstance(value, str) and any(
        token in value for token in ("{{", "strategy.order.", "strategy.")
    )


def _flatten_into(target: Dict[str, Any], source: Dict[str, Any]) -> None:
    """把嵌套字典中的叶子字段提升到顶层，占位符允许被真实值覆盖。"""
    for key, value in source.items():
        if isinstance(value, dict):
            _flatten_into(target, value)
        elif key not in target or _is_placeholder(target.get(key)):
            target[key] = value


def parse_alert_body(body: bytes, content_type: str = "") -> Dict[str, Any]:
    """解析 JSON 或 TradingView 纯文本警报。"""
    text = body.decode("utf-8", errors="replace").strip()
    if not text:
        return {"raw": "", "parse_status": "empty"}

    is_json = "json" in content_type.lower() or text.startswith(("{", "["))
    if is_json:
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                parsed = parsed[0] if parsed and isinstance(parsed[0], dict) else {}
            if not isinstance(parsed, dict):
                return {"raw": text, "parse_status": "unsupported_json"}

            # 兼容 TradingView 常见嵌套：{"strategy": {"order": {...}}}
            flat = dict(parsed)
            for nested_key in ("strategy", "order", "alert", "payload"):
                nested = parsed.get(nested_key)
                if isinstance(nested, dict):
                    _flatten_into(flat, nested)
            flat["raw"] = text
            flat["parse_status"] = "json"
            return flat
        except json.JSONDecodeError:
            pass

    match = TEXT_PATTERN.search(text)
    if match:
        return {
            "raw": text,
            "parse_status": "text",
            "action": match.group("action"),
            "code": match.group("code"),
            "price": match.group("price"),
        }

    return {"raw": text, "parse_status": "text_unstructured"}


def normalize_signal(payload: Dict[str, Any]) -> Dict[str, Any]:
    symbol = str(
        _first_value(payload, ("symbol", "ticker", "tickerid", "code", "stock_code", "security")) or ""
    )
    code, market = market_from_symbol(symbol)
    action = normalize_action(
        _first_value(payload, ("action", "side", "order_action", "signal", "event", "type"))
    )

    price = _float(_first_value(payload, ("price", "last_price", "close", "last", "fill_price")))
    quantity = _float(
        _first_value(payload, ("qty", "quantity", "shares", "contracts", "order_contracts", "amount"))
    )
    position_percent = _float(
        _first_value(payload, ("position_percent", "position_pct", "order_size_percent", "pct"))
    )

    return {
        "source": "tradingview",
        "received_at": now_str(),
        "symbol": symbol,
        "code": code,
        "market": market,
        "action": action,
        "price": price,
        "quantity": quantity,
        "position_percent": position_percent,
        "strategy": str(_first_value(payload, ("strategy", "strategy_name", "indicator", "name")) or ""),
        "timeframe": str(_first_value(payload, ("timeframe", "interval", "resolution")) or ""),
        "bar_time": str(_first_value(payload, ("bar_time", "time", "timenow", "alert_time")) or ""),
        "alert_id": str(_first_value(payload, ("alert_id", "id", "webhook_id")) or ""),
        "message": str(_first_value(payload, ("message", "text", "comment")) or payload.get("raw") or "")[:1000],
        "parse_status": str(payload.get("parse_status") or "unknown"),
        "raw": str(payload.get("raw") or "")[:4000],
    }


def _dedupe_key(signal: Dict[str, Any]) -> str:
    if signal.get("alert_id"):
        return f"alert:{signal['alert_id']}"
    basis = "|".join(
        str(signal.get(k) or "")
        for k in ("code", "market", "action", "price", "bar_time", "strategy", "message")
    )
    return "hash:" + hashlib.sha256(basis.encode("utf-8")).hexdigest()[:24]


def _load_seen_keys_locked() -> None:
    global _SEEN_LOADED
    if _SEEN_LOADED:
        return
    if SIGNALS_PATH.exists():
        try:
            with SIGNALS_PATH.open("r", encoding="utf-8") as f:
                for line in f:
                    try:
                        row = json.loads(line)
                        key = row.get("dedupe_key")
                        if key:
                            _SEEN_KEYS.add(key)
                    except json.JSONDecodeError:
                        continue
        except OSError:
            pass
    _SEEN_LOADED = True


def record_signal(signal: Dict[str, Any]) -> Tuple[Dict[str, Any], bool]:
    """追加信号；返回 (记录, 是否新写入)。"""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    key = _dedupe_key(signal)
    with _LOCK:
        _load_seen_keys_locked()
        if key in _SEEN_KEYS:
            existing = dict(signal)
            existing["dedupe_key"] = key
            existing["duplicate"] = True
            return existing, False

        record = {
            "id": f"tv_{int(time.time() * 1000)}_{secrets.token_hex(3)}",
            "dedupe_key": key,
            "duplicate": False,
            "status": "recorded",
            "paper_executed": False,
            **signal,
        }
        with SIGNALS_PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        _SEEN_KEYS.add(key)
        return record, True


def list_signals(limit: int = 100, action: str = "", code: str = "") -> List[Dict[str, Any]]:
    if not SIGNALS_PATH.exists():
        return []

    action = str(action or "").strip().lower()
    raw_code = str(code or "").strip().upper()
    norm_code = ""
    if raw_code:
        parsed_code, parsed_mkt = market_from_symbol(raw_code)
        norm_code = parsed_code if parsed_mkt != "UNKNOWN" else raw_code
    rows: List[Dict[str, Any]] = []
    with SIGNALS_PATH.open("r", encoding="utf-8") as f:
        for line in f:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if action and str(row.get("action") or "").lower() != action:
                continue
            if norm_code and str(row.get("code") or "").upper() != norm_code:
                continue
            rows.append(row)

    rows.reverse()
    return rows[: max(1, min(int(limit), 1000))]


def signal_stats() -> Dict[str, Any]:
    rows = list_signals(limit=1000)
    by_action: Dict[str, int] = {}
    by_code: Dict[str, int] = {}
    for row in rows:
        by_action[str(row.get("action") or "unknown")] = by_action.get(str(row.get("action") or "unknown"), 0) + 1
        if row.get("code"):
            by_code[row["code"]] = by_code.get(row["code"], 0) + 1
    return {
        "total_recent": len(rows),
        "by_action": by_action,
        "top_codes": sorted(by_code.items(), key=lambda x: x[1], reverse=True)[:10],
        "last_received_at": rows[0].get("received_at") if rows else "",
        "paper_execution_enabled": False,
        "note": "当前仅记录和评估 TradingView 信号，不连接券商、不自动下单。",
    }
