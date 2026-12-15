#!/usr/bin/env python3
"""逐维度 IC 分析：五维里到底哪一维有预测力。

读取 backtest_scores.py 产出的逐票明细，按维度分别计算秩相关 IC，
用「均值 / 标准误」判断该维度是否有统计意义（|t| 大于约 2 才算站得住）。

用法：
    .\.venv\Scripts\python.exe backtest_pillars.py                # 用最新一次明细
    .\.venv\Scripts\python.exe backtest_pillars.py --market A     # 只看 A 股（默认）
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from statistics import mean
from typing import Any, Dict, List

from stock_research.asof.metrics import spearman

PILLARS = ["基本面质量", "估值性价比", "技术面趋势", "财务安全度", "资金与催化"]


def _load_raw(root: Path, explicit: str) -> Dict[str, Any]:
    if explicit:
        return json.loads(Path(explicit).read_text(encoding="utf-8"))
    cands = sorted((root / "backtest").glob("scores_raw_*.json"), key=lambda p: p.stat().st_mtime)
    if not cands:
        raise SystemExit("未找到明细文件，请先运行 backtest_scores.py")
    return json.loads(cands[-1].read_text(encoding="utf-8"))


def _ic_stats(by_cp: Dict[str, List[Dict[str, Any]]], key: str, horizon: int, step: int = 5) -> Dict[str, Any]:
    ics: List[float] = []
    for rs in by_cp.values():
        pairs = []
        for r in rs:
            s = r["score"] if key == "综合" else (r.get("pillars") or {}).get(key)
            f = r.get(f"fwd{horizon}")
            if s is not None and f is not None:
                pairs.append((s, f))
        if len(pairs) >= 10:
            ic = spearman([p[0] for p in pairs], [p[1] for p in pairs])
            if ic is not None:
                ics.append(ic)
    if not ics:
        return {"mean": None, "se": None, "n": 0, "t": None, "t_adj": None, "overlap": None}
    m = mean(ics)
    sd = (sum((x - m) ** 2 for x in ics) / len(ics)) ** 0.5 if len(ics) > 1 else 0.0
    se = sd / max(len(ics) ** 0.5, 1)
    # 锚点间隔 step 天、前瞻 horizon 天 → 相邻锚点窗口重叠 horizon/step 倍，
    # 序列高度自相关，朴素标准误被低估约 sqrt(重叠倍数)，这里做保守放大。
    overlap = max(1.0, horizon / max(step, 1))
    se_adj = se * (overlap ** 0.5)
    return {
        "mean": round(m, 4),
        "se": round(se, 4),
        "n": len(ics),
        "t": round(m / se, 2) if se else None,
        "t_adj": round(m / se_adj, 2) if se_adj else None,
        "overlap": round(overlap, 2),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="逐维度 IC 分析")
    ap.add_argument("--raw", default="", help="指定明细 JSON，默认取最新")
    ap.add_argument("--market", default="A", help="市场过滤：A / HK / US / all")
    ap.add_argument("--horizons", default="10,20", help="前瞻天数")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent
    raw = _load_raw(root, args.raw)
    horizons = [int(x) for x in args.horizons.split(",") if x.strip()]
    step = int(raw.get("step") or 5)

    rows = [r for r in raw["records"] if r.get("ok")]
    if args.market.lower() != "all":
        rows = [r for r in rows if r.get("market") == args.market]
    by_cp: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        by_cp.setdefault(r["as_of"], []).append(r)

    print(f"市场={args.market}  记录 {len(rows)} 条  锚点 {len(by_cp)} 个  锚点间隔 {step} 天\n")
    header = f"{'维度':<10}"
    for h in horizons:
        header += f" {'IC' + str(h):>9} {'n':>4} {'t':>6} {'t调整':>7}"
    print(header)
    print("-" * len(header))

    out: Dict[str, Any] = {
        "market": args.market,
        "anchors": len(by_cp),
        "records": len(rows),
        "step": step,
        "dimensions": {},
    }
    for key in ["综合"] + PILLARS:
        line = f"{key:<10}"
        dim: Dict[str, Any] = {}
        for h in horizons:
            st = _ic_stats(by_cp, key, h, step)
            dim[str(h)] = st
            line += (
                f" {st['mean'] if st['mean'] is not None else '—':>9} {st['n']:>4}"
                f" {st['t'] if st['t'] is not None else '—':>6} {st['t_adj'] if st['t_adj'] is not None else '—':>7}"
            )
        out["dimensions"][key] = dim
        print(line)

    print("\n按 |t调整| 排序（锚点窗口重叠已放大标准误，|t调整| < 2 视为无法与噪声区分）：")
    flat = []
    for key, dim in out["dimensions"].items():
        for h, st in dim.items():
            if st.get("t_adj") is not None:
                flat.append((abs(st["t_adj"]), key, h, st))
    for _, key, h, st in sorted(flat, reverse=True):
        print(
            f"  {key:<10} {h:>3}日  IC={st['mean']:+.4f}  "
            f"t={st['t']:+.2f} → t调整={st['t_adj']:+.2f}（重叠 {st['overlap']}×，n={st['n']}）"
        )

    dest = root / "backtest" / "pillars.json"
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已写入：{dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())