"""全市场公司资料库：可插拔模块、增量同步、静态分片导出。"""

from __future__ import annotations

from .config import load_config
from .registry import discover_modules, get_module_specs

__all__ = ["load_config", "discover_modules", "get_module_specs"]