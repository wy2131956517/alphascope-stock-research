#!/usr/bin/env python
"""更新券商实盘接入准备页的 manifest 摘要（页面已迁移为 Nuxt /broker，不再生成旧 HTML）。"""

from __future__ import annotations

import json
from pathlib import Path

from stock_research.utils.fs import atomic_write_json

ROOT = Path(__file__).resolve().parent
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
        atomic_write_json(mp, manifest, indent=2)
    except Exception:
        pass
    print("[broker] 已更新 manifest 摘要（页面由 Nuxt /broker 提供）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())