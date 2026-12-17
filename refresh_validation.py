#!/usr/bin/env python3
"""策略验证与实盘闸门页面构建脚本。

用法：
    .\\.venv\\Scripts\\python.exe refresh_validation.py --live-only   # 不重跑历史，仅刷新前向日数/资金阶梯
    .\\.venv\\Scripts\\python.exe refresh_validation.py --full       # 使用长历史缓存重跑全量验证（约 3-4 分钟；有本地缓存时约 30 秒）
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent

from stock_research.reporting.search_overlay import build_pool_search, render_search_overlay, write_search_data_asset
from stock_research.reporting.validation_site import render_validation_page
from stock_research.strategies.validation import (
    build_validation_snapshot,
    refresh_live_only,
    save_validation_snapshot,
)


def _load_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _manifest_summary(snap: dict) -> dict:
    sm = snap.get("summary") or {}
    ladder = snap.get("funding_ladder") or {}
    return {
        "ok": bool(snap.get("ok")),
        "asof": snap.get("asof"),
        "generated_at": snap.get("generated_at"),
        "summary": sm,
        "current_stage": ladder.get("current_stage"),
        "current_stage_name": ladder.get("current_stage_name"),
        "current_capital": ladder.get("current_capital"),
        "target_capital": ladder.get("target_capital"),
        "shortlist": [{"id": x.get("id"), "name": x.get("name"), "score": x.get("score")} for x in (snap.get("shortlist") or [])],
        "benchmark": {"code": (snap.get("benchmark") or {}).get("code"), "name": (snap.get("benchmark") or {}).get("name"), "stats": (snap.get("benchmark") or {}).get("stats")},
        "future_leak": {
            "ok": bool((snap.get("future_leak_audit") or {}).get("ok")),
            "total_checks": (snap.get("future_leak_audit") or {}).get("total_checks"),
            "failed_checks": (snap.get("future_leak_audit") or {}).get("failed_checks"),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="AlphaScope 策略验证页生成")
    parser.add_argument("--full", action="store_true", help="重跑完整验证（需要 .cache/paper/kline_long.pkl）")
    parser.add_argument("--live-only", action="store_true", help="只刷新前向日数与资金阶梯")
    args = parser.parse_args()

    root = ROOT
    snap_path = root / "stock_research" / "data" / "validation_snapshot.json"
    if args.full:
        snap = build_validation_snapshot(root, force=True)
        save_validation_snapshot(snap, root)
    elif snap_path.exists():
        snap = refresh_live_only(root)
    else:
        snap = build_validation_snapshot(root, force=True)
        save_validation_snapshot(snap, root)

    leak = snap.get("future_leak_audit") or {}
    if leak and not leak.get("ok"):
        print("[validation] 未来数据检查未通过，已阻止生成/上线页面：")
        for f in leak.get("failed_strategies") or []:
            print(f"  - {f.get('cutoff')} {f.get('id')} {f.get('name')} 差异字段={f.get('fields')}")
        for c in leak.get("cutoffs") or []:
            for d in c.get("diffs") or []:
                print(f"    {c.get('cutoff')} {d.get('name')}: {d.get('detail')}")
        return 2

    if leak:
        (root / "stock_research" / "data" / "future_leak_audit.json").write_text(
            json.dumps(leak, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (root / "docs" / "future_leak_audit.json").write_text(
            json.dumps(leak, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    page = render_validation_page(snap)
    docs = root / "docs"
    manifest = _load_json(docs / "manifest.json", {}) or {}
    stocks = manifest.get("stocks") or []
    if "<!--AS_SEARCH-->" in page:
        pool = build_pool_search(stocks)
        write_search_data_asset(docs, pool)
        page = page.replace("<!--AS_SEARCH-->", render_search_overlay(pool, ""), 1)
    (docs / "validation.html").write_text(page, encoding="utf-8")

    manifest["validation"] = _manifest_summary(snap)
    if manifest:
        (docs / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        from stock_research.reporting.quant_center_site import write_quant_center

        write_quant_center(root, inject_search=True, update_manifest=True)
    except Exception:
        pass

    sm = snap.get("summary") or {}
    print(
        f"[validation] 页面已生成 docs/validation.html：{len(page)} 字符；"
        f"通过 {sm.get('pass', 0)} / 弱观察 {sm.get('weak_watch', 0)} / 淘汰 {sm.get('drop', 0)} / 不可验证 {sm.get('untestable', 0)}；"
        f"前向 {sm.get('forward_days', 0)} 日；当前资金 {((snap.get('funding_ladder') or {}).get('current_capital', 0))} 元"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())