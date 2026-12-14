#!/usr/bin/env python3
r"""多格式自选股一键导入器（支持通达信 .blk/.ebk、同花顺/东财导出 .txt/.csv、自由文本）。

用法示例:
    python import_watchlist.py C:\new_tdx\T0002\blocknew\ZXG.blk
    python import_watchlist.py my_stocks.txt --name my_watchlist
    python import_watchlist.py --text "中国海油 宁德时代 腾讯 AAPL" --run
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path
from typing import List

import yaml

from stock_research.config import DEFAULT_CONFIG_PATH


def extract_tokens_from_text(raw: str) -> List[str]:
    """智能识别通达信 .blk (如 1600519 / 0000001)、A股/港股/美股代码及中文简称。"""
    tokens: List[str] = []
    seen = set()

    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        # 跳过 CSV 表头行
        if any(h in line for h in ("代码", "名称", "Symbol", "Ticker")) and ("," in line or "\t" in line):
            continue

        for cell in re.split(r"[\s,，;；\t|]+", line):
            c = cell.strip().strip('"').strip("'")
            if not c:
                continue
            # 通达信 .blk 格式：7位数字，首位 1=沪市 / 0=深市（如 1600519 -> 600519）
            if re.fullmatch(r"[01]\d{6}", c):
                c = c[1:]
            # 过滤纯价格/涨跌幅/序号数字（如 12.35, +1.2%, 1, 2）
            if re.fullmatch(r"[+-]?\d+\.\d+%?", c) or re.fullmatch(r"\d{1,3}", c):
                continue
            # 有效标的：6位A股代码 / 5位港股代码 / 带交易所后缀 / 1-5位美股字母 / 2-8位中文简称
            if (
                re.fullmatch(r"(?:SH|SZ|BJ)?\d{6}(?:\.(?:SH|SZ|SS|BJ))?", c, re.I)
                or re.fullmatch(r"(?:HK)?\d{4,5}(?:\.HK)?", c, re.I)
                or re.fullmatch(r"[A-Za-z]{1,5}(?:[\.\-][A-Za-z])?", c)
                or re.fullmatch(r"[\u4e00-\u9fff]{2,8}(?:[A-Za-z\-]{0,3})?", c)
            ):
                key = c.upper()
                if key not in seen:
                    seen.add(key)
                    tokens.append(c)
    return tokens


def load_file_text(path: Path) -> str:
    for enc in ("utf-8-sig", "gb18030", "gbk", "utf-16", "latin-1"):
        try:
            return path.read_text(encoding=enc)
        except Exception:
            continue
    return path.read_text(errors="ignore")


def save_to_config(name: str, stocks: List[str], config_path: Path = DEFAULT_CONFIG_PATH) -> None:
    data = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    watchlists = data.setdefault("watchlists", {})
    watchlists[name] = stocks
    config_path.write_text(
        yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="导入通达信/同花顺/东财/文本自选股到 AlphaScope")
    parser.add_argument("file", nargs="?", default="", help="自选股文件路径 (.blk/.ebk/.txt/.csv)")
    parser.add_argument("--text", type=str, default="", help="直接传入空格/逗号分隔的股票列表")
    parser.add_argument("--name", type=str, default="my_watchlist", help="保存到 config.yaml 的自选池名称")
    parser.add_argument("--run", action="store_true", help="导入完成后立即批量调研该自选股池")
    args = parser.parse_args()

    raw = ""
    if args.file:
        p = Path(args.file)
        if not p.exists():
            print(f"[错误] 找不到文件：{p}", file=sys.stderr)
            return 1
        raw = load_file_text(p)
    elif args.text:
        raw = args.text
    else:
        print("请提供自选股文件路径或使用 --text 传入列表。")
        return 1

    stocks = extract_tokens_from_text(raw)
    if not stocks:
        print("未从输入中提取到有效股票代码或名称。")
        return 1

    save_to_config(args.name, stocks)
    print(f"成功导入 {len(stocks)} 只标的至 config.yaml -> watchlists.{args.name}：")
    print("  " + ", ".join(stocks))
    print(f"一键批量调研命令：python research.py --watchlist {args.name}")

    if args.run:
        return subprocess.call([sys.executable, "research.py", "--watchlist", args.name])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
