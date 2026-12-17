#!/usr/bin/env python3
"""量化模拟盘每日更新脚本。

用法：
    .\\.venv\\Scripts\\python.exe refresh_paper.py --refresh
    .\\.venv\\Scripts\\python.exe refresh_paper.py --refresh --no-refresh-lhb   # 龙虎榜信号不联网
    .\\.venv\\Scripts\\python.exe refresh_paper.py --no-refresh --force         # 只用本地缓存重写页面

流程：
1. 增量更新龙虎榜精英信号（stock_research/data/lhb_elite_signals.json）；
2. 抓取 A 股池 + 龙虎榜信号扩展标的 + 沪深300ETF 前复权日线到 .cache/paper/kline.pkl；
3. 重算全部策略（历史可回测 + 仅前向）前向模拟盘账户，写 paper_state.json 与 paper_snapshot.json；
4. 渲染 docs/paper.html，注入全市场搜索浮层；
5. 更新 docs/manifest.json 里的 paper_trading 摘要。

如果当天没有新的交易日数据（周末/节假日/盘后还没出数据）且策略数量/内容未变，默认不重写页面，避免产生无意义提交。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

from stock_research.reporting.paper_site import render_paper_page
from stock_research.reporting.search_overlay import apply_search_overlay
from stock_research.strategies.lhb_paper import sync_lhb_signals
from stock_research.strategies.paper_trading import (
    SNAPSHOT_PATH,
    build_paper_report,
    paper_manifest_summary,
    write_paper_snapshot,
)


def _load_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def main() -> int:
    parser = argparse.ArgumentParser(description="AlphaScope 量化模拟盘每日更新")
    parser.add_argument("--refresh", action="store_true", default=True, help="重新抓取全池日线（默认开启）")
    parser.add_argument("--no-refresh", dest="refresh", action="store_false", help="只用本地行情缓存，不联网")
    parser.add_argument("--refresh-lhb", dest="refresh_lhb", action="store_true", default=True, help="增量更新龙虎榜精英信号（默认开启）")
    parser.add_argument("--no-refresh-lhb", dest="refresh_lhb", action="store_false", help="不更新龙虎榜信号，只用已有 JSON")
    parser.add_argument("--force", action="store_true", help="即使没有新交易日数据也强制重写页面/快照")
    args = parser.parse_args()

    root = ROOT
    snap_path = root / SNAPSHOT_PATH
    old_snap = _load_json(snap_path, {}) or {}
    old_asof = old_snap.get("asof")

    if args.refresh and args.refresh_lhb:
        try:
            lhb_doc = sync_lhb_signals(root, refresh_lhb=True)
            print(f"[paper] 龙虎榜精英信号已更新：asof={lhb_doc.get('asof')}，信号日 {len(lhb_doc.get('days') or {})} 天")
        except Exception as exc:
            print(f"[paper] 龙虎榜信号更新失败，沿用已有信号：{type(exc).__name__}: {exc}")

    rep = build_paper_report(root, refresh=args.refresh)
    if not rep.get("ok"):
        print("[paper] 更新失败：", rep.get("reason"))
        return 1
    if rep.get("degraded"):
        print("[paper] 当前为降级快照：", rep.get("degraded_reason"))
        return 1

    new_asof = rep.get("asof")
    old_count = len(old_snap.get("strategies") or [])
    new_count = len(rep.get("strategies") or [])
    if not args.force and old_asof and new_asof <= str(old_asof) and old_count == new_count:
        print(f"[paper] 没有新交易日数据（最新 {new_asof}，已有快照 {old_asof}），跳过重写。")
        return 0
    if old_count and old_count != new_count:
        print(f"[paper] 策略数量变化：{old_count} → {new_count}，强制重写页面与快照（新策略从 {new_asof} 收盘起步）")

    write_paper_snapshot(rep, root)
    docs = root / "docs"
    page = render_paper_page(rep)
    (docs / "paper.html").write_text(page, encoding="utf-8")
    if isinstance(rep.get("forward_ledger"), dict):
        (docs / "forward_ledger.json").write_text(
            json.dumps(rep.get("forward_ledger"), ensure_ascii=False, indent=2), encoding="utf-8"
        )

    manifest_path = docs / "manifest.json"
    manifest = _load_json(manifest_path, {}) or {}
    manifest["paper_trading"] = paper_manifest_summary(rep)
    if manifest:
        # 保持与 site_builder 相同的 JSON 排版
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    apply_search_overlay(docs, manifest.get("stocks") or [])
    try:
        from stock_research.reporting.quant_center_site import write_quant_center

        write_quant_center(root, inject_search=True, update_manifest=True)
    except Exception:
        pass

    print(f"[paper] 已更新：asof={new_asof}，页面 {len(page)} 字符，快照已写入 {snap_path.relative_to(root)}")
    live = rep.get("live_summary") or {}
    print(f"[paper] 模拟盘总权益 {live.get('equity')} 元（累计 {live.get('total_ret')}%），待执行 {live.get('pending_orders')} 单")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())