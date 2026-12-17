#!/usr/bin/env python
"""生成券商实盘接入准备页 docs/broker.html。"""

from __future__ import annotations

import json
from pathlib import Path

from stock_research.reporting.broker_site import ROOT, render_broker_page

DOCS = ROOT / "docs"


def main() -> int:
    DOCS.mkdir(parents=True, exist_ok=True)
    html = render_broker_page(ROOT)
    out = DOCS / "broker.html"
    out.write_text(html, encoding="utf-8")
    # 在 manifest 中记录准备页摘要（不覆盖其他键）
    try:
        mp = DOCS / "manifest.json"
        manifest = json.loads(mp.read_text(encoding="utf-8")) if mp.exists() else {}
        manifest["broker_entry"] = {
            "status": "preparation_only",
            "live_connected": False,
            "live_orders_enabled": False,
            "page": "docs/broker.html",
        }
        mp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except Exception:
        pass
    print(f"[broker] 已生成 {out}（{len(html)} 字符）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())