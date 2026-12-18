#!/usr/bin/env python3
"""用腾讯免费快照补全 TradingAgents-CN 的估值字段。

适用场景：
- BaoStock 返回“黑名单用户”；
- 未配置 TUSHARE_TOKEN；
- 东方财富 push2 接口在当前网络下断连。

腾讯批量快照提供最新价、换手率、PE(TTM)、PB、流通市值和总市值。
本脚本只更新本机 TradingAgents-CN MongoDB 的 stock_basic_info 集合，
不连接券商、不下单，也不伪造历史交易日估值。

必须使用带 pymongo/requests 的 TradingAgents-CN 虚拟环境运行：
  .cache\\ai_tools\\TradingAgents-CN\\.venv\\Scripts\\python.exe scripts\\sync_tacn_tencent_valuation.py
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import requests
from pymongo import MongoClient, UpdateOne
from urllib.parse import quote_plus


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ENV = ROOT / ".cache" / "ai_tools" / "TradingAgents-CN" / ".env"
SNAPSHOT_RE = re.compile(r'v_([a-z]{2}\d+)="([^"]*)"')


def load_env(path: Path) -> None:
    """读取本机 .env，但不覆盖已经存在的环境变量。"""
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def to_float(value: Any) -> float | None:
    try:
        if value in (None, "", "-"):
            return None
        number = float(value)
        return number if number == number else None
    except (TypeError, ValueError):
        return None


def tencent_symbol(code: str) -> str | None:
    code = str(code).zfill(6)
    if code.startswith(("60", "68", "90", "11", "50", "51", "52", "56", "58")):
        return f"sh{code}"
    if code.startswith(("00", "30", "20", "12", "15", "16", "18")):
        return f"sz{code}"
    if code.startswith(("4", "8", "92")):
        return f"bj{code}"
    return None


def build_mongo_uri() -> str:
    uri = os.getenv("MONGODB_CONNECTION_STRING", "").strip()
    if uri:
        return uri

    host = os.getenv("MONGODB_HOST", "127.0.0.1")
    port = os.getenv("MONGODB_PORT", "27017")
    database = os.getenv("MONGODB_DATABASE", "tradingagents")
    username = os.getenv("MONGODB_USERNAME", "")
    password = os.getenv("MONGODB_PASSWORD", "")
    auth_source = os.getenv("MONGODB_AUTH_SOURCE", "admin")

    if username:
        user = quote_plus(username)
        pwd = quote_plus(password)
        return (
            f"mongodb://{user}:{pwd}@{host}:{port}/{database}"
            f"?authSource={auth_source}"
        )
    return f"mongodb://{host}:{port}/{database}"


def fetch_tencent_batch(codes: list[str], timeout: int = 12) -> dict[str, dict[str, float]]:
    symbols = [symbol for code in codes if (symbol := tencent_symbol(code))]
    if not symbols:
        return {}

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Connection": "close",
        "Referer": "https://gu.qq.com/",
    }
    response = requests.get(
        "https://qt.gtimg.cn/q=" + ",".join(symbols),
        headers=headers,
        timeout=timeout,
    )
    response.raise_for_status()
    response.encoding = "gbk"

    result: dict[str, dict[str, float]] = {}
    for match in SNAPSHOT_RE.finditer(response.text):
        payload = match.group(2)
        parts = payload.split("~")
        if len(parts) < 47:
            continue

        code = str(parts[2] or "").zfill(6)
        total_mv_yi = to_float(parts[45]) if len(parts) > 45 else None
        circ_mv_yi = to_float(parts[44]) if len(parts) > 44 else None
        price = to_float(parts[3])

        # 停牌或异常响应可能没有价格和市值；市值有效即可用于估值库补全。
        if not code or (price is None and total_mv_yi is None):
            continue

        metrics: dict[str, float] = {}
        if total_mv_yi and total_mv_yi > 0:
            metrics["total_mv"] = total_mv_yi
        if circ_mv_yi and circ_mv_yi > 0:
            metrics["circ_mv"] = circ_mv_yi

        turnover = to_float(parts[38]) if len(parts) > 38 else None
        if turnover is not None and turnover >= 0:
            metrics["turnover_rate"] = turnover

        pe_ttm = to_float(parts[39]) if len(parts) > 39 else None
        if pe_ttm is not None and pe_ttm > 0:
            # 腾讯字段为 PE(TTM)；同时写 pe 以兼容只读取 pe 的旧页面/筛选器。
            metrics["pe_ttm"] = pe_ttm
            metrics["pe"] = pe_ttm

        pb = to_float(parts[46]) if len(parts) > 46 else None
        if pb is not None and pb > 0:
            metrics["pb"] = pb
            metrics["pb_mrq"] = pb

        if metrics:
            result[code] = metrics

    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="腾讯快照补全 TACN 估值数据")
    parser.add_argument("--env-file", type=Path, default=DEFAULT_ENV, help="TradingAgents-CN .env 路径")
    parser.add_argument("--batch-size", type=int, default=80, help="每批请求股票数")
    parser.add_argument("--sleep", type=float, default=0.15, help="批次间隔秒数")
    parser.add_argument("--limit", type=int, default=0, help="只处理前 N 只（调试用，0 表示全量）")
    parser.add_argument("--dry-run", action="store_true", help="只抓取和统计，不写 MongoDB")
    args = parser.parse_args()

    load_env(args.env_file)
    database_name = os.getenv("MONGODB_DATABASE", "tradingagents")

    client = MongoClient(build_mongo_uri(), serverSelectionTimeoutMS=5000)
    db = client[database_name]
    collection = db["stock_basic_info"]

    codes = sorted({
        str(code).zfill(6)
        for code in collection.distinct("code")
        if code and re.fullmatch(r"\d{6}", str(code).zfill(6))
    })
    if args.limit > 0:
        codes = codes[: args.limit]

    if not codes:
        print("未从 stock_basic_info 读取到股票代码；请先完成一次股票基础信息同步。")
        return 1

    print(f"待刷新股票：{len(codes)} 只；批次大小：{args.batch_size}")
    now = datetime.now()
    matched_docs = 0
    modified_docs = 0
    fetched = 0
    failed_batches = 0

    for start in range(0, len(codes), args.batch_size):
        batch = codes[start:start + args.batch_size]
        try:
            quotes = fetch_tencent_batch(batch)
        except Exception as exc:  # 单批失败不影响其他批次
            failed_batches += 1
            print(f"批次 {start // args.batch_size + 1} 抓取失败：{type(exc).__name__}: {exc}")
            continue

        fetched += len(quotes)
        if args.dry_run:
            if start == 0 and quotes:
                sample_code, sample = next(iter(quotes.items()))
                print("样例：", sample_code, sample)
        else:
            operations = []
            for code, metrics in quotes.items():
                update = {
                    "$set": {
                        **metrics,
                        "valuation_source": "tencent_snapshot",
                        "valuation_updated_at": now,
                    }
                }
                operations.append(UpdateOne({"code": code}, update, upsert=False))

            if operations:
                result = collection.bulk_write(operations, ordered=False)
                matched_docs += result.matched_count
                modified_docs += result.modified_count

        done = min(start + args.batch_size, len(codes))
        if done % (args.batch_size * 10) == 0 or done == len(codes):
            print(f"进度 {done}/{len(codes)}，有效快照 {fetched}，匹配文档 {matched_docs}")
        time.sleep(args.sleep)

    print("完成：")
    print(f"- 腾讯有效估值快照：{fetched}")
    if args.dry_run:
        print("- MongoDB：dry-run 未写入")
    else:
        print(f"- MongoDB 匹配文档：{matched_docs}，实际修改：{modified_docs}")
    print(f"- 失败批次：{failed_batches}")
    if fetched < len(codes) * 0.8:
        print("警告：有效返回比例偏低，可能是腾讯限流、代码前缀变化或非交易时间字段缺失；请稍后重试。")
    return 0 if failed_batches == 0 and fetched > 0 else 2


if __name__ == "__main__":
    sys.exit(main())
