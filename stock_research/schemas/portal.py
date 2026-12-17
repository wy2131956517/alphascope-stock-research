"""门户首页 / 健康检查用的轻量概览契约。

``PortalOverview`` 定义保留在 horizons.py（既有契约未改动），本模块按页拆分
约定提供概览模型的统一导出入口，与 `/api/v1/overview` 及
`docs/data/overview.json` 同源。
"""

from __future__ import annotations

from .horizons import PortalOverview

__all__ = ["PortalOverview"]
