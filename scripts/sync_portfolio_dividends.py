# -*- coding: utf-8 -*-
"""把本地分红除权日历注入组合回测静态数据（docs 与 frontend/public 两处同步）。

数据来源：stock_research/data/dividend_history.json（东方财富分红送配抓取结果，含除权除息日与每股派现）
用法：.venv\\Scripts\\python.exe scripts\\sync_portfolio_dividends.py
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MIN_DATE = "2015-01-01"


def build_items(symbols: list[str], stocks: dict) -> dict[str, list[list]]:
    items: dict[str, list[list]] = {}
    for sym in symbols:
        rows: list[list] = []
        for it in (stocks.get(sym) or {}).get("items", []):
            ex = str(it.get("ex") or "").strip()
            if not DATE_RE.match(ex) or ex < MIN_DATE:
                continue
            try:
                dps = round(float(it.get("dps") or 0), 4)
            except (TypeError, ValueError):
                continue
            rows.append([ex, dps])
        if rows:
            rows.sort(key=lambda r: r[0])
            items[sym] = rows
    return items


def main() -> int:
    dh_path = ROOT / "stock_research" / "data" / "dividend_history.json"
    if not dh_path.exists():
        raise SystemExit(f"缺少分红历史数据：{dh_path}")
    dh = json.loads(dh_path.read_text(encoding="utf-8"))
    stocks = dh.get("stocks") or {}

    targets = [
        ROOT / "docs" / "data" / "portfolio-lab.json",
        ROOT / "frontend" / "public" / "data" / "portfolio-lab.json",
    ]
    for path in targets:
        if not path.exists():
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        symbols = [u["symbol"] for u in payload.get("universe", [])]
        items = build_items(symbols, stocks)
        payload["dividends"] = {
            "updatedAt": str(dh.get("updated_at") or ""),
            "source": "东方财富分红送配（stock_research/data/dividend_history.json）",
            "items": items,
        }
        payload["generatedAt"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        events = sum(len(v) for v in items.values())
        print(f"updated {path.relative_to(ROOT)} | symbols={len(items)} events={events} | size={path.stat().st_size}")

    # 同步到部署目录 docs/data 之外，若 frontend 静态数据目录有历史分片也无需改动
    return 0


if __name__ == "__main__":
    raise SystemExit(main())