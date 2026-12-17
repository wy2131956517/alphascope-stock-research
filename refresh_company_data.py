#!/usr/bin/env python3
"""全市场 A 股公司资料库增量刷新脚本。

用法示例：
    python refresh_company_data.py                     # 增量刷新全部启用模块
    python refresh_company_data.py --max-minutes 25    # 限时刷新并保存进度
    python refresh_company_data.py --modules profile,research_reports
    python refresh_company_data.py --codes 600519,000858 --force
    python refresh_company_data.py --export-only       # 只把缓存导出为网页静态数据
    python refresh_company_data.py --verify            # 导出并检查覆盖率/错误
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from stock_research.company_data.config import ROOT, load_config
from stock_research.company_data.exporter import export_all
from stock_research.company_data.pipeline import run_sync
from stock_research.company_data.registry import get_module_specs
from stock_research.company_data.store import DEFAULT_DB_PATH, CompanyStore


def _parse_csv(value: str | None):
    if not value:
        return None
    return [x.strip() for x in value.split(",") if x.strip()]


def main() -> int:
    parser = argparse.ArgumentParser(description="刷新全市场 A 股公司资料库")
    parser.add_argument("--config", default=None, help="配置文件路径（默认 company_data/config.json）")
    parser.add_argument("--db", default=None, help="SQLite 缓存路径（默认 .cache/company_data/company_data.sqlite3）")
    parser.add_argument("--modules", default=None, help="逗号分隔的模块名，默认刷新全部启用模块")
    parser.add_argument("--codes", default=None, help="只刷新指定 6 位代码，逗号分隔")
    parser.add_argument("--limit", type=int, default=None, help="只处理前 N 家公司（调试用）")
    parser.add_argument("--force", action="store_true", help="忽略 TTL，强制重抓所选模块")
    parser.add_argument("--reset", action="store_true", help="清空本地 SQLite 缓存后重新开始")
    parser.add_argument("--max-minutes", type=float, default=None, help="本次最多运行分钟数，到点保存进度退出")
    parser.add_argument("--export-only", action="store_true", help="不抓取，只导出静态分片")
    parser.add_argument("--verify", action="store_true", help="导出后输出质量汇总")
    parser.add_argument("--no-export", action="store_true", help="只更新缓存，不写 docs 分片")
    parser.add_argument("--docs-dir", default=None, help="站点 docs 目录（默认项目 docs）")
    args = parser.parse_args()

    cfg = load_config(args.config)
    specs = get_module_specs(cfg)
    docs_dir = Path(args.docs_dir) if args.docs_dir else ROOT / "docs"
    db_path = Path(args.db) if args.db else DEFAULT_DB_PATH

    if args.export_only:
        if not db_path.exists():
            print(f"缓存不存在：{db_path}。请先运行刷新，或检查 --db 参数。")
            return 1
        store = CompanyStore(db_path)
        if store.count_companies() == 0:
            loaded = store.hydrate_from_export(docs_dir)
            print(f"已从静态分片回填 {loaded} 家公司")
        quality = export_all(store, cfg, docs_dir, specs)
        store.close()
        print(json.dumps(quality["counts"], ensure_ascii=False, indent=2))
        if quality.get("recent_errors"):
            print(f"近期错误 {len(quality['recent_errors'])} 条（示例）：")
            for e in quality["recent_errors"][:5]:
                print(" ", e)
        return 0

    try:
        summary = run_sync(
            config_path=Path(args.config) if args.config else None,
            db_path=db_path,
            modules=_parse_csv(args.modules),
            codes=_parse_csv(args.codes),
            limit=args.limit,
            force=args.force,
            max_minutes=args.max_minutes,
            export=not args.no_export,
            docs_dir=docs_dir,
            reset=args.reset,
            verbose=True,
        )
    except Exception as exc:
        print(f"刷新失败：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    if args.verify:
        q = summary.get("quality") or {}
        counts = q.get("counts") or {}
        print("\n验证摘要：")
        print(json.dumps(counts, ensure_ascii=False, indent=2))
        if q.get("recent_errors"):
            print(f"仍有 {len(q['recent_errors'])} 条近期错误示例。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())