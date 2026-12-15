#!/usr/bin/env python3
"""AlphaScope 0-Token 盘中买卖监控器（终端实时雷达）。

读取 docs/manifest.json 中的全库 48 只标的买卖锚点，
每 30 秒直连腾讯实时行情接口刷新现价，实时输出：
  - 🟢 今日建议买入 / 触及买区
  - 🔴 今日建议止盈 / 过热防追高
  - 🚨 实时跌破止损位预警
全程 0 Token 消耗。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import requests

ROOT = Path(__file__).resolve().parent


def fetch_qt_prices(codes: List[str]) -> Dict[str, tuple[float, float]]:
    out: Dict[str, tuple[float, float]] = {}
    for i in range(0, len(codes), 25):
        batch = codes[i : i + 25]
        try:
            resp = requests.get("https://qt.gtimg.cn/q=" + ",".join(batch), timeout=6)
            resp.encoding = "gbk"
            for line in resp.text.splitlines():
                if "=" not in line:
                    continue
                k, v = line.split("=", 1)
                code = k.replace("v_", "").strip()
                parts = v.strip().strip('";').split("~")
                if len(parts) > 4:
                    px = float(parts[3] or 0)
                    prev = float(parts[4] or 0)
                    if px > 0:
                        chg = ((px - prev) / prev * 100.0) if prev > 0 else 0.0
                        out[code] = (px, chg)
        except Exception:
            continue
    return out


def run_once(stocks: List[Dict[str, Any]]) -> None:
    codes = [s.get("tencent_code") for s in stocks if s.get("tencent_code")]
    live = fetch_qt_prices(codes)

    buy_list, sell_list, stop_list = [], [], []
    for s in stocks:
        tc = s.get("tencent_code") or ""
        px, chg = live.get(tc, (float(s.get("price") or 0), float(s.get("change_pct") or 0)))
        if px <= 0:
            continue
        sc = float(s.get("overall_score") or 0)
        b20 = float(s.get("bias20_pct") or 0)
        if s.get("ma20"):
            b20 = (px - float(s["ma20"])) / float(s["ma20"]) * 100.0
        rsi = float(s.get("rsi14") or 50)
        j = float(s.get("kdj_j") or 50)
        st_stop = s.get("st_stop") or s.get("stop_loss_price")
        st_tp = s.get("st_tp")
        bh = s.get("buy_high")
        bl = s.get("buy_low")
        good = s.get("rating") in ("强烈推荐", "建议买入", "逢低关注") or sc >= 58

        if st_stop and px <= float(st_stop):
            stop_list.append((s, px, chg, f"跌破止损 {float(st_stop):.2f}"))
        elif s.get("rating") in ("谨慎减持", "回避"):
            sell_list.append((s, px, chg, f"{s.get('rating')}({sc:.1f}分)"))
        elif st_tp and px >= float(st_tp) * 0.992:
            sell_list.append((s, px, chg, f"触及止盈目标 {float(st_tp):.2f}"))
        elif b20 >= 14.0 or rsi >= 74.0 or j >= 100:
            sell_list.append((s, px, chg, f"短线过热(BIAS20 {b20:+.1f}% / RSI {rsi:.0f})"))
        elif good and bh and px <= float(bh) * 1.015:
            in_z = bl and float(bl) * 0.985 <= px <= float(bh) * 1.005
            tag = "已进买区" if in_z else "贴近买区"
            buy_list.append((s, px, chg, f"{tag}({s.get('ideal_buy_zone')}) | {sc:.1f}分"))
        elif good and ("右侧趋势低吸" in str(s.get("st_signal") or "") or (s.get("top_pattern_sig") == "偏多" and b20 < 10)):
            buy_list.append((s, px, chg, f"右侧多头({s.get('top_pattern')}) | {sc:.1f}分"))

    print(f"\n================ AlphaScope 今日买卖监控器 [{datetime.now().strftime('%H:%M:%S')}] ================")
    print(f"[!] 跌破止损预警 ({len(stop_list)} 只):")
    for s, px, chg, msg in stop_list:
        print(f"   - {s['name']}({s['symbol']}) 现价 {px:.2f} ({chg:+.2f}%) -> {msg}")
    print(f"[+] 今日建议买入/低吸 ({len(buy_list)} 只):")
    for s, px, chg, msg in buy_list[:12]:
        print(f"   - {s['name']}({s['symbol']}) 现价 {px:.2f} ({chg:+.2f}%) -> {msg} | 止损 {s.get('st_stop') or s.get('stop_loss_price')}")
    print(f"[-] 今日建议止盈/过热减持 ({len(sell_list)} 只):")
    for s, px, chg, msg in sell_list[:10]:
        print(f"   - {s['name']}({s['symbol']}) 现价 {px:.2f} ({chg:+.2f}%) -> {msg}")


def main() -> int:
    parser = argparse.ArgumentParser(description="AlphaScope 0-Token 盘中买卖监控器")
    parser.add_argument("--interval", type=int, default=30, help="刷新间隔（秒），默认 30，传 0 则只看一次")
    args = parser.parse_args()

    manifest_path = ROOT / "docs" / "manifest.json"
    if not manifest_path.exists():
        print("未找到 docs/manifest.json，请先运行一次 publish_stocks.py。")
        return 1
    stocks = json.loads(manifest_path.read_text(encoding="utf-8")).get("stocks") or []

    while True:
        run_once(stocks)
        if args.interval <= 0:
            break
        time.sleep(args.interval)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(0)
