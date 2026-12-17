#!/usr/bin/env python3
"""刷新同花顺免费数据页面（docs/ths_data.html）。

数据来自 GitHub 公开项目 panghu11033/thsdk 的只读查询与临时账号：
- 自选池个股最新券商研报（标题、机构、分析师、评级、摘要、原文链接）
- 同花顺 7×24 快讯
- 问财示例条件选股

运行：
    .venv\\Scripts\\python.exe refresh_ths_free.py
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List
from zoneinfo import ZoneInfo

from stock_research.providers import ths_free
from stock_research.reporting.ths_free_site import render_ths_page

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "stock_research" / "data"
STATE_PATH = DATA_DIR / "realtime_paper_state.json"
SNAPSHOT_PATH = DATA_DIR / "ths_free_snapshot.json"
DOCS_PATH = ROOT / "docs" / "ths_data.html"
CN_TZ = ZoneInfo("Asia/Shanghai")


def _load_json(path: Path) -> Dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _watchlist() -> List[Dict[str, str]]:
    state = _load_json(STATE_PATH)
    quotes = state.get("quotes") or {}
    out: List[Dict[str, str]] = []
    seen = set()
    for tc, q in quotes.items():
        if not isinstance(q, dict):
            continue
        code = str(q.get("code") or tc).strip()
        code = ths_free.to_plain_code(code) if len(code) == 6 else ths_free.to_plain_code(tc)
        if len(code) != 6 or code in seen:
            continue
        seen.add(code)
        out.append({"code": code, "name": str(q.get("name") or code).strip()})
    out.sort(key=lambda x: x["code"])
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="刷新同花顺免费研报/快讯/问财页面")
    parser.add_argument("--reports", type=int, default=6, help="每只股票取最新研报数量（默认 6）")
    parser.add_argument("--news", type=int, default=40, help="快讯数量（默认 40）")
    parser.add_argument("--wencai-query", action="append", default=None, help="问财查询，可重复传入；默认为 市盈率小于20")
    args = parser.parse_args()

    watchlist = _watchlist()
    if not watchlist:
        print("未找到自选池股票，无法刷新同花顺数据。")
        return 1
    print(f"自选池 {len(watchlist)} 只，开始登录同花顺免费只读会话…", flush=True)
    if not ths_free.ensure_auth(force=True):
        print("同花顺免费会话登录失败（可能是临时账号限流或库未安装）。")
        return 1

    reports: List[Dict[str, Any]] = []
    stocks: List[Dict[str, Any]] = []
    ok_stocks = 0
    for i, s in enumerate(watchlist, 1):
        code, name = s["code"], s["name"]
        items = ths_free.fetch_research_reports(code, limit=args.reports)
        if items:
            ok_stocks += 1
        for item in items:
            reports.append({"code": code, "name": name, **item})
        stocks.append({"code": code, "name": name, "report_count": len(items)})
        if i % 20 == 0 or i == len(watchlist):
            print(f"  研报进度 {i}/{len(watchlist)}，累计 {len(reports)} 篇", flush=True)
        time.sleep(0.02)

    news = ths_free.fetch_news(limit=args.news)
    queries = args.wencai_query or ["市盈率小于20"]
    wencai: List[Dict[str, Any]] = []
    for query in queries:
        result = ths_free.fetch_wencai(query, limit=15)
        rows = result.get("rows") or []
        if rows:
            quotes = ths_free.fetch_quotes([r.get("code") or "" for r in rows])
            for row in rows:
                q = quotes.get(str(row.get("code") or "")) or {}
                row["name"] = q.get("name") or ""
                row["price"] = q.get("price") or 0
                row["pct"] = q.get("pct") or 0
        wencai.append(result)
        print(f"  问财「{query}」返回 {len(rows)} 条", flush=True)

    old = _load_json(SNAPSHOT_PATH)
    if not reports and (old.get("reports") or []):
        print("本次未获取到研报，保留旧快照，不覆盖页面。")
        return 2

    now = datetime.now(CN_TZ)
    snapshot = {
        "generated_at": now.strftime("%Y-%m-%d %H:%M:%S"),
        "updated_at": now.strftime("%Y-%m-%d %H:%M:%S"),
        "source": "GitHub 公开项目 panghu11033/thsdk（免费只读查询与临时账号）",
        "source_note": "非同花顺官方付费接口；可能限频或失效，仅用于研究参考。",
        "stocks": stocks,
        "reports": reports,
        "news": news,
        "wencai": wencai,
    }
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SNAPSHOT_PATH.write_text(json.dumps(snapshot, ensure_ascii=False, indent=1), encoding="utf-8")
    from stock_research.web.export_tools import build_ths_payload, write_tool_json

    DOCS_JSON = write_tool_json(ROOT / "docs", "ths-data", build_ths_payload(snapshot))
    print(f"已生成 {DOCS_JSON}：覆盖 {len(watchlist)} 只（有研报 {ok_stocks} 只），研报 {len(reports)} 篇，快讯 {len(news)} 条。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())