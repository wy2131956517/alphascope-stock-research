"""门户数据仓库：统一封装 manifest.json / backtest/summary.json 的读取与缓存。"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


class PortalRepository:
    """按文件 mtime 缓存的只读 JSON 仓库。

    - 不依赖 Web 框架，可被 API、静态导出器、脚本复用；
    - 读不到文件时返回调用方给定的默认值，不抛出底层 IO 异常；
    - 线程安全，适合 FastAPI 多线程/多请求并发读取。
    """

    def __init__(self, docs_dir: Optional[Path] = None, root_dir: Optional[Path] = None) -> None:
        if docs_dir is not None:
            self.docs_dir = Path(docs_dir)
            self.root_dir = Path(root_dir) if root_dir is not None else self.docs_dir.parent
        else:
            self.root_dir = (
                Path(root_dir) if root_dir is not None else Path(__file__).resolve().parents[2]
            )
            self.docs_dir = self.root_dir / "docs"
        self._lock = threading.RLock()
        self._cache: Dict[Path, Tuple[float, Any]] = {}

    # ------------------------------------------------------------------ 路径
    @property
    def manifest_path(self) -> Path:
        return self.docs_dir / "manifest.json"

    @property
    def backtest_summary_path(self) -> Path:
        return self.root_dir / "backtest" / "summary.json"

    # ------------------------------------------------------------------ 通用
    def _mtime(self, path: Path) -> float:
        try:
            return path.stat().st_mtime
        except OSError:
            return 0.0

    def _load_json(self, path: Path, default: Any = None) -> Any:
        mtime = self._mtime(path)
        if mtime == 0.0:
            return default
        with self._lock:
            hit = self._cache.get(path)
            if hit is not None and hit[0] == mtime:
                return hit[1]
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return default
        with self._lock:
            self._cache[path] = (mtime, data)
        return data

    # ------------------------------------------------------------------ 业务
    def get_manifest(self) -> Dict[str, Any]:
        data = self._load_json(self.manifest_path, {})
        return data if isinstance(data, dict) else {}

    def get_stocks(self) -> List[Dict[str, Any]]:
        stocks = self.get_manifest().get("stocks") or []
        return [s for s in stocks if isinstance(s, dict)]

    def get_backtest_summary(self) -> Optional[Dict[str, Any]]:
        data = self._load_json(self.backtest_summary_path, None)
        return data if isinstance(data, dict) else None

    def version_key(self) -> Tuple[float, float]:
        """数据版本：manifest 或验证文件任一变化即视为需要重算。"""
        return (self._mtime(self.manifest_path), self._mtime(self.backtest_summary_path))