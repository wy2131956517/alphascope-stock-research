"""可插拔数据模块注册表。

新增一个公司信息字段模块只需要：
1. 在 company_data/modules/ 下新建 .py 文件；
2. 继承 CompanyDataModule 或 BatchModule，并用 @register_module 装饰；
3. 在 config.json 的 modules 中设置 enabled / ttl_hours / params。

脚本每次运行会自动发现新文件，不需要修改 pipeline 或前端。
"""

from __future__ import annotations

import importlib
import pkgutil
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Type


@dataclass
class ModuleSpec:
    name: str
    cls: Type[Any]
    version: int
    ttl_hours: float
    scope: str
    description: str
    enabled: bool
    params: Dict[str, Any]


_REGISTRY: Dict[str, Type[Any]] = {}


def register_module(cls: Type[Any]) -> Type[Any]:
    name = str(getattr(cls, "name", "") or "").strip()
    if not name:
        raise ValueError("模块缺少 name 属性")
    if name in _REGISTRY and _REGISTRY[name] is not cls:
        raise ValueError(f"重复注册模块：{name}")
    _REGISTRY[name] = cls
    return cls


class CompanyDataModule:
    """单公司数据模块基类。fetch 返回可 JSON 序列化的字典或列表。"""

    name = "base"
    version = 1
    ttl_hours = 24.0
    scope = "company"
    description = ""

    def __init__(self, params: Dict[str, Any] | None = None):
        self.params = dict(params or {})

    def fetch(self, code: str, ths_code: str) -> Any:  # pragma: no cover - 子类实现
        raise NotImplementedError

    def validate(self, data: Any) -> List[str]:
        """返回问题列表；空列表表示通过。子类可扩展。"""
        return []


class BatchModule(CompanyDataModule):
    """一次抓取返回 {code: data} 的全市场批量模块。"""

    scope = "batch"

    def fetch_all(self) -> Dict[str, Any]:  # pragma: no cover - 子类实现
        raise NotImplementedError


def discover_modules(module_names: Iterable[str] | None = None) -> Dict[str, Type[Any]]:
    """自动导入 company_data.modules 下全部模块文件。"""
    from . import modules as modules_pkg

    for info in pkgutil.iter_modules(modules_pkg.__path__):
        if info.name.startswith("_"):
            continue
        importlib.import_module(f"{modules_pkg.__name__}.{info.name}")
    if module_names:
        wanted = set(module_names)
        return {k: v for k, v in _REGISTRY.items() if k in wanted}
    return dict(_REGISTRY)


def get_module_specs(config: Dict[str, Any]) -> Dict[str, ModuleSpec]:
    """结合 config.json 生成已配置模块清单。"""
    discovered = discover_modules()
    cfg_modules = config.get("modules") or {}
    specs: Dict[str, ModuleSpec] = {}
    for name, cls in discovered.items():
        cfg = cfg_modules.get(name) or {}
        enabled = bool(cfg.get("enabled", True))
        specs[name] = ModuleSpec(
            name=name,
            cls=cls,
            version=int(cfg.get("version") or getattr(cls, "version", 1)),
            ttl_hours=float(cfg.get("ttl_hours") if cfg.get("ttl_hours") is not None else getattr(cls, "ttl_hours", 24)),
            scope=str(getattr(cls, "scope", "company")),
            description=str(getattr(cls, "description", "")),
            enabled=enabled,
            params=dict(cfg.get("params") or {}),
        )
    return specs