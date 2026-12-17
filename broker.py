#!/usr/bin/env python
"""更新券商实盘接入准备页的 manifest 摘要（页面已迁移为 Nuxt /broker，不再生成旧 HTML）。"""

from __future__ import annotations

import json

from stock_research.reporting.broker_site import ROOT

DOCS = ROOT / "docs"


def main() -> int:
    DOCS.mkdir(parents=True, exist_ok=True)
    try:
        mp = DOCS / "manifest.json"
        manifest = json.loads(mp.read_text(encoding="utf-8")) if mp.exists() else {}
        manifest["broker_entry"] = {
            "status": "preparation_only",
            "live_connected": False,
            "live_orders_enabled": False,
            "page": "broker",
        }
        mp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except Exception:
        pass
    print("[broker] 已更新 manifest 摘要（页面由 Nuxt /broker 提供）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())