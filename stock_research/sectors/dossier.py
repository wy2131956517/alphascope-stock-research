"""板块研究档案加载器：读取 sectors/sector_dossiers.yaml（纯数据，不写死代码）。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

import yaml

from ..config import AppConfig

_CACHE: Dict[str, Dict[str, Any]] = {}


def _dossier_path(cfg: AppConfig) -> Path:
    return cfg.root_dir / "sectors" / "sector_dossiers.yaml"


def load_all_dossiers(cfg: AppConfig, use_cache: bool = True) -> Dict[str, Dict[str, Any]]:
    """加载全部板块档案；文件缺失或格式异常时返回空字典，不阻断整站构建。"""
    path = _dossier_path(cfg)
    cache_key = str(path)
    if use_cache and cache_key in _CACHE:
        return _CACHE[cache_key]
    data: Dict[str, Any] = {}
    if path.exists():
        try:
            raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            if isinstance(raw, dict):
                data = {str(k): (v or {}) for k, v in raw.items() if isinstance(v, dict)}
        except Exception:
            data = {}
    _CACHE[cache_key] = data
    return data


def load_dossier(cfg: AppConfig, sector_id: str) -> Dict[str, Any]:
    """取单个板块档案，缺失时返回空字典（页面自动降级为只有数据、没有研究框架）。"""
    return load_all_dossiers(cfg).get(sector_id, {})


def collect_driver_symbols(dossiers: Dict[str, Dict[str, Any]]) -> list:
    """汇总所有板块档案里声明的行情代码，供一次性批量抓取。"""
    symbols: list = []
    seen = set()
    for dossier in dossiers.values():
        for drv in dossier.get("drivers") or []:
            sina = str((drv or {}).get("sina") or "").strip()
            if sina and sina not in seen:
                seen.add(sina)
                symbols.append(sina)
    return symbols