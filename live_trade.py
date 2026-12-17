#!/usr/bin/env python
"""实盘桥接干跑入口。

当前版本只支持 --dry-run：
1. 读取模拟盘 paper_state.json 的待执行委托；
2. 读取 validation_snapshot.json，只放行 verdict_code == "pass" 的策略；
3. 经 DryRunBroker 生成干跑委托单，不联网、不发送真实委托。

真实券商（QMT/miniQMT/PTrade）适配必须在完成券商权限申请、程序化交易报备、
本地仿真联调之后，由用户本人在本地显式启用；当前 --live 会直接拒绝。
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from stock_research.execution.broker_interface import DryRunBroker, OrderTicket

ROOT = Path(__file__).resolve().parent
PAPER_STATE = ROOT / "stock_research" / "data" / "paper_state.json"
VALIDATION_SNAPSHOT = ROOT / "stock_research" / "data" / "validation_snapshot.json"
OUT_DIR = ROOT / ".cache" / "live"


def _load_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _passing_strategies(validation: Dict[str, Any]) -> set:
    out = set()
    for s in validation.get("strategies") or []:
        if isinstance(s, dict) and str(s.get("verdict_code") or "") == "pass":
            out.add(str(s.get("id") or ""))
    return out


def _ticket_from_order(order: Dict[str, Any], strategy_name: str) -> OrderTicket | None:
    code = str(order.get("code") or "").strip()
    side = str(order.get("side") or "BUY").upper()
    if not code:
        return None
    ref = float(order.get("price_hint") or 0.0)
    qty = int(order.get("shares") or 0)
    if qty <= 0 and ref > 0:
        qty = int(float(order.get("amount") or 0) / ref / 100) * 100
    if qty <= 0:
        return None
    amount = qty * ref if ref > 0 else float(order.get("amount") or 0)
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    sid = str(order.get("strategy_id") or "")
    return OrderTicket(
        ticket_id=f"DRY-{stamp}-{sid}-{code}-{side}",
        created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        strategy_id=sid,
        strategy_name=strategy_name or sid,
        code=code,
        side=side,
        quantity=qty,
        reference_price=round(ref, 3),
        limit_price=round(ref * (1.0005 if side == "BUY" else 0.9995), 3) if ref > 0 else 0.0,
        amount=round(amount, 2),
        reason=str(order.get("reason") or "模拟盘待执行信号（干跑）"),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="AlphaScope 实盘桥接（当前仅干跑）")
    parser.add_argument("--dry-run", action="store_true", help="干跑：只生成委托单，不连接券商、不发送（默认）")
    parser.add_argument("--live", action="store_true", help="实盘发送（当前版本明确禁用）")
    args = parser.parse_args()

    if args.live:
        print("已拒绝 --live：当前未完成券商实盘接入（0/32 策略通过闸门、前向 0/60 日），且本地未配置券商网关。")
        print("请先阅读 docs/broker.html 的接入步骤；当前只允许 --dry-run。")
        return 2

    paper = _load_json(PAPER_STATE, {})
    validation = _load_json(VALIDATION_SNAPSHOT, {})
    passing = _passing_strategies(validation)
    summary = validation.get("summary") or {}
    strategies = paper.get("strategies") or {}

    tickets: List[OrderTicket] = []
    blocked: Counter = Counter()
    blocked_total = 0
    for sid, acc in strategies.items():
        if not isinstance(acc, dict):
            continue
        pending = acc.get("pending_orders") or []
        if not pending:
            continue
        if sid not in passing:
            blocked[sid] += len(pending)
            blocked_total += len(pending)
            continue
        for o in pending:
            if not isinstance(o, dict):
                continue
            t = _ticket_from_order(o, str(acc.get("name") or sid))
            if t:
                tickets.append(t)
            else:
                blocked_total += 1

    broker = DryRunBroker()
    conn = broker.connect()
    responses = []
    for t in tickets:
        responses.append({"ticket": t.to_dict(), "response": broker.place_order(t)})
    broker.disconnect()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    today = datetime.now().strftime("%Y%m%d")
    out_path = OUT_DIR / f"live_order_tickets_{today}.json"
    payload = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "mode": "DRY_RUN",
        "live_trading_enabled": False,
        "broker": conn,
        "validation": {
            "total": summary.get("total"),
            "pass": summary.get("pass"),
            "forward_days": summary.get("forward_days"),
            "forward_days_needed": summary.get("forward_days_needed"),
        },
        "passing_strategies": sorted(passing),
        "pending_executable": len(tickets),
        "blocked_by_gate": blocked_total,
        "blocked_by_strategy": dict(blocked),
        "responses": responses,
        "note": "干跑结果，不构成真实委托；真实交易需本人完成券商权限申请、程序化交易报备和本地网关联调。",
    }
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[live_trade] 模式：DRY_RUN（干跑，不联网、不下单）")
    print(f"[live_trade] 策略闸门：{summary.get('pass', 0)} / {summary.get('total', 0)} 通过；前向 {summary.get('forward_days', 0)} / {summary.get('forward_days_needed', 60)} 日")
    print(f"[live_trade] 可执行干跑委托：{len(tickets)} 笔；被闸门拦截：{blocked_total} 笔")
    print(f"[live_trade] 已写入：{out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())