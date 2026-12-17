"""AlphaScope 的 Python 后端 API 适配层（FastAPI + Pydantic v2）。

独立启动：
    python -m stock_research.api
    # 或
    uvicorn stock_research.api.app:app --port 8001
"""

from .app import app, create_app

__all__ = ["app", "create_app"]