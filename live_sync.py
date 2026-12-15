#!/usr/bin/env python3
"""AlphaScope 盘中 0-Token 定时自动同步守护脚本。

配合网页端 15 秒实时行情自动刷新：
- 网页端负责秒级刷新：最新价、涨跌幅、实时 PE、实时估值空间、实时 BIAS20；
- 本脚本负责按间隔（默认 10 分钟）在交易时段内全量重算 K 线形态 / MACD / KDJ / 板块轮动 / 主力资金并推送上线。
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _is_trading_window(now: datetime) -> bool:
    if now.weekday() >= 5:
        return False
    hm = now.hour * 100 + now.minute
    # 覆盖 A/港股盘中 (09:25~12:05, 13:00~16:10) 及收盘后一次同步
    return (925 <= hm <= 1205) or (1300 <= hm <= 1610)


def main() -> int:
    parser = argparse.ArgumentParser(description="AlphaScope 盘中 0-Token 定时自动同步")
    parser.add_argument("--interval", type=int, default=10, help="同步间隔（分钟），默认 10")
    parser.add_argument("--limit", type=int, default=30, help="同花顺自选股前 N 只，默认 30")
    parser.add_argument("--force-always", action="store_true", help="忽略交易时段限制，持续按间隔循环同步")
    args = parser.parse_args()

    print(f"[AlphaScope 盘中同步] 已启动 | 间隔={args.interval}分钟 | 标的=前{args.limit}只 | 0 Token 消耗")
    print("按 Ctrl+C 可随时停止。\n")

    while True:
        now = datetime.now()
        if args.force_always or _is_trading_window(now):
            print(f"[{now.strftime('%H:%M:%S')}] 开始执行 0-Token 全维度指标同步与上线...")
            cmd = [
                sys.executable,
                "-u",
                str(ROOT / "publish_stocks.py"),
                "--ths-auto",
                "--limit",
                str(args.limit),
                "--workers",
                "4",
                "--no-cache",
                "--push",
            ]
            subprocess.run(cmd, cwd=ROOT, check=False)
        else:
            print(f"[{now.strftime('%H:%M:%S')}] 当前非 A/港股交易时段，休眠等待开盘（网页端仍保持 15s 实时报价）。")

        time.sleep(max(1, args.interval) * 60)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\n[AlphaScope 盘中同步] 已手动停止。")
        raise SystemExit(0)
