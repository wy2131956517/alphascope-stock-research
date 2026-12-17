"""公司资料库配置读取与默认值合并。"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = Path(__file__).resolve().parent / "config.json"

DEFAULTS: Dict[str, Any] = {
    "schema_version": 1,
    "universe": {"source": "ths_all_a_share", "include_bj": True},
    "pacing_seconds": 0.015,
    "request": {"attempts": 3, "base_delay_seconds": 0.8, "timeout_seconds": 12},
    "export": {
        "shard_size": 100,
        "export_every_companies": 300,
        "docs_dir": "docs",
        "data_subdir": "data/companies",
    },
    "modules": {},
}


def load_config(path: Path | None = None) -> Dict[str, Any]:
    cfg = copy.deepcopy(DEFAULTS)
    p = Path(path) if path else CONFIG_PATH
    if p.is_file():
        raw = json.loads(p.read_text(encoding="utf-8"))
        for key, value in raw.items():
            if isinstance(value, dict) and isinstance(cfg.get(key), dict):
                cfg[key].update(value)
            else:
                cfg[key] = value
    return cfg