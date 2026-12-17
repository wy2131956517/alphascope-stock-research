"""独立启动 Python 后端 API：python -m stock_research.api [--port 8001]"""

from __future__ import annotations

import argparse

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(description="AlphaScope Python API")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8001)
    args = parser.parse_args()
    print(f"AlphaScope API 文档：http://{args.host}:{args.port}/api/docs")
    uvicorn.run("stock_research.api.app:app", host=args.host, port=args.port)


if __name__ == "__main__":
    main()