"""配置加载与环境变量管理模块。"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, Optional

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"
DEFAULT_ENV_PATH = PROJECT_ROOT / ".env"


def _load_dotenv(env_path: Path) -> None:
    """轻量加载 .env 文件（不依赖 python-dotenv）。"""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and value and key not in os.environ:
            os.environ[key] = value


class AppConfig:
    """统一管理 YAML 配置与可选外部 API 密钥。"""

    def __init__(self, data: Dict[str, Any], root_dir: Path = PROJECT_ROOT) -> None:
        self.raw: Dict[str, Any] = data
        self.root_dir: Path = root_dir

    @classmethod
    def load(cls, config_path: Optional[Path] = None) -> "AppConfig":
        _load_dotenv(DEFAULT_ENV_PATH)
        path = Path(config_path) if config_path else DEFAULT_CONFIG_PATH
        if path.exists():
            with path.open("r", encoding="utf-8") as fh:
                data = yaml.safe_load(fh) or {}
        else:
            data = {}
        return cls(data=data, root_dir=path.parent if path.exists() else PROJECT_ROOT)

    def get(self, dotted_key: str, default: Any = None) -> Any:
        node: Any = self.raw
        for part in dotted_key.split("."):
            if isinstance(node, dict) and part in node:
                node = node[part]
            else:
                return default
        return node

    @property
    def output_dir(self) -> Path:
        p = self.root_dir / str(self.get("app.output_dir", "reports"))
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def cache_dir(self) -> Path:
        p = self.root_dir / str(self.get("app.cache_dir", ".cache"))
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def cache_ttl_seconds(self) -> int:
        return int(self.get("app.cache_ttl_minutes", 30)) * 60

    @property
    def timeout(self) -> int:
        return int(self.get("providers.timeout_seconds", 12))

    # --- 可选外部扩展密钥 ---
    @property
    def tushare_token(self) -> str:
        return os.environ.get("TUSHARE_TOKEN", "").strip()

    @property
    def finnhub_api_key(self) -> str:
        return os.environ.get("FINNHUB_API_KEY", "").strip()

    @property
    def alphavantage_api_key(self) -> str:
        return os.environ.get("ALPHAVANTAGE_API_KEY", "").strip()

    @property
    def llm_api_key(self) -> str:
        return os.environ.get("LLM_API_KEY", "").strip()

    @property
    def llm_base_url(self) -> str:
        return os.environ.get("LLM_BASE_URL", "https://api.deepseek.com/v1").strip().rstrip("/")

    @property
    def llm_model(self) -> str:
        return os.environ.get("LLM_MODEL", "deepseek-chat").strip()
