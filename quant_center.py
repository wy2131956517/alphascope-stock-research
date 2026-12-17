#!/usr/bin/env python
"""生成量化模拟中心独立页面 docs/quant_center.html。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from stock_research.reporting.quant_center_site import ROOT as PROJECT_ROOT, write_quant_center


def main() -> int:
    out = write_quant_center(PROJECT_ROOT, inject_search=True, update_manifest=True)
    print(f"[quant-center] 已生成 {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())