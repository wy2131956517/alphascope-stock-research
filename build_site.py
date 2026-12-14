#!/usr/bin/env python3
"""一键构建 AlphaScope 静态投研门户站点（生成 docs/ 目录，直接用于 GitHub Pages）。"""

from __future__ import annotations

from stock_research.config import AppConfig
from stock_research.reporting.site_builder import build_static_site


def main() -> int:
    cfg = AppConfig.load()
    index_path = build_static_site(cfg)
    print(f"静态投研门户已生成：{index_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
