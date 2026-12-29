#!/usr/bin/env python3
"""盘中模拟实盘入口。

用法：
    .\\.venv\\Scripts\\python.exe realtime_paper.py --once
    .\\.venv\\Scripts\\python.exe realtime_paper.py --loop --interval 5
    .\\.venv\\Scripts\\python.exe realtime_paper.py --render-only
    .\\.venv\\Scripts\\python.exe realtime_paper.py --status

--once：抓一次实时行情，执行今日开盘待执行委托、盯市、记录曲线并渲染页面。
--loop：交易时段常驻，每 5 秒刷新行情、每 30 秒采样并更新页面；本地另存实时快照。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from stock_research.strategies.realtime_paper import (  # noqa: E402
    STATE_PATH,
    load_state,
    market_phase,
    now_cn,
    render_and_write,
    run_cycle,
)


def _in_active_window(dt: datetime) -> bool:
    if dt.weekday() >= 5:
        return False
    hm = dt.hour * 100 + dt.minute
    return 915 <= hm <= 1510


def cmd_status(root: Path) -> int:
    state = load_state(root)
    t = state.get("totals") or {}
    print(
        json.dumps(
            {
                "session_date": state.get("session_date"),
                "updated_at": state.get("updated_at"),
                "market_status": state.get("market_status"),
                "equity": t.get("equity"),
                "day_pnl": t.get("day_pnl"),
                "day_ret_pct": t.get("day_ret_pct"),
                "positions": t.get("positions_count"),
                "orders_today": t.get("orders_today"),
                "trades_today": t.get("trades_today"),
                "daily_history": len(state.get("daily_history") or []),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_once(args: argparse.Namespace, root: Path) -> int:
    res = run_cycle(
        root=root,
        sync_remote=args.sync_remote,
        render=True,
        update_manifest=True,
        record_quotes=args.record_quotes,
        quiet=args.quiet,
    )
    if not res.get("ok"):
        print(f"[realtime] 本次更新失败：{res.get('reason')}")
        return 1
    return 0


def cmd_render_only(root: Path) -> int:
    state = load_state(root)
    path = render_and_write(state, root, update_manifest=True)
    print(f"[realtime] 页面已重写：{path.relative_to(root)}")
    return 0


def cmd_loop(args: argparse.Namespace, root: Path) -> int:
    interval = max(2, int(args.interval or 5))
    render_interval = max(10, int(args.render_interval or 30))
    print(
        f"[realtime] 盘中模拟实盘已启动 | 轮询 {interval}s | 页面刷新 {render_interval}s | "
        "交易日 09:15-15:10 自动运行，非交易时段休眠"
    )
    # 启动时先跑一轮，保证页面与状态可用
    first = run_cycle(
        root=root,
        sync_remote=args.sync_remote,
        render=True,
        update_manifest=True,
        record_quotes=args.record_quotes,
        quiet=args.quiet,
    )
    if not first.get("ok"):
        print(f"[realtime] 首轮刷新失败：{first.get('reason')}")
    last_render = time.time()
    last_sync = time.time()
    last_sync_day = now_cn().strftime("%Y-%m-%d")
    last_phase = ""
    consecutive_errors = 0
    while True:
        try:
            now = now_cn()
            phase = market_phase(now)
            if phase != last_phase:
                print(f"[realtime] {now.strftime('%Y-%m-%d %H:%M:%S')} 进入 {phase}")
                last_phase = phase
            if not _in_active_window(now):
                time.sleep(20)
                continue
            now_ts = time.time()
            today_s = now.strftime("%Y-%m-%d")
            day_changed = today_s != last_sync_day
            do_sync = bool(args.sync_remote) and (
                day_changed or now_ts - last_sync >= 300
            )
            res = run_cycle(
                root=root,
                sync_remote=do_sync,
                render=False,
                update_manifest=False,
                record_quotes=args.record_quotes,
                quiet=args.quiet,
            )
            if do_sync:
                last_sync = now_ts
                last_sync_day = today_s
            executed = int(res.get("executed") or 0)
            if now_ts - last_render >= render_interval or executed > 0 or day_changed:
                state = res.get("state") or load_state(root)
                render_and_write(
                    state,
                    root,
                    update_manifest=bool(executed > 0 or day_changed),
                )
                last_render = now_ts
            consecutive_errors = 0
            time.sleep(interval)
        except KeyboardInterrupt:
            print("[realtime] 收到中断信号，退出盘中循环。")
            return 0
        except Exception as exc:
            consecutive_errors += 1
            wait_sec = min(60, interval * (2 ** min(consecutive_errors, 4)))
            print(f"[realtime] 循环异常（第 {consecutive_errors} 次，{wait_sec}s 后重试）：{type(exc).__name__}: {exc}")
            time.sleep(wait_sec)


def main() -> int:
    parser = argparse.ArgumentParser(description="AlphaScope 盘中模拟实盘")
    parser.add_argument("--once", action="store_true", help="跑一次并渲染页面")
    parser.add_argument("--loop", action="store_true", help="交易时段常驻轮询")
    parser.add_argument("--render-only", action="store_true", help="只重写页面，不联网")
    parser.add_argument("--status", action="store_true", help="查看当前状态摘要")
    parser.add_argument("--interval", type=int, default=5, help="--loop 行情轮询秒数，默认 5")
    parser.add_argument("--render-interval", type=int, default=30, help="--loop 页面重写秒数，默认 30")
    parser.add_argument("--sync-remote", action="store_true", help="开盘前尝试读取远端最新 paper_state.json")
    parser.add_argument("--record-quotes", action="store_true", help="把实时快照追加到 .cache/realtime")
    parser.add_argument("--quiet", action="store_true", help="减少循环打印")
    args = parser.parse_args()

    root = ROOT
    if args.status:
        return cmd_status(root)
    if args.render_only:
        return cmd_render_only(root)
    if args.loop:
        return cmd_loop(args, root)
    return cmd_once(args, root)


if __name__ == "__main__":
    raise SystemExit(main())